# -*- coding: utf-8 -*-
"""ไฟล์ส่งออกแบบครบถ้วน — ทุกปีที่บันทึกผลไว้ ในไฟล์เดียว ไว้ตรวจ สำรอง และนำเข้ากลับรอบหน้า

หัวคอลัมน์ (HEADERS_*) คือสัญญากับตัวนำเข้า: ห้ามเปลี่ยนข้อความโดยไม่เพิ่ม FORMAT_VERSION
ค่าที่เปลี่ยนได้รายปี (เกณฑ์, ตารางกลุ่มงาน) อยู่ชีตของตัวเอง ไม่ฝังในหัวตาราง
คอลัมน์ที่ระบบยังไม่เก็บ (เช่น ส่วนแบ่งที่ได้รับ) เว้นว่าง — ไม่เดาตัวเลข"""
from datetime import datetime

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from app.core import db, tenure

FORMAT_VERSION = 1
FILE_TYPE = "ส่งออกครบถ้วน"
FONT = "Arial"

SHEET_PEOPLE = "ผลรายคน"
SHEET_SUMMARY = "สรุปรายปี"
SHEET_CARRY = "บัญชียอดสะสม"
SHEET_CRITERIA = "เกณฑ์ที่ใช้"
SHEET_GROUPS = "ตารางกลุ่มงาน"
SHEET_META = "_meta"
HEADER_ROW = 3

HEADERS_PEOPLE = [
    "ปี", "ตำแหน่งเลขที่", "ชื่อ-สกุล", "ชื่อตำแหน่ง", "หน่วยงาน", "กลุ่มงาน", "วันบรรจุ", "วันสิ้นสุดสัญญา",
    "เพดานกลุ่มงาน", "เงินเดือนก่อนเลื่อน", "ที่ว่างก่อนถึงเพดาน", "อายุงาน (เดือน)", "คะแนน", "เข้าเกณฑ์",
    "% ที่เลื่อน", "เงินที่ควรได้ก่อนชนเพดาน", "ยอดสะสมยกมา", "จ่ายยอดสะสมปีนี้", "ได้รับเงินที่แบ่งมาเพิ่ม",
    "เงินที่ได้จริง", "% สุดท้าย", "เงินเดือนหลังเลื่อน", "ส่วนที่ขาด", "เหตุผลที่ถูกตัด", "ปลายทางส่วนที่ขาด",
    "สถานะเพดาน", "ชนเพดานกลุ่มงานติดต่อกัน (ปี)", "ยอดสะสมเพิ่ม", "ยอดสะสมยกไป", "หมายเหตุ",
]
NOT_STORED_YET = {"ได้รับเงินที่แบ่งมาเพิ่ม"}
HEADERS_SUMMARY = [
    "ปี", "โหมดส่วนเกินเพดาน", "จำนวนคน", "เงินเดือนรวม", "วงเงิน", "ใช้ไป", "คงเหลือ", "ถูกตัดจากเพดาน",
    "เก็บเป็นยอดสะสม", "จ่ายยอดสะสมเก่า", "จำนวนคนชนเพดานปีนี้", "จำนวนคนเกินเพดานอยู่แล้ว", "บันทึกล่าสุดเมื่อ",
]
HEADERS_CARRY = ["ตำแหน่งเลขที่", "ชื่อ-สกุล", "ปีที่เกิด", "จำนวน", "ที่มา", "จ่ายแล้ว", "ปีที่จ่าย",
                 "ตัดทิ้ง", "เหตุผลตัดทิ้ง", "คงเหลือ"]
HEADERS_CRITERIA = ["ปี", "รายการ", "ค่า", "หน่วย"]
HEADERS_GROUPS = ["ปี", "รหัสกลุ่มงาน", "กลุ่มงาน", "ขั้นต่ำ", "ขั้นสูง (เพดาน)"]

