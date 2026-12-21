# -*- coding: utf-8 -*-
"""[v1.44.0] แม่แบบไฟล์นำเข้า (.xlsx)

- build_template()                 แม่แบบเปล่า + 3 แถวตัวอย่าง (ปุ่ม "ดาวน์โหลดแม่แบบ")
- build_template(rows, fiscal_year) ไฟล์ตั้งต้นปีถัดไป: รายชื่อจากปีที่บันทึกผลแล้ว, ค่าตอบแทน = เงินเดือนหลังเลื่อน,
                                    ยอดสะสมยกมา = ยอดยกไปของปีนั้น, คะแนนเว้นว่างให้กรอก
หัวคอลัมน์ตรงกับ DEFAULT_FIELD_PATTERNS ใน importer.py ระบบจึงจับคอลัมน์ได้เองตอนนำเข้า
"""
import io
from datetime import date, datetime

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

REQ = PatternFill("solid", fgColor="0369A1")
OPT = PatternFill("solid", fgColor="64748B")
NEW = PatternFill("solid", fgColor="B45309")
_thin = Side(style="thin", color="CBD5E1")
BORDER = Border(left=_thin, right=_thin, top=_thin, bottom=_thin)
FONT = "Sarabun"

# (หัวคอลัมน์, บังคับ?, ความกว้าง, สี, คำอธิบาย, key ในแถวข้อมูล)
COLUMNS = [
    ("ตำแหน่งเลขที่", False, 12, OPT, "ไม่บังคับ · ว่างหรือซ้ำ ระบบเลขให้ต่อเอง", "position_no"),
    ("ชื่อ-สกุล", True, 26, REQ, "บังคับ · ใช้จับคู่คนเดิมในระบบ ช่องว่างซ้ำระบบยุบให้", "full_name"),
    ("ตำแหน่ง", False, 24, OPT, "ไม่บังคับ · ใช้เดากลุ่มงานถ้าช่องกลุ่มงานว่าง", "position_title"),
    ("กลุ่มงาน", False, 16, OPT, "ไม่บังคับ · เลือกจากรายการ (ต้องตรงชื่อในหน้าตั้งค่า)", "job_group_label"),
    ("สังกัด", True, 28, REQ, "บังคับ · ยังไม่มีในระบบ จะสร้างหน่วยงานให้", "dept_name"),
    ("วันบรรจุ", True, 14, REQ, "บังคับ · ใช้นับ 8 เดือน · เช่น 1 ต.ค. 2563, 01/10/2563 หรือช่องวันที่ของ Excel", "start_date"),
    ("วันสิ้นสุดสัญญาจ้าง", False, 14, OPT, "ไม่บังคับ", "end_date"),
    ("ค่าตอบแทน", True, 14, REQ, "บังคับ · เงินเดือน ณ 1 ก.ย. (ฐานวงเงิน 4%) · ใส่ 18,000 หรือ 18000 บาท ก็ได้", "salary"),
    ("คะแนนสรุปรวม", True, 12, REQ, "บังคับ · คะแนนประเมินรวมของปี", "score"),
    ("ยอดสะสมยกมา", False, 14, NEW,
     "ไม่บังคับ · ส่วนที่ค้างจากการชนเพดานกลุ่มงาน (บาท) · ว่าง = ใช้ประวัติในระบบ · "
     "ถ้าไม่ตรงกับยอดในระบบ ระบบจะเตือนและใช้ยอดในระบบ เว้นแต่ติ๊กให้ใช้ค่าจากไฟล์ตอนนำเข้า", "carry_in"),
]
JOB_GROUP_LABELS = ["บริการ", "เทคนิคทั่วไป", "เทคนิคพิเศษ", "บริหารทั่วไป", "วิชาชีพเฉพาะ", "เชี่ยวชาญเฉพาะ", "เชี่ยวชาญพิเศษ"]

