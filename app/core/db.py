# -*- coding: utf-8 -*-
"""
app/core/db.py
ชั้นจัดการฐานข้อมูล SQLite สำหรับระบบคำนวณเลื่อนค่าตอบแทนพนักงานราชการ
ไฟล์นี้ต้อง "ไม่ import FastAPI หรืออะไรที่เกี่ยวกับ web เลย" ตามกฎของโปรเจกต์
(ทดสอบ/ใช้ซ้ำที่อื่นได้โดยไม่ต้องรัน server)

ไฟล์ฐานข้อมูลอยู่ในโฟลเดอร์ที่ผู้ใช้เลือกตอนเปิดครั้งแรก (ดู paths.py / storage.py)
"""
import json
import sqlite3
import threading
from contextlib import contextmanager

from .paths import DB_FILENAME, data_dir

DB_PATH = data_dir() / DB_FILENAME


_tx = threading.local()


class _SharedConn:
    """connection ของ transaction() ที่ฟังก์ชันย่อยใช้ร่วมกัน — commit/close ให้ transaction() ทำครั้งเดียวตอนจบ"""

    def __init__(self, conn):
        self._conn = conn

    def __getattr__(self, name):
        return getattr(self._conn, name)

    def commit(self):
        pass

    def close(self):
        pass


@contextmanager
def transaction():
    """ทุกคำสั่ง db ในบล็อกนี้สำเร็จทั้งชุดหรือไม่เกิดขึ้นเลย (ห้าม await ข้างใน: ผูกกับ thread)"""
    if getattr(_tx, "conn", None) is not None:
        yield
        return
    conn = get_conn()
    try:
        conn.execute("BEGIN IMMEDIATE")
        _tx.conn = _SharedConn(conn)
        yield
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        _tx.conn = None
        conn.close()


def get_conn():
    shared = getattr(_tx, "conn", None)
    if shared is not None:
        return shared
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.row_factory = sqlite3.Row
    return conn


SCHEMA = """
CREATE TABLE IF NOT EXISTS department (
    dept_id INTEGER PRIMARY KEY AUTOINCREMENT,
    dept_name TEXT NOT NULL UNIQUE,
    parent_dept TEXT
);

CREATE TABLE IF NOT EXISTS employee (
    emp_id INTEGER PRIMARY KEY AUTOINCREMENT,
    position_no TEXT,
    full_name TEXT NOT NULL,
    position_title TEXT,
    dept_id INTEGER,
    start_date TEXT,        -- ISO date YYYY-MM-DD วันบรรจุ
    end_date TEXT,          -- ISO date YYYY-MM-DD วันสิ้นสุดสัญญาจ้าง
    base_salary REAL DEFAULT 0,
    active INTEGER DEFAULT 1,
    FOREIGN KEY (dept_id) REFERENCES department(dept_id)
);

CREATE TABLE IF NOT EXISTS employee_fiscal_year (
    emp_id INTEGER NOT NULL,
    fiscal_year INTEGER NOT NULL,
    source TEXT NOT NULL DEFAULT 'manual',
    imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(emp_id, fiscal_year),
    FOREIGN KEY (emp_id) REFERENCES employee(emp_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS evaluation (
    eval_id INTEGER PRIMARY KEY AUTOINCREMENT,
    emp_id INTEGER NOT NULL,
    fiscal_year INTEGER NOT NULL,
    round_no INTEGER NOT NULL,
    score_1_1 REAL,
    score_1_2 REAL,
    round_total REAL,
    UNIQUE(emp_id, fiscal_year, round_no),
    FOREIGN KEY (emp_id) REFERENCES employee(emp_id)
);

CREATE TABLE IF NOT EXISTS salary_adjustment (
    adj_id INTEGER PRIMARY KEY AUTOINCREMENT,
    emp_id INTEGER NOT NULL,
    fiscal_year INTEGER NOT NULL,
    salary_before REAL,
    eligible INTEGER,
    final_score REAL,
    percent_increase REAL,
    amount_increase REAL,
    salary_after REAL,
    remark TEXT,
    UNIQUE(emp_id, fiscal_year),
    FOREIGN KEY (emp_id) REFERENCES employee(emp_id)
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS fiscal_year_settings (
    fiscal_year INTEGER PRIMARY KEY,
    min_tenure_months REAL,
    max_percent_per_person REAL,
    total_budget_percent REAL,
    min_score_for_di REAL,
    tier_score_1 REAL,    -- เกณฑ์ขั้นต่ำระดับ "ดีเด่น" (ใช้กับ method="tier" เท่านั้น)
    tier_score_2 REAL,    -- เกณฑ์ขั้นต่ำระดับ "ดีมาก"
    tier_score_4 REAL,    -- เกณฑ์ขั้นต่ำระดับ "พอใช้" (ระดับ "ดี" ใช้ min_score_for_di ร่วมกันอยู่แล้ว)
    reference_note TEXT,  -- อ้างอิงว่าค่านี้มาจากประกาศฉบับไหน ข้อไหน (พิมพ์เองได้ ไม่บังคับ)
    job_group_salary_ranges_json TEXT -- ตารางอัตราเงินเดือนของปีนี้ (snapshot)
);

-- [v1.42.0] ยอดสะสม (ส่วนที่ควรได้แต่ติดเพดานกลุ่มงาน) ยกมาจากไฟล์นำเข้า ณ ต้นปีงบประมาณนั้น
-- ใช้ตอนเริ่มใช้ระบบที่มียอดค้างจากเอกสารเดิม ปีหลังจากนั้นคิดต่อจาก salary_adjustment.carry_added/paid
CREATE TABLE IF NOT EXISTS carry_opening (
    emp_id INTEGER NOT NULL,
    fiscal_year INTEGER NOT NULL,
    amount REAL NOT NULL DEFAULT 0,
    PRIMARY KEY (emp_id, fiscal_year),
    FOREIGN KEY (emp_id) REFERENCES employee(emp_id) ON DELETE CASCADE
);

-- [v1.45.7] เงินเดือนตั้งต้นของปีจากไฟล์นำเข้า ใช้แทน "เงินเดือนหลังเลื่อนของปีก่อน" เฉพาะปีนั้น
-- (มีเฉพาะเมื่อค่าในไฟล์ไม่ตรงกับผลปีก่อน และผู้ใช้เลือก "ใช้ค่าในไฟล์" ตอนนำเข้า)
CREATE TABLE IF NOT EXISTS salary_opening (
    emp_id INTEGER NOT NULL,
    fiscal_year INTEGER NOT NULL,
    amount REAL NOT NULL,
    PRIMARY KEY (emp_id, fiscal_year),
    FOREIGN KEY (emp_id) REFERENCES employee(emp_id) ON DELETE CASCADE
);

-- เงินเดือนตามไฟล์นำเข้าของแต่ละปี (จดทุกครั้ง) — ใช้เมื่อไม่มีผลปีก่อน แทน employee.base_salary
-- ที่มีค่าเดียวต่อคนและถูกไฟล์ปีล่าสุดทับ
CREATE TABLE IF NOT EXISTS salary_import (
    emp_id INTEGER NOT NULL,
    fiscal_year INTEGER NOT NULL,
    amount REAL NOT NULL,
    PRIMARY KEY (emp_id, fiscal_year),
    FOREIGN KEY (emp_id) REFERENCES employee(emp_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS calculation_audit_log (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    fiscal_year INTEGER NOT NULL,
    min_tenure_months REAL,
    max_percent_per_person REAL,
    total_budget_percent REAL,
    min_score_for_di REAL,
    tier_score_1 REAL,
    tier_score_2 REAL,
    tier_score_4 REAL,
    saved_at TEXT NOT NULL
);
"""

