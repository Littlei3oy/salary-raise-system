# -*- coding: utf-8 -*-
"""
app/core/importer.py
แกะไฟล์ Excel ที่ผู้ใช้อัปโหลด ให้กลายเป็นรายการพนักงาน/คะแนน/เงินเดือนที่พร้อมนำเข้าระบบ
ไม่ import FastAPI หรืออะไรเกี่ยวกับ web เลย (ทดสอบด้วยไฟล์ตรงๆ ได้โดยไม่ต้องรัน server)

Flow ที่แนะนำให้ web layer ใช้ (2 ขั้นตอน กันเดาคอลัมน์ผิดแบบเงียบๆ):
  1. preview_workbook()  -> ให้ผู้ใช้ "เห็นก่อน" ว่าคอลัมน์ไหนจับคู่ได้เอง คอลัมน์ไหนไม่เจอ
     ผู้ใช้ปรับ mapping เองได้ในหน้าจอ (เช่น หัวตารางเปลี่ยนไปจากที่ระบบรู้จัก)
  2. parse_with_explicit_columns()  -> นำเข้าจริงด้วย mapping ที่ผู้ใช้ยืนยันแล้ว (ไม่เดาซ้ำ)

ยังมี parse_import_file() แบบเดิมไว้ให้ใช้ (auto-detect ล้วนๆ จบในคำสั่งเดียว) สำหรับกรณีที่
มั่นใจว่าจับคู่ถูกแน่ๆ หรือใช้ในสคริปต์ทดสอบ
"""
import io
import math
from collections import Counter
import re
from datetime import date, datetime

from openpyxl import load_workbook

# ค่าเริ่มต้น (default) ของ mapping — ใช้ตอน seed ครั้งแรกในฐานข้อมูลเท่านั้น
# ตัว logic การนำเข้าจริงจะไม่อ่านค่าคงที่นี้ตรงๆ อีกต่อไป แต่รับ mapping เป็นพารามิเตอร์
# (โหลดมาจาก settings ในฐานข้อมูล ปรับได้จากหน้า "ตั้งค่า" โดยไม่ต้องแก้โค้ด)
DEFAULT_FIELD_PATTERNS = {
    "full_name": ["ชื่อ-สกุล", "ชื่อ-สุกล", "ชื่อสกุล", "ชื่อ-นามสกุล", "ชื่อ - สกุล", "ชื่อ"],
    "dept_name": ["สังกัด", "ส่วนงาน", "ส่วนราชการ", "หน่วยงาน", "ส่วน"],
    "start_date": ["วันบรรจุ", "วันเริ่ม", "บรรจุ"],
    "end_date": ["วันสิ้นสุด", "วันหมดสัญญา", "สิ้นสุดสัญญา", "วันครบสัญญา"],
    "salary": [
        "เงินเดือนก่อนเลื่อน", "ค่าตอบแทนก่อนเลื่อน", "เงินเดือนก่อน", "ค่าตอบแทนก่อน",
        "เงินเดือน", "ค่าตอบแทน",
    ],
    "score": ["คะแนนสรุปรวม", "สรุปรวม", "คะแนนรวม", "คะแนน"],
    # position_no ต้องเช็คก่อน position_title เสมอ (ดูเหตุผลที่ position_title ด้านล่าง) — ไฟล์ราชการจริง
    # บางแบบใช้ "เลขตำแหน่ง" (ไม่มี "ที่") ต่างจาก "เลขที่ตำแหน่ง"/"ตำแหน่งเลขที่" ที่เจอบ่อยกว่า จึงเพิ่มไว้
    "position_no": ["ตำแหน่งเลขที่", "เลขที่ตำแหน่ง", "เลขตำแหน่ง", "เลขที่"],
    # ต้องมาหลัง position_no เสมอ — เดิม pattern "ตำแหน่ง" เพียวๆ กว้างเกินไป จับคอลัมน์ "เลขตำแหน่ง"
    # (ซึ่งควรเป็น position_no) ไปก่อนโดยไม่ตั้งใจ เพราะ "เลขตำแหน่ง" ก็มีคำว่า "ตำแหน่ง" อยู่ในตัวเอง —
    # การ matching เช็คทีละ field ตามลำดับ ใครถึงคอลัมน์ก่อนได้คอลัมน์นั้นไป (ดู detect_columns) จึงต้อง
    # ให้ field ที่มี pattern เฉพาะเจาะจงกว่า (position_no) ได้เช็คก่อน field ที่ pattern กว้างกว่า
    "position_title": ["ตำแหน่ง"],
    "job_group": ["กลุ่มงาน", "ประเภทกลุ่มงาน"],
    # [v1.42.0] ไม่บังคับ — ยอดสะสม (ส่วนที่ควรได้แต่ติดเพดานกลุ่มงาน) ยกมา ณ ต้นปีงบประมาณที่นำเข้า
    "carry_in": ["ยอดสะสมยกมา", "ยอดสะสม", "ยกยอด", "สะสม"],
}

