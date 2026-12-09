# -*- coding: utf-8 -*-
"""
app/core/tenure.py
ปีงบประมาณ + การนับอายุงาน + เกณฑ์ระยะเวลาขั้นต่ำ

แยกออกมาจาก calc.py เพราะเป็นเรื่อง "ปฏิทิน/คุณสมบัติ" ล้วนๆ ไม่เกี่ยวกับการแบ่งเงิน
ทดสอบแยกได้ และไม่ต้องอ่านโค้ดคำนวณเงินทั้งก้อนเวลาจะแก้เกณฑ์วันที่

อ้างอิง: ประกาศ คพร. เรื่อง ค่าตอบแทนของพนักงานราชการ ข้อ 7 (1)
"ต้องมีระยะเวลาในการปฏิบัติงานในรอบปีงบประมาณที่แล้วมาไม่น้อยกว่า 8 เดือน"
"""
from calendar import monthrange
from datetime import date, timedelta


def fiscal_year_range(fiscal_year_be):
    """
    คืน (วันเริ่มปีงบประมาณ, วันสิ้นปีงบประมาณ) เป็น datetime.date
    ปีงบประมาณไทย เช่น FY2566 = 1 ต.ค. 2565 - 30 ก.ย. 2566
    """
    ad_year = fiscal_year_be - 543
    return date(ad_year - 1, 10, 1), date(ad_year, 9, 30)


def _add_months(d, months):
    """บวกเดือนแบบปฏิทิน โดยหนีบวันที่ไม่ให้ล้นเดือน (31 ม.ค. + 1 เดือน = 28/29 ก.พ.)"""
    total = d.month - 1 + months
    year = d.year + total // 12
    month = total % 12 + 1
    return date(year, month, min(d.day, monthrange(year, month)[1]))


def months_between(start, end_exclusive):
    """
    จำนวนเดือน "แบบปฏิทิน" ระหว่าง start ถึง end_exclusive (ไม่นับวันสุดท้าย)
    คืนค่าเป็นทศนิยม: ส่วนจำนวนเต็มคือเดือนเต็มที่ครบจริง ส่วนเศษคือสัดส่วนวันที่เหลือ
    เทียบกับความยาวของเดือนนั้นๆ

    ทำไมไม่ใช้ (จำนวนวัน / 30.4368) แบบเดิม: เพราะทำให้ขอบเกณฑ์เพี้ยน — บรรจุ 1 ก.พ.
    ถึงสิ้นปีงบ (30 ก.ย.) คือ 8 เดือนเต็มตามปฏิทิน แต่วิธีหารค่าเฉลี่ยได้ 7.95 เดือน
    ทำให้ถูกตัดสิทธิ์ทั้งที่ครบตามระเบียบ
    """
    if end_exclusive <= start:
        return 0.0
    whole = 0
    while _add_months(start, whole + 1) <= end_exclusive:
        whole += 1
    anchor = _add_months(start, whole)
    if anchor == end_exclusive:
        return float(whole)
    nxt = _add_months(start, whole + 1)
    span = (nxt - anchor).days
    return whole + ((end_exclusive - anchor).days / span if span else 0.0)


def months_of_service_in_fy(start_date, fiscal_year_be):
    """
    จำนวนเดือนที่ปฏิบัติงานจริงภายในปีงบประมาณนั้น นับจากวันบรรจุ (หรือวันเริ่มปีงบ
    แล้วแต่ว่าอันไหนหลังกว่า) จนถึงสิ้นปีงบประมาณ โดยนับรวมวันสุดท้ายด้วย
    """
    if start_date is None:
        return 0.0
    fy_start, fy_end = fiscal_year_range(fiscal_year_be)
    effective_start = max(start_date, fy_start)
    if effective_start > fy_end:
        return 0.0
    return months_between(effective_start, fy_end + timedelta(days=1))


def is_eligible(start_date, fiscal_year_be, min_months=8):
    """ผ่านเกณฑ์ระยะเวลาขั้นต่ำหรือไม่ (ไม่รวมเกณฑ์คะแนน)"""
    if start_date is None:
        return False
    return months_of_service_in_fy(start_date, fiscal_year_be) >= min_months - 1e-9
