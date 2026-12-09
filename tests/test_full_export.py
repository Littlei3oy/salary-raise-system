# -*- coding: utf-8 -*-
"""ไฟล์ส่งออกแบบครบถ้วน (/api/export-full): ทุกปีที่บันทึก, หัวคอลัมน์คงที่, เกณฑ์แยกชีต, บัญชียอดสะสม
ข้อมูลในเทสเป็นชื่อสมมติทั้งหมด"""
import io
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from app.core import db, full_export as fx
from app.web.server import create_app

db.DB_PATH = Path(tempfile.mkdtemp(prefix="full_export_")) / "t.db"
db.init_db()
client = TestClient(create_app())

r = client.get("/api/export-full")
assert r.status_code == 400 and "ยังไม่มีผล" in r.text, r.text
print("[OK] ยังไม่บันทึกผลเลย -> แจ้งให้บันทึกก่อน")

RANGES = [{"id": "g1", "label": "บริการ", "min": 0, "max": 21000},
          {"id": "g2", "label": "บริหารทั่วไป", "min": 0, "max": 60000}]
db.add_department("ฝ่ายทดสอบ")
dept = db.list_departments()[0]["dept_id"]
people = [("1", "นาย ก สมมติ", 20900, "g1", 95), ("2", "นาง ข สมมติ", 21500, "g1", 90),
          ("3", "นาย ค สมมติ", 18000, "g2", 85), ("4", "นางสาว ง สมมติ", 15000, "g2", 80)]
EMP = {}
for pno, name, sal, grp, score in people:
    e = db.add_employee(pno, name, "นักทดสอบ", dept, "2015-10-01", None, sal, job_group=grp)
    EMP[name] = (e, score)

for fy in (2569, 2570):
    db.set_fiscal_year_settings(fy, {"job_group_salary_ranges_json": json.dumps(RANGES),
                                     "job_group_overflow_carry": 1, "total_budget_percent": 3,
                                     "max_percent_per_person": 6})
    for e, score in EMP.values():
        db.add_employee_to_fiscal_year(e, fy)
        db.upsert_evaluation(e, fy, 1, score, score)
        db.upsert_evaluation(e, fy, 2, score, score)
    res = client.post("/api/calculate", json={"fiscal_year": fy, "method": "rank"})
    assert res.status_code == 200, res.text
    rows = res.json()["results"]
    assert client.post("/api/save-results", json={"fiscal_year": fy, "rows": rows}).status_code == 200

r = client.get("/api/export-full")
assert r.status_code == 200, r.text
assert "salary-raise-full-" in r.headers["content-disposition"]
wb = load_workbook(io.BytesIO(r.content))
assert wb.sheetnames == [fx.SHEET_PEOPLE, fx.SHEET_SUMMARY, fx.SHEET_CARRY, fx.SHEET_CRITERIA,
                         fx.SHEET_GROUPS, fx.SHEET_META], wb.sheetnames
assert wb[fx.SHEET_META].sheet_state == "hidden"
meta = {row[0]: row[1] for row in wb[fx.SHEET_META].iter_rows(values_only=True)}
assert meta["ประเภทไฟล์"] == fx.FILE_TYPE and meta["รุ่นรูปแบบไฟล์"] == fx.FORMAT_VERSION
assert meta["ปีงบที่มีในไฟล์"] == "2569, 2570"
print("[OK] 6 ชีต + _meta ซ่อน บอกประเภท/รุ่นไฟล์/ปีที่มี")


def table(name, headers):
    ws = wb[name]
    got = [c.value for c in ws[fx.HEADER_ROW]][:len(headers)]
    assert got == headers, (name, got)
    return [dict(zip(headers, row)) for row in ws.iter_rows(min_row=fx.HEADER_ROW + 1, values_only=True)
            if any(v is not None for v in row)]


ppl = table(fx.SHEET_PEOPLE, fx.HEADERS_PEOPLE)
assert len(ppl) == 8
print("[OK] หัวคอลัมน์ตรงตามที่กำหนดทุกชีต · ผลรายคนครบ 2 ปี × 4 คน")

