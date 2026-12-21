# -*- coding: utf-8 -*-
"""อัปเดตโปรแกรมด้วยปุ่มเดียวในหน้าเว็บ — 2 แบบ เลือกให้เองตามวิธีที่เปิดโปรแกรม

1) .exe (ผู้ใช้ทั่วไป): ดู GitHub Releases ล่าสุด -> โหลด salary-raise-system.exe ตัวใหม่
   -> เปลี่ยนชื่อตัวที่รันอยู่เป็น .old (Windows ยอมให้เปลี่ยนชื่อไฟล์ที่กำลังรันได้) -> วางตัวใหม่แทน -> เปิดใหม่
   ไฟล์ .old ถูกลบตอนเปิดรอบถัดไป · ถ้าพังกลางทางจะคืนตัวเดิมกลับ
2) git clone (นักพัฒนา): git pull --ff-only
ข้อมูล (โฟลเดอร์ data ข้าง ๆ โปรแกรม) ไม่ถูกแตะทั้งสองแบบ
หลังอัปเดต restart(): เปิดตัวใหม่ (รอพอร์ตว่าง) แล้วปิดตัวเก่า หน้าเว็บรีโหลดเอง
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import urllib.request
from pathlib import Path

from .paths import app_base_dir

_TIMEOUT = 60
RELEASE_REPO = os.environ.get("SRS_RELEASE_REPO", "Littlei3oy/salary-raise-system")
EXE_ASSET = "salary-raise-system.exe"


def _frozen():
    return bool(getattr(sys, "frozen", False))


def _parse_version(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:3]) or (0,)


def _http_json(url):
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                               "User-Agent": "salary-raise-system-updater"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception as e:
        raise UpdateError(f"ตรวจเวอร์ชันใหม่ไม่ได้ (ไม่มีอินเทอร์เน็ต หรือเข้า GitHub ไม่ได้): {e}")


def _latest_release():
    rel = _http_json(f"https://api.github.com/repos/{RELEASE_REPO}/releases/latest")
    asset = next((a for a in rel.get("assets", []) if a.get("name") == EXE_ASSET), None)
    return {"version": rel.get("tag_name"), "notes": rel.get("body") or "",
            "url": asset and asset.get("browser_download_url"), "size": asset and asset.get("size"),
            # GitHub คำนวณ SHA-256 ของไฟล์แนบให้เอง ("sha256:<hex>") — release เก่าที่ไม่มี ข้ามการตรวจ
            "sha256": ((asset or {}).get("digest") or "").removeprefix("sha256:").lower() or None}


def _change_lines(notes):
    """รายการเปลี่ยนแปลงจาก release notes — ส่วนก่อนเส้น --- เป็นวิธีดาวน์โหลด ไม่ใช่สิ่งที่เปลี่ยน"""
    parts = re.split(r"^-{3,}\s*$", notes or "", maxsplit=1, flags=re.M)
    body = parts[-1]
    lines = [l.strip("-• ").strip() for l in body.splitlines() if l.strip() and not l.startswith("#")]
    return lines[:10]


def cleanup_old_exe():
    """เรียกตอนเปิดโปรแกรม: ลบ .exe ตัวเก่าที่เหลือจากการอัปเดตรอบก่อน (ลบไม่ได้ก็ไม่เป็นไร)"""
    if _frozen():
        try:
            Path(sys.executable + ".old").unlink(missing_ok=True)
        except OSError:
            pass


def _check_exe():
    from app.version import APP_VERSION
    rel = _latest_release()
    newer = bool(rel["url"]) and _parse_version(rel["version"]) > _parse_version(APP_VERSION)
    return {"available": True, "mode": "exe", "update_available": newer,
            "current_version": APP_VERSION, "latest_version": rel["version"],
            "changes": _change_lines(rel["notes"]),
            "local_changes": []}


def _apply_exe():
    from app.version import APP_VERSION
    rel = _latest_release()
    if not rel["url"] or _parse_version(rel["version"]) <= _parse_version(APP_VERSION):
        return {"updated": False, "version": APP_VERSION}
    exe = Path(sys.executable)
    new, old = exe.with_name(exe.name + ".new"), exe.with_name(exe.name + ".old")
    req = urllib.request.Request(rel["url"], headers={"User-Agent": "salary-raise-system-updater"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r, open(new, "wb") as f:
            shutil.copyfileobj(r, f, 1024 * 1024)
    except Exception as e:
        new.unlink(missing_ok=True)
        raise UpdateError(f"โหลดเวอร์ชันใหม่ไม่สำเร็จ (โปรแกรมเดิมยังใช้ได้ตามปกติ): {e}")
    if rel["size"] and new.stat().st_size != rel["size"]:
        new.unlink(missing_ok=True)
        raise UpdateError("ไฟล์ที่โหลดมาไม่ครบ — ลองกดอัปเดตใหม่อีกครั้ง (โปรแกรมเดิมยังใช้ได้ตามปกติ)")
    if rel["sha256"]:
        h = hashlib.sha256()
        with open(new, "rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        if h.hexdigest() != rel["sha256"]:
            new.unlink(missing_ok=True)
            raise UpdateError("ไฟล์ที่โหลดมาไม่ตรงกับที่ GitHub บันทึกไว้ (SHA-256) — ไม่ติดตั้ง "
                              "ลองกดอัปเดตใหม่อีกครั้ง (โปรแกรมเดิมยังใช้ได้ตามปกติ)")
    try:
        old.unlink(missing_ok=True)
        os.replace(exe, old)          # ตัวที่กำลังรัน -> .old
        try:
            os.replace(new, exe)      # ตัวใหม่ -> ชื่อเดิม
        except OSError:
            os.replace(old, exe)      # คืนตัวเดิม
            raise
    except OSError as e:
        new.unlink(missing_ok=True)
        raise UpdateError(f"วางไฟล์ตัวใหม่ไม่ได้ (โปรแกรมเดิมยังใช้ได้ตามปกติ): {e}")
    return {"updated": True, "version": rel["version"]}


class UpdateError(Exception):
    pass


def _git(*args, timeout=_TIMEOUT):
    try:
        r = subprocess.run(["git", *args], cwd=str(app_base_dir()), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                           # ไม่ถามรหัสในหน้าต่าง console ที่มองไม่เห็น (ค้าง) — ให้ Git Credential Manager ขึ้นหน้าต่าง login แทน
                           env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    except FileNotFoundError:
        raise UpdateError("ไม่พบโปรแกรม git ในเครื่อง — ติดตั้งจาก https://git-scm.com")
    except subprocess.TimeoutExpired:
        raise UpdateError("เชื่อมต่อ GitHub ไม่ทันเวลา — ตรวจอินเทอร์เน็ตแล้วลองใหม่")
    if r.returncode != 0:
        raise UpdateError((r.stderr or r.stdout or "git error").strip()[-600:])
    return r.stdout.strip()


def status():
    """โปรแกรมนี้อัปเดตด้วยปุ่มได้ไหม"""
    if _frozen():
        return {"available": True, "mode": "exe"}
    if not (app_base_dir() / ".git").exists():
        return {"available": False, "reason": "โฟลเดอร์นี้ไม่ได้ดาวน์โหลดผ่าน git (เช่น แตกจาก zip หรือเป็น .exe)"}
    if not shutil.which("git"):
        return {"available": False, "reason": "ไม่พบโปรแกรม git ในเครื่อง — ติดตั้งจาก https://git-scm.com"}
    return {"available": True}


def _branch():
    return _git("rev-parse", "--abbrev-ref", "HEAD") or "main"


def _version_of(ref):
    try:
        text = _git("show", f"{ref}:app/version.py")
    except UpdateError:
        return None
    m = re.search(r'APP_VERSION\s*=\s*"([^"]+)"', text)
    return m.group(1) if m else None


def check():
    if _frozen():
        return _check_exe()
    st = status()
    if not st["available"]:
        return {**st, "update_available": False}
    branch = _branch()
    _git("fetch", "--quiet", "origin", branch, timeout=120)
    behind = int(_git("rev-list", "--count", f"HEAD..origin/{branch}") or 0)
    ahead = int(_git("rev-list", "--count", f"origin/{branch}..HEAD") or 0)
    log = _git("log", "--format=%s", "-n", "15", f"HEAD..origin/{branch}") if behind else ""
    dirty = [l[3:] for l in _git("status", "--porcelain", "--untracked-files=no").splitlines() if l.strip()]
    return {
        "available": True,
        "update_available": behind > 0,
        "behind": behind,
        "ahead": ahead,
        "current_version": _version_of("HEAD"),
        "latest_version": _version_of(f"origin/{branch}"),
        "changes": [l for l in log.splitlines() if l.strip()],
        "local_changes": dirty,
    }


def apply():
    if _frozen():
        return _apply_exe()
    st = status()
    if not st["available"]:
        raise UpdateError(st["reason"])
    branch = _branch()
    before = _git("rev-parse", "HEAD")
    req_before = _git("rev-parse", "HEAD:requirements.txt")
    try:
        _git("pull", "--ff-only", "origin", branch, timeout=180)
    except UpdateError as e:
        raise UpdateError("อัปเดตไม่สำเร็จ (อาจมีไฟล์ที่แก้เองในเครื่อง): " + str(e))
    after = _git("rev-parse", "HEAD")
    return {
        "updated": before != after,
        "version": _version_of("HEAD"),
        "requirements_changed": _install_requirements_if_changed(req_before),
    }


def _install_requirements_if_changed(req_before):
    """requirements.txt เปลี่ยน -> ติดตั้ง package ใหม่ใน Python ตัวที่รันอยู่ (.venv) ก่อนเปิดใหม่"""
    if req_before == _git("rev-parse", "HEAD:requirements.txt"):
        return False
    r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", "requirements.txt"],
                       cwd=str(app_base_dir()), capture_output=True, text=True, timeout=600,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0:
        raise UpdateError("อัปเดตโค้ดแล้ว แต่ติดตั้ง package ใหม่ไม่สำเร็จ — ปิดโปรแกรมแล้วเปิดด้วย run.bat ใหม่: "
                          + (r.stderr or "")[-400:])
    return True


def restart(port, host="127.0.0.1", shutdown=None):
    """เปิดตัวใหม่ (--restart-wait รอให้พอร์ตว่างก่อน) แล้วปิดโปรเซสนี้ผ่าน shutdown()
    (uvicorn should_exit — ไม่ใช้ os._exit/signal ตามมาตรฐาน §7.4.1)"""
    args = ["--no-browser", "--restart-wait", "--host", host, "--port", str(port)]
    cmd = [sys.executable, *args] if _frozen() else [sys.executable, str(app_base_dir() / "main.py"), *args]
    # .exe: เปิดหน้าต่าง cmd ใหม่ให้ตัวใหม่ (ตัวเก่าจะปิดหน้าต่างของมันเอง)
    flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0) if os.name == "nt" else 0
    subprocess.Popen(cmd, cwd=str(app_base_dir()), creationflags=flags, close_fds=True,
                     # PYINSTALLER_RESET_ENVIRONMENT: ให้ .exe ตัวใหม่แตกไฟล์ของตัวเอง ไม่ใช้โฟลเดอร์ชั่วคราวของตัวเก่า
                     env={**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8",
                          "PYINSTALLER_RESET_ENVIRONMENT": "1"})
    if shutdown:
        threading.Timer(0.8, shutdown).start()
