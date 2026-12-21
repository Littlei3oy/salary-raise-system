# -*- coding: utf-8 -*-
"""
app/web/routes/calculate.py
Endpoint ของการคำนวณ/บันทึก/ส่งออก — แปลง request -> เรียก core -> แปลงเป็น response
เท่านั้น ตรรกะการคำนวณและการประกอบข้อมูลอยู่ที่ app/core/ ทั้งหมด
"""
import json
import os
import tempfile
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from starlette.background import BackgroundTask

from app.version import APP_VERSION
from app.core import excel_export, full_export, service, calc, allocation, db

router = APIRouter()


class CalcRequest(BaseModel):
    fiscal_year: int
    decimal_places: int = 2  # ความละเอียด % ที่เสนอ (ผู้ใช้เลือกได้ 2 หรือ 3 จากหน้าคำนวณ)
    method: str = "rank"  # วิธีแบ่ง %: rank/gap/proportional/tier/balanced/custom (ดู core/allocation.py)
    custom_shape: str = "balanced"  # ใช้เฉพาะ method="custom" — ladder shape จริงที่จะเอามาคำนวณ
    custom_top_pct: Optional[float] = None  # ใช้เฉพาะ method="custom" — T (%ของคนคะแนนสูงสุด) ที่กำหนดเอง
    custom_floor_ratio: Optional[float] = None  # [v1.37.58] "ส่วนต่าง" ที่ผู้ใช้กำหนดเอง: คนคะแนนต่ำสุด
                                                 # ต้องได้กี่ส่วนของคนคะแนนสูงสุด (0.05-0.95) None = ให้
                                                 # ระบบหาค่าที่ใช้วงเงินเต็มที่สุดให้เอง (auto ตามเดิม)
    custom_rank_step: Optional[float] = None  # [v1.37.66] override "ขั้นลดหลั่นระหว่างอันดับ" เฉพาะรอบนี้
                                              # None = ใช้ค่าจากหน้าตั้งค่าตามเดิม
    custom_topup_mode: Optional[str] = None  # [v1.37.49] "equal_percent"/"equal_amount"/None — แบ่งวงเงิน
                                              # คงเหลือ (ถ้ามี) ให้คนที่ % ยังไม่ถึงเพดานเท่า ๆ กัน หลังคำนวณ
                                              # ด้วย T ที่กำหนดเอง ดู core/calc.py build_calculation


class ResultRow(BaseModel):
    emp_id: int
    full_name: str
    dept_name: str = ""
    position_no: str = ""
    position_title: str = ""
    job_group: str = ""
    final_score: float
    salary_before: float
    percent_base: float = 0.0    # % ตามเกณฑ์ล้วนๆ ของวิธีที่เลือก
    percent_topup: float = 0.0   # ส่วนที่ปันเพิ่มจากวงเงินคงเหลือ
    percent_increase: float      # = base + topup (หรือค่าที่ผู้ใช้ปรับเอง) — ใช้จัดลำดับ/ตรวจสอบ
                                  # ความยุติธรรม (คะแนนสูง = % ≥ คะแนนต่ำเสมอ) ไม่ใช่ % ที่ตรงกับเงินจริง
                                  # เป๊ะเสมอไปเพราะยังไม่ผูกกับการปัดเศษ — ดู percent_final ถ้าต้องการ %
                                  # ที่ตรงกับเงินจริงสำหรับกรอกเอกสาร
    percent_final: float = 0.0   # % คำนวณย้อนกลับจาก amount_increase/salary_before*100 (ตรงกับเงินที่
                                  # ได้รับจริงหลังปัดขึ้นหลักสิบเสมอ) — ใช้กรอกเอกสารจริง ไม่ใช้ตัดสินลำดับ
    percent_reference: float = 0.0  # เฉพาะตอน method="custom": % ที่วิธี "สมดุล" (แนะนำ) จะเสนอ ถ้าเลือก
                                  # วิธีนั้นแทน — โชว์เป็นแนวทางเฉยๆ ไม่ auto เติมให้ กันผู้ใช้ต้องเดา/
                                  # คิดเองใหม่ทั้งหมดตอนเริ่มจาก 0% ล้วนๆ (วิธีอื่นค่านี้เป็น 0 เสมอ)
    amount_increase_raw: float = 0.0  # จำนวนเงินก่อนปัดขึ้นหลักสิบ
    amount_increase: float
    salary_after: float
    eligible: bool
    remark: str = ""
    manual: bool = False  # True = ผู้ใช้ปรับเอง -> ล็อกไว้ ไม่ให้ auto-recompute แตะ
    months_worked: Optional[float] = None
    pct_per_10_baht: Optional[float] = None
    # [v1.42.0] ยอดสะสม (ส่วนที่ควรได้แต่ติดเพดานกลุ่มงาน) — ต้องประกาศไว้ ไม่งั้น pydantic ตัดทิ้งตอนบันทึก
    carry_in: float = 0.0
    carry_paid: float = 0.0
    carry_added: float = 0.0
    carry_out: float = 0.0
    # [v1.42.2] % / เงินก่อนชนเพดานกลุ่มงาน และ % ที่ให้แสดง (โหมด "แสดง % เต็ม")
    percent_before_cap: Optional[float] = None
    amount_before_cap: Optional[float] = None
    percent_display: Optional[float] = None
    capped_shortfall: float = 0.0  # [v1.46.0] สถิติ: ควรได้แต่ติดเพดานกลุ่มงาน


