# -*- coding: utf-8 -*-
"""[v1.46.0] สถิติ "ควรได้แต่ติดเพดานกลุ่มงาน" — แบ่งให้คนอื่นตามเดิม แต่บันทึกไว้ย้อนหลังว่าคนนั้นควรได้เท่าไร"""
import json
import os
import sys
import tempfile
from datetime import date
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.core import calc, db

BASE = {
    "min_tenure_months": 8, "max_percent_per_person": 6, "total_budget_percent": 4,
    "min_score_for_di": 75, "tier_score_1": 95, "tier_score_2": 85, "tier_score_4": 65,
    "rank_step_percent": 0.35,
}


def settings(ceiling=21000, mode=2):
    s = dict(BASE)
    s["job_group_salary_ranges"] = json.dumps([{"id": "g1", "label": "บริการ", "min": 0, "max": ceiling}])
    s["job_group_overflow_carry"] = str(mode)
    return s


def emps(top_salary=20800):
    out = [{"emp_id": 0, "full_name": "ติดเพดาน", "position_no": "1", "dept_name": "ก",
            "start_date": date(2015, 1, 1), "salary_before": top_salary, "final_score": 98,
            "job_group": "g1", "carry_in": 0}]
    for i in range(1, 6):
        out.append({"emp_id": i, "full_name": f"คน{i}", "position_no": str(i + 1), "dept_name": "ก",
                    "start_date": date(2015, 1, 1), "salary_before": 20000 + i * 1000,
                    "final_score": 80 + i, "job_group": "", "carry_in": 0})
    return out


def by_id(res):
    return {r["emp_id"]: r for r in res}


# 1) แบ่งให้คนอื่น (ค่าเริ่มต้น): ยังแจกให้คนอื่นเหมือนเดิม แต่คนติดเพดานมีตัวเลข "ควรได้แต่ไม่ได้"
res, summary = calc.build_calculation(emps(), 2570, settings(), method="balanced")
r0 = by_id(res)[0]
assert r0["capped_by_job_group_ceiling"] and r0["amount_increase"] == 200
assert r0["capped_shortfall"] == r0["amount_before_cap"] - r0["amount_increase"] > 0, r0
assert r0["carry_added"] == 0  # ไม่ได้เก็บไว้จ่าย เป็นสถิติอย่างเดียว
assert all(by_id(res)[i]["capped_shortfall"] == 0 for i in range(1, 6))
assert summary["capped_shortfall_total"] == r0["capped_shortfall"]
print(f"[OK] แบ่งให้คนอื่น + บันทึกสถิติ: ควรได้ {r0['amount_before_cap']} ได้จริง 200 ขาด {r0['capped_shortfall']}")

# 2) โหมดเดิมไม่เปลี่ยน: แบ่งให้คนอื่น (0) และเก็บสะสม (1) ไม่บันทึกสถิติ และผลเงินเหมือนโหมด 2 / เดิม
res0, sum0 = calc.build_calculation(emps(), 2570, settings(mode=0), method="balanced")
assert all(r["capped_shortfall"] == 0 for r in res0) and sum0["capped_shortfall_total"] == 0
assert [r["amount_increase"] for r in res0] == [r["amount_increase"] for r in res], "โหมด 2 ต้องแจกเงินเหมือนโหมด 0"
res_c, _ = calc.build_calculation(emps(), 2570, settings(mode=1), method="balanced")
c0 = by_id(res_c)[0]
assert c0["carry_added"] > 0 and c0["capped_shortfall"] == 0
# ค่าเก่าในฐานข้อมูล ("1" / "1.0" / True) ยังเป็นโหมดเก็บสะสม
for old in ("1", "1.0", True, 1.0):
    s_old = settings(); s_old["job_group_overflow_carry"] = old
    assert calc.read_settings(s_old)["overflow_carry"] and not calc.read_settings(s_old)["capped_record"]
print("[OK] โหมดเดิม 0/1 ไม่เปลี่ยน · โหมด 2 แจกเงินเหมือนโหมด 0")

# 3) เงินเดือนเกินเพดานอยู่แล้ว -> ได้ 0 และสถิติ = เงินที่ควรได้ทั้งก้อน
res_o, _ = calc.build_calculation(emps(top_salary=21500), 2570, settings(), method="balanced")
o0 = by_id(res_o)[0]
assert o0["amount_increase"] == 0 and o0["capped_shortfall"] == o0["amount_before_cap"] > 0
print(f"[OK] เกินเพดานอยู่แล้ว: ขาดทั้งก้อน {o0['capped_shortfall']}")

# 4) ฐานข้อมูล: บันทึกรายปี + ดูย้อนหลัง/รวมรายคน
db.DB_PATH = Path(tempfile.mkdtemp()) / "t.db"
db.init_db()
dept = db.get_or_create_department("ก")
emp_id = db.add_employee("1", "ทดสอบ", "x", dept, "2015-01-01", None, 20800)
db.save_salary_adjustment(emp_id, 2570, 20800, 1, 98, 0.96, 200, 21000, "", capped_shortfall=1050,
                          amount_before_cap=1250, percent_before_cap=6.0)
db.save_salary_adjustment(emp_id, 2571, 21000, 1, 95, 0, 0, 21000, "", capped_shortfall=1200,
                          amount_before_cap=1200, percent_before_cap=5.71)
hist = db.get_capped_history(emp_id)
assert [(h["fiscal_year"], h["capped_shortfall"], h["amount_before_cap"]) for h in hist] == \
       [(2570, 1050, 1250), (2571, 1200, 1200)], hist
tot = db.capped_shortfall_totals()
assert tot[emp_id] == {"total": 2250, "years": 2}, tot
# บันทึกซ้ำปีเดิม (คำนวณใหม่) -> เขียนทับ ไม่บวกซ้ำ
db.save_salary_adjustment(emp_id, 2571, 21000, 1, 95, 0, 0, 21000, "", capped_shortfall=1000,
                          amount_before_cap=1000, percent_before_cap=4.76)
assert db.capped_shortfall_totals()[emp_id]["total"] == 2050
# ปีที่ไม่ติดเพดาน ไม่นับ
db.save_salary_adjustment(emp_id, 2572, 21000, 1, 95, 3, 630, 21630, "")
assert db.capped_shortfall_totals()[emp_id] == {"total": 2050, "years": 2}
print("[OK] ฐานข้อมูล: เก็บรายปี เขียนทับเมื่อบันทึกซ้ำ รวมย้อนหลังได้")

print("\n✅ ALL TESTS PASSED (CAPPED HISTORY)")
