# -*- coding: utf-8 -*-
"""ที่เก็บข้อมูล: หน้าตั้งค่าครั้งแรก, เปลี่ยน/ย้ายที่เก็บ, สำรอง/กู้คืน"""
from typing import Optional

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel

from app.core import storage

router = APIRouter()


class UseRequest(BaseModel):
    path: str
    move: bool = False


class PickRequest(BaseModel):
    initial: Optional[str] = None


def _call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except storage.StorageError as e:
        raise HTTPException(400, str(e))


@router.get("")
def get_status(request: Request):
    st = storage.status()
    # หน้าเว็บขึ้นหน้าตั้งค่าครั้งแรกเฉพาะตอนรันจริง (main.py) — เทสที่สร้าง app เองไม่ขึ้น
    st["show_setup"] = st["setup_required"] and getattr(request.app.state, "require_setup", False)
    return st


@router.post("/pick")
def pick(body: PickRequest):
    return {"path": _call(storage.pick_folder, body.initial)}


@router.post("/use")
def use(body: UseRequest):
    return _call(storage.set_data_dir, body.path, move=body.move)


@router.get("/backup")
def backup():
    data = _call(storage.backup_bytes)
    return Response(data, media_type="application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="{storage.backup_filename()}"'})


@router.post("/restore")
async def restore(path: str = Form(...), file: UploadFile = File(...)):
    return _call(storage.restore, path, await file.read())
