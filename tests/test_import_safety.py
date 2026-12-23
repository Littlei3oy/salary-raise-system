# -*- coding: utf-8 -*-
"""นำเข้า/บันทึกแล้วข้อมูลเดิมต้องไม่เสีย:
1) นำเข้าปีใหม่ ไม่ทำให้เงินเดือนฐานของปีเก่าเปลี่ยน  2) ไฟล์อ่านไม่ได้/พังกลางทาง ข้อมูลเดิมอยู่ครบ
3) ชื่อซ้ำในไฟล์ ไม่รวมเป็นคนเดียวเงียบ ๆ  4) คะแนน/เงินเดือนผิดช่วง ไม่ให้เข้า  5) บันทึกผล = ทั้งชุดหรือไม่บันทึกเลย
"""
import io
import json
import os
import sqlite3
import sys
import tempfile
from datetime import date
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient
from openpyxl import Workbook
from app.core import db
from app.web.server import create_app

client = TestClient(create_app(), raise_server_exceptions=False)
FIELDS = ["position_no", "full_name", "position_title", "dept_name", "start_date", "salary", "score"]
BASE = [("ทดสอบ หนึ่ง", 20000, 95), ("ทดสอบ สอง", 15000, 88), ("ทดสอบ สาม", 18000, 80)]
failures = []


def fresh():
    db.DB_PATH = Path(tempfile.mkdtemp(prefix="import_safety_")) / "t.db"
    db.init_db()


def do_import(people, fy, drop=()):
    wb = Workbook()
    wb.active.append(FIELDS)
    for i, (name, salary, score) in enumerate(people, 1):
        wb.active.append([i, name, "นักทดสอบ", "ก", date(2015, 10, 1), salary, score])
    buf = io.BytesIO()
    wb.save(buf)
    cols = {f: i for i, f in enumerate(FIELDS) if f not in drop}
    return client.post("/api/import/excel", files={"file": ("f.xlsx", buf.getvalue())}, data={
        "header_row_index": 0, "column_map": json.dumps(cols), "fiscal_year": fy, "fiscal_year_era": "BE"})


def calculate(fy):
    r = client.post("/api/calculate", json={"fiscal_year": fy, "method": "balanced"})
    assert r.status_code == 200, r.text
    return r.json()


def save(fy, rows):
    return client.post("/api/save-results", json={"fiscal_year": fy, "rows": rows})


def dump():
    conn = db.get_conn()
    out = {t: [tuple(r) for r in conn.execute(f"SELECT * FROM {t}")] for t in
           ("employee", "department", "employee_fiscal_year", "evaluation", "salary_adjustment")}
    conn.close()
    return out


def saved_year(fy=2567):
    fresh()
    assert do_import(BASE, fy).json()["ok"]
    res = calculate(fy)
    assert save(fy, res["results"]).status_code == 200
    return res


def before(res):
    return {r["full_name"]: r["salary_before"] for r in res["results"]}


def case(fn):
    try:
        fn()
        print("[OK]", fn.__doc__)
    except AssertionError as e:
        failures.append(fn.__name__)
        print("[FAIL]", fn.__doc__, "->", str(e)[:200])


@case
def new_year_keeps_old_base():
    """นำเข้าปีถัดไป: ปีเก่าไม่ถูกเตือนว่าค้าง และคำนวณซ้ำได้ฐานเดิม"""
    first = saved_year()
    after = [(r["full_name"], r["salary_after"], 90) for r in first["results"]]
    assert do_import(after, 2568).json()["ok"]
    assert db.find_stale_saved_results() == [], "เตือนผิด"
    assert before(calculate(2567)) == before(first)
    assert before(calculate(2568)) == {n: s for n, s, _ in after}


@case
def unsaved_years_have_own_salary():
    """นำเข้าหลายปีโดยยังไม่บันทึกผล: แต่ละปีใช้เงินเดือนจากไฟล์ของตัวเอง"""
    fresh()
    do_import(BASE, 2567)
    do_import([(n, s + 1000, c) for n, s, c in BASE], 2568)
    assert before(calculate(2567)) == {n: s for n, s, _ in BASE}
    assert before(calculate(2568)) == {n: s + 1000 for n, s, _ in BASE}


@case
def old_database_is_repaired():
    """ฐานข้อมูลรุ่นเก่า: เปิดด้วยรุ่นใหม่แล้วผลปีแรกที่บันทึกไว้ไม่ถูกเตือนผิด"""
    first = saved_year()
    conn = db.get_conn()
    conn.execute("DROP TABLE IF EXISTS salary_import")
    conn.execute("UPDATE employee SET base_salary = base_salary + 777")
    conn.commit()
    conn.close()
    db.init_db()
    assert db.find_stale_saved_results() == [], "เตือนผิด"
    assert before(calculate(2567)) == before(first)


