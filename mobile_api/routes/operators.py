"""
Operators route — GET /operators

Returns list of available operators for login selection.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from fastapi import APIRouter

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from data.workshop_config import skill_matrix, operator_schedule

router = APIRouter(prefix="", tags=["operators"])


@router.get("/operators")
def get_operators() -> list[dict[str, Any]]:
    """
    Get list of all operators with their shift information.

    Returns
    -------
    List of operator dictionaries with keys:
        - id: str (operator name)
        - name: str (operator name, same as id)
        - shift_start: str (ISO timestamp)
        - shift_end: str (ISO timestamp)
        - skills: dict[str, bool] (machine type -> qualified)
    """
    # Build operator info from operator_schedule and skill_matrix
    operators_map: dict[str, dict[str, Any]] = {}

    for schedule_entry in operator_schedule:
        op_name = schedule_entry["operator"]
        if op_name not in operators_map:
            operators_map[op_name] = {
                "id": op_name,
                "name": op_name,
                "shift_start": schedule_entry["shift_start_dt"].isoformat(),
                "shift_end": schedule_entry["shift_end_dt"].isoformat(),
                "skills": skill_matrix.get(op_name, {}),
            }

    return list(operators_map.values())