OVERFLOW_LABELS = {0: "แบ่งให้คนอื่น", 1: "เก็บสะสม", 2: "แบ่งให้คนอื่น + บันทึกสถิติ"}
REASON_CEILING = "ชนเพดานกลุ่มงาน"
REASON_ABOVE = "เกินเพดานตั้งแต่ก่อนเลื่อน"
CRITERIA = [  # (คีย์ใน settings, ชื่อ, หน่วย)
    ("total_budget_percent", "วงเงินรวม", "% ของเงินเดือนรวม"),
    ("max_percent_per_person", "เพดานต่อคน", "% ของเงินเดือน"),
    ("min_tenure_months", "อายุงานขั้นต่ำ", "เดือน"),
    ("min_score_for_di", "คะแนนขั้นต่ำระดับดี", "คะแนน"),
    ("tier_score_1", "คะแนนขั้นต่ำระดับดีเด่น", "คะแนน"),
    ("tier_score_2", "คะแนนขั้นต่ำระดับดีมาก", "คะแนน"),
    ("tier_score_4", "คะแนนขั้นต่ำระดับพอใช้", "คะแนน"),
    ("rank_step_percent", "ส่วนต่าง % ต่ออันดับ", "%"),
    ("max_topup_percent", "% เพิ่มสูงสุดจากวงเงินเหลือ", "%"),
    ("job_group_overflow_carry", "ส่วนเกินเพดานกลุ่มงาน", "0 = แบ่งให้คนอื่น, 1 = เก็บสะสม, 2 = แบ่ง + บันทึกสถิติ"),
    ("carry_in_base", "นับยอดสะสมเป็นฐาน", "0/1"),
    ("capped_pct_full", "แสดง % เต็มสำหรับคนชนเพดาน", "0/1"),
]

_HEAD_FILL = PatternFill("solid", fgColor="D9E1F2")
_GAP_FILL = PatternFill("solid", fgColor="FFF2CC")
_THIN = Side(style="thin", color="BFBFBF")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)
MONEY = "#,##0.00;-#,##0.00;-"


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _overflow_mode(settings):
    try:
        return int(float(settings.get("job_group_overflow_carry") or 0))
    except (TypeError, ValueError):
        return 0


def _ranges_by_id(settings):
    return {str(g.get("id")): g for g in settings.get("job_group_salary_ranges") or [] if isinstance(g, dict)}


def _months(start_date, fy):
    if not start_date:
        return None
    try:
        d = datetime.strptime(start_date, "%Y-%m-%d").date()
    except ValueError:
        return None
    return round(tenure.months_of_service_in_fy(d, fy), 1)


def build_people_rows(saved, settings_by_year):
    """แถวชีตผลรายคน (dict ตาม HEADERS_PEOPLE) — เรียงตามปี แล้วตามลำดับที่ db ส่งมา"""
    streak = {}  # emp_id -> (ปีล่าสุดที่ชน, จำนวนปีติดต่อกัน)
    out = []
    for r in saved:
        fy = r["fiscal_year"]
        s = settings_by_year[fy]
        group = _ranges_by_id(s).get(str(r.get("job_group") or ""))
        ceiling = _num(group.get("max")) if group else None
        before = _num(r["salary_before"]) or 0.0
        inc = _num(r["amount_increase"]) or 0.0
        after = _num(r["salary_after"]) or 0.0
        shortfall = _num(r.get("capped_shortfall")) or 0.0
        carry_in, paid, added = (_num(r.get(k)) or 0.0 for k in ("carry_in", "carry_paid", "carry_added"))
        if r.get("carry_in") is None:  # ผลที่บันทึกก่อน v1.50.0 ไม่ได้เก็บ — คิดจากประวัติแทน
            carry_in = db.get_carry_balance(r["emp_id"], fy)
        above = ceiling is not None and before >= ceiling
        # โหมดเก็บสะสม: ส่วนที่ถูกตัดไม่ได้ลง capped_shortfall แต่ไปเป็นยอดสะสมเพิ่ม
        capped = bool(r.get("eligible")) and (
            shortfall > 0 or above or (ceiling is not None and after >= ceiling - 0.005 and added > 0))
        if capped and shortfall <= 0 and added > 0:
            shortfall = added
        reason = (REASON_ABOVE if above else REASON_CEILING) if capped else ""
        dest = ""
        if capped:
            dest = "เก็บสะสม" if added > 0 and _overflow_mode(s) == 1 else OVERFLOW_LABELS.get(_overflow_mode(s), "")
        last = streak.get(r["emp_id"])
        if capped:
            n = last[1] + 1 if last and last[0] == fy - 1 else 1
            streak[r["emp_id"]] = (fy, n)
        else:
            n = 0
        status = "เกินอยู่แล้ว" if above else ("ชนปีนี้" if capped else "")
        out.append({
            "ปี": fy, "ตำแหน่งเลขที่": r.get("position_no") or "", "ชื่อ-สกุล": r["full_name"],
            "ชื่อตำแหน่ง": r.get("position_title") or "", "หน่วยงาน": r.get("dept_name") or "",
            "กลุ่มงาน": (group or {}).get("label") or (r.get("job_group") or ""),
            "วันบรรจุ": r.get("start_date") or "", "วันสิ้นสุดสัญญา": r.get("end_date") or "",
            "เพดานกลุ่มงาน": ceiling, "เงินเดือนก่อนเลื่อน": before,
            "ที่ว่างก่อนถึงเพดาน": max(0.0, ceiling - before) if ceiling is not None else None,
            "อายุงาน (เดือน)": _months(r.get("start_date"), fy), "คะแนน": _num(r.get("final_score")),
            "เข้าเกณฑ์": "ใช่" if r.get("eligible") else "ไม่ใช่",
            "% ที่เลื่อน": (_num(r.get("percent_increase")) or 0.0) / 100,
            "เงินที่ควรได้ก่อนชนเพดาน": (_num(r.get("amount_before_cap")) or inc + shortfall) if capped else None,
            "ยอดสะสมยกมา": carry_in, "จ่ายยอดสะสมปีนี้": paid, "ได้รับเงินที่แบ่งมาเพิ่ม": None,
            "เงินที่ได้จริง": inc, "% สุดท้าย": inc / before if before else 0.0, "เงินเดือนหลังเลื่อน": after,
            "ส่วนที่ขาด": shortfall, "เหตุผลที่ถูกตัด": reason, "ปลายทางส่วนที่ขาด": dest, "สถานะเพดาน": status,
            "ชนเพดานกลุ่มงานติดต่อกัน (ปี)": n, "ยอดสะสมเพิ่ม": added,
            "ยอดสะสมยกไป": round(carry_in - paid + added, 2), "หมายเหตุ": r.get("remark") or "",
        })
    return out