class RecomputeRequest(BaseModel):
    fiscal_year: int
    rows: List[ResultRow]
    decimal_places: int = 2
    method: str = "rank"


class SaveRequest(BaseModel):
    fiscal_year: int
    rows: List[ResultRow]


class ExportRequest(BaseModel):
    fiscal_year: int
    rows: List[ResultRow]
    order_no: str = ""
    order_date: str = ""
    template: str = "standard"  # ไม่ใช้แล้วตั้งแต่ v1.37.34 (ส่งออกทั้ง 2 รูปแบบเป็นคนละชีตในไฟล์เดียว
                                 # เสมอ ไม่ต้องเลือกก่อนแล้ว) — คงฟิลด์นี้ไว้เฉยๆ เผื่อ client เก่ายังส่งมา
                                 # ไม่ให้ request พังเพราะ field เกิน ไม่มีผลต่อพฤติกรรมจริงอีกต่อไป
    org_name: str = ""
    total_budget: float = 0.0
    decimal_places: int = 2
    calc_options: Optional[dict] = None  # [v1.45.6] ตัวเลือกที่ใช้คำนวณ -> สรุปใต้ตารางชีต "ที่มาของการคำนวณ"
    column_map: Optional[List[str]] = None  # เลือกเองต่อคอลัมน์ (17 ช่อง) ถ้าไม่ส่งมา ใช้ค่าที่บันทึกไว้ล่าสุด (settings) หรือค่าเริ่มต้น


class ColumnMapSaveRequest(BaseModel):
    column_map: List[str]


CIVIL_COLUMN_MAP_SETTING_KEY = "civil_export_column_map"

# ตอน v1.37.36 เปลี่ยนค่าเริ่มต้นของคอลัมน์ "จำนวนเงินที่คำนวณได้" จาก amount_increase_raw (ผูกกับ %
# ก่อนแก้/percent_base) เป็น amount_final_raw (ผูกกับ percent_final ที่ถูกต้อง) — แต่ผู้ใช้ที่เคยกด
# บันทึก mapping มาก่อนหน้านั้นแม้แค่ครั้งเดียว (บันทึกทั้ง 17 ช่องพร้อมกันเสมอ ต่อให้ตั้งใจแก้แค่ช่องอื่น)
# จะมี "จำนวนเงินที่คำนวณได้" ค้างเป็นค่าเริ่มต้นเก่าอยู่ใน settings ถาวร ค่าเริ่มต้นใหม่ในโค้ดจึงไม่มีผล
# กับคนที่เคยบันทึกไว้แล้วเลย ทำให้ export ออกมาเหมือนเดิมทุกครั้งทั้งที่แก้โค้ดแล้ว — migrate ค่าที่ตรง
# กับค่าเริ่มต้นเก่าเป๊ะให้เป็นค่าเริ่มต้นใหม่โดยอัตโนมัติตอนโหลด (เสี่ยงต่ำที่จะทับค่าที่ตั้งใจเลือกเอง
# เพราะ amount_increase_raw ไม่ใช่ตัวเลือกที่มีเหตุผลให้เลือกเองมากกว่า amount_final_raw ในบริบทนี้)
_STALE_DEFAULT_UPGRADES = {"amount_increase_raw": "amount_final_raw"}


