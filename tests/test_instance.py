# -*- coding: utf-8 -*-
"""วงจรชีวิตของโปรแกรม (มาตรฐาน local-webapp §6-7): เปิดซ้ำ / ตัวเก่าค้าง / ปิดแท็บแล้วโปรแกรม (และ CMD) ปิดเอง"""
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

CFG = tempfile.mkdtemp()
os.environ["SRS_CONFIG_DIR"] = CFG
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from app.core import instance
from app.version import APP_VERSION

H = "127.0.0.1"


def free_port():
    with socket.socket() as s:
        s.bind((H, 0))
        return s.getsockname()[1]


def start_server(port, *extra):
    env = {**os.environ, "PYTHONUTF8": "1"}
    p = subprocess.Popen([sys.executable, os.path.join(ROOT, "main.py"), "--no-browser", "--port", str(port), *extra],
                         env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
    for _ in range(150):
        if instance.read_lock().get("pid") == p.pid:
            return p
        if p.poll() is not None:
            raise AssertionError("server จบก่อนพร้อม: " + p.stdout.read())
        time.sleep(0.1)
    p.kill()
    raise AssertionError("server ไม่ขึ้น")


def post(url, **headers):
    req = urllib.request.Request(url, data=b"", method="POST", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=3) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


# 1) พอร์ตว่าง -> เริ่มปกติ
port = free_port()
assert instance.resolve(H, port, APP_VERSION) == ("start", port)
print("[OK] พอร์ตว่าง -> เริ่มปกติ")

# 2) เปิดซ้ำ (เวอร์ชันเดียวกัน) -> ใช้ตัวเดิม ไม่เปิดซ้อน · CMD แสดงสถานะภาษาอังกฤษตามมาตรฐาน
srv = start_server(port, "--no-watchdog")
try:
    assert instance.resolve(H, port, APP_VERSION) == ("reuse", port)
    out = subprocess.run([sys.executable, os.path.join(ROOT, "main.py"), "--no-browser", "--port", str(port)],
                         capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert out.returncode == 0 and "Already running - reusing it" in out.stdout, out.stdout
    print("[OK] เปิดซ้ำ -> ใช้ตัวที่รันอยู่ (exit 0)")

    # 3) สั่งปิดโดยไม่มี token -> ปฏิเสธ
    assert post(f"http://{H}:{port}/api/shutdown") == 403
    print("[OK] /api/shutdown ไม่มี token -> 403")

    # 4) ตัวเก่า (คนละเวอร์ชัน) ค้าง -> สั่งปิดด้วย token ตัวเก่าปิดเองแบบปกติ (exit 0) แล้วใช้พอร์ตเดิม
    msgs = []
    assert instance.resolve(H, port, "v99.0.0", say=msgs.append) == ("start", port)
    assert srv.wait(timeout=15) == 0, "ตัวเก่าต้องปิดด้วย exit code 0"
    text = srv.stdout.read()
    assert "Running at http://127.0.0.1:" in text and "Application stopped." in text, text
    assert any("older version" in m for m in msgs), msgs
    print("[OK] ตัวเก่าค้าง -> ปิดให้ (exit 0) แล้วเปิดตัวใหม่ที่พอร์ตเดิม")
finally:
    if srv.poll() is None:
        srv.kill()

# 5) ปิดแท็บ (sendBeacon) -> โปรแกรมปิดเองภายใน ~ grace + startup ด้วย exit 0 (หน้าต่าง CMD จึงปิดตาม)
port = free_port()
srv = start_server(port)
try:
    t0 = time.monotonic()
    assert post(f"http://{H}:{port}/api/heartbeat?sid=tab1") == 200
    assert post(f"http://{H}:{port}/api/heartbeat/close?sid=tab1") == 200
    rc = srv.wait(timeout=40)
    assert rc == 0, rc
    print(f"[OK] ปิดแท็บ -> โปรแกรมปิดเอง exit 0 ใน {time.monotonic() - t0:.0f} วิ")
finally:
    if srv.poll() is None:
        srv.kill()
assert not instance.read_lock(), "ต้องลบ instance.json ตอนปิด"
print("[OK] ลบ instance.json ตอนปิด")

# 6) โปรแกรมอื่นจองพอร์ต -> ใช้พอร์ตถัดไป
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

print("\n✅ ALL TESTS PASSED (SINGLE INSTANCE + LIFECYCLE)")
