# -*- coding: utf-8 -*-
"""
excel_export.py
ส่งออกผลการคำนวณเป็นไฟล์ Excel รูปแบบเดียวกับ
"บัญชีรายละเอียดการเลื่อนค่าตอบแทนพนักงานราชการทั่วไป" แนบท้ายคำสั่ง
"""
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, Border, Side
from openpyxl.utils import get_column_letter


THIN = Side(style="thin")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def export_adjustment_table(rows, fiscal_year_be, out_path=None,
                             order_no="", order_date="", decimal_places=2,
                             wb=None, add_breakdown=True):
    """
    rows: list of dict (ผลลัพธ์จาก calc.build_calculation, เรียงตาม dept_name แล้ว)
          ใช้คีย์: dept_name, position_no, full_name, position_title,
                   salary_before, percent_increase, amount_increase,
                   salary_after, remark

    wb: ถ้าส่ง Workbook เข้ามา จะ "เพิ่มชีตนี้" เข้าไปในเล่มนั้นแทนการสร้างไฟล์ใหม่ (ใช้ตอน export_combined
    รวมทั้ง 2 รูปแบบไว้ในไฟล์เดียว) ถ้าไม่ส่งมา (ค่าเริ่มต้น) ยังทำงานแบบเดิมทุกอย่าง (สร้างไฟล์เดี่ยว)
    add_breakdown: ปิดได้ตอนเรียกจาก export_combined เพื่อไม่ให้ชีต "ที่มาของ %" ซ้ำ 2 ชีต (จะไปเพิ่มเอง
    แค่ครั้งเดียวหลังรวมทั้งสองรูปแบบเสร็จแล้วแทน)
    """
    decimal_places = max(0, min(6, int(decimal_places or 2)))
    pct_fmt = f"{{:.{decimal_places}f}}%"
    standalone = wb is None
    if standalone:
        wb = Workbook()
        ws = wb.active
    else:
        ws = wb.create_sheet()
    ws.title = f"เลื่อนคาตอบแทน {fiscal_year_be}"

    title_font = Font(bold=True, size=14)
    sub_font = Font(bold=True, size=11)
    header_font = Font(bold=True)

    ws.merge_cells("A1:I1")
    ws["A1"] = "บัญชีรายละเอียดการเลื่อนค่าตอบแทนพนักงานราชการทั่วไป"
    ws["A1"].font = title_font
    ws["A1"].alignment = Alignment(horizontal="center")

    ws.merge_cells("A2:I2")
    ws["A2"] = f"(ประจำปีงบประมาณ พ.ศ. {fiscal_year_be})"
    ws["A2"].font = sub_font
    ws["A2"].alignment = Alignment(horizontal="center")

    ws.merge_cells("A3:I3")
    ws["A3"] = f"แนบท้ายคำสั่ง ที่ {order_no or '.........'} ลงวันที่ {order_date or '.........'}"
    ws["A3"].alignment = Alignment(horizontal="center")

    headers = [
        "ที่", "ตำแหน่งเลขที่", "ชื่อ-สกุล", "ตำแหน่ง",
        "ค่าตอบแทนก่อนเลื่อน (บาท)", "ร้อยละที่ได้เลื่อน", "คิดเป็นเงิน (บาท)",
        f"ค่าตอบแทน ณ 1 ต.ค. {fiscal_year_be}", "หมายเหตุ",
    ]
    header_row = 5
    for col, h in enumerate(headers, start=1):
        c = ws.cell(row=header_row, column=col, value=h)
        c.font = header_font
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = BORDER

    r = header_row + 1
    idx = 1
    current_dept = None
    total_before = total_amount = total_after = 0

    for row in rows:
        dept = row.get("dept_name") or ""
        if dept != current_dept:
            ws.merge_cells(f"A{r}:I{r}")
            c = ws.cell(row=r, column=1, value=dept)
            c.font = Font(bold=True)
            current_dept = dept
            r += 1

        values = [
            idx,
            row.get("position_no", ""),
            row.get("full_name", ""),
            row.get("position_title", ""),
            row.get("salary_before", 0),
            # ใช้ percent_final (ตรงกับ amount_increase หลังปัดขึ้นหลักสิบจริง) ไม่ใช่ percent_increase
            # (ค่าที่ใช้จัดลำดับ/ตรวจสอบความยุติธรรมภายใน อาจมีเศษต่างจากเงินจริงเล็กน้อยเพราะยังไม่ผูก
            # กับการปัดเศษโดยตั้งใจ) — เอกสารทางการต้องให้ % ตรงกับเงินที่จ่ายจริงเป๊ะ กันโดนถามว่าทำไม
            # ตัวเลขในเอกสารไม่ตรงกับเงินที่ระบุในบรรทัดถัดมา
            pct_fmt.format(_shown_pct(row)),
            row.get("amount_increase", 0),
            row.get("salary_after", 0),
            row.get("remark", ""),
        ]
        for col, v in enumerate(values, start=1):
            c = ws.cell(row=r, column=col, value=v)
            c.border = BORDER
            if col in (5, 7, 8):
                c.number_format = "#,##0"
                c.alignment = Alignment(horizontal="right")
            elif col in (1, 6):
                c.alignment = Alignment(horizontal="center")
        total_before += row.get("salary_before", 0) or 0
        total_amount += row.get("amount_increase", 0) or 0
        total_after += row.get("salary_after", 0) or 0
        idx += 1
        r += 1

    # แถวรวม
    ws.merge_cells(f"A{r}:D{r}")
    c = ws.cell(row=r, column=1, value="รวม")
    c.font = Font(bold=True)
    c.alignment = Alignment(horizontal="center")
    for col, val in [(5, total_before), (7, total_amount), (8, total_after)]:
        c = ws.cell(row=r, column=col, value=val)
        c.font = Font(bold=True)
        c.number_format = "#,##0"
        c.border = BORDER

    widths = [6, 14, 26, 22, 16, 12, 14, 18, 22]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w

    if add_breakdown:
        _add_breakdown_sheet(wb, rows, fiscal_year_be, decimal_places)

    if standalone:
        wb.save(out_path)
    return out_path