# ฟิลด์หลักที่หน้าจอ mapping ต้องโชว์ให้ผู้ใช้เลือก/ยืนยันเสมอ (แม้จะจับคู่อัตโนมัติได้แล้วก็ตาม)
CORE_FIELDS = ["full_name", "dept_name", "start_date", "salary", "score"]
OPTIONAL_FIELDS = ["position_title", "position_no", "end_date", "job_group", "carry_in"]

FIELD_LABELS = {
    "full_name": "ชื่อ-สกุล", "dept_name": "สังกัด", "start_date": "วันบรรจุ",
    "salary": "เงินเดือน", "score": "คะแนน (สรุปรวม)",
    "position_title": "ตำแหน่ง", "position_no": "ตำแหน่งเลขที่", "end_date": "วันสิ้นสุดสัญญาจ้าง",
    "job_group": "กลุ่มงาน",
    "carry_in": "ยอดสะสมยกมา (ไม่บังคับ)",
}

# คอลัมน์ที่ "ห้ามใช้" แม้ชื่อจะเข้าเงื่อนไขกว้างๆ ด้านบน กันเผลอไปจับคอลัมน์ผลลัพธ์เปรียบเทียบ
EXCLUDE_KEYWORDS = ["ทด", "ระบบ", "ผลต่าง", "หลัง", "ที่ได้เลื่อน", "หมายเหตุ", "สะสม", "ยกยอด"]

# ฟิลด์ที่ถ้าขาดไปแล้ว "แถวนั้นใช้คำนวณจริงไม่ได้อยู่ดี" เลยไม่นำเข้าแถวนั้นเลย ดีกว่าใส่ค่า
# default แบบเงียบๆ (เช่น เงินเดือน=0) ซึ่งอันตรายกว่าเพราะจะได้พนักงานเงินเดือน 0 บาทติดระบบ
# โดยไม่มีใครรู้ตัว — ให้ "ข้าม + แจ้งเหตุผลรายคน" แทน
ROW_REQUIRED_FIELDS = {"salary": "ไม่มีเงินเดือน", "start_date": "ไม่มีวันบรรจุ (อ่านวันที่ไม่สำเร็จ หรือช่องว่าง)"}

# ชื่อแถวที่ไม่ใช่พนักงานจริง (แถวรวม/สรุปท้ายตาราง) — เจอแล้วหยุดอ่านทันที เพราะทุกอย่างใต้แถวนี้
# มักเป็นแถวรวม/หมายเหตุ ไม่ใช่ข้อมูลพนักงานต่อ
STOP_ROW_NAMES = {"รวม", "รวมทั้งสิ้น", "รวมทั้งหมด", "total", "sum"}
MAX_REASONABLE_NAME_LENGTH = 60  # ชื่อ-สกุลจริงไม่ยาวขนาดนี้ ใช้กันข้อความหมายเหตุที่หลุดมาอยู่คอลัมน์ชื่อ


def _norm(s):
    return str(s or "").strip().replace(" ", "")


def detect_columns(header_row, field_patterns=None):
    """รับ 1 แถว (list ของค่าคอลัมน์) + mapping ที่จะใช้จับคู่ คืน dict {field_name: column_index}"""
    field_patterns = field_patterns or DEFAULT_FIELD_PATTERNS
    result = {}
    used_cols = set()
    for field, patterns in field_patterns.items():
        for pattern in patterns:
            found = None
            for col_idx, cell in enumerate(header_row):
                if col_idx in used_cols:
                    continue
                text = _norm(cell)
                if not text:
                    continue
                if any(_norm(kw) in text for kw in EXCLUDE_KEYWORDS) and field in ("salary", "score"):
                    continue
                if _norm(pattern) in text:
                    found = col_idx
                    break
            if found is not None:
                result[field] = found
                used_cols.add(found)
                break
    return result


