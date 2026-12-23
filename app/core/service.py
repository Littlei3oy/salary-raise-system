# -*- coding: utf-8 -*-
"""
app/core/service.py
ชั้นเชื่อมระหว่าง db กับ calc — ประกอบข้อมูลจากฐานข้อมูลให้อยู่ในรูปที่ calc ใช้ได้

มีไว้เพื่อให้ route handler เหลือแค่ "รับ request -> เรียก service -> คืน response"
ตามกติกาว่า business logic ต้องไม่อยู่ใน route (เดิม /api/calculate ประกอบข้อมูล
เองยาว ~25 บรรทัดใน handler ทำให้เอา logic ไปใช้จาก CLI/เทสตรงๆ ไม่ได้)

โมดูลนี้ยังคงไม่รู้จัก FastAPI/HTTP ใดๆ
"""
from datetime import datetime

from app.core import calc, db


def _parse_date(value):
    if not value:
        return None
    return datetime.strptime(value, "%Y-%m-%d").date()


def load_employee_rows(fiscal_year):
    """ดึงพนักงานที่ยังทำงานอยู่ + เงินเดือนก่อนเลื่อน + คะแนนรวมของปีนั้น
    final_score = None หมายถึงยังไม่เคยกรอกคะแนนเลย (ต่างจากกรอกแล้วได้ 0)"""
    rows = []
    for e in db.list_employees_for_fiscal_year(fiscal_year, active_only=True):
        rows.append({
            "emp_id": e["emp_id"],
            "full_name": e["full_name"],
            "position_no": e["position_no"] or "",
            "position_title": e["position_title"] or "",
            "dept_name": e["dept_name"] or "",
            "job_group": e["job_group"] or "",
            "start_date": _parse_date(e["start_date"]),
            "salary_before": db.get_salary_before(e["emp_id"], fiscal_year),
            "final_score": db.get_final_score(e["emp_id"], fiscal_year),
            "carry_in": db.get_carry_balance(e["emp_id"], fiscal_year),  # [v1.42.0]
        })
    return rows


def calculate(fiscal_year, decimal_places=2, method="rank", custom_shape="balanced", custom_top_pct=None,
              custom_topup_mode=None, custom_floor_ratio=None, custom_rank_step=None):
    """คำนวณทั้งตารางสำหรับปีงบประมาณหนึ่ง คืน (results, summary)
    raise ValueError ถ้ายังไม่มีพนักงานในระบบ (ให้ route แปลงเป็น HTTP error เอง)"""
    employees = load_employee_rows(fiscal_year)
    if not employees:
        raise ValueError("ยังไม่มีข้อมูลพนักงาน กรุณาเพิ่มพนักงานก่อน")

    db.ensure_fiscal_year_settings(fiscal_year)
    settings = db.get_effective_settings(fiscal_year)
    results, summary = calc.build_calculation(
        employees, fiscal_year, settings, decimal_places=decimal_places, method=method,
        custom_shape=custom_shape, custom_top_pct=custom_top_pct, custom_topup_mode=custom_topup_mode,
        custom_floor_ratio=custom_floor_ratio, custom_rank_step=custom_rank_step,
    )
    summary["settings_used"] = settings
    for r in results:
        r.pop("start_date", None)  # date object ส่งเป็น JSON ตรงๆ ไม่ได้
    return results, summary


def top_pct_sweep(fiscal_year, decimal_places=2, custom_shape="balanced", custom_topup_mode=None,
                  custom_floor_ratio=None):
    """[v1.37.56] ตารางเทียบผลของ T หลายค่าสำหรับโหมด "กำหนดเอง" (read-only ไม่บันทึกอะไร)"""
    employees = load_employee_rows(fiscal_year)
    if not employees:
        raise ValueError("ยังไม่มีข้อมูลพนักงาน กรุณาเพิ่มพนักงานก่อน")
    db.ensure_fiscal_year_settings(fiscal_year)
    settings = db.get_effective_settings(fiscal_year)
    return calc.build_top_pct_sweep(
        employees, fiscal_year, settings, decimal_places=decimal_places,
        custom_shape=custom_shape, custom_topup_mode=custom_topup_mode,
        custom_floor_ratio=custom_floor_ratio,
    )


def recompute_remaining(fiscal_year, rows, decimal_places=2, method="rank"):
    """Backward-compatible endpoint: ไม่ redistribute ผลของคนอื่นหลังการแก้มือ"""
    db.ensure_fiscal_year_settings(fiscal_year)
    settings = db.get_effective_settings(fiscal_year)
    results, summary = calc.recompute_remaining(
        rows, settings, decimal_places=decimal_places, method=method
    )
    summary["settings_used"] = settings
    return results, summary


