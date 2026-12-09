# -*- coding: utf-8 -*-
"""ทดสอบ v1.37.49: แบ่งวงเงินคงเหลือของโหมด "กำหนดเอง" (custom) ให้คนที่ % ยังไม่ถึงเพดานเท่า ๆ กัน

ครอบคลุม:
  1. apply_equal_topup() ไม่ทำให้เกินวงเงิน ไม่ทำให้ % ใครเกินเพดาน และจำนวนเงินยังปัดขึ้นหลักสิบเสมอ
  2. mode=None/"none" หรือไม่มีวงเงินเหลือ -> คืน plan เดิมไม่เปลี่ยนแปลง (no-op)
  3. equal_percent กับ equal_amount ให้ผลต่างกันจริงเมื่อเงินเดือนต่างกัน (ไม่ใช่แค่เผื่อพารามิเตอร์ไว้เฉยๆ)
  4. build_calculation(method="custom", custom_topup_mode=...) ทำงานถูกต้องทั้ง pipeline และไม่กระทบ
     พฤติกรรมเดิมของ 4 วิธีอัตโนมัติ (rank/proportional/tier/balanced) หรือโหมด custom แบบไม่แบ่งเศษ
"""
import sys
import os
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core import allocation as alloc
from app.core import calc

FAILS = []


def check(cond, msg):
    if not cond:
        FAILS.append(msg)
        print("[FAIL]", msg)
    else:
        print("[OK]", msg)


# ---------- 1+2+3: allocation.apply_equal_topup() โดยตรง ----------
candidates = [
    {"salary": 50000, "score": 98},
    {"salary": 15000, "score": 85},
    {"salary": 15000, "score": 84},
]
MAX_PCT = 6.0

# งบพอดีเกินฐาน (2,180) แต่ไม่พอให้ทุกคนชนเพดาน (4,800) — จุดที่ equal_percent/equal_amount ควรต่างกันจริง
plan = alloc.allocate(candidates, 3200, max_percent=MAX_PCT, shape="rank", step=0.5, fixed_top_pct=3.0)
check(plan.leftover > 0, "ฐานพล็อต (ก่อน topup) มีวงเงินเหลือจริงสำหรับทดสอบ")

pct_plan = alloc.apply_equal_topup(plan, candidates, MAX_PCT, 2, "equal_percent")
amt_plan = alloc.apply_equal_topup(plan, candidates, MAX_PCT, 2, "equal_amount")

check(pct_plan.total_used <= pct_plan.budget, "equal_percent: ไม่เกินวงเงินรวม")
check(amt_plan.total_used <= amt_plan.budget, "equal_amount: ไม่เกินวงเงินรวม")
check(all(p <= MAX_PCT + 1e-9 for p in pct_plan.percents), "equal_percent: ไม่มีใครเกินเพดานรายคน")
check(all(p <= MAX_PCT + 1e-9 for p in amt_plan.percents), "equal_amount: ไม่มีใครเกินเพดานรายคน")
check(all(a % 10 == 0 for a in pct_plan.amounts), "equal_percent: เงินทุกคนเป็นเลขหลักสิบ (ปัดขึ้นตามเกณฑ์)")
check(all(a % 10 == 0 for a in amt_plan.amounts), "equal_amount: เงินทุกคนเป็นเลขหลักสิบ (ปัดขึ้นตามเกณฑ์)")

# delta ใน % ควรเท่ากันทุกคนสำหรับ equal_percent (คนที่ยังไม่ชนเพดาน)
deltas_pct = [round(pct_plan.percents[i] - plan.base[i], 2) for i in range(len(candidates))]
check(len(set(deltas_pct)) == 1, f"equal_percent: ทุกคนได้ % เพิ่มเท่ากันจริง ({deltas_pct})")

# ผลจาก equal_percent กับ equal_amount ต้องต่างกันจริง (คนละสูตร ไม่ใช่ของตกแต่ง)
check(pct_plan.amounts != amt_plan.amounts, "equal_percent และ equal_amount ให้จำนวนเงินต่างกันจริง")