def _detect_header_row(rows, field_patterns, max_scan=15):
    """หาแถวหัวตาราง: แถวแรกที่มีอย่างน้อย full_name และ (salary หรือ score)

    บางไฟล์ราชการ (เช่นแบบฟอร์มเลื่อนเงินเดือนข้าราชการ) หัวตารางแยกเป็น 2 แถวจริงๆ ไม่ได้ merge cell
    ไว้ เช่น แถวบน "เงินเดือนสูงสุด" แถวล่างต่อ "แต่ละประเภทฯ" — คำที่ใช้จับคู่ field อาจไปอยู่คนละแถว
    กัน ลองแถวเดี่ยวก่อนเป็นหลัก (เร็วกว่า ตรงไปตรงมากว่า) ถ้าไม่พบครบ ค่อยลองรวมข้อความแถวนั้น +
    แถวถัดไปเข้าด้วยกัน (คอลัมน์ต่อคอลัมน์) แล้วจับคู่ใหม่อีกที

    คืนค่า (header_idx, cols, display_row):
      header_idx: index ที่ "ข้อมูลเริ่มแถวถัดไป" (header_idx + 1) — กรณีรวม 2 แถว จะเป็น index ของ
                  แถวที่สองของคู่ เพื่อให้ตรรกะเดิมข้ามหัวตารางทั้ง 2 แถวถูกต้อง
      display_row: ข้อความหัวตารางที่ "อ่านแล้วเข้าใจ" สำหรับโชว์ผู้ใช้ยืนยัน — กรณีรวม 2 แถว จะเป็น
                   ข้อความรวมของทั้งคู่ (ไม่ใช่แค่แถวที่สองแถวเดียวซึ่งอาจเป็นแค่เศษคำที่ดูไม่รู้เรื่อง)
    """
    for idx, row in enumerate(rows[:max_scan]):
        cols = detect_columns(row, field_patterns)
        if "full_name" in cols and ("salary" in cols or "score" in cols):
            return idx, cols, row
        if idx + 1 < len(rows):
            merged_row = [
                " ".join(str(c).strip() for c in (a, b) if c not in (None, ""))
                for a, b in zip(row, rows[idx + 1])
            ]
            merged_cols = detect_columns(merged_row, field_patterns)
            if "full_name" in merged_cols and ("salary" in merged_cols or "score" in merged_cols):
                return idx + 1, merged_cols, merged_row
    return None, {}, None


THAI_MONTHS = {
    "มกราคม": 1, "กุมภาพันธ์": 2, "มีนาคม": 3, "เมษายน": 4, "พฤษภาคม": 5, "มิถุนายน": 6,
    "กรกฎาคม": 7, "สิงหาคม": 8, "กันยายน": 9, "ตุลาคม": 10, "พฤศจิกายน": 11, "ธันวาคม": 12,
}


THAI_MONTHS_ABBR = {
    "ม.ค.": 1, "ก.พ.": 2, "มี.ค.": 3, "เม.ย.": 4, "พ.ค.": 5, "มิ.ย.": 6,
    "ก.ค.": 7, "ส.ค.": 8, "ก.ย.": 9, "ต.ค.": 10, "พ.ย.": 11, "ธ.ค.": 12,
}
_THAI_DIGITS = str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789")


def _clean_text(value):
    """[v1.41.0] เลขไทย -> อารบิก, ช่องว่างพิเศษ (nbsp/zero-width) -> ช่องว่างปกติ"""
    text = str(value).translate(_THAI_DIGITS)
    for ch in ("\u00a0", "\u200b", "\u2009", "\u202f"):
        text = text.replace(ch, " ")
    return " ".join(text.split())


def _year_to_ad(year):
    """รับปี พ.ศ./ค.ศ. 4 หลัก หรือ พ.ศ. 2 หลัก (เช่น 66 -> 2566) คืนปี ค.ศ."""
    if year < 100:          # ปี พ.ศ. ย่อ 2 หลัก เช่น '1 ต.ค. 66'
        year += 2500
    return year - 543 if year > 2400 else year


def _parse_thai_date_text(text):
    """แปลงข้อความวันที่แบบไทย -> datetime.date (ค.ศ.)
    รองรับ '1 ตุลาคม 2563', '1 ต.ค. 2563', '1 ต.ค. 63', '1ต.ค.63', 'วันที่ 1 ตุลาคม พ.ศ. 2563', เลขไทย"""
    text = _clean_text(text)
    for prefix in ("วันที่",):
        if text.startswith(prefix):
            text = text[len(prefix):].strip()
    text = text.replace("พ.ศ.", " ").replace("พ.ศ", " ")
    month = None
    for name, num in sorted(list(THAI_MONTHS.items()) + list(THAI_MONTHS_ABBR.items()),
                            key=lambda kv: -len(kv[0])):
        if name in text:
            month = num
            day_part, _, year_part = text.partition(name)
            break
    if not month:
        return None
    try:
        day = int(day_part.strip())
        year_ad = _year_to_ad(int(year_part.strip()))
        return date(year_ad, month, day)
    except ValueError:
        return None


