"""
Tasks route — GET /tasks

Returns list of scheduled tasks for a specific operator.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Query

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from data.workshop_config import PLANNING_START

router = APIRouter(prefix="", tags=["tasks"])

# Global schedule cache (populated by sync module or manually)
_schedule_cache: dict[tuple[str, str], tuple[str, int, int, str]] = {}


def set_schedule(schedule: dict[tuple[str, str], tuple[str, int, int, str]]) -> None:
    """
    Update the cached schedule used by the tasks endpoint.

    Parameters
    ----------
    schedule:
        APS schedule with operator assignments:
        {(job_id, op): (machine, start_min, end_min, operator)}
    """
    global _schedule_cache
    _schedule_cache = schedule


@router.get("/tasks")
def get_tasks(operator_id: str = Query(..., description="Operator name/ID")) -> list[dict[str, Any]]:
    """
    Get list of tasks assigned to a specific operator.

    Parameters
    ----------
    operator_id:
        The operator's name (e.g., "Иванов И.И.").

    Returns
    -------
    List of task dictionaries with keys:
        - job_id: str
        - operation: str
        - machine: str
        - planned_start: int (minutes from planning start)
        - planned_end: int (minutes from planning start)
        - planned_start_iso: str (ISO timestamp)
        - planned_end_iso: str (ISO timestamp)
        - status: str ("waiting" | "in_progress" | "done")

    Notes
    -----
    Status is always "waiting" in this simplified version.
    A production implementation would track actual progress via facts.
    """
    tasks: list[dict[str, Any]] = []

    for (job_id, op), (machine, start, end, operator) in _schedule_cache.items():
        if operator == operator_id:
            start_dt = PLANNING_START.replace(microsecond=0) + __import__("datetime").timedelta(minutes=start)
            end_dt = PLANNING_START.replace(microsecond=0) + __import__("datetime").timedelta(minutes=end)

            tasks.append({
                "job_id": job_id,
                "operation": op,
                "machine": machine,
                "planned_start": start,
                "planned_end": end,
                "planned_start_iso": start_dt.isoformat(),
                "planned_end_iso": end_dt.isoformat(),
                "status": "waiting",
            })

    # Sort by planned start time
    tasks.sort(key=lambda t: t["planned_start"])

    return tasks
