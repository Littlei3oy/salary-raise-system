# -*- coding: utf-8 -*-
"""อัปเดต .exe ด้วยปุ่มเดียว: ตรวจ GitHub Releases -> โหลดตัวใหม่ -> สลับไฟล์ (จำลองบนเครื่องนี้ ไม่ต้องมี .exe จริง)"""
import functools
import http.server
import os
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.core import updater
from app.version import APP_VERSION

# เซิร์ฟเวอร์จำลองที่ปล่อยไฟล์ .exe ตัวใหม่
srv_dir = Path(tempfile.mkdtemp())
(srv_dir / "salary-raise-system.exe").write_bytes(b"NEW-EXE" * 1000)
handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(srv_dir))
handler.log_message = lambda *a: None
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_address[1]}/salary-raise-system.exe"

# ตัวที่ "กำลังรัน"
app_dir = Path(tempfile.mkdtemp())
exe = app_dir / "salary-raise-system.exe"
exe.write_bytes(b"OLD-EXE")
(app_dir / "data").mkdir()
(app_dir / "data" / "salary_data.db").write_bytes(b"DATA")
sys.frozen = True
sys.executable = str(exe)


import hashlib
GOOD_SHA = hashlib.sha256(b"NEW-EXE" * 1000).hexdigest()


def release(tag, size=7000, url=URL, digest="sha256:" + GOOD_SHA):
    asset = {"name": "salary-raise-system.exe", "size": size, "browser_download_url": url}
    if digest:
        asset["digest"] = digest
    updater._http_json = lambda u: {"tag_name": tag, "body": "- แก้บั๊ก A\n- เพิ่มปุ่ม B", "assets": [asset]}


assert updater.status()["available"] and updater.status()["mode"] == "exe"

# 1) เวอร์ชันเดียวกัน/เก่ากว่า -> ไม่มีอัปเดต
release(APP_VERSION)
c = updater.check()
assert not c["update_available"], c
assert updater.apply() == {"updated": False, "version": APP_VERSION}
assert exe.read_bytes() == b"OLD-EXE"
print("[OK] ไม่มีเวอร์ชันใหม่ -> ไม่แตะไฟล์")
assert updater._change_lines("**เลือกโหลดไฟล์**\n| a | b |\n\n---\n\n## v9\n- แก้ A\n- เพิ่ม B") == ["แก้ A", "เพิ่ม B"]
print("[OK] รายการเปลี่ยนแปลงข้ามส่วนวิธีดาวน์โหลด (ก่อนเส้น ---)")

# 2) โหลดมาไม่ครบ -> ตัวเดิมอยู่ครบ ไม่มีไฟล์ค้าง
release("v99.0.0", size=123)
try:
    updater.apply()
    raise AssertionError("ควร error")
except updater.UpdateError as e:
    assert "ไม่ครบ" in str(e)
assert exe.read_bytes() == b"OLD-EXE" and not (app_dir / "salary-raise-system.exe.new").exists()
print("[OK] ไฟล์ไม่ครบ -> ยกเลิก ตัวเดิมใช้ต่อได้")

# 3) เน็ตเสีย/URL ผิด -> ตัวเดิมอยู่ครบ
release("v99.0.0", url="http://127.0.0.1:1/nope.exe")
try:
    updater.apply()
    raise AssertionError("ควร error")
except updater.UpdateError as e:
    assert "ยังใช้ได้" in str(e)
assert exe.read_bytes() == b"OLD-EXE"
print("[OK] โหลดไม่ได้ -> ตัวเดิมใช้ต่อได้")

# 3b) ขนาดครบแต่เนื้อไฟล์ไม่ตรง SHA-256 ที่ GitHub บอก -> ยกเลิก
release("v99.0.0", digest="sha256:" + "0" * 64)
try:
    updater.apply()
    raise AssertionError("ควร error")
except updater.UpdateError as e:
    assert "ไม่ตรง" in str(e), e
assert exe.read_bytes() == b"OLD-EXE" and not (app_dir / "salary-raise-system.exe.new").exists()
print("[OK] SHA-256 ไม่ตรง -> ยกเลิก ตัวเดิมใช้ต่อได้")

# 4) มีเวอร์ชันใหม่ -> สลับไฟล์ ข้อมูลไม่ถูกแตะ
release("v99.0.0")
c = updater.check()
assert c["update_available"] and c["latest_version"] == "v99.0.0" and c["changes"] == ["แก้บั๊ก A", "เพิ่มปุ่ม B"]
r = updater.apply()
assert r == {"updated": True, "version": "v99.0.0"}, r
assert exe.read_bytes() == b"NEW-EXE" * 1000
assert (app_dir / "salary-raise-system.exe.old").read_bytes() == b"OLD-EXE"
assert (app_dir / "data" / "salary_data.db").read_bytes() == b"DATA"
updater.cleanup_old_exe()
assert not (app_dir / "salary-raise-system.exe.old").exists()
print("[OK] อัปเดต: ตัวใหม่แทนที่ ตัวเก่าลบตอนเปิดรอบหน้า ข้อมูลอยู่ครบ")

assert updater._parse_version("v1.47.10") > updater._parse_version("v1.47.9")
srv.shutdown()
print("\n✅ ALL TESTS PASSED (EXE UPDATER)")