# คอลัมน์ที่เพิ่มเข้ามาทีหลัง (หลัง v1.0) — ต้อง ALTER TABLE เอาเองสำหรับฐานข้อมูลเก่าที่มีอยู่แล้ว
# เพราะ "CREATE TABLE IF NOT EXISTS" ข้างบนจะไม่แตะตารางที่มีอยู่แล้วเลย
_MIGRATIONS = {
    "fiscal_year_settings": {
        # [v1.42.0] 1 = ส่วนเกินเพดานกลุ่มงานเก็บสะสมให้คนนั้น (0 = แบ่งให้คนอื่น แบบเดิม)
        "job_group_overflow_carry": "REAL",
        # [v1.42.0] 1 = คิด % จาก (เงินเดือน + ยอดสะสม), 0 = คิดจากเงินเดือนจริง (แบบเดิม)
        "carry_in_base": "REAL",
        # [v1.42.2] 1 = คนชนเพดานแสดง % เต็มก่อนชนเพดาน (ส่วนเกินหักเก็บสะสม), 0 = % ของเงินที่ได้จริง
        "capped_pct_full": "REAL",
        "reference_note": "TEXT",
        "tier_score_1": "REAL",
        "tier_score_2": "REAL",
        "tier_score_4": "REAL",
        "rank_step_percent": "REAL",
        "max_topup_percent": "REAL",
        "job_group_salary_ranges_json": "TEXT",
    },
    "calculation_audit_log": {
        # [v1.42.0] 1 = ส่วนเกินเพดานกลุ่มงานเก็บสะสมให้คนนั้น (0 = แบ่งให้คนอื่น แบบเดิม)
        "job_group_overflow_carry": "REAL",
        # [v1.42.0] 1 = คิด % จาก (เงินเดือน + ยอดสะสม), 0 = คิดจากเงินเดือนจริง (แบบเดิม)
        "carry_in_base": "REAL",
        # [v1.42.2] 1 = คนชนเพดานแสดง % เต็มก่อนชนเพดาน (ส่วนเกินหักเก็บสะสม), 0 = % ของเงินที่ได้จริง
        "capped_pct_full": "REAL",
        "tier_score_1": "REAL",
        "tier_score_2": "REAL",
        "tier_score_4": "REAL",
        "rank_step_percent": "REAL",
        "max_topup_percent": "REAL",
    },
    "salary_adjustment": {
        # [v1.42.0] ยอดสะสมที่เกิดเพิ่ม / ที่จ่ายออกในปีนั้น (คงเหลือ = ผลรวมย้อนหลัง ไม่เก็บแยก)
        "carry_added": "REAL",
        "carry_paid": "REAL",
        # [v1.46.0] สถิติ "ควรได้แต่ติดเพดานกลุ่มงาน" ของปีนั้น (ไม่ได้จ่าย ไม่กระทบยอดสะสม — ดูย้อนหลังเท่านั้น)
        "capped_shortfall": "REAL",
        "amount_before_cap": "REAL",
        "percent_before_cap": "REAL",
        # ยอดสะสมยกเข้าที่ใช้ตอนบันทึก — ไว้ตรวจว่าผลปีนี้ค้างข้อมูลเก่าไหม เมื่อปีก่อนถูกแก้ทีหลัง (TD-001)
        "carry_in": "REAL",
    },
    "employee": {
        # กลุ่มงานตามข้อ 7 ของระเบียบสำนักนายกฯ 2547 (บริการ/เทคนิคทั่วไป/เทคนิคพิเศษ/บริหารทั่วไป/
        # วิชาชีพเฉพาะ/เชี่ยวชาญเฉพาะ/เชี่ยวชาญพิเศษ) — ใช้หาเงินเดือนขั้นสูง/ขั้นต่ำของแต่ละคนจากตาราง
        # อัตราที่ตั้งไว้ในหน้าตั้งค่า (ดู JOB_GROUP_SALARY_KEY) ไม่บังคับกรอก
        "job_group": "TEXT",
    },
    "department": {
        # ลำดับที่ผู้ใช้จัดเรียงเอง (หน้าเว็บมีปุ่ม ขึ้น/ลง) — ใช้แทน "เรียงตามชื่อ (ก-ฮ)" แบบเดิม เพราะ
        # เอกสารราชการจริงมักเรียงหน่วยงานตามลำดับโครงสร้างองค์กร ไม่ใช่ตัวอักษร (เช่น สำนักงานเลขานุการ
        # กรมมาก่อน แม้ชื่อจะไม่ได้ขึ้นต้นด้วยตัวอักษรแรกของหมวด) — มีผลกับลำดับตอน export/print ด้วย
        "sort_order": "INTEGER",
    },
}


def _run_migrations(conn):
    for table, columns in _MIGRATIONS.items():
        existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
        for col, col_type in columns.items():
            if col not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {col_type}")
    _backfill_department_sort_order(conn)


def _backfill_salary_import(conn):
    """ฐานข้อมูลที่เพิ่งมีตาราง salary_import: ผลปีแรกที่บันทึกไว้ของแต่ละคน บอกเงินเดือนในไฟล์ของปีนั้นอยู่แล้ว"""
    conn.execute(
        """INSERT OR IGNORE INTO salary_import(emp_id, fiscal_year, amount)
           SELECT sa.emp_id, sa.fiscal_year, sa.salary_before FROM salary_adjustment sa
           WHERE sa.salary_before IS NOT NULL AND sa.fiscal_year =
                 (SELECT MIN(fiscal_year) FROM salary_adjustment WHERE emp_id = sa.emp_id)""")


def _backfill_department_sort_order(conn):
    """หน่วยงานที่มีอยู่ก่อน migration นี้จะมี sort_order เป็น NULL — ตั้งให้ตาม dept_id (ลำดับที่เคย
    สร้างไว้ก่อนหน้า) แทนที่จะเป็น NULL ทั้งหมด กันปัญหา ORDER BY sort_order ได้ลำดับสุ่ม/ไม่คงที่"""
    rows = conn.execute(
        "SELECT dept_id FROM department WHERE sort_order IS NULL ORDER BY dept_name"
    ).fetchall()
    if not rows:
        return
    max_row = conn.execute("SELECT MAX(sort_order) AS m FROM department").fetchone()
    next_order = (max_row["m"] or 0) + 1
    for row in rows:
        conn.execute("UPDATE department SET sort_order=? WHERE dept_id=?", (next_order, row["dept_id"]))
        next_order += 1

JOB_GROUP_SALARY_KEY = "job_group_salary_ranges"

POSITION_JOB_GROUP_MAP_KEY = "position_job_group_map"

# v1.38.19+: ค่าตั้งต้นของแผนที่ "ตำแหน่ง -> กลุ่มงาน" — แก้ไข/เพิ่มตรงนี้ในโค้ดได้เลยถ้าสะดวกกว่าเข้า
# ไปเพิ่มทีละอันผ่านหน้าเว็บ (แท็บ "หน่วยงาน/กลุ่มงาน") ผลลัพธ์เหมือนกัน — ใช้เป็น fallback ตอนนำเข้า
# Excel เท่านั้น (ไฟล์ที่ไม่มีคอลัมน์ "กลุ่มงาน" ในตัว จะลองเทียบ "ตำแหน่ง" กับ dict นี้ก่อนปล่อยว่างไว้)
# key = ชื่อตำแหน่งเป๊ะ ๆ ตามที่จะปรากฏใน Excel (ตัดช่องว่างหัวท้ายอัตโนมัติตอนเทียบ)
# value = id ของกลุ่มงาน ต้องเป็นหนึ่งใน 7 ค่านี้เท่านั้น (ตรงกับ DEFAULT_JOB_GROUP_SALARY_RANGES ด้านบน):
#   "service"            บริการ
#   "technical_general"  เทคนิคทั่วไป
#   "technical_special"  เทคนิคพิเศษ
#   "administrative"     บริหารทั่วไป
#   "professional"       วิชาชีพเฉพาะ
#   "expert"             เชี่ยวชาญเฉพาะ
#   "special_expert"     เชี่ยวชาญพิเศษ
# หมายเหตุ: แก้ dict นี้แล้วมีผลแค่กับฐานข้อมูล "ใหม่" หรือฐานข้อมูลเดิมที่ตารางนี้ยังว่างอยู่เท่านั้น
# (ดู migration ใน init_db() ด้านล่าง) ถ้าเคยเพิ่ม/แก้ตำแหน่งไหนผ่านหน้าเว็บไปแล้ว การแก้ dict นี้จะไม่
# ทับของเดิมให้อัตโนมัติ — ต้องไปลบ/แก้ตรงนั้นในหน้าเว็บเอง หรือลบแถวออกจากตาราง settings ในฐานข้อมูล
# ตรง ๆ ถ้าอยากบังคับให้กลับไปใช้ค่าจาก dict นี้ใหม่
DEFAULT_POSITION_JOB_GROUP_MAP = {
    "นักทรัพยากรบุคคล": "administrative",
    "นักวิชาการเงินและบัญชี": "administrative",
    "นักวิชาการพัสดุ": "administrative",
    "นักจัดการงานทั่วไป": "administrative",
    # เพิ่มตำแหน่งใหม่ต่อจากนี้ได้เลย เช่น:
    # "นักวิเคราะห์นโยบายและแผน": "professional",
}