# no-op cases
none_plan = alloc.apply_equal_topup(plan, candidates, MAX_PCT, 2, None)
check(none_plan is plan, "mode=None -> คืน plan เดิม (ไม่เปลี่ยนแปลง)")
str_none_plan = alloc.apply_equal_topup(plan, candidates, MAX_PCT, 2, "none")
check(str_none_plan is plan, 'mode="none" -> คืน plan เดิม (ไม่เปลี่ยนแปลง)')

full_plan = alloc.allocate(candidates, plan.total_used, max_percent=MAX_PCT, shape="rank",
                            step=0.5, fixed_top_pct=3.0)
check(full_plan.leftover == 0, "เคสไม่มีวงเงินเหลือ: ตั้งงบเท่าที่ใช้พอดี")
no_leftover_result = alloc.apply_equal_topup(full_plan, candidates, MAX_PCT, 2, "equal_percent")
check(no_leftover_result is full_plan, "ไม่มีวงเงินเหลือ -> คืน plan เดิม แม้เลือกโหมดแบ่งเศษ")

# ---------- 4: pipeline เต็มผ่าน calc.build_calculation ----------
settings = {
    "min_tenure_months": 8, "max_percent_per_person": 6, "total_budget_percent": 4,
    "min_score_for_di": 75, "rank_step_percent": 0.35,
    "tier_score_1": 95, "tier_score_2": 85, "tier_score_4": 65,
}
employees = [
    {"emp_id": 1, "full_name": "A", "position_no": "1", "position_title": "", "dept_name": "D1",
     "start_date": date(2024, 1, 1), "salary_before": 50000, "final_score": 98},
    {"emp_id": 2, "full_name": "B", "position_no": "2", "position_title": "", "dept_name": "D1",
     "start_date": date(2024, 1, 1), "salary_before": 15000, "final_score": 85},
    {"emp_id": 3, "full_name": "C", "position_no": "3", "position_title": "", "dept_name": "D1",
     "start_date": date(2024, 1, 1), "salary_before": 15000, "final_score": 84},
]

results_none, summary_none = calc.build_calculation(
    employees, 2568, settings, method="custom", custom_shape="rank",
    custom_top_pct=3.0, custom_topup_mode=None,
)
results_pct, summary_pct = calc.build_calculation(
    employees, 2568, settings, method="custom", custom_shape="rank",
    custom_top_pct=3.0, custom_topup_mode="equal_percent",
)
check(summary_none["total_used"] < summary_pct["total_used"],
      "custom + equal_percent ใช้วงเงินมากกว่าโหมดไม่แบ่งเศษ (topup มีผลจริง)")
check(summary_pct["total_used"] <= summary_pct["total_budget"], "custom + equal_percent: ไม่เกินวงเงินรวม")
check(all(r["amount_increase"] % 10 == 0 for r in results_pct if r["eligible"]),
      "custom + equal_percent: เงินที่จ่ายจริงทุกคนเป็นเลขหลักสิบ")
check(all(r["percent_increase"] == round(r["percent_base"] + r["percent_topup"], 2) for r in results_pct if r["eligible"]),
      "custom + equal_percent: percent_increase = percent_base + percent_topup เสมอ")

# ผู้ไม่มีสิทธิ์ต้องไม่ถูกแตะต้องจาก topup
ineligible_employees = employees + [
    {"emp_id": 4, "full_name": "D (คะแนนไม่ถึง)", "position_no": "4", "position_title": "", "dept_name": "D1",
     "start_date": date(2024, 1, 1), "salary_before": 20000, "final_score": 50},
]
results_ineligible, _ = calc.build_calculation(
    ineligible_employees, 2568, settings, method="custom", custom_shape="rank",
    custom_top_pct=3.0, custom_topup_mode="equal_percent",
)
d_row = next(r for r in results_ineligible if r["full_name"].startswith("D"))
check(d_row["amount_increase"] == 0 and d_row["percent_increase"] == 0.0,
      "ผู้ไม่มีสิทธิ์ยังคงได้ 0% เสมอ แม้เปิดโหมดแบ่งเศษที่เหลือ")

