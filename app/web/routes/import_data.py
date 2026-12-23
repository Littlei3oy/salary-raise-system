# -*- coding: utf-8 -*-
import json
from typing import Dict, List, Optional

from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from pydantic import BaseModel

from app.core import db, importer, storage

router = APIRouter()


@router.post("/preview")
async def preview_import(file: UploadFile = File(...), sheet_name: Optional[str] = Form(None)):
    """
    ขั้นตอนที่ 1: อ่านไฟล์ + เดา mapping คอลัมน์ให้ดูก่อน ยังไม่บันทึกอะไรลงฐานข้อมูล
    หน้าเว็บเอาผลนี้ไปโชว์ dropdown ให้ผู้ใช้ยืนยัน/แก้ mapping ก่อนกด "นำเข้าจริง"
    """
    content = await file.read()
    mapping = db.get_import_mapping()
    try:
        result = importer.preview_workbook(content, sheet_name=sheet_name, field_patterns=mapping)
    except Exception as exc:
        raise HTTPException(400, f"อ่านไฟล์ไม่สำเร็จ: {exc}")
    result["field_labels"] = importer.FIELD_LABELS
    sy = result.get("sheet_year") or {}
    result["fiscal_year_exists"] = bool(sy.get("fiscal_year_be") and db.fiscal_year_has_data(sy.get("fiscal_year_be")))
    result["core_fields"] = importer.CORE_FIELDS
    result["optional_fields"] = importer.OPTIONAL_FIELDS
    return result


@router.post("/excel")
async def import_excel(
    file: UploadFile = File(...),
    header_row_index: int = Form(...),
    column_map: str = Form(...),  # JSON string {field: column_index}
    sheet_name: Optional[str] = Form(None),
    fiscal_year: Optional[int] = Form(None),
    fiscal_year_era: Optional[str] = Form(None),
    # [v1.44.0] ยอดสะสมในไฟล์ไม่ตรงกับยอดในระบบ: "system" (ค่าเริ่มต้น) ใช้ยอดในระบบ / "file" ใช้ค่าจากไฟล์
    carry_policy: Optional[str] = Form("system"),
    # [v1.45.7] เงินเดือนในไฟล์ไม่ตรงกับเงินเดือนหลังเลื่อนของปีก่อนที่บันทึกไว้: "system" / "file"
    salary_policy: Optional[str] = Form("system"),
):
    """ขั้นตอนที่ 2: นำเข้าจริงด้วย mapping ที่ผู้ใช้ยืนยัน/แก้ไขแล้วจากหน้า preview"""
    content = await file.read()
    source_fiscal_year = fiscal_year
    if fiscal_year is not None:
        era = (fiscal_year_era or "").upper()
        if era not in {"BE", "AD"}:
            raise HTTPException(400, "กรุณาระบุว่าปีในไฟล์เป็น พ.ศ. หรือ ค.ศ.")
        if era == "BE":
            if not 2400 <= fiscal_year <= 3000:
                raise HTTPException(400, "ปี พ.ศ. ต้องอยู่ในช่วง 2400-3000")
        else:
            if not 1900 <= fiscal_year <= 2200:
                raise HTTPException(400, "ปี ค.ศ. ต้องอยู่ในช่วง 1900-2200")
            fiscal_year = fiscal_year + 543
    try:
        columns = {k: int(v) for k, v in json.loads(column_map).items()}
    except (ValueError, TypeError) as exc:
        raise HTTPException(400, f"รูปแบบ column_map ไม่ถูกต้อง: {exc}")

    try:
        result = importer.parse_with_explicit_columns(
            content, header_row_index, columns, sheet_name=sheet_name
        )
    except Exception as exc:
        raise HTTPException(400, f"อ่านไฟล์ไม่สำเร็จ: {exc}")

    # ตรวจให้จบก่อนแตะฐานข้อมูล: ไฟล์ที่นำเข้าไม่ได้ ต้องไม่ลบข้อมูลเดิมของปีนั้น
    message = None
    if not result["rows"]:
        message = "ไม่พบข้อมูลที่นำเข้าได้ในไฟล์นี้ — ยังไม่ได้เปลี่ยนข้อมูลใด ๆ"
        if result["skipped_rows"]:
            message += ": " + _short_list(
                [f"{s['full_name']} ({', '.join(s['reasons'])})" for s in result["skipped_rows"]])
    else:
        errors = importer.find_data_errors(result["rows"])
        if errors:
            message = "แก้ในไฟล์ Excel ก่อน — ยังไม่ได้เปลี่ยนข้อมูลใด ๆ: " + _short_list(errors)
    if message:
        return {
            "ok": False,
            "message": message,
            "warnings": result["warnings"],
            "sheet_used": result["sheet_used"],
        }

    backup_file = None
    if fiscal_year and db.fiscal_year_has_data(fiscal_year):
        try:
            backup_file = storage.backup_before_import(fiscal_year)
        except storage.StorageError as exc:
            raise HTTPException(400, str(exc))
    try:
        with db.transaction():
            out = _write_import(result, fiscal_year, source_fiscal_year, fiscal_year_era,
                                carry_policy, salary_policy)
    except Exception as exc:
        raise HTTPException(500, f"นำเข้าไม่สำเร็จ ข้อมูลเดิมยังอยู่ครบ: {exc}")
    return {**out, "backup_file": backup_file}


