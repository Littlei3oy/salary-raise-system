# -*- coding: utf-8 -*-
"""[v1.42.0] ยอดสะสมของคนที่ติดเพดานกลุ่มงาน: เก็บไว้ / แบ่งให้คนอื่น / จ่ายปีถัดไป / ฐานรวมยอดสะสม"""
import json
import os
import random
import sys
import tempfile
from datetime import date
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.core import allocation as A
from app.core import calc

BASE = {
    "min_tenure_months": 8, "max_percent_per_person": 6, "total_budget_percent": 4,
    "min_score_for_di": 75, "tier_score_1": 95, "tier_score_2": 85, "tier_score_4": 65,
    "rank_step_percent": 0.35,
}


def settings(ceiling=21000, carry=False, in_base=False):
    s = dict(BASE)
    s["job_group_salary_ranges"] = json.dumps([{"id": "g1", "label": "บริการ", "min": 0, "max": ceiling}])
    s["job_group_overflow_carry"] = "1" if carry else "0"
    s["carry_in_base"] = "1" if in_base else "0"
    return s


def emps(carry_in=None):
    """คนที่ 0 เงินเดือน 20,800 กลุ่ม g1 (เพดาน 21,000) จะติดเพดาน คนอื่นไม่มีกลุ่มงาน"""
    out = [{"emp_id": 0, "full_name": "ติดเพดาน", "position_no": "1", "dept_name": "ก",
            "start_date": date(2015, 1, 1), "salary_before": 20800, "final_score": 98,
            "job_group": "g1", "carry_in": (carry_in or {}).get(0, 0)}]
    rnd = random.Random(3)
    for i in range(1, 10):
        out.append({"emp_id": i, "full_name": f"คน{i}", "position_no": str(i + 1), "dept_name": "ก",
                    "start_date": date(2015, 1, 1), "salary_before": rnd.randrange(15000, 30000, 10),
                    "final_score": round(rnd.uniform(76, 97), 2), "job_group": "",
                    "carry_in": (carry_in or {}).get(i, 0)})
    return out


def by_id(res):
    return {r["emp_id"]: r for r in res}


def check_invariants(res, s, label):
    cfg = calc.read_settings(s)
    assert s_used(res) <= summary_budget(res, s) + 1e-6, f"{label}: เกินวงเงิน"
    for r in res:
        cap = A.round_up_10(r["salary_before"] * cfg["max_percent"] / 100)
        assert r["amount_increase"] <= cap, f"{label}: {r['full_name']} เกินเพดานต่อคน"
        assert r["amount_increase"] % 10 == 0, label
        assert r["salary_after"] == r["salary_before"] + r["amount_increase"], label
        assert r["carry_out"] == r["carry_in"] - r["carry_paid"] + r["carry_added"], label
        assert r["carry_out"] >= 0, label


def s_used(res):
    return sum(r["amount_increase"] for r in res)


def summary_budget(res, s):
    return sum(r["salary_before"] for r in res) * float(s["total_budget_percent"]) / 100


# 1) ปิดตัวเลือก (ค่าเริ่มต้น) = แบ่งให้คนอื่นเหมือนเดิม ไม่มียอดสะสม
s_off = settings()
res_off, sum_off = calc.build_calculation(emps(), 2570, s_off, method="balanced")
r0 = by_id(res_off)[0]
assert r0["capped_by_job_group_ceiling"] and r0["salary_after"] <= 21000
assert all(r["carry_added"] == 0 for r in res_off)
check_invariants(res_off, s_off, "แบ่งให้คนอื่น")
print(f"[OK] แบ่งให้คนอื่น: คนติดเพดานได้ {r0['amount_increase']} บาท, ไม่มียอดสะสม")

# 2) เก็บสะสม: ส่วนที่ได้ไม่ครบเข้ายอดสะสม ไม่แจกคนอื่น -> คนอื่นได้ไม่มากกว่าตอนแบ่ง
s_on = settings(carry=True)
res_on, sum_on = calc.build_calculation(emps(), 2570, s_on, method="balanced")
c0 = by_id(res_on)[0]
assert c0["amount_increase"] == r0["amount_increase"] == 200
assert c0["carry_added"] > 0 and c0["carry_out"] == c0["carry_added"]
for i in range(1, 10):
    assert by_id(res_on)[i]["amount_increase"] <= by_id(res_off)[i]["amount_increase"]
assert sum_on["remaining"] >= sum_off["remaining"]
assert sum_on["carry_added_total"] == c0["carry_added"]
check_invariants(res_on, s_on, "เก็บสะสม")
print(f"[OK] เก็บสะสม: ยอดสะสมเพิ่ม {c0['carry_added']} บาท, คงเหลือวงเงิน {sum_on['remaining']:,.2f}")

# 3) ปีถัดไป เพดานขยับเป็น 22,000 -> จ่ายยอดสะสมก่อน
carry = c0["carry_added"]
emps_y2 = emps({0: carry})
for e in emps_y2:
    e["salary_before"] = by_id(res_on)[e["emp_id"]]["salary_after"]
