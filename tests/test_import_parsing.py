# -*- coding: utf-8 -*-
"""[v1.41.0] รูปแบบวันที่/ตัวเลขที่พบบ่อยในไฟล์ Excel ของหน่วยงานราชการ"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import date, datetime
from app.core.importer import _parse_date_cell as d, _parse_number as n

D = date(2020, 10, 1)
cases = {
    "1 ตุลาคม 2563": D, "1 ต.ค. 2563": D, "1 ต.ค. 63": D, "1ต.ค.63": D,
    "วันที่ ๑ ตุลาคม พ.ศ. ๒๕๖๓": D, "01/10/2563": D, "1-10-2563": D, "1.10.63": D,
    "2020-10-01": D, datetime(2563, 10, 1): D, date(2020, 10, 1): D,
    "7 กุมภาพันธ์ 2566": date(2023, 2, 7), "31 ธ.ค. 2565": date(2022, 12, 31),
    "": None, "ไม่ทราบ": None,
}
for raw, want in cases.items():
    got = d(raw)
    assert got == want, f"{raw!r}: ได้ {got} ควรเป็น {want}"
    print(f"[OK] วันที่ {raw!r} -> {got}")
for raw, want in {"18,000": 18000, "18,000 บาท": 18000, "๑๘,๐๐๐": 18000, "฿ 1,200.50": 1200.5,
                  "-": None, "": None, 15000: 15000, True: None}.items():
    assert n(raw) == want, f"{raw!r}: ได้ {n(raw)}"
    print(f"[OK] ตัวเลข {raw!r} -> {n(raw)}")
print("\n✅ ALL TESTS PASSED (IMPORT DATE/NUMBER PARSING)")
