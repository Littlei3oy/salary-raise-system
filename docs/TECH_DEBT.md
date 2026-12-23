# Debt Register — salary-raise-system

ตรวจล่าสุด: 9 ธ.ค. 2569 (v1.47.2) · เครื่องมือ: vulture, pip-audit, jscpd · CI รันให้ทุก push (`.github/workflows/tests.yml`)

| ตัวชี้วัด | ค่า |
|---|---|
| โค้ดซ้ำ (jscpd, ไม่นับ app.js) | 0.5% |
| ช่องโหว่ dependency (pip-audit) | 0 |
| โค้ดตาย (vulture ≥ 61%) | 0 |

## ค้างอยู่ (เรียงตามความสำคัญ)

| ID | รายการ | ประเภท | Impact | Effort | ที่ | สถานะ |
|---|---|---|---|---|---|---|
| TD-003 | โหมดเก็บสะสม: วงเงินปีที่ชนเพดานเหลือทิ้ง + ไปหักวงเงินปีถัดไป, ยอดสะสมไม่มีเพดาน/วันหมดอายุ, คนลาออกยอดค้างตลอด | หลักการ | 4 | M | calc._pay_carry_forward | รอตัดสินกติกา |
| TD-004 | ไฟล์ใหญ่: db.py ~1,060 บรรทัด, 08_calculate_tables_matrix.js ~1,000, index.html ~1,100 | Maintainability | 3 | L | — | ทยอยแยกตอนแตะ (Boy Scout) |
| TD-005 | คอมเมนต์ติดเลขเวอร์ชัน `[v1.x]` ~140 จุด ทำให้อ่านโค้ดยาก | Readability | 2 | M | calc.py, db.py, js/src | ทยอยลบตอนแตะไฟล์ |
| TD-006 | เทสส่วนใหญ่เป็นสคริปต์ ไม่ใช่ pytest · ไม่มี coverage · เทส jsdom ไม่ได้อยู่ใน CI | Test | 3 | M | tests/ | Open |
| TD-007 | ปีงบที่เลือกไว้ไม่จำหลังเปิดโปรแกรมใหม่ แต่ขั้น 1–2 ยังขึ้นว่าเสร็จ | UX bug | 2 | S | 02_fiscal_year.js | Open |
| TD-008 | ขั้น "ตรวจข้อมูล" ไม่บอกล่วงหน้าว่าใครไม่ครบ 8 เดือน / เงินเดือนเกินเพดานแล้วกี่คน | UX | 2 | S | 05_employees.js | Open |
| TD-009 | คะแนนนำเข้าเป็นคะแนนสรุปค่าเดียว แต่หน้าคะแนนแสดง 1.1/1.2/รอบ 1–2 ซ้ำค่าเดียวกัน ดูเหมือนข้อมูลจริง | UX | 2 | S | 06_evaluations.js | Open |
| TD-018 | dependency ไม่ได้ล็อกเวอร์ชัน (`>=`) — .exe แต่ละรอบอาจได้ FastAPI/Starlette คนละรุ่น (เจอแล้ว: TestClient เปลี่ยนไปใช้ httpx2) | Build | 3 | S | requirements.txt | Open — ควรทำ lock file |
| TD-026 | server ยังไม่ตรวจยอดรวมเทียบวงเงิน / % ตามวิธีที่เลือก (หน้าเว็บกันเกินวงเงินไว้แล้ว) | Data integrity | 2 | M | service.validate_results | Open |
| TD-027 | ผลรายคนยังไม่เก็บ: ส่วนแบ่งที่ได้รับเพิ่ม, ปรับเงินเอง (manual), % สุดท้าย, เงินก่อนปัด — ไฟล์ส่งออกครบถ้วนเว้นว่าง/คิดใหม่ | Data integrity | 2 | S | salary_adjustment, full_export | Open |
| TD-028 | ยังนำเข้าไฟล์ส่งออกครบถ้วนกลับไม่ได้ (ตั้งต้นปีหน้า / กู้คืนทั้งหมด) | Feature gap | 2 | M | importer, full_export | Open |
| TD-029 | โหมดกำหนดเอง: วงเงินที่ประหยัดจากคนชนเพดานกลุ่มงานถูกแบ่งต่อเต็มจำนวน แม้ผลรวมเกินวงเงิน — ควรแบ่งไม่เกินวงเงินที่เหลือ | Data integrity | 3 | S | calc._apply_job_group_ceiling | Open |
| TD-030 | ตำแหน่งเลขที่ที่มีตัวอักษรถูกแทนด้วยเลขรันโดยไม่เตือน | Data integrity | 2 | S | importer.normalize_position_numbers | Open |
| TD-031 | `end_date` (วันสิ้นสุดสัญญา) เก็บไว้แต่ไม่ใช้ตัดสินสิทธิ์/ฐานวงเงิน | หลักการ | 3 | S | calc._eligibility | รอตัดสินกติกา |
| TD-032 | ไม่สำรองฐานข้อมูลก่อนปรับโครงสร้างหลังอัปเดตโปรแกรม | Data integrity | 3 | S | db.init_db | Open |
| TD-011 | `app.js` (ไฟล์ที่สร้างอัตโนมัติ) อยู่ใน repo ต้องคอยให้ตรงกับ src | Process | 1 | S | tools/build_js.py | ยอมรับไว้ (exe ต้องใช้) — CI ตรวจให้แล้ว |

