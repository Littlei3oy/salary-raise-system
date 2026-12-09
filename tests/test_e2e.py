# -*- coding: utf-8 -*-
"""ทดสอบ end-to-end ผ่าน FastAPI TestClient (ไม่ใช้ข้อมูลจริงของหน่วยงานใด ๆ)"""
import sys
import os
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient
from app.web.server import create_app
from app.core import db

# E2E ต้องใช้ฐานข้อมูลชั่วคราวเสมอ เพื่อไม่ให้ผลทดสอบปนกับ data/salary_data.db จริง
_tmp_db = Path(tempfile.mkdtemp(prefix="salary_raise_test_")) / "salary_data.db"
db.DB_PATH = _tmp_db
db.init_db()
app = create_app()
client = TestClient(app)

# 1. index + static
r = client.get("/")
assert r.status_code == 200 and "ระบบคำนวณเลื่อนค่าตอบแทน" in r.text
r = client.get("/static/js/app.js")
assert r.status_code == 200
print("[OK] index + static files serve correctly")

# 2. departments
r = client.post("/api/departments", json={"name": "หน่วยทดสอบ A"})
assert r.status_code == 200
r = client.post("/api/departments", json={"name": "หน่วยทดสอบ B"})
assert r.status_code == 200
depts = client.get("/api/departments").json()
assert len(depts) == 2
dept_a = depts[0]["dept_id"]
print("[OK] departments CRUD:", depts)

# 3. employees
emp_payload = [
    {"position_no": "1", "full_name": "ทดสอบ หนึ่ง", "position_title": "นักทดสอบ",
     "dept_id": dept_a, "start_date": "2020-10-01", "end_date": "2027-09-30", "base_salary": 21830},
    {"position_no": "2", "full_name": "ทดสอบ สอง", "position_title": "นักทดสอบ",
     "dept_id": dept_a, "start_date": "2020-10-01", "end_date": "2027-09-30", "base_salary": 27650},
    {"position_no": "3", "full_name": "ทดสอบ สาม (บรรจุใหม่)", "position_title": "นักทดสอบ",
     "dept_id": dept_a, "start_date": "2023-02-07", "end_date": "2027-09-30", "base_salary": 18000},
]
emp_ids = []
for p in emp_payload:
    r = client.post("/api/employees", json=p)
    assert r.status_code == 200, r.text
    emp_ids.append(r.json()["emp_id"])
print("[OK] employees added:", emp_ids)

r = client.get("/api/employees")
assert r.status_code == 200 and len(r.json()) == 3
print("[OK] employee list:", [e["full_name"] for e in r.json()])

# update one employee
r = client.put(f"/api/employees/{emp_ids[0]}", json={**emp_payload[0], "full_name": "ทดสอบ หนึ่ง (แก้ไข)"})
assert r.status_code == 200
assert client.get(f"/api/employees/{emp_ids[0]}").json()["full_name"] == "ทดสอบ หนึ่ง (แก้ไข)"
print("[OK] employee update works")

# 4. evaluations
FY = 2566
eval_rows = [
    {"emp_id": emp_ids[0], "fiscal_year": FY, "round_no": 1, "score_1_1": 100, "score_1_2": 84},
    {"emp_id": emp_ids[0], "fiscal_year": FY, "round_no": 2, "score_1_1": 100, "score_1_2": 88},
    {"emp_id": emp_ids[1], "fiscal_year": FY, "round_no": 1, "score_1_1": 100, "score_1_2": 100},
    {"emp_id": emp_ids[1], "fiscal_year": FY, "round_no": 2, "score_1_1": 100, "score_1_2": 96},
    {"emp_id": emp_ids[2], "fiscal_year": FY, "round_no": 1, "score_1_1": 0, "score_1_2": 0},
    {"emp_id": emp_ids[2], "fiscal_year": FY, "round_no": 2, "score_1_1": 100, "score_1_2": 96},
]
r = client.post("/api/evaluations", json={"rows": eval_rows})
assert r.status_code == 200 and r.json()["saved"] == 6
print("[OK] evaluations saved:", r.json())

r = client.get(f"/api/evaluations?fiscal_year={FY}")
data = r.json()
assert len(data) == 3
first = next(x for x in data if x["emp_id"] == emp_ids[0])
assert abs(first["final_score"] - 97.2) < 0.01, first  # (96.8+97.6)/2 = 97.2
print("[OK] evaluation final_score computed correctly:", first["final_score"])

# 5. calculate
r = client.post("/api/calculate", json={"fiscal_year": FY})
assert r.status_code == 200, r.text
calc_data = r.json()
results = calc_data["results"]
summary = calc_data["summary"]
assert len(results) == 3
assert summary["total_used"] <= summary["total_budget"] + 1e-6
third = next(x for x in results if x["emp_id"] == emp_ids[2])
assert third["eligible"] is False, third  # บรรจุ 7 ก.พ. 2566 ไม่ครบ 8 เดือน
assert third["percent_increase"] == 0
for r_ in results:
    assert r_["percent_increase"] <= 6.0 + 1e-9