# ---------- คอลัมน์ที่เลือกได้เอง (รูปแบบคล้ายบัญชีข้าราชการ) ----------
# แต่ละคอลัมน์ A-Q ผู้ใช้เลือกได้จากหน้าเว็บว่าจะดึงค่าจากฟิลด์ไหน (หรือเว้นว่างไว้ตั้งใจ)
# ฟิลด์ที่มีให้เลือก = สิ่งที่ระบบพนักงานราชการมีข้อมูลจริงเท่านั้น (ดู FIELD_LABELS ด้านล่าง
# สำหรับชื่อที่โชว์ในหน้าตั้งค่า) ฟิลด์ที่ระบบไม่เก็บข้อมูล (เลขบัตร ปชช., ระดับ, ขั้นเงินเดือน ฯลฯ)
# ไม่มีในลิสต์นี้ตั้งแต่ต้น เพราะไม่มีอะไรให้ดึงจริง — เลือกได้แค่ "เว้นว่าง" สำหรับคอลัมน์เหล่านั้น

def _f_blank(row, ctx):
    return None


def _f_zero(row, ctx):
    return 0 if ctx["eligible"] else None


def _f_seq(row, ctx):
    return ctx["seq"]


def _f_percent(row, ctx):
    return row.get("percent_increase", 0) if ctx["eligible"] else None


def _shown_pct(row):
    """[v1.42.2] % ที่ใส่ในเอกสาร: ปกติ = percent_final (ตรงกับเงินจริง) ยกเว้นคนชนเพดานในโหมด
    "แสดง % เต็มก่อนชนเพดาน" = percent_display (ส่วนที่เกินหักเก็บสะสม ดูหมายเหตุ)"""
    if row.get("percent_display") is not None:
        return row["percent_display"]
    return row.get("percent_final", row.get("percent_increase", 0)) or 0


def _f_percent_final(row, ctx):
    # % คำนวณย้อนกลับจากเงินที่ได้รับจริงหลังปัดขึ้นหลักสิบแล้ว (ดู calc.py: _apply_plan) — เหมาะกับ
    # เอกสารราชการที่ต้องให้ % ตรงกับเงินจริงเป๊ะ ต่างจาก percent_increase ที่อาจมีเศษต่างจากเงินจริง
    # เล็กน้อยเพราะยังไม่ผูกกับการปัดเศษ (คงไว้แบบนั้นเพื่อรักษาการจัดลำดับตามคะแนนให้ถูกต้องเสมอ)
    return _shown_pct(row) if ctx["eligible"] else None


def _f_amount_raw(row, ctx):
    if not ctx["eligible"]:
        return None
    return row.get("amount_increase_raw") or row.get("amount_increase", 0) or 0