def _load_saved_column_map():
    """อ่าน mapping ที่บันทึกไว้ล่าสุด (คืน None ถ้ายังไม่เคยตั้ง) พร้อม migrate ค่าเริ่มต้นเก่าที่ค้างอยู่
    ให้เป็นค่าเริ่มต้นใหม่ตาม _STALE_DEFAULT_UPGRADES — ใช้ร่วมกันทั้งจุดโหลดมาโชว์และจุด export จริง"""
    saved_raw = db.get_all_settings().get(CIVIL_COLUMN_MAP_SETTING_KEY)
    if not saved_raw:
        return None
    try:
        parsed = json.loads(saved_raw)
    except (json.JSONDecodeError, TypeError):
        return None
    if not isinstance(parsed, list) or len(parsed) != len(excel_export.CIVIL_SERVICE_COLUMNS):
        return None
    return [_STALE_DEFAULT_UPGRADES.get(f, f) for f in parsed]


@router.get("/export/civil-service-columns")
async def get_civil_service_columns():
    """คืนรายชื่อคอลัมน์ A-Q ของรูปแบบ 'คล้ายบัญชีข้าราชการ' พร้อมตัวเลือกฟิลด์ที่เลือกได้
    และ mapping ที่บันทึกไว้ล่าสุด (หรือค่าเริ่มต้นถ้ายังไม่เคยตั้ง) ให้หน้าเว็บโชว์เป็นตัวเลือกก่อน export"""
    saved = _load_saved_column_map()
    return {
        "columns": [
            {"index": i, "header": c["header"].replace("\n", " "), "group": c.get("group", ""),
             "default_field": c["default_field"]}
            for i, c in enumerate(excel_export.CIVIL_SERVICE_COLUMNS)
        ],
        "field_options": [
            {"id": k, "label": v} for k, v in excel_export.FIELD_LABELS.items()
        ],
        "column_map": saved or list(excel_export.DEFAULT_CIVIL_SERVICE_COLUMN_MAP),
        "is_default": saved is None,
    }


@router.post("/export/civil-service-columns")
async def save_civil_service_columns(body: ColumnMapSaveRequest):
    if len(body.column_map) != len(excel_export.CIVIL_SERVICE_COLUMNS):
        raise HTTPException(400, f"ต้องระบุ {len(excel_export.CIVIL_SERVICE_COLUMNS)} คอลัมน์พอดี")
    unknown = [f for f in body.column_map if f not in excel_export.FIELD_GETTERS]
    if unknown:
        raise HTTPException(400, f"ไม่รู้จักฟิลด์: {', '.join(unknown)}")
    db.set_setting(CIVIL_COLUMN_MAP_SETTING_KEY, json.dumps(body.column_map, ensure_ascii=False))
    return {"ok": True}


@router.post("/calculate")
async def calculate(body: CalcRequest):
    try:
        results, summary = service.calculate(
            body.fiscal_year, decimal_places=body.decimal_places, method=body.method,
            custom_shape=body.custom_shape, custom_top_pct=body.custom_top_pct,
            custom_topup_mode=body.custom_topup_mode, custom_floor_ratio=body.custom_floor_ratio,
            custom_rank_step=body.custom_rank_step,
        )
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"results": results, "summary": summary}


@router.post("/calculate/top-pct-sweep")
async def top_pct_sweep(body: CalcRequest):
    """[v1.37.56] ตารางเทียบว่าตั้ง T แต่ละค่าแล้วผลต่างกันอย่างไร (โหมด "กำหนดเอง")"""
    try:
        rows = service.top_pct_sweep(
            body.fiscal_year, decimal_places=body.decimal_places,
            custom_shape=body.custom_shape, custom_topup_mode=body.custom_topup_mode,
            custom_floor_ratio=body.custom_floor_ratio,
        )
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"rows": rows}


@router.post("/recompute-remaining")
async def recompute_remaining(body: RecomputeRequest):
    results, summary = service.recompute_remaining(
        body.fiscal_year, [r.model_dump() for r in body.rows],
        decimal_places=body.decimal_places, method=body.method,
    )
    return {"results": results, "summary": summary}


