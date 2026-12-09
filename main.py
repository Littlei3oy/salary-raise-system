# -*- coding: utf-8 -*-
"""
main.py - entry point ของระบบคำนวณเลื่อนค่าตอบแทนพนักงานราชการ
รันด้วย: python main.py   (หรือ run.bat / salary-raise-system.exe)

วงจรชีวิต (มาตรฐาน local-webapp §1.1, §6, §7):
- หน้าต่าง CMD เป็นหน้าสถานะ: แสดงขั้นตอน + URL + วิธีปิด (ภาษาอังกฤษ ไม่เพี้ยนบน cmd)
- เปิดซ้ำ = เปิดเบราว์เซอร์ไปหาตัวเดิม · ตัวเก่าคนละเวอร์ชันค้าง = สั่งปิดให้ (app/core/instance.py)
- ปิดแท็บสุดท้าย -> รอ 8 วิ (กัน F5) -> ปิดโปรแกรมผ่าน uvicorn should_exit -> exit 0 -> CMD ปิดเอง
"""
import argparse
import os
import sys
import threading
import time
import webbrowser

from app.console import EXIT_ERROR, EXIT_OK, EXIT_PORT_BUSY, Console, wait_before_close
from app.version import APP_VERSION

SHUTDOWN_GRACE_SECONDS = 8   # มาตรฐาน §7.2: ต้อง ≥ 5 วิ — F5/รีโหลดหน้าต้องไม่ทำให้โปรแกรมดับ
STARTUP_GRACE_SECONDS = 10   # เผื่อเบราว์เซอร์เปิดช้าตอนเริ่ม


def _parse(argv):
    p = argparse.ArgumentParser(prog="salary-raise-system")
    p.add_argument("--version", action="version", version=APP_VERSION)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8781)
    p.add_argument("--no-browser", action="store_true")
    p.add_argument("--no-watchdog", action="store_true",
                   help="ไม่ปิดตัวเองเมื่อไม่มีแท็บเปิดอยู่ (ใช้ตอนเทส/CI)")
    p.add_argument("--idle-timeout", type=int, default=7200)
    p.add_argument("--self-test", action="store_true", help="ตรวจไฟล์โปรแกรมครบ แล้วจบ (CI)")
    # เปิดใหม่หลังกดอัปเดต: รอให้โปรเซสเก่าปล่อยพอร์ตก่อน
    p.add_argument("--restart-wait", action="store_true", help=argparse.SUPPRESS)
    return p.parse_args(argv)


def _build_js_in_dev():
    """โหมดพัฒนา: รวม js/src/*.js เป็น app.js ให้อัตโนมัติ (ใน .exe ไม่มี src/ จึงข้าม)"""
    if getattr(sys, "frozen", False):
        return
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools"))
        import build_js
        build_js.build()
    except Exception:   # noqa: BLE001 — ห้ามให้การ build หน้าเว็บทำโปรแกรมเปิดไม่ได้
        pass


def _self_test(con):
    from app.web import create_app
    from app.web.server import STATIC_DIR
    create_app()
    if not (STATIC_DIR / "index.html").is_file():
        return con.error("Salary Raise System could not start.", "Some program files are missing.",
                         "Download and install the program again.", 6)
    con.ok(f"Self-test passed ({APP_VERSION})")
    return EXIT_OK


