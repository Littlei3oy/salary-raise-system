# -*- coding: utf-8 -*-
"""
app/web/server.py
FastAPI application factory: routes + heartbeat (ให้ main.py รู้ว่ายังมี tab เปิดอยู่หรือไม่) + static files
"""
import time as _time

# heartbeat.js ping ทุก 5 วิ — polling หาย 3 รอบ = ถือว่าแท็บนั้นไม่อยู่แล้ว
HEARTBEAT_TTL_SECONDS = 15
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, Response

STATIC_DIR = Path(__file__).resolve().parent / "static"


def create_app() -> FastAPI:
    app = FastAPI(title="ระบบคำนวณเลื่อนค่าตอบแทนพนักงานราชการ")

    # ยังไม่ได้เลือกที่เก็บข้อมูล (เปิดครั้งแรก) -> API ข้อมูลทั้งหมดรอก่อน ให้หน้าเว็บขึ้นหน้าตั้งค่าครั้งแรก
    # (main.py เปิด require_setup — เทสที่สร้าง app เองไม่ติดด่านนี้)
    _SETUP_OPEN = ("/api/storage", "/api/version", "/api/heartbeat", "/api/update", "/api/shutdown")

    @app.middleware("http")
    async def _setup_gate(request, call_next):
        path = request.url.path
        if (getattr(app.state, "require_setup", False) and path.startswith("/api/")
                and not path.startswith(_SETUP_OPEN)):
            from app.core import paths
            if paths.configured_data_dir() is None:
                from fastapi.responses import JSONResponse
                return JSONResponse({"detail": "ยังไม่ได้เลือกที่เก็บข้อมูล", "setup_required": True}, status_code=409)
        return await call_next(request)

    @app.middleware("http")
    async def _touch_activity(request, call_next):
        app.state.last_ping = _time.monotonic()
        response = await call_next(request)
        if request.url.path.startswith("/static") or request.url.path in ("/", "/index.html"):
            response.headers["Cache-Control"] = "no-store"
        return response

    # ---------- แท็บยังเปิดอยู่ไหม (watchdog ใน main.py ใช้ปิดโปรแกรมเมื่อปิดแท็บสุดท้าย) ----------
    from .sessions import SessionRegistry
    app.state.sessions = SessionRegistry(ttl=HEARTBEAT_TTL_SECONDS)
    app.state.request_shutdown = lambda: None   # main.py ผูกกับ uvicorn server.should_exit
    app.state.shutdown_token = None             # main.py ตั้งค่า — None = ไม่รับคำสั่งปิดจากภายนอก

    @app.websocket("/ws/heartbeat")
    async def ws_heartbeat(websocket: WebSocket, sid: str = "default"):
        await websocket.accept()
        app.state.sessions.ws_open(sid)
        app.state.last_ping = _time.monotonic()
        try:
            while True:
                await websocket.receive_text()
                app.state.last_ping = _time.monotonic()
        except WebSocketDisconnect:
            pass
        finally:
            app.state.sessions.ws_close(sid)

    @app.post("/api/heartbeat")  # fallback กรณี WebSocket ถูกบล็อก (proxy/antivirus)
    async def _heartbeat(sid: str = "default"):
        now = _time.monotonic()
        app.state.last_ping = now
        app.state.sessions.touch(sid, now)
        return {"ok": True}

    @app.post("/api/heartbeat/close")  # แท็บถูกปิด (pagehide + sendBeacon) — ไม่ต้องรอหมดเวลา
    async def _heartbeat_close(sid: str = "default"):
        app.state.sessions.close(sid)
        return {"ok": True}

    @app.post("/api/shutdown")
    async def shutdown(request: Request):
        """ให้โปรแกรมที่เปิดใหม่สั่งปิดตัวเก่าที่ค้างอยู่ — ต้องมี token จากไฟล์ instance ของเครื่องนี้"""
        token = app.state.shutdown_token
        if not token or request.headers.get("x-shutdown-token") != token:
            raise HTTPException(403, "forbidden")
        app.state.request_shutdown()
        return {"ok": True}

    # ---------- API routers ----------
    from .routes import departments, employees, evaluations, calculate, settings as settings_route, import_data
    from .routes import storage as storage_route

    app.include_router(departments.router, prefix="/api/departments", tags=["departments"])
    app.include_router(employees.router, prefix="/api/employees", tags=["employees"])
    app.include_router(evaluations.router, prefix="/api/evaluations", tags=["evaluations"])
    app.include_router(calculate.router, prefix="/api", tags=["calculate"])
    app.include_router(settings_route.router, prefix="/api/settings", tags=["settings"])
    app.include_router(import_data.router, prefix="/api/import", tags=["import"])
    app.include_router(storage_route.router, prefix="/api/storage", tags=["storage"])

    # ---------- static UI ----------
    @app.get("/")
    async def index():
        return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-store"})

    @app.get("/api/version")
    async def version():
        from app.version import APP_VERSION
        return {"version": APP_VERSION, "app": "salary-raise-system"}

    # ---------- [v1.47.0] อัปเดตโปรแกรมจาก GitHub ----------
    @app.get("/api/update/check")
    def update_check():
        from app.core import updater
        try:
            return updater.check()
        except updater.UpdateError as e:
            return {"available": True, "update_available": False, "error": str(e)}

    @app.post("/api/update/apply")
    def update_apply():
        from fastapi import HTTPException
        from app.core import updater
        try:
            result = updater.apply()
        except updater.UpdateError as e:
            raise HTTPException(400, str(e))
        if result["updated"]:
            updater.restart(getattr(app.state, "port", 8781), getattr(app.state, "host", "127.0.0.1"),
                            shutdown=app.state.request_shutdown)
        return {**result, "restarting": result["updated"]}

    @app.get("/favicon.ico")
    async def favicon():
        return FileResponse(STATIC_DIR / "favicon.png", media_type="image/png")

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    return app
