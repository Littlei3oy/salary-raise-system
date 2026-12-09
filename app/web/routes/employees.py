# -*- coding: utf-8 -*-
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.core import db

router = APIRouter()


class EmployeeIn(BaseModel):
    position_no: str = ""
    full_name: str
    position_title: str = ""
    dept_id: Optional[int] = None
    start_date: Optional[str] = None  # ISO yyyy-mm-dd (จาก <input type="date">)
    end_date: Optional[str] = None
    base_salary: float = 0
    job_group: str = ""  # id ตาม db.DEFAULT_JOB_GROUP_SALARY_RANGES เช่น "administrative" — ไม่บังคับ
    fiscal_year: Optional[int] = None  # ถ้ามี ให้ผูกพนักงานกับปีงบประมาณที่กำลังทำงานอยู่


@router.get("")
async def list_employees(fiscal_year: Optional[int] = None):
    rows = db.list_employees_for_fiscal_year(fiscal_year) if fiscal_year else db.list_employees()
    capped = db.capped_shortfall_totals()  # [v1.46.0]
    for r in rows:
        c = capped.get(r["emp_id"])
        r["capped_shortfall_total"] = c["total"] if c else 0
        r["capped_years"] = c["years"] if c else 0
        r["capped_history"] = db.get_capped_history(r["emp_id"]) if c else []
        salary_info = db.get_latest_salary_info(r["emp_id"])
        r["current_salary"] = salary_info["amount"]
        r["current_salary_fiscal_year"] = salary_info["fiscal_year"]
        r["current_salary_source"] = salary_info["source"]
    return rows


@router.get("/position-job-group-map")
async def get_position_job_group_map():
    """แผนที่ 'ชื่อตำแหน่ง -> กลุ่มงาน' ที่ระบบสะสมไว้จากที่ผู้ใช้เคยยืนยันจริง — ใช้เสนอ (ไม่ล็อก)
    ตอนกรอกพนักงานคนใหม่ที่มีชื่อตำแหน่งตรงกับที่เคยเจอมาก่อน"""
    return db.get_position_job_group_map()


class PositionJobGroupMapIn(BaseModel):
    mapping: dict  # {ชื่อตำแหน่ง: job_group_id}


@router.put("/position-job-group-map")
async def set_position_job_group_map(body: PositionJobGroupMapIn):
    # v1.38.18: เพิ่ม endpoint นี้เพื่อให้จัดการแผนที่ "ตำแหน่ง -> กลุ่มงาน" ได้จากหน้าเว็บโดยตรง (แท็บ
    # "หน่วยงาน/กลุ่มงาน") เดิมมีแค่ GET endpoint อ่านอย่างเดียว การเขียนเคยทำได้ทางเดียวคือผ่านฟอร์ม
    # "ข้อมูลพนักงาน" เก่าที่ถูกลบไปแล้ว (v1.37.79) ทำให้ตั้งแต่นั้นมาไม่มีทางแก้แผนที่นี้ได้เลย
    db.set_position_job_group_map({k: v for k, v in body.mapping.items() if str(k).strip()})
    return {"ok": True, "mapping": db.get_position_job_group_map()}


@router.get("/{emp_id}/capped-history")
async def capped_history(emp_id: int):
    """[v1.46.0] ประวัติรายปีที่ติดเพดานกลุ่มงาน (ควรได้ / ได้จริง / ขาด)"""
    return db.get_capped_history(emp_id)


@router.get("/{emp_id}")
async def get_employee(emp_id: int):
    emp = db.get_employee(emp_id)
    if not emp:
        raise HTTPException(404, "ไม่พบพนักงาน")
    return emp


@router.post("")
async def add_employee(body: EmployeeIn):
    if not body.full_name.strip():
        raise HTTPException(400, "กรุณาระบุชื่อ-สกุล")
    new_id = db.add_employee(
        body.position_no, body.full_name.strip(), body.position_title,
        body.dept_id, body.start_date, body.end_date, body.base_salary,
        job_group=body.job_group,
    )
    db.learn_position_job_group(body.position_title, body.job_group)
    if body.fiscal_year:
        db.add_employee_to_fiscal_year(new_id, body.fiscal_year, source="manual")
    return {"ok": True, "emp_id": new_id}


@router.put("/{emp_id}")
async def update_employee(emp_id: int, body: EmployeeIn):
    if not db.get_employee(emp_id):
        raise HTTPException(404, "ไม่พบพนักงาน")
    db.update_employee(
        emp_id, body.position_no, body.full_name.strip(), body.position_title,
        body.dept_id, body.start_date, body.end_date, body.base_salary,
        job_group=body.job_group,
    )
    db.learn_position_job_group(body.position_title, body.job_group)
    if body.fiscal_year:
        db.add_employee_to_fiscal_year(emp_id, body.fiscal_year, source="manual")
    return {"ok": True}


@router.delete("/{emp_id}")
async def delete_employee(emp_id: int):
    db.delete_employee(emp_id)
    return {"ok": True}
