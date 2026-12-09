# -*- coding: utf-8 -*-
"""TD-001: แก้/บันทึกผลปีเก่าซ้ำ -> ปีหลังที่บันทึกไว้แล้วต้องถูกตรวจเจอว่า "ใช้เงินเดือน/ยอดสะสมชุดเก่า"
TD-002: /api/save-results ต้องตรวจตัวเลขฝั่ง server ก่อนบันทึก (ไม่เชื่อหน้าเว็บอย่างเดียว)
ข้อมูลในเทสเป็นชื่อสมมติทั้งหมด"""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient
from app.core import db
from app.web.server import create_app

db.DB_PATH = Path(tempfile.mkdtemp(prefix="stale_test_")) / "t.db"
db.init_db()
client = TestClient(create_app())

db.add_department("ฝ่ายทดสอบ")
dept_id = db.list_departments()[0]["dept_id"]
EMPS = [db.add_employee(str(i + 1), f"นายสมมติ {i + 1}", "นักทดสอบ", dept_id, "2015-10-01", None, 20000 + i * 1000)
        for i in range(3)]
for fy in (2569, 2570):
    for i, e in enumerate(EMPS):
        db.add_employee_to_fiscal_year(e, fy)
        db.upsert_evaluation(e, fy, 1, 90 - i * 5, 0)
        db.upsert_evaluation(e, fy, 2, 90 - i * 5, 0)


def calc(fy):
    r = client.post("/api/calculate", json={"fiscal_year": fy, "method": "rank"})
    assert r.status_code == 200, r.text
    return r.json()["results"]


def save(fy, rows):
    return client.post("/api/save-results", json={"fiscal_year": fy, "rows": rows})


def stale(fy=None):
    r = client.get("/api/results/stale" + (f"?fiscal_year={fy}" if fy else ""))
    assert r.status_code == 200, r.text
    return r.json()


# ---------- TD-002: ตรวจตัวเลขก่อนบันทึก ----------
rows = calc(2569)
ok = save(2569, rows)
assert ok.status_code == 200 and ok.json()["saved"] == 3, ok.text
print("[OK] ผลที่คำนวณจาก server บันทึกได้ตามเดิม")

bad = [dict(r) for r in rows]
bad[0]["salary_before"] += 500
r = save(2569, bad)
assert r.status_code == 400 and "เงินเดือนก่อนเลื่อน" in r.text, r.text
print("[OK] เงินเดือนก่อนเลื่อนไม่ตรงกับระบบ -> ไม่บันทึก")

bad = [dict(r) for r in rows]
bad[1]["salary_after"] += 10
r = save(2569, bad)
assert r.status_code == 400 and "หลังเลื่อน" in r.text, r.text
print("[OK] หลังเลื่อน ≠ ก่อน + เพิ่ม -> ไม่บันทึก")

bad = [dict(r) for r in rows]
bad[2]["amount_increase"] = -100
bad[2]["salary_after"] = bad[2]["salary_before"] - 100
r = save(2569, bad)
assert r.status_code == 400 and "ติดลบ" in r.text, r.text
print("[OK] เงินเพิ่มติดลบ -> ไม่บันทึก")

bad = [dict(r) for r in rows] + [dict(rows[0])]
r = save(2569, bad)
assert r.status_code == 400 and "ซ้ำ" in r.text, r.text
print("[OK] คนซ้ำในชุดเดียว -> ไม่บันทึก")

bad = [dict(r) for r in rows]
bad[0]["emp_id"] = 99999
r = save(2569, bad)
assert r.status_code == 400, r.text
print("[OK] คนที่ไม่อยู่ในปีนั้น -> ไม่บันทึก")

bad = [dict(r) for r in rows]
bad[0]["carry_paid"] = 5000
r = save(2569, bad)
assert r.status_code == 400 and "ยอดสะสม" in r.text, r.text
print("[OK] จ่ายยอดสะสมเกินที่มี -> ไม่บันทึก")

