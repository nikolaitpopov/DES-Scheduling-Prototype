"""
Facts route — POST /facts

Accepts operation completion facts from operator terminals.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from mobile_api.sync import process_fact

router = APIRouter(prefix="", tags=["facts"])


class FactRequest(BaseModel):
    """Schema for operation fact submission."""
    job_id: str
    operation: str
    actual_start: int | None = None
    actual_end: int | None = None
    status: str  # "done" | "in_progress" | "defect"
    quantity_good: int = 0
    quantity_defect: int = 0
    quantity_scrap: int = 0


@router.post("/facts")
def post_fact(request: FactRequest) -> dict[str, Any]:
    """
    Record an operation fact from the shop floor.

    Parameters
    ----------
    request:
        FactRequest containing job_id, operation, actual times, status, and quantities.

    Returns
    -------
    Response dictionary with keys:
        - status: "accepted"
        - replan_triggered: bool
        - message: str
    """
    # Convert to internal ProductionFact and process
    fact_dict = request.dict()
    
    replan_triggered = process_fact(fact_dict)

    return {
        "status": "accepted",
        "replan_triggered": replan_triggered,
        "message": "Fact recorded successfully",
    }