@router.post("/calculate/fill-remaining")
async def fill_remaining(body: RecomputeRequest):
    """แจกวงเงินคงเหลือเป็น % เท่ากันให้คนที่ยังไม่ถึงเพดาน (ไม่แตะแถวที่ปรับมือ)"""
    db.ensure_fiscal_year_settings(body.fiscal_year)
    settings = db.get_effective_settings(body.fiscal_year)
    try:
        results, summary = calc.fill_remaining(
            [r.model_dump() for r in body.rows], settings, decimal_places=body.decimal_places)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"results": results, "summary": summary}


@router.post("/save-results")
async def save_results(body: SaveRequest):
    try:
        saved, stale_later = service.save_results(body.fiscal_year, [r.model_dump() for r in body.rows])
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "saved": saved, "stale_later_years": stale_later}


@router.get("/results/stale")
async def stale_results(fiscal_year: Optional[int] = None):
    """ผลที่บันทึกไว้ที่ใช้เงินเดือน/ยอดสะสมชุดเก่า (หลังแก้ผลปีก่อนหน้า) — ต้องคำนวณปีนั้นใหม่แล้วบันทึก"""
    return {"years": db.find_stale_saved_results(fiscal_year)}


@router.post("/export")
async def export_excel(body: ExportRequest):
    rows = [r.model_dump() for r in body.rows]
    # รูปแบบเดิม (standard) มีแถวหัวข้อ+ยอดรวมแยกตามหน่วยงานจริงในเอกสาร ต้องจัดกลุ่มตามหน่วยงาน
    # เรียงตามลำดับที่จัดไว้ในแท็บ "หน่วยงาน" (ปุ่ม ขึ้น/ลง) แทนตัวอักษร ก-ฮ — เอกสารราชการจริงมัก
    # เรียงตามโครงสร้างองค์กร หน่วยงานที่ไม่พบ (เช่น ลบไปแล้วหลังคำนวณ) ตกไปท้ายสุดแทนที่จะพัง
    #
    # ใช้ sort() แบบ stable เรียงแค่คีย์เดียว (dept_order) เจตนา — ลำดับ "ภายในแต่ละหน่วยงาน" ต้องคง
    # ลำดับที่ frontend ส่งมาไว้ (คือลำดับที่ผู้ใช้กำลังเห็น/เรียงอยู่บนตารางจริงๆ) ไม่ใช่บังคับเรียง
    # ตาม -percent_increase เหมือนเดิม ซึ่งจะได้ไฟล์ที่ไม่ตรงกับที่เห็นบนจอ
    #
    # v1.37.34: ส่งออกทั้ง 2 รูปแบบไว้ในไฟล์เดียวกันเสมอ (คนละชีต) ไม่ต้องให้ผู้ใช้เลือกก่อนแล้ว — จึงเรียง
    # ตามหน่วยงานให้เสมอด้วย (ใช้กับชีต "รูปแบบเดิม" เท่านั้น ชีต "แบบข้าราชการ" ยังคงลำดับตามที่ frontend
    # ส่งมาตรงๆ เพราะเป็นลิสต์แบนไม่มีหัวข้อแยกหน่วยงานในเอกสาร ไม่มีเหตุผลให้จัดกลุ่มใหม่)
    dept_order = {d["dept_name"]: i for i, d in enumerate(db.list_departments())}
    rows_grouped_by_dept = sorted(rows, key=lambda r: dept_order.get(r.get("dept_name", ""), 10**9))

    # ป้าย "ผลการประเมิน" ในชีตแบบข้าราชการต้องเป็นข้อความระดับ (ดีเด่น/ดีมาก/...) ไม่ใช่ตัวเลขคะแนน
    # ใช้เกณฑ์ tier เดียวกับหน้าตั้งค่า (ปรับได้ที่แท็บตั้งค่า) เพื่อแปลงคะแนนสรุปเป็นข้อความ — คำนวณจาก
    # rows ต้นฉบับ (ไม่ใช่ rows_grouped_by_dept) แต่เป็น dict เดียวกันในหน่วยความจำ แก้ที่ไหนก็เห็นทั้งคู่
    # [v1.42.1] ใช้เกณฑ์ของ "ปีที่ส่งออก" (เดิมใช้ค่ากลาง ถ้าปีนั้นตั้งเกณฑ์ระดับต่างไป ป้ายจะผิด)
    cfg = calc.read_settings(db.get_effective_settings(body.fiscal_year))
    labels = ["ดีเด่น", "ดีมาก", "ดี", "พอใช้", "ต้องปรับปรุง"]
    for r in rows:
        score = r.get("final_score")
        if score is None:
            r["grade_label"] = ""   # ไม่มีคะแนน ไม่ต้องเดาระดับ
        else:
            level = allocation.score_tier(score or 0, cfg["tier_thresholds"])
            r["grade_label"] = labels[min(level, len(labels) - 1)]
        # [v1.42.1] หมายเหตุว่าง -> ใส่ผลการประเมิน (ดีเด่น/ดีมาก/...) แทนการเว้นว่าง (เฉพาะในไฟล์ส่งออก)
        if not str(r.get("remark") or "").strip():
            r["remark"] = r["grade_label"]

    column_map = body.column_map
    if not column_map:
        column_map = _load_saved_column_map()

    job_group_ranges = db.get_effective_settings(body.fiscal_year).get(
        "job_group_salary_ranges", db.DEFAULT_JOB_GROUP_SALARY_RANGES
    )

    fd, tmp_path = tempfile.mkstemp(suffix=".xlsx")
    os.close(fd)
    try:
        excel_export.export_combined(
            rows_grouped_by_dept, body.fiscal_year, tmp_path,
            order_no=body.order_no, order_date=body.order_date,
            decimal_places=body.decimal_places,
            org_name=body.org_name, total_budget=body.total_budget,
            column_map=column_map, job_group_ranges=job_group_ranges,
        )
        _append_next_year_sheet(tmp_path, rows, body.fiscal_year, body.calc_options)
    except Exception:
        os.remove(tmp_path)
        raise
    # ลบไฟล์ชั่วคราวหลังส่งเสร็จ ไม่งั้นค้างสะสมใน temp ทุกครั้งที่กดส่งออก
    return FileResponse(
        tmp_path, filename=f"salary-raise-{body.fiscal_year}.xlsx",
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        background=BackgroundTask(lambda: os.path.exists(tmp_path) and os.remove(tmp_path)),
    )


