"""
การเสนอ % การเลื่อนค่าตอบแทนภายใต้วงเงินรวมและเพดานรายคน

หลักการสำคัญของ engine นี้:
  - คำนวณ % ตามวิธีที่เลือก (rank/gap/proportional/tier) โดยใช้วงเงินรวมเป็น constraint
  - ไม่ทำ automatic top-up/redistribution หลังคำนวณ เพราะจะทำให้ผลเปลี่ยนไปมาและ
    ทำให้การแก้คนหนึ่งไปกระทบคนอื่นโดยผู้ใช้ไม่สั่ง
  - เงินที่คำนวณแล้วปัดขึ้นเป็นหลักสิบตามเกณฑ์
  - ถ้ามีวงเงินเหลือ ให้แสดงเป็นวงเงินคงเหลือ ไม่บังคับใช้ให้หมด
  - คะแนนเท่ากันต้องได้ % เท่ากันในวิธี rank/gap/proportional; tier เท่ากันตามช่วง

หมายเหตุ: 4 วิธีเป็น algorithm สำหรับ "เสนอการจัดสรร" ของระบบ ไม่ใช่ 4 วิธีที่ประกาศ
กฎหมายกำหนดให้เลือกใช้โดยอัตโนมัติ
"""
import math

DEFAULT_TIER_THRESHOLDS = (95, 85, 75, 65)


def round_up_10(value):
    """ปัดเศษขึ้นเป็นหลักสิบ เทียบเท่า ROUNDUP(x,-1) ใน Excel

    ตามประกาศ คพร. เรื่องค่าตอบแทนของพนักงานราชการ ข้อ 8:
    คำนวณแล้วมีเศษไม่ถึงสิบบาท ให้ปรับเพิ่มขึ้นเป็นสิบบาท
    """
    if not value:
        return 0
    return math.ceil(round(value, 6) / 10) * 10


def pct_per_10_baht(salary_before):
    """% ที่ต้องขยับเพื่อให้จำนวนเงินขยับขึ้นอีก 10 บาท ที่ฐานเงินเดือนนี้
    (ตัวช่วยตอนผู้ใช้ปรับ % เองด้วยมือ)"""
    if not salary_before:
        return None
    return round(1000 / salary_before, 4)


def score_tier(score, thresholds=DEFAULT_TIER_THRESHOLDS):
    """ระดับผลประเมิน (ดีเด่น/ดีมาก/ดี/พอใช้/ต้องปรับปรุง) คืนเลขระดับ 0=สูงสุด
    thresholds เรียงมาก->น้อย ปรับได้จากหน้าตั้งค่า"""
    for level, t in enumerate(thresholds):
        if score >= t:
            return level
    return len(thresholds)


class AllocationPlan:
    """ผลการแบ่ง % พร้อมที่มาของตัวเลขแต่ละส่วน (ยาวเท่ากันทุก list เรียงตาม candidates)"""

    # v1.37.60: เก็บ floor_ratio ที่ใช้จริงไว้ด้วย เพื่อให้ UI บอกผู้ใช้ได้ว่า "auto เลือกส่วนต่างเท่าไรให้"
    # แทนที่จะเลือกเงียบ ๆ แล้วไม่มีใครรู้ (ดู CHANGELOG v1.37.60) พร้อมจำนวนค่าที่ใช้งบได้เท่ากันเป๊ะ
    # (floor_ratio_ties) เพื่อบอกได้ว่ายังมีทางเลือกอื่นที่ไม่เสียงบเพิ่มเลย
    __slots__ = ("base", "topup", "percents", "amounts", "total_used", "budget", "shape",
                 "floor_ratio", "floor_ratio_ties")

    def __init__(self, base, topup, percents, amounts, total_used, budget, shape,
                 floor_ratio=None, floor_ratio_ties=None):
        self.base = base
        self.topup = topup
        self.percents = percents
        self.amounts = amounts
        self.total_used = total_used
        self.budget = budget
        self.shape = shape
        self.floor_ratio = floor_ratio          # สัดส่วนที่ใช้จริง (0.05-0.95) None = วิธีนี้ไม่ใช้
        self.floor_ratio_ties = floor_ratio_ties  # [min, max] ของ floor_ratio ที่ใช้งบได้เท่ากันเป๊ะ

    @property
    def leftover(self):
        return round(self.budget - self.total_used, 2)

    def __iter__(self):
        """เพื่อให้เขียน `percents, total = allocate(...)` ได้เหมือน API เดิม"""
        return iter((self.percents, self.total_used))


