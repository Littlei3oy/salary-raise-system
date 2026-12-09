# -*- coding: utf-8 -*-
"""รวมไฟล์ app/web/static/js/src/*.js (เรียงตามชื่อ) เป็น app/web/static/js/app.js

[v1.41.0] app.js เดิมเป็นไฟล์เดียว ~2,800 บรรทัด แก้ยาก ตอนนี้แยกเป็นไฟล์ตามแท็บใน src/
ทุกไฟล์อยู่ใน closure เดียวกัน (00_header เปิด, 99_footer ปิด) จึงเรียกฟังก์ชันข้ามไฟล์ได้เหมือนเดิม

  ** แก้โค้ดหน้าเว็บที่ src/ เท่านั้น อย่าแก้ app.js ตรง ๆ ** (จะถูกเขียนทับ)

ไม่ต้องรันเองก็ได้: main.py เรียก build() ให้ทุกครั้งที่เปิดโปรแกรมในโหมดพัฒนา
รันเอง: python tools/build_js.py   |   ตรวจว่า app.js ตรงกับ src: python tools/build_js.py --check
"""
import sys
from pathlib import Path

JS_DIR = Path(__file__).resolve().parent.parent / "app" / "web" / "static" / "js"
SRC_DIR = JS_DIR / "src"
OUT = JS_DIR / "app.js"
BANNER = "// ไฟล์นี้สร้างอัตโนมัติจาก js/src/*.js โดย tools/build_js.py — อย่าแก้ตรงนี้ ให้แก้ใน src/\n"


def bundle() -> str:
    parts = sorted(SRC_DIR.glob("*.js"))
    if not parts:
        raise FileNotFoundError(f"ไม่พบไฟล์ใน {SRC_DIR}")
    return BANNER + "".join(p.read_text(encoding="utf-8") for p in parts)


def build() -> bool:
    """สร้าง app.js ใหม่ถ้าต่างจากเดิม คืน True ถ้ามีการเขียนไฟล์ (ไม่มี src/ เช่นใน .exe -> ไม่ทำอะไร)"""
    if not SRC_DIR.is_dir():
        return False
    text = bundle()
    if OUT.exists() and OUT.read_text(encoding="utf-8") == text:
        return False
    OUT.write_text(text, encoding="utf-8", newline="\n")
    return True


if __name__ == "__main__":
    if "--check" in sys.argv:
        ok = OUT.read_text(encoding="utf-8") == bundle()
        print("app.js ตรงกับ src/" if ok else "app.js ไม่ตรงกับ src/ — รัน python tools/build_js.py")
        sys.exit(0 if ok else 1)
    print("สร้าง app.js ใหม่แล้ว" if build() else "app.js เป็นปัจจุบันอยู่แล้ว")
