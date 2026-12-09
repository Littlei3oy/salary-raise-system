# -*- coding: utf-8 -*-
"""ที่เก็บข้อมูล: ตั้งค่าครั้งแรก / ใช้ข้อมูลเดิม / ย้ายที่เก็บ / สำรอง-กู้คืน (ย้ายเครื่อง)"""
import os
import sqlite3
import sys
from contextlib import closing
import tempfile
from pathlib import Path

tmp = Path(tempfile.mkdtemp()).resolve()  # Windows: ชื่อย่อ RUNNER~1 -> ชื่อเต็ม
os.environ["SRS_CONFIG_DIR"] = str(tmp / "config")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.core import db, paths, storage

paths.legacy_data_dir = lambda: tmp / "app" / "data"   # โฟลเดอร์ data ข้างโปรแกรม (รุ่นเก่า)


def count_emps(path):
    with closing(sqlite3.connect(path)) as c:
        return c.execute("SELECT COUNT(*) FROM employee").fetchone()[0]


# 1) เปิดครั้งแรก ไม่มีอะไรเลย -> ต้องตั้งค่า
st = storage.status()
assert st["setup_required"] and st["legacy_dir"] is None and st["default_dir"]
print("[OK] เปิดครั้งแรก: ต้องเลือกที่เก็บข้อมูล")

# 2) เลือกโฟลเดอร์ว่าง -> สร้างฐานข้อมูลใหม่ที่นั่น
a = tmp / "A"
r = storage.set_data_dir(str(a))
assert r["created"] and (a / "salary_data.db").exists() and db.DB_PATH == a / "salary_data.db"
assert not storage.status()["setup_required"] and storage.status()["data_dir"] == str(a)
dept = db.get_or_create_department("ก")
db.add_employee("1", "คนเดิม", "x", dept, "2015-01-01", None, 20000)
print("[OK] เลือกโฟลเดอร์ว่าง -> ฐานข้อมูลใหม่")

# 3) ย้ายเครื่อง: เครื่องใหม่ (config ว่าง) เลือกโฟลเดอร์ที่มีข้อมูลอยู่แล้ว -> ใช้ของเดิม ไม่ทับ
paths.config_file().unlink()
assert storage.status()["setup_required"]
r = storage.set_data_dir(str(a))
assert r["existing"] and count_emps(a / "salary_data.db") == 1
print("[OK] เลือกโฟลเดอร์ที่มีข้อมูล -> ใช้ข้อมูลเดิม")

# 4) เปลี่ยนที่เก็บพร้อมย้ายข้อมูลไปด้วย (ของเดิมเก็บไว้ ไม่ลบ)
b = tmp / "B"
r = storage.set_data_dir(str(b), move=True)
assert r["moved"] and count_emps(b / "salary_data.db") == 1 and (a / "salary_data.db").exists()
assert db.DB_PATH == b / "salary_data.db"
# ย้ายไปโฟลเดอร์ที่มีฐานข้อมูลอื่นอยู่แล้ว -> ไม่ทับ ต้อง error
try:
    storage.set_data_dir(str(a), move=True)
    raise AssertionError("ควร error")
except storage.StorageError as e:
    assert "มีข้อมูลอยู่แล้ว" in str(e)
print("[OK] ย้ายที่เก็บ: ก๊อปข้อมูลไป ของเดิมยังอยู่ ไม่ทับข้อมูลคนอื่น")

# 5) สำรอง -> กู้คืนบนเครื่องใหม่
backup = storage.backup_bytes()
assert backup[:16] == b"SQLite format 3\x00"
paths.config_file().unlink()
c = tmp / "C"
r = storage.restore(str(c), backup)
assert r["restored"] and count_emps(c / "salary_data.db") == 1 and db.DB_PATH == c / "salary_data.db"
try:
    storage.restore(str(tmp / "D"), b"not a database")
    raise AssertionError("ควร error")
except storage.StorageError as e:
    assert "ไม่ใช่ไฟล์สำรอง" in str(e)
# กู้คืนทับโฟลเดอร์ที่มีข้อมูล -> เก็บของเดิมเป็นไฟล์สำรองก่อน ไม่หาย
r = storage.restore(str(c), backup)
assert r["previous_saved_as"] and Path(r["previous_saved_as"]).exists()
print("[OK] สำรอง/กู้คืน: ย้ายเครื่องด้วยไฟล์เดียว ไฟล์ผิดประเภทถูกปฏิเสธ")

# 6) ผู้ใช้รุ่นเก่า: มี data ข้างโปรแกรม -> เสนอให้ใช้ต่อ
paths.config_file().unlink()
legacy = tmp / "app" / "data"
legacy.mkdir(parents=True)
(legacy / "salary_data.db").write_bytes(backup)
st = storage.status()
assert st["setup_required"] and st["legacy_dir"] == str(legacy)
print("[OK] ผู้ใช้รุ่นเก่า: เจอข้อมูลเดิมข้างโปรแกรม เสนอให้ใช้ต่อ")

# 7) โฟลเดอร์เขียนไม่ได้ / path ว่าง
for bad in ("", "   "):
    try:
        storage.set_data_dir(bad)
        raise AssertionError("ควร error")
    except storage.StorageError:
        pass
print("[OK] path ว่าง -> ปฏิเสธ")

print("\n✅ ALL TESTS PASSED (STORAGE)")