@router.get("/export-full")
async def export_full_excel():
    """ไฟล์ส่งออกแบบครบถ้วน: ทุกปีที่บันทึกผลไว้ + เกณฑ์ + ตารางกลุ่มงาน + บัญชียอดสะสม"""
    fd, tmp_path = tempfile.mkstemp(suffix=".xlsx")
    os.close(fd)
    try:
        years = full_export.export_full(tmp_path, app_version=APP_VERSION)
    except Exception:
        os.remove(tmp_path)
        raise
    if not years:
        os.remove(tmp_path)
        raise HTTPException(400, "ยังไม่มีผลที่บันทึกไว้ — กดบันทึกผลอย่างน้อย 1 ปีก่อน")
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    return FileResponse(
        tmp_path, filename=f"salary-raise-full-{stamp}.xlsx",
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        background=BackgroundTask(lambda: os.path.exists(tmp_path) and os.remove(tmp_path)),
    )


def _capped_flow_text(opts, cfg, fmt):
    """เงินที่ถูกตัดเพราะเพดานกลุ่มงาน ไปอยู่ที่ไหน — ตอบ "แบ่งให้คนอื่นแล้วทำไมเงินเหลือ" """
    freed = float(opts.get("capped_freed_total") or 0)
    if not freed:
        return "ไม่มีใครถูกตัด"
    if cfg["overflow_carry"]:
        return (f"ได้ไม่ครบรวม {fmt(freed, 0)} บาท → เก็บเป็นยอดสะสมของคนนั้น {fmt(opts.get('carry_added_total'), 0)} บาท"
                " (ไม่ได้แบ่งให้ใคร)")
    shared = float(opts.get("capped_shared_total") or 0)
    trim = float(opts.get("capped_person_trim_total") or 0)
    head = (f"ได้ไม่ครบรวม {fmt(freed + trim, 0)} บาท (เพดานกลุ่มงาน {fmt(freed, 0)} + เพดานต่อคน {fmt(trim, 0)})"
            if trim else f"ได้ไม่ครบรวม {fmt(freed, 0)} บาท")
    text = f"{head} → แบ่งให้คนอื่น {fmt(shared, 0)} บาท (ดูหมายเหตุ \"ได้เพิ่ม … จากงบที่ประหยัดได้\")"
    left = freed + trim - shared
    if left >= 10:
        text += f" · แบ่งต่อไม่ได้ {fmt(left, 0)} บาท อยู่ในวงเงินคงเหลือ"
        other = float(opts.get("remaining") or 0) - left
        if other >= 1:
            text += f" (คงเหลืออีก {fmt(other, 0)} บาท มาจากเศษการปัดหลักสิบ/ส่วนที่แจกไม่ลงตัว)"
    return text