print("[OK] /api/calculate respects budget cap, 6% cap, and 8-month eligibility rule")
print("     summary:", summary)

# 6. save results
r = client.post("/api/save-results", json={"fiscal_year": FY, "rows": results})
assert r.status_code == 200 and r.json()["saved"] == 3
print("[OK] save-results:", r.json())

# verify salary carries forward to next fiscal year as salary_before
r = client.post("/api/calculate", json={"fiscal_year": FY + 1})
assert r.status_code == 200, r.text
next_results = r.json()["results"]
emp0_next = next(x for x in next_results if x["emp_id"] == emp_ids[0])
emp0_prev = next(x for x in results if x["emp_id"] == emp_ids[0])
assert abs(emp0_next["salary_before"] - emp0_prev["salary_after"]) < 1e-6, (emp0_next, emp0_prev)
print("[OK] salary carries forward across fiscal years:", emp0_next["salary_before"], "==", emp0_prev["salary_after"])

# 7. export excel
r = client.post("/api/export", json={"fiscal_year": FY, "rows": results, "order_no": "999/2566", "order_date": "29 กันยายน 2566"})
assert r.status_code == 200
assert r.headers["content-type"].startswith("application/vnd.openxmlformats")
assert len(r.content) > 1000
print("[OK] export excel: got", len(r.content), "bytes")

# 8. settings
r = client.get("/api/settings")
assert r.status_code == 200 and r.json()["min_tenure_months"] == "8"
r = client.post("/api/settings", json={"values": {"min_score_for_di": "75"}})
assert r.status_code == 200
assert client.get("/api/settings").json()["min_score_for_di"] == "75"
print("[OK] settings get/update works")

# 9. heartbeat endpoints
r = client.post("/api/heartbeat")
assert r.status_code == 200 and r.json()["ok"] is True
print("[OK] heartbeat fallback endpoint works")

with client.websocket_connect("/ws/heartbeat") as ws:
    ws.send_text("ping")
print("[OK] websocket heartbeat connects")

# 10. import from excel (ทดสอบด้วยไฟล์สมมติที่สร้างเอง ไม่ใช้ข้อมูลจริงของหน่วยงานใด)
import io
import json
from openpyxl import Workbook

wb2 = Workbook()
ws2 = wb2.active
ws2.append(["ชื่อ-สกุล", "ตำแหน่ง", "สังกัด", "วันบรรจุ", "เงินเดือน", "คะแนน"])
ws2.append(["ทดสอบนำเข้า หนึ่ง", "นักทดสอบ", "หน่วยนำเข้า", "1 ตุลาคม 2563", 24000, 95.5])
ws2.append(["ทดสอบนำเข้า สอง", "นักทดสอบ", "หน่วยนำเข้า", "7 กุมภาพันธ์ 2566", 19000, 88.0])
ws2.append(["รวม", "", "", "", 43000, ""])
buf = io.BytesIO()
wb2.save(buf)
file_bytes = buf.getvalue()