s_y2 = settings(ceiling=22000, carry=True)
res_y2, sum_y2 = calc.build_calculation(emps_y2, 2571, s_y2, method="balanced")
y0 = by_id(res_y2)[0]
assert y0["carry_paid"] > 0 and y0["amount_increase"] >= y0["carry_paid"]
assert y0["salary_after"] <= 22000
assert sum_y2["carry_paid_total"] == y0["carry_paid"]
check_invariants(res_y2, s_y2, "ปีถัดไป")
print(f"[OK] ปีถัดไป: จ่ายยอดสะสม {y0['carry_paid']} จาก {carry}, คงเหลือยกไป {y0['carry_out']}")

# 4) เพดานยังไม่ขยับ -> จ่ายไม่ได้ ยอดค้างไว้ (และไม่เพิ่มซ้ำถ้าไม่ได้เลื่อนเพิ่ม)
res_stuck, _ = calc.build_calculation(emps_y2, 2571, settings(ceiling=21000, carry=True), method="balanced")
st0 = by_id(res_stuck)[0]
assert st0["carry_paid"] == 0 and st0["amount_increase"] == 0
assert st0["carry_out"] >= carry
print(f"[OK] เพดานไม่ขยับ: ไม่จ่าย ยอดสะสมคงเหลือ {st0['carry_out']}")

# 5) ไม่มีสิทธิ์ปีนี้ -> ยอดค้างไว้ ไม่จ่าย ไม่หาย
e_inel = emps({0: 500})
e_inel[0]["final_score"] = 60
res_inel, _ = calc.build_calculation(e_inel, 2571, settings(ceiling=30000, carry=True), method="balanced")
assert by_id(res_inel)[0]["carry_paid"] == 0 and by_id(res_inel)[0]["carry_out"] == 500
print("[OK] ไม่มีสิทธิ์: ยอดสะสม 500 ค้างไว้")

# 6) ฐานรวมยอดสะสม: คนที่มียอดสะสมแต่จ่ายไม่ได้ (เพดานไม่ขยับ) ไม่ได้เลื่อนอยู่แล้ว
#    ทดสอบกับคนไม่มีกลุ่มงานแทน: มียอดสะสม 3,000 (จากอดีต) -> จ่ายได้แค่ถึงเพดาน 6% แล้วที่เหลือใช้เป็นฐาน
e_base = emps({3: 3000})
for flag in (False, True):
    s6 = settings(carry=True, in_base=flag)
    res6, _ = calc.build_calculation(e_base, 2571, s6, method="balanced")
    check_invariants(res6, s6, f"ฐานรวมยอดสะสม={flag}")
    r3 = by_id(res6)[3]
    print(f"[OK] ฐานรวมยอดสะสม={flag}: คนที่ 3 ได้ {r3['amount_increase']} (จ่ายยอดสะสม {r3['carry_paid']}), "
          f"ไม่เกิน 6% ของเงินเดือนจริง")
# คนที่ไม่มียอดสะสม ฐานเท่าเดิม
res_a, _ = calc.build_calculation(emps(), 2571, settings(carry=True, in_base=False), method="balanced")
res_b, _ = calc.build_calculation(emps(), 2571, settings(carry=True, in_base=True), method="balanced")
assert [r["amount_increase"] for r in res_a] == [r["amount_increase"] for r in res_b]
print("[OK] ไม่มีใครมียอดสะสม -> ฐานรวม/ไม่รวมได้ผลเหมือนกัน")

# 7) ฐานรวมยอดสะสม: คนคะแนนต่ำสุด (ยังไม่ชนเพดาน 6%) ที่มียอดค้างซึ่งจ่ายได้ไม่หมด ต้องได้เงินปีนี้มากขึ้น
e7 = emps()
low = min(range(1, 10), key=lambda i: e7[i]["final_score"])
e7[low]["carry_in"] = 5000
e7[low]["job_group"] = "g1"
e7[low]["salary_before"] = 20000    # เพดาน 20,500 -> จ่ายยอดสะสมได้แค่ 500 ที่เหลือค้าง
r_off = by_id(calc.build_calculation(e7, 2571, settings(ceiling=20500, carry=True, in_base=False), method="rank")[0])[low]
r_on = by_id(calc.build_calculation(e7, 2571, settings(ceiling=20500, carry=True, in_base=True), method="rank")[0])[low]
assert r_off["carry_paid"] == r_on["carry_paid"] == 500, (r_off["carry_paid"], r_on["carry_paid"])
# ติดเพดานกลุ่มงานทั้งคู่ -> เงินจริงเท่ากัน แต่ฐานรวมยอดสะสมทำให้ "ควรได้" มากกว่า -> ยอดสะสมเพิ่มมากกว่า
assert r_on["carry_added"] > r_off["carry_added"], (r_on["carry_added"], r_off["carry_added"])
print(f"[OK] ฐานรวมยอดสะสม: ยอดสะสมเพิ่มปีนี้ {r_off['carry_added']} -> {r_on['carry_added']} บาท")