@case
def unreadable_file_keeps_data():
    """นำเข้าแทนที่ด้วยไฟล์ที่อ่านเงินเดือนไม่ออกทุกแถว: ไม่สำเร็จ ข้อมูลเดิมครบ"""
    saved_year()
    old = dump()
    r = do_import([(n, "ไม่ทราบ", c) for n, _, c in BASE], 2567)
    assert not r.json().get("ok"), "ตอบว่าสำเร็จ"
    assert dump() == old, "ข้อมูลเดิมเปลี่ยน"


@case
def crash_midway_keeps_data():
    """นำเข้าพังกลางทาง: ข้อมูลเดิมครบ"""
    saved_year()
    old = dump()
    real, calls = db.upsert_evaluation, []

    def boom(*a, **k):
        calls.append(1)
        if len(calls) == 4:
            raise sqlite3.OperationalError("disk full")
        return real(*a, **k)
    db.upsert_evaluation = boom
    try:
        r = do_import(BASE, 2567)
    finally:
        db.upsert_evaluation = real
    assert r.status_code >= 400
    assert dump() == old, "ข้อมูลเดิมเปลี่ยน"
    assert "ข้อมูลเดิม" in r.json()["detail"]


@case
def replace_makes_backup():
    """นำเข้าแทนที่ปีเดิม: มีไฟล์สำรองที่เปิดได้และมีผลเดิมครบ · ปีใหม่ไม่ต้องสำรอง"""
    saved_year()
    out = do_import(BASE, 2567).json()
    assert out["ok"] and out.get("backup_file"), "ไม่มีไฟล์สำรอง"
    conn = sqlite3.connect(out["backup_file"])
    n = conn.execute("SELECT COUNT(*) FROM salary_adjustment WHERE fiscal_year=2567").fetchone()[0]
    conn.close()
    assert n == 3
    assert do_import(BASE, 2570).json()["backup_file"] is None


@case
def salary_column_missing_keeps_salary():
    """ไม่เลือกคอลัมน์เงินเดือน: ใช้เงินเดือนเดิม ไม่ล้างเป็นค่าว่าง"""
    fresh()
    do_import(BASE, 2567)
    assert do_import(BASE, 2567, drop=("salary",)).json()["ok"]
    assert before(calculate(2567)) == {n: s for n, s, _ in BASE}


@case
def duplicate_names_rejected():
    """ชื่อซ้ำในไฟล์: ไม่นำเข้า บอกชื่อที่ซ้ำ ข้อมูลเดิมครบ"""
    saved_year()
    old = dump()
    out = do_import(BASE + [(BASE[0][0], 30000, 70)], 2567).json()
    assert not out.get("ok") and BASE[0][0] in out["message"], out
    assert dump() == old


@case
def out_of_range_rejected():
    """คะแนนนอก 0-100 / เงินเดือนติดลบ / nan: ไม่นำเข้า บอกชื่อ + ค่า"""
    for salary, score, shown in ((20000, 950, "950"), (20000, -1, "-1"), (-15000, 90, "-15,000"),
                                 ("nan", 90, "nan"), (20000, "nan", "nan")):
        fresh()
        old = dump()
        out = do_import([BASE[1], ("ทดสอบ ผิด", salary, score)], 2567).json()
        assert not out.get("ok") and "ทดสอบ ผิด" in out["message"] and shown in out["message"], out
        assert dump() == old
    fresh()
    assert do_import([("ทดสอบ ศูนย์", 20000, 0), ("ทดสอบ ร้อย", 20000, 100)], 2567).json()["ok"]


@case
def save_is_all_or_nothing():
    """บันทึกผลพังกลางทาง: ผลเดิมครบ ไม่ปนชุดใหม่"""
    res = saved_year()
    old = dump()
    rows = [{**r, "amount_increase": r["amount_increase"] + 10, "salary_after": r["salary_after"] + 10}
            for r in res["results"]]
    real, calls = db.save_salary_adjustment, []

    def boom(*a, **k):
        calls.append(1)
        if len(calls) == 3:
            raise sqlite3.OperationalError("disk full")
        return real(*a, **k)
    db.save_salary_adjustment = boom
    try:
        assert save(2567, rows).status_code >= 400
    finally:
        db.save_salary_adjustment = real
    assert dump() == old, "บันทึกไปบางคน"
    assert save(2567, rows).status_code == 200


if failures:
    print("\n❌ FAILED:", ", ".join(failures))
    sys.exit(1)
print("\n✅ ALL TESTS PASSED (IMPORT SAFETY)")