def _f_amount_final_raw(row, ctx):
    # จำนวนเงินที่คำนวณได้จาก percent_final (% สุดท้ายที่ตรงกับเงินจริง หลังปัดลง — ดู _f_percent_final)
    # คูณเงินเดือน — ใช้คู่กับคอลัมน์ "ร้อยละของการเลื่อน" เมื่อคอลัมน์นั้นแมปเป็น percent_final ด้วย กัน
    # เอกสารโชว์ % กับจำนวนเงินที่ "คำนวณได้" ไม่สอดคล้องกัน (เช่น % บอก 5.31% แต่จำนวนเงินที่คำนวณได้ยัง
    # เป็นเลขจากสูตรเก่า/percent_base ซึ่งคือคนละตัวเลขกัน คูณกลับไม่ตรงกับ % ที่แสดงข้างๆ)
    if not ctx["eligible"]:
        return None
    salary = row.get("salary_before", 0) or 0
    pct_final = _shown_pct(row)  # [v1.42.2] คู่กับ % ที่แสดงจริงในเอกสาร (โหมด % เต็ม = % ก่อนชนเพดาน)
    return round(salary * pct_final / 100, 2)


def _f_amount(row, ctx):
    if not ctx["eligible"]:
        return None
    return row.get("amount_increase", 0) or 0


def _f_job_group_max(row, ctx):
    rng = ctx["job_group_lookup"].get(row.get("job_group") or "")
    return rng["max"] if rng else None


def _f_job_group_min(row, ctx):
    rng = ctx["job_group_lookup"].get(row.get("job_group") or "")
    return rng["min"] if rng else None


def _f_job_group_label(row, ctx):
    rng = ctx["job_group_lookup"].get(row.get("job_group") or "")
    return rng["label"] if rng else ""


FIELD_GETTERS = {
    "blank": _f_blank,
    "seq_no": _f_seq,
    "full_name": lambda row, ctx: row.get("full_name", ""),
    "dept_name": lambda row, ctx: row.get("dept_name", ""),
    "position_no": lambda row, ctx: row.get("position_no", ""),
    "position_title": lambda row, ctx: row.get("position_title", ""),
    "salary_before": lambda row, ctx: row.get("salary_before", 0) or 0,
    "salary_after": lambda row, ctx: row.get("salary_after", 0) or 0,
    "percent_increase": _f_percent,
    "percent_final": _f_percent_final,
    "amount_increase_raw": _f_amount_raw,
    "amount_final_raw": _f_amount_final_raw,
    "amount_increase": _f_amount,
    "amount_zero": _f_zero,  # ช่องที่อยากให้เป็น 0 เสมอตอนเข้าเกณฑ์ (เช่น เงินตอบแทนฯ ที่ไม่มีจริง) แต่ว่างถ้าไม่เข้าเกณฑ์
    "final_score": lambda row, ctx: row.get("final_score", None),
    "months_worked": lambda row, ctx: row.get("months_worked", None),
    "grade_label": lambda row, ctx: row.get("grade_label", ""),
    "remark": lambda row, ctx: row.get("remark", ""),
    "job_group_label": _f_job_group_label,  # ชื่อกลุ่มงาน เช่น "บริหารทั่วไป" — ต้องตั้ง job_group ของพนักงานที่หน้า "พนักงาน" ก่อน
    "job_group_max": _f_job_group_max,      # เงินเดือนขั้นสูงของกลุ่มงานนั้น (จากตารางที่หน้าตั้งค่า)
    "job_group_min": _f_job_group_min,      # เงินเดือนขั้นต่ำของกลุ่มงานนั้น
}

FIELD_LABELS = {
    "blank": "(เว้นว่าง)",
    "seq_no": "ลำดับที่ (นับอัตโนมัติ 1, 2, 3, ...)",
    "full_name": "ชื่อ-สกุล",
    "dept_name": "สังกัด/หน่วยงาน",
    "position_no": "ตำแหน่งเลขที่",
    "position_title": "ชื่อตำแหน่ง",
    "salary_before": "เงินเดือนก่อนเลื่อน",
    "salary_after": "เงินเดือนหลังเลื่อน",
    "percent_increase": "% ที่เลื่อน",
    "percent_final": "% สุดท้าย (ตรงกับเงินจริง — เอาไปกรอกเอกสาร)",
    "amount_increase_raw": "จำนวนเงินก่อนปัดเศษ",
    "amount_final_raw": "จำนวนเงินที่คำนวณได้ (จาก % สุดท้าย)",
    "amount_increase": "จำนวนเงินหลังปัดเศษ (ที่ได้รับจริง)",
    "amount_zero": "0 เสมอถ้าเข้าเกณฑ์ (ว่างถ้าไม่เข้าเกณฑ์)",
    "final_score": "คะแนนสรุปรวม",
    "months_worked": "อายุงาน (เดือน)",
    "grade_label": "ผลการประเมิน (ข้อความ เช่น ดีเด่น)",
    "remark": "หมายเหตุ",
    "job_group_label": "ชื่อกลุ่มงานของพนักงาน (บริการ/เทคนิค/บริหารทั่วไป ฯลฯ)",
    "job_group_max": "เงินเดือนขั้นสูงของกลุ่มงาน (จากตารางในหน้าตั้งค่า)",
    "job_group_min": "เงินเดือนขั้นต่ำของกลุ่มงาน (จากตารางในหน้าตั้งค่า)",
}