def _short_list(items, limit=10):
    more = f" …และอีก {len(items) - limit} รายการ" if len(items) > limit else ""
    return "; ".join(items[:limit]) + more


def _write_import(result, fiscal_year, source_fiscal_year, fiscal_year_era, carry_policy, salary_policy):
    """เขียนข้อมูลที่ตรวจผ่านแล้วลงฐานข้อมูล (เรียกใน db.transaction() เท่านั้น)"""

    # นำเข้าปีเดิม = Replace ทั้งชุดของปีนั้น ไม่ใช่ append/update ปนกับของเก่า
    # ล้างเฉพาะข้อมูลที่ผูกกับปีนั้น และลบ employee ทดสอบ/กำพร้าที่ไม่มีประวัติปีอื่น
    # ไม่แตะ settings ของปี เพื่อรักษา snapshot หลักเกณฑ์ที่ผู้ใช้ตั้งไว้แล้ว
    replace_info = {"memberships_cleared": 0, "employees_deleted": 0}
    was_replace = bool(fiscal_year and db.fiscal_year_has_data(fiscal_year))
    if fiscal_year:
        # ไฟล์ไม่มีคอลัมน์เงินเดือน: ใช้ค่าเดิมในระบบ (จำไว้ก่อน เพราะการแทนที่ปีอาจลบพนักงานแล้วสร้างใหม่)
        for row in result["rows"]:
            known = db.find_employee_by_name(row["full_name"]) if row["salary"] is None else None
            if known:
                row["salary"] = db.get_salary_before(known["emp_id"], fiscal_year)
    if was_replace:
        replace_info = db.replace_fiscal_year_data(
            fiscal_year, incoming_names=[r.get("full_name") for r in result["rows"]]
        )

    created = updated = dept_created = scores_imported = carry_imported = 0
    carry_mismatches = []
    salary_mismatches = []  # [v1.45.7]
    details = []
    existing_depts = {d["dept_name"] for d in db.list_departments()}

    # position_no ต้องไม่ซ้ำกันทั้งชุดข้อมูลในระบบด้วย ไม่ใช่แค่ไม่ซ้ำในไฟล์
    # หากไฟล์มี 7 ซ้ำกัน ระบบจะให้คนแรกเป็น 7 และคนถัดไปเป็น 8 (หรือเลขถัดไปที่ว่าง)
    existing_position_nos = {
        str(e.get("position_no")).strip()
        for e in db.list_employees()
        if e.get("position_no") not in (None, "")
    }
    assigned_position_nos = set()

    def allocate_position_no(requested, current_existing=None, full_name=""):
        text = str(requested or "").strip()
        try:
            candidate = int(float(text)) if text else 1
        except (ValueError, TypeError):
            candidate = 1
        candidate = max(candidate, 1)
        bumped = False
        while str(candidate) in assigned_position_nos or (
            str(candidate) in existing_position_nos and str(candidate) != str(current_existing or "").strip()
        ):
            candidate += 1
            bumped = True
        assigned_position_nos.add(str(candidate))
        if bumped and text:
            # ตำแหน่งเลขที่ในไฟล์ต้นฉบับซ้ำกับคนอื่น (ในไฟล์เดียวกัน หรือกับที่มีอยู่ในระบบแล้ว) — ระบบขยับ
            # เลขให้อัตโนมัติแทนที่จะปล่อยให้ซ้ำเงียบๆ แต่ต้องแจ้งเตือนให้เห็นด้วย ไม่งั้นดูเหมือนระบบ
            # "ไม่รู้" ว่ามีเลขซ้ำอยู่ทั้งที่จริงๆ จัดการให้แล้ว — ขึ้นต้นด้วย "ℹ️" ไม่ใช่ "⚠️" เพราะจัดการ
            # ให้เรียบร้อยแล้ว ไม่ใช่ปัญหาที่ทำให้นำเข้าไม่สำเร็จ (เทียบ importer.py: normalize_position_numbers)
            result["warnings"].append(
                f'ℹ️ ตำแหน่งเลขที่ "{text}" ซ้ำ ({full_name or "แถวนี้"}) — ระบบขยับให้เป็น "{candidate}" แทนให้แล้ว '
                f"ตรวจสอบว่าตรงกับที่ตั้งใจไว้หรือไม่"
            )
        return str(candidate)

    # v1.38.15: ทำ mapping "กลุ่มงาน" จากข้อความในไฟล์ (เช่น "บริการ") ไปเป็น id ภายใน (เช่น "service")
    # ที่ตารางอัตราเงินเดือนกลุ่มงาน (หน้าตั้งค่า) ใช้อยู่แล้ว — เทียบด้วยข้อความ label ตรงๆ (ตัด
    # ช่องว่างหัวท้าย) กับ label ที่ตั้งไว้จริงของปีงบนั้น ไม่ใช่ label ค่าเริ่มต้นเสมอไป เพราะผู้ใช้แก้
    # label เองได้ที่หน้าตั้งค่า ถ้าจับคู่ไม่ได้ (พิมพ์มาไม่ตรงกับ label ไหนเลย) ปล่อยว่างไว้ ไม่เดา —
    # เก็บ label ที่จับคู่ไม่ได้ไว้เตือนรวมท้ายสุด กันสแปม warning ทีละแถว
    job_group_ranges = (
        db.get_effective_settings(fiscal_year).get("job_group_salary_ranges", db.DEFAULT_JOB_GROUP_SALARY_RANGES)
        if fiscal_year else db.DEFAULT_JOB_GROUP_SALARY_RANGES
    )
    job_group_label_to_id = {str(r.get("label", "")).strip(): r.get("id", "") for r in job_group_ranges}
    unmatched_job_group_labels = set()

    # v1.38.18: ถ้าไฟล์ไม่มีคอลัมน์ "กลุ่มงาน" เลย (หรือช่องนั้นว่างเฉพาะแถว) ลองเดาจาก "ตำแหน่ง" แทน
    # โดยเทียบกับแผนที่ position_job_group_map ที่ตั้งไว้ในแท็บ "หน่วยงาน/กลุ่มงาน" — ยังคงกฎเดิมคือ
    # ถ้าเดาไม่ได้เลยก็ปล่อยว่างไว้ ไม่บังคับเดามั่ว
    position_job_group_map = db.get_position_job_group_map()

    def resolve_job_group(raw_text, position_title="", fallback=""):
        text = str(raw_text or "").strip()
        if not text:
            guessed = position_job_group_map.get(str(position_title or "").strip())
            return guessed or fallback
        gid = job_group_label_to_id.get(text)
        if gid is None:
            unmatched_job_group_labels.add(text)
            return fallback
        return gid

    for row in result["rows"]:
        dept_id = None
        if row["dept_name"]:
            is_new_dept = row["dept_name"] not in existing_depts
            dept_id = db.get_or_create_department(row["dept_name"])
            if is_new_dept:
                dept_created += 1
                existing_depts.add(row["dept_name"])

        existing = db.find_employee_by_name(row["full_name"])
        start_date_iso = row["start_date"].isoformat() if row["start_date"] else None
        end_date_iso = row["end_date"].isoformat() if row["end_date"] else None
        requested_position_no = row["position_no"]
        if requested_position_no:
            row["position_no"] = allocate_position_no(
                requested_position_no,
                existing.get("position_no") if existing else None,
                row.get("full_name", ""),
            )
        elif existing:
            row["position_no"] = existing.get("position_no") or ""

        if existing:
            job_group_id = resolve_job_group(row.get("job_group"), row.get("position_title"), existing.get("job_group") or "")
            db.update_employee(
                existing["emp_id"],
                row["position_no"] or existing["position_no"],
                row["full_name"],
                row["position_title"] or existing["position_title"],
                dept_id if dept_id is not None else existing["dept_id"],
                start_date_iso or existing["start_date"],
                end_date_iso or existing["end_date"],
                row["salary"] if row["salary"] is not None else existing["base_salary"],
                job_group=job_group_id,
            )
            emp_id = existing["emp_id"]
            updated += 1
            action = "updated"
        else:
            job_group_id = resolve_job_group(row.get("job_group"), row.get("position_title"))
            emp_id = db.add_employee(
                row["position_no"], row["full_name"], row["position_title"],
                dept_id, start_date_iso, end_date_iso, row["salary"] or 0,
                job_group=job_group_id,
            )
            created += 1
            action = "created"

        if fiscal_year:
            db.add_employee_to_fiscal_year(emp_id, fiscal_year, source="import")

        if fiscal_year:
            # [v1.45.7] คนที่มีผลปีก่อนบันทึกไว้ เงินเดือนก่อนเลื่อนมาจากผลนั้น ไม่ใช่จาก "ค่าตอบแทน" ในไฟล์
            # ถ้าไม่ตรงกัน: ค่าเริ่มต้นใช้ผลปีก่อน + เตือน / เลือก "file" = ตั้งเงินเดือนตั้งต้นของปีนี้ตามไฟล์
            db.set_salary_opening(emp_id, fiscal_year, None)
            if row.get("salary") is not None:
                db.set_salary_import(emp_id, fiscal_year, row["salary"])
            if row.get("salary") is not None and db.has_saved_result_before(emp_id, fiscal_year):
                sys_sal = float(db.get_salary_before(emp_id, fiscal_year) or 0)
                file_sal = float(row["salary"])
                if abs(file_sal - sys_sal) >= 1:
                    if salary_policy == "file":
                        db.set_salary_opening(emp_id, fiscal_year, file_sal)
                    else:
                        salary_mismatches.append(
                            f"{row['full_name']}: ไฟล์ {file_sal:,.0f} / ผลปีก่อน {sys_sal:,.0f}")

        if fiscal_year and row.get("carry_in") is not None:
            # [v1.42.0] คอลัมน์ "ยอดสะสม" (ไม่บังคับ) = ยอดยกมา ณ ต้นปีที่นำเข้า ไม่มีคอลัมน์ = ไม่แตะ
            # [v1.44.0] ถ้าคนนี้มีประวัติยอดสะสมในระบบแล้ว และค่าในไฟล์ไม่ตรง -> ไม่เขียนทับเงียบ ๆ
            file_val = max(0.0, row["carry_in"])
            sys_val = db.get_carry_balance(emp_id, fiscal_year)
            if abs(file_val - sys_val) < 1:
                pass  # ตรงกัน ไม่ต้องตั้งยอดยกมาซ้ำ
            elif db.has_carry_history(emp_id, fiscal_year) and carry_policy != "file":
                carry_mismatches.append(f"{row['full_name']}: ไฟล์ {file_val:,.0f} / ระบบ {sys_val:,.0f}")
            else:
                db.set_carry_opening(emp_id, fiscal_year, file_val)
                carry_imported += 1

        score_imported = False
        if row["score"] is not None and fiscal_year:
            # เก็บคะแนนดิบทั้ง 1.1 และ 1.2 เท่ากับคะแนนที่นำเข้า ทั้ง 2 รอบ เพื่อให้สูตร
            # รวม = 1.1*0.8 + 1.2*0.2 แล้วเฉลี่ย 2 รอบ ได้ผลลัพธ์เท่ากับคะแนน "สรุปรวม" ที่นำเข้าเป๊ะ
            # (เชื่อค่าที่หน่วยงานคำนวณมาแล้วตรงๆ ไม่คำนวณซ้ำเอง — สำคัญมากสำหรับกรณีบรรจุกลางปี
            # ที่ค่าเฉลี่ยธรรมดาจะผิด)
            db.upsert_evaluation(emp_id, fiscal_year, 1, row["score"], row["score"])
            db.upsert_evaluation(emp_id, fiscal_year, 2, row["score"], row["score"])
            scores_imported += 1
            score_imported = True

        details.append({
            "full_name": row["full_name"], "action": action,
            "position_no": row["position_no"],
            "dept_name": row["dept_name"], "score_imported": score_imported,
        })

    settings_initialized = False
    if fiscal_year:
        # เมื่อ Import ระบุปีได้แล้ว ปีนั้นถือว่าเป็น working context ที่รู้จักแน่นอน
        # ถ้ายังไม่มี snapshot ให้สร้างจากค่ามาตรฐานทันที เพื่อไม่ให้ User ต้องเข้า Settings
        # แล้วพบสถานะ "ยังไม่ได้ตั้งค่า" ทั้งที่ระบบรู้ปีจากไฟล์แล้ว
        settings_initialized = db.initialize_fiscal_year_settings_from_defaults(fiscal_year)

    if salary_mismatches:
        result["warnings"].append(
            f"⚠️ เงินเดือนในไฟล์ไม่ตรงกับเงินเดือนหลังเลื่อนของปีก่อน {len(salary_mismatches)} คน — "
            "ใช้ผลปีก่อนไว้: " + "; ".join(salary_mismatches[:10]) + (" …" if len(salary_mismatches) > 10 else "")
            + " — ถ้าค่าในไฟล์ถูกต้อง ให้นำเข้าใหม่แล้วเลือก \"ใช้ค่าในไฟล์\""
        )

    if carry_mismatches:
        result["warnings"].append(
            f"⚠️ ยอดสะสมในไฟล์ไม่ตรงกับในระบบ {len(carry_mismatches)} คน — ใช้ยอดในระบบไว้ ไม่ได้เขียนทับ: "
            + "; ".join(carry_mismatches[:10]) + (" …" if len(carry_mismatches) > 10 else "")
            + " — ถ้าค่าในไฟล์ถูกต้อง ให้นำเข้าใหม่โดยติ๊ก \"ใช้ยอดสะสมจากไฟล์\""
        )

    if unmatched_job_group_labels:
        labels_text = ", ".join(f'"{x}"' for x in sorted(unmatched_job_group_labels))
        result["warnings"].append(
            f"⚠️ ข้อความ \"กลุ่มงาน\" ในไฟล์ {len(unmatched_job_group_labels)} แบบ ไม่ตรงกับกลุ่มงานที่ตั้งไว้"
            f" (หน้าตั้งค่า): {labels_text} — คนที่กลุ่มงานเป็นข้อความเหล่านี้จะถูกปล่อยว่างไว้"
            f" ตรวจสอบว่าพิมพ์ตรงกับชื่อกลุ่มงานในหน้าตั้งค่าเป๊ะหรือไม่"
        )

    return {
        "ok": True,
        "sheet_used": result["sheet_used"],
        "source_fiscal_year": source_fiscal_year,
        "fiscal_year_era": (fiscal_year_era or "").upper() or None,
        "fiscal_year": fiscal_year,
        "rows_processed": len(result["rows"]),
        "employees_created": created,
        "employees_updated": updated,
        "departments_created": dept_created,
        "scores_imported": scores_imported,
        "carry_imported": carry_imported,
        "settings_initialized": settings_initialized,
        "replace_mode": was_replace,
        "replaced_memberships": replace_info["memberships_cleared"],
        "employees_deleted_from_replaced_year": replace_info["employees_deleted"],
        "skipped_rows": result["skipped_rows"],
        "warnings": result["warnings"],
        "details": details,
    }


