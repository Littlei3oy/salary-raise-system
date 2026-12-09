# -*- coding: utf-8 -*-
from typing import List, Optional

from fastapi import APIRouter
from pydantic import BaseModel

from app.core import db

router = APIRouter()


class EvalRow(BaseModel):
    emp_id: int
    fiscal_year: int
    round_no: int
    score_1_1: Optional[float] = None
    score_1_2: Optional[float] = None


class EvalBatch(BaseModel):
    rows: List[EvalRow]


@router.get("")
async def get_evaluations(fiscal_year: int):
    evals = db.get_evaluations(fiscal_year)
    result = []
    for emp in db.list_employees_for_fiscal_year(fiscal_year, active_only=True):
        ev = evals.get(emp["emp_id"], {})
        r1 = ev.get(1)
        r2 = ev.get(2)
        result.append({
            "emp_id": emp["emp_id"],
            "full_name": emp["full_name"],
            "dept_name": emp["dept_name"],
            "r1_1": r1["score_1_1"] if r1 else None,
            "r1_2": r1["score_1_2"] if r1 else None,
            "r1_total": r1["round_total"] if r1 else None,
            "r2_1": r2["score_1_1"] if r2 else None,
            "r2_2": r2["score_1_2"] if r2 else None,
            "r2_total": r2["round_total"] if r2 else None,
            "final_score": db.get_final_score(emp["emp_id"], fiscal_year),
        })
    return result


@router.post("")
async def save_evaluations(body: EvalBatch):
    count = 0
    for row in body.rows:
        if row.score_1_1 is not None and row.score_1_2 is not None:
            db.upsert_evaluation(row.emp_id, row.fiscal_year, row.round_no,
                                  row.score_1_1, row.score_1_2)
            db.add_employee_to_fiscal_year(row.emp_id, row.fiscal_year, source="manual")
            count += 1
    return {"ok": True, "saved": count}
