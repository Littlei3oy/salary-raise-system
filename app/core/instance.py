# -*- coding: utf-8 -*-
"""เปิดโปรแกรมซ้ำ / ตัวเก่ายังค้างอยู่ — ให้เปิดได้เสมอ (มาตรฐาน local-webapp §6)

ตอนเปิด: ดูไฟล์ instance.json (พอร์ต + token ของตัวที่รันอยู่) แล้วถามตัวนั้นว่าเป็นใคร
- โปรแกรมนี้ เวอร์ชันเดียวกัน  -> "reuse": เปิดเบราว์เซอร์ไปหาตัวที่รันอยู่ แล้วจบ (ไม่เปิดซ้อน)
- โปรแกรมนี้ คนละเวอร์ชัน    -> สั่งตัวเก่าปิด (ใช้ token) รอจนปิดจริง แล้วเริ่มที่พอร์ตเดิม
- ปิดไม่ได้ / โปรแกรมอื่นใช้พอร์ต -> ใช้พอร์ตถัดไปที่ว่าง
"""
import json
import os
import secrets
import socket
import time
import urllib.request
from datetime import datetime, timezone

from . import paths

APP_ID = "salary-raise-system"
PORT_RANGE = 20


def lock_file():
    return paths.config_dir() / "instance.json"


def new_token():
    return secrets.token_urlsafe(32)


def read_lock():
    try:
        return json.loads(lock_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def write_lock(port, token, version):
    data = {"app_id": APP_ID, "version": version, "pid": os.getpid(), "port": port, "token": token,
            "started_at": datetime.now(timezone.utc).isoformat()}
    lock_file().parent.mkdir(parents=True, exist_ok=True)
    tmp = lock_file().with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    os.replace(tmp, lock_file())


def release_lock():
    """ลบ lock เฉพาะถ้าเป็นของโปรเซสนี้ (กันลบของตัวใหม่ที่เปิดมาแทน)"""
    if read_lock().get("pid") == os.getpid():
        try:
            lock_file().unlink()
        except OSError:
            pass


def port_free(host, port):
    with socket.socket() as s:
        if os.name != "nt":
            # เหมือนที่ uvicorn ทำ: พอร์ตที่เพิ่งปิด (TIME_WAIT) ใช้ต่อได้ · Windows ไม่ใช้ เพราะความหมายต่างกัน
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((host, port))
            return True
        except OSError:
            return False


def _running_version(host, port):
    try:
        # URL เป็น loopback ที่โปรแกรมสร้างเอง
        with urllib.request.urlopen(f"http://{host}:{port}/api/version", timeout=2) as r:  # noqa: S310
            data = json.loads(r.read().decode("utf-8"))
    except (OSError, ValueError):
        return None
    # รุ่นก่อน v1.49.2 ไม่มี "app" ในคำตอบ — นับว่าเป็นโปรแกรมนี้ถ้ามี "version"
    if data.get("app", APP_ID) == APP_ID and data.get("version"):
        return data["version"]
    return None


def _ask_shutdown(host, port, token, wait):
    if token:
        req = urllib.request.Request(f"http://{host}:{port}/api/shutdown", data=b"{}", method="POST",
                                     headers={"Content-Type": "application/json", "X-Shutdown-Token": token})
        try:
            urllib.request.urlopen(req, timeout=3).close()  # noqa: S310
        except OSError:
            pass
    end = time.monotonic() + wait
    while time.monotonic() < end:
        if port_free(host, port):
            return True
        time.sleep(0.2)
    return False


def resolve(host, port, my_version, say=lambda _m: None):
    """คืน ("reuse", port) = มีตัวเดียวกันรันอยู่ ให้เปิดเบราว์เซอร์ไปหาแล้วจบ
            ("start", port) = เริ่ม server ที่พอร์ตนี้
            ("busy", port)  = ไม่มีพอร์ตว่างเลย"""
    lock = read_lock()
    if lock.get("app_id") == APP_ID and lock.get("port"):
        port = int(lock["port"])
    if port_free(host, port):
        return "start", port
    running = _running_version(host, port)
    if running == my_version:
        return "reuse", port
    if running is not None:
        say(f"Found an older version ({running}) still running on port {port} - stopping it...")
        token = lock.get("token") if lock.get("port") == port else None
        if _ask_shutdown(host, port, token, wait=15.0 if token else 2.0):
            return "start", port
        say("The older version did not stop - starting on another port instead.")
    for p in range(port + 1, port + PORT_RANGE):
        if port_free(host, p):
            say(f"Port {port} is in use - using port {p}")
            return "start", p
    return "busy", port