# 7b) ส่วนการเลื่อนที่ถูกลดเพราะรวมยอดสะสมแล้วเกิน 6% -> เก็บเข้ายอดสะสม ไม่หาย
r3 = by_id(calc.build_calculation(emps({3: 3000}), 2571, settings(carry=True), method="balanced")[0])[3]
assert r3["carry_out"] > 3000 - r3["carry_paid"], r3
print(f"[OK] ส่วนที่เกิน 6% เก็บเข้ายอดสะสม: ยกไป {r3['carry_out']}")

# 7c) [v1.42.2] แสดง % เต็มก่อนชนเพดาน: เงินจ่ายเท่าเดิม % ที่แสดง = % ก่อนชนเพดาน (เฉพาะโหมดเก็บสะสม)
s_full = settings(carry=True); s_full["capped_pct_full"] = "1"
f0 = by_id(calc.build_calculation(emps(), 2570, s_full, method="balanced")[0])[0]
assert f0["amount_increase"] == c0["amount_increase"] and f0["carry_added"] == c0["carry_added"]
assert f0["percent_display"] == f0["percent_before_cap"] > f0["percent_final"]
assert "หักเก็บสะสม" in f0["remark"]
s_full_off = settings(carry=False); s_full_off["capped_pct_full"] = "1"
g0 = by_id(calc.build_calculation(emps(), 2570, s_full_off, method="balanced")[0])[0]
assert g0.get("percent_display") is None, "โหมดแบ่งให้คนอื่น ไม่มีการหักเก็บสะสม จึงต้องไม่แสดง % เต็ม"
from app.core.excel_export import _shown_pct
assert _shown_pct(f0) == f0["percent_before_cap"] and _shown_pct(g0) == g0["percent_final"]
print(f"[OK] % เต็ม: แสดง {f0['percent_display']}% (จ่ายจริง {f0['percent_final']}%) หักเก็บสะสม {f0['carry_added']}")

# 7d) [v1.42.3] ยอดสะสมจากรอบก่อนต้องไม่ถูกนับรวมใน % ที่แสดง
for full in ("0", "1"):
    st = settings(ceiling=22000, carry=True); st["capped_pct_full"] = full
    e = emps({0: 1020}); e[0]["salary_before"] = 21000
    r = by_id(calc.build_calculation(e, 2571, st, method="balanced")[0])[0]
    assert r["carry_paid"] == 1000
    assert r["percent_display"] is not None and r["percent_display"] < r["percent_final"] or full == "1"
    if full == "1":
        assert r["percent_display"] == r["percent_plan"], r   # % ตามผลประเมินปีนี้ ไม่รวม 1,000 ที่จ่ายยอดสะสม
        assert "หักเก็บสะสม 1,220 บาท" in r["remark"], r["remark"]
    else:
        assert r["percent_display"] == 0.0, r                 # เงินปีนี้จริง ๆ (ไม่นับยอดสะสม) = 0
r = by_id(calc.build_calculation(emps({0: 300}), 2571, settings(ceiling=40000, carry=True), method="balanced")[0])[0]
assert r["carry_paid"] == 300 and r["percent_display"] == r["percent_plan"]
print("[OK] % ที่แสดงไม่นับยอดสะสมที่จ่ายจากรอบก่อน")

# 8) ฐานข้อมูล: ยอดยกมาจากไฟล์นำเข้า + ประวัติเพิ่ม/จ่าย
from app.core import db
tmp = Path(tempfile.mkdtemp()) / "t.db"
db.DB_PATH = tmp
db.init_db()
dept = db.get_or_create_department("ก")
emp_id = db.add_employee("1", "ทดสอบ", "x", dept, "2015-01-01", None, 20000)
assert db.get_carry_balance(emp_id, 2570) == 0
db.set_carry_opening(emp_id, 2570, 700)
assert db.get_carry_balance(emp_id, 2570) == 700
db.save_salary_adjustment(emp_id, 2570, 20000, 1, 90, 0, 0, 20000, "", carry_added=300, carry_paid=0)
assert db.get_carry_balance(emp_id, 2571) == 1000
db.save_salary_adjustment(emp_id, 2571, 20000, 1, 90, 0, 400, 20400, "", carry_added=0, carry_paid=400)
assert db.get_carry_balance(emp_id, 2572) == 600
assert db.get_carry_balance(emp_id, 2570) == 700   # ยอดยกมาของปีนั้นเอง ไม่รวมผลปีนั้น
db.delete_fiscal_year(2570)                         # ลบปีที่มียอดยกมา -> ยอดยกมาหายไปด้วย
assert db.get_carry_balance(emp_id, 2572) == 0     # เหลือแต่ "จ่าย 400" ของปี 2571 -> ไม่ติดลบ
print("[OK] ฐานข้อมูล: ยอดยกมา 700 + เพิ่ม 300 - จ่าย 400 = 600")

print("\n✅ ALL TESTS PASSED (CARRY-FORWARD)")
