# -*- coding: utf-8 -*-
"""ทดสอบ normalize_position_numbers() และ detect_year_from_sheet_name()

หมายเหตุ [v1.37.55]: เดิมไฟล์นี้เขียนแบบ pytest-style (def test_...) แต่โปรเจกต์นี้ไม่ได้ใช้ pytest
เลย (ไม่มีใน requirements.txt, ไม่มีคำสั่ง pytest ใน README) รันด้วย `python3 test_position_numbering.py`
ตรงๆ แบบเดียวกับไฟล์เทสอื่นในโปรเจกต์ (test_e2e.py, test_custom_topup.py) ฟังก์ชัน def test_* เดิม
จึงไม่เคยถูกเรียกจริงเลย (แค่ define เฉยๆ) รันแล้วดูเหมือนผ่านเพราะไม่มี error แต่จริง ๆ ไม่ได้ทดสอบ
อะไรเลย 2 เคสนั้น — แก้ให้เรียกฟังก์ชันจริงและ print ผลยืนยันเหมือนไฟล์เทสอื่น ๆ ในโปรเจกต์
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.core.importer import normalize_position_numbers, detect_year_from_sheet_name

FAILS = []


def check(cond, msg):
    if not cond:
        FAILS.append(msg)
        print("[FAIL]", msg)
    else:
        print("[OK]", msg)


def test_duplicate_7_gets_next_number():
    rows = [{"position_no": "7"}, {"position_no": "7"}, {"position_no": "8"}, {"position_no": "9"}]
    normalize_position_numbers(rows)
    check([r["position_no"] for r in rows] == ["7", "8", "9", "10"],
          "เลขซ้ำ (7,7,8,9) -> ตัวที่ 2 ได้เลขถัดไปที่ว่าง (7,8,9,10)")


def test_blank_numbers_get_next_available():
    rows = [{"position_no": "3"}, {"position_no": ""}, {"position_no": "3"}]
    normalize_position_numbers(rows)
    check([r["position_no"] for r in rows] == ["3", "4", "5"],
          "เลขว่าง/เลขซ้ำปนกัน (3,'',3) -> เติมเลขถัดไปที่ว่างให้ครบ (3,4,5)")


test_duplicate_7_gets_next_number()
test_blank_numbers_get_next_available()

# ---------- ตรวจการอ่านปีจากชื่อชีท และการแยก พ.ศ./ค.ศ. ----------
check(detect_year_from_sheet_name('ข้อมูล (ใหม่) 2566')['fiscal_year_be'] == 2566,
      "อ่านปี พ.ศ. จากชื่อชีท 'ข้อมูล (ใหม่) 2566' ได้ 2566")
check(detect_year_from_sheet_name('ข้อมูล ค.ศ. 2023')['fiscal_year_be'] == 2566,
      "แปลง ค.ศ. 2023 ในชื่อชีทเป็น พ.ศ. 2566 ถูกต้อง")
check(detect_year_from_sheet_name('Sheet1')['fiscal_year_be'] is None,
      "ชื่อชีทที่ไม่มีปี ('Sheet1') -> คืน fiscal_year_be เป็น None")

print()
if FAILS:
    print(f"❌ {len(FAILS)} CHECK(S) FAILED")
    raise SystemExit(1)
print("✅ ALL TESTS PASSED (POSITION NUMBERING + SHEET NAME YEAR DETECTION)")
