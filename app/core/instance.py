# -*- coding: utf-8 -*-
"""เปิดโปรแกรมซ้ำ / ตัวเก่ายังค้างอยู่ — ให้เปิดได้เสมอ ไม่ต้องให้ผู้ใช้ไปปิดอะไรเอง

ก่อนเริ่ม server ดูว่าพอร์ตมีคนใช้อยู่ไหม:
- เป็นโปรแกรมนี้ เวอร์ชันเดียวกัน   -> เปิดเบราว์เซอร์ไปหาตัวที่รันอยู่ แล้วจบ (ไม่เปิดซ้ำ)
- เป็นโปรแกรมนี้ คนละเวอร์ชัน     -> สั่งตัวเก่าปิด (POST /api/shutdown) แล้วใช้พอร์ตเดิม
- ตัวเก่าไม่ยอมปิด / โปรแกรมอื่นใช้พอร์ต -> ใช้พอร์ตถัดไปที่ว่าง
"""
import json
import os
import socket
import time
import urllib.request

PORT_RANGE = 20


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
        with urllib.request.urlopen(f"http://{host}:{port}/api/version", timeout=2) as r:
            data = json.loads(r.read().decode("utf-8"))
        # รุ่นก่อน v1.49.2 ไม่มี "app" ในคำตอบ — นับว่าเป็นโปรแกรมนี้ถ้ามี "version"
        if data.get("app", "salary-raise-system") == "salary-raise-system" and data.get("version"):
            return data["version"]
        return None
    except Exception:
        return None


def _ask_shutdown(host, port, wait=8.0):
    try:
        req = urllib.request.Request(f"http://{host}:{port}/api/shutdown", data=b"{}", method="POST",
                                     headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=3).close()
    except Exception:
        pass
    end = time.monotonic() + wait
    while time.monotonic() < end:
        if port_free(host, port):
            return True
        time.sleep(0.2)
    return False


def resolve(host, port, my_version):
    """คืน ("open", port) = มีตัวเดียวกันรันอยู่แล้ว ให้เปิดเบราว์เซอร์ไปหาแล้วจบ
            ("start", port) = เริ่ม server ที่พอร์ตนี้"""
    if port_free(host, port):
        return "start", port
    running = _running_version(host, port)
    if running == my_version:
        return "open", port
    if running is not None and _ask_shutdown(host, port):
        return "start", port
    for p in range(port + 1, port + PORT_RANGE):
        if port_free(host, p):
            return "start", p
    raise RuntimeError(f"ไม่มีพอร์ตว่างระหว่าง {port}-{port + PORT_RANGE - 1}")
