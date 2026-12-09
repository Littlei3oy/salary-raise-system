# -*- coding: utf-8 -*-
"""ข้อความบนหน้าต่าง CMD ที่ผู้ใช้เห็น (มาตรฐาน local-webapp §1.1-1.2) — ที่เดียวที่ print ได้

ภาษาอังกฤษล้วน (cmd ของ Windows หลายเครื่องแสดงภาษาไทยเพี้ยน) และใช้คำนำหน้าชุดมาตรฐาน
[N/M] / [OK] / [ERROR] / [WARNING] / [note] / [i]
"""
import sys

APP_NAME = "Salary Raise System"

# exit code ตามมาตรฐาน §12.2
EXIT_OK = 0
EXIT_ERROR = 1
EXIT_PORT_BUSY = 5


def _out(text=""):
    try:
        print(text, flush=True)
    except (OSError, ValueError):   # ไม่มีหน้าต่าง cmd / ถูกปิดไปแล้ว
        pass


class Console:
    def __init__(self, total_steps: int) -> None:
        self._n = 0
        self._total = total_steps

    def banner(self) -> None:
        _out("=" * 44)
        _out(f" {APP_NAME}")
        _out("=" * 44)
        _out()

    def step(self, text: str) -> None:
        self._n += 1
        _out(f"[{self._n}/{self._total}] {text}")

    def ok(self, text: str) -> None:
        _out(f"[OK] {text}")

    def info(self, text: str) -> None:
        _out(f"[i] {text}")

    def line(self, text: str = "") -> None:
        _out(text)

    def error(self, summary: str, reason: str, what_to_do: str, code: int) -> int:
        _out(f"[ERROR] {summary}")
        _out()
        _out("Reason:")
        _out(f"    {reason}")
        _out()
        _out("What to do:")
        _out(f"    {what_to_do}")
        _out()
        _out(f"Error code: {code}")
        return code


def wait_before_close() -> None:
    """.exe: หน้าต่าง cmd ปิดทันทีที่โปรแกรมจบ — ถ้าจบเพราะ error ให้ค้างไว้ให้อ่านก่อน"""
    if getattr(sys, "frozen", False) and sys.stdin is not None:
        try:
            input("\nPress Enter to close this window...")
        except (EOFError, OSError, RuntimeError):
            pass
