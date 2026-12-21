# -*- coding: utf-8 -*-
"""
app/core/calc.py
ประกอบผลการคำนวณเลื่อนค่าตอบแทนพนักงานราชการทั้งตาราง

อ้างอิง: ระเบียบสำนักนายกรัฐมนตรีว่าด้วยพนักงานราชการ พ.ศ. 2547 และประกาศ
คณะกรรมการบริหารพนักงานราชการ เรื่อง ค่าตอบแทนของพนักงานราชการ ข้อ 7:
  (1) ต้องปฏิบัติงานในรอบปีที่แล้วมาไม่น้อยกว่า 8 เดือน   -> tenure.py
  (2) ผลประเมินไม่ต่ำกว่าระดับดี เลื่อนได้ไม่เกินร้อยละ 6  -> allocation.py (เพดานรายคน)
      วงเงินรวมไม่เกินร้อยละ 4 ของอัตราค่าตอบแทน ณ 1 ก.ย.  -> total_budget ด้านล่าง

หมายเหตุเรื่องฐานวงเงิน: ข้อ 7 วรรคท้ายเขียนว่า "ร้อยละ 4 ของอัตราค่าตอบแทน
พนักงานราชการ ณ วันที่ 1 กันยายน" คือฐานของ **ทุกคน** ไม่ใช่เฉพาะผู้มีสิทธิ์เลื่อน
(ยืนยันจากคำสั่งจริง: 205,350 x 4% = 8,214 โดยรวมเงินเดือนคนที่ไม่ครบ 8 เดือนด้วย)
จึงคิด total_salary_all จากพนักงานทุกคนที่ส่งเข้ามา — อย่าเผลอ "แก้" ให้นับเฉพาะ
ผู้มีสิทธิ์ เพราะจะทำให้วงเงินน้อยกว่าที่ระเบียบให้

โมดูลนี้ไม่รู้จัก FastAPI/HTTP และไม่แตะฐานข้อมูล — รับ dict เข้า คืน dict ออก
"""
import math
import json

from app.core import tenure as _tenure
from app.core import allocation as _alloc

# --- re-export เพื่อความเข้ากันได้กับโค้ด/เทสเดิมที่ import จาก calc ---
round_up_10 = _alloc.round_up_10
pct_per_10_baht = _alloc.pct_per_10_baht
fiscal_year_range = _tenure.fiscal_year_range
months_of_service_in_fy = _tenure.months_of_service_in_fy
is_eligible = _tenure.is_eligible
_score_tier = _alloc.score_tier


def _optional_float(value, default):
    """ค่าที่ "ว่าง" (None/"") แปลว่าไม่จำกัด ไม่ใช่ศูนย์ — กันเคสตั้งค่าว่างแล้วกลายเป็น 0"""
    if value is None or value == "":
        return default
    return float(value)


def _parse_job_group_ranges(raw):
    """รองรับทั้ง raw JSON string (จาก db.get_all_settings()) และ list of dict ที่ parse แล้ว (จาก
    db.get_effective_settings()) — คืน dict {id: {id,label,min,max}} เสมอ ไม่ว่า input จะมาแบบไหน"""
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except (ValueError, TypeError):
            raw = []
    if not isinstance(raw, list):
        raw = []
    return {str(g.get("id")): g for g in raw if isinstance(g, dict) and g.get("id")}


def read_settings(settings):
    """แปลง dict ค่าตั้งค่า (ค่าที่มาจาก DB เป็น string ได้) เป็นตัวเลขที่ใช้จริง
    รวมไว้ที่เดียวเพื่อไม่ให้ build_calculation กับ recompute_remaining อ่านคนละแบบ"""
    min_score_di = float(settings.get("min_score_for_di", 75))
    tier_score_1 = float(settings.get("tier_score_1", 95))
    tier_score_2 = float(settings.get("tier_score_2", 85))
    tier_score_4 = float(settings.get("tier_score_4", 65))
    if not (0 <= tier_score_4 < min_score_di < tier_score_2 < tier_score_1 <= 100):
        raise ValueError(
            "เกณฑ์คะแนนไม่ถูกต้อง: ต้องเรียงจากมากไปน้อย "
            "ดีเด่น > ดีมาก > ดี > พอใช้ (เช่น 95 / 85 / 75 / 65)"
        )
    return {
        "min_months": int(float(settings.get("min_tenure_months", 8))),
        "max_percent": float(settings.get("max_percent_per_person", 6)),
        "budget_percent": float(settings.get("total_budget_percent", 4)),
        "min_score_di": min_score_di,
        "step": float(settings.get("rank_step_percent", 0.35)),
        # v1.38.21: เพดานเงินเดือนตามกลุ่มงาน (จากหน้าตั้งค่า) — เก็บเป็น dict เดียว {id: {min,max,label}}
        # ให้ค้นด้วย job_group ของแต่ละคนได้เร็ว แทนที่จะเป็น list ต้องวนหาทุกครั้ง — ใช้ครอบเพดานผลลัพธ์
        # หลังคำนวณเสร็จ (ดู _apply_job_group_ceiling ท้ายไฟล์) ก่อนหน้านี้ตารางนี้มีแค่ไว้โชว์เตือนในหน้า
        # เว็บเฉยๆ (v1.38.15) ไม่เคยถูกใช้บังคับผลคำนวณจริงเลย ทำให้บางคนได้เงินเดือนหลังขึ้นเกินเพดานที่
        # ตั้งไว้ได้ (ผู้ใช้รายงานเจอเคสนี้จริง)
        #
        # v1.38.22: settings["job_group_salary_ranges"] มาได้ 2 รูปแบบแล้วแต่ผู้เรียก — บาง route (เช่น
        # export_excel) ส่ง dict ดิบจาก db.get_all_settings() มาตรงๆ ซึ่งค่านี้ยังเป็น JSON string ไม่
        # ได้ parse ส่วน db.get_effective_settings() (ที่ build_calculation ปกติใช้) parse เป็น list of
        # dict ให้แล้ว — ต้องรองรับทั้งคู่ ไม่งั้น export_excel พังทันที (AttributeError: 'str' object
        # has no attribute 'get' ตอนวนเป็น list แต่ได้ตัวอักษรของ string แทน)
        "job_group_ranges": _parse_job_group_ranges(settings.get("job_group_salary_ranges")),
        # เกณฑ์ "ดี" (ตัวที่ 3) ใช้ค่าเดียวกับ min_score_for_di เสมอ เพราะเป็นเกณฑ์
        # ขั้นต่ำของการมีสิทธิ์เลื่อนค่าตอบแทนด้วย
        "tier_thresholds": (tier_score_1, tier_score_2, min_score_di, tier_score_4),
        # [v1.42.0] ยอดสะสม — ดู _pay_carry_forward() และ _apply_job_group_ceiling()
        # job_group_overflow_carry: 0 = แบ่งให้คนอื่น, 1 = เก็บสะสม, 2 = [v1.46.0] แบ่งให้คนอื่น + บันทึกสถิติ
        "overflow_carry": _overflow_mode(settings) == 1,
        "capped_record": _overflow_mode(settings) == 2,
        "carry_in_base": _flag(settings.get("carry_in_base")),
        # [v1.42.2] ใช้ได้เฉพาะโหมดเก็บสะสม (ส่วนเกินถูก "หักเก็บสะสม" จริง จึงแสดง % เต็มได้)
        "capped_pct_full": _overflow_mode(settings) == 1 and _flag(settings.get("capped_pct_full")),
    }


def _overflow_mode(settings):
    """[v1.46.0] โหมดส่วนเกินเพดานกลุ่มงาน 0/1/2 (ค่าเก่าที่เป็น "1"/True = 1)"""
    v = settings.get("job_group_overflow_carry")
    try:
        mode = int(float(v))
    except (TypeError, ValueError):
        return 1 if _flag(v) else 0
    return mode if mode in (0, 1, 2) else 0


