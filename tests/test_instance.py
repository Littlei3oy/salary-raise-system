# -*- coding: utf-8 -*-
"""เปิดโปรแกรมซ้ำ / ตัวเก่าค้าง: ต้องเปิดได้เสมอ"""
import os
import socket
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from app.core import instance
from app.version import APP_VERSION

H = "127.0.0.1"


def free_port():
    with socket.socket() as s:
        s.bind((H, 0))
        return s.getsockname()[1]


def start_server(port):
    env = {**os.environ, "SRS_CONFIG_DIR": tempfile.mkdtemp(), "PYTHONUTF8": "1"}
    p = subprocess.Popen([sys.executable, os.path.join(ROOT, "main.py"), "--no-browser", "--no-watchdog",
                          "--port", str(port)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(100):
        if not instance.port_free(H, port):
            time.sleep(0.5)
            return p
        time.sleep(0.2)
    p.kill()
    raise AssertionError("server ไม่ขึ้น")


# 1) พอร์ตว่าง -> เริ่มที่พอร์ตนั้น
port = free_port()
assert instance.resolve(H, port, APP_VERSION) == ("start", port)
print("[OK] พอร์ตว่าง -> เริ่มปกติ")

# 2) ตัวเดียวกันเปิดอยู่แล้ว -> เปิดเบราว์เซอร์ไปหา ไม่เปิดซ้ำ
srv = start_server(port)
try:
    assert instance.resolve(H, port, APP_VERSION) == ("open", port)
    print("[OK] เปิดซ้ำ (เวอร์ชันเดียวกัน) -> ไปหน้าตัวที่รันอยู่")

    # 3) ตัวเก่า (คนละเวอร์ชัน) ค้างอยู่ -> สั่งปิด แล้วใช้พอร์ตเดิม
    action, p = instance.resolve(H, port, "v999.0.0")
    assert (action, p) == ("start", port), (action, p)
    srv.wait(timeout=10)
    print("[OK] ตัวเก่าค้าง -> ปิดตัวเก่าให้ แล้วเปิดตัวใหม่ที่พอร์ตเดิม")
finally:
    if srv.poll() is None:
        srv.kill()

# 4) โปรแกรมอื่นจองพอร์ต -> ใช้พอร์ตถัดไป
port = free_port()
blocker = socket.socket()
blocker.bind((H, port))
blocker.listen()
try:
    action, p = instance.resolve(H, port, APP_VERSION)
    assert action == "start" and p != port and instance.port_free(H, p), (action, p)
finally:
    blocker.close()
print("[OK] โปรแกรมอื่นใช้พอร์ต -> ใช้พอร์ตถัดไป")

print("\n✅ ALL TESTS PASSED (SINGLE INSTANCE)")