def _append_next_year_sheet(path, rows, fiscal_year, calc_options=None):
    """[v1.45.3] ชีต "ตั้งต้นปี <ปีถัดไป>" ท้ายไฟล์ส่งออก — รายชื่อเดิม, ค่าตอบแทน = เงินเดือนหลังเลื่อน,
    ยอดสะสมยกมา = ยอดยกไป, คะแนนว่างให้กรอก (หน้าตาเดียวกับแม่แบบนำเข้า นำเข้าเป็นปีถัดไปได้เลย)"""
    from openpyxl import load_workbook
    from app.core import import_template
    next_fy = fiscal_year + 1
    ranges = db.get_effective_settings(next_fy).get("job_group_salary_ranges", db.DEFAULT_JOB_GROUP_SALARY_RANGES)
    id_to_label = {g.get("id"): g.get("label") for g in ranges}
    out = []
    for r in sorted(rows, key=lambda x: (str(x.get("position_no") or "").zfill(8), x.get("full_name", ""))):
        emp = db.get_employee(r["emp_id"]) or {}
        out.append({
            "position_no": r.get("position_no"), "full_name": r.get("full_name"),
            "position_title": r.get("position_title") or emp.get("position_title"),
            "job_group_label": id_to_label.get(r.get("job_group") or emp.get("job_group"), ""),
            "dept_name": r.get("dept_name"), "start_date": emp.get("start_date"), "end_date": emp.get("end_date"),
            "salary": r.get("salary_after"), "score": None,
            "carry_in": r.get("carry_out", 0) or 0,
        })
    wb = load_workbook(path)
    if "ที่มาของการคำนวณ" in wb.sheetnames:
        _write_calc_options_note(wb["ที่มาของการคำนวณ"], rows, fiscal_year, calc_options or {})
    import_template.add_next_year_sheet(wb, out, next_fy, [g.get("label") for g in ranges if g.get("label")])
    wb.save(path)


_METHOD_LABELS = {"rank": "ไล่ตามอันดับ", "proportional": "ตามสัดส่วนคะแนน", "tier": "แบ่งตามช่วงคะแนน",
                  "balanced": "สมดุล", "custom": "กำหนดเอง", "gap": "ไล่ตามช่องว่างคะแนน"}
_TOPUP_LABELS = {"none": "ไม่แบ่ง (ปล่อยเป็นวงเงินคงเหลือ)", "equal_percent": "แบ่ง % เท่ากันทุกคนที่ยังไม่ถึงเพดาน",
                 "equal_amount": "แบ่งบาท เท่ากันทุกคนที่ยังไม่ถึงเพดาน"}