def _ladder_percent(i, top_pct, shape, scores, tiers, step, floor_ratio=0.6):
    """% ตามเกณฑ์ก่อนครอบเพดาน — คะแนนเท่ากันต้องไม่ถูกลดเพียงเพราะลำดับแถว

    v1.37.96: พารามิเตอร์นี้เปลี่ยนชื่อจาก `method` เป็น `shape` — เพื่อแยกให้ขาดจากคำว่า "method" ที่
    ผู้ใช้เลือกในหน้าเว็บ (ซึ่งมีค่า "custom" ที่ไม่ใช่ ladder shape จริงปนอยู่ด้วย) ตัวแปรนี้รับได้แค่
    4 ค่าจริง (+ "gap" เก่าที่ถอดออกจากหน้าเว็บแล้ว): rank/proportional/tier/balanced เท่านั้น ไม่มี
    ทางเป็น "custom" ได้เลย — ผู้เรียก (calc.py) ต้องแปลง method="custom" เป็น shape จริงก่อนเสมอ
    (ดู custom_shape ใน calc.py) ชื่อเดิม "method" ซ้ำกับชื่อพารามิเตอร์ที่ calc.py ใช้เรียก แต่ความหมาย
    ไม่เหมือนกัน 100% ทำให้อ่านโค้ดแล้วสับสนว่า "method" ตัวไหนคือตัวไหน
    """
    if shape == "balanced":
        # ผสมข้อดีของ "gap" (สัดส่วน % ตรงกับช่องว่างคะแนนจริง ไม่ใช่แค่อันดับ) กับปัญหาที่ "gap" เจอ
        # (คนคะแนนต่ำสุดถูกบังคับ 0% เสมอโดยสูตร ไม่ว่าข้อมูลจะเป็นอย่างไร) — ตั้งขั้นต่ำเป็นสัดส่วนของ
        # top_pct แทนที่จะเป็น 0 กันคนต่ำสุดในกลุ่มที่ผ่านเกณฑ์ได้ 0% ทั้งที่ผ่านเกณฑ์แล้ว
        #
        # floor_ratio ไม่ใช่ค่าคงที่แล้วตั้งแต่ v1.37.43 — allocate() จะหาค่าที่เหมาะกับข้อมูลชุดนั้นๆ
        # ให้อัตโนมัติ (ดู _solve_balanced_floor_ratio) แทนการตั้งตายตัวไว้ 0.6 เหมือนเดิม
        top, bottom = scores[0], scores[-1]
        spread = top - bottom
        if spread <= 0:
            return top_pct
        floor_pct = top_pct * floor_ratio
        return floor_pct + (top_pct - floor_pct) * (1 - (top - scores[i]) / spread)
    if shape == "gap":
        top, bottom = scores[0], scores[-1]
        spread = top - bottom
        if spread <= 0:
            return top_pct
        return top_pct * (1 - (top - scores[i]) / spread)
    if shape == "proportional":
        if scores[0] <= 0:
            return top_pct
        return top_pct * (scores[i] / scores[0])
    if shape == "tier":
        return top_pct - (tiers[i] - tiers[0]) * step
    # rank: ใช้ dense rank — คะแนนเท่ากันอยู่ rank เดียวกัน จึงได้ % เท่ากัน
    rank = 0
    for j in range(1, i + 1):
        if scores[j] < scores[j - 1]:
            rank += 1
    return top_pct - rank * step