def build_summary_rows(people, settings_by_year, saved_at):
    out = []
    for fy in sorted(settings_by_year):
        rows = [p for p in people if p["ปี"] == fy]
        s = settings_by_year[fy]
        total_salary = sum(p["เงินเดือนก่อนเลื่อน"] for p in rows)
        budget = round(total_salary * (_num(s.get("total_budget_percent")) or 0) / 100, 2)
        used = sum(p["เงินที่ได้จริง"] for p in rows)
        out.append({
            "ปี": fy, "โหมดส่วนเกินเพดาน": OVERFLOW_LABELS.get(_overflow_mode(s), ""), "จำนวนคน": len(rows),
            "เงินเดือนรวม": total_salary, "วงเงิน": budget, "ใช้ไป": used, "คงเหลือ": round(budget - used, 2),
            "ถูกตัดจากเพดาน": sum(p["ส่วนที่ขาด"] for p in rows),
            "เก็บเป็นยอดสะสม": sum(p["ยอดสะสมเพิ่ม"] for p in rows),
            "จ่ายยอดสะสมเก่า": sum(p["จ่ายยอดสะสมปีนี้"] for p in rows),
            "จำนวนคนชนเพดานปีนี้": sum(1 for p in rows if p["สถานะเพดาน"] == "ชนปีนี้"),
            "จำนวนคนเกินเพดานอยู่แล้ว": sum(1 for p in rows if p["สถานะเพดาน"] == "เกินอยู่แล้ว"),
            "บันทึกล่าสุดเมื่อ": saved_at.get(fy) or "",
        })
    return out


