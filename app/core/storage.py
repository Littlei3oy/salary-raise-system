# -*- coding: utf-8 -*-
"""ที่เก็บข้อมูลของผู้ใช้: ตั้งค่าครั้งแรก, เปลี่ยน/ย้ายที่เก็บ, สำรอง/กู้คืน (ใช้ย้ายเครื่อง)

ข้อมูลทั้งหมดอยู่ในไฟล์เดียว salary_data.db ในโฟลเดอร์ที่ผู้ใช้เลือก — ย้ายเครื่องได้ 2 ทาง:
1) ก๊อปทั้งโฟลเดอร์ไปเครื่องใหม่ แล้วเลือกโฟลเดอร์นั้นตอนเปิดครั้งแรก
2) กด "สำรองข้อมูล" ได้ไฟล์ .db ไฟล์เดียว -> เครื่องใหม่เลือก "กู้คืนจากไฟล์สำรอง"
ไม่มีการลบข้อมูลเดิมเองเลย: ย้าย = ก๊อป, กู้คืนทับ = เก็บของเดิมเป็นไฟล์สำรองก่อน
"""
import shutil
from contextlib import closing
import sqlite3
import tempfile
from datetime import datetime
from pathlib import Path

from . import db, paths

SQLITE_MAGIC = b"SQLite format 3\x00"


class StorageError(Exception):
    pass


def _db_in(folder: Path) -> Path:
    return folder / paths.DB_FILENAME


def _activate(folder: Path):
    db.DB_PATH = _db_in(folder)
    db.init_db()
    paths.write_config(data_dir=str(folder))


def _prepare_folder(path) -> Path:
    if not path or not str(path).strip():
        raise StorageError("กรุณาเลือกโฟลเดอร์")
    folder = Path(str(path).strip()).expanduser()
    try:
        folder.mkdir(parents=True, exist_ok=True)
        probe = folder / ".write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError as e:
        raise StorageError(f"ใช้โฟลเดอร์นี้ไม่ได้ (สร้างหรือเขียนไฟล์ไม่ได้): {e}")
    return folder.resolve()


def status():
    configured = paths.configured_data_dir()
    legacy = paths.legacy_data_dir()
    current = Path(db.DB_PATH)
    return {
        "setup_required": configured is None,
        "data_dir": str(configured) if configured else None,
        "db_file": str(current),
        "db_exists": current.exists(),
        "default_dir": str(paths.default_data_dir()),
        "legacy_dir": str(legacy) if _db_in(legacy).exists() else None,
        "config_file": str(paths.config_file()),
    }


def set_data_dir(path, move=False):
    """ใช้โฟลเดอร์นี้เป็นที่เก็บข้อมูล
    - มี salary_data.db อยู่แล้ว -> ใช้ของเดิม (กรณีย้ายเครื่อง / เลือกโฟลเดอร์เดิม)
    - ว่าง + move=True -> ก๊อปฐานข้อมูลที่ใช้อยู่ไปที่ใหม่ (ของเดิมเก็บไว้)
    - ว่าง -> เริ่มฐานข้อมูลใหม่"""
    folder = _prepare_folder(path)
    target = _db_in(folder)
    current = Path(db.DB_PATH)
    same = current.exists() and target.exists() and current.resolve() == target.resolve()
    result = {"data_dir": str(folder), "existing": False, "moved": False, "created": False}
    if target.exists() and not same:
        if move and current.exists():
            raise StorageError("โฟลเดอร์ปลายทางมีข้อมูลอยู่แล้ว — เลือกโฟลเดอร์ว่าง หรือเลือก \"ใช้ข้อมูลในโฟลเดอร์นั้น\"")
        result["existing"] = True
    elif same:
        result["existing"] = True
    elif move and current.exists():
        _sqlite_copy(current, target)
        result["moved"] = True
    else:
        result["created"] = True
    _activate(folder)
    return result