def _base_at(top_pct, candidates, shape, scores, tiers, step,
             min_percent, max_percent, decimal_places, floor_ratio=0.6):
    """คำนวณ base percents + ต้นทุนรวม ที่ตัวคูณตั้งต้น top_pct ค่าหนึ่ง"""
    percents, amounts, total = [], [], 0
    for i, c in enumerate(candidates):
        p = _ladder_percent(i, top_pct, shape, scores, tiers, step, floor_ratio)
        p = round(max(min_percent, min(max_percent, p)), decimal_places)
        amt = round_up_10(c["salary"] * p / 100)
        percents.append(p)
        amounts.append(amt)
        total += amt
    return percents, amounts, total


def allocate(candidates, total_budget, max_percent=6.0, min_percent=0.0, step=0.35,
             iterations=60, decimal_places=2, shape="rank",
             tier_thresholds=DEFAULT_TIER_THRESHOLDS,
             fixed_top_pct=None, fixed_floor_ratio=None):
    """
    แบ่ง % ให้ผู้มีสิทธิ์ภายใต้วงเงิน คืน AllocationPlan (แตกเป็น base/topup ได้)

    candidates: [{'salary':, 'score':}, ...] เรียงคะแนนมาก->น้อยมาแล้ว
    shape: รูปแบบการไล่ลด % ตามเกณฑ์ (ตัวเลือกในหน้าเว็บมีแค่ 4: rank/proportional/tier/balanced —
      "gap" ถอดออกจาก dropdown แล้วตั้งแต่ v1.37.6 เพราะคนคะแนนต่ำสุดในกลุ่มที่เข้าเกณฑ์ได้ 0% เสมอโดย
      สูตร (นิยามคนต่ำสุด = จุด 0 ของสเกล) ทำให้เกิดคำถามซ้ำๆ ว่าทำไมได้ 0 ทั้งที่เข้าเกณฑ์ — เหมาะกับ
      กรณีคะแนนกระจายกว้างเท่านั้น ไม่เหมาะกับพนักงานราชการทั่วไปที่คะแนนมักกระจุกแน่น เก็บ logic ไว้ใน
      นี้เผื่อมี scenario เก่าที่เคยคำนวณด้วยวิธีนี้ (ก่อนถอดออก) ต้องเปิดดู/export ซ้ำได้ถูกต้อง ไม่ใช่
      เพื่อให้เลือกใหม่)
      - "rank"         ไล่ตามอันดับ ลดหลั่นทีละ step เท่ากันทุกอันดับ (เหมือน Excel เดิม)
                       ง่าย อธิบายง่าย แต่ไม่สนใจว่าคะแนนห่างกันจริงแค่ไหน
      - "gap"          [ไม่แสดงในหน้าเว็บแล้ว] ไล่ตามช่องว่างคะแนนจริงเทียบคนสูงสุด
      - "proportional" แปรผันตรงตามสัดส่วนคะแนนเทียบคนสูงสุด
      - "tier"         จัดกลุ่มตามระดับผลประเมิน คนระดับเดียวกันได้เท่ากันเป๊ะ
      - "balanced"     [v1.37.26] ไล่ตามช่องว่างคะแนนจริงเหมือน "gap" (% ต่างกันตามสัดส่วนคะแนนห่างกัน
                       จริง ไม่ใช่แค่อันดับ) แต่มีขั้นต่ำกันคนต่ำสุดเหลือ 0% — จุดกึ่งกลางที่แก้จุดอ่อน
                       ของทั้ง "rank" (ไม่สนใจช่องว่างจริง) และ "gap" เดิม (บังคับ 0% ที่ต่ำสุด) พร้อมกัน

      หมายเหตุ: พารามิเตอร์นี้ไม่มีทางเป็น "custom" ได้เลย (v1.37.96 เปลี่ยนชื่อจาก `method` เป็น
      `shape` เพื่อให้ชัดเจนขึ้น) — "custom" เป็นแค่ตัวเลือกในหน้าเว็บที่ผู้ใช้ "กำหนด T เอง" (ผ่าน
      fixed_top_pct) แล้วเลือก shape จริงอีกที (เช่น "balanced") มาคำนวณคนที่เหลือ ระบบจะคำนวณตาม
      สูตรของ shape นั้นปกติ แต่ยึด T ที่กำหนดมา ไม่ใช่ค่าที่หาได้จากงบ — ผลรวมเงินอาจเกิน/ไม่ถึงงบได้
      ถ้า T ที่ให้มาไม่พอดีกับงบจริง (ให้ผู้ใช้เห็นแล้วตัดสินใจเอง ไม่บังคับพอดีงบเหมือนโหมดอัตโนมัติ)
      — ดูการใช้งานจริงที่ app/core/calc.py (build_calculation แปลง method="custom" เป็น
      shape+fixed_top_pct ก่อนเรียก allocate() เสมอ)

    fixed_floor_ratio: [v1.37.48] ใช้เฉพาะตอน shape="balanced" และ fixed_top_pct เป็น None — บังคับ
      floor_ratio ให้เป็นค่านี้ตรงๆ แทนการไล่หาอัตโนมัติ (0.05-0.95) มีไว้ให้ calc.py คำนวณ "T ที่ควรพิมพ์
      เพื่อใช้วงเงินเต็มที่" สำหรับโหมด "กำหนดเอง" โดยเฉพาะ — ต้องส่ง 0.05 เข้ามาเสมอ (ตรงกับ floor_ratio
      ที่โหมด "กำหนดเอง" ใช้ตายตัวเวลามี fixed_top_pct จริง ดูคอมเมนต์ด้านล่าง) ไม่งั้นตัวเลขที่แนะนำจะไม่
      ตรงกับที่ผู้ใช้จะได้จริงถ้าเอาไปพิมพ์ในช่อง T (เพราะ floor_ratio คนละค่ากับที่ auto-search แบบปกติใช้)
    """
    n = len(candidates)
    if n == 0:
        return AllocationPlan([], [], [], [], 0, total_budget, shape)

    scores = [c.get("score", 0) for c in candidates]
    tiers = [score_tier(s, tier_thresholds) for s in scores]

    def solve_at(floor_ratio):
        """binary search หา top_pct ที่ใช้วงเงินได้มากสุดโดยไม่เกิน ที่ floor_ratio ค่าหนึ่ง — ถ้ามี
        fixed_top_pct ให้มา ข้ามการค้นหาไปเลย ใช้ค่านั้นตรงๆ (ครอบด้วยเพดาน max_percent เสมอ)"""
        def base_at(top_pct):
            return _base_at(top_pct, candidates, shape, scores, tiers, step,
                            min_percent, max_percent, decimal_places, floor_ratio)
        if fixed_top_pct is not None:
            return base_at(min(fixed_top_pct, max_percent))
        lo, hi = 0.0, max_percent
        best = base_at(0.0)
        for _ in range(iterations):
            mid = (lo + hi) / 2
            trial = base_at(mid)
            if trial[2] <= total_budget:
                best, lo = trial, mid
            else:
                hi = mid
        return best

    used_floor_ratio = None      # v1.37.60: floor_ratio ที่ใช้จริง (ไว้บอกผู้ใช้)
    floor_ratio_ties = None      # ช่วงของค่าที่ใช้งบได้เท่ากัน (ถ้ามีมากกว่า 1 ค่า)
    if shape == "balanced":
        if fixed_floor_ratio is not None:
            # v1.37.58: ผู้ใช้ "กำหนดส่วนต่าง" เอง (คนคะแนนต่ำสุดต้องได้กี่ % ของคนคะแนนสูงสุด) —
            # เช็คก่อนเงื่อนไขอื่นเสมอ เพราะเป็นค่าที่ผู้ใช้ระบุมาตรง ๆ ต้องเคารพก่อนการค้นหาอัตโนมัติ
            #   - ถ้าให้ T มาด้วย  -> ใช้ทั้ง T และส่วนต่างตามที่กำหนด (ไม่ค้นหาอะไรเลย)
            #   - ถ้าไม่ให้ T มา   -> binary search หา T ที่ใช้วงเงินได้เต็มที่สุด ณ ส่วนต่างที่กำหนดไว้
            #     (นี่คือโหมด "กำหนดส่วนต่าง" ที่ผู้ใช้พิมพ์แค่ส่วนต่างแล้วให้ระบบหา T ให้เอง)
            # ทั้งสองกรณีจัดการโดย solve_at() อยู่แล้ว (ข้ามการค้นหาถ้ามี fixed_top_pct)
            best = solve_at(fixed_floor_ratio)
            used_floor_ratio = fixed_floor_ratio
        elif fixed_top_pct is not None:
            # v1.37.57: เดิม (v1.37.46) ฮาร์ดโค้ด floor_ratio = 0.05 ตายตัวเมื่อ T ถูกกำหนดเอง โดยให้
            # เหตุผลว่า "0.05 ให้ต้นทุนต่ำสุดและแยกแยะคะแนนกว้างสุด" — ซึ่งเป็นการเลือกเป้าหมายผิด:
            # เป้าหมายของการจัดสรรคือ "ใช้วงเงินที่มีให้เกิดประโยชน์สูงสุด" ไม่ใช่ "ใช้เงินน้อยที่สุด"
            # ผลเสียที่เกิดขึ้นจริงกับผู้ใช้ (พบจากหน้าจอจริง งบ 8,214):
            #   - เงินเหลือทิ้งไป 2,824-3,494 บาท ทั้งที่จ่ายได้ (โหมดอัตโนมัติใช้ 8,210 เหลือแค่ 4)
            #   - คนคะแนนต่ำสุดได้แค่ 5% ของคนคะแนนสูงสุดเสมอ (เช่น 0.30% เทียบ 6.00%) ทั้งที่คะแนน
            #     ต่างกันไม่กี่คะแนน — รุนแรงเกินกว่าที่ความต่างของผลงานจริงจะอธิบายได้
            # ตอนนี้ไล่หา floor_ratio ที่ใช้วงเงินได้มากที่สุดโดยไม่เกินงบ เหมือนโหมดอัตโนมัติทุกประการ
            # (T ยังคงเป็นค่าที่ผู้ใช้กำหนดเป๊ะ ไม่ถูกแตะ) ที่ T=6.00 งบ 8,214 จะได้ r=0.50 -> ใช้ 8,170
            # และคนต่ำสุดได้ 3.00% (50% ของคนสูงสุด) แทน 0.30% เดิม
            best_result, best_spent, best_r = None, -1, None
            for step_i in range(1, 20):  # 0.05, 0.10, ..., 0.95
                r = step_i * 0.05
                result = solve_at(r)
                if result[2] <= total_budget and result[2] > best_spent:
                    best_result, best_spent, best_r = result, result[2], r
            used_floor_ratio = best_r
            # ถ้าไม่มี floor_ratio ไหนอยู่ในงบเลย (T ที่ผู้ใช้ตั้งสูงเกินงบตั้งแต่ต้น) ใช้ค่าที่ถูกที่สุด
            # แล้วปล่อยให้แสดงผลว่าเกินงบตามปกติ — โหมดกำหนดเองไม่บังคับให้พอดีงบอยู่แล้วโดยเจตนา
            best = best_result if best_result is not None else solve_at(0.05)
        else:
            # v1.37.43: หา floor_ratio (สัดส่วนขั้นต่ำของคนคะแนนต่ำสุด) ให้อัตโนมัติตามข้อมูลจริง แทนการ
            # ตั้งตายตัวไว้ 0.6 เหมือนเดิม — เดิมเลือก 0.6 จากการทดสอบด้วยมือกับข้อมูลตัวอย่างชุดเดียว
            # (คะแนนกระจุก 97-100) พอทดสอบซ้ำกับชุดอื่นพบว่า 0.4 ก็ใช้วงเงินได้เต็มเท่ากันในทุกชุด แถมให้
            # ช่วง % กว้างกว่า (แยกแยะคะแนนดีกว่า) แปลว่า 0.6 ระมัดระวังเกินจำเป็นมาตลอด
            #
            # เกณฑ์เลือก: ใช้วงเงินให้มากที่สุดก่อน (เป้าหมายหลัก) ถ้าใช้ได้เท่ากันหลายค่า เลือก floor_ratio
            # ที่ "ต่ำที่สุด" เพราะยิ่งต่ำยิ่งถ่างช่วง % ระหว่างคนคะแนนสูงกับต่ำ = สะท้อนความต่างของคะแนนได้
            # ชัดกว่า (ซึ่งคือเหตุผลที่มีวิธีนี้ตั้งแต่แรก) — ไล่ทีละ 0.05 จาก 0.05 ถึง 0.95 ครอบคลุมพอสำหรับ
            # ความละเอียดระดับนี้ ไม่ต้อง binary search ซ้อนอีกชั้นให้ซับซ้อนเกินจำเป็น
            #
            # ไม่ยอมให้ต่ำกว่า 0.05 เพราะ 0 = คนคะแนนต่ำสุดได้ 0% ซึ่งคือปัญหาเดิมของวิธี "gap" ที่ถอดออกไป
            # แล้ว (คนผ่านเกณฑ์แต่ไม่ได้อะไรเลย) — จุดประสงค์ทั้งหมดของวิธีนี้คือกันไม่ให้เกิดกรณีนั้น
            best_result, best_ratio, best_spent = None, None, -1
            all_results = []
            for step_i in range(1, 20):  # 0.05, 0.10, ..., 0.95
                ratio = step_i * 0.05
                result = solve_at(ratio)
                all_results.append((ratio, result[2]))
                if result[2] > best_spent:
                    best_result, best_ratio, best_spent = result, ratio, result[2]
            best = best_result
            used_floor_ratio = best_ratio
            # v1.37.60: มักมี floor_ratio หลายค่าที่ใช้วงเงินได้เท่ากันเป๊ะ (เคสจริงเจอ 12 จาก 19 ค่า)
            # กฎตัดสินเสมอคือ "เลือกค่าต่ำสุด" ซึ่งแปลว่า auto เลือกช่วงที่ห่างที่สุดเสมอในบรรดาตัวเลือก
            # ที่ประหยัดงบเท่ากัน — เป็นการตัดสินใจเชิงคุณค่าที่ผู้ใช้ควรรู้ ไม่ใช่ซ่อนไว้ จึงเก็บช่วงของ
            # ค่าที่เสมอกันไว้บอกผู้ใช้ว่า "ยังเลือกค่าอื่นได้โดยไม่เสียงบเพิ่ม"
            tied = [r for r, sp in all_results if sp == best_spent]
            floor_ratio_ties = [min(tied), max(tied)] if len(tied) > 1 else None
    else:
        best = solve_at(0.6)  # วิธีอื่นไม่ใช้ floor_ratio ค่านี้ถูกละเลยใน _ladder_percent อยู่แล้ว

    base, amounts, spent = best

    # ไม่มีขั้น top-up อัตโนมัติสำหรับ 4 วิธีนี้ (rank/proportional/tier/balanced): วงเงินที่เหลือเป็น
    # "คงเหลือ" จริง ๆ ไม่กระจายเพิ่มให้ใครโดยอัตโนมัติ เพื่อให้ผล deterministic และตรวจสอบย้อนหลังได้
    # (วิธี "custom" มี top-up ทางเลือกของตัวเอง ดู apply_equal_topup() ด้านล่าง เรียกจาก calc.py
    # เฉพาะตอน T ถูกกำหนดตายตัวแล้วเท่านั้น ไม่ใช่ที่นี่)
    topup = [0.0] * n
    return AllocationPlan(base, topup, list(base), amounts, spent, total_budget, shape,
                          floor_ratio=used_floor_ratio, floor_ratio_ties=floor_ratio_ties)