EXAMPLE_ROWS = [
    {"position_no": 101, "full_name": "นายตัวอย่าง หนึ่ง", "position_title": "นักวิชาการคลัง",
     "job_group_label": "วิชาชีพเฉพาะ", "dept_name": "สำนักตัวอย่าง", "start_date": "1 ต.ค. 2563",
     "salary": 25850, "score": 92.5},
    {"position_no": 102, "full_name": "นางสาวตัวอย่าง สอง", "position_title": "เจ้าพนักงานธุรการ",
     "job_group_label": "บริหารทั่วไป", "dept_name": "สำนักตัวอย่าง", "start_date": "01/04/2566",
     "salary": 18000, "score": 88},
    {"position_no": 103, "full_name": "นายตัวอย่าง สาม", "position_title": "พนักงานขับรถ",
     "job_group_label": "บริการ", "dept_name": "ศูนย์ตัวอย่าง", "start_date": "1 ต.ค. 2555",
     "salary": 20100, "score": 95, "carry_in": 1020},
]


def _to_date(value):
    if isinstance(value, (date, datetime)) or value in (None, ""):
        return value or None
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except ValueError:
        return value  # ข้อความแบบไทย เช่น "1 ต.ค. 2563" ปล่อยไว้ ระบบอ่านได้


def add_next_year_sheet(wb, rows, fiscal_year, job_group_labels=None, title=None):
    """[v1.45.3] เพิ่มชีตตั้งต้นปีถัดไป (หน้าตาเดียวกับแม่แบบนำเข้า) ลงในไฟล์ที่มีอยู่แล้ว เช่นไฟล์ส่งออกผล"""
    ws = wb.create_sheet(title or f"ตั้งต้นปี {fiscal_year}")
    _write_data_sheet(ws, rows, example=False, labels=job_group_labels or JOB_GROUP_LABELS)
    note = ws.cell(1, len(COLUMNS) + 2)
    note.value = (f"ชีตนี้ใช้นำเข้าเป็นปี {fiscal_year}: กรอกคะแนน (ช่องเหลือง) แล้วนำเข้า — "
                  f"ตอนนำเข้าเลือกชีต \"{ws.title}\" ให้ตรง")
    note.font = Font(name=FONT, size=11, color="B45309", bold=True)
    return ws


def build_template(rows=None, fiscal_year=None, job_group_labels=None):
    """คืน bytes ของไฟล์ .xlsx — rows=None = แม่แบบเปล่าพร้อมแถวตัวอย่าง"""
    example = rows is None
    rows = EXAMPLE_ROWS if example else rows
    labels = job_group_labels or JOB_GROUP_LABELS
    wb = Workbook()
    ws = wb.active
    ws.title = f"ข้อมูล {fiscal_year}" if fiscal_year else "ข้อมูลนำเข้า"
    _write_data_sheet(ws, rows, example, labels)
    _write_help_sheet(wb, example, fiscal_year)
    wb.active = 0
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _write_data_sheet(ws, rows, example, labels):

    ws.append([c[0] for c in COLUMNS])
    for i, (head, _req, width, fill, note, _key) in enumerate(COLUMNS, start=1):
        c = ws.cell(1, i)
        c.fill = fill
        c.font = Font(bold=True, color="FFFFFF", name=FONT, size=12)
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = BORDER
        c.comment = Comment(note, "salary-raise-system")
        ws.column_dimensions[c.column_letter].width = width
    ws.row_dimensions[1].height = 36

    for r in rows:
        values = []
        for *_x, key in COLUMNS:
            v = r.get(key)
            if key in ("start_date", "end_date"):
                v = _to_date(v)
            if key == "carry_in" and not v:
                v = None
            values.append(v)
        ws.append(values)
    last = max(2, ws.max_row)
    for row in ws.iter_rows(min_row=2, max_row=last):
        for c in row:
            c.border = BORDER
            c.font = Font(name=FONT, size=12, color="475569", italic=example)
        # แสดงปี พ.ศ. ใน Excel ภาษาไทย (ค่าในเซลล์ยังเป็นวันที่จริง นำเข้ากลับได้เหมือนเดิม)
        row[5].number_format = row[6].number_format = "[$-th-TH,107]d mmm yyyy"
        row[7].number_format = row[9].number_format = "#,##0"
        row[8].number_format = "0.00"
        if not example:
            row[8].fill = PatternFill("solid", fgColor="FEF9C3")  # ช่องคะแนนที่ต้องกรอก
    ws.freeze_panes = "C2"

    end = max(1000, last + 200)
    dv = DataValidation(type="list", formula1='"' + ",".join(labels) + '"', allow_blank=True)
    dv.error = "เลือกกลุ่มงานจากรายการ"
    ws.add_data_validation(dv)
    dv.add(f"D2:D{end}")
    score = DataValidation(type="decimal", operator="between", formula1="0", formula2="100", allow_blank=True)
    score.error = "คะแนน 0–100"
    ws.add_data_validation(score)
    score.add(f"I2:I{end}")
    for col in ("H", "J"):
        v = DataValidation(type="decimal", operator="greaterThanOrEqual", formula1="0", allow_blank=True)
        v.error = "ใส่เป็นตัวเลขบาท ≥ 0"
        ws.add_data_validation(v)
        v.add(f"{col}2:{col}{end}")