# 4 วิธีอัตโนมัติต้องไม่ได้รับผลกระทบเลย (topup ใช้กับ custom เท่านั้น) แม้ส่ง custom_topup_mode มาด้วยเผลอๆ
for method in ("rank", "proportional", "tier", "balanced"):
    r_plain, s_plain = calc.build_calculation(employees, 2568, settings, method=method)
    r_with_stray_param, s_with_stray_param = calc.build_calculation(
        employees, 2568, settings, method=method, custom_topup_mode="equal_percent"
    )
    check(s_plain["total_used"] == s_with_stray_param["total_used"],
          f"method={method}: custom_topup_mode ไม่มีผลเลยกับ 4 วิธีอัตโนมัติ (ค่าที่ใช้เท่าเดิม)")
    check(all(rp["percent_topup"] == 0.0 for rp in r_with_stray_param if rp["eligible"]),
          f"method={method}: percent_topup ยังคงเป็น 0 เสมอ (ไม่มี auto top-up สำหรับวิธีอัตโนมัติ)")

# ---------- 5: v1.37.50 — topup ต้องไม่ดันใครเกิน T (แม้ T < เพดานองค์กร max_percent_per_person) ----------
# กรณีจริงที่ผู้ใช้เจอ: ตั้ง T=5.2% (ต่ำกว่าเพดานองค์กร 6.0%) แล้ว topup ดันคนอื่นไปถึง 6.0% (เกิน T)
t_candidates = [
    {"salary": 27890, "score": 97.20},
    {"salary": 29850, "score": 97.60},
    {"salary": 20920, "score": 98.40},
    {"salary": 27650, "score": 99.60},
]
T = 5.2
ORG_MAX_PCT = 6.0
t_settings = {
    "min_tenure_months": 8, "max_percent_per_person": ORG_MAX_PCT, "total_budget_percent": 4,
    "min_score_for_di": 75, "rank_step_percent": 0.35,
    "tier_score_1": 95, "tier_score_2": 85, "tier_score_4": 65,
}
t_employees = [
    {"emp_id": i + 1, "full_name": f"E{i+1}", "position_no": str(i + 1), "position_title": "",
     "dept_name": "D1", "start_date": date(2020, 10, 1),
     "salary_before": c["salary"], "final_score": c["score"]}
    for i, c in enumerate(t_candidates)
]
results_t, summary_t = calc.build_calculation(
    t_employees, 2566, t_settings, method="custom", custom_shape="balanced",
    custom_top_pct=T, custom_topup_mode="equal_amount",
)
check(all(r["amount_increase"] <= alloc.round_up_10(r["salary_before"] * T / 100) + 1e-6
          for r in results_t if r["eligible"]),
      f"v1.37.50: เงินที่จ่ายจริงไม่เกินเพดานเงินที่ T={T}% แปลงเป็นบาทแล้วปัดขึ้นหลักสิบ "
      f"(percent_increase ที่แสดงอาจขึ้นเกิน T เล็กน้อยได้ตามกฎปัดขึ้นหลักสิบ ข้อ 8 — ไม่ใช่บั๊ก)")
check(summary_t["total_used"] <= summary_t["total_budget"], "v1.37.50: ยังไม่เกินวงเงินรวมหลังแก้")