# คอลัมน์ A-Q พร้อมหัวตาราง (คงที่ ไม่ให้แก้ เพราะเป็นรูปแบบเอกสารราชการ) + field เริ่มต้น
# ผู้ใช้ปรับได้แค่ "field" ต่อคอลัมน์ ผ่าน column_map พารามิเตอร์ (list ของ field id ยาว 17 ช่อง)
CIVIL_SERVICE_COLUMNS = [
    {"header": "เลขประจำตัว\nประชาชน", "default_field": "blank"},
    {"header": "ชื่อ-นามสกุล", "default_field": "full_name"},
    {"header": "เลขตำแหน่ง", "default_field": "position_no"},
    {"header": "ชื่อตำแหน่ง", "default_field": "position_title"},
    {"header": "ระดับ\nตำแหน่ง", "default_field": "blank"},
    {"header": "เงินเดือน\n(บาท)", "default_field": "salary_before"},
    {"header": "เงินเดือนสูงสุด\nแต่ละประเภทฯ", "default_field": "job_group_max"},
    {"header": "ฐานในการ\nคำนวณ (บาท)", "default_field": "blank"},
    {"header": "ร้อยละของ\nการประเมิน", "default_field": "blank"},
    {"header": "ร้อยละของ\nการเลื่อน", "default_field": "percent_final"},
    {"header": "จำนวนเงินที่\nคำนวณได้", "default_field": "amount_final_raw"},
    {"header": "เงินเดือน", "default_field": "amount_increase", "group": "จำนวนเงินที่ได้รับการเลื่อนจริง (บาท)"},
    {"header": "เงินตอบแทนฯ", "default_field": "amount_zero", "group": "จำนวนเงินที่ได้รับการเลื่อนจริง (บาท)"},
    {"header": "รวม", "default_field": "amount_increase", "group": "จำนวนเงินที่ได้รับการเลื่อนจริง (บาท)"},
    {"header": "เงินเดือน\nหลังเลื่อน (บาท)", "default_field": "salary_after"},
    {"header": "ผลการ\nประเมิน", "default_field": "grade_label"},
    {"header": "หมายเหตุ", "default_field": "remark"},
]

DEFAULT_CIVIL_SERVICE_COLUMN_MAP = [c["default_field"] for c in CIVIL_SERVICE_COLUMNS]


