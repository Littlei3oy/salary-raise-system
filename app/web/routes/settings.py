# -*- coding: utf-8 -*-
import json
from typing import Dict, List, Optional, Union

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.core import db

router = APIRouter()


class SettingsIn(BaseModel):
    values: Dict[str, str]


class FiscalYearSettingsIn(BaseModel):
    fiscal_year: int
    values: Dict[str, Optional[Union[float, str]]]


class JobGroupRange(BaseModel):
    id: str
    label: str
    min: float = 0
    max: float = 0


class JobGroupRangesIn(BaseModel):
    fiscal_year: int
    ranges: List[JobGroupRange]


@router.get("")
async def get_settings():
    return db.get_all_settings()


@router.get("/fiscal-years")
async def get_fiscal_years():
    """คืนเฉพาะปีที่มีข้อมูลจริงหรือมีการบันทึก configuration แล้ว"""
    return {"years": db.get_fiscal_years()}


@router.post("")
async def save_settings(body: SettingsIn):
    # ค่า default กลางต้องผ่านกติกาเดียวกับค่าเฉพาะปี เพื่อไม่ให้ปีใหม่
    # ได้เกณฑ์ที่ช่วงคะแนนซ้อนกัน/เรียงผิด
    merged = db.get_all_settings()
    merged.update(body.values)
    _validate_score_tiers(merged)
    for k, v in body.values.items():
        db.set_setting(k, v)
    return {"ok": True}


@router.get("/fiscal-year/{fiscal_year}")
async def get_fy_settings(fiscal_year: int):
    """คืนทั้งค่า override เฉพาะปี (raw, อาจเป็น None ถ้ายังไม่เคยตั้ง), ค่าที่ใช้จริง (effective),
    และประวัติทุกครั้งที่เคยกด 'บันทึกผลลัพธ์' ของปีนี้ (ล่าสุดก่อน, ไม่ทับของเก่า)"""
    audit_log = db.get_calculation_audit_log(fiscal_year)
    override = db.get_fiscal_year_settings(fiscal_year)
    effective = db.get_effective_settings(fiscal_year)
    defaults = db.get_effective_settings(0)
    return {
        "fiscal_year": fiscal_year,
        "override": override,
        "has_saved_settings": override is not None,
        "effective": effective,
        "defaults": defaults,
        "latest_saved": audit_log[0] if audit_log else None,
        "audit_log": audit_log,
    }


def _validate_score_tiers(values):
    """บังคับลำดับเกณฑ์คะแนนให้ตรงกับช่วงที่ผู้ใช้เห็นในแบบประเมิน

    ต้องเรียงจากมากไปน้อย: ดีเด่น > ดีมาก > ดี > พอใช้
    โดย "ดี" ใช้ min_score_for_di ตัวเดียวกันทั้งสิทธิ์และ tier เพื่อไม่ให้
    เกณฑ์สองตัวแยกจากกันแล้วทำให้ช่วงคะแนนซ้อน/หายไป
    """
    def num(key, default):
        value = values.get(key, default)
        if value is None or value == "":
            return float(default)
        return float(value)

    excellent = num("tier_score_1", 95)
    very_good = num("tier_score_2", 85)
    good = num("min_score_for_di", 75)
    fair = num("tier_score_4", 65)
    if not (0 <= fair < good < very_good < excellent <= 100):
        raise HTTPException(
            400,
            "เกณฑ์คะแนนต้องเรียงจากมากไปน้อย: ดีเด่น > ดีมาก > ดี > พอใช้ "
            f"(ปัจจุบัน {excellent:g} / {very_good:g} / {good:g} / {fair:g})"
        )

@router.post("/fiscal-year")
async def save_fy_settings(body: FiscalYearSettingsIn):
    _validate_score_tiers(body.values)
    db.set_fiscal_year_settings(body.fiscal_year, body.values)
    return {"ok": True, "effective": db.get_effective_settings(body.fiscal_year)}


@router.post("/fiscal-year/{fiscal_year}/clear")
async def clear_fy_settings(fiscal_year: int):
    db.clear_fiscal_year_settings(fiscal_year)
    return {"ok": True, "effective": db.get_effective_settings(fiscal_year)}


@router.delete("/fiscal-year/{fiscal_year}")
async def delete_fy(fiscal_year: int):
    """ลบข้อมูลของปีนี้ทั้งหมด สำหรับกรณีระบุปีผิดและต้องการเริ่มใหม่"""
    if fiscal_year < 2500 or fiscal_year > 3000:
        raise HTTPException(400, "ปีงบประมาณต้องเป็น พ.ศ. 2500-3000")
    result = db.delete_fiscal_year(fiscal_year)
    return {"ok": True, "fiscal_year": fiscal_year, **result}


@router.get("/job-group-salary-ranges")
async def get_job_group_ranges(fiscal_year: Optional[int] = None):
    """คืนตารางเงินเดือนของปีที่เลือก ถ้าไม่ระบุปีให้คืนค่าตั้งต้นเพื่อใช้กับ dropdown พนักงาน"""
    if fiscal_year:
        effective = db.get_effective_settings(fiscal_year)
        return {"ranges": effective.get("job_group_salary_ranges", db.DEFAULT_JOB_GROUP_SALARY_RANGES),
                "is_default": db.get_fiscal_year_settings(fiscal_year) is None}
    raw = db.get_all_settings().get(db.JOB_GROUP_SALARY_KEY)
    if raw:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                return {"ranges": parsed, "is_default": False}
        except (json.JSONDecodeError, TypeError):
            pass
    return {"ranges": db.DEFAULT_JOB_GROUP_SALARY_RANGES, "is_default": True}


@router.post("/job-group-salary-ranges")
async def save_job_group_ranges(body: JobGroupRangesIn):
    ids = [r.id for r in body.ranges]
    if len(ids) != len(set(ids)):
        raise HTTPException(400, "id ของแต่ละกลุ่มงานต้องไม่ซ้ำกัน")
    ranges_json = json.dumps([r.model_dump() for r in body.ranges], ensure_ascii=False)
    db.set_fiscal_year_settings(body.fiscal_year, {"job_group_salary_ranges_json": ranges_json})
    return {"ok": True, "effective": db.get_effective_settings(body.fiscal_year)}