# ---------- 6: v1.37.52 — leftover_suggestions แนะนำคนถัดไปที่ควรได้เมื่อยังมีวงเงินคงเหลือ ----------
results_sugg, summary_sugg = calc.build_calculation(
    t_employees, 2566, t_settings, method="custom", custom_shape="balanced",
    custom_top_pct=T, custom_topup_mode="equal_amount",
)
if summary_sugg["remaining"] > 0.5:
    sugg = summary_sugg.get("leftover_suggestions")
    check(sugg is not None and len(sugg) > 0, "v1.37.52: มีวงเงินเหลือ -> summary มี leftover_suggestions")
    scores = [s["final_score"] for s in sugg]
    check(scores == sorted(scores, reverse=True), "v1.37.52: leftover_suggestions เรียงคะแนนมาก->น้อย")
    check(all(s["headroom_amount"] > 0 for s in sugg),
          "v1.37.52: ทุกคนในลิสต์แนะนำยังไม่ถึงเพดานจริง (headroom_amount > 0)")
    suggested_ids = {s["emp_id"] for s in sugg}
    at_ceiling_ids = {r["emp_id"] for r in results_sugg
                       if r["eligible"] and r["percent_increase"] >= T - 1e-9}
    check(not (suggested_ids & at_ceiling_ids),
          "v1.37.52: คนที่ถึงเพดาน T แล้วไม่ถูกแนะนำซ้ำ")
else:
    print("[SKIP] v1.37.52: เคสนี้ไม่มีวงเงินเหลือพอดี ข้ามการเช็ค leftover_suggestions")

# ---------- 7: v1.37.57 — โหมดกำหนดเองต้องใช้วงเงินได้เต็มพอๆ กับโหมดอัตโนมัติ ----------
# บั๊กเดิม: floor_ratio ถูกฮาร์ดโค้ดเป็น 0.05 เมื่อ T ถูกกำหนดเอง ทำให้ (1) เงินเหลือทิ้งเป็นพันบาท
# (2) คนคะแนนต่ำสุดได้แค่ 5% ของคนคะแนนสูงสุดเสมอ ไม่ว่าตั้ง T เท่าไร
auto_results, auto_summary = calc.build_calculation(
    t_employees, 2566, t_settings, method="balanced",
)
auto_top = max(r["percent_increase"] for r in auto_results if r["eligible"])
cust_results, cust_summary = calc.build_calculation(
    t_employees, 2566, t_settings, method="custom", custom_shape="balanced",
    custom_top_pct=auto_top,
)
check(cust_summary["total_used"] >= auto_summary["total_used"] * 0.97,
      f"v1.37.57: กำหนดเองที่ T เดียวกับอัตโนมัติ ใช้วงเงินได้ใกล้เคียงกัน "
      f"(กำหนดเอง {cust_summary['total_used']:.0f} vs อัตโนมัติ {auto_summary['total_used']:.0f})")

cust_el = [r for r in cust_results if r["eligible"]]
pcts = sorted((r["percent_increase"] for r in cust_el), reverse=True)
ratio = pcts[-1] / pcts[0] * 100 if pcts[0] else 0
check(ratio > 10.0,
      f"v1.37.57: คนต่ำสุดไม่ได้ติดอยู่ที่ ~5% ของคนสูงสุดอีกแล้ว (ตอนนี้ {ratio:.0f}%)")
check(cust_summary["total_used"] <= cust_summary["total_budget"],
      "v1.37.57: ยังไม่เกินวงเงินรวมหลังแก้ floor_ratio")

# ---------- 8: v1.37.58 — โหมด "กำหนดส่วนต่าง" เอง (custom_floor_ratio) ----------
# เว้นว่าง = auto (พฤติกรรมเดิม v1.37.57) / ใส่ค่า = บังคับส่วนต่างนั้น และหา T ให้เองถ้าไม่ได้ระบุ T
def _ratio_of(results):
    el = [r for r in results if r["eligible"]]
    p = sorted((r["percent_increase"] for r in el), reverse=True)
    return (p[-1] / p[0] * 100) if p and p[0] else 0.0