def _parse_date_cell(value):
    if value is None or value == "":
        return None
    if isinstance(value, (datetime, date)):
        d = value.date() if isinstance(value, datetime) else value
        # [v1.41.0] Excel ที่ตั้งปฏิทินไทย/พิมพ์ 1/10/2566 ลงช่องวันที่ จะเก็บเป็นปี 2566 ตรง ๆ
        # เดิมรับไปทั้งอย่างนั้น ทำให้นับอายุงานผิด (บรรจุในอนาคต 543 ปี -> ไม่มีสิทธิ์)
        if d.year > 2400:
            d = date(d.year - 543, d.month, min(d.day, 28) if (d.month == 2 and d.day == 29) else d.day)
        return d
    text = _clean_text(value)
    thai_result = _parse_thai_date_text(text)
    if thai_result:
        return thai_result
    text = text.replace(".", "/").replace("-", "/") if not _ISO_RE.match(text) else text
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d/%m/%y", "%Y/%m/%d"):
        try:
            d = datetime.strptime(text, fmt).date()
            if fmt == "%d/%m/%y":   # 2 หลักในเอกสารราชการคือ พ.ศ. ย่อ
                d = date(_year_to_ad(int(text.rsplit("/", 1)[1])), d.month, d.day)
            elif d.year > 2400:  # พ.ศ. -> ค.ศ.
                d = date(d.year - 543, d.month, d.day)
            return d
        except ValueError:
            continue
    return None


_ISO_RE = re.compile(r"^\d{4}-\d{1,2}-\d{1,2}$")


def _parse_number(value):
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = _clean_text(value).replace(",", "").replace("บาท", "").replace("฿", "").replace(" ", "")
    if text in ("", "-"):
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _looks_like_real_name(name):
    if not name:
        return False
    if len(name) > MAX_REASONABLE_NAME_LENGTH:
        return False
    if _norm(name) in {_norm(x) for x in STOP_ROW_NAMES}:
        return False
    if name.strip().startswith(("หมายเหตุ", "หมายเหตุ:", "Note")):
        return False
    return True




def detect_year_from_sheet_name(sheet_name):
    """ตรวจปีจากชื่อชีทและระบุรูปแบบปีที่พบ โดยไม่เดาเมื่อมีหลายปีที่ขัดแย้งกัน"""
    import re
    text = str(sheet_name or "")
    # รองรับรูปแบบ พ.ศ. 2566 / พศ 2566 / ค.ศ. 2023 / คศ 2023 และเลขปี 4 หลักทั่วไป
    explicit = []
    for m in re.finditer(r"(?:พ\.?ศ\.?|พศ)\s*(25\d{2}|24\d{2})", text, re.IGNORECASE):
        explicit.append((int(m.group(1)), "BE"))
    for m in re.finditer(r"(?:ค\.?ศ\.?|คศ)\s*(19\d{2}|20\d{2}|21\d{2})", text, re.IGNORECASE):
        explicit.append((int(m.group(1)), "AD"))
    if explicit:
        # ถ้ามีการระบุหลายค่าต่างกัน ให้ไม่ auto-fill เพื่อบังคับให้ผู้ใช้เลือกเอง
        unique = list(dict.fromkeys(explicit))
        if len(unique) == 1:
            year, era = unique[0]
            return {"source_year": year, "calendar": era, "fiscal_year_be": year if era == "BE" else year + 543, "confidence": "explicit"}
        return {"source_year": None, "calendar": None, "fiscal_year_be": None, "confidence": "ambiguous", "candidates": [{"source_year": y, "calendar": e} for y, e in unique]}

    years = []
    for token in re.findall(r"(?<!\d)(19\d{2}|20\d{2}|21\d{2}|24\d{2}|25\d{2}|26\d{2}|27\d{2}|28\d{2}|29\d{2})(?!\d)", text):
        y = int(token)
        era = "BE" if y >= 2400 else "AD"
        years.append((y, era))
    unique = list(dict.fromkeys(years))
    if len(unique) == 1:
        year, era = unique[0]
        return {"source_year": year, "calendar": era, "fiscal_year_be": year if era == "BE" else year + 543, "confidence": "detected"}
    if len(unique) > 1:
        return {"source_year": None, "calendar": None, "fiscal_year_be": None, "confidence": "ambiguous", "candidates": [{"source_year": y, "calendar": e} for y, e in unique]}
    return {"source_year": None, "calendar": None, "fiscal_year_be": None, "confidence": "none", "candidates": []}


def _load_rows(file_bytes, sheet_name=None):
    wb = load_workbook(io.BytesIO(file_bytes), data_only=True)
    ws = wb[sheet_name] if sheet_name else wb.active
    return ws.title, list(ws.iter_rows(values_only=True)), wb.sheetnames