def export_civil_service_style(rows, fiscal_year_be, out_path=None, org_name="",
                                total_budget=0, order_no="", order_date="",
                                column_map=None, job_group_ranges=None, decimal_places=2,
                                wb=None, add_breakdown=True):
    """
    ส่งออกในรูปแบบหน้าตาคล้าย "บัญชีเลื่อนเงินเดือนข้าราชการพลเรือนสามัญ" (2 แถวหัวตาราง,
    17 คอลัมน์คงที่ตามแบบฟอร์มราชการ) — แต่ตัวเลขยังคำนวณด้วยสูตร "พนักงานราชการ" เดิมทั้งหมด
    (ไม่มีแนวคิดระดับ/ขั้นเงินเดือน/เงินตอบแทนพิเศษจริง)

    column_map: list ของ field id ยาว 17 ช่อง (ดู FIELD_GETTERS/FIELD_LABELS ด้านบน) — ผู้ใช้
    เลือกเองจากหน้าเว็บว่าแต่ละคอลัมน์จะดึงค่าจากฟิลด์ไหน หรือเว้นว่างไว้ (field="blank")
    ไม่ระบุ = ใช้ DEFAULT_CIVIL_SERVICE_COLUMN_MAP

    wb/add_breakdown: เหมือนกับใน export_adjustment_table — ใช้ตอนรวมทั้ง 2 รูปแบบไว้ไฟล์เดียว
    (export_combined) ไม่ใช้ตอนเรียกแบบเดี่ยว
    """
    decimal_places = max(0, min(6, int(decimal_places or 2)))
    pct_number_format = "0" if decimal_places == 0 else "0." + ("0" * decimal_places)
    pct_fmt = f"{{:.{decimal_places}f}}%"
    column_map = list(column_map) if column_map else list(DEFAULT_CIVIL_SERVICE_COLUMN_MAP)
    if len(column_map) != len(CIVIL_SERVICE_COLUMNS):
        # กัน mapping ที่ผู้ใช้ส่งมาผิดจำนวนคอลัมน์ (เช่น เวอร์ชันเก่าค้างอยู่) — กลับไปใช้ค่าเริ่มต้น
        column_map = list(DEFAULT_CIVIL_SERVICE_COLUMN_MAP)

    standalone = wb is None
    if standalone:
        wb = Workbook()
        ws = wb.active
    else:
        ws = wb.create_sheet()
    ws.title = f"แบบข้าราชการ {fiscal_year_be}"

    title_font = Font(bold=True, size=14)
    sub_font = Font(bold=True, size=11)
    header_font = Font(bold=True)

    n_cols = len(CIVIL_SERVICE_COLUMNS)
    last_col_letter = get_column_letter(n_cols)

    ws.merge_cells(f"A1:{last_col_letter}1")
    ws["A1"] = "บัญชีรายละเอียดการเลื่อนค่าตอบแทนพนักงานราชการทั่วไป"
    ws["A1"].font = title_font
    ws["A1"].alignment = Alignment(horizontal="center")

    ws.merge_cells(f"A2:{last_col_letter}2")
    ws["A2"] = f"(ประจำปีงบประมาณ พ.ศ. {fiscal_year_be})"
    ws["A2"].font = sub_font
    ws["A2"].alignment = Alignment(horizontal="center")

    ws.merge_cells(f"A3:{last_col_letter}3")
    ws["A3"] = f"ของ {org_name}" if org_name else \
        f"แนบท้ายคำสั่ง ที่ {order_no or '.........'} ลงวันที่ {order_date or '.........'}"
    ws["A3"].alignment = Alignment(horizontal="center")

    # หัวตาราง 2 แถว (แถว 5-6) — คอลัมน์ที่มี "group" (เดิมคือ L-N เงินเดือน/เงินตอบแทนฯ/รวม) จะมีหัวข้อ
    # ร่วมกันในแถวบน (merge แนวนอนข้ามคอลัมน์ในกลุ่มเดียวกัน) แล้วแยกหัวข้อย่อยในแถวล่าง
    #
    # v1.38.26: คอลัมน์อื่น (ไม่มี group) เดิม merge 2 แถวเป็นช่องเดียวแล้วใส่ข้อความ 2 บรรทัดด้วย "\n"
    # ในเซลล์เดียว — เปลี่ยนตามไฟล์ต้นแบบจริงที่ผู้ใช้ส่งมาเทียบ (ออกจากระบบราชการอีกระบบหนึ่ง) ซึ่ง
    # "ไม่ merge คอลัมน์พวกนี้เลย" แต่แยกข้อความเป็นคนละแถวจริง ๆ (บรรทัดบนแถว 5, บรรทัดล่างแถว 6 คนละ
    # เซลล์ ไม่ใช่ \n ในเซลล์เดียว) — ปัญหาของแบบเดิมคือถ้าระบบปลายทางอ่านค่าเซลล์ตรง ๆ ทีละแถว (ไม่รองรับ
    # merged cell หรือคาดหวังให้ทุกแถวมีข้อความ) แถว 6 ของคอลัมน์เหล่านี้จะว่างเปล่า (เพราะถูก merge ไป
    # รวมกับแถว 5 แล้ว ค่าจริงอยู่ที่ A5 ไม่ใช่ A6) ทำให้ดูเหมือน "ข้อความหายไป" ตอนเอาไปใช้กับระบบอื่น
    header_row = 5
    col = 1
    while col <= n_cols:
        spec = CIVIL_SERVICE_COLUMNS[col - 1]
        group = spec.get("group")
        if group:
            c2 = col
            while c2 < n_cols and CIVIL_SERVICE_COLUMNS[c2].get("group") == group:
                c2 += 1
            # v1.38.27: เดิม merge แนวนอนข้ามคอลัมน์ในกลุ่มเดียวกัน (เช่น L5:N5) — ผู้ใช้ยืนยันว่าไฟล์
            # ต้นแบบไม่ merge cell เลยแม้แต่จุดนี้ (เช็คแล้ว merged_cells ของไฟล์ต้นแบบว่างเปล่าทั้งไฟล์)
            # ตัดการ merge ออก ใส่ข้อความหัวข้อกลุ่มไว้ที่คอลัมน์แรกของกลุ่มเฉยๆ คอลัมน์ที่เหลือในกลุ่ม
            # เว้นว่างในแถวนี้ ตรงกับพฤติกรรมไฟล์ต้นแบบเป๊ะ
            cell = ws.cell(row=header_row, column=col, value=group)
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            for cc in range(col, c2 + 1):
                ws.cell(row=header_row, column=cc).border = BORDER
                sub = ws.cell(row=header_row + 1, column=cc, value=CIVIL_SERVICE_COLUMNS[cc - 1]["header"])
                sub.font = header_font
                sub.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                sub.border = BORDER
            col = c2 + 1
        else:
            # แยกข้อความเป็น 2 แถวจริง ไม่ merge แนวตั้ง — บรรทัดบน (ก่อน \n ถ้ามี) ไปแถว header_row
            # บรรทัดล่าง (หลัง \n ถ้ามี ไม่งั้นเว้นว่าง) ไปแถว header_row+1 ตรงกับโครงสร้างไฟล์ต้นแบบ
            line1, _, line2 = spec["header"].partition("\n")
            top = ws.cell(row=header_row, column=col, value=line1)
            top.font = header_font
            top.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            top.border = BORDER
            bottom = ws.cell(row=header_row + 1, column=col, value=line2 or None)
            bottom.font = header_font
            bottom.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            bottom.border = BORDER
            col += 1

    job_group_lookup = {r["id"]: r for r in (job_group_ranges or [])}

    r = header_row + 2
    total_before = total_used = total_after = 0
    for i, row in enumerate(rows, start=1):
        salary_before = row.get("salary_before", 0) or 0
        salary_after = row.get("salary_after", 0) or 0
        eligible = row.get("eligible", True)
        ctx = {"eligible": eligible, "seq": i, "job_group_lookup": job_group_lookup}

        for c_idx, field in enumerate(column_map, start=1):
            getter = FIELD_GETTERS.get(field, _f_blank)
            v = getter(row, ctx)
            cell = ws.cell(row=r, column=c_idx, value=v)
            cell.border = BORDER
            if field in ("salary_before", "salary_after", "amount_increase_raw", "amount_final_raw",
                         "amount_increase", "amount_zero", "final_score",
                         "job_group_max", "job_group_min"):
                if v is not None:
                    cell.number_format = "#,##0"
                cell.alignment = Alignment(horizontal="right")
            elif field in ("percent_increase", "percent_final"):
                if v is not None:
                    cell.number_format = pct_number_format
                cell.alignment = Alignment(horizontal="right")
            elif field in ("seq_no", "months_worked"):
                cell.alignment = Alignment(horizontal="center")

        total_before += salary_before
        total_after += salary_after
        # ใช้ amount_increase จริง (ไม่ขึ้นกับว่า column ไหนถูกเลือกโชว์) สำหรับยอดรวมท้ายตาราง
        total_used += (row.get("amount_increase", 0) or 0) if eligible else 0
        r += 1

    total_col = n_cols - 3 if n_cols >= 4 else 1  # ตำแหน่งคอลัมน์ label ยอดรวม (เดิมคือคอลัมน์ N)
    value_col = total_col + 1
    r += 1
    ws.cell(row=r, column=total_col, value="รวมเงินที่ใช้เลื่อนเงินเดือน").font = Font(bold=True)
    ws.cell(row=r, column=value_col, value=total_used).number_format = "#,##0.00"
    r += 1
    ws.cell(row=r, column=total_col, value="กรอบวงเงินที่ได้รับจัดสรร").font = Font(bold=True)
    ws.cell(row=r, column=value_col, value=total_budget).number_format = "#,##0.00"
    r += 1
    ws.cell(row=r, column=total_col, value="คงเหลือ").font = Font(bold=True)
    ws.cell(row=r, column=value_col, value=round(total_budget - total_used, 2)).number_format = "#,##0.00"

    ws.cell(row=r + 2, column=1,
            value="หมายเหตุ: ไฟล์นี้ใช้สูตรคำนวณและเพดานตามระเบียบพนักงานราชการเดิมทั้งหมด "
                  "จัดหน้าตาให้คล้ายแบบฟอร์มข้าราชการพลเรือนสามัญเท่านั้น คอลัมน์และค่าที่แสดงเลือกเองได้ "
                  "ที่หน้าตั้งค่าก่อนส่งออก").font = Font(italic=True, size=9)

    default_widths = [14, 24, 12, 22, 10, 11, 12, 12, 10, 10, 11, 11, 11, 11, 12, 10, 16]
    for i in range(n_cols):
        w = default_widths[i] if i < len(default_widths) else 14
        ws.column_dimensions[get_column_letter(i + 1)].width = w

    if add_breakdown:
        _add_breakdown_sheet(wb, rows, fiscal_year_be, decimal_places)
    if standalone:
        wb.save(out_path)
    return out_path