for target in (0.50, 0.70, 0.80):
    res_r, sum_r = calc.build_calculation(
        t_employees, 2566, t_settings, method="custom", custom_shape="balanced",
        custom_top_pct=None, custom_floor_ratio=target,
    )
    got = _ratio_of(res_r)
    check(abs(got - target * 100) <= 2.0,
          f"v1.37.58: กำหนดส่วนต่าง {target*100:.0f}% (เว้น T) -> ได้จริง {got:.0f}%")
    check(sum_r["total_used"] <= sum_r["total_budget"],
          f"v1.37.58: ส่วนต่าง {target*100:.0f}% ไม่เกินวงเงินรวม")
    check(sum_r["total_used"] > 0,
          f"v1.37.58: ส่วนต่าง {target*100:.0f}% เว้น T ไว้ -> ต้องคำนวณจริง ไม่ใช่ 0% ทุกคน")

# เว้นว่างทั้งคู่ต้องยังเป็นพฤติกรรมเดิม (0% ทุกคน + โชว์ % อ้างอิง)
res_blank, _ = calc.build_calculation(
    t_employees, 2566, t_settings, method="custom", custom_shape="balanced",
    custom_top_pct=None, custom_floor_ratio=None,
)
check(all(r["percent_increase"] == 0.0 for r in res_blank if r["eligible"]),
      "v1.37.58: เว้นทั้ง T และส่วนต่าง -> ยังได้ 0% ทุกคนเหมือนเดิม (ไม่เปลี่ยนพฤติกรรมเดิม)")

# custom_floor_ratio=None ต้องให้ผลเท่ากับตอนไม่ส่งพารามิเตอร์นี้เลย (backward compatible)
res_a, sum_a = calc.build_calculation(
    t_employees, 2566, t_settings, method="custom", custom_shape="balanced", custom_top_pct=5.2)
res_b, sum_b = calc.build_calculation(
    t_employees, 2566, t_settings, method="custom", custom_shape="balanced", custom_top_pct=5.2,
    custom_floor_ratio=None)
check(sum_a["total_used"] == sum_b["total_used"],
      "v1.37.58: ส่งส่วนต่างเป็น None ให้ผลเท่ากับไม่ส่งเลย (ของเดิมไม่พัง)")

# ---------- 9: v1.37.59 — วิธี "สมดุล" ก็กำหนดส่วนต่างเองได้ (T ยังหาอัตโนมัติ) ----------
for target in (0.60, 0.80):
    res_b, sum_b2 = calc.build_calculation(
        t_employees, 2566, t_settings, method="balanced", custom_floor_ratio=target)
    got_b = _ratio_of(res_b)
    check(abs(got_b - target * 100) <= 2.0,
          f"v1.37.59: สมดุล + กำหนดส่วนต่าง {target*100:.0f}% -> ได้จริง {got_b:.0f}%")
    check(sum_b2["total_used"] <= sum_b2["total_budget"],
          f"v1.37.59: สมดุล + ส่วนต่าง {target*100:.0f}% ไม่เกินวงเงินรวม")

res_auto, sum_auto = calc.build_calculation(t_employees, 2566, t_settings, method="balanced")
res_none, sum_none = calc.build_calculation(
    t_employees, 2566, t_settings, method="balanced", custom_floor_ratio=None)
check(sum_auto["total_used"] == sum_none["total_used"],
      "v1.37.59: สมดุล + ส่วนต่าง None ให้ผลเท่ากับไม่ส่งเลย (auto เหมือนเดิม)")

# วิธีที่ไม่ได้ใช้ floor_ratio ต้องไม่ถูกกระทบเลยแม้ส่งค่ามา
for m in ("rank", "proportional", "tier"):
    plain = calc.build_calculation(t_employees, 2566, t_settings, method=m)[1]["total_used"]
    with_fr = calc.build_calculation(
        t_employees, 2566, t_settings, method=m, custom_floor_ratio=0.7)[1]["total_used"]
    check(plain == with_fr,
          f"v1.37.59: method={m} ไม่ได้รับผลกระทบจาก custom_floor_ratio (ใช้เงินเท่าเดิม)")