def validate_results(fiscal_year, rows):
    """ตรวจตัวเลขที่หน้าเว็บส่งมาก่อนบันทึก คืนรายการปัญหา (ว่าง = ผ่าน)

    ไม่คำนวณ % ซ้ำทั้งตาราง เพราะผู้ใช้ปรับเงินเองรายคนได้ — ตรวจเฉพาะสิ่งที่ต้องจริงเสมอ:
    คนอยู่ในปีนั้น, ไม่ซ้ำ, เงินเดือนก่อนเลื่อน/ยอดสะสมตรงกับที่ระบบมีตอนนี้, ก่อน + เพิ่ม = หลัง"""
    def money(v):
        return f"{float(v or 0):,.2f}"

    active = {e["emp_id"]: e["full_name"] for e in db.list_employees_for_fiscal_year(fiscal_year, active_only=True)}
    problems, seen = [], set()
    for r in rows:
        eid = r["emp_id"]
        name = active.get(eid) or r.get("full_name") or f"#{eid}"
        if eid not in active:
            problems.append(f"{name}: ไม่อยู่ในรายชื่อปี {fiscal_year}")
            continue
        if eid in seen:
            problems.append(f"{name}: ซ้ำในผลที่ส่งมา")
            continue
        seen.add(eid)
        before, inc, after = (float(r.get(k) or 0) for k in ("salary_before", "amount_increase", "salary_after"))
        expected_before = float(db.get_salary_before(eid, fiscal_year) or 0)
        if abs(before - expected_before) > 0.005:
            problems.append(f"{name}: เงินเดือนก่อนเลื่อน {money(before)} ไม่ตรงกับระบบ ({money(expected_before)})"
                            " — ข้อมูลอาจเปลี่ยนหลังกดคำนวณ กรุณาคำนวณใหม่")
        if inc < 0:
            problems.append(f"{name}: จำนวนเงินที่เพิ่มติดลบ ({money(inc)})")
        if abs(before + inc - after) > 0.01:
            problems.append(f"{name}: เงินเดือนหลังเลื่อน {money(after)} ≠ ก่อนเลื่อน + เพิ่ม ({money(before + inc)})")
        paid = float(r.get("carry_paid") or 0)
        balance = db.get_carry_balance(eid, fiscal_year)
        if paid < 0 or paid - balance > 0.01:
            problems.append(f"{name}: จ่ายยอดสะสม {money(paid)} เกินยอดที่มี ({money(balance)})")
    return problems


def save_results(fiscal_year, rows):
    """ตรวจ -> บันทึกผลลัพธ์ + log เกณฑ์ที่ใช้จริงรอบนี้ (append-only)
    raise ValueError ถ้าตัวเลขไม่ผ่าน (ไม่บันทึกอะไรเลย)
    คืน (จำนวนแถวที่บันทึก, ปีหลังจากนี้ที่ผลบันทึกไว้ใช้ข้อมูลชุดเก่าแล้ว)"""
    problems = validate_results(fiscal_year, rows)
    if problems:
        head = problems[:10] + ([f"…และอีก {len(problems) - 10} รายการ"] if len(problems) > 10 else [])
        raise ValueError("ยังบันทึกไม่ได้ ตัวเลขไม่ผ่านการตรวจ:\n" + "\n".join(head))
    with db.transaction():
        for r in rows:
            db.save_salary_adjustment(
                r["emp_id"], fiscal_year, r["salary_before"], 1 if r["eligible"] else 0,
                r["final_score"], r["percent_increase"], r["amount_increase"],
                r["salary_after"], r.get("remark", ""),
                carry_added=r.get("carry_added", 0) or 0, carry_paid=r.get("carry_paid", 0) or 0,
                capped_shortfall=r.get("capped_shortfall", 0) or 0,
                amount_before_cap=r.get("amount_before_cap"), percent_before_cap=r.get("percent_before_cap"),
                carry_in=db.get_carry_balance(r["emp_id"], fiscal_year),
            )
        db.log_calculation_save(fiscal_year, db.get_effective_settings(fiscal_year))
    stale_later = [
        {"fiscal_year": y["fiscal_year"], "count": y["count"]}
        for y in db.find_stale_saved_results() if y["fiscal_year"] > fiscal_year
    ]
    return len(rows), stale_later