def normalize_position_numbers(rows):
    """
    ทำให้ "ตำแหน่งเลขที่" ที่อ่านจากไฟล์เป็นเลขที่ใช้งานได้จริงและไม่ซ้ำกันในชุดนำเข้า

    กติกา:
      - ถ้ามีเลขที่จากไฟล์ ใช้เลขนั้นเป็นตัวตั้ง
      - ถ้าเลขซ้ำในไฟล์ ให้เลื่อนไปเลขถัดไปที่ยังว่าง (เช่น 7, 7 -> 7, 8)
      - ถ้าเลขที่ว่าง/ไม่ใช่ตัวเลข ให้หาเลขถัดไปจากค่าที่ใช้งานอยู่
    ฟังก์ชันนี้ไม่แก้ข้อมูลต้นฉบับในไฟล์ Excel

    คืนลิสต์ (full_name, เลขเดิมในไฟล์, เลขใหม่ที่ขยับให้) เฉพาะแถวที่ "เลขซ้ำจริง" แล้วถูกขยับ — ให้ผู้
    เรียกเอาไปใส่เป็น warning โชว์ผู้ใช้ กันกรณีระบบขยับเลขให้เงียบๆ โดยไม่มีใครรู้ว่ามีเลขซ้ำในไฟล์อยู่
    """
    used = set()
    next_auto = 1
    renumbered = []

    def parse_no(value):
        if value is None:
            return None
        text = str(value).strip()
        if not text:
            return None
        try:
            n = int(float(text))
        except (ValueError, TypeError):
            return None
        return n if n > 0 else None

    for row in rows:
        original_text = str(row.get("position_no") or "").strip()
        requested = parse_no(row.get("position_no"))
        candidate = requested if requested is not None else max(next_auto, 1)
        was_duplicate = requested is not None and candidate in used
        while candidate in used:
            candidate += 1
        row["position_no"] = str(candidate)
        used.add(candidate)
        next_auto = max(next_auto, candidate + 1)
        if was_duplicate:
            renumbered.append((row.get("full_name", ""), original_text, str(candidate)))

    return renumbered


def find_data_errors(rows):
    """ปัญหาที่ต้องแก้ในไฟล์ก่อน (นำเข้าต่อแล้วเงินของคนอื่นเพี้ยนไปด้วย) — ว่าง = ผ่าน"""
    errors = []
    counts = Counter(r["full_name"] for r in rows)
    for name, n in counts.items():
        if n > 1:
            errors.append(f"ชื่อ \"{name}\" ซ้ำ {n} แถว (ระบบแยกคนด้วยชื่อ — ลบแถวที่เกิน "
                          "หรือถ้าเป็นคนละคน เติมข้อความท้ายชื่อให้ต่างกัน)")
    for r in rows:
        score, salary = r.get("score"), r.get("salary")
        if score is not None and not 0 <= score <= 100:
            errors.append(f"{r['full_name']}: คะแนน {score:g} ต้องอยู่ระหว่าง 0-100")
        if salary is not None and not 0 <= salary < math.inf:
            errors.append(f"{r['full_name']}: เงินเดือน {salary:,.0f} ไม่ถูกต้อง")
    return errors