# ---------- 10: v1.37.60 — summary ต้องบอกเสมอว่า "ส่วนต่าง" ที่ใช้จริงเป็นเท่าไร มาจากไหน ----------
_, sum_disc_auto = calc.build_calculation(t_employees, 2566, t_settings, method="balanced")
check(sum_disc_auto.get("floor_ratio_used") is not None,
      f"v1.37.60: สมดุล auto -> บอกส่วนต่างที่ใช้จริง ({sum_disc_auto.get('floor_ratio_used')}%)")
check(sum_disc_auto.get("floor_ratio_is_auto") is True,
      "v1.37.60: สมดุล auto -> ระบุว่าเป็นค่าที่ระบบเลือกให้ ไม่ใช่ผู้ใช้กำหนด")
check(sum_disc_auto.get("floor_ratio_tie_range") is not None,
      f"v1.37.60: บอกช่วงค่าที่ใช้วงเงินเท่ากัน {sum_disc_auto.get('floor_ratio_tie_range')} "
      f"(ผู้ใช้จะได้รู้ว่าเลือกค่าอื่นได้โดยไม่เสียงบ)")

_, sum_disc_manual = calc.build_calculation(
    t_employees, 2566, t_settings, method="balanced", custom_floor_ratio=0.8)
check(sum_disc_manual.get("floor_ratio_used") == 80.0,
      "v1.37.60: กำหนดเอง 80% -> summary บอก 80.0 ตรงกัน")
check(sum_disc_manual.get("floor_ratio_is_auto") is False,
      "v1.37.60: กำหนดเอง -> ระบุว่าไม่ใช่ค่าที่ระบบเลือกให้")

for m in ("rank", "proportional", "tier"):
    _, sm = calc.build_calculation(t_employees, 2566, t_settings, method=m)
    check(sm.get("floor_ratio_used") is None,
          f"v1.37.60: method={m} ไม่ได้ใช้ส่วนต่าง -> ไม่ต้องรายงานค่านี้")

# ---------- 11: v1.37.66 — override "ขั้นลดหลั่นต่ออันดับ" จากหน้าคำนวณ ----------
step_results = {}
for stp in (0.15, 0.35, 0.60):
    r_s, s_s = calc.build_calculation(
        t_employees, 2566, t_settings, method="rank", custom_rank_step=stp)
    step_results[stp] = _ratio_of(r_s)
    check(s_s["total_used"] <= s_s["total_budget"],
          f"v1.37.66: rank + step={stp} ไม่เกินวงเงินรวม")
check(step_results[0.15] > step_results[0.35] > step_results[0.60],
      f"v1.37.66: step ยิ่งมาก ช่วงยิ่งถ่าง (ส่วนต่าง {step_results[0.15]:.0f}% > "
      f"{step_results[0.35]:.0f}% > {step_results[0.60]:.0f}%)")

_, s_none = calc.build_calculation(t_employees, 2566, t_settings, method="rank")
_, s_same = calc.build_calculation(
    t_employees, 2566, t_settings, method="rank",
    custom_rank_step=t_settings["rank_step_percent"])
check(s_none["total_used"] == s_same["total_used"],
      "v1.37.66: ไม่ส่ง step = ส่งค่าเดียวกับในตั้งค่า (เว้นว่าง = ใช้ค่าจากตั้งค่า)")

for m in ("proportional", "tier", "balanced"):
    plain = calc.build_calculation(t_employees, 2566, t_settings, method=m)[1]["total_used"]
    with_s = calc.build_calculation(
        t_employees, 2566, t_settings, method=m, custom_rank_step=0.9)[1]["total_used"]
    check(plain == with_s, f"v1.37.66: method={m} ไม่ได้รับผลกระทบจาก custom_rank_step")

print()
if FAILS:
    print(f"❌ {len(FAILS)} CHECK(S) FAILED")
    sys.exit(1)
print("✅ ALL TESTS PASSED (CUSTOM MODE LEFTOVER-BUDGET TOP-UP)")