def _sqlite_copy(src: Path, dst: Path):
    """ก๊อปฐานข้อมูลแบบปลอดภัยแม้กำลังเปิดใช้อยู่ (sqlite backup API)"""
    # ต้องปิด connection เอง (with sqlite3.connect แค่ commit ไม่ปิด) ไม่งั้น Windows ล็อกไฟล์ไว้ ลบ/ย้ายไม่ได้
    with closing(sqlite3.connect(src)) as s, closing(sqlite3.connect(dst)) as d:
        s.backup(d)


def backup_bytes() -> bytes:
    """ไฟล์สำรองทั้งระบบ (.db ไฟล์เดียว)"""
    src = Path(db.DB_PATH)
    if not src.exists():
        raise StorageError("ยังไม่มีข้อมูลให้สำรอง")
    with tempfile.TemporaryDirectory() as t:
        out = Path(t) / "backup.db"
        _sqlite_copy(src, out)
        return out.read_bytes()


def backup_before_import(fiscal_year) -> str:
    """สำรองก่อนนำเข้าแทนที่ปีเดิม ไว้ในโฟลเดอร์ backups ข้างฐานข้อมูล (ไม่ลบไฟล์เก่าให้เอง) คืนที่อยู่ไฟล์"""
    src = Path(db.DB_PATH)
    folder = src.parent / "backups"
    out = folder / f"salary_data.before-import-{fiscal_year}-{datetime.now():%Y%m%d-%H%M%S-%f}.db"
    try:
        folder.mkdir(exist_ok=True)
        _sqlite_copy(src, out)
    except (OSError, sqlite3.Error) as e:
        raise StorageError(f"สำรองข้อมูลก่อนแทนที่ไม่สำเร็จ จึงยังไม่นำเข้า (ข้อมูลเดิมยังอยู่ครบ): {e}")
    return str(out)


def backup_filename() -> str:
    return f"salary-data-backup-{datetime.now():%Y%m%d-%H%M}.db"


def restore(path, content: bytes):
    """กู้คืนจากไฟล์สำรองลงโฟลเดอร์ที่เลือก แล้วใช้โฟลเดอร์นั้น
    ถ้ามีข้อมูลอยู่แล้ว เก็บของเดิมเป็น salary_data.before-restore-<เวลา>.db ก่อน"""
    if not content or not content.startswith(SQLITE_MAGIC):
        raise StorageError("ไฟล์นี้ไม่ใช่ไฟล์สำรองของโปรแกรม (ต้องเป็นไฟล์ .db ที่ได้จากปุ่ม \"สำรองข้อมูล\")")
    folder = _prepare_folder(path)
    target = _db_in(folder)
    with tempfile.TemporaryDirectory() as t:
        incoming = Path(t) / "in.db"
        incoming.write_bytes(content)
        try:
            with closing(sqlite3.connect(incoming)) as c:
                c.execute("SELECT COUNT(*) FROM employee").fetchone()
        except sqlite3.DatabaseError:
            raise StorageError("ไฟล์นี้ไม่ใช่ไฟล์สำรองของโปรแกรม หรือไฟล์เสีย")
        previous = None
        if target.exists():
            previous = folder / f"salary_data.before-restore-{datetime.now():%Y%m%d-%H%M%S}.db"
            shutil.copy2(target, previous)
        _sqlite_copy(incoming, target)
    _activate(folder)
    return {"restored": True, "data_dir": str(folder), "previous_saved_as": str(previous) if previous else None}


def pick_folder(initial=None):
    """เปิดหน้าต่างเลือกโฟลเดอร์ของ Windows บนเครื่องนี้ (โปรแกรมรันในเครื่องผู้ใช้เอง) — ยกเลิก = None"""
    try:
        import tkinter
        from tkinter import filedialog
    except ImportError:
        raise StorageError("เปิดหน้าต่างเลือกโฟลเดอร์ไม่ได้ — พิมพ์ที่อยู่โฟลเดอร์เองแทน")
    root = tkinter.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        chosen = filedialog.askdirectory(parent=root, initialdir=initial or str(Path.home()),
                                         title="เลือกโฟลเดอร์เก็บข้อมูลระบบเลื่อนค่าตอบแทน", mustexist=False)
    finally:
        root.destroy()
    return str(Path(chosen)) if chosen else None
