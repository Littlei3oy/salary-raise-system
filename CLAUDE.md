# salary-raise-system — กติกาของโปรเจกต์

ระบบคำนวณเลื่อนค่าตอบแทนพนักงานราชการ: Python/FastAPI + vanilla JS + SQLite รันในเครื่อง เปิดผ่านเบราว์เซอร์

## โครงสร้าง (เพิ่มของใหม่ให้ลงที่เดิม อย่าสร้างที่ใหม่ซ้ำ)
- `app/core/calc.py` — สูตรคำนวณทั้งหมด (ไม่รู้จัก DB/HTTP) · `allocation.py` — แบ่ง % ตามคะแนน
- `app/core/db.py` — SQL ทั้งหมด · ตารางรายปีใหม่ → เพิ่มใน `_YEAR_SCOPED_TABLES` · คอลัมน์ใหม่ → `MIGRATIONS`
- `app/core/paths.py` / `storage.py` — ที่เก็บข้อมูล (ผู้ใช้เลือกตอนเปิดครั้งแรก) ห้าม hardcode path ของฐานข้อมูล
- `app/core/updater.py` — ปุ่มอัปเดต (.exe โหลดจาก GitHub Releases ของ repo นี้ / git pull)
- repo เป็น **public** — ห้ามใส่ชื่อ/ข้อมูลพนักงานจริง เลขคำสั่ง หรือไฟล์ข้อมูลจริงในโค้ด เทส เอกสาร และข้อความ commit
- `app/core/service.py` — ประกอบ DB ↔ calc · route ห้ามมี business logic
- `app/web/routes/*` — รับ request → เรียก service/db → ตอบ
- หน้าเว็บ: แก้ที่ `app/web/static/js/src/*.js` เท่านั้น แล้วรัน `python tools/build_js.py` (app.js สร้างอัตโนมัติ)
- helper ฝั่ง JS อยู่ใน `01_helpers.js` (`api`, `toast`, `fmtMoney`, `fmtPct`, `escapeHtml`) — ใช้ของเดิม อย่าเขียนใหม่

## กติกา
- Excel ที่นำเข้าคือต้นทางข้อมูล — ไม่เพิ่มฟอร์มแก้ข้อมูลพนักงานในหน้าเว็บ
- ตัวเลขที่บันทึกแล้วห้ามเปลี่ยนเงียบ ๆ: ค่าในไฟล์ไม่ตรงกับระบบ → ถามผู้ใช้ (ดู `askMismatchPolicy`)
- ตัวเลือกใหม่ที่เปลี่ยนผลเงิน → เพิ่มเป็นตัวเลือก ค่าเริ่มต้นต้องให้ผลเหมือนเดิม และมีเทสยืนยัน
- เงินปัดขึ้นหลักสิบ (`allocation.round_up_10`) ยกเว้นตอนครอบเพดานกลุ่มงานปัดลง
- แก้บั๊ก: เขียนเทสที่ fail ก่อน แล้วค่อยแก้ · เทสใหม่ใส่ `tests/test_*.py` (สคริปต์รันตรงได้)
- ทุกการเปลี่ยนที่ผู้ใช้เห็น: bump `app/version.py` + badge ใน `index.html` + `CHANGELOG.md` (ภาษาไทย)
- ก่อน commit: `python tests/run_all.py` และ `python tools/build_js.py --check` ต้องผ่าน
- คอมเมนต์อธิบาย "ทำไม" สั้น ๆ — ไม่ต้องเล่าประวัติเวอร์ชันในโค้ด (อยู่ใน CHANGELOG แล้ว)
- หนี้ทางเทคนิคที่เจอแต่ยังไม่แก้ → จดใน `docs/TECH_DEBT.md`

## การ push
- เจ้าของ repo อนุญาตให้ commit และ push ขึ้น `main` ได้เลยโดยไม่ต้องถามซ้ำ เมื่อ `python tests/run_all.py` และ `python tools/build_js.py --check` ผ่าน (push ที่เปลี่ยน `app/version.py` = CI ปล่อยเวอร์ชันใหม่ให้ผู้ใช้ — เป็นขั้นตอนปกติของโปรเจกต์นี้)
- แก้ไฟล์/bump เวอร์ชันให้เสร็จและ commit ก่อน แล้วค่อย push แยกเป็นอีกคำสั่ง — ถ้า push ไม่ผ่าน งานที่ทำไว้ยังอยู่ครบ
- ห้าม force push และห้ามลบ branch/tag/release