### ช่องว่างจากมาตรฐาน local-webapp v2.3.0 (ทยอยทำ — ทำแล้ว: CMD หน้าสถานะ, single-instance + lock, watchdog/should_exit, exit code 0)

| ID | รายการ | มาตรฐาน | Impact | Effort | สถานะ |
|---|---|---|---|---|---|
| TD-019 | ยังไม่ใช่ `src/` layout + `pyproject.toml` (version ยังซ้ำใน `app/version.py` + badge ใน `index.html`) | §2, §3.3 | 2 | M | Open |
| TD-020 | ไม่มี lock file (uv.lock / requirements.lock.txt) — รวมกับ TD-018 | §3.1 | 3 | S | Open |
| TD-021 | ไม่มี ruff / mypy / pre-commit / coverage ใน CI | §13-14 | 2 | M | Open |
| TD-022 | API ยังไม่มี prefix `/api/v1`, error ยังไม่เป็น RFC 9457, ไม่มี `/healthz` | §9 | 2 | M | Open |
| TD-023 | ไม่มี Host/Origin guard และ session token ฝั่งหน้าเว็บ (shutdown มี token แล้ว) | §8 S2-S3a | 3 | S | Open |
| TD-024 | log ยังไม่เป็น RotatingFileHandler + structured | §11 | 1 | S | Open |
| TD-025 | ใช้ PyInstaller `--onefile` (มาตรฐานแนะนำ `--onedir` เสถียร/เปิดเร็วกว่า แต่ปุ่มอัปเดตต้องแทนทั้งโฟลเดอร์) | §16.2 | 1 | M | ยอมรับไว้ |

## ปิดแล้ว

| ID | รายการ | ปิดใน |
|---|---|---|
| TD-012 | เงินเดือนในไฟล์ปีใหม่ถูกเมินเงียบ ๆ | v1.45.7 |
| TD-013 | ตั้งค่า `max_topup_percent` ถูกส่งต่อไปทุกที่แต่ engine ไม่ใช้ (ค่าหลอก) | v1.47.2 |
| TD-014 | โค้ดลบข้อมูลรายปีซ้ำ 2 ชุด (ลบปี / นำเข้าแทนที่ปี) — เพิ่มตารางใหม่ต้องจำแก้ 2 ที่ | v1.47.2 |
| TD-015 | โค้ดตาย: `list_saved_results`, `ALL_FIELDS`, `fallback_note` ฯลฯ | v1.47.2 |
| TD-016 | ไม่มี CI — ตอนนี้เทส/ตรวจโค้ดตาย/ช่องโหว่ ทุก push | v1.47.2 |
| TD-001 | แก้ผลปีเก่าแล้วปีหลังไม่อัปเดต — ตอนนี้เตือน + ให้คำนวณใหม่ (ไม่แก้เอง) | v1.50.0 |
| TD-002 | server ไม่ตรวจตัวเลขก่อนบันทึก — ตรวจความสอดคล้องรายคนแล้ว (ยังไม่ตรวจยอดรวมเทียบวงเงิน → TD-026) | v1.50.0 |
| TD-010 | ข้อความท้ายหน้านำเข้ายังชวน "เพิ่มทีละคน" ทั้งที่เอาฟอร์มออกแล้ว | v1.47.2 |
| TD-017 | ไม่มีไฟล์กติกาโปรเจกต์ให้ AI อ่าน — เพิ่ม `CLAUDE.md` | v1.47.2 |