def _flag(value):
    """ค่าเปิด/ปิดจากหน้าตั้งค่า (มาเป็น "1"/"0"/1.0/None/True ได้)"""
    if value in (None, ""):
        return False
    if isinstance(value, str):
        return value.strip().lower() in ("1", "1.0", "true", "yes", "on")
    return bool(value)


def _floor_round(value, decimal_places):
    """ปัด "ลง" (ไม่ปัดขึ้น) ที่ตำแหน่งทศนิยมที่กำหนด — ใช้กับ percent_final เพื่อกันไม่ให้ผลคูณย้อนกลับ
    (salary_before * percent_final / 100) เกินยอด amount_increase ที่จ่ายจริง เช่น เงินเดือน 27,650
    เงินจริง 1,100 บาท: % จริง = 3.9783...% ถ้าปัดปกติ (round half up) จะได้ 3.98% ซึ่งคูณกลับได้
    1,100.47 บาท "เกิน" ยอดที่จ่ายจริง — ปัดลงเป็น 3.97% แทน คูณกลับได้ 1,097.71 บาท ไม่เกินยอดจริงแน่นอน
    (ปัดเผื่อไว้ 1e-9 ก่อน กัน floating-point error ทำให้ค่าที่ควรลงตัวพอดี เช่น 3.980000000002 กลับถูก
    floor ผิดเป็น 3.97 ทั้งที่ควรเป็น 3.98 พอดี)
    """
    factor = 10 ** decimal_places
    return math.floor(round(value + 1e-9, decimal_places + 6) * factor) / factor