# ไม่มีอะไรถูกเขียนจาก request ที่ไม่ผ่าน
sal_after_2569 = {e: db.get_salary_before(e, 2570) for e in EMPS}
assert sal_after_2569 == {r["emp_id"]: r["salary_after"] for r in rows}, sal_after_2569
print("[OK] request ที่ไม่ผ่านไม่ทำให้ข้อมูลที่บันทึกไว้เปลี่ยน")

# ปรับมือ (manual) ยังบันทึกได้ ถ้าตัวเลขสอดคล้องกัน
man = [dict(r) for r in rows]
man[0].update(manual=True, amount_increase=man[0]["amount_increase"] + 100)
man[0]["salary_after"] = man[0]["salary_before"] + man[0]["amount_increase"]
assert save(2569, man).status_code == 200
assert save(2569, rows).status_code == 200  # คืนค่าเดิม
print("[OK] ปรับเงินเองที่ตัวเลขสอดคล้องกัน ยังบันทึกได้")

# ---------- TD-001: แก้ปีเก่าแล้วปีหลังต้องถูกเตือน ----------
rows70 = calc(2570)
assert save(2570, rows70).status_code == 200
assert stale() == {"years": []}, stale()
print("[OK] ยังไม่แก้อะไร -> ไม่มีปีที่ค้าง")

# แก้ผลปี 2569 ของคนแรก (เพิ่ม 100) แล้วบันทึกซ้ำ
edited = [dict(r) for r in rows]
edited[0].update(manual=True, amount_increase=edited[0]["amount_increase"] + 100)
edited[0]["salary_after"] = edited[0]["salary_before"] + edited[0]["amount_increase"]
res = save(2569, edited)
assert res.status_code == 200, res.text
body = res.json()
assert [y["fiscal_year"] for y in body["stale_later_years"]] == [2570], body
assert body["stale_later_years"][0]["count"] == 1, body
print("[OK] บันทึกปี 2569 ซ้ำ -> ตอบกลับว่าปี 2570 ใช้ข้อมูลเก่า 1 คน")

s = stale(2570)
assert len(s["years"]) == 1 and s["years"][0]["people"][0]["full_name"] == "นายสมมติ 1", s
p = s["years"][0]["people"][0]
assert p["saved_salary_before"] == rows70[0]["salary_before"]
assert p["current_salary_before"] == edited[0]["salary_after"], p
print("[OK] /api/results/stale บอกชื่อ + เงินเดือนที่บันทึก vs ปัจจุบัน")

# ผลที่บันทึกไว้ของปีหลังไม่ถูกเปลี่ยนเงียบ ๆ
conn = db.get_conn()
kept = conn.execute("SELECT salary_before FROM salary_adjustment WHERE emp_id=? AND fiscal_year=2570",
                    (EMPS[0],)).fetchone()["salary_before"]
conn.close()
assert kept == rows70[0]["salary_before"]
print("[OK] ไม่แก้ผลปี 2570 ให้เอง (ตัวเลขที่บันทึกแล้วห้ามเปลี่ยนเงียบ ๆ)")

# บันทึกปี 2570 ด้วยข้อมูลชุดเก่า -> ไม่ผ่าน (TD-002 กันไว้)
assert save(2570, rows70).status_code == 400
# คำนวณใหม่แล้วบันทึก -> หายค้าง
assert save(2570, calc(2570)).status_code == 200
assert stale() == {"years": []}, stale()
print("[OK] คำนวณปี 2570 ใหม่แล้วบันทึก -> หายจากรายการค้าง")

# ยอดสะสมเปลี่ยน (ยกมาจากไฟล์ปี 2569) ก็ต้องจับได้
db.set_carry_opening(EMPS[1], 2569, 300)
s = stale()
# ยอดยกมาของปี 2569 เปลี่ยน -> ทั้งผลปี 2569 เองและปี 2570 ใช้ยอดชุดเก่า
assert [y["fiscal_year"] for y in s["years"]] == [2569, 2570], s
assert all(y["people"][0]["full_name"] == "นายสมมติ 2" for y in s["years"]), s
print("[OK] ยอดสะสมยกมาเปลี่ยน -> ปีที่บันทึกไว้ถูกเตือนด้วย")

print("\n✅ ALL TESTS PASSED (STALE + VALIDATE)")