def _write_calc_options_note(ws, rows, fiscal_year, opts):
    """[v1.45.6] ใต้ตาราง: ตัวเลือก/เกณฑ์ที่ใช้คำนวณ — ไว้ตอบ "ทำไมได้เท่านี้" และทำซ้ำได้ (เฉพาะชีตตรวจทานภายใน)"""
    from datetime import datetime
    from openpyxl.styles import Font, Alignment

    def fmt(v, d=2):
        try:
            return f"{float(v):,.{d}f}".rstrip("0").rstrip(".") if d else f"{float(v):,.0f}"
        except (TypeError, ValueError):
            return str(v)

    req = opts.get("request") or {}
    st = db.get_effective_settings(fiscal_year)
    cfg = calc.read_settings(st)
    method = req.get("method") or ""
    method_txt = _METHOD_LABELS.get(method, method or "-")
    extras = []
    if method == "custom":
        extras.append(f"รูปแบบไล่ลด: {_METHOD_LABELS.get(req.get('custom_shape'), req.get('custom_shape') or '-')}")
        if req.get("custom_top_pct") is not None:
            extras.append(f"% คนคะแนนสูงสุด {fmt(req['custom_top_pct'])}%")
        if req.get("custom_topup_mode"):
            extras.append(f"แบ่งวงเงินคงเหลือ: {_TOPUP_LABELS.get(req['custom_topup_mode'], req['custom_topup_mode'])}")
    if req.get("custom_floor_ratio") is not None:
        extras.append(f"สัดส่วนขั้นต่ำ {fmt(float(req['custom_floor_ratio']) * 100, 0)}%")
    if req.get("custom_rank_step") is not None:
        extras.append(f"ขั้นลดหลั่น {fmt(req['custom_rank_step'])}%")
    dp = req.get("decimal_places", 2)
    rank_step = st.get("rank_step_percent")
    criteria = (f"วงเงิน {fmt(st.get('total_budget_percent'))}% ของเงินเดือนรวม ณ 1 ก.ย. · "
                f"เพดานต่อคน {fmt(st.get('max_percent_per_person'))}% · "
                f"อายุงานขั้นต่ำ {fmt(st.get('min_tenure_months'), 0)} เดือน · "
                f"คะแนนขั้นต่ำระดับดี {fmt(st.get('min_score_for_di'))}"
                + (f" · ขั้นลดหลั่น {fmt(rank_step)}%" if rank_step not in (None, "") else ""))
    if cfg["overflow_carry"]:
        carry = ("เก็บสะสมไว้ให้คนนั้น (ยกยอดข้ามปี) · ฐานคิด %: "
                 + ("เงินเดือน + ยอดสะสม" if cfg["carry_in_base"] else "เงินเดือนจริง")
                 + " · % ในเอกสาร: " + ("% เต็มก่อนชนเพดาน" if cfg["capped_pct_full"] else "% ของเงินที่ได้จริง"))
    elif cfg.get("capped_record"):
        carry = "แบ่งให้คนอื่นที่ยังไม่ชนเพดาน + บันทึกเป็นสถิติว่าคนนั้นควรได้เท่าไร"
    else:
        carry = "แบ่งให้คนอื่นที่ยังไม่ชนเพดาน"
    manual = sum(1 for r in rows if r.get("manual"))
    now = datetime.now()
    when = f"{now.day}/{now.month}/{now.year + 543} {now:%H:%M}"
    lines = [
        ("วิธีแบ่ง %", " · ".join([method_txt] + extras + [f"ทศนิยม {dp} ตำแหน่ง"])
         + (f"  ({opts['scenario_name']})" if opts.get("scenario_name") else "")),
        (f"เกณฑ์ปี {fiscal_year}", criteria),
        ("วงเงิน", f"{fmt(opts.get('total_budget'), 0)} บาท · ใช้ไป {fmt(opts.get('total_used'), 0)}"
                   f" · คงเหลือ {fmt(opts.get('remaining'), 0)}"
                   + (f" ({opts['remaining_reason']})" if opts.get("remaining_reason") else "")),
        ("ส่วนเกินเพดานกลุ่มงาน", carry),
        # [v1.46.0] สถิติ: คนที่ได้ไม่ครบเพราะเพดานกลุ่มงาน
        ("ติดเพดานกลุ่มงาน", (lambda capped: f"{len(capped)} คน · ควรได้แต่ไม่ได้รวม "
                              f"{fmt(sum(float(r.get('capped_shortfall') or 0) for r in capped), 0)} บาท"
                              " (บันทึกเป็นสถิติย้อนหลัง)" if capped else "ไม่มี")(
            [r for r in rows if float(r.get("capped_shortfall") or 0) > 0])),
        ("ส่วนที่ได้ไม่ครบไปไหน", _capped_flow_text(opts, cfg, fmt)),
        ("ยอดสะสมเก่าที่จ่ายปีนี้", (f"{fmt(opts.get('carry_paid_total'), 0)} บาท (ใช้วงเงินของปีนี้ · ดูรายคนที่คอลัมน์ "
                                    "\"จ่ายยอดสะสมปีนี้\")") if float(opts.get("carry_paid_total") or 0) else "ไม่มี"),
        ("คนที่ปรับเงินเอง", f"{manual} คน" + (" (ล็อกไว้ ระบบไม่คำนวณทับ)" if manual else "")),
        ("ส่งออกเมื่อ", when + (f" · ระบบ {opts['app_version']}" if opts.get("app_version") else "")),
    ]
    start = ws.max_row + 2
    ws.cell(start, 1, "ตัวเลือกที่ใช้คำนวณ").font = Font(bold=True, size=12)
    for i, (k, v) in enumerate(lines, start=1):
        ws.cell(start + i, 1, k).font = Font(bold=True)
        c = ws.cell(start + i, 2, v)
        c.alignment = Alignment(wrap_text=False, vertical="top")