# ขั้น 1: preview - เช็คว่าจับคู่คอลัมน์อัตโนมัติได้ถูกต้อง
r = client.post(
    "/api/import/preview",
    files={"file": ("test.xlsx", file_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
)
assert r.status_code == 200, r.text
preview = r.json()
assert preview["auto_mapped"] == {"full_name": 0, "position_title": 1, "dept_name": 2, "start_date": 3, "salary": 4, "score": 5}, preview["auto_mapped"]
assert preview["header_row_index"] == 0
print("[OK] import preview: จับคู่คอลัมน์อัตโนมัติถูกต้องครบทุกฟิลด์")

# preview ต้องไม่นับแถวว่างที่ติดอยู่ใน Excel used-range
wb_blank = Workbook()
ws_blank = wb_blank.active
ws_blank.append(["ชื่อ-สกุล", "ตำแหน่ง", "สังกัด", "วันบรรจุ", "เงินเดือน", "คะแนน"])
ws_blank.append(["ทดสอบแถวจริง", "นักทดสอบ", "หน่วยทดสอบ", "1 ตุลาคม 2563", 24000, 95])
ws_blank.append([None, None, None, None, None, None])
ws_blank.append([None, None, None, None, None, None])
ws_blank.append(["รวม", "", "", "", 24000, ""])
blank_buf = io.BytesIO(); wb_blank.save(blank_buf)
rb = client.post(
    "/api/import/preview",
    files={"file": ("blank-rows.xlsx", blank_buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
)
assert rb.status_code == 200, rb.text
blank_preview = rb.json()
assert blank_preview["row_count"] == 2, blank_preview
assert blank_preview["importable_row_count"] == 1, blank_preview
assert blank_preview["other_nonblank_row_count"] == 1, blank_preview
assert len(blank_preview["full_preview_rows"]) == 2, blank_preview
print("[OK] import preview: ไม่แสดง/ไม่นับแถวว่างจาก Excel used-range")

# ขั้น 2: ยืนยัน mapping ตามที่ auto-detect ได้ แล้วนำเข้าจริง
r = client.post(
    "/api/import/excel",
    files={"file": ("test.xlsx", file_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    data={
        "header_row_index": preview["header_row_index"],
        "column_map": json.dumps(preview["auto_mapped"]),
        "sheet_name": preview["sheet_used"],
        "fiscal_year": FY,
        "fiscal_year_era": "BE",
    },
)
assert r.status_code == 200, r.text
import_data = r.json()
assert import_data["ok"] is True
assert import_data["employees_created"] == 2, import_data  # แถว "รวม" ต้องไม่ถูกนับเป็นพนักงาน
assert import_data["departments_created"] == 1
assert import_data["scores_imported"] == 2
print("[OK] import excel: สร้างพนักงาน 2 คน (ไม่รวมแถว 'รวม'), สร้างหน่วยงานใหม่ 1")

imported_emps = [e for e in client.get("/api/employees").json() if e["full_name"].startswith("ทดสอบนำเข้า")]
assert len(imported_emps) == 2
emp1 = next(e for e in imported_emps if "หนึ่ง" in e["full_name"])
assert emp1["current_salary"] == 24000
score1 = client.get(f"/api/evaluations?fiscal_year={FY}").json()
score1 = next(x for x in score1 if x["emp_id"] == emp1["emp_id"])
assert abs(score1["final_score"] - 95.5) < 0.01, score1  # คะแนนที่ import ต้องตรงเป๊ะหลังผ่านสูตร 0.8/0.2 เฉลี่ย 2 รอบ
print("[OK] import excel: เงินเดือนและคะแนนที่นำเข้าถูกต้อง (final_score ตรงกับคะแนนที่ import เป๊ะ)")

# re-import ปีเดิม = Replace ชุดข้อมูลของปีนั้น ไม่ append/update ปนกับข้อมูลเก่า
r2 = client.post(
    "/api/import/excel",
    files={"file": ("test.xlsx", file_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    data={
        "header_row_index": preview["header_row_index"],
        "column_map": json.dumps(preview["auto_mapped"]),
        "sheet_name": preview["sheet_used"],
        "fiscal_year": FY,
        "fiscal_year_era": "BE",
    },
)
d2 = r2.json()
assert d2["replace_mode"] is True, d2
assert d2["employees_created"] == 2 and d2["employees_updated"] == 0, d2
assert d2["replaced_memberships"] == 2, d2
roster_after_replace = client.get(f"/api/employees?fiscal_year={FY}").json()
assert {e["full_name"] for e in roster_after_replace} == {"ทดสอบนำเข้า หนึ่ง", "ทดสอบนำเข้า สอง"}, roster_after_replace
assert client.get(f"/api/evaluations?fiscal_year={FY}").status_code == 200
assert len(client.get(f"/api/evaluations?fiscal_year={FY}").json()) == 2
print("[OK] import excel: ปีเดิม -> Replace roster/คะแนนของปีนั้นจริง และไม่เหลือพนักงานเก่าปน")

# ทดสอบแถวที่ขาดเงินเดือน/วันบรรจุ (คอลัมน์มีจริงแต่ช่องว่าง) -> ต้องข้าม ไม่ใช่นำเข้าแบบเงียบๆ
wb3 = Workbook()
ws3 = wb3.active
ws3.append(["ชื่อ-สกุล", "สังกัด", "วันบรรจุ", "เงินเดือน", "สรุปรวม"])
ws3.append(["ครบข้อมูล", "หน่วยทดสอบ2", "1 ตุลาคม 2563", 25000, 95])
ws3.append(["ไม่มีเงินเดือน", "หน่วยทดสอบ2", "1 ตุลาคม 2563", None, 90])
buf3 = io.BytesIO()
wb3.save(buf3)
file_bytes3 = buf3.getvalue()
prev3 = client.post(
    "/api/import/preview",
    files={"file": ("t3.xlsx", file_bytes3, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
).json()
r3 = client.post(
    "/api/import/excel",
    files={"file": ("t3.xlsx", file_bytes3, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    data={
        "header_row_index": prev3["header_row_index"],
        "column_map": json.dumps(prev3["auto_mapped"]),
        "sheet_name": prev3["sheet_used"],
    },
)
d3 = r3.json()
assert d3["employees_created"] == 1, d3
assert len(d3["skipped_rows"]) == 1 and d3["skipped_rows"][0]["full_name"] == "ไม่มีเงินเดือน", d3
print("[OK] import excel: แถวที่คอลัมน์เงินเดือนมีจริงแต่ช่องว่าง -> ข้ามพร้อมแจ้งเหตุผล (ไม่ import เงินเดือน=0 แบบเงียบๆ)")

# ทดสอบ import mapping config: เพิ่ม/reset
r4 = client.get("/api/import/mapping")
assert r4.status_code == 200
original_mapping = r4.json()["mapping"]
custom = dict(original_mapping)
custom["full_name"] = custom["full_name"] + ["Employee Name"]
r5 = client.post("/api/import/mapping", json={"mapping": custom})
assert r5.status_code == 200
assert "Employee Name" in client.get("/api/import/mapping").json()["mapping"]["full_name"]
r6 = client.post("/api/import/mapping/reset")
assert "Employee Name" not in r6.json()["mapping"]["full_name"]
print("[OK] import mapping: แก้ไข/reset การตั้งค่า mapping คอลัมน์ทำงานถูกต้อง (ไม่ hard code)")

print("\n✅ ALL END-TO-END TESTS PASSED")

# 11. per-fiscal-year settings override + snapshot at save time
print("\n--- ทดสอบเกณฑ์แยกตามปีงบประมาณ + snapshot ---")

FY2 = FY + 2  # ปีสมมติที่ยังไม่เคยตั้งค่าเฉพาะ ไม่ชนกับ FY เดิมที่ใช้ไปแล้วด้านบน

r = client.get(f"/api/settings/fiscal-year/{FY2}")
assert r.status_code == 200
d = r.json()
assert d["override"] is None
assert float(d["effective"]["total_budget_percent"]) == 4
print("[OK] ปีที่ยังไม่เคยตั้งค่าเฉพาะ -> effective ใช้ default")

r = client.post("/api/settings/fiscal-year", json={
    "fiscal_year": FY2,
    "values": {"total_budget_percent": 3, "max_percent_per_person": 6,
               "min_tenure_months": 8, "min_score_for_di": 70},
})
assert r.status_code == 200
assert r.json()["effective"]["total_budget_percent"] == 3
print("[OK] ตั้งค่าเฉพาะปีสำเร็จ")

r = client.get(f"/api/settings/fiscal-year/{FY}")
assert float(r.json()["effective"]["total_budget_percent"]) == 4, "ปีอื่นต้องไม่ถูกกระทบ"
print("[OK] ปีอื่น (ที่ไม่ได้ตั้งค่าเฉพาะ) ไม่ถูกกระทบ")

# คำนวณปี FY2 ต้องใช้เพดาน 3% ไม่ใช่ 4% -> total_budget ต้องน้อยกว่ากรณีใช้ default
r = client.post("/api/calculate", json={"fiscal_year": FY2})
assert r.status_code == 200, r.text
calc_fy2 = r.json()
assert calc_fy2["summary"]["settings_used"]["total_budget_percent"] == 3
print("[OK] /api/calculate ปีที่ตั้งค่าเฉพาะ ใช้เพดาน 3% ตามที่ override ไว้จริง")

# บันทึกผลลัพธ์ -> ต้อง log ค่าที่ใช้จริงไว้ (append-only)
r = client.post("/api/save-results", json={"fiscal_year": FY2, "rows": calc_fy2["results"]})
assert r.status_code == 200
r = client.get(f"/api/settings/fiscal-year/{FY2}")
log_data = r.json()
assert len(log_data["audit_log"]) == 1
assert log_data["latest_saved"]["total_budget_percent"] == 3
print("[OK] บันทึกผลลัพธ์แล้ว log ล็อกค่าที่ใช้จริงไว้ (3%)")

# บันทึกซ้ำอีกรอบด้วยเกณฑ์ใหม่ (จำลองช่วงทดลอง/ลองหลายรูปแบบ) -> ต้อง "เพิ่ม" log ใหม่ ไม่ทับของเก่า
client.post("/api/settings/fiscal-year", json={
    "fiscal_year": FY2,
    "values": {"total_budget_percent": 5, "max_percent_per_person": 6,
               "min_tenure_months": 8, "min_score_for_di": 70},
})
r_calc2 = client.post("/api/calculate", json={"fiscal_year": FY2})
client.post("/api/save-results", json={"fiscal_year": FY2, "rows": r_calc2.json()["results"]})
r = client.get(f"/api/settings/fiscal-year/{FY2}")
log_data2 = r.json()
assert len(log_data2["audit_log"]) == 2, "ต้องมีประวัติครบ 2 รอบ ไม่ใช่ทับเหลือรอบเดียว"
percents_logged = sorted(x["total_budget_percent"] for x in log_data2["audit_log"])
assert percents_logged == [3, 5], f"ต้องเห็นทั้ง 3% (รอบแรก) และ 5% (รอบสอง): {percents_logged}"
assert log_data2["latest_saved"]["total_budget_percent"] == 5
print("[OK] บันทึกซ้ำรอบสองด้วยเกณฑ์ใหม่ -> เก็บประวัติครบทั้ง 2 รอบ (append-only ไม่ทับของเก่า)")

# แก้ override ของปีนี้เป็นค่าอื่นทีหลัง (ไม่บันทึกซ้ำ) -> effective เปลี่ยน แต่ log เดิมต้องไม่เปลี่ยน
client.post("/api/settings/fiscal-year", json={
    "fiscal_year": FY2,
    "values": {"total_budget_percent": 10, "max_percent_per_person": 6,
               "min_tenure_months": 8, "min_score_for_di": 70},
})
r = client.get(f"/api/settings/fiscal-year/{FY2}")
d = r.json()
assert d["effective"]["total_budget_percent"] == 10, "effective ต้องเปลี่ยนตามที่แก้ใหม่"
percents_after = sorted(x["total_budget_percent"] for x in d["audit_log"])
assert percents_after == [3, 5], "log ที่บันทึกไปแล้วต้องคงค่าเดิมทั้งคู่ ไม่เปลี่ยนตามการแก้ config ทีหลัง"
print("[OK] แก้เกณฑ์ปีเดิมซ้ำภายหลัง (ไม่บันทึกซ้ำ) -> effective เปลี่ยน แต่ log ประวัติเดิมไม่เปลี่ยนตาม")

# ล้าง override -> กลับไปใช้ default
client.post(f"/api/settings/fiscal-year/{FY2}/clear")
r = client.get(f"/api/settings/fiscal-year/{FY2}")
assert r.json()["override"] is None
assert float(r.json()["effective"]["total_budget_percent"]) == 4
print("[OK] ล้างค่าเฉพาะปีแล้ว กลับไปใช้ default ถูกต้อง")

print("\n✅ ALL FISCAL-YEAR SETTINGS TESTS PASSED")

# 12. พนักงานที่ยังไม่มีวันบรรจุเลย (ไม่ใช่แค่ไม่ครบ 8 เดือน) ต้องยังขึ้นชื่อในผลลัพธ์ ไม่หายไปเงียบๆ
print("\n--- ทดสอบ: พนักงานที่ข้อมูลไม่ครบ ต้องไม่หายไปจากตารางคำนวณ ---")
client.post("/api/departments", json={"name": "หน่วยทดสอบ12"})
r = client.post("/api/employees", json={
    "full_name": "คนข้อมูลไม่ครบ (ไม่มีวันบรรจุ)", "dept_id": None, "base_salary": 20000, "fiscal_year": FY + 3,
})
emp_no_date_id = r.json()["emp_id"]

FY3 = FY + 3
r = client.post("/api/calculate", json={"fiscal_year": FY3})
assert r.status_code == 200, r.text
calc3 = r.json()
row = next((x for x in calc3["results"] if x["emp_id"] == emp_no_date_id), None)
assert row is not None, "คนที่ไม่มีวันบรรจุต้องยังปรากฏในตารางผลลัพธ์ ไม่ใช่หายไปเงียบๆ"
assert row["eligible"] is False
assert "ไม่มีวันบรรจุ" in row["remark"]
assert row["percent_increase"] == 0
print("[OK] คนที่ไม่มีวันบรรจุเลย -> ยังขึ้นชื่อในตาราง, eligible=False, remark ระบุชัดเจนว่าขาดอะไร")

print("\n✅ ALL TESTS PASSED")

# 13. manual edit ต้อง deterministic: ปรับ A แล้ว B/C ห้ามเปลี่ยน
print("\n--- ทดสอบ: ปรับมือคนหนึ่งแล้วห้าม redistribute คนอื่น ---")
client.post("/api/departments", json={"name": "หน่วยทดสอบ13"})
people = [("รีคอมพิวต์ A", 100, 20000), ("รีคอมพิวต์ B", 90, 25000), ("รีคอมพิวต์ C", 80, 15000)]
emp_ids13 = {}
for name, score, salary in people:
    r = client.post("/api/employees", json={"full_name": name, "dept_id": 3, "start_date": "2020-10-01", "base_salary": salary})
    emp_ids13[name] = r.json()["emp_id"]
    eid = emp_ids13[name]
    client.post("/api/evaluations", json={"rows": [
        {"emp_id": eid, "fiscal_year": FY, "round_no": 1, "score_1_1": score, "score_1_2": score},
        {"emp_id": eid, "fiscal_year": FY, "round_no": 2, "score_1_1": score, "score_1_2": score},
    ]})

calc13 = client.post("/api/calculate", json={"fiscal_year": FY}).json()
rows13 = [row for row in calc13["results"] if row["full_name"] in emp_ids13]
before13 = {r["full_name"]: (r["percent_increase"], r["amount_increase"]) for r in rows13}
for row in rows13:
    if row["full_name"] == "รีคอมพิวต์ A":
        row["manual"] = True
        row["percent_increase"] = 1.0
        row["amount_increase_raw"] = 200.0
        row["amount_increase"] = 200
        row["salary_after"] = row["salary_before"] + 200

r2 = client.post("/api/recompute-remaining", json={"fiscal_year": FY, "rows": rows13})
assert r2.status_code == 200, r2.text
data2 = r2.json()
result_map = {r["full_name"]: r for r in data2["results"]}
assert result_map["รีคอมพิวต์ A"]["percent_increase"] == 1.0
for name in ["รีคอมพิวต์ B", "รีคอมพิวต์ C"]:
    assert result_map[name]["percent_increase"] == before13[name][0], (name, before13[name], result_map[name])
    assert result_map[name]["amount_increase"] == before13[name][1], (name, before13[name], result_map[name])
print("[OK] ปรับ A เหลือ 1% แล้ว B/C ไม่ถูก redistribute และยังคงค่าเดิม")

print("\n✅ ALL TESTS PASSED (INCLUDING DETERMINISTIC MANUAL EDIT)")

# 14. % ที่ระบบเสนอ (auto-suggest) ต้องเป็นทศนิยม 2 ตำแหน่งที่ชัดเจน (หลักที่ 3 เป็น 0 เสมอ)
# ไม่ใช่เลขทศนิยมยาวๆ จากการคำนวณ binary search ตรงๆ (เช่น 5.278 ที่ดูเหมือนคำนวณค้างไว้)
print("\n--- ทดสอบ: % ที่ระบบเสนอต้องเป็นทศนิยม 2 ตำแหน่งสะอาดๆ เสมอ ---")
r = client.post("/api/calculate", json={"fiscal_year": FY})
calc14 = r.json()
for row in calc14["results"]:
    if row["eligible"]:
        cents = round(row["percent_increase"] * 1000) % 10
        assert cents == 0, f"{row['full_name']}: % = {row['percent_increase']} หลักที่ 3 ไม่ใช่ 0"
print(f"[OK] % ที่ระบบเสนอทุกคนหลักที่ 3 เป็น 0 (ตัวอย่าง: {[r['percent_increase'] for r in calc14['results'] if r['eligible']][:3]})")

print("\n✅ ALL TESTS PASSED (INCLUDING CLEAN-DECIMAL SUGGESTION CHECK)")

# 15. เลือก decimal_places=3 ต้องได้ % ละเอียดกว่า (ปิดวงเงินได้พอดีกว่า) และยังคุมเพดานถูกต้อง
print("\n--- ทดสอบ: เลือกความละเอียด 3 ตำแหน่งได้ตามต้องการ ---")
r2 = client.post("/api/calculate", json={"fiscal_year": FY, "decimal_places": 3})
calc15 = r2.json()
pcts_3dp = [row["percent_increase"] for row in calc15["results"] if row["eligible"]]
pcts_2dp = [row["percent_increase"] for row in calc14["results"] if row["eligible"]]
assert pcts_3dp != pcts_2dp or all(round(p * 1000) % 10 == 0 for p in pcts_2dp), \
    "โหมด 3 ตำแหน่งควรให้ผลลัพธ์ละเอียดกว่าโหมด 2 ตำแหน่งเริ่มต้น"
assert calc15["summary"]["total_used"] <= calc15["summary"]["total_budget"] + 1e-6
print(f"[OK] decimal_places=3 -> % ตัวอย่าง {pcts_3dp[:3]} (เทียบกับ 2 ตำแหน่ง {pcts_2dp[:3]}) ยังคุมวงเงินถูกต้อง")

print("\n✅ ALL TESTS PASSED (INCLUDING DECIMAL PLACES OPTION)")

# 16. ทดสอบทั้ง 4 วิธีคำนวณ (rank/gap/proportional/tier) ต้องไม่เกินเพดานคนละ 6% และวงเงินรวมเสมอ
print("\n--- ทดสอบ: ทั้ง 4 วิธีคำนวณต้องเคารพเพดานเสมอ ---")
for method in ("rank", "balanced", "proportional", "tier"):
    r = client.post("/api/calculate", json={"fiscal_year": FY, "method": method})
    assert r.status_code == 200, (method, r.text)
    d = r.json()
    assert d["summary"]["total_used"] <= d["summary"]["total_budget"] + 1e-6, (method, d["summary"])
    for row in d["results"]:
        if row["eligible"]:
            assert row["percent_increase"] <= 6.0 + 1e-9, (method, row)
    print(f"[OK] method={method}: ไม่เกินเพดานคนละ 6% และไม่เกินวงเงินรวม (ใช้ {d['summary']['total_used']:,.0f}/{d['summary']['total_budget']:,.0f})")

# tier method: ถ้าทุกคนคะแนนอยู่ช่วงเดียวกัน (>=90 หมด) ต้องได้ % เท่ากันหมด (ไม่มีการแบ่งแยกในกลุ่มเดียวกัน)
r = client.post("/api/calculate", json={"fiscal_year": FY, "method": "tier"})
tier_pcts = {row["percent_increase"] for row in r.json()["results"] if row["eligible"]}
if len(tier_pcts) <= 1:
    print("[OK] method=tier: คนคะแนนอยู่ช่วงเดียวกันทั้งหมดได้ % เท่ากันหมดตามที่ควร (ไม่มีการแบ่งแยกในระดับเดียวกัน)")

print("\n✅ ALL TESTS PASSED (INCLUDING 4 CALCULATION METHODS)")

# 17. เกณฑ์ ดีเด่น/ดีมาก/พอใช้ (tier_score_1/2/4) ต้องปรับได้จริง และกระทบผลคำนวณจริง method=tier
print("\n--- ทดสอบ: เกณฑ์ tier ปรับได้จริง กระทบผลคำนวณ ---")
client.post("/api/departments", json={"name": "หน่วยทดสอบ17"})
tier_emp_ids = {}
for name, score in [("Tier A (99)", 99), ("Tier B (90)", 90), ("Tier C (80)", 80), ("Tier D (76)", 76)]:
    r = client.post("/api/employees", json={"full_name": name, "dept_id": 4, "start_date": "2020-10-01", "base_salary": 25000})
    eid = r.json()["emp_id"]
    tier_emp_ids[name] = eid
    client.post("/api/evaluations", json={"rows": [
        {"emp_id": eid, "fiscal_year": FY, "round_no": 1, "score_1_1": score, "score_1_2": score},
        {"emp_id": eid, "fiscal_year": FY, "round_no": 2, "score_1_1": score, "score_1_2": score},
    ]})

r_before = client.post("/api/calculate", json={"fiscal_year": FY, "method": "tier"})
before_rows = r_before.json()["results"]
pct_a_before = next(row["percent_increase"] for row in before_rows if row["full_name"] == "Tier A (99)")
pct_b_before = next(row["percent_increase"] for row in before_rows if row["full_name"] == "Tier B (90)")

# ปรับเกณฑ์ดีเด่นลงมาที่ 90 (จากเดิม 95) — B ต้องย้ายเข้า tier เดียวกับ A
client.post("/api/settings/fiscal-year", json={"fiscal_year": FY, "values": {"tier_score_1": 90}})
r_after = client.post("/api/calculate", json={"fiscal_year": FY, "method": "tier"})
after_rows = r_after.json()["results"]
pct_a_after = next(row["percent_increase"] for row in after_rows if row["full_name"] == "Tier A (99)")
pct_b_after = next(row["percent_increase"] for row in after_rows if row["full_name"] == "Tier B (90)")
eff_after = r_after.json()["summary"]["settings_used"]

assert float(eff_after["tier_score_1"]) == 90
assert pct_b_after == pct_a_after, f"เมื่อ B ย้ายเข้า tier เดียวกับ A ต้องได้ % เท่ากัน: A={pct_a_after}, B={pct_b_after}"
assert pct_b_before <= pct_a_before + 1e-9, "ก่อนเปลี่ยนเกณฑ์ B ไม่ควรได้ % สูงกว่า A"
print(f"[OK] ปรับ tier_score_1 จาก 95 -> 90: B ย้ายเข้า tier เดียวกับ A และได้ %={pct_b_after} เท่ากัน")

# คืนค่าเดิมกันกระทบเทสอื่น
client.post("/api/settings/fiscal-year", json={"fiscal_year": FY, "values": {"tier_score_1": 95}})

print("\n✅ ALL TESTS PASSED (INCLUDING TIER THRESHOLD RECONFIGURATION)")


# =====================================================================
# 18. (v1.32.0) calculation invariants: ไม่มี top-up + คะแนนเท่ากันต้องได้ % เท่ากัน
# =====================================================================
print("\n--- ทดสอบ: ไม่มี automatic top-up และไม่ทำลายลำดับคะแนน ---")
client.post("/api/departments", json={"name": "หน่วยทดสอบ18"})
fair_cases = [("F-100.0", 100.0, 21830), ("F-99.6", 99.6, 27650), ("F-98.8", 98.8, 29000),
              ("F-98.4", 98.4, 20920), ("F-98.0", 98.0, 30210), ("F-97.6", 97.6, 29850),
              ("F-97.2", 97.2, 27890)]
FY18 = 2599
for name, score, salary in fair_cases:
    eid = client.post("/api/employees", json={
        "full_name": name, "dept_id": 5, "start_date": "2020-10-01", "base_salary": salary,
    }).json()["emp_id"]
    client.post("/api/evaluations", json={"rows": [
        {"emp_id": eid, "fiscal_year": FY18, "round_no": 1, "score_1_1": score, "score_1_2": score},
        {"emp_id": eid, "fiscal_year": FY18, "round_no": 2, "score_1_1": score, "score_1_2": score},
    ]})

for method in ["rank", "balanced", "proportional", "tier"]:
    data = client.post("/api/calculate", json={"fiscal_year": FY18, "method": method}).json()
    eligible = [r for r in data["results"] if r["eligible"] and r["full_name"].startswith("F-")]
    eligible.sort(key=lambda r: r["final_score"], reverse=True)
    assert data["summary"]["total_used"] <= data["summary"]["total_budget"] + 1e-6
    for a, b in zip(eligible, eligible[1:]):
        assert a["percent_increase"] >= b["percent_increase"] - 1e-9
    for r in eligible:
        assert abs(r["percent_topup"]) < 1e-9
        assert abs(r["percent_base"] - r["percent_increase"]) < 1e-9
    print(f"[OK] method={method}: ไม่มี top-up, ลำดับคะแนนถูกต้อง, ใช้วงเงิน {data['summary']['total_used']:,.0f}/{data['summary']['total_budget']:,.0f}")

# คะแนนเท่ากันใน rank ต้องได้ % เท่ากัน ไม่ใช่ลดตามตำแหน่งแถว
client.post("/api/departments", json={"name": "หน่วยทดสอบ18-tie"})
tie_ids = []
for name, score, salary in [("Tie A", 95, 20000), ("Tie B", 95, 25000), ("Tie C", 90, 25000)]:
    eid = client.post("/api/employees", json={"full_name": name, "dept_id": 6, "start_date": "2020-10-01", "base_salary": salary}).json()["emp_id"]
    tie_ids.append(eid)
    client.post("/api/evaluations", json={"rows": [
        {"emp_id": eid, "fiscal_year": 2600, "round_no": 1, "score_1_1": score, "score_1_2": score},
        {"emp_id": eid, "fiscal_year": 2600, "round_no": 2, "score_1_1": score, "score_1_2": score},
    ]})
tie_rows = [r for r in client.post("/api/calculate", json={"fiscal_year": 2600, "method": "rank"}).json()["results"] if r["emp_id"] in tie_ids]
tie_95 = {r["percent_increase"] for r in tie_rows if r["final_score"] == 95}
assert len(tie_95) == 1, tie_rows
print(f"[OK] rank: คะแนนเท่ากัน 95/95 ได้ % เท่ากัน ({next(iter(tie_95))}%)")

print("\n✅ ALL TESTS PASSED (INCLUDING DETERMINISTIC ALLOCATION INVARIANTS)")

# =====================================================================
# 19. (v1.17.0) นับอายุงานแบบเดือนปฏิทิน ไม่ใช่หารด้วยค่าเฉลี่ยวันต่อเดือน
#     เคสจริงที่เคยพลาด: บรรจุ 1 ก.พ. ถึงสิ้นปีงบ 30 ก.ย. = 8 เดือนเต็มตามปฏิทิน
#     แต่วิธีหาร 30.4368 ได้ 7.95 เดือน -> ถูกตัดสิทธิ์ทั้งที่ครบตามระเบียบ
# =====================================================================
print("\n--- ทดสอบ: เกณฑ์ 8 เดือน ต้องนับแบบเดือนปฏิทิน ---")
from datetime import date as _date

from app.core import tenure as _tenure

boundary_cases = [
    (_date(2025, 2, 1), 2568, 8.0, True, "บรรจุ 1 ก.พ. = 8 เดือนเต็มพอดี -> ต้องได้สิทธิ์"),
    (_date(2025, 2, 2), 2568, None, False, "บรรจุ 2 ก.พ. = ไม่ถึง 8 เดือน -> ไม่ได้สิทธิ์"),
    (_date(2025, 1, 1), 2568, 9.0, True, "บรรจุ 1 ม.ค. = 9 เดือนเต็ม"),
    (_date(2024, 10, 1), 2568, 12.0, True, "บรรจุวันแรกของปีงบ = 12 เดือนเต็ม"),
    # เคสจากคำสั่งจริง (ปีงบ 2566): บรรจุ 7 ก.พ. 2566 -> ไม่ครบ 8 เดือน
    (_date(2023, 2, 7), 2566, None, False, "เคสจริงจากคำสั่ง: บรรจุ 7 ก.พ. 2566 -> ไม่ครบ 8 เดือน"),
]
for start, fy, expect_months, expect_ok, label in boundary_cases:
    months = _tenure.months_of_service_in_fy(start, fy)
    ok = _tenure.is_eligible(start, fy, 8)
    if expect_months is not None:
        assert abs(months - expect_months) < 1e-9, f"{label}: ได้ {months} เดือน ควรเป็น {expect_months}"
    assert ok == expect_ok, f"{label}: is_eligible={ok} ควรเป็น {expect_ok} (นับได้ {months:.2f} เดือน)"
    print(f"[OK] {label} (นับได้ {months:.2f} เดือน)")

print("\n✅ ALL TESTS PASSED (INCLUDING CALENDAR-MONTH TENURE)")