# ---------- Column-mapping configuration (ไม่ hard code — ปรับได้จากหน้าตั้งค่า) ----------

class MappingIn(BaseModel):
    mapping: Dict[str, List[str]]


@router.get("/mapping")
async def get_mapping():
    return {
        "mapping": db.get_import_mapping(),
        "core_fields": importer.CORE_FIELDS,
        "optional_fields": importer.OPTIONAL_FIELDS,
        "field_labels": importer.FIELD_LABELS,
    }


@router.post("/mapping")
async def save_mapping(body: MappingIn):
    for field, patterns in body.mapping.items():
        if not isinstance(patterns, list) or not all(isinstance(p, str) for p in patterns):
            raise HTTPException(400, f"รูปแบบ mapping ของฟิลด์ {field} ไม่ถูกต้อง")
    db.set_import_mapping(body.mapping)
    return {"ok": True, "mapping": body.mapping}


@router.post("/mapping/reset")
async def reset_mapping():
    mapping = db.reset_import_mapping()
    return {"ok": True, "mapping": mapping}


# ---------- [v1.44.0] แม่แบบไฟล์นำเข้า / ไฟล์ตั้งต้นปีถัดไป ----------
from fastapi.responses import Response  # noqa: E402
from urllib.parse import quote  # noqa: E402
from app.core import import_template  # noqa: E402

