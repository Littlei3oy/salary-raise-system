# -*- coding: utf-8 -*-
"""[v1.44.0] แม่แบบนำเข้า / ไฟล์ตั้งต้นปีถัดไป ต้องนำกลับเข้าระบบได้ครบทุกคอลัมน์"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import date
from app.core import import_template, importer

# แม่แบบเปล่า: ระบบจับครบ 10 คอลัมน์ และอ่าน 3 แถวตัวอย่างได้
r = importer.parse_import_file(import_template.build_template())
assert len(r["columns_found"]) == 10, r["columns_found"]
assert [x["carry_in"] for x in r["rows"]] == [None, None, 1020.0]
assert not r["skipped_rows"]
print("[OK] แม่แบบเปล่า: จับครบ 10 คอลัมน์ อ่านตัวอย่าง 3 แถว")

# ไฟล์ตั้งต้นปีถัดไป: คะแนนว่างยังนำเข้ารายชื่อได้ (ไปกรอกคะแนนต่อในหน้าเว็บได้)
rows = [{"position_no": "7", "full_name": "ทดสอบ หนึ่ง", "position_title": "x", "job_group_label": "บริการ",
         "dept_name": "ก", "start_date": "2016-10-01", "end_date": None, "salary": 21000, "score": None,
         "carry_in": 650.0}]
data = import_template.build_template(rows, fiscal_year=2571)
r = importer.parse_import_file(data)
assert r["sheet_used"] == "ข้อมูล 2571"
assert not r["skipped_rows"] and r["rows"][0]["score"] is None
print("[OK] ไฟล์ตั้งต้นปีถัดไป: คะแนนว่างยังนำเข้ารายชื่อได้")
from openpyxl import load_workbook
import io
wb = load_workbook(io.BytesIO(data)); wb.active.cell(2, 9).value = 90
buf = io.BytesIO(); wb.save(buf)
x = importer.parse_import_file(buf.getvalue())["rows"][0]
assert (x["salary"], x["carry_in"], x["start_date"], x["job_group"]) == (21000.0, 650.0, date(2016, 10, 1), "บริการ"), x
print("[OK] ไฟล์ตั้งต้นปีถัดไป: กรอกคะแนนแล้วอ่านเงินเดือน/ยอดสะสม/วันบรรจุ/กลุ่มงานกลับได้ตรง")
print("\n✅ ALL TESTS PASSED (IMPORT TEMPLATE)")