def main(argv=None) -> int:
    args = _parse(argv)
    con = Console(total_steps=2)
    if args.self_test:
        return _self_test(con)
    con.banner()

    from app.core import instance, paths
    if args.restart_wait:
        for _ in range(50):
            if instance.port_free(args.host, args.port):
                break
            time.sleep(0.2)

    # 1) เปิดซ้ำ / ตัวเก่าค้าง
    con.step("Starting application...")
    action, port = instance.resolve(args.host, args.port, APP_VERSION, say=con.info)
    url = f"http://{args.host}:{port}/"
    if action == "reuse":
        con.ok("Already running - reusing it")
        con.step("Opening browser...")
        if not args.no_browser:
            webbrowser.open(url)
        con.ok("Browser opened" if not args.no_browser else "Skipped (--no-browser)")
        con.line()
        con.line("You can close this window.")
        time.sleep(2)
        return EXIT_OK
    if action == "busy":
        return con.error("Salary Raise System could not start.",
                         f"Other programs are using every port from {port}.",
                         "Restart the computer and open the program again.", EXIT_PORT_BUSY)

    _build_js_in_dev()
    import uvicorn
    from app.core.db import init_db
    from app.core.updater import cleanup_old_exe
    from app.web import create_app

    if paths.configured_data_dir() is not None:
        init_db()   # ยังไม่ได้เลือกที่เก็บ = ยังไม่สร้างไฟล์ใด ๆ รอหน้าตั้งค่าครั้งแรก
    cleanup_old_exe()

    app = create_app()
    app.state.require_setup = True
    app.state.host, app.state.port = args.host, port
    app.state.last_ping = time.monotonic()
    token = instance.new_token()
    app.state.shutdown_token = token

    config = uvicorn.Config(app, host=args.host, port=port, log_level="warning",
                            access_log=False, timeout_graceful_shutdown=5)
    server = uvicorn.Server(config)
    # ปิดตัวเองผ่านกลไกของ uvicorn เท่านั้น (ห้ามยิง signal ใส่ตัวเอง — มาตรฐาน §7.4.1)
    app.state.request_shutdown = lambda: setattr(server, "should_exit", True)

    def _watchdog():
        time.sleep(STARTUP_GRACE_SECONDS)
        idle_since = None
        while not server.should_exit:
            time.sleep(1)
            now = time.monotonic()
            if app.state.sessions.count(now) > 0:
                idle_since = None
            else:
                idle_since = idle_since or now
                if now - idle_since >= SHUTDOWN_GRACE_SECONDS:
                    app.state.request_shutdown()
                    return
            if args.idle_timeout > 0 and now - app.state.last_ping > args.idle_timeout:
                app.state.request_shutdown()
                return

    def _on_ready():
        while not server.started:
            if server.should_exit:
                return
            time.sleep(0.05)
        instance.write_lock(port=port, token=token, version=APP_VERSION)
        con.ok("Server is ready")
        con.step("Opening browser...")
        if args.no_browser:
            con.ok("Skipped (--no-browser)")
        else:
            webbrowser.open(url)
            con.ok("Browser opened")
        con.line()
        con.line(f"Salary Raise System {APP_VERSION}")
        con.line(f"Running at {url}")
        con.line()
        con.line("Keep this window open while you use the application.")
        con.line("Close the browser tab to let the application shut down.")
        if not args.no_watchdog:
            threading.Thread(target=_watchdog, daemon=True).start()

    threading.Thread(target=_on_ready, daemon=True).start()
    try:
        server.run()
    except KeyboardInterrupt:
        pass
    finally:
        instance.release_lock()
    if not server.started:
        return con.error("Salary Raise System could not start.",
                         f"The program could not use port {port}.",
                         "Close other copies of this program, or restart the computer, then try again.",
                         EXIT_PORT_BUSY)
    con.line()
    con.ok("Application stopped.")
    return EXIT_OK


def _log_file():
    """.exe: เก็บ error ไว้ดูภายหลัง (ข้อความหลักแสดงบน CMD แล้ว)"""
    from app.core import paths
    try:
        paths.config_dir().mkdir(parents=True, exist_ok=True)
        return open(paths.config_dir() / "app.log", "a", encoding="utf-8")
    except OSError:
        return None


if __name__ == "__main__":
    try:
        rc = main()
    except SystemExit:
        raise
    except Exception as ex:   # noqa: BLE001 — ข้อผิดพลาดที่ไม่คาดคิด: บอกผู้ใช้ + เก็บรายละเอียดลง log
        import traceback
        log = _log_file()
        if log:
            traceback.print_exc(file=log)
            log.close()
        rc = Console(0).error("Salary Raise System stopped because of an unexpected problem.",
                              f"{type(ex).__name__}: {ex}",
                              "Open the program again. If it keeps happening, send the file app.log in "
                              "%APPDATA%\\SalaryRaiseSystem to the developer.", EXIT_ERROR)
    if rc != EXIT_OK:
        wait_before_close()
    sys.exit(rc)