# ค่าเริ่มต้น: อัตราตามประกาศคณะกรรมการบริหารพนักงานราชการ เรื่อง ค่าตอบแทนของพนักงานราชการ
# (ฉบับที่ 8) พ.ศ. 2558 ลงวันที่ 24 มีนาคม 2558 (บังคับใช้ตั้งแต่ 1 ธันวาคม 2557) — ปรับได้ที่หน้าตั้งค่า
# เผื่อมีประกาศฉบับใหม่กว่านี้ออกมาทีหลัง
DEFAULT_JOB_GROUP_SALARY_RANGES = [
    {"id": "service", "label": "บริการ", "min": 6410, "max": 20210},
    {"id": "technical_general", "label": "เทคนิคทั่วไป", "min": 7370, "max": 24930},
    {"id": "technical_special", "label": "เทคนิคพิเศษ", "min": 12850, "max": 59790},
    {"id": "administrative", "label": "บริหารทั่วไป", "min": 10010, "max": 34700},
    {"id": "professional", "label": "วิชาชีพเฉพาะ", "min": 10850, "max": 44550},
    {"id": "expert", "label": "เชี่ยวชาญเฉพาะ", "min": 37680, "max": 68350},
    # เชี่ยวชาญพิเศษ: อัตราแยกตามประเภทที่ปรึกษา (สากล/ประเทศ/ทั่วไป) เพดานสูงสุดล้วน ไม่มีขั้นต่ำ
    # ระบุ min เป็น 0 ไว้ก่อน — ปรับเองที่หน้าตั้งค่าตามประเภทที่ปรึกษาจริงของหน่วยงาน
    {"id": "special_expert", "label": "เชี่ยวชาญพิเศษ", "min": 0, "max": 218400},
]

DEFAULT_SETTINGS = {
    "min_tenure_months": "8",
    "max_percent_per_person": "6",
    "total_budget_percent": "4",
    "min_score_for_di": "75",
    "tier_score_1": "95",  # เกณฑ์ขั้นต่ำระดับ "ดีเด่น" (ใช้กับ method="tier" เท่านั้น)
    "tier_score_2": "85",  # เกณฑ์ขั้นต่ำระดับ "ดีมาก"
    "tier_score_4": "65",  # เกณฑ์ขั้นต่ำระดับ "พอใช้" (ระดับ "ดี" ใช้ min_score_for_di ร่วมกันอยู่แล้ว)
    # ขั้นลดหลั่น % ระหว่างอันดับของวิธี "rank" (เดิม hard code ไว้ที่ 0.35 ในโค้ด)
    "rank_step_percent": "0.35",
    # เก็บไว้เพื่อ compatibility กับฐานข้อมูลเดิม; engine v1.32 ไม่ใช้การปัน top-up แล้ว
    "max_topup_percent": "",
    # [v1.42.0] ค่าเริ่มต้น = พฤติกรรมเดิม (แบ่งส่วนเกินเพดานให้คนอื่น, ฐานคือเงินเดือนจริง)
    "job_group_overflow_carry": "0",
    "carry_in_base": "0",
    "capped_pct_full": "0",
    "reference_note": (
        "เป็นไปตามประกาศคณะกรรมการบริหารพนักงานราชการ เรื่อง ค่าตอบแทนของพนักงานราชการ "
        "ข้อ 7 หลักเกณฑ์การเลื่อนค่าตอบแทนประจำปี"
    ),
}


def init_db():
    from pathlib import Path
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = get_conn()
    had_salary_import = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='salary_import'").fetchone()
    conn.executescript(SCHEMA)
    _run_migrations(conn)
    if not had_salary_import:
        _backfill_salary_import(conn)
    for k, v in DEFAULT_SETTINGS.items():
        conn.execute("INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)", (k, v))

    # v1.38: เกณฑ์ตั้งต้นของ "คะแนนขั้นต่ำของระดับดี" ต้องเป็น 75
    # ไม่ใช่ค่าเก่าที่อาจค้างอยู่ในฐานข้อมูลจากเวอร์ชันก่อนหน้า — พบว่าค่าเก่ามีทั้ง 70 (เวอร์ชันกลาง)
    # และ 65 (เวอร์ชันแรกสุด ที่ไม่เคยผ่านช่วง 70 มาก่อนเลย) จึงต้องจับทั้งคู่ ไม่ใช่แค่ 70 อย่างเดียว
    # (v1.37.51: เดิมจับแค่ =70 ทำให้ฐานข้อมูลที่ค้างค่า 65 มาตั้งแต่ต้นไม่ถูกอัปเดตเลย)
    # (ผู้ใช้ยังสามารถกำหนดค่าเฉพาะปีเองได้ตามปกติ ถ้าตั้งใจตั้งไว้ต่ำกว่านี้เอง)
    conn.execute(
        "UPDATE settings SET value=? WHERE key=? AND CAST(value AS REAL) IN (65, 70)",
        (DEFAULT_SETTINGS["min_score_for_di"], "min_score_for_di"),
    )
    conn.execute(
        "INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)",
        (JOB_GROUP_SALARY_KEY, json.dumps(DEFAULT_JOB_GROUP_SALARY_RANGES, ensure_ascii=False)),
    )
    conn.execute(
        "INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)",
        (POSITION_JOB_GROUP_MAP_KEY, json.dumps(DEFAULT_POSITION_JOB_GROUP_MAP, ensure_ascii=False)),
    )
    # v1.38.19: DEFAULT_POSITION_JOB_GROUP_MAP เปลี่ยนจาก {} ว่างเปล่า เป็นมีค่าตั้งต้น 4 ตำแหน่งแล้ว —
    # แต่ INSERT OR IGNORE ด้านบนจะไม่มีผลกับฐานข้อมูลที่เคยรันมาก่อนแล้ว (คีย์นี้มีอยู่แล้วเป็น "{}" จาก
    # การ seed ครั้งแรกตั้งแต่ก่อนหน้านี้) ต้อง migrate เข้าไปเติมให้โดยเฉพาะ — อัปเดตเฉพาะกรณีที่ค่ายัง
    # เป็น "{}" ว่างเปล่าอยู่เท่านั้น (ไม่แตะถ้าผู้ใช้เคยเพิ่ม/แก้เองไปแล้วผ่านหน้า "หน่วยงาน/กลุ่มงาน")
    conn.execute(
        "UPDATE settings SET value=? WHERE key=? AND value=?",
        (json.dumps(DEFAULT_POSITION_JOB_GROUP_MAP, ensure_ascii=False), POSITION_JOB_GROUP_MAP_KEY, "{}"),
    )
    conn.commit()
    conn.close()


# ---------- ตำแหน่ง -> กลุ่มงาน (ข้อเสนอ ไม่ใช่ค่าล็อก) ----------
def get_position_job_group_map():
    raw = get_all_settings().get(POSITION_JOB_GROUP_MAP_KEY)
    if not raw:
        return dict(DEFAULT_POSITION_JOB_GROUP_MAP)
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else dict(DEFAULT_POSITION_JOB_GROUP_MAP)
    except (ValueError, TypeError):
        return dict(DEFAULT_POSITION_JOB_GROUP_MAP)