def extract_rows(all_rows, header_idx, columns):
    """
    Logic หลักที่ใช้ร่วมกันทั้งโหมด auto-detect และโหมดที่ผู้ใช้ยืนยัน mapping เอง
    all_rows: list ของทุกแถวดิบในชีท (values_only)
    header_idx: index ของแถวหัวตาราง (ข้อมูลเริ่มแถวถัดไป)
    columns: dict {field: column_index} ที่ "ยืนยันแล้ว" ว่าจะใช้ (ไม่เดาเพิ่มในนี้)
    คืนค่า: (parsed_rows, skipped_rows)
    """
    parsed = []
    skipped = []
    for raw_row in all_rows[header_idx + 1:]:
        if "full_name" not in columns:
            break
        name_val = raw_row[columns["full_name"]] if columns["full_name"] < len(raw_row) else None
        # [v1.41.0] ยุบช่องว่างซ้ำ/nbsp ในชื่อ กันชื่อเดียวกันกลายเป็น 2 คนเพราะเว้นวรรคไม่เท่ากัน
        name = _clean_text(name_val) if name_val else ""
        if not name:
            continue  # แถวว่าง ข้ามไป (อาจมีแถวหัวข้อกลุ่มสังกัดคั่นกลางตารางต่อจากนี้)
        if _norm(name) in {_norm(x) for x in STOP_ROW_NAMES}:
            break  # เจอแถวรวม -> ทุกอย่างใต้จากนี้ไม่ใช่ข้อมูลพนักงานแล้ว หยุดอ่านเลย
        if not _looks_like_real_name(name):
            continue  # ข้อความยาวผิดปกติ (เช่น หมายเหตุ) ไม่ใช่ชื่อคน ข้ามแถวนี้ไป

        # ถ้ามีคอลัมน์บรรยาย (สังกัด/ตำแหน่ง) ในผัง mapping แต่ทุกคอลัมน์ที่เจอว่างหมดในแถวนี้
        # ให้สงสัยว่าเป็นข้อความหมายเหตุที่หลุดมาอยู่ในคอลัมน์ชื่อ (ไม่ใช่พนักงานจริง) ข้ามแถวไป
        descriptive_fields = [f for f in ("dept_name", "position_title") if f in columns]
        if descriptive_fields:
            def _cell_text(f):
                idx = columns[f]
                return str(raw_row[idx]).strip() if idx < len(raw_row) and raw_row[idx] else ""
            if all(not _cell_text(f) for f in descriptive_fields):
                continue

        def get(field):
            idx = columns.get(field)
            if idx is None or idx >= len(raw_row):
                return None
            return raw_row[idx]

        row_data = {
            "full_name": name,
            "position_title": (str(get("position_title")).strip() if get("position_title") else ""),
            "position_no": (str(get("position_no")).strip() if get("position_no") else ""),
            "dept_name": (str(get("dept_name")).strip() if get("dept_name") else ""),
            "start_date": _parse_date_cell(get("start_date")),
            "end_date": _parse_date_cell(get("end_date")),
            "salary": _parse_number(get("salary")),
            "score": _parse_number(get("score")),
            "job_group": (str(get("job_group")).strip() if get("job_group") else ""),
            "carry_in": _parse_number(get("carry_in")),
        }

        # "คอลัมน์วันบรรจุไม่มีในผัง mapping เลย" (ไฟล์นี้ไม่เก็บข้อมูลนี้) ถือว่ายอมรับได้
        # ต่างจาก "คอลัมน์มีแต่ช่องของคนนี้ว่าง" (ข้อมูลตกหล่นเฉพาะราย) ซึ่งถือว่าผิดปกติ ต้องข้าม
        missing = []
        for field, label in ROW_REQUIRED_FIELDS.items():
            if field in columns and row_data[field] is None:
                raw = get(field)
                if raw not in (None, "") and str(raw).strip():
                    # [v1.41.0] มีค่าแต่อ่านรูปแบบไม่ออก -> บอกค่าที่เจอจริง จะได้รู้ว่าต้องแก้ช่องไหน
                    missing.append(f"{label} (อ่านค่า \"{str(raw).strip()[:30]}\" ไม่ออก)")
                else:
                    missing.append(label)
        if missing:
            skipped.append({"full_name": name, "reasons": missing})
            continue

        parsed.append(row_data)

    return parsed, skipped


