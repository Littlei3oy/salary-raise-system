# -*- coding: utf-8 -*-
"""
main.py - entry point ของระบบคำนวณเลื่อนค่าตอบแทนพนักงานราชการ
รันด้วย: python main.py   (หรือ run.bat / run.sh / SalaryRaiseSystem.exe)
"""
import argparse
import os
import sys
import threading
import time
import webbrowser

from app.version import APP_VERSION

NO_CONNECTION_GRACE_SECONDS = 3   # กัน refresh page แล้วโดนปิดก่อนเชื่อมต่อใหม่ทัน
STARTUP_GRACE_SECONDS = 5         # เผื่อ browser/JS โหลดช้า
# heartbeat.js ส่ง POST /api/heartbeat ทุก 15 วิ เมื่อใช้โหมด polling (กรณี WebSocket
# ถูกบล็อก) — ให้ถือว่ายังมีคนเปิดอยู่ถ้าเพิ่งได้รับ ping ภายในเวลานี้
HTTP_HEARTBEAT_TTL_SECONDS = 45


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="salary-raise-system")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8781)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--no-watchdog", action="store_true",
                        help="ไม่ต้องปิดตัวเองเมื่อไม่มี tab เปิดอยู่ (ใช้ตอนเทส/CI ที่ไม่มี browser)")
    parser.add_argument("--idle-timeout", type=int, default=7200)
    # [v1.47.0] เปิดใหม่หลังกดอัปเดต: รอให้โปรเซสเก่าปล่อยพอร์ตก่อน
    parser.add_argument("--restart-wait", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    _redirect_output_if_windowed()

    if args.restart_wait:
        import socket
        for _ in range(50):
            with socket.socket() as s:
                try:
                    s.bind((args.host, args.port))
                    break
                except OSError:
                    time.sleep(0.2)

    if not getattr(sys, "frozen", False):
        # โหมดพัฒนา: รวม js/src/*.js เป็น app.js ให้อัตโนมัติ (ใน .exe ไม่มี src/ จึงข้าม)
        try:
            sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools"))
            import build_js
            if build_js.build():
                print("[dev] สร้าง app.js ใหม่จาก js/src/")
        except Exception as ex:  # ไม่ให้การ build หน้าเว็บทำโปรแกรมเปิดไม่ได้
            print(f"[dev] ข้ามการสร้าง app.js: {ex}")

    # เปิดซ้ำ / ตัวเก่าค้าง: เปิดเบราว์เซอร์ไปหาตัวที่รันอยู่ หรือปิดตัวเก่า หรือใช้พอร์ตถัดไป
    from app.core import instance
    action, args.port = instance.resolve(args.host, args.port, APP_VERSION)
    if action == "open":
        if not args.no_browser:
            webbrowser.open(f"http://{args.host}:{args.port}/")
        return 0

    import uvicorn
    from app.core.db import init_db
    from app.web import create_app

    from app.core import paths
    if paths.configured_data_dir() is not None:
        init_db()   # ยังไม่ได้เลือกที่เก็บ = ยังไม่สร้างไฟล์ใด ๆ รอหน้าตั้งค่าครั้งแรก
    from app.core.updater import cleanup_old_exe
    cleanup_old_exe()
    app = create_app()
    app.state.require_setup = True
    app.state.host, app.state.port = args.host, args.port  # [v1.47.0] ใช้ตอนเปิดใหม่หลังอัปเดต

    app.state.last_ping = time.monotonic()
    app.state.active_connections = 0
    app.state.last_http_heartbeat = None

    def _watchdog():
        time.sleep(STARTUP_GRACE_SECONDS)
        no_connection_since = None
        while True:
            time.sleep(2)
            now = time.monotonic()
            active = getattr(app.state, "active_connections", 0)
            last_http = getattr(app.state, "last_http_heartbeat", None)
            http_alive = last_http is not None and now - last_http < HTTP_HEARTBEAT_TTL_SECONDS
            if active == 0 and not http_alive:
                no_connection_since = no_connection_since or now
                if now - no_connection_since > NO_CONNECTION_GRACE_SECONDS:
                    os._exit(0)
            else:
                no_connection_since = None
            if args.idle_timeout > 0 and now - getattr(app.state, "last_ping", now) > args.idle_timeout:
                os._exit(0)

    if not args.no_watchdog:
        threading.Thread(target=_watchdog, daemon=True).start()

    url = f"http://{args.host}:{args.port}/"
    print(f"ระบบคำนวณเลื่อนค่าตอบแทนพนักงานราชการ {APP_VERSION} กำลังทำงานที่ {url}")
    print("ปิดแท็บ/หน้าต่างเบราว์เซอร์เพื่อปิดโปรแกรมนี้โดยอัตโนมัติ")

    if not args.no_browser:
        threading.Thread(
            target=lambda: (time.sleep(0.7), webbrowser.open(url)),
            daemon=True,
        ).start()

    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    return 0


def _redirect_output_if_windowed():
    """.exe แบบไม่มีหน้าต่างดำ (cmd): ไม่มี stdout/stderr -> เขียน log ลงไฟล์แทน (ใช้ดูตอนมีปัญหา)"""
    if sys.stdout is not None and sys.stderr is not None:
        return
    from app.core import paths
    try:
        paths.config_dir().mkdir(parents=True, exist_ok=True)
        log = open(paths.config_dir() / "app.log", "a", encoding="utf-8", buffering=1)
    except OSError:
        log = open(os.devnull, "w")
    sys.stdout = sys.stdout or log
    sys.stderr = sys.stderr or log


def _show_error(msg):
    """แจ้ง error ด้วยกล่องข้อความของ Windows (.exe ไม่มีหน้าต่าง cmd ให้เห็น)"""
    print(msg, file=sys.stderr)
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, msg, "ระบบคำนวณเลื่อนค่าตอบแทน", 0x10)
        except Exception:
            pass


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as ex:
        import traceback
        _redirect_output_if_windowed()
        traceback.print_exc()
        _show_error(f"เปิดโปรแกรมไม่สำเร็จ: {ex}")
        sys.exit(1)