def build_carry_ledger(saved, openings):
    """ยอดสะสมรายก้อน คิดย้อนจากประวัติ: ก้อนเกิดจากยอดยกมาจากไฟล์/ยอดสะสมเพิ่ม, จ่ายแบบก้อนเก่าก่อน (FIFO)
    ยอดยกมาจากไฟล์นำเข้าเป็นการตั้งยอดใหม่ — ก้อนเก่าที่เหลือถือว่าถูกแทนที่"""
    info = {r["emp_id"]: r for r in saved}
    events = {}
    for o in openings:
        events.setdefault(o["emp_id"], {}).setdefault(o["fiscal_year"], {})["open"] = float(o["amount"] or 0)
    for r in saved:
        ev = events.setdefault(r["emp_id"], {}).setdefault(r["fiscal_year"], {})
        ev["paid"] = float(r.get("carry_paid") or 0)
        ev["added"] = float(r.get("carry_added") or 0)
        ev["capped"] = float(r.get("capped_shortfall") or 0) > 0
    out = []
    for emp_id, by_year in events.items():
        if emp_id not in info:
            continue
        lumps = []
        for fy in sorted(by_year):
            ev = by_year[fy]
            if "open" in ev:
                for lp in lumps:
                    if lp["คงเหลือ"] > 0:
                        lp["ตัดทิ้ง"] += lp["คงเหลือ"]
                        lp["เหตุผลตัดทิ้ง"] = f"ตั้งยอดใหม่จากไฟล์นำเข้า ปี {fy}"
                        lp["คงเหลือ"] = 0.0
                if ev["open"] > 0:
                    lumps.append(_lump(info[emp_id], fy, ev["open"], "ยอดยกมาจากไฟล์นำเข้า"))
            pay = ev.get("paid", 0.0)
            for lp in lumps:
                if pay <= 0:
                    break
                take = min(lp["คงเหลือ"], pay)
                if take > 0:
                    lp["จ่ายแล้ว"] += take
                    lp["คงเหลือ"] -= take
                    lp["ปีที่จ่าย"] = ", ".join(filter(None, [lp["ปีที่จ่าย"], str(fy)]))
                    pay -= take
            if ev.get("added", 0) > 0:
                src = "ส่วนเกินเพดานกลุ่มงาน" if ev.get("capped") else "ส่วนเกินเพดานต่อคน"
                lumps.append(_lump(info[emp_id], fy, ev["added"], src))
        out.extend(lumps)
    return sorted(out, key=lambda x: (x["ตำแหน่งเลขที่"], x["ชื่อ-สกุล"], x["ปีที่เกิด"]))


def _lump(person, fy, amount, source):
    return {"ตำแหน่งเลขที่": person.get("position_no") or "", "ชื่อ-สกุล": person["full_name"], "ปีที่เกิด": fy,
            "จำนวน": amount, "ที่มา": source, "จ่ายแล้ว": 0.0, "ปีที่จ่าย": "", "ตัดทิ้ง": 0.0,
            "เหตุผลตัดทิ้ง": "", "คงเหลือ": amount}


def _write_table(ws, title, note, headers, rows, formats=None, gap=frozenset()):
    ws.cell(1, 1, title).font = Font(name=FONT, bold=True, size=12)
    if note:
        ws.cell(2, 1, note).font = Font(name=FONT, italic=True, color="595959")
    formats = formats or {}
    for c, h in enumerate(headers, 1):
        x = ws.cell(HEADER_ROW, c, h)
        x.font = Font(name=FONT, bold=True)
        x.fill = _GAP_FILL if h in gap else _HEAD_FILL
        x.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
        x.border = _BORDER
        ws.column_dimensions[get_column_letter(c)].width = max(12, min(28, len(h) + 4))
    ws.row_dimensions[HEADER_ROW].height = 42
    for i, row in enumerate(rows, HEADER_ROW + 1):
        for c, h in enumerate(headers, 1):
            x = ws.cell(i, c, row.get(h))
            x.font = Font(name=FONT)
            x.border = _BORDER
            if h in formats:
                x.number_format = formats[h]
            elif isinstance(row.get(h), float):
                x.number_format = MONEY
    ws.freeze_panes = ws.cell(HEADER_ROW + 1, 1)
    if rows:
        ws.auto_filter.ref = f"A{HEADER_ROW}:{get_column_letter(len(headers))}{HEADER_ROW + len(rows)}"