def _apply_job_group_ceiling(eligible, cfg, decimal_places=2):
    """v1.38.21: ครอบเงินเดือนหลังขึ้นไม่ให้เกินเพดานกลุ่มงาน (ถ้ามีตั้งไว้และคนนั้นระบุกลุ่มงาน) — ปัดลง
    เป็นหลักสิบ (ตรงข้ามกับ round_up_10 ปกติ) เพื่อรับประกันว่าจะไม่เกินเพดานเป๊ะๆ แม้จะขัดกับกฎปัดขึ้น
    ปกติของ คพร. ก็ตาม เพราะการไม่เกินเพดานสำคัญกว่า ถ้าเงินเดือนก่อนขึ้นเกินเพดานอยู่แล้ว (เช่น ตั้งเพดาน
    หลังจากมีคนเงินเดือนสูงเกินไปแล้วในอดีต) จะไม่ได้ขึ้นเลยรอบนี้ (ไม่ปรับลดเงินเดือนเดิมให้ ตัดแค่ส่วน
    เพิ่มใหม่เป็น 0)

    v1.38.25: งบที่ประหยัดได้จากการครอบเพดาน (freed budget) ตอนนี้ถูกแจกจ่ายกลับไปให้คนอื่นที่ยังไม่ติด
    เพดานต่อ แทนที่จะปล่อยกองไว้เป็นวงเงินคงเหลือเฉยๆ เหมือนเดิม (v1.38.21 ตัดสินใจไม่ redistribute
    ตอนแรก แต่ผู้ใช้อยากให้แจกต่อ) — ดู _redistribute_job_group_freed_budget() ท้ายฟังก์ชันนี้

    คืนค่า: จำนวนเงินรวมที่ถูกครอบออกไป (freed budget รอบนี้) ให้ผู้เรียกใช้แจกจ่ายต่อ
    """
    ranges = cfg.get("job_group_ranges") or {}
    if not ranges:
        return 0
    freed_total = 0
    for e in eligible:
        group = ranges.get(str(e.get("job_group") or ""))
        if not group:
            continue
        ceiling = group.get("max")
        if ceiling is None:
            continue
        ceiling = float(ceiling)
        if e["salary_after"] <= ceiling:
            continue
        original_amount = e["amount_increase"]
        # [v1.42.2] เก็บ % และเงินก่อนชนเพดานไว้ (ใช้แสดงในชีตตรวจสอบ และโหมด "แสดง % เต็ม")
        # ไม่นับยอดสะสมที่จ่ายปีนี้ (carry_paid) — % ก่อนชนเพดาน = เฉพาะการเลื่อนของปีนี้
        paid = e.get("carry_paid", 0) or 0
        this_year_before_cap = e.get("amount_plan", original_amount - paid)
        e["percent_before_cap"] = e.get("percent_plan", (
            _floor_round(this_year_before_cap / e["salary_before"] * 100, decimal_places)
            if e["salary_before"] else 0.0))
        e["amount_before_cap"] = this_year_before_cap
        capped_amount = int((ceiling - e["salary_before"]) // 10) * 10
        if capped_amount < 0:
            capped_amount = 0
        capped_pct = (_floor_round((capped_amount / e["salary_before"]) * 100, decimal_places)
                      if e["salary_before"] else 0.0)
        # [v1.43.1] เงินเดือนเกินเพดานอยู่แล้ว -> เงินก่อนปัดต้องเป็น 0 ไม่ใช่ติดลบ (เดิมโชว์ -10,680)
        e["amount_increase_raw"] = round(max(0.0, min(e["amount_increase_raw"], ceiling - e["salary_before"])), 2)
        e["amount_increase"] = capped_amount
        e["salary_after"] = e["salary_before"] + capped_amount
        e["percent_final"] = capped_pct
        # v1.38.24: เดิมครอบแค่ percent_final (เลขที่เอาไปกรอกเอกสารจริง) แต่ตารางเปรียบเทียบ/Matrix/
        # ตารางรายละเอียดหลักโชว์ percent_increase เป็นตัวเลข % หลักที่เห็นบนสุดเสมอ (ไม่ใช่ percent_final)
        # — ผู้ใช้เจอว่าคนที่ถูกครอบจนได้ +0 บาท ยังเห็น % เดิม (เช่น 4.68%) ค้างอยู่ทั้งที่เงินจริงคือ 0 —
        # ต้องครอบ percent_increase (ตัวเลข % หลักที่โชว์) กับ percent_base/percent_topup (ใช้ประกอบ
        # tooltip แจกแจงที่มาของ %) ให้ตรงกับเงินจริงทั้งหมดด้วย ไม่ใช่แค่ percent_final ตัวเดียว
        e["percent_increase"] = capped_pct
        e["percent_base"] = capped_pct
        e["percent_topup"] = 0.0
        e["capped_by_job_group_ceiling"] = True
        # [v1.46.0] สถิติย้อนหลัง: เงินเลื่อนของปีนี้ที่ควรได้ตามผลประเมิน แต่ได้ไม่ครบเพราะเพดานกลุ่มงาน
        # (ไม่นับยอดสะสมที่จ่าย) — เฉพาะโหมด 2 "แบ่งให้คนอื่น + บันทึกสถิติ": ยังแจกต่อตามเดิม ไม่ได้เก็บไว้จ่าย
        if cfg.get("capped_record"):
            e["capped_shortfall"] = max(0, this_year_before_cap - max(0, capped_amount - paid))
        if paid:
            # % ของเงินจริงปีนี้ ไม่นับยอดสะสมที่จ่าย (โหมด % เต็มจะเขียนทับด้านล่าง)
            e["percent_display"] = (_floor_round(max(0, capped_amount - paid) / e["salary_before"] * 100, decimal_places)
                                    if e["salary_before"] else 0.0)
        note = f"ถูกจำกัดไม่ให้เกินเพดานกลุ่มงาน \"{group.get('label', '')}\" ({round(ceiling):,.0f} บาท)"
        e["remark"] = f"{e['remark']} · {note}".strip(" ·") if e.get("remark") else note
        freed_total += original_amount - capped_amount
        if cfg.get("overflow_carry"):
            # [v1.42.0] เก็บส่วนที่ได้ไม่ครบไว้เป็นยอดสะสมของคนนั้น ไม่แบ่งให้ใคร
            added = original_amount - capped_amount
            e["carry_added"] = e.get("carry_added", 0) + added
            if cfg.get("capped_pct_full"):
                # แสดง % เต็มก่อนชนเพดาน: เงินที่จ่ายยังเป็นเงินจริง ส่วนเกินหักเก็บสะสม
                e["percent_display"] = e["percent_before_cap"]
                e["remark"] += (f" · เลื่อน {e['percent_before_cap']:g}% = {this_year_before_cap:,.0f} บาท"
                                f" จ่ายจริง {max(0, capped_amount - paid):,.0f} บาท"
                                f" หักเก็บสะสม {this_year_before_cap - max(0, capped_amount - paid):,.0f} บาท")
            else:
                e["remark"] += f" · เก็บสะสมไว้ให้ {added:,.0f} บาท"
    if freed_total > 0 and not cfg.get("overflow_carry"):
        _redistribute_job_group_freed_budget(eligible, ranges, freed_total, cfg, decimal_places)
    return freed_total


def _redistribute_job_group_freed_budget(eligible, ranges, freed_total, cfg, decimal_places=2):
    """แจกงบที่ประหยัดได้จากคนที่ติดเพดานกลุ่มงาน ให้คนอื่นที่ยังมีที่ว่างเหลือ (ดู _distribute_equal_percent)"""
    candidates = [e for e in eligible if not e.get("capped_by_job_group_ceiling")]
    _distribute_equal_percent(
        candidates, ranges, freed_total, cfg, decimal_places,
        note_fmt="ได้เพิ่ม {give:,.0f} บาท จากงบที่ประหยัดได้จากคนที่ติดเพดานกลุ่มงาน",
        flag="received_job_group_topup",
    )


def fill_remaining(rows, settings, decimal_places=2):
    """ปุ่ม "แจกส่วนที่เหลือให้อัตโนมัติ": เอาวงเงินคงเหลือ (ปัดลงหลักสิบ) แจกเป็น % เท่ากันให้ผู้มีสิทธิ์ที่
    ยังไม่ถึงเพดาน — ไม่แตะแถวที่ผู้ใช้ปรับเอง (manual) และไม่แตะผู้ไม่มีสิทธิ์ คืน (rows, summary)"""
    cfg = read_settings(settings)
    rows = [dict(r) for r in rows]
    total_salary_all, total_budget = _budget_for(rows, cfg)
    used = sum(r.get("amount_increase", 0) for r in rows)
    remaining = total_budget - used
    candidates = [r for r in rows if r.get("eligible") and not r.get("manual")]
    if remaining >= 10 and candidates:
        _distribute_equal_percent(
            candidates, cfg.get("job_group_ranges") or {}, remaining, cfg, decimal_places,
            note_fmt="ได้เพิ่ม {give:,.0f} บาท จากวงเงินคงเหลือ",
            flag="received_leftover_topup",
        )
    return rows, _summary(rows, total_salary_all, total_budget)


def _distribute_equal_percent(candidates, ranges, budget, cfg, decimal_places, note_fmt, flag):
    """แจกงบก้อนหนึ่ง (budget) ให้ candidates ที่ยังมีที่ว่างเหลือ

    ที่ว่างของแต่ละคน = min(เพดาน max_percent ต่อคน, เพดานกลุ่มงานของตัวเองถ้ามี) - สิ่งที่ได้อยู่แล้ว

    แจกเป็น "% เท่ากันทุกคน" (ไม่ใช่บาทเท่ากัน) เพื่อรักษาหลัก "คะแนนสูงกว่าต้องได้ % ไม่น้อยกว่า
    คะแนนต่ำกว่า" — ถ้าแจกบาทเท่ากัน คนเงินเดือนน้อยจะได้ % เพิ่มมากกว่า ทำให้ลำดับกลับด้านได้
    หา % ที่เพิ่ม (delta) ด้วย binary search: ค่ามากที่สุดที่ยอดรวมที่แจก (ปัดลงหลักสิบรายคน และไม่เกิน
    ที่ว่างของแต่ละคน) ยังไม่เกิน budget ส่วนที่แจกไม่หมดปล่อยเป็นวงเงินคงเหลือตามปกติ
    """
    max_percent_cfg = float(cfg.get("max_percent") or 0)
    candidates = [e for e in candidates if e.get("salary_before")]
    if not candidates or budget < 10:
        return

    headrooms = {}
    for e in candidates:
        room = max(0.0, e["salary_before"] * max_percent_cfg / 100 - e["amount_increase"])
        group = ranges.get(str(e.get("job_group") or ""))
        if group and group.get("max") is not None:
            room = min(room, max(0.0, float(group["max"]) - e["salary_after"]))
        headrooms[e["emp_id"]] = int(room // 10) * 10
    candidates = [e for e in candidates if headrooms[e["emp_id"]] > 0]
    if not candidates:
        return

    def gives_at(delta):
        out = {}
        for e in candidates:
            give = int((e["salary_before"] * delta / 100) // 10) * 10
            out[e["emp_id"]] = min(give, headrooms[e["emp_id"]])
        return out

    lo, hi = 0.0, max_percent_cfg or 100.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if sum(gives_at(mid).values()) <= budget:
            lo = mid
        else:
            hi = mid
    received = gives_at(lo)

    for e in candidates:
        give = received.get(e["emp_id"], 0)
        if give <= 0:
            continue
        salary = e["salary_before"]
        e["amount_increase"] += give
        e["salary_after"] += give
        e["amount_increase_raw"] = round(e.get("amount_increase_raw", 0) + give, 2)
        # % ตามเกณฑ์ที่เพิ่ม = delta เท่ากันทุกคน (ไม่ใช่ give/salary ที่มีเศษจากการปัดหลักสิบ ซึ่งจะทำให้ลำดับ
        # percent_increase แกว่ง) ยกเว้นคนที่ติดที่ว่างของตัวเองก่อน ใช้ % จริงที่ได้รับแทน
        added_pct = lo if give < headrooms[e["emp_id"]] else min(lo, give / salary * 100)
        e["percent_topup"] = round(e.get("percent_topup", 0.0) + added_pct, decimal_places)
        e["percent_increase"] = round(e.get("percent_base", 0.0) + e["percent_topup"], decimal_places)
        e["percent_final"] = _floor_round(e["amount_increase"] / salary * 100, decimal_places)
        e[flag] = True
        amount_key = flag.replace("received_", "") + "_amount"
        e[amount_key] = e.get(amount_key, 0) + give
        note = note_fmt.format(give=give)
        e["remark"] = f"{e['remark']} · {note}".strip(" ·") if e.get("remark") else note


def _init_carry(r):
    """[v1.42.0] ฟิลด์ยอดสะสมของแต่ละแถว: ยกมา / จ่ายปีนี้ / เพิ่มปีนี้ / คงเหลือยกไป"""
    r["carry_in"] = float(r.get("carry_in") or 0)
    r["carry_paid"] = 0
    r["carry_added"] = 0
    r["capped_shortfall"] = 0  # [v1.46.0] สถิติ: ควรได้ปีนี้แต่ติดเพดานกลุ่มงาน (บาท)
    return r


def _finish_carry(r):
    r["carry_out"] = round(r["carry_in"] - r.get("carry_paid", 0) + r.get("carry_added", 0), 2)
    return r


def _add_note(e, note):
    e["remark"] = f"{e['remark']} · {note}".strip(" ·") if e.get("remark") else note


def _explain_rows(rows, cfg):
    """หมายเหตุให้ตัวเลขทุกตัวมีที่มา (ข้อความเท่านั้น ไม่แตะเงิน)"""
    ranges = cfg.get("job_group_ranges") or {}
    for r in rows:
        if not r.get("eligible"):
            continue
        paid = r.get("carry_paid", 0) or 0
        if paid:
            _add_note(r, f"เงินที่ได้ {r['amount_increase']:,.0f} = เลื่อนปีนี้ {r['amount_increase'] - paid:,.0f}"
                         f" + จ่ายยอดสะสมเก่า {paid:,.0f} บาท")
        if (r.get("carry_in") or r.get("carry_added")) and r.get("carry_out", 0) > 0:
            _add_note(r, f"ยอดสะสมคงเหลือยกไป {r['carry_out']:,.0f} บาท")
        group = ranges.get(str(r.get("job_group") or ""))
        if (group and group.get("max") is not None and not r.get("capped_by_job_group_ceiling")
                and r.get("amount_increase", 0) > 0 and r["salary_after"] >= float(group["max"]) - 0.005):
            _add_note(r, f"เงินเดือนถึงเพดานกลุ่มงานแล้ว ({float(group['max']):,.0f}) — ปีหน้าเลื่อนไม่ได้ถ้าเพดานไม่ขยับ")


def _remaining_reason(rows, summary, cfg):
    """ทำไมยังเหลือวงเงิน (ช่วยตอบ "เลือกแบ่งให้คนอื่นแล้วทำไมเงินเหลือ")"""
    if summary.get("remaining", 0) < 10:
        return ""
    ranges = cfg.get("job_group_ranges") or {}
    open_room = 0
    for r in rows:
        if not r.get("eligible") or r.get("manual"):
            continue
        room = _person_cap_amount(r["salary_before"], cfg) - r.get("amount_increase", 0)
        group = ranges.get(str(r.get("job_group") or ""))
        if group and group.get("max") is not None:
            room = min(room, float(group["max"]) - r["salary_after"])
        if room >= 10:
            open_room += 1
    if open_room == 0:
        return (f"ทุกคนที่มีสิทธิ์ได้ถึงเพดานต่อคน {cfg['max_percent']:g}% หรือเพดานกลุ่มงานแล้ว "
                "จึงแบ่งต่อไม่ได้")
    return f"ยังมี {open_room} คนที่รับเพิ่มได้ — ใช้ปุ่ม \"แจกส่วนที่เหลือ\" หรือปรับวิธีแบ่ง % ถ้าต้องการใช้วงเงินเพิ่ม"


def _person_cap_amount(salary, cfg):
    """เพดานเงินต่อคน (max_percent ของเงินเดือนจริง ปัดขึ้นหลักสิบแบบเดียวกับการปัดปกติ)"""
    return _alloc.round_up_10(salary * cfg["max_percent"] / 100) if salary else 0


def _job_group_room(e, cfg):
    """ที่ว่างก่อนชนเพดานกลุ่มงาน (บาท ปัดลงหลักสิบ) — None = ไม่มีเพดาน"""
    group = (cfg.get("job_group_ranges") or {}).get(str(e.get("job_group") or ""))
    if not group or group.get("max") is None:
        return None
    return max(0, int((float(group["max"]) - e["salary_before"]) // 10) * 10)


def _pay_carry_forward(eligible, cfg, budget):
    """[v1.42.0] จ่ายยอดสะสมยกมาก่อนคำนวณการเลื่อนปีนี้ (ใช้วงเงินของปีนี้)

    จ่ายได้ไม่เกิน: ยอดสะสม, ที่ว่างถึงเพดานกลุ่มงาน, เพดาน % ต่อคนของเงินเดือนจริง, วงเงินที่เหลือ
    ถ้าวงเงินไม่พอจ่ายทุกคน เรียงคะแนนสูงก่อน ส่วนที่จ่ายไม่ได้ยกไปปีถัดไป คืนยอดที่จ่ายรวม"""
    total_paid = 0
    for e in sorted(eligible, key=lambda x: -(x.get("final_score") or 0)):
        if e["carry_in"] < 10:
            continue
        room = _job_group_room(e, cfg)
        pay = min(e["carry_in"], _person_cap_amount(e["salary_before"], cfg), budget - total_paid)
        if room is not None:
            pay = min(pay, room)
        pay = int(pay // 10) * 10
        if pay <= 0:
            continue
        e["carry_paid"] = pay
        total_paid += pay
    return total_paid


def _merge_carry_payout(eligible, cfg, decimal_places):
    """รวมยอดสะสมที่จ่ายเข้ากับผลการเลื่อนปีนี้ แล้วครอบเพดาน % ต่อคนของเงินเดือนจริง
    (ตัดจากส่วนการเลื่อนปีนี้ ไม่ตัดยอดสะสมที่จ่าย)"""
    for e in eligible:
        paid = e.get("carry_paid", 0)
        # [v1.42.3] การเลื่อนของปีนี้ตามผลประเมิน ก่อนยอดสะสมเข้ามาเกี่ยว (ใช้เป็น % ที่แสดง)
        e["amount_plan"] = e["amount_increase"]
        e["percent_plan"] = (_floor_round(e["amount_increase"] / e["salary_before"] * 100, decimal_places)
                             if e["salary_before"] else 0.0)
        cap = _person_cap_amount(e["salary_before"], cfg)
        total = e["amount_increase"] + paid
        if total > cap:
            e["amount_increase"] = max(paid, cap)
            trimmed = total - e["amount_increase"]
            e["trimmed_by_person_cap"] = trimmed
            note = f"การเลื่อนปีนี้ถูกลด ให้รวมกับยอดสะสมที่จ่ายแล้วไม่เกินเพดานต่อคน {cfg['max_percent']:g}%"
            if cfg.get("overflow_carry") and trimmed > 0:
                # โหมดเก็บสะสม: ส่วนที่ถูกลดยังเป็นของคนนั้น เก็บเข้ายอดสะสมต่อ ไม่หายไป
                e["carry_added"] = e.get("carry_added", 0) + trimmed
                note += f" (เก็บสะสมไว้ให้ {trimmed:,.0f} บาท)"
            e["remark"] = f"{e['remark']} · {note}".strip(" ·") if e.get("remark") else note
        else:
            e["amount_increase"] = total
        e["salary_after"] = e["salary_before"] + e["amount_increase"]
        if e["salary_before"]:
            e["percent_final"] = _floor_round(e["amount_increase"] / e["salary_before"] * 100, decimal_places)
        if paid:
            e["amount_increase_raw"] = round(e.get("amount_increase_raw", 0) + paid, 2)
            # [v1.42.3] % ที่แสดงไม่นับยอดสะสมที่จ่าย: % = เฉพาะการเลื่อนของปีนี้ ÷ เงินเดือนจริง
            # (เงินที่จ่ายรวมยอดสะสมแล้ว ดูหมายเหตุ/คอลัมน์ยอดสะสม)
            # ส่วนที่ถูกลดเพราะยอดสะสมกินเพดาน 6% ถูกเก็บเข้ายอดสะสม จึงแสดง % ตามผลประเมินของปีนี้เต็ม ๆ
            e["percent_display"] = e["percent_plan"]


def _apply_plan(rows, plan, decimal_places=2):
    """เขียนผลจาก AllocationPlan ลงในแถวผลลัพธ์ (ลำดับต้องตรงกับ candidates)"""
    for i, r in enumerate(rows):
        pct = plan.percents[i]
        raw = r["salary_before"] * pct / 100
        amount = plan.amounts[i]
        r["percent_base"] = plan.base[i]
        r["percent_topup"] = plan.topup[i]
        # percent_increase = % ตามเกณฑ์ล้วนๆ (ยังคงตรงนี้ไว้เหมือนเดิม) — ใช้เป็นตัวจัดลำดับ/ตรวจสอบ
        # ความยุติธรรม (คะแนนสูงกว่าต้องได้ % ≥ คะแนนต่ำกว่าเสมอ) ถ้าคำนวณย้อนกลับจากเงินหลังปัดเศษแทน
        # จะทำให้เดี๋ยวคะแนนสูงกว่าได้ % ต่ำกว่าได้ (เพราะการปัดขึ้นหลักสิบขึ้นกับเงินเดือนของแต่ละคนด้วย
        # ไม่ใช่แค่คะแนน) — เคยลองทำแล้วพังตรงนี้เอง (ดู CHANGELOG v1.37.31 ที่ถอนกลับ) จึงคงพฤติกรรมเดิม
        r["percent_increase"] = round(pct, decimal_places)
        r["amount_increase_raw"] = round(raw, 2)
        r["amount_increase"] = amount
        # percent_final = % ที่คำนวณย้อนกลับจากเงินที่ได้รับจริงหลังปัดขึ้นหลักสิบแล้ว — ไม่ใช้ตัดสินลำดับ/
        # เพดานอะไรเลย เป็นแค่ "เลขที่เอาไปกรอกเอกสารจริง" ให้ตรงกับเงินที่จ่ายจริงเป๊ะ (field เพิ่มใหม่
        # แยกจาก percent_increase เดิมโดยเจตนา กันปัญหาเรื่องลำดับคะแนนที่เจอไปแล้ว)
        # ใช้ _floor_round (ปัดลง) แทน round ปกติ — กันไม่ให้ % ที่โชว์คูณกลับ (salary*pct/100) ได้เงิน
        # "เกิน" ยอดที่จ่ายจริง ซึ่งจะดูเหมือนเอกสารระบุว่าจ่ายมากกว่าที่จ่ายจริง (ผิดหลักเอกสารราชการ)
        r["percent_final"] = (
            _floor_round((amount / r["salary_before"]) * 100, decimal_places) if r["salary_before"] else 0.0
        )
        r["salary_after"] = r["salary_before"] + amount
    return rows


def _apply_plan_on_base(rows, plan, decimal_places):
    """[v1.42.0] เหมือน _apply_plan แต่คิดเงินจาก calc_base (อาจรวมยอดสะสม) แล้วคืนค่าเงินเดือนจริง"""
    actual = [r["salary_before"] for r in rows]
    for r in rows:
        r["salary_before"] = r.get("calc_base", r["salary_before"])
    _apply_plan(rows, plan, decimal_places=decimal_places)
    for r, sal in zip(rows, actual):
        r["salary_before"] = sal
        r["salary_after"] = sal + r["amount_increase"]
        r["percent_final"] = _floor_round(r["amount_increase"] / sal * 100, decimal_places) if sal else 0.0
    return rows


def _clear_increase(r, remark=None):
    """ตั้งค่าแถวที่ไม่ได้เลื่อนให้เป็นศูนย์ครบทุกฟิลด์ (กันฟิลด์ค้างจากรอบก่อน)"""
    r["percent_base"] = 0.0
    r["percent_topup"] = 0.0
    r["percent_increase"] = 0.0
    r["percent_final"] = 0.0
    r["amount_increase_raw"] = 0.0
    r["amount_increase"] = 0
    r["salary_after"] = r["salary_before"]
    if remark is not None:
        r["remark"] = remark
    return r


def _summary(rows, total_salary_all, total_budget):
    total_used = sum(r["amount_increase"] for r in rows)
    return {
        "total_salary_all": total_salary_all,
        "total_budget": total_budget,
        "total_used": total_used,
        "remaining": round(total_budget - total_used, 2),
        "over_budget": total_used > total_budget,
        # [v1.42.0] ยอดสะสม
        "carry_paid_total": sum(r.get("carry_paid", 0) for r in rows),
        "carry_added_total": sum(r.get("carry_added", 0) for r in rows),
        "carry_out_total": round(sum(r.get("carry_out", r.get("carry_in", 0) or 0) for r in rows), 2),
        # [v1.46.0] สถิติ: รวมเงินที่ควรได้แต่ติดเพดานกลุ่มงานของปีนี้
        "capped_shortfall_total": sum(r.get("capped_shortfall", 0) or 0 for r in rows),
        "capped_count": sum(1 for r in rows if (r.get("capped_shortfall") or 0) > 0),
    }


def _budget_for(rows, cfg):
    # salary_before คือฐานค่าตอบแทนของปีที่ระบบถือเป็น snapshot ณ รอบคำนวณ
    # (โดยทั่วไปคือค่าที่ได้จากผลบันทึกปีก่อน/ฐานเงินเดือนที่นำเข้า)
    # รวมทุกคน ไม่ใช่เฉพาะผู้มีสิทธิ์ ตามข้อกำหนดเรื่องวงเงินรวม
    total_salary_all = sum(float(r.get("salary_before") or 0) for r in rows)
    return total_salary_all, round(total_salary_all * cfg["budget_percent"] / 100, 2)


def _eligibility(e, fiscal_year_be, cfg):
    """ตัดสินสิทธิ์ของพนักงานหนึ่งคน คืน (eligible, remark)
    คนข้อมูลไม่ครบต้องยังขึ้นในตาราง พร้อมบอกว่าขาดอะไร ไม่ใช่หายไปเงียบๆ"""
    start_date = e.get("start_date")
    score = e.get("final_score")
    if start_date is None:
        return False, "ไม่มีวันบรรจุ (กรอกข้อมูลพนักงานให้ครบก่อน จึงจะตรวจสอบเกณฑ์ %d เดือนได้)" % cfg["min_months"]
    reasons = []
    if not _tenure.is_eligible(start_date, fiscal_year_be, cfg["min_months"]):
        reasons.append("ปฏิบัติงานไม่ครบ %d เดือน" % cfg["min_months"])
    if score is None:
        reasons.append("ยังไม่มีคะแนนประเมิน")
    elif score < cfg["min_score_di"]:
        reasons.append("ผลประเมินต่ำกว่าระดับดี")
    return (not reasons), ", ".join(reasons)


def _leftover_suggestions(eligible, ceiling, limit=3):
    """[v1.37.52] ถ้ายังมีวงเงินคงเหลือ แนะนำว่าควร "หยอด" เพิ่มให้ใครก่อนตามลำดับความสำคัญ
    (คะแนนสูงสุดก่อน คนเงินเดือนน้อยกว่าก่อนถ้าคะแนนเท่ากัน เพราะใช้งบต่อคนน้อยกว่าในการขยับแต่ละ 10 บาท)
    ceiling: เพดาน % ที่ใช้เทียบว่ายังไม่ถึง — โหมด custom ใช้ T (ครอบด้วย max_percent องค์กรแล้ว)
    ส่วน 4 วิธีอัตโนมัติใช้ max_percent องค์กรตรงๆ (ไม่มีแนวคิด T)
    คืนลิสต์คนที่ยังไม่ถึงเพดาน พร้อม headroom_amount (บาทที่ยังเพิ่มได้อีกก่อนถึงเพดาน คำนวณจากเงินจริง
    หลังปัดขึ้นหลักสิบ ไม่ใช่ % ดิบ) เรียงจากคนที่ควรได้ก่อนไปคนที่ควรได้รองลงมา ไม่ผูกกับวงเงินคงเหลือ
    เป๊ะ ๆ (ผู้ใช้ปรับเองได้จริงผ่าน Matrix อยู่แล้ว นี่แค่ช่วยชี้ลำดับความสำคัญ)"""
    candidates = []
    for e in eligible:
        salary = e.get("salary_before") or 0
        if not salary:
            continue
        ceiling_amount = _alloc.round_up_10(salary * ceiling / 100)
        headroom = ceiling_amount - e.get("amount_increase", 0)
        if headroom > 0:
            candidates.append({
                "emp_id": e.get("emp_id"),
                "full_name": e.get("full_name"),
                "position_no": e.get("position_no"),
                "final_score": e.get("final_score"),
                "percent_current": e.get("percent_final", 0.0),
                "headroom_amount": headroom,
            })
    candidates.sort(key=lambda c: (-(c["final_score"] or 0), c["headroom_amount"]))
    return candidates[:limit]


def build_calculation(employees_data, fiscal_year_be, settings, decimal_places=2, method="rank",
                       custom_shape="balanced", custom_top_pct=None, custom_topup_mode=None,
                       custom_floor_ratio=None, custom_rank_step=None):
    """
    employees_data: [{emp_id, full_name, position_no, position_title, dept_name,
                      start_date (date|None), salary_before, final_score (float|None)}, ...]
    คืน (results เรียงคะแนนมาก->น้อยโดยผู้ไม่มีสิทธิ์อยู่ท้ายสุด, summary)

    custom_shape/custom_top_pct: ใช้เฉพาะตอน method="custom" — custom_shape คือ ladder shape จริงที่จะ
    เอามาคำนวณ (rank/proportional/tier/balanced) custom_top_pct คือ T (% ของคนคะแนนสูงสุด) ที่ผู้ใช้
    กำหนดเอง แทนที่จะให้ระบบหาจากงบให้ ถ้า custom_top_pct เป็น None (ยังไม่ได้กำหนด) จะได้ทุกคน 0%
    พร้อม percent_reference เป็นแนวทาง (ดู v1.37.45/46) — คำนวณจาก shape เดียวกับ custom_shape เสมอ
    (v1.37.48 แก้จาก hardcode "balanced" เดิม) summary ที่คืนกลับจะมี custom_suggested_top_pct เสมอ
    เมื่อ method="custom" (ไม่ว่าจะเคยพิมพ์ T ไปแล้วหรือยัง) เป็น T ที่จะใช้วงเงินได้เต็มที่สุดสำหรับ
    shape นี้ ให้ frontend โชว์เป็นคำแนะนำถาวรข้างช่องกรอก T

    custom_topup_mode: [v1.37.49] ใช้เฉพาะตอน method="custom" และ custom_top_pct ไม่ใช่ None — T ที่
    ผู้ใช้กำหนดเองเป็นแค่เพดานของคนคะแนนสูงสุดคนเดียว จึงมีโอกาสสูงที่วงเงินจะเหลือแม้ตั้ง T เต็มเพดาน
    แล้ว (ดู CHANGELOG v1.37.48) ถ้าผู้ใช้อยากให้ระบบช่วยแบ่งเศษที่เหลือนั้นให้คนที่ % ยังไม่ถึงเพดาน
    รายคน (max_percent) "เท่า ๆ กัน" แทนที่จะปล่อยเป็นคงเหลือเฉย ๆ ให้ส่งค่านี้เป็น "equal_percent"
    (เพิ่ม % เท่ากันทุกคน) หรือ "equal_amount" (เพิ่มบาทเท่ากันทุกคน) — ไม่ส่งหรือส่ง None/"none" คือ
    พฤติกรรมเดิม (ไม่แบ่งอัตโนมัติ) ดู allocation.apply_equal_topup() สำหรับรายละเอียดวิธีคำนวณ
    หมายเหตุ: นี่คือ top-up ที่เกิดตอนคำนวณอัตโนมัติครั้งแรกของโหมด "กำหนดเอง" เท่านั้น เป็น one-time
    deterministic step ไม่เกี่ยวกับ manual edit รายคนภายหลัง (recompute_remaining ด้านล่างยังคง
    ไม่ redistribute อัตโนมัติเหมือนเดิมทุกประการ)
    """
    cfg = read_settings(settings)
    # v1.37.66: "ขั้นลดหลั่นระหว่างอันดับ" ใช้กับวิธี "ไล่ตามอันดับ" วิธีเดียว จึงย้ายมาให้ปรับได้จากหน้า
    # คำนวณด้วย (เหมือน "ส่วนต่าง" ของวิธีสมดุล) โดยค่าตั้งต้นยังมาจากหน้าตั้งค่าเหมือนเดิม — ส่งมาเมื่อไร
    # ถือเป็นการ override เฉพาะการคำนวณครั้งนั้น ไม่เขียนทับค่านโยบายรายปีที่บันทึกไว้
    if custom_rank_step is not None:
        cfg["step"] = float(custom_rank_step)
    rows = [dict(e) for e in employees_data]
    total_salary_all, total_budget = _budget_for(rows, cfg)

    eligible, ineligible = [], []
    for r in rows:
        r["months_worked"] = (round(_tenure.months_of_service_in_fy(r.get("start_date"), fiscal_year_be), 1)
                              if r.get("start_date") else None)
        r["pct_per_10_baht"] = _alloc.pct_per_10_baht(r.get("salary_before"))
        _init_carry(r)
        ok, remark = _eligibility(r, fiscal_year_be, cfg)
        r["eligible"] = ok
        if ok:
            r["remark"] = ""
            eligible.append(r)
        else:
            r["final_score"] = r.get("final_score") or 0
            _clear_increase(r, remark)
            ineligible.append(r)

    eligible.sort(key=lambda x: x["final_score"], reverse=True)

    # [v1.42.0] ยอดสะสมยกมา: จ่ายก่อน (กินวงเงินปีนี้) แล้วเหลือเท่าไรค่อยเอาไปคำนวณการเลื่อน
    carry_paid_total = _pay_carry_forward(eligible, cfg, total_budget)
    actual_budget = total_budget
    total_budget = round(total_budget - carry_paid_total, 2)
    # [v1.42.0] "เอายอดสะสมมาคิดด้วย": % ของปีนี้คิดจาก (เงินเดือน + ยอดสะสมคงเหลือหลังจ่าย)
    # คนที่ไม่มียอดสะสมได้ฐานเท่าเดิม ส่วนวงเงิน 4% / เพดานกลุ่มงาน / เพดาน 6% ยังใช้เงินเดือนจริง
    if cfg["carry_in_base"]:
        for e in eligible:
            e["calc_base"] = e["salary_before"] + max(0, e["carry_in"] - e["carry_paid"])
    else:
        for e in eligible:
            e["calc_base"] = e["salary_before"]
    cand_list = [{"salary": e["calc_base"], "score": e["final_score"]} for e in eligible]

    plan = None  # v1.37.60: เคส "เว้นทั้ง T และส่วนต่าง" ไม่มีการสร้าง plan เลย ต้องมีค่าตั้งต้นไว้
                 # ก่อนเสมอ ไม่งั้นบรรทัดที่อ่าน plan.floor_ratio ท้ายฟังก์ชันจะ NameError
    if method == "custom":
        # v1.37.46: "กำหนดเอง" ไม่ใช่สูตรของตัวเองจริงๆ — เป็นแค่ "เอาสูตรอื่น (custom_shape) มาคำนวณ
        # โดยยึด T (% ของคนคะแนนสูงสุด) ที่ผู้ใช้พิมพ์เอง (custom_top_pct) แทนที่จะให้ระบบหาจากงบให้"
        # จึงห้ามส่ง method="custom" ตรงๆ เข้า allocate() เพราะไม่ใช่ ladder shape ที่มีอยู่จริง (จะตก
        # ไปใช้สูตร "rank" โดยไม่ตั้งใจ เพราะ _ladder_percent ไม่รู้จักคำว่า "custom")
        #
        # v1.37.48: ผู้ใช้รายงานว่าพิมพ์ T=6 (เพดานสูงสุด) แล้ว "เงินยังเหลือ" ทั้งที่คิดว่าใส่ค่าสูงสุด
        # แล้วน่าจะใช้วงเงินหมด — เป็นพฤติกรรมปกติ (T คือ % ของคนคะแนนสูงสุดคนเดียว คนอื่นได้น้อยกว่าตาม
        # รูปแบบที่เลือกเสมอ ไม่ได้แปลว่าใช้เงินเต็ม) แต่ระบบไม่เคยบอกผู้ใช้เลยว่า "ต้องใส่เท่าไรถึงจะเต็ม"
        # จึงคำนวณ T ที่ใช้วงเงินได้เต็มที่สุด (ไม่ fixed) ด้วย shape เดียวกับที่เลือกไว้เสมอ (ก่อนหน้านี้
        # hardcode เป็น "balanced" เท่านั้น ทำให้ตัวเลขอ้างอิงไม่ตรงกับ shape จริงที่เลือกถ้าไม่ใช่ balanced)
        # แล้วส่งไปเป็น summary["custom_suggested_top_pct"] ให้ frontend โชว์เป็นคำแนะนำถาวรข้างช่อง T
        # (ไม่ใช่แค่ตอนช่องว่างครั้งแรกเหมือนเดิม — โชว์ทุกครั้งไม่ว่าจะเคยพิมพ์อะไรไปแล้วหรือยัง)
        # v1.37.57: เลิกส่ง fixed_floor_ratio=0.05 แล้ว — เดิมต้องส่งเพื่อให้ตัวเลขที่แนะนำตรงกับ
        # floor_ratio 0.05 ที่โหมดกำหนดเองฮาร์ดโค้ดไว้ พอแก้ให้โหมดกำหนดเองไล่หา floor_ratio ที่ใช้
        # วงเงินได้เต็มที่สุดเองแล้ว (ดู allocation.py) การหา T ที่แนะนำจึงต้องใช้ auto-search ปกติ
        # เหมือนกัน ตัวเลขถึงจะตรงกับผลจริงที่ได้เมื่อเอา T นั้นไปพิมพ์
        suggested_plan = _alloc.allocate(
            cand_list, total_budget, max_percent=cfg["max_percent"], step=cfg["step"],
            decimal_places=decimal_places, shape=custom_shape,
            tier_thresholds=cfg["tier_thresholds"],
        )
        suggested_top_pct = suggested_plan.percents[0] if suggested_plan.percents else 0.0

        if custom_top_pct is not None or custom_floor_ratio is not None:
            # ผู้ใช้กำหนด T และ/หรือ "ส่วนต่าง" แล้ว -> คำนวณจริงได้ทันที (ไม่ใช่แค่โชว์เป็นแนวทาง)
            # v1.37.58: เดิมเช็คแค่ custom_top_pct ทำให้กรณี "กำหนดส่วนต่างอย่างเดียว เว้น T ว่างไว้ให้
            # ระบบหาให้เอง" ตกไปเข้า else แล้วได้ 0% ทุกคน ทั้งที่เป็นการใช้งานที่ตั้งใจรองรับ
            plan = _alloc.allocate(
                cand_list, total_budget, max_percent=cfg["max_percent"], step=cfg["step"],
                decimal_places=decimal_places, shape=custom_shape,
                tier_thresholds=cfg["tier_thresholds"],
                fixed_top_pct=custom_top_pct, fixed_floor_ratio=custom_floor_ratio,
            )
            if custom_topup_mode in ("equal_percent", "equal_amount"):
                # v1.37.50: เพดานที่ใช้ตอนแบ่งเศษที่เหลือต้องเป็น T ที่ผู้ใช้กำหนดเอง (custom_top_pct)
                # ไม่ใช่ max_percent ขององค์กร (เพดานรายคนสูงสุดที่ตั้งไว้ใน Settings) — เดิมใช้
                # max_percent ตรงๆ ทำให้คนที่ % ยังไม่ถึง T อยู่แล้วถูกดันเกิน T ไปจนถึง max_percent
                # (เช่น ตั้ง T=5.2 แต่ topup ดันคนอื่นไปถึง 6.00% ซึ่งเป็นเพดานองค์กร ไม่ใช่ T ที่ตั้งใจ)
                # ผู้ใช้คาดหวังว่า T คือเพดานสูงสุดที่ห้ามใครเกินเมื่อกำหนดเอง ดังนั้นเพดาน topup ต้องเป็น
                # min(custom_top_pct, cfg["max_percent"]) เสมอ (ครอบด้วย max_percent องค์กรไว้กันเผื่อ
                # ผู้ใช้พิมพ์ T สูงกว่าเพดานองค์กรจริงมาโดยไม่ตั้งใจ)
                # v1.37.58: โหมด "กำหนดส่วนต่าง" อาจไม่มี T มาเลย (ระบบหา T ให้เอง) เพดาน topup จึงต้อง
                # ใช้ % สูงสุดที่แผนนี้ให้จริง (plan.base[0]) แทน ไม่ใช่ custom_top_pct ที่เป็น None
                effective_top = custom_top_pct if custom_top_pct is not None else (
                    plan.base[0] if plan.base else cfg["max_percent"])
                topup_ceiling = min(effective_top, cfg["max_percent"])
                plan = _alloc.apply_equal_topup(
                    plan, cand_list, topup_ceiling, decimal_places, custom_topup_mode
                )
            _apply_plan_on_base(eligible, plan, decimal_places)
            for e in eligible:
                e["percent_reference"] = 0.0
        else:
            # ยังไม่ได้กำหนด T เลย (เปิดหน้าครั้งแรก) — ทุกคน 0% ล้วนๆ แต่คำนวณ "แบบสมดุล" อัตโนมัติเพิ่ม
            # อีกชุดควบคู่ไปด้วยเงียบๆ เก็บเป็น percent_reference ไว้เป็นแนวทาง/จุดเริ่มต้นเสนอค่า T ให้
            # ลองพิมพ์ (ดู v1.37.45) — ไม่กระทบ percent_increase/amount_increase ที่ยังเป็น 0
            for e in eligible:
                e["percent_base"] = 0.0
                e["percent_topup"] = 0.0
                e["percent_increase"] = 0.0
                e["percent_final"] = 0.0
                e["amount_increase_raw"] = 0.0
                e["amount_increase"] = 0
                e["salary_after"] = e["salary_before"]
            for e, ref_pct in zip(eligible, suggested_plan.percents):
                e["percent_reference"] = ref_pct
    else:
        # v1.37.59: วิธี "สมดุล" (balanced) ก็ใช้ floor_ratio ตัวเดียวกับโหมด "กำหนดเอง" ต่างกันแค่เดิม
        # บังคับให้หาเองอย่างเดียว เปิดให้ผู้ใช้กำหนด "ส่วนต่าง" ทับได้ด้วย (เว้นว่าง = หาเองเหมือนเดิม)
        # เพื่อให้ตอบคำถาม "ทำไมส่วนต่างถึงเป็นเท่านี้" ได้ในวิธีที่แนะนำให้ใช้เป็นหลัก ไม่ใช่เฉพาะโหมด
        # กำหนดเอง — T ยังถูกค้นหาอัตโนมัติจากงบตามปกติ ไม่ต้องพิมพ์เอง
        # วิธีอื่น (rank/proportional/tier) ไม่ได้ใช้ floor_ratio เลย ส่งไปก็ถูกละเลยใน _ladder_percent
        plan = _alloc.allocate(
            cand_list, total_budget, max_percent=cfg["max_percent"], step=cfg["step"],
            decimal_places=decimal_places, shape=method,
            tier_thresholds=cfg["tier_thresholds"],
            fixed_floor_ratio=(custom_floor_ratio if method == "balanced" else None),
        )
        _apply_plan_on_base(eligible, plan, decimal_places)
        for e in eligible:
            e["percent_reference"] = 0.0
    for e in ineligible:
        e["percent_reference"] = 0.0

    _merge_carry_payout(eligible, cfg, decimal_places)
    capped_freed = _apply_job_group_ceiling(eligible, cfg, decimal_places=decimal_places)

    results = eligible + ineligible
    for r in results:
        _finish_carry(r)
    _explain_rows(results, cfg)
    total_budget = actual_budget
    summary = _summary(results, total_salary_all, total_budget)
    summary["capped_freed_total"] = capped_freed or 0
    summary["capped_shared_total"] = sum(r.get("job_group_topup_amount", 0) for r in results)
    # เงินของคนชนเพดานกลุ่มงานที่ถูกเพดานต่อคนตัดไปก่อน — รวมกับ capped_freed_total = ที่ควรได้แต่ไม่ได้ทั้งหมด
    summary["capped_person_trim_total"] = sum(r.get("trimmed_by_person_cap", 0) for r in results
                                              if r.get("capped_by_job_group_ceiling"))
    summary["remaining_reason"] = _remaining_reason(results, summary, cfg)
    summary["overflow_carry"] = cfg["overflow_carry"]
    summary["capped_record"] = cfg["capped_record"]
    summary["carry_in_base"] = cfg["carry_in_base"]
    summary["capped_pct_full"] = cfg["capped_pct_full"]
    # v1.37.60: บอกผู้ใช้เสมอว่า "ส่วนต่าง" ที่ใช้จริงรอบนี้เป็นเท่าไร และมาจากการกำหนดเองหรือ auto เลือกให้
    # เดิม auto เลือกให้เงียบ ๆ โดยไม่มีใครรู้ว่าเลือกอะไรหรือทำไม ทั้งที่เป็นตัวแปรที่กระทบผลลัพธ์มากที่สุด
    if plan is not None and getattr(plan, "floor_ratio", None) is not None:
        summary["floor_ratio_used"] = round(plan.floor_ratio * 100, 1)
        summary["floor_ratio_is_auto"] = custom_floor_ratio is None
        ties = getattr(plan, "floor_ratio_ties", None)
        if ties:
            summary["floor_ratio_tie_range"] = [round(ties[0] * 100), round(ties[1] * 100)]
    if method == "custom":
        summary["custom_suggested_top_pct"] = round(suggested_top_pct, decimal_places)
        ceiling_for_suggestion = (
            min(custom_top_pct, cfg["max_percent"]) if custom_top_pct is not None else cfg["max_percent"]
        )
    else:
        ceiling_for_suggestion = cfg["max_percent"]
    if summary["remaining"] > 0.5:
        suggestions = _leftover_suggestions(eligible, ceiling_for_suggestion)
        if suggestions:
            summary["leftover_suggestions"] = suggestions
    return results, summary


def build_top_pct_sweep(employees_data, fiscal_year_be, settings, decimal_places=2,
                         custom_shape="balanced", custom_topup_mode=None, custom_floor_ratio=None,
                         steps=8, step_size=0.25):
    """[v1.37.56] ตารางเปรียบเทียบผลของ T หลายค่าในครั้งเดียว สำหรับโหมด "กำหนดเอง"

    ปัญหาที่แก้: เดิมผู้ใช้ต้องพิมพ์ T ทีละค่าแล้วกด "คำนวณ" ใหม่ทุกครั้ง ถึงจะเห็นว่าค่าไหนให้ผลลัพธ์
    เป็นอย่างไร ทำให้เทียบยากมากว่าควรตั้งเท่าไรดี โดยเฉพาะเวลาต้องชั่งน้ำหนักระหว่าง "แยกคนเก่งให้ชัด"
    กับ "ไม่ลงโทษคนคะแนนรองมากเกินไป"

    เริ่มจาก T ที่ระบบแนะนำ (ค่าที่ใช้วงเงินได้เต็มที่สุด) แล้วไล่ลดทีละ step_size จนครบ steps แถว
    แต่ละแถวคืน: T, % ของคนสูงสุด/ต่ำสุดที่ได้จริง, สัดส่วนต่ำสุดเทียบสูงสุด (ตัวชี้ว่า "ห่างกันแค่ไหน"),
    และวงเงินที่ใช้จริง เพื่อให้เห็นว่าการบีบช่วงให้เป็นธรรมขึ้นแลกมาด้วยงบที่เสียไปเท่าไร (ปกติแทบไม่เสีย)

    ไม่แก้/ไม่บันทึกอะไรทั้งสิ้น เป็นการคำนวณเพื่อดูอย่างเดียว (read-only preview)
    """
    cfg = read_settings(settings)
    _, base_summary = build_calculation(
        employees_data, fiscal_year_be, settings, decimal_places=decimal_places,
        method="custom", custom_shape=custom_shape, custom_top_pct=None,
    )
    # v1.37.58: ถ้าผู้ใช้กำหนด "ส่วนต่าง" ไว้ ทุกแถวในตารางต้องคำนวณด้วยส่วนต่างนั้น ไม่งั้นตัวเลขที่โชว์
    # จะไม่ตรงกับผลจริงที่ได้เมื่อกดใช้ค่า T นั้น
    suggested = base_summary.get("custom_suggested_top_pct")
    if not suggested:
        return []

    rows = []
    for i in range(steps):
        t = round(suggested - i * step_size, 2)
        if t <= 0:
            break
        results, summary = build_calculation(
            employees_data, fiscal_year_be, settings, decimal_places=decimal_places,
            method="custom", custom_shape=custom_shape, custom_top_pct=t,
            custom_topup_mode=custom_topup_mode, custom_floor_ratio=custom_floor_ratio,
        )
        eligible = [r for r in results if r.get("eligible")]
        if not eligible:
            continue
        pcts = sorted((r["percent_increase"] for r in eligible), reverse=True)
        top_pct, bottom_pct = pcts[0], pcts[-1]
        rows.append({
            "top_pct_input": t,
            "is_suggested": i == 0,
            "highest_percent": top_pct,
            "lowest_percent": bottom_pct,
            "lowest_vs_highest_ratio": round(bottom_pct / top_pct * 100, 1) if top_pct else 0.0,
            "spread": round(top_pct - bottom_pct, 2),
            "total_used": summary["total_used"],
            "total_budget": summary["total_budget"],
            "remaining": summary["remaining"],
        })
    # ทำเครื่องหมายแถวที่ใช้วงเงินได้คุ้มที่สุด (เหลือน้อยสุด) — มักไม่ใช่แถว T สูงสุดอย่างที่คนคาด
    if rows:
        best = min(rows, key=lambda r: r["remaining"])
        for r in rows:
            r["is_best_budget_use"] = r is best
    return rows


def recompute_remaining(results, settings, decimal_places=2, method="rank"):
    """คืนผลเดิมโดยไม่ redistribute คนอื่น

    Endpoint นี้คงไว้เพื่อ backward compatibility กับ client รุ่นเก่า แต่ตั้งแต่
    v1.32 เป็นต้นไปการแก้คนหนึ่งคนต้องไม่ทำให้ระบบคำนวณคนอื่นใหม่อัตโนมัติ
    เพราะจะทำให้ผลลัพธ์เปลี่ยนไปตามลำดับการกดและตรวจสอบย้อนหลังยาก
    """
    cfg = read_settings(settings)
    rows = [dict(r) for r in results]
    total_salary_all, total_budget = _budget_for(rows, cfg)
    return rows, _summary(rows, total_salary_all, total_budget)