_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _xlsx_response(data, filename):
    return Response(data, media_type=_XLSX, headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"})


@router.get("/template")
async def download_template():
    """แม่แบบเปล่าพร้อมแถวตัวอย่าง"""
    return _xlsx_response(import_template.build_template(), "แม่แบบนำเข้า.xlsx")



# ---------- [v1.45.5] ตรวจยอดสะสมในไฟล์เทียบกับในระบบ ก่อนนำเข้าจริง ----------
@router.post("/carry-check")
async def carry_check(
    file: UploadFile = File(...),
    header_row_index: int = Form(...),
    column_map: str = Form(...),
    sheet_name: Optional[str] = Form(None),
    fiscal_year: Optional[int] = Form(None),
    fiscal_year_era: Optional[str] = Form(None),
):
    """ตรวจไฟล์ก่อนนำเข้าจริง — ไม่บันทึกอะไรลงฐานข้อมูล หน้าเว็บใช้ถามผู้ใช้ว่าจะใช้ค่าไหน
    - mismatches: ยอดสะสมในไฟล์ไม่ตรงกับยอดที่ระบบคิดไว้ (เฉพาะคนที่มีประวัติยอดสะสมแล้ว)
    - salary_mismatches [v1.45.7]: ค่าตอบแทนในไฟล์ไม่ตรงกับเงินเดือนหลังเลื่อนของปีก่อน (เฉพาะคนที่มีผลปีก่อน)"""
    empty = {"mismatches": [], "salary_mismatches": []}
    if fiscal_year is None:
        return empty
    if (fiscal_year_era or "").upper() == "AD":
        fiscal_year += 543
    try:
        columns = {k: int(v) for k, v in json.loads(column_map).items()}
        result = importer.parse_with_explicit_columns(
            await file.read(), header_row_index, columns, sheet_name=sheet_name)
    except Exception:
        return empty
    carry_out, salary_out = [], []
    for row in result["rows"]:
        emp = db.find_employee_by_name(row["full_name"])
        if not emp:
            continue
        emp_id = emp["emp_id"]
        if row.get("carry_in") is not None and db.has_carry_history(emp_id, fiscal_year):
            file_val = max(0.0, row["carry_in"])
            sys_val = db.get_carry_balance(emp_id, fiscal_year, ignore_opening_of_year=True)
            if abs(file_val - sys_val) >= 1:
                carry_out.append({"full_name": row["full_name"], "file": file_val, "system": sys_val})
        if row.get("salary") is not None and db.has_saved_result_before(emp_id, fiscal_year):
            file_sal = float(row["salary"])
            sys_sal = float(db.get_salary_before(emp_id, fiscal_year, ignore_opening=True) or 0)
            if abs(file_sal - sys_sal) >= 1:
                salary_out.append({"full_name": row["full_name"], "file": file_sal, "system": sys_sal})
    return {"mismatches": carry_out, "salary_mismatches": salary_out}