by = {(p["ปี"], p["ชื่อ-สกุล"]): p for p in ppl}
a69 = by[(2569, "นาย ก สมมติ")]
assert a69["เพดานกลุ่มงาน"] == 21000 and a69["ที่ว่างก่อนถึงเพดาน"] == 100
assert a69["ส่วนที่ขาด"] > 0 and a69["เหตุผลที่ถูกตัด"] == fx.REASON_CEILING, a69
assert a69["ปลายทางส่วนที่ขาด"] == "เก็บสะสม" and a69["ยอดสะสมเพิ่ม"] > 0, a69
assert a69["สถานะเพดาน"] == "ชนปีนี้" and a69["ชนเพดานกลุ่มงานติดต่อกัน (ปี)"] == 1
b69 = by[(2569, "นาง ข สมมติ")]
assert b69["เหตุผลที่ถูกตัด"] == fx.REASON_ABOVE and b69["สถานะเพดาน"] == "เกินอยู่แล้ว", b69
a70 = by[(2570, "นาย ก สมมติ")]
assert a70["ชนเพดานกลุ่มงานติดต่อกัน (ปี)"] == 2, a70
assert a70["ยอดสะสมยกมา"] == a69["ยอดสะสมยกไป"], (a69, a70)
c69 = by[(2569, "นาย ค สมมติ")]
assert c69["เหตุผลที่ถูกตัด"] in ("", None) and c69["ส่วนที่ขาด"] == 0
for p in ppl:
    assert abs(p["เงินเดือนก่อนเลื่อน"] + p["เงินที่ได้จริง"] - p["เงินเดือนหลังเลื่อน"]) < 0.01, p
    assert p["ได้รับเงินที่แบ่งมาเพิ่ม"] is None  # ระบบยังไม่เก็บ ต้องเว้นว่าง ไม่เดา
print("[OK] คนชนเพดาน/เกินเพดาน: เหตุผล, ปลายทาง, ชนติดต่อกัน, ยอดยกไป = ยอดยกมาปีหน้า")

summ = table(fx.SHEET_SUMMARY, fx.HEADERS_SUMMARY)
assert [s["ปี"] for s in summ] == [2569, 2570]
for s in summ:
    rows = [p for p in ppl if p["ปี"] == s["ปี"]]
    assert abs(s["ใช้ไป"] - sum(p["เงินที่ได้จริง"] for p in rows)) < 0.01
    assert abs(s["วงเงิน"] - round(sum(p["เงินเดือนก่อนเลื่อน"] for p in rows) * 0.03, 2)) < 0.01
    assert abs(s["คงเหลือ"] - (s["วงเงิน"] - s["ใช้ไป"])) < 0.01
    assert s["โหมดส่วนเกินเพดาน"] == "เก็บสะสม" and s["บันทึกล่าสุดเมื่อ"]
print("[OK] สรุปรายปี: วงเงิน/ใช้ไป/คงเหลือ ตรงกับผลรายคน")

led = table(fx.SHEET_CARRY, fx.HEADERS_CARRY)
for name in ("นาย ก สมมติ", "นาง ข สมมติ"):
    mine = [x for x in led if x["ชื่อ-สกุล"] == name]
    assert mine, name
    left = sum(x["คงเหลือ"] for x in mine)
    assert abs(left - by[(2570, name)]["ยอดสะสมยกไป"]) < 0.01, (name, mine)
    for x in mine:
        assert abs(x["จำนวน"] - x["จ่ายแล้ว"] - x["ตัดทิ้ง"] - x["คงเหลือ"]) < 0.01
print("[OK] บัญชียอดสะสม: คงเหลือรวมรายคน = ยอดยกไปปีล่าสุด, แต่ละก้อนลงตัว")

crit = table(fx.SHEET_CRITERIA, fx.HEADERS_CRITERIA)
assert {"ปี": 2569, "รายการ": "เพดานต่อคน", "ค่า": 6, "หน่วย": "% ของเงินเดือน"} in crit, crit
grp = table(fx.SHEET_GROUPS, fx.HEADERS_GROUPS)
assert {"ปี": 2570, "รหัสกลุ่มงาน": "g1", "กลุ่มงาน": "บริการ", "ขั้นต่ำ": 0, "ขั้นสูง (เพดาน)": 21000} in grp, grp
title = wb[fx.SHEET_PEOPLE]["A1"].value
assert "6%" not in title and "21,000" not in title
print("[OK] เกณฑ์และตารางกลุ่มงานอยู่ชีตแยก ไม่ฝังในหัวตาราง")

# ยอดยกมาจากไฟล์นำเข้า = ตั้งยอดใหม่ ก้อนเก่าที่เหลือถูกตัดทิ้งพร้อมเหตุผล
ledger = fx.build_carry_ledger(
    [{"emp_id": 1, "fiscal_year": 2569, "carry_paid": 0, "carry_added": 300, "capped_shortfall": 300,
      "position_no": "1", "full_name": "นาย ก สมมติ"},
     {"emp_id": 1, "fiscal_year": 2570, "carry_paid": 100, "carry_added": 0, "capped_shortfall": 0,
      "position_no": "1", "full_name": "นาย ก สมมติ"}],
    [{"emp_id": 1, "fiscal_year": 2570, "amount": 500}])
assert [(x["ที่มา"], x["ตัดทิ้ง"], x["จ่ายแล้ว"], x["คงเหลือ"]) for x in ledger] == [
    ("ส่วนเกินเพดานกลุ่มงาน", 300, 0, 0), ("ยอดยกมาจากไฟล์นำเข้า", 0, 100, 400)], ledger
print("[OK] ยอดยกมาจากไฟล์ = ตั้งยอดใหม่ · จ่ายก้อนเก่าก่อน")

print("\n✅ ALL TESTS PASSED (FULL EXPORT)")
