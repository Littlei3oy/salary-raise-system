# -*- coding: utf-8 -*-
"""
app/core/paths.py
หา path ของโปรแกรม และ "ที่เก็บข้อมูล" ที่ผู้ใช้เลือกเองตอนเปิดครั้งแรก

- ที่เก็บข้อมูลจำไว้ในไฟล์ตั้งค่าของเครื่อง (Windows: %APPDATA%\\SalaryRaiseSystem\\config.json)
  แยกจากตัวโปรแกรม — อัปเดต/ติดตั้งโปรแกรมใหม่ ข้อมูลไม่หาย
- ย้ายเครื่อง: ก๊อปโฟลเดอร์ข้อมูล (หรือไฟล์สำรอง .db) ไปเครื่องใหม่ แล้วเลือกตอนเปิดครั้งแรก
- โปรแกรมรุ่นเก่าเก็บไว้ที่ <โฟลเดอร์โปรแกรม>/data — ถ้าเจอ จะเสนอให้ใช้ต่อในหน้าตั้งค่าครั้งแรก

ห้ามใช้ sys._MEIPASS สำหรับข้อมูลถาวร (โฟลเดอร์นั้นถูกลบทุกครั้งที่ปิด .exe)
"""
import json
import os
import sys
from pathlib import Path

DB_FILENAME = "salary_data.db"
APP_DIR_NAME = "SalaryRaiseSystem"


def app_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    # dev mode: ไฟล์นี้อยู่ที่ app/core/paths.py -> project root คือ parent.parent.parent
    return Path(__file__).resolve().parent.parent.parent


def config_dir() -> Path:
    override = os.environ.get("SRS_CONFIG_DIR")
    if override:
        return Path(override)
    if os.name == "nt":
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / APP_DIR_NAME
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / APP_DIR_NAME


def config_file() -> Path:
    return config_dir() / "config.json"


def read_config() -> dict:
    try:
        return json.loads(config_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def write_config(**values) -> None:
    cfg = {**read_config(), **values}
    config_dir().mkdir(parents=True, exist_ok=True)
    config_file().write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def legacy_data_dir() -> Path:
    """ที่เก็บของโปรแกรมรุ่นก่อน v1.49 (โฟลเดอร์ data ข้างตัวโปรแกรม)"""
    return app_base_dir() / "data"


def default_data_dir() -> Path:
    """ค่าที่เสนอในหน้าตั้งค่าครั้งแรก: Documents\\SalaryRaiseSystem"""
    return Path.home() / "Documents" / APP_DIR_NAME


def configured_data_dir():
    """ที่เก็บข้อมูลที่ผู้ใช้เลือกไว้ (None = ยังไม่เคยตั้ง -> ต้องขึ้นหน้าตั้งค่าครั้งแรก)"""
    d = read_config().get("data_dir")
    return Path(d) if d else None


def data_dir() -> Path:
    """ที่เก็บข้อมูลที่ใช้อยู่ตอนนี้ — ยังไม่ได้ตั้ง ใช้โฟลเดอร์ data ข้างโปรแกรมชั่วคราว (เหมือนรุ่นเก่า)"""
    return configured_data_dir() or legacy_data_dir()
