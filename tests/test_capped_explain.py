# -*- coding: utf-8 -*-
"""คำอธิบายคนชนเพดานกลุ่มงาน (ข้อความเท่านั้น ไม่เปลี่ยนเงิน):
- คนได้ยอดสะสมเก่า: หมายเหตุแจกแจง เงินที่ได้ = เลื่อนปีนี้ + ยอดสะสม และยอดคงเหลือยกไป
- คนรับส่วนแบ่งจนเงินเดือนถึงเพดานพอดี: เตือนว่าปีหน้าเลื่อนไม่ได้
- summary บอกว่าส่วนที่ถูกตัดไปไหน และทำไมยังเหลือวงเงิน
ข้อมูลสมมติทั้งหมด"""
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.core import calc

RANGES = [{"id": "service", "label": "บริการ", "min": 0, "max": 20210},
          {"id": "admin", "label": "บริหารทั่วไป", "min": 0, "max": 34700},
          {"id": "pro", "label": "วิชาชีพเฉพาะ", "min": 0, "max": 44550}]
PEOPLE = [  # (id, ชื่อ, กลุ่มงาน, เงินเดือน, คะแนน, ยอดสะสมยกมา)
    (1, "นายสมมติ ใกล้เพดาน", "service", 20000, 96, 0),
    (2, "นางสมมติ เกินเพดาน", "service", 20500, 94, 0),
    (3, "นายสมมติ มียอดสะสม", "service", 19900, 92, 1020),
    (4, "นางสาวสมมติ ธุรการเพดาน", "admin", 34200, 93, 0),
    (5, "นายสมมติ วิชาชีพเพดาน", "pro", 44000, 90, 0),
    (6, "นางสมมติ ใกล้แต่ไม่ชน", "admin", 33000, 85, 0),
    (7, "นายสมมติ ปกติ หนึ่ง", "pro", 26000, 91, 0),
    (8, "นางสาวสมมติ ปกติ สอง", "pro", 22500, 88, 0),
    (9, "นายสมมติ ปกติ สาม", "admin", 18000, 86, 0),
    (10, "นางสาวสมมติ ปกติ สี่", "admin", 16500, 82, 0),
]


def run(mode):
    emps = [{"emp_id": i, "full_name": n, "job_group": g, "salary_before": s, "final_score": sc,
             "start_date": date(2015, 10, 1), "carry_in": c, "dept_name": "ก", "position_no": str(i)}
            for i, n, g, s, sc, c in PEOPLE]
    settings = {"job_group_salary_ranges": RANGES, "job_group_overflow_carry": mode}
    rows, summary = calc.build_calculation(emps, 2569, settings, method="rank")
    return {r["full_name"]: r for r in rows}, summary


before = {m: run(m) for m in (0, 1, 2)}

# --- คนได้ยอดสะสมเก่า ---
rows, summary = before[2]
c = rows["นายสมมติ มียอดสะสม"]
assert c["carry_paid"] == 310 and c["amount_increase"] == 310, c
assert "เลื่อนปีนี้ 0 + จ่ายยอดสะสมเก่า 310" in c["remark"], c["remark"]
assert "ยอดสะสมคงเหลือยกไป 710" in c["remark"], c["remark"]
assert "รวมยอดสะสมยกมาที่จ่ายปีนี้" not in c["remark"]
print("[OK] ยอดสะสมเก่า: หมายเหตุแจกแจง เลื่อนปีนี้ + ยอดสะสม และยอดยกไป")

# --- รับส่วนแบ่งจนถึงเพดานพอดี ---
n = rows["นางสมมติ ใกล้แต่ไม่ชน"]
assert n["salary_after"] == 34700 and not n.get("capped_by_job_group_ceiling"), n
assert "ถึงเพดานกลุ่มงานแล้ว" in n["remark"], n["remark"]
assert "ถึงเพดานกลุ่มงานแล้ว" not in rows["นายสมมติ ปกติ หนึ่ง"]["remark"]
print("[OK] รับส่วนแบ่งจนถึงเพดาน -> เตือนว่าปีหน้าเลื่อนไม่ได้")

# --- ส่วนที่ถูกตัดไปไหน ---
shared = sum(r.get("job_group_topup_amount", 0) for r in rows.values())
assert shared > 0 and summary["capped_shared_total"] == shared, (shared, summary)
assert summary["capped_freed_total"] >= summary["capped_shared_total"]
assert "capped_person_trim_total" in summary
assert summary["remaining"] > 0 and "6%" in summary["remaining_reason"], summary.get("remaining_reason")
print("[OK] summary: ถูกตัดรวม / แบ่งให้คนอื่น / เหตุผลที่ยังเหลือวงเงิน")

rows1, summary1 = before[1]
assert summary1["capped_shared_total"] == 0 and summary1["carry_added_total"] > 0
print("[OK] โหมดเก็บสะสม: ไม่ได้แบ่งให้ใคร")

print("\n✅ ALL TESTS PASSED (CAPPED EXPLAIN)")