def preview_workbook(file_bytes, sheet_name=None, field_patterns=None):
    """
    ขั้นตอนที่ 1 ของ flow แนะนำ: อ่านไฟล์ + เดา mapping ให้ดูก่อน ยังไม่ import จริง
    คืนค่า: {
        "sheet_used": str, "available_sheets": [str, ...],
        "header_row_index": int|None,
        "headers": [{"index": int, "text": str}, ...],   # หัวตารางทุกคอลัมน์ที่เจอ (ให้ user เลือกเองได้)
        "auto_mapped": {field: column_index, ...},         # เดาได้อัตโนมัติเท่าที่เจอ
        "preview_rows": [[cell, cell, ...], ...],           # 5 รายการแรกที่ระบบอ่านเป็นข้อมูลพนักงานได้
        "full_preview_rows": [[cell, cell, ...], ...],       # แถวที่มีข้อมูลจริงทั้งหมด (ตัดแถวว่างออก)
        "row_count": int,                                    # จำนวนแถวที่มีข้อมูลจริงใต้หัวตาราง (ไม่รวมแถวว่าง)
        "warnings": [str, ...],
    }
    """
    field_patterns = field_patterns or DEFAULT_FIELD_PATTERNS
    sheet_used, all_rows, available_sheets = _load_rows(file_bytes, sheet_name)
    header_idx, auto_mapped, display_header_row = _detect_header_row(all_rows, field_patterns)
    sheet_year = detect_year_from_sheet_name(sheet_used)

    warnings = []
    headers = []
    if header_idx is not None:
        # ใช้ display_header_row (ข้อความรวม 2 แถวถ้าหัวตารางแยกเป็น 2 แถวจริง) แทน all_rows[header_idx]
        # ตรงๆ — ถ้าใช้ all_rows[header_idx] ตอนหัวตารางแยก 2 แถว จะได้แค่ "แถวที่สองของคู่" ซึ่งบางช่อง
        # เป็นแค่เศษคำ (เช่น "(บาท)", "แต่ละประเภทฯ") ดูไม่รู้เรื่องตอนโชว์ให้ผู้ใช้ยืนยันคอลัมน์
        header_row = display_header_row if display_header_row is not None else all_rows[header_idx]
        headers = [
            {"index": i, "text": str(c).strip() if c is not None else f"(คอลัมน์ {i + 1})"}
            for i, c in enumerate(header_row)
        ]
        raw_data_rows = [list(r) for r in all_rows[header_idx + 1:]]
        # Excel's used-range may contain formatted/previously-used blank rows.
        # Never expose those as data rows in the preview.
        all_data_rows = [r for r in raw_data_rows if any(cell not in (None, "") and str(cell).strip() != "" for cell in r)]
        # Show the same rows that the importer considers real employee records first.
        parsed_preview, _ = extract_rows(all_rows, header_idx, auto_mapped)
        preview_fields = [f for f in ("position_no", "full_name", "position_title", "dept_name", "start_date", "end_date", "salary", "score", "job_group") if f in auto_mapped]
        preview_headers = [
            {"index": i, "text": FIELD_LABELS.get(field, field)}
            for i, field in enumerate(preview_fields)
        ]
        preview_rows = [
            [r.get(field, "") for field in preview_fields]
            for r in parsed_preview[:5]
        ]
    else:
        warnings.append("หาแถวหัวตารางไม่เจอโดยอัตโนมัติ (ต้องมีอย่างน้อยคอลัมน์ชื่อ-สกุล และเงินเดือนหรือคะแนน) "
                         "— ลองเลือกคอลัมน์เองด้านล่าง โดยระบบจะถือว่าแถวที่ 1 เป็นหัวตาราง")
        header_idx = 0
        headers = [
            {"index": i, "text": str(c).strip() if c is not None else f"(คอลัมน์ {i + 1})"}
            for i, c in enumerate(all_rows[0] if all_rows else [])
        ]
        raw_data_rows = [list(r) for r in all_rows[1:]]
        all_data_rows = [r for r in raw_data_rows if any(cell not in (None, "") and str(cell).strip() != "" for cell in r)]
        preview_headers = headers
        parsed_preview = []
        preview_rows = all_data_rows[:5]

    missing_core = [f for f in CORE_FIELDS if f not in auto_mapped]
    if missing_core:
        labels = ", ".join(FIELD_LABELS[f] for f in missing_core)
        warnings.append(f"จับคู่คอลัมน์อัตโนมัติไม่เจอ: {labels} — เลือกคอลัมน์เองด้านล่างได้ (หรือเว้นว่างถ้าไฟล์นี้ไม่มีข้อมูลนี้)")

    return {
        "sheet_used": sheet_used,
        "available_sheets": available_sheets,
        "sheet_year": sheet_year,
        "header_row_index": header_idx,
        "headers": headers,
        "auto_mapped": auto_mapped,
        "preview_rows": preview_rows,
        "preview_headers": preview_headers,
        "full_preview_rows": all_data_rows,
        "row_count": len(all_data_rows),
        "importable_row_count": len(parsed_preview),
        "other_nonblank_row_count": max(0, len(all_data_rows) - len(parsed_preview)),
        "warnings": warnings,
    }


def parse_with_explicit_columns(file_bytes, header_row_index, columns, sheet_name=None):
    """
    ขั้นตอนที่ 2: นำเข้าจริงด้วย mapping ที่ผู้ใช้ยืนยัน/ปรับแล้วจากหน้าจอ preview
    columns: dict {field: column_index} — เฉพาะฟิลด์ที่ผู้ใช้เลือกไว้ (ไม่เลือก = ไม่มีคอลัมน์นั้น)
    """
    sheet_used, all_rows, _ = _load_rows(file_bytes, sheet_name)
    parsed, skipped = extract_rows(all_rows, header_row_index, columns)
    renumbered_positions = []
    if "position_no" in columns:
        renumbered_positions = normalize_position_numbers(parsed)

    warnings = []
    for name, original_no, new_no in renumbered_positions:
        # ขึ้นต้นด้วย "ℹ️" ไม่ใช่ "⚠️" เพราะระบบ "จัดการให้เรียบร้อยแล้ว" (ไม่ใช่ปัญหาที่ต้องแก้ก่อนถึงจะ
        # นำเข้าได้) — แค่แจ้งให้รู้ว่าขยับเลขให้ ไม่ใช่ข้อผิดพลาดที่ทำให้การนำเข้าไม่สำเร็จ ต่างจาก
        # warning อื่นด้านล่าง (ข้ามคนไป/ไม่มีคอลัมน์) ที่ต้องพิจารณาว่าจะทำอะไรต่อจริงๆ
        warnings.append(
            f'ℹ️ ตำแหน่งเลขที่ "{original_no}" ซ้ำกันในไฟล์ ({name or "แถวนี้"}) — ระบบขยับให้เป็น "{new_no}" '
            f"แทนให้แล้ว ตรวจสอบว่าตรงกับที่ตั้งใจไว้หรือไม่"
        )
    for field in CORE_FIELDS:
        if field not in columns:
            warnings.append(f"ไม่ได้เลือกคอลัมน์สำหรับ \"{FIELD_LABELS[field]}\" — พนักงานที่นำเข้าจะไม่มีข้อมูลนี้")
    if skipped:
        names = ", ".join(f"{s['full_name']} ({', '.join(s['reasons'])})" for s in skipped)
        warnings.append(f"ข้ามไป {len(skipped)} คน เพราะข้อมูลไม่ครบสำหรับคำนวณ: {names}")
    if not parsed and not skipped:
        warnings.append("ไม่พบแถวข้อมูลใต้หัวตาราง")

    return {
        "rows": parsed,
        "skipped_rows": skipped,
        "columns_found": columns,
        "sheet_used": sheet_used,
        "warnings": warnings,
    }