def _write_help_sheet(wb, example, fiscal_year):
    d = wb.create_sheet("คำอธิบาย")
    if example:
        title = "แม่แบบไฟล์นำเข้า — ระบบคำนวณเลื่อนค่าตอบแทนพนักงานราชการ"
        lead = 'ลบ 3 แถวตัวอย่าง (ตัวเอียงสีเทา) แล้ววางข้อมูลจริงในชีตแรก · ระบบอ่านชีตแรก · สลับลำดับคอลัมน์ได้ ระบบจับจากชื่อหัว'
    else:
        title = f"ไฟล์ตั้งต้นปีงบประมาณ {fiscal_year} (สร้างจากผลที่บันทึกของปี {fiscal_year - 1})"
        lead = ("ค่าตอบแทน = เงินเดือนหลังเลื่อนของปีก่อน · ยอดสะสมยกมา = ยอดที่ยกไปจากปีก่อน · "
                "กรอกคะแนนสรุปรวม (ช่องสีเหลือง) เพิ่ม/ลบคนได้ แล้วนำเข้าเป็นปี " + str(fiscal_year))
    d.append([title])
    d["A1"].font = Font(bold=True, size=14, name=FONT)
    d.append([lead])
    d.append([])
    d.append(["คอลัมน์", "บังคับ?", "คำอธิบาย / รูปแบบที่รับได้"])
    for c in d[4]:
        c.font = Font(bold=True, color="FFFFFF", name=FONT)
        c.fill = REQ
    for head, req, _w, _f, note, _k in COLUMNS:
        d.append([head, "บังคับ" if req else "ไม่บังคับ", note])
    d.append([])
    d.append(["สีหัวคอลัมน์:", "", "น้ำเงิน = บังคับ · เทา = ไม่บังคับ · ส้ม = ยอดสะสม"])
    d.append(["ชื่อหัวอื่นที่ระบบรู้จัก:", "",
              "ชื่อ-สกุล = ชื่อ-นามสกุล/ชื่อ · สังกัด = ส่วนงาน/หน่วยงาน · ค่าตอบแทน = เงินเดือน · "
              "คะแนน = คะแนนรวม · ยอดสะสม = ยกยอด"])
    d.append(["ปี พ.ศ. 2 หลัก:", "", "เช่น 1/10/63 ถือเป็น พ.ศ. 2563 · เลขไทย ๐–๙ ใช้ได้"])
    d.column_dimensions["A"].width = 22
    d.column_dimensions["B"].width = 11
    d.column_dimensions["C"].width = 110
    for row in d.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
            if not c.font.bold:
                c.font = Font(name=FONT)
