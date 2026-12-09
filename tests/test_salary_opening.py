# -*- coding: utf-8 -*-
"""[v1.45.7] เงินเดือนในไฟล์นำเข้าปีใหม่ ไม่ตรงกับ "เงินเดือนหลังเลื่อน" ที่ระบบบันทึกไว้ของปีก่อน

บั๊กเดิม: นำเข้าไฟล์ปีถัดไปที่ค่าตอบแทนต่างจากผลปีก่อน (เช่น HR ปรับเงินระหว่างปี) ระบบเขียนลง base_salary
แต่ตอนคำนวณใช้ salary_after ของปีก่อนเสมอ -> ค่าในไฟล์ถูกเมินเงียบ ๆ ไม่มีเตือน
ตอนนี้: ตรวจก่อนนำเข้า (/api/import/carry-check คืน salary_mismatches) แล้วให้เลือก
"system" (ใช้ผลปีก่อน) หรือ "file" (ใช้ค่าในไฟล์เป็นเงินเดือนตั้งต้นของปีนั้น)
"""
import io
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient
from app.core import db
from app.core.import_template import build_template
from app.web.server import create_app

db.DB_PATH = Path(tempfile.mkdtemp(prefix="salary_opening_test_")) / "t.db"
db.init_db()
client = TestClient(create_app())

PEOPLE = [("นายทดสอบ หนึ่ง", 20000), ("นายทดสอบ สอง", 25000)]


def xlsx(fy, salaries):
    rows = [dict(position_no=i + 1, full_name=n, position_title="นักทดสอบ", dept_name="ก",
                 start_date="1 ต.ค. 2560", salary=salaries[i], score=90) for i, (n, _) in enumerate(PEOPLE)]
    data = build_template(rows, fy)
    return data if isinstance(data, bytes) else data.getvalue()


def form(content, fy):
    pv = client.post("/api/import/preview", files={"file": ("f.xlsx", content)}).json()
    return {"header_row_index": str(pv["header_row_index"]), "column_map": json.dumps(pv["auto_mapped"]),
            "sheet_name": pv["sheet_used"], "fiscal_year": str(fy), "fiscal_year_era": "BE"}


def do_import(content, fy, **extra):
    r = client.post("/api/import/excel", files={"file": ("f.xlsx", content)}, data={**form(content, fy), **extra})
    assert r.status_code == 200 and r.json()["ok"], r.text
    return r.json()


def check(content, fy):
    r = client.post("/api/import/carry-check", files={"file": ("f.xlsx", content)}, data=form(content, fy))
    assert r.status_code == 200, r.text
    return r.json()


def emp(name):
    return db.find_employee_by_name(name)["emp_id"]


# ปี 2569: นำเข้า + บันทึกผล (เลื่อนคนละ 1,000)
do_import(xlsx(2569, [s for _, s in PEOPLE]), 2569)
for name, sal in PEOPLE:
    db.save_salary_adjustment(emp(name), 2569, sal, 1, 90, 5, 1000, sal + 1000)
one, two = emp(PEOPLE[0][0]), emp(PEOPLE[1][0])
assert db.get_salary_before(one, 2570) == 21000

# ไฟล์ปี 2570: คนที่ 1 ตรงกับผลปีก่อน (21,000) คนที่ 2 ถูกปรับเป็น 30,000 (ผลปีก่อน 26,000)
f2570 = xlsx(2570, [21000, 30000])
res = check(f2570, 2570)
assert res["mismatches"] == []  # ยอดสะสม: ไม่มี
sm = res["salary_mismatches"]
assert [(m["full_name"], m["file"], m["system"]) for m in sm] == [(PEOPLE[1][0], 30000, 26000)], sm
print("[OK] ตรวจเจอเงินเดือนไม่ตรง เฉพาะคนที่ไม่ตรง")

# ค่าเริ่มต้น = ใช้ผลปีก่อน + เตือน
out = do_import(f2570, 2570)
assert db.get_salary_before(two, 2570) == 26000
assert any("เงินเดือน" in w and PEOPLE[1][0] in w for w in out["warnings"]), out["warnings"]
print("[OK] ค่าเริ่มต้นใช้ผลปีก่อน และมีคำเตือน")

# เลือกใช้ค่าในไฟล์
do_import(f2570, 2570, salary_policy="file")
assert db.get_salary_before(two, 2570) == 30000
assert db.get_salary_before(one, 2570) == 21000
rows = {r["emp_id"]: r for r in __import__("app.core.service", fromlist=["x"]).load_employee_rows(2570)}
assert rows[two]["salary_before"] == 30000
print("[OK] เลือก 'ใช้ค่าในไฟล์' -> คำนวณจาก 30,000")

# นำเข้าใหม่แบบใช้ผลปีก่อน -> ล้างค่าตั้งต้นจากไฟล์ทิ้ง
do_import(f2570, 2570, salary_policy="system")
assert db.get_salary_before(two, 2570) == 26000
print("[OK] นำเข้าใหม่เลือก 'ใช้ผลปีก่อน' -> กลับไปใช้ 26,000")

# ค่าตั้งต้นจากไฟล์ใช้เฉพาะปีนั้น ปีถัดไปใช้ผลที่บันทึก
do_import(f2570, 2570, salary_policy="file")
db.save_salary_adjustment(two, 2570, 30000, 1, 90, 5, 1500, 31500)
assert db.get_salary_before(two, 2571) == 31500
# ลบปี -> ค่าตั้งต้นของปีนั้นหายไปด้วย
db.delete_fiscal_year(2570)
assert db.get_salary_before(two, 2570) == 26000
print("[OK] ค่าตั้งต้นจากไฟล์ผูกกับปีนั้นปีเดียว และหายไปเมื่อลบปี")

# คนที่ยังไม่มีผลปีก่อน (ใช้ระบบปีแรก) ไม่ถาม ใช้ค่าในไฟล์ตามเดิม
assert check(xlsx(2569, [99999, 25000]), 2569)["salary_mismatches"] == []
print("[OK] ปีแรก (ไม่มีผลปีก่อน) ไม่ถาม")

print("\n✅ ALL TESTS PASSED (SALARY OPENING)")