def set_position_job_group_map(mapping):
    set_setting(POSITION_JOB_GROUP_MAP_KEY, json.dumps(mapping, ensure_ascii=False))


def learn_position_job_group(position_title, job_group):
    """เรียกทุกครั้งที่ผู้ใช้ยืนยัน/เลือกกลุ่มงานให้พนักงานคนหนึ่งจริงๆ (ตอนเพิ่ม/แก้ไข) — จำ mapping
    ไว้เสนอให้อัตโนมัติครั้งถัดไปที่เจอชื่อตำแหน่งเดียวกัน ไม่ทำอะไรถ้าตำแหน่งว่างหรือไม่ได้เลือกกลุ่มงาน"""
    position_title = (position_title or "").strip()
    job_group = (job_group or "").strip()
    if not position_title or not job_group:
        return
    mapping = get_position_job_group_map()
    if mapping.get(position_title) != job_group:
        mapping[position_title] = job_group
        set_position_job_group_map(mapping)


# ---------- Settings ----------
def get_fiscal_years():
    """คืนเฉพาะปีงบประมาณที่มีร่องรอยข้อมูลจริงในระบบ ไม่สร้างปีล่วงหน้า/ย้อนหลังเอง"""
    conn = get_conn()
    rows = conn.execute("""
        SELECT fiscal_year,
               MAX(has_settings) AS has_settings,
               MAX(has_evaluations) AS has_evaluations,
               MAX(has_results) AS has_results,
               MAX(has_audit) AS has_audit
        FROM (
            SELECT fiscal_year, 1 AS has_settings, 0 AS has_evaluations, 0 AS has_results, 0 AS has_audit
            FROM fiscal_year_settings
            UNION ALL
            SELECT fiscal_year, 0, 1, 0, 0 FROM evaluation
            UNION ALL
            SELECT fiscal_year, 0, 0, 1, 0 FROM salary_adjustment
            UNION ALL
            SELECT fiscal_year, 0, 0, 0, 1 FROM calculation_audit_log
        )
        GROUP BY fiscal_year
        ORDER BY fiscal_year DESC
    """).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def get_all_settings():
    conn = get_conn()
    rows = conn.execute("SELECT key, value FROM settings").fetchall()
    conn.close()
    return {r["key"]: r["value"] for r in rows}


def set_setting(key, value):
    conn = get_conn()
    conn.execute(
        "INSERT INTO settings(key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, str(value)),
    )
    conn.commit()
    conn.close()


IMPORT_MAPPING_KEY = "import_field_mapping"

SETTINGS_FIELDS = ["min_tenure_months", "max_percent_per_person", "total_budget_percent", "min_score_for_di",
                    "tier_score_1", "tier_score_2", "tier_score_4",
                    "rank_step_percent", "max_topup_percent",
                    "job_group_overflow_carry", "carry_in_base", "capped_pct_full"]


# ---------- Per-fiscal-year settings override ----------
# เกณฑ์อาจเปลี่ยนปีต่อปี (เช่น รัฐปรับเพดานวงเงินจาก 4% เป็นอย่างอื่น) — ถ้าปีไหนไม่เคยตั้งค่า
# เฉพาะไว้ จะใช้ค่า default (จากตาราง settings) เหมือนเดิม ไม่กระทบของเก่า

