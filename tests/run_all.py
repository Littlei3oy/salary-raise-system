# -*- coding: utf-8 -*-
"""[v1.41.0] รันเทสฝั่ง Python ทุกไฟล์ในคำสั่งเดียว: python tests/run_all.py
(ไฟล์เทสส่วนใหญ่เป็นสคริปต์ที่รันตรง ๆ ไม่ใช่ฟังก์ชัน pytest — pytest จึงเก็บได้แค่บางส่วน)"""
import subprocess, sys
from pathlib import Path

here = Path(__file__).resolve().parent
failed = []
for f in sorted(here.glob("test_*.py")):
    print(f"\n===== {f.name} =====", flush=True)
    r = subprocess.run([sys.executable, str(f)], cwd=here.parent)
    if r.returncode:
        failed.append(f.name)
print("\n" + ("✅ ผ่านทุกไฟล์" if not failed else "❌ ไม่ผ่าน: " + ", ".join(failed)))
sys.exit(1 if failed else 0)
