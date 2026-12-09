# -*- coding: utf-8 -*-
from typing import List

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.core import db

router = APIRouter()


class DepartmentIn(BaseModel):
    name: str
    parent: str = ""


class ReorderIn(BaseModel):
    dept_ids: List[int]  # เรียงตามลำดับที่ต้องการ (บนสุด = อันดับ 1)


@router.get("")
async def list_departments():
    return db.list_departments()


@router.post("")
async def add_department(body: DepartmentIn):
    name = body.name.strip()
    if not name:
        raise HTTPException(400, "กรุณาระบุชื่อหน่วยงาน")
    db.add_department(name, body.parent)
    return {"ok": True}


@router.post("/reorder")
async def reorder_departments(body: ReorderIn):
    """จัดลำดับหน่วยงานใหม่ (ปุ่ม ขึ้น/ลง ในหน้าเว็บ) — มีผลกับลำดับตอน export/print ด้วย"""
    existing_ids = {d["dept_id"] for d in db.list_departments()}
    if set(body.dept_ids) != existing_ids:
        raise HTTPException(400, "รายการหน่วยงานที่ส่งมาไม่ตรงกับที่มีอยู่จริง (อาจมีการแก้ไขจากที่อื่นพร้อมกัน) ลองโหลดหน้าใหม่แล้วลองอีกครั้ง")
    db.reorder_departments(body.dept_ids)
    return {"ok": True}


@router.delete("/{dept_id}")
async def delete_department(dept_id: int):
    db.delete_department(dept_id)
    return {"ok": True}