def get_fiscal_year_settings(fiscal_year):
    """คืนค่า override เฉพาะปีนี้ (เฉพาะฟิลด์ที่เคยตั้งไว้จริง) หรือ None ถ้ายังไม่เคยตั้ง"""
    conn = get_conn()
    row = conn.execute(
        "SELECT * FROM fiscal_year_settings WHERE fiscal_year=?", (fiscal_year,)
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def get_effective_settings(fiscal_year):
    """ค่าที่ใช้จริงของปีงบประมาณ: ค่าปี (snapshot/override) ถ้ามี ไม่เช่นนั้นใช้ค่าเริ่มต้น
    และรวมตารางเงินเดือนของปีเดียวกันไว้ใน config เดียว เพื่อไม่ให้การแก้ปีหนึ่งกระทบอีกปี"""
    all_settings = get_all_settings()
    effective = {k: v for k, v in all_settings.items() if k in SETTINGS_FIELDS}
    effective["reference_note"] = all_settings.get("reference_note", "")

    # ค่าเริ่มต้นของตารางเงินเดือน ใช้เฉพาะเป็น fallback สำหรับปีที่ยังไม่เคยบันทึก snapshot
    effective["job_group_salary_ranges"] = list(DEFAULT_JOB_GROUP_SALARY_RANGES)
    raw_default_ranges = all_settings.get(JOB_GROUP_SALARY_KEY)
    if raw_default_ranges:
        try:
            parsed = json.loads(raw_default_ranges)
            if isinstance(parsed, list):
                effective["job_group_salary_ranges"] = parsed
        except (json.JSONDecodeError, TypeError):
            pass

    override = get_fiscal_year_settings(fiscal_year)
    if override:
        for f in SETTINGS_FIELDS:
            if override.get(f) is not None:
                effective[f] = override[f]
        if override.get("reference_note"):
            effective["reference_note"] = override["reference_note"]
        raw_ranges = override.get("job_group_salary_ranges_json")
        if raw_ranges:
            try:
                parsed = json.loads(raw_ranges)
                if isinstance(parsed, list):
                    effective["job_group_salary_ranges"] = parsed
            except (json.JSONDecodeError, TypeError):
                pass
    return effective


def set_fiscal_year_settings(fiscal_year, values):
    """values: dict ของฟิลด์ที่จะ override เฉพาะปีนี้ (ฟิลด์ที่ไม่ส่งมา = ใช้ default ต่อไป)
    รองรับ reference_note (ข้อความอ้างอิงว่ามาจากประกาศฉบับไหน ข้อไหน) ด้วย

    SQL สร้างจาก SETTINGS_FIELDS แบบ dynamic โดยตั้งใจ — เดิมไล่ชื่อคอลัมน์ด้วยมือทั้ง
    INSERT/DO UPDATE/tuple ค่า ทำให้การเพิ่มค่าตั้งค่าใหม่ 1 ตัวต้องแก้ 3 จุดในฟังก์ชัน
    เดียว และลืมจุดใดจุดหนึ่งแล้วค่าจะหายเงียบๆ โดยไม่มี error
    """
    conn = get_conn()
    existing = conn.execute(
        "SELECT * FROM fiscal_year_settings WHERE fiscal_year=?", (fiscal_year,)
    ).fetchone()
    allowed_fields = SETTINGS_FIELDS + ["reference_note", "job_group_salary_ranges_json"]
    merged = dict(existing) if existing else {f: None for f in allowed_fields}
    merged.update({k: v for k, v in values.items() if k in allowed_fields})

    cols = ["fiscal_year"] + allowed_fields
    placeholders = ", ".join("?" for _ in cols)
    updates = ", ".join(f"{f}=excluded.{f}" for f in allowed_fields)
    conn.execute(
        f"""INSERT INTO fiscal_year_settings ({", ".join(cols)})
            VALUES ({placeholders})
            ON CONFLICT(fiscal_year) DO UPDATE SET {updates}""",
        tuple([fiscal_year] + [merged.get(f) for f in allowed_fields]),
    )
    conn.commit()
    conn.close()


def initialize_fiscal_year_settings_from_defaults(fiscal_year):
    """สร้าง snapshot ของปีจากค่ามาตรฐานของระบบ หากปีนี้ยังไม่เคยมี config

    ใช้เมื่อระบบเพิ่งรู้จักปีจากการนำเข้าไฟล์ เพื่อให้ปีนั้นมีชุดตั้งค่าที่ชัดเจน
    ตั้งแต่ต้น และผู้ใช้ไม่ต้องตีความว่า "ยังไม่ได้ตั้งค่า" หมายถึงต้องทำอะไรต่อ
    """
    if get_fiscal_year_settings(fiscal_year) is not None:
        return False
    defaults = get_effective_settings(0)
    values = {f: defaults.get(f) for f in SETTINGS_FIELDS}
    values["reference_note"] = defaults.get("reference_note", "")
    values["job_group_salary_ranges_json"] = json.dumps(
        defaults.get("job_group_salary_ranges", DEFAULT_JOB_GROUP_SALARY_RANGES),
        ensure_ascii=False,
    )
    set_fiscal_year_settings(fiscal_year, values)
    return True



def ensure_fiscal_year_settings(fiscal_year):
    """รับประกันว่าปีที่กำลังถูกคำนวณมี snapshot ของค่าตั้งค่าแล้ว

    ปีใหม่จะคัดลอกจากค่า default ณ วันที่เริ่มใช้งานปีนั้นเพียงครั้งเดียว
    หลังจากนั้นการแก้ default กลางจะไม่ย้อนมากระทบปีที่เคยใช้งานแล้ว
    """
    if not fiscal_year:
        return False
    if get_fiscal_year_settings(fiscal_year) is not None:
        return False
    return initialize_fiscal_year_settings_from_defaults(fiscal_year)

def clear_fiscal_year_settings(fiscal_year):
    """ล้าง snapshot ของปีนี้ กลับไปใช้ค่าเริ่มต้นทั้งหมด"""
    conn = get_conn()
    conn.execute("DELETE FROM fiscal_year_settings WHERE fiscal_year=?", (fiscal_year,))
    conn.commit()
    conn.close()


# ตารางที่ผูกกับปีงบประมาณ (ลบเมื่อลบปี / นำเข้าแทนที่ปี) — เพิ่มตารางรายปีใหม่ ให้เพิ่มที่นี่ที่เดียว
_YEAR_SCOPED_TABLES = ("evaluation", "salary_adjustment", "carry_opening", "salary_opening",
                       "salary_import", "employee_fiscal_year")


def _clear_year_rows(conn, fiscal_year):
    """ลบข้อมูลรายปีของปีนี้ คืน emp_id ที่เคยเป็นสมาชิกปีนี้"""
    old_ids = [r["emp_id"] for r in conn.execute(
        "SELECT emp_id FROM employee_fiscal_year WHERE fiscal_year=?", (fiscal_year,)
    ).fetchall()]
    for table in _YEAR_SCOPED_TABLES:
        conn.execute(f"DELETE FROM {table} WHERE fiscal_year=?", (fiscal_year,))
    return old_ids


def _delete_orphan_employees(conn, emp_ids):
    """ลบพนักงานที่ไม่เหลือสมาชิกปีไหนและไม่มีประวัติคะแนน/ผลการเลื่อนเลย คืนจำนวนที่ลบ"""
    deleted = 0
    for emp_id in sorted(set(emp_ids)):
        has_membership = conn.execute(
            "SELECT 1 FROM employee_fiscal_year WHERE emp_id=? LIMIT 1", (emp_id,)).fetchone()
        has_history = conn.execute(
            "SELECT 1 FROM evaluation WHERE emp_id=? LIMIT 1", (emp_id,)).fetchone() or conn.execute(
            "SELECT 1 FROM salary_adjustment WHERE emp_id=? LIMIT 1", (emp_id,)).fetchone()
        if not has_membership and not has_history:
            conn.execute("DELETE FROM employee WHERE emp_id=?", (emp_id,))
            deleted += 1
    return deleted


def delete_fiscal_year(fiscal_year):
    """ลบข้อมูลที่ผูกกับปีงบประมาณนี้ทั้งหมด

    ใช้สำหรับกรณีสร้าง/พิมพ์ปีผิดและต้องการเริ่มปีนั้นใหม่จริง ๆ
    ไม่ลบพนักงานที่ยังมีประวัติในปีอื่น และไม่ลบค่า default กลางของระบบ
    """
    conn = get_conn()
    old_ids = _clear_year_rows(conn, fiscal_year)
    conn.execute("DELETE FROM fiscal_year_settings WHERE fiscal_year=?", (fiscal_year,))
    conn.execute("DELETE FROM calculation_audit_log WHERE fiscal_year=?", (fiscal_year,))
    # ถ้าพนักงานถูกสร้างขึ้นมาเพราะปีนี้ปีเดียวและไม่มีประวัติปีอื่นแล้ว ให้ลบออกด้วย
    deleted_employees = _delete_orphan_employees(conn, old_ids)
    conn.commit()
    conn.close()
    return {"memberships_deleted": len(old_ids), "employees_deleted": deleted_employees}


# ---------- Audit log: บันทึกทุกครั้งที่กด "บันทึกผลลัพธ์" (append-only ไม่ทับของเก่า) ----------
# ช่วงทดลอง/ทดสอบมักคำนวณแล้วบันทึกซ้ำหลายรอบ (ลองเกณฑ์หลายแบบ) — ถ้าเก็บแบบทับกันจะเห็นแค่
# ครั้งล่าสุด เสียประวัติว่าเคยลองอะไรมาบ้าง จึงเก็บเป็น log ใหม่ทุกครั้งแทนการ upsert ทับ

def log_calculation_save(fiscal_year, settings_used):
    """เก็บเกณฑ์ที่ใช้จริงของการบันทึกรอบนี้ (คอลัมน์สร้างจาก SETTINGS_FIELDS เช่นเดียวกับ
    set_fiscal_year_settings เพื่อไม่ให้ค่าตั้งค่าใหม่หลุดจาก log โดยไม่มีใครรู้)"""
    conn = get_conn()
    cols = ["fiscal_year"] + SETTINGS_FIELDS
    placeholders = ", ".join("?" for _ in cols)
    conn.execute(
        f"""INSERT INTO calculation_audit_log ({", ".join(cols)}, saved_at)
            VALUES ({placeholders}, datetime('now'))""",
        tuple([fiscal_year] + [settings_used.get(f) for f in SETTINGS_FIELDS]),
    )
    conn.commit()
    conn.close()


def get_calculation_audit_log(fiscal_year):
    """ประวัติทุกครั้งที่เคยกด 'บันทึกผลลัพธ์' ของปีนี้ เรียงล่าสุดก่อน"""
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM calculation_audit_log WHERE fiscal_year=? ORDER BY log_id DESC",
        (fiscal_year,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_import_mapping():
    """คืน dict {field: [pattern, ...]} ที่ใช้จับคู่คอลัมน์ตอนนำเข้า Excel
    อ่านจากฐานข้อมูล (ปรับได้จากหน้าตั้งค่า) ถ้ายังไม่เคยตั้งค่าเลย ใช้ค่าเริ่มต้นจาก
    app.core.importer.DEFAULT_FIELD_PATTERNS"""
    import copy
    import json
    from . import importer as _importer

    raw = get_all_settings().get(IMPORT_MAPPING_KEY)
    if not raw:
        return copy.deepcopy(_importer.DEFAULT_FIELD_PATTERNS)
    try:
        mapping = json.loads(raw)
    except (ValueError, TypeError):
        return copy.deepcopy(_importer.DEFAULT_FIELD_PATTERNS)
    # [v1.42.0] ฟิลด์ใหม่ที่ mapping ที่บันทึกไว้จากเวอร์ชันก่อนยังไม่มี -> เติมค่าเริ่มต้นให้
    for field, patterns in _importer.DEFAULT_FIELD_PATTERNS.items():
        mapping.setdefault(field, list(patterns))
    return mapping


def set_import_mapping(mapping):
    """mapping: dict {field: [pattern, ...]}"""
    import json
    set_setting(IMPORT_MAPPING_KEY, json.dumps(mapping, ensure_ascii=False))


def reset_import_mapping():
    import copy
    from . import importer as _importer
    fresh = copy.deepcopy(_importer.DEFAULT_FIELD_PATTERNS)
    set_import_mapping(fresh)
    return fresh


# ---------- Department ----------
def _next_dept_sort_order(conn):
    row = conn.execute("SELECT MAX(sort_order) AS m FROM department").fetchone()
    return (row["m"] or 0) + 1


def get_or_create_department(name):
    """คืน dept_id ของหน่วยงานชื่อนี้ สร้างใหม่ถ้ายังไม่มี — หน่วยงานใหม่ต่อท้ายลำดับที่มีอยู่เสมอ"""
    name = (name or "").strip()
    if not name:
        return None
    conn = get_conn()
    row = conn.execute("SELECT dept_id FROM department WHERE dept_name=?", (name,)).fetchone()
    if row:
        conn.close()
        return row["dept_id"]
    next_order = _next_dept_sort_order(conn)
    cur = conn.execute(
        "INSERT INTO department(dept_name, parent_dept, sort_order) VALUES (?, '', ?)",
        (name, next_order),
    )
    conn.commit()
    new_id = cur.lastrowid
    conn.close()
    return new_id


def list_departments():
    conn = get_conn()
    rows = conn.execute("SELECT * FROM department ORDER BY sort_order, dept_name").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def add_department(name, parent=""):
    conn = get_conn()
    existing = conn.execute("SELECT dept_id FROM department WHERE dept_name=?", (name,)).fetchone()
    if not existing:
        next_order = _next_dept_sort_order(conn)
        conn.execute(
            "INSERT INTO department(dept_name, parent_dept, sort_order) VALUES (?, ?, ?)",
            (name, parent, next_order),
        )
        conn.commit()
    conn.close()


def reorder_departments(ordered_dept_ids):
    """รับลิสต์ dept_id เรียงตามลำดับที่ต้องการ (จากปุ่ม ขึ้น/ลง ในหน้าเว็บ) ตั้ง sort_order ตามตำแหน่ง
    ในลิสต์ (1, 2, 3, ...) — มีผลกับลำดับตอน export/print ด้วย (ดู service.py/calculate.py)"""
    conn = get_conn()
    for position, dept_id in enumerate(ordered_dept_ids, start=1):
        conn.execute("UPDATE department SET sort_order=? WHERE dept_id=?", (position, dept_id))
    conn.commit()
    conn.close()


def delete_department(dept_id):
    conn = get_conn()
    conn.execute("DELETE FROM department WHERE dept_id=?", (dept_id,))
    conn.commit()
    conn.close()


# ---------- Employee ----------
def find_employee_by_name(full_name):
    conn = get_conn()
    row = conn.execute(
        "SELECT * FROM employee WHERE full_name=?", (full_name.strip(),)
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def list_employees(active_only=False):
    conn = get_conn()
    q = """SELECT e.*, d.dept_name FROM employee e
           LEFT JOIN department d ON e.dept_id = d.dept_id"""
    if active_only:
        q += " WHERE e.active=1"
    # แสดงตาม "ตำแหน่งเลขที่" เป็นหลัก เพื่อให้รายการหลังนำเข้าเรียงใกล้เคียงลำดับในไฟล์
    # และไม่ทำให้ผู้ใช้รู้สึกว่าระบบสลับลำดับข้อมูลเอง; รายการที่ไม่มีเลขที่ไว้ท้ายสุด
    q += " ORDER BY CASE WHEN TRIM(COALESCE(e.position_no, ''))='' THEN 1 ELSE 0 END, CAST(e.position_no AS INTEGER), e.position_no, e.emp_id"
    rows = conn.execute(q).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_employee(emp_id):
    conn = get_conn()
    row = conn.execute("SELECT * FROM employee WHERE emp_id=?", (emp_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def add_employee(position_no, full_name, position_title, dept_id, start_date,
                  end_date, base_salary, job_group=""):
    conn = get_conn()
    cur = conn.execute(
        """INSERT INTO employee(position_no, full_name, position_title, dept_id,
           start_date, end_date, base_salary, job_group, active)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)""",
        (position_no, full_name, position_title, dept_id, start_date, end_date,
         base_salary, job_group),
    )
    conn.commit()
    new_id = cur.lastrowid
    conn.close()
    return new_id


def update_employee(emp_id, position_no, full_name, position_title, dept_id,
                     start_date, end_date, base_salary, active=1, job_group=""):
    conn = get_conn()
    conn.execute(
        """UPDATE employee SET position_no=?, full_name=?, position_title=?,
           dept_id=?, start_date=?, end_date=?, base_salary=?, active=?, job_group=?
           WHERE emp_id=?""",
        (position_no, full_name, position_title, dept_id, start_date, end_date,
         base_salary, active, job_group, emp_id),
    )
    conn.commit()
    conn.close()


def delete_employee(emp_id):
    conn = get_conn()
    conn.execute("DELETE FROM carry_opening WHERE emp_id=?", (emp_id,))
    conn.execute("DELETE FROM salary_opening WHERE emp_id=?", (emp_id,))
    conn.execute("DELETE FROM salary_import WHERE emp_id=?", (emp_id,))
    conn.execute("DELETE FROM employee WHERE emp_id=?", (emp_id,))
    conn.commit()
    conn.close()


# ---------- Employee / fiscal-year membership ----------
def add_employee_to_fiscal_year(emp_id, fiscal_year, source="manual"):
    if not emp_id or not fiscal_year:
        return
    conn = get_conn()
    conn.execute(
        "INSERT INTO employee_fiscal_year(emp_id, fiscal_year, source) VALUES (?, ?, ?) "
        "ON CONFLICT(emp_id, fiscal_year) DO UPDATE SET source=excluded.source, imported_at=CURRENT_TIMESTAMP",
        (emp_id, fiscal_year, source),
    )
    conn.commit()
    conn.close()


def fiscal_year_has_data(fiscal_year):
    conn = get_conn()
    row = conn.execute(
        """SELECT EXISTS(SELECT 1 FROM employee_fiscal_year WHERE fiscal_year=?)
                 OR EXISTS(SELECT 1 FROM evaluation WHERE fiscal_year=?)
                 OR EXISTS(SELECT 1 FROM salary_adjustment WHERE fiscal_year=?)
                 OR EXISTS(SELECT 1 FROM fiscal_year_settings WHERE fiscal_year=?) AS has_data""",
        (fiscal_year, fiscal_year, fiscal_year, fiscal_year),
    ).fetchone()
    conn.close()
    return bool(row["has_data"])


def list_employees_for_fiscal_year(fiscal_year, active_only=False):
    conn = get_conn()
    # ถ้าปีใหม่ยังไม่มี membership ของตัวเอง ให้ใช้ roster ล่าสุดจากปีก่อนเป็นค่าตั้งต้น
    # เพื่อให้เลือกปีแล้วเห็นรายชื่อทันที โดยไม่ถือว่าเป็นการ import/บันทึกข้อมูลของปีใหม่
    has_exact = conn.execute(
        "SELECT 1 FROM employee_fiscal_year WHERE fiscal_year=? LIMIT 1", (fiscal_year,)
    ).fetchone()
    if has_exact:
        year_expr = "efy.fiscal_year=?"
        year_param = fiscal_year
    else:
        prev = conn.execute(
            "SELECT MAX(fiscal_year) AS fiscal_year FROM employee_fiscal_year WHERE fiscal_year < ?",
            (fiscal_year,),
        ).fetchone()
        year_expr = "efy.fiscal_year=?"
        year_param = prev["fiscal_year"] if prev and prev["fiscal_year"] is not None else fiscal_year

    q = """SELECT e.*, d.dept_name
           FROM employee e
           JOIN employee_fiscal_year efy ON efy.emp_id=e.emp_id AND {year_expr}
           LEFT JOIN department d ON e.dept_id=d.dept_id""".format(year_expr=year_expr)
    params = [year_param]
    if active_only:
        q += " WHERE e.active=1"
    q += " ORDER BY CASE WHEN TRIM(COALESCE(e.position_no, ''))='' THEN 1 ELSE 0 END, CAST(e.position_no AS INTEGER), e.position_no, e.emp_id"
    rows = conn.execute(q, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def replace_fiscal_year_data(fiscal_year, incoming_names=None):
    """Replace the employee dataset for one fiscal year without destroying other years.

    Removes year-scoped evaluations/results and the year membership. Employees that were
    only known through this year and have no historical evaluation/result are removed too.
    Legacy employees with no membership are only removed when they have no history at all
    and are not present in the incoming file; this cleans old test/manual rows safely enough
    while preserving employees that have historical records.
    """
    incoming = {str(n or '').strip() for n in (incoming_names or []) if str(n or '').strip()}
    conn = get_conn()
    old_ids = _clear_year_rows(conn, fiscal_year)

    # Remove employees that belonged only to the replaced year and have no historical data.
    candidate_ids = set(old_ids)
    if incoming:
        legacy = conn.execute(
            """SELECT e.emp_id FROM employee e
               WHERE TRIM(e.full_name) NOT IN ({})
                 AND NOT EXISTS (SELECT 1 FROM employee_fiscal_year ef WHERE ef.emp_id=e.emp_id)
                 AND NOT EXISTS (SELECT 1 FROM evaluation ev WHERE ev.emp_id=e.emp_id)
                 AND NOT EXISTS (SELECT 1 FROM salary_adjustment sa WHERE sa.emp_id=e.emp_id)""".format(
                ",".join("?" for _ in incoming)
            ), tuple(incoming)
        ).fetchall()
        candidate_ids.update(r["emp_id"] for r in legacy)

    deleted = _delete_orphan_employees(conn, candidate_ids)
    conn.commit()
    conn.close()
    return {"memberships_cleared": len(old_ids), "employees_deleted": deleted}


# ---------- Evaluation ----------
def upsert_evaluation(emp_id, fiscal_year, round_no, score_1_1, score_1_2):
    round_total = round((score_1_1 or 0) * 0.8 + (score_1_2 or 0) * 0.2, 4)
    conn = get_conn()
    conn.execute(
        """INSERT INTO evaluation(emp_id, fiscal_year, round_no, score_1_1, score_1_2, round_total)
           VALUES (?, ?, ?, ?, ?, ?)
           ON CONFLICT(emp_id, fiscal_year, round_no)
           DO UPDATE SET score_1_1=excluded.score_1_1,
                         score_1_2=excluded.score_1_2,
                         round_total=excluded.round_total""",
        (emp_id, fiscal_year, round_no, score_1_1, score_1_2, round_total),
    )
    conn.commit()
    conn.close()
    return round_total


def get_evaluations(fiscal_year):
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM evaluation WHERE fiscal_year=?", (fiscal_year,)
    ).fetchall()
    conn.close()
    result = {}
    for r in rows:
        result.setdefault(r["emp_id"], {})[r["round_no"]] = dict(r)
    return result


def get_final_score(emp_id, fiscal_year):
    conn = get_conn()
    rows = conn.execute(
        "SELECT round_total FROM evaluation WHERE emp_id=? AND fiscal_year=?",
        (emp_id, fiscal_year),
    ).fetchall()
    conn.close()
    vals = [r["round_total"] for r in rows if r["round_total"] is not None]
    if not vals:
        return None
    return round(sum(vals) / len(vals), 4)


# ---------- Salary adjustment ----------
def get_latest_salary_info(emp_id):
    """คืนเงินเดือนล่าสุดพร้อมแหล่งที่มา เพื่อไม่ให้ UI ทำให้ผู้ใช้เข้าใจว่าเป็นเงินเดือนของปีใดโดยไม่บอก"""
    conn = get_conn()
    row = conn.execute(
        """SELECT salary_after, fiscal_year FROM salary_adjustment
           WHERE emp_id=? ORDER BY fiscal_year DESC LIMIT 1""",
        (emp_id,),
    ).fetchone()
    conn.close()
    if row and row["salary_after"] is not None:
        return {
            "amount": row["salary_after"],
            "fiscal_year": row["fiscal_year"],
            "source": "salary_adjustment",
        }
    emp = get_employee(emp_id)
    return {
        "amount": emp["base_salary"] if emp else 0,
        "fiscal_year": None,
        "source": "base_salary",
    }


def get_salary_before(emp_id, fiscal_year, ignore_opening=False):
    """เงินเดือนก่อนเลื่อนของปีนี้: เงินเดือนตั้งต้นจากไฟล์ของปีนี้ (ถ้าเลือกใช้ตอนนำเข้า) >
    เงินเดือนหลังเลื่อนของปีก่อนที่บันทึกไว้ > เงินเดือนในไฟล์ของปีนี้หรือปีก่อนหน้าที่ใกล้ที่สุด > base_salary"""
    conn = get_conn()
    if not ignore_opening:
        opening = conn.execute("SELECT amount FROM salary_opening WHERE emp_id=? AND fiscal_year=?",
                               (emp_id, fiscal_year)).fetchone()
        if opening:
            conn.close()
            return opening["amount"]
    row = conn.execute(
        """SELECT salary_after FROM salary_adjustment
           WHERE emp_id=? AND fiscal_year < ?
           ORDER BY fiscal_year DESC LIMIT 1""",
        (emp_id, fiscal_year),
    ).fetchone()
    imported = conn.execute(
        "SELECT amount FROM salary_import WHERE emp_id=? AND fiscal_year<=? ORDER BY fiscal_year DESC LIMIT 1",
        (emp_id, fiscal_year)).fetchone()
    conn.close()
    if row and row["salary_after"] is not None:
        return row["salary_after"]
    if imported:
        return imported["amount"]
    emp = get_employee(emp_id)
    return emp["base_salary"] if emp else 0


def save_salary_adjustment(emp_id, fiscal_year, salary_before, eligible,
                            final_score, percent_increase, amount_increase,
                            salary_after, remark="", carry_added=0, carry_paid=0,
                            capped_shortfall=0, amount_before_cap=None, percent_before_cap=None,
                            carry_in=None):
    shortfall = float(capped_shortfall or 0)
    conn = get_conn()
    conn.execute(
        """INSERT INTO salary_adjustment(emp_id, fiscal_year, salary_before, eligible,
           final_score, percent_increase, amount_increase, salary_after, remark,
           carry_added, carry_paid, capped_shortfall, amount_before_cap, percent_before_cap, carry_in)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(emp_id, fiscal_year)
           DO UPDATE SET salary_before=excluded.salary_before,
                         eligible=excluded.eligible,
                         final_score=excluded.final_score,
                         percent_increase=excluded.percent_increase,
                         amount_increase=excluded.amount_increase,
                         salary_after=excluded.salary_after,
                         remark=excluded.remark,
                         carry_added=excluded.carry_added,
                         carry_paid=excluded.carry_paid,
                         capped_shortfall=excluded.capped_shortfall,
                         amount_before_cap=excluded.amount_before_cap,
                         percent_before_cap=excluded.percent_before_cap,
                         carry_in=excluded.carry_in""",
        (emp_id, fiscal_year, salary_before, eligible, final_score,
         percent_increase, amount_increase, salary_after, remark,
         float(carry_added or 0), float(carry_paid or 0), shortfall,
         amount_before_cap if shortfall > 0 else None, percent_before_cap if shortfall > 0 else None,
         None if carry_in is None else float(carry_in)),
    )
    conn.commit()
    conn.close()


def get_capped_history(emp_id):
    """[v1.46.0] ประวัติรายปีที่คนนี้ติดเพดานกลุ่มงาน: ควรได้ / ได้จริง / ขาด"""
    conn = get_conn()
    rows = conn.execute(
        """SELECT fiscal_year, salary_before, amount_before_cap, percent_before_cap,
                  amount_increase, capped_shortfall
           FROM salary_adjustment WHERE emp_id=? AND COALESCE(capped_shortfall,0) > 0
           ORDER BY fiscal_year""", (emp_id,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def capped_shortfall_totals():
    """[v1.46.0] {emp_id: {"total": บาทรวมทุกปี, "years": จำนวนปีที่ติดเพดาน}} เฉพาะคนที่เคยติด"""
    conn = get_conn()
    rows = conn.execute(
        """SELECT emp_id, SUM(capped_shortfall) AS total, COUNT(*) AS years FROM salary_adjustment
           WHERE COALESCE(capped_shortfall,0) > 0 GROUP BY emp_id""").fetchall()
    conn.close()
    return {r["emp_id"]: {"total": r["total"], "years": r["years"]} for r in rows}


def set_carry_opening(emp_id, fiscal_year, amount):
    """ยอดสะสมยกมา ณ ต้นปีงบประมาณ (จากไฟล์นำเข้า) — amount None/0 = ลบทิ้ง"""
    conn = get_conn()
    if not amount:
        conn.execute("DELETE FROM carry_opening WHERE emp_id=? AND fiscal_year=?", (emp_id, fiscal_year))
    else:
        conn.execute(
            """INSERT INTO carry_opening(emp_id, fiscal_year, amount) VALUES (?, ?, ?)
               ON CONFLICT(emp_id, fiscal_year) DO UPDATE SET amount=excluded.amount""",
            (emp_id, fiscal_year, float(amount)),
        )
    conn.commit()
    conn.close()


def set_salary_opening(emp_id, fiscal_year, amount):
    """[v1.45.7] ตั้ง/ล้าง (amount=None) เงินเดือนตั้งต้นจากไฟล์ของปีนั้น"""
    conn = get_conn()
    conn.execute("DELETE FROM salary_opening WHERE emp_id=? AND fiscal_year=?", (emp_id, fiscal_year))
    if amount is not None:
        conn.execute("INSERT INTO salary_opening(emp_id, fiscal_year, amount) VALUES (?, ?, ?)",
                     (emp_id, fiscal_year, float(amount)))
    conn.commit()
    conn.close()


def set_salary_import(emp_id, fiscal_year, amount):
    """จดเงินเดือนตามไฟล์นำเข้าของปีนั้น"""
    conn = get_conn()
    conn.execute(
        """INSERT INTO salary_import(emp_id, fiscal_year, amount) VALUES (?, ?, ?)
           ON CONFLICT(emp_id, fiscal_year) DO UPDATE SET amount=excluded.amount""",
        (emp_id, fiscal_year, float(amount)))
    conn.commit()
    conn.close()


def has_saved_result_before(emp_id, fiscal_year):
    """[v1.45.7] มีผลที่บันทึกไว้ของปีก่อนหน้าไหม (ถ้ามี เงินเดือนก่อนเลื่อนจะมาจากผลนั้น ไม่ใช่จากไฟล์)"""
    conn = get_conn()
    row = conn.execute(
        "SELECT 1 FROM salary_adjustment WHERE emp_id=? AND fiscal_year<? AND salary_after IS NOT NULL LIMIT 1",
        (emp_id, fiscal_year)).fetchone()
    conn.close()
    return row is not None


def get_carry_balance(emp_id, fiscal_year, ignore_opening_of_year=False):
    """ยอดสะสมคงเหลือที่ยกเข้ามาในปีงบประมาณนี้ (ก่อนคำนวณปีนี้)

    ถ้ามียอดยกมาจากไฟล์นำเข้า (carry_opening) ของปีนี้หรือปีก่อน ใช้ฉบับล่าสุดเป็นจุดตั้งต้น แล้วบวก
    (เพิ่ม - จ่าย) ของทุกปีที่บันทึกผลไว้ตั้งแต่ปีนั้นจนถึงก่อนปีนี้ ถ้าไม่มีเลย รวมจากประวัติทั้งหมด"""
    conn = get_conn()
    opening = conn.execute(
        """SELECT fiscal_year, amount FROM carry_opening
           WHERE emp_id=? AND fiscal_year<=? ORDER BY fiscal_year DESC LIMIT 1""",
        (emp_id, fiscal_year - 1 if ignore_opening_of_year else fiscal_year),
    ).fetchone()
    start_fy = opening["fiscal_year"] if opening else -1
    base = float(opening["amount"]) if opening else 0.0
    row = conn.execute(
        """SELECT COALESCE(SUM(COALESCE(carry_added,0) - COALESCE(carry_paid,0)), 0) AS net
           FROM salary_adjustment WHERE emp_id=? AND fiscal_year>=? AND fiscal_year<?""",
        (emp_id, start_fy, fiscal_year),
    ).fetchone()
    conn.close()
    return max(0.0, round(base + float(row["net"] or 0), 2))


def has_carry_history(emp_id, before_fiscal_year):
    """[v1.44.0] คนนี้เคยมียอดสะสมในระบบก่อนปีนี้ไหม (ยอดยกมาจากไฟล์ หรือเคยเพิ่ม/จ่ายในผลที่บันทึก)"""
    conn = get_conn()
    row = conn.execute(
        """SELECT 1 FROM carry_opening WHERE emp_id=? AND fiscal_year<?
           UNION ALL
           SELECT 1 FROM salary_adjustment WHERE emp_id=? AND fiscal_year<?
             AND (COALESCE(carry_added,0) <> 0 OR COALESCE(carry_paid,0) <> 0)
           LIMIT 1""",
        (emp_id, before_fiscal_year, emp_id, before_fiscal_year),
    ).fetchone()
    conn.close()
    return row is not None


def find_stale_saved_results(fiscal_year=None):
    """ผลที่บันทึกไว้ที่เงินเดือนก่อนเลื่อน/ยอดสะสมยกเข้า ไม่ตรงกับที่ระบบจะใช้ตอนนี้แล้ว
    (เกิดเมื่อแก้/บันทึกผลปีก่อนหน้าซ้ำ หรือเปลี่ยนเงินเดือน/ยอดยกมาจากไฟล์ทีหลัง) — ไม่แก้ให้เอง แค่รายงาน
    คืน [{fiscal_year, count, people: [{emp_id, full_name, saved_salary_before, current_salary_before,
    saved_carry_in, current_carry_in}]}] เรียงตามปี · fiscal_year=None = ทุกปี"""
    conn = get_conn()
    sql = """SELECT sa.emp_id, sa.fiscal_year, sa.salary_before, sa.carry_in, e.full_name
             FROM salary_adjustment sa JOIN employee e ON e.emp_id = sa.emp_id"""
    args = ()
    if fiscal_year is not None:
        sql += " WHERE sa.fiscal_year=?"
        args = (fiscal_year,)
    rows = conn.execute(sql + " ORDER BY sa.fiscal_year, e.position_no, e.full_name", args).fetchall()
    conn.close()
    by_year = {}
    for r in rows:
        cur_salary = float(get_salary_before(r["emp_id"], r["fiscal_year"]) or 0)
        salary_diff = abs(cur_salary - float(r["salary_before"] or 0)) > 0.005
        cur_carry = None
        carry_diff = False
        if r["carry_in"] is not None:  # ผลที่บันทึกก่อนมีคอลัมน์นี้ ตรวจได้แค่เงินเดือน
            cur_carry = get_carry_balance(r["emp_id"], r["fiscal_year"])
            carry_diff = abs(cur_carry - float(r["carry_in"])) > 0.005
        if salary_diff or carry_diff:
            by_year.setdefault(r["fiscal_year"], []).append({
                "emp_id": r["emp_id"], "full_name": r["full_name"],
                "saved_salary_before": r["salary_before"], "current_salary_before": cur_salary,
                "saved_carry_in": r["carry_in"], "current_carry_in": cur_carry,
            })
    return [{"fiscal_year": fy, "count": len(p), "people": p} for fy, p in sorted(by_year.items())]


def list_saved_results_all_years():
    """ผลที่บันทึกไว้ทุกปี + ข้อมูลคน (ใช้กับไฟล์ส่งออกแบบครบถ้วน)"""
    conn = get_conn()
    rows = conn.execute(
        """SELECT sa.*, e.position_no, e.full_name, e.position_title, e.start_date, e.end_date,
                  e.job_group, d.dept_name
           FROM salary_adjustment sa
           JOIN employee e ON e.emp_id = sa.emp_id
           LEFT JOIN department d ON d.dept_id = e.dept_id
           ORDER BY sa.fiscal_year, COALESCE(d.sort_order, 1e9), d.dept_name, e.position_no, e.full_name"""
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def list_carry_openings():
    conn = get_conn()
    rows = conn.execute("SELECT emp_id, fiscal_year, amount FROM carry_opening ORDER BY emp_id, fiscal_year").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def last_saved_at_by_year():
    conn = get_conn()
    rows = conn.execute("SELECT fiscal_year, MAX(saved_at) AS saved_at FROM calculation_audit_log GROUP BY fiscal_year").fetchall()
    conn.close()
    return {r["fiscal_year"]: r["saved_at"] for r in rows}