def parse_import_file(file_bytes, sheet_name=None, field_patterns=None):
    """
    ทางลัด: auto-detect ล้วนๆ จบในคำสั่งเดียว ไม่ผ่านขั้นตอน preview/ยืนยัน
    ใช้ในกรณีที่มั่นใจว่าจับคู่ถูกแน่ๆ (เช่น สคริปต์ทดสอบ) — หน้าเว็บจริงควรใช้
    preview_workbook() -> parse_with_explicit_columns() แทน เพื่อให้ผู้ใช้เห็น/แก้ mapping ได้ก่อน
    """
    field_patterns = field_patterns or DEFAULT_FIELD_PATTERNS
    sheet_used, all_rows, _ = _load_rows(file_bytes, sheet_name)
    header_idx, columns, _display_header_row = _detect_header_row(all_rows, field_patterns)

    if header_idx is None:
        return {
            "rows": [], "skipped_rows": [], "columns_found": {}, "sheet_used": sheet_used,
            "warnings": ["หาแถวหัวตารางไม่เจอ (ต้องมีอย่างน้อยคอลัมน์ชื่อ-สกุล และเงินเดือนหรือคะแนน)"],
        }

    parsed, skipped = extract_rows(all_rows, header_idx, columns)
    renumbered_positions = []
    if "position_no" in columns:
        renumbered_positions = normalize_position_numbers(parsed)

    warnings = []
    for name, original_no, new_no in renumbered_positions:
        # ขึ้นต้นด้วย "ℹ️" ไม่ใช่ "⚠️" เพราะระบบ "จัดการให้เรียบร้อยแล้ว" (ไม่ใช่ปัญหาที่ต้องแก้ก่อนถึงจะ
        # นำเข้าได้) — แค่แจ้งให้รู้ว่าขยับเลขให้ ไม่ใช่ข้อผิดพลาดที่ทำให้การนำเข้าไม่สำเร็จ ต่างจาก
        # warning อื่นด้านล่าง (ข้ามคนไป/ไม่มีคอลัมน์) ที่ต้องพิจารณาว่าจะทำอะไรต่อจริงๆ
        warnings.append(
            f'ℹ️ ตำแหน่งเลขที่ "{original_no}" ซ้ำกันในไฟล์ ({name or "แถวนี้"}) — ระบบขยับให้เป็น "{new_no}" '
            f"แทนให้แล้ว ตรวจสอบว่าตรงกับที่ตั้งใจไว้หรือไม่"
        )
    for field in CORE_FIELDS:
        if field not in columns:
            warnings.append(f"ไม่พบคอลัมน์สำหรับ \"{FIELD_LABELS[field]}\" ในไฟล์นี้เลย — ตรวจสอบการตั้งค่า mapping คอลัมน์นำเข้าได้ที่หน้าตั้งค่า")
    if skipped:
        names = ", ".join(f"{s['full_name']} ({', '.join(s['reasons'])})" for s in skipped)
        warnings.append(f"ข้ามไป {len(skipped)} คน เพราะข้อมูลไม่ครบสำหรับคำนวณ: {names}")
    if not parsed and not skipped:
        warnings.append("ไม่พบแถวข้อมูลใต้หัวตาราง")

    return {
        "rows": parsed, "skipped_rows": skipped, "columns_found": columns,
        "sheet_used": sheet_used, "warnings": warnings,
    }
