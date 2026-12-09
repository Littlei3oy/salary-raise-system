# -*- coding: utf-8 -*-
"""ทดสอบการแจกงบที่ประหยัดได้จากเพดานกลุ่มงาน: ต้องไม่ทำให้ลำดับ % กลับด้าน, ไม่เกินเพดาน, ไม่เกินงบ"""
import json
import random
from datetime import date

import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.core import calc

SETTINGS = {
    "min_tenure_months": 8, "max_percent_per_person": 6, "total_budget_percent": 4,
    "min_score_for_di": 75, "tier_score_1": 95, "tier_score_2": 85, "tier_score_4": 65,
    "rank_step_percent": 0.35,
    "job_group_salary_ranges": json.dumps([{"id": "g1", "label": "บริการ", "min": 0, "max": 21000}]),
}


def _emps(seed):
    rnd = random.Random(seed)
    out = []
    for i in range(15):
        out.append({
            "emp_id": i, "full_name": f"คน{i}", "position_no": str(i), "dept_name": "ก",
            "start_date": date(2015, 1, 1), "salary_before": rnd.randrange(15000, 40000, 10),
            "final_score": round(rnd.uniform(76, 99), 2),
            "job_group": "g1" if i % 3 == 0 else "",
        })
    return out


def test_redistribute_invariants():
    for seed in range(30):
        for method in ("rank", "proportional", "tier", "balanced"):
            res, summ = calc.build_calculation(_emps(seed), 2569, SETTINGS, method=method)
            el = [r for r in res if r["eligible"]]
            assert summ["total_used"] <= summ["total_budget"]
            for r in el:
                assert r["amount_increase"] % 10 == 0
                assert r["amount_increase"] <= calc.round_up_10(r["salary_before"] * 6 / 100)
                assert r["percent_final"] * r["salary_before"] / 100 <= r["amount_increase"] + 1e-6
                if r.get("job_group") == "g1":
                    assert r["salary_after"] <= 21000 or r["amount_increase"] == 0
            # คนที่ได้ส่วนแจกเพิ่ม: คะแนนสูงกว่าต้องได้ percent_increase ไม่น้อยกว่า (ภายในกลุ่มที่ไม่ติดเพดาน)
            free = [r for r in el if not r.get("capped_by_job_group_ceiling")]
            free.sort(key=lambda r: -r["final_score"])
            for a, b in zip(free, free[1:]):
                a_at_cap = a["amount_increase"] + 10 > a["salary_before"] * 6 / 100
                if a["final_score"] > b["final_score"] and not a_at_cap:
                    assert a["percent_increase"] + 0.011 >= b["percent_increase"], (seed, method, a, b)


def test_fill_remaining():
    for seed in range(30):
        res, summ = calc.build_calculation(_emps(seed), 2569, SETTINGS, method="rank")
        # จำลองผู้ใช้ปรับมือคนแรกให้ลดลง -> มีวงเงินเหลือ
        first = next(r for r in res if r["eligible"])
        first["amount_increase"] = 0
        first["salary_after"] = first["salary_before"]
        first["manual"] = True
        before = {r["emp_id"]: r["amount_increase"] for r in res}
        out, s2 = calc.fill_remaining(res, SETTINGS)
        assert s2["total_used"] <= s2["total_budget"]
        for r in out:
            assert r["amount_increase"] >= before[r["emp_id"]]
            assert r["amount_increase"] % 10 == 0
            assert r["amount_increase"] <= calc.round_up_10(r["salary_before"] * 6 / 100)
            if r["emp_id"] == first["emp_id"] or not r["eligible"]:
                assert r["amount_increase"] == before[r["emp_id"]]