def export_combined(rows, fiscal_year_be, out_path, order_no="", order_date="",
                     decimal_places=2, org_name="", total_budget=0,
                     column_map=None, job_group_ranges=None):
    """
    ส่งออกทั้ง 2 รูปแบบไว้ในไฟล์เดียวกัน คนละชีต — ไม่ต้องให้ผู้ใช้เลือกก่อนว่าจะเอารูปแบบไหน (เดิมมี
    dropdown ให้เลือก "standard" หรือ "civil_service_style" อย่างใดอย่างหนึ่ง) เอาไปทั้งคู่เลยในไฟล์เดียว
    ชื่อชีต: "เลื่อนคาตอบแทน <ปี>" (รูปแบบเดิม/standard) และ "แบบข้าราชการ <ปี>" (คล้ายบัญชีข้าราชการ)
    ตามด้วยชีต "ที่มาของ %" ท้ายสุด (เหมือนตอนส่งออกแยกไฟล์ แค่รวมไว้ที่เดียวไม่ให้ซ้ำ 2 ชีต)
    """
    wb = Workbook()
    default_sheet = wb.active  # ชีตว่างเปล่าที่ Workbook() สร้างมาให้อัตโนมัติ ลบทิ้งตอนท้ายหลังมีชีตจริงแล้ว

    export_adjustment_table(
        rows, fiscal_year_be, order_no=order_no, order_date=order_date,
        decimal_places=decimal_places, wb=wb, add_breakdown=False,
    )
    export_civil_service_style(
        rows, fiscal_year_be, org_name=org_name, total_budget=total_budget,
        order_no=order_no, order_date=order_date, column_map=column_map,
        job_group_ranges=job_group_ranges, decimal_places=decimal_places,
        wb=wb, add_breakdown=False,
    )
    _add_breakdown_sheet(wb, rows, fiscal_year_be, decimal_places)

    wb.remove(default_sheet)
    wb.active = 0  # ให้ Excel เปิดมาที่ชีตแรกจริง (รูปแบบเดิม) ไม่ใช่ชีตว่างที่เพิ่งลบไป
    wb.save(out_path)
    return out_path