def apply_equal_topup(plan, candidates, max_percent, decimal_places, mode):
    """[v1.37.49] แบ่งวงเงินคงเหลือ (plan.leftover) ให้คนที่ % ยังไม่ถึงเพดานรายคน (max_percent)
    "เท่า ๆ กัน" ตามที่ผู้ใช้เลือก คืน AllocationPlan ใหม่ (ไม่แก้ plan เดิม)

    ใช้เฉพาะกับวิธี "กำหนดเอง" (method="custom") ตอนผู้ใช้กำหนด T เองแล้วเท่านั้น — ไม่ใช้กับ 4 วิธี
    อัตโนมัติ (rank/proportional/tier/balanced) เพราะวิธีเหล่านั้นค้นหา T ที่ใช้วงเงินเต็มที่สุดให้แล้ว
    โดยธรรมชาติของสูตร (ดู solve_at) จึงแทบไม่เหลือให้ top-up อยู่แล้ว และมีไว้ตั้งใจให้ deterministic
    ตามคะแนนล้วน ๆ ไม่อยากให้ top-up มากวนลำดับนั้น

    mode: "equal_percent" เพิ่ม % เท่ากันทุกคนที่ยังไม่ถึงเพดาน (คนเงินเดือนสูงได้บาทเยอะกว่า)
          "equal_amount"  เพิ่มจำนวนเงิน (บาท) เท่ากันทุกคนที่ยังไม่ถึงเพดาน (คนเงินเดือนต่ำได้ % เยอะกว่า)
          ค่าอื่น/None     คืน plan เดิมไม่เปลี่ยนแปลง

    ใช้ binary search หา delta ร่วมที่มากที่สุดที่ยังไม่เกินวงเงินรวม (ต้นทุนของ plan เดิมรวมด้วย)
    เหมือนวิธีหา top_pct ใน solve_at() ด้านบน — สม่ำเสมอกับสไตล์ที่ใช้อยู่แล้วในไฟล์นี้ แทนที่จะไล่แจก
    ทีละ 10 บาททีละคนซึ่งซับซ้อนกว่าและให้ผลลัพธ์แบบเดียวกัน
    """
    if mode not in ("equal_percent", "equal_amount") or plan.leftover <= 0:
        return plan
    n = len(candidates)
    if n == 0:
        return plan
    base = plan.base

    def totals_at(delta):
        percents, amounts, total = [], [], 0
        for i, c in enumerate(candidates):
            if mode == "equal_percent":
                p = min(max_percent, base[i] + delta)
                p = round(p, decimal_places)
                amt = round_up_10(c["salary"] * p / 100)
            else:  # equal_amount
                base_amt = round_up_10(c["salary"] * base[i] / 100)
                cap_amt = round_up_10(c["salary"] * max_percent / 100)
                # ปัดขึ้นหลักสิบก่อน (ตามเกณฑ์ ข้อ 8) แล้วค่อยครอบด้วยเพดาน — ครอบหลังปัดเพราะปัดขึ้น
                # อาจดันจำนวนเงินเกินเพดานพอดี (cap_amt เองก็เป็นเลขหลักสิบอยู่แล้วจาก round_up_10 ด้านบน)
                amt = min(cap_amt, round_up_10(base_amt + delta))
                p = round((amt / c["salary"]) * 100, decimal_places) if c["salary"] else 0.0
            percents.append(p)
            amounts.append(amt)
            total += amt
        return percents, amounts, total

    # ขอบบนของ delta: มากพอที่จะดันทุกคนถึงเพดานได้แน่ (ไม่ว่าจะเหลือวงเงินเท่าไรก็ไม่มีทางเกินกว่านี้)
    if mode == "equal_percent":
        hi = max_percent
    else:
        hi = max(round_up_10(c["salary"] * max_percent / 100) for c in candidates) or 1.0

    lo = 0.0
    best_percents, best_amounts, best_total = totals_at(0.0)
    for _ in range(60):
        mid = (lo + hi) / 2
        trial_percents, trial_amounts, trial_total = totals_at(mid)
        if trial_total <= plan.budget:
            best_percents, best_amounts, best_total = trial_percents, trial_amounts, trial_total
            lo = mid
        else:
            hi = mid

    topup = [round(best_percents[i] - base[i], decimal_places) for i in range(n)]
    return AllocationPlan(base, topup, best_percents, best_amounts, best_total, plan.budget, plan.shape)