def export_full(path, app_version=""):
    """เขียนไฟล์ส่งออกแบบครบถ้วนลง path คืนจำนวนปีที่มีในไฟล์"""
    saved = db.list_saved_results_all_years()
    years = sorted({r["fiscal_year"] for r in saved})
    settings_by_year = {fy: db.get_effective_settings(fy) for fy in years}
    people = build_people_rows(saved, settings_by_year)
    summary = build_summary_rows(people, settings_by_year, db.last_saved_at_by_year())
    ledger = build_carry_ledger(saved, db.list_carry_openings())

    wb = Workbook()
    ws = wb.active
    ws.title = SHEET_PEOPLE
    year_fmt = {"ปี": "0", "ปีที่เกิด": "0"}
    _write_table(ws, "ผลรายคน — ทุกปีที่บันทึกผลไว้",
                 "หัวคอลัมน์ห้ามแก้ (ใช้อ่านกลับตอนนำเข้า) · เกณฑ์ของแต่ละปีดูชีต 'เกณฑ์ที่ใช้' · "
                 "คอลัมน์พื้นเหลือง = ระบบยังไม่เก็บ เว้นว่างไว้",
                 HEADERS_PEOPLE, people,
                 {**year_fmt, "% ที่เลื่อน": "0.00%", "% สุดท้าย": "0.00%", "อายุงาน (เดือน)": "0.0",
                  "คะแนน": "0.00", "ชนเพดานกลุ่มงานติดต่อกัน (ปี)": "0", "ตำแหน่งเลขที่": "@"},
                 gap=NOT_STORED_YET)
    ws.cell(HEADER_ROW, HEADERS_PEOPLE.index("เหตุผลที่ถูกตัด") + 1).comment = Comment(
        f"{REASON_CEILING} / {REASON_ABOVE}", "salary-raise-system")
    ws.column_dimensions["C"].width = 28
    ws.column_dimensions["D"].width = 22
    ws.column_dimensions["E"].width = 22
    ws.column_dimensions[get_column_letter(len(HEADERS_PEOPLE))].width = 40

    _write_table(wb.create_sheet(SHEET_SUMMARY), "สรุปรายปี",
                 "วงเงิน = เงินเดือนรวมทุกคน × % วงเงินของปีนั้น · คงเหลือรวมส่วนที่เหลือทิ้งจากคนชนเพดาน",
                 HEADERS_SUMMARY, summary, {**year_fmt, "จำนวนคน": "0", "จำนวนคนชนเพดานปีนี้": "0",
                                            "จำนวนคนเกินเพดานอยู่แล้ว": "0"})
    _write_table(wb.create_sheet(SHEET_CARRY), "บัญชียอดสะสมรายก้อน",
                 "คิดย้อนจากประวัติที่บันทึก: จ่ายก้อนเก่าก่อน · ยอดยกมาจากไฟล์นำเข้าถือเป็นการตั้งยอดใหม่",
                 HEADERS_CARRY, ledger, {**year_fmt, "ตำแหน่งเลขที่": "@"})

    crit = []
    groups = []
    for fy in years:
        s = settings_by_year[fy]
        for key, label, unit in CRITERIA:
            if s.get(key) is not None:
                crit.append({"ปี": fy, "รายการ": label, "ค่า": _num(s.get(key)), "หน่วย": unit})
        for g in s.get("job_group_salary_ranges") or []:
            groups.append({"ปี": fy, "รหัสกลุ่มงาน": g.get("id"), "กลุ่มงาน": g.get("label"),
                           "ขั้นต่ำ": _num(g.get("min")), "ขั้นสูง (เพดาน)": _num(g.get("max"))})
    _write_table(wb.create_sheet(SHEET_CRITERIA), "เกณฑ์ที่ใช้ (ค่าที่มีผลกับปีนั้นตอนส่งออก)", "",
                 HEADERS_CRITERIA, crit, {"ปี": "0", "ค่า": "General"})
    wb[SHEET_CRITERIA].column_dimensions["B"].width = 30
    wb[SHEET_CRITERIA].column_dimensions["D"].width = 50
    _write_table(wb.create_sheet(SHEET_GROUPS), "ตารางอัตราเงินเดือนกลุ่มงาน", "", HEADERS_GROUPS, groups,
                 {"ปี": "0"})

    meta = wb.create_sheet(SHEET_META)
    for i, (k, v) in enumerate([
        ("ประเภทไฟล์", FILE_TYPE), ("รุ่นรูปแบบไฟล์", FORMAT_VERSION), ("เวอร์ชันโปรแกรม", app_version),
        ("ปีงบที่มีในไฟล์", ", ".join(str(y) for y in years)),
        ("ส่งออกเมื่อ", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        ("หมายเหตุ", "หัวคอลัมน์ทุกชีตห้ามแก้ — โปรแกรมใช้ข้อความหัวคอลัมน์อ่านกลับตอนนำเข้า"),
    ], 1):
        meta.cell(i, 1, k).font = Font(name=FONT, bold=True)
        meta.cell(i, 2, v).font = Font(name=FONT)
    meta.column_dimensions["A"].width = 20
    meta.column_dimensions["B"].width = 70
    meta.sheet_state = "hidden"
    wb.save(path)
    return len(years)