def _add_breakdown_sheet(wb, rows, fiscal_year_be, decimal_places=2):
    """ชีตที่ 2: ที่มาของ % แต่ละคน (เกณฑ์ + ส่วนที่ปันจากวงเงินคงเหลือ)

    แยกไว้คนละชีตโดยตั้งใจ — ชีตแรกต้องคงรูปแบบ "บัญชีรายละเอียดแนบท้ายคำสั่ง"
    ตามเอกสารราชการเป๊ะๆ ห้ามเพิ่มคอลัมน์ ส่วนชีตนี้ไว้ใช้ตอนชี้แจง/ตรวจทานภายใน

    เรียงคอลัมน์เป็นคู่ๆ ระหว่าง "% -> เงินที่มาจาก % นั้น" ติดกันเสมอ (% ที่ระบบเสนอ+เงินก่อนปัด เป็นคู่
    หนึ่ง, % สุดท้าย+เงินตาม % สุดท้าย เป็นอีกคู่) กันสับสนว่าจำนวนเงินคอลัมน์ไหนมาจาก % คอลัมน์ไหน —
    ปัญหาเดิม (ก่อน v1.37.37) คือ "% สุดท้าย" ในชีตนี้ยังผูกกับ percent_increase ค้างอยู่ ไม่ใช่
    percent_final (ค่าที่แก้ให้ตรงกับเงินจริงแล้วในชีตอื่น) ทำให้สองชีตไม่สอดคล้องกัน
    """
    decimal_places = max(0, min(6, int(decimal_places or 2)))
    pct_fmt = f"{{:.{decimal_places}f}}%"
    ws = wb.create_sheet("ที่มาของการคำนวณ")
    ws["A1"] = f"ที่มาของ % การเลื่อนค่าตอบแทน (ปีงบประมาณ พ.ศ. {fiscal_year_be})"
    ws["A1"].font = Font(bold=True, size=12)
    ws["A2"] = ("% ตามเกณฑ์ = % จากสูตรล้วนๆ ตามวิธีที่เลือก · % ที่ระบบเสนอ = ค่าที่ใช้จริง (เท่ากับ % "
                "ตามเกณฑ์ ถ้าไม่ได้ปรับมือ) · % สุดท้าย = % คำนวณย้อนกลับจากเงินที่จ่ายจริงหลังปัดขึ้น "
                "หลักสิบแล้ว (เอาไปกรอกเอกสารได้ตรงเป๊ะ) — คอลัมน์เงินที่อยู่ติดกับแต่ละ % คือเงินที่คำนวณ "
                "จาก % นั้นโดยตรง")

    headers = ["ชื่อ-สกุล", "คะแนน", "เงินเดือนก่อนเลื่อน", "% ตามเกณฑ์",
               "% ที่ระบบเสนอ", "เงินก่อนปัด", "% สุดท้าย", "เงินตาม % สุดท้าย",
               "เงินหลังปัด (ROUNDUP)", "ส่วนต่างจากการปัด", "หมายเหตุ"]
    # [v1.42.0] คอลัมน์ยอดสะสม โชว์เฉพาะเมื่อมีใครมียอดสะสมจริง (ไม่งั้นชีตหน้าตาเหมือนเดิม)
    carry_keys = ("carry_in", "carry_paid", "carry_added", "carry_out")
    has_carry = any(float(row.get(k) or 0) for row in rows for k in carry_keys)
    if has_carry:
        headers[-1:-1] = ["ยอดสะสมยกมา", "จ่ายยอดสะสมปีนี้", "สะสมเพิ่มปีนี้", "ยอดสะสมยกไป"]
    # [v1.46.0] สถิติ "ควรได้แต่ติดเพดานกลุ่มงาน" (ควรได้ตามผลประเมิน / ขาด) — โชว์เฉพาะเมื่อมีคนติดเพดาน
    has_capped = any(float(row.get("capped_shortfall") or 0) > 0 for row in rows)
    if has_capped:
        headers[-1:-1] = ["ควรได้ตามผลประเมิน (ก่อนชนเพดาน)", "ขาดเพราะเพดานกลุ่มงาน"]
    money_from = 12 if (has_carry or has_capped) else None
    for col, h in enumerate(headers, start=1):
        c = ws.cell(row=4, column=col, value=h)
        c.font = Font(bold=True)
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = BORDER

    r = 5
    for row in rows:
        salary = row.get("salary_before", 0) or 0
        # [v1.42.2] คนชนเพดาน: "% ตามเกณฑ์" = % ก่อนชนเพดาน (ตรวจย้อนได้ว่าเดิมควรได้เท่าไร)
        pct_base = row.get("percent_before_cap") if row.get("percent_before_cap") is not None else (row.get("percent_base", 0) or 0)
        pct_proposed = row.get("percent_increase", 0) or 0
        pct_final = row.get("percent_final", 0) or 0
        raw_from_proposed = salary * pct_proposed / 100  # จับคู่กับ "% ที่ระบบเสนอ" ตรงๆ
        amount_from_final = salary * pct_final / 100     # จับคู่กับ "% สุดท้าย" ตรงๆ
        amount = row.get("amount_increase", 0) or 0
        values = [
            row.get("full_name", ""),
            row.get("final_score", 0),
            salary,
            pct_fmt.format(pct_base),
            pct_fmt.format(pct_proposed),
            round(raw_from_proposed, 2),
            pct_fmt.format(pct_final),
            round(amount_from_final, 2),
            amount,
            round(amount - raw_from_proposed, 2),
            row.get("remark", ""),
        ]
        if has_carry:
            values[-1:-1] = [float(row.get(k) or 0) for k in carry_keys]
        if has_capped:
            gap = float(row.get("capped_shortfall") or 0)
            values[-1:-1] = [float(row.get("amount_before_cap") or 0) if gap > 0 else None, gap or None]
        for col, v in enumerate(values, start=1):
            c = ws.cell(row=r, column=col, value=v)
            c.border = BORDER
            if money_from and money_from <= col < len(values):
                c.number_format = "#,##0"
                c.alignment = Alignment(horizontal="right")
            elif col in (3, 6, 8, 9, 10):
                c.number_format = "#,##0.00" if col in (6, 8, 10) else "#,##0"
                c.alignment = Alignment(horizontal="right")
            elif col in (2, 4, 5, 7):
                c.alignment = Alignment(horizontal="center")
        r += 1

    widths = ([26, 10, 18, 14, 16, 14, 12, 16, 18, 14] + ([14, 14, 14, 14] if has_carry else [])
              + ([18, 16] if has_capped else []) + [30])
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    return ws
