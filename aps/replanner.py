"""
APS Replanner — deviation detection and schedule adjustment.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from aps.scheduler import solve_aps


@dataclass
class ProductionFact:
    """Actual production event from the shop floor."""
    job_id: str
    operation: str
    actual_start: int | None  # minutes from planning start
    actual_end: int | None    # minutes from planning start
    status: Literal["done", "in_progress", "defect"]


@dataclass
class Deviation:
    """Detected deviation from planned schedule."""
    job_id: str
    operation: str
    planned_start: int
    actual_start: int
    deviation_minutes: int
    severity: Literal["minor", "major", "critical"]


def detect_deviations(
    schedule: dict[tuple[str, str], tuple[str, int, int]],
    facts: list[ProductionFact],
    threshold_minutes: int = 15,
) -> list[Deviation]:
    """
    Compare actual facts against planned schedule to detect deviations.

    Parameters
    ----------
    schedule:
        Planned schedule from solver.
    facts:
        Actual production events from shop floor.
    threshold_minutes:
        Minimum deviation to report (minutes).

    Returns
    -------
    List of detected deviations.
    """
    deviations: list[Deviation] = []

    for fact in facts:
        key = (fact.job_id, fact.operation)
        if key not in schedule:
            continue  # Unknown operation

        _, planned_start, planned_end = schedule[key]

        if fact.actual_start is not None:
            dev = fact.actual_start - planned_start
            if abs(dev) >= threshold_minutes:
                # Classify severity
                if abs(dev) < 30:
                    severity = "minor"
                elif abs(dev) < 60:
                    severity = "major"
                else:
                    severity = "critical"

                deviations.append(Deviation(
                    job_id=fact.job_id,
                    operation=fact.operation,
                    planned_start=planned_start,
                    actual_start=fact.actual_start,
                    deviation_minutes=dev,
                    severity=severity,
                ))

    return deviations


def replan(
    original_schedule: dict[tuple[str, str], tuple[str, int, int]],
    facts: list[ProductionFact],
    objective: Literal["makespan", "tardiness"] = "makespan",
    current_time: int = 0,
) -> dict[tuple[str, str], tuple[str, int, int]]:
    """
    Generate a new schedule based on current state and remaining operations.

    Parameters
    ----------
    original_schedule:
        The original planned schedule.
    facts:
        Production facts (completed operations).
    objective:
        Optimization objective for replanning.
    current_time:
        Current simulation time (minutes from planning start).

    Returns
    -------
    New schedule incorporating completed operations and replanning the rest.

    Notes
    -----
    This is a simplified replanner. A production implementation would:
      - Fix start/end times for completed operations
      - Add "current_time" constraints for in-progress operations
      - Potentially modify the problem data (remove completed jobs)
      - Consider material availability changes

    For this prototype, we just re-solve from scratch and return the result.
    """
    # In a real implementation, we would:
    # 1. Identify completed operations from facts
    # 2. Build a modified problem with fixed variables for completed ops
    # 3. Solve only for remaining operations with current_time constraints

    # For simplicity, we re-solve the entire problem
    # (This works because the solver is fast enough for our small problem size)
    
    print(f"\n--- Replanning from time {current_time} ---")
    print(f"  Completed operations: {len([f for f in facts if f.status == 'done'])}")
    print(f"  In-progress: {len([f for f in facts if f.status == 'in_progress'])}")
    
    # Re-solve with the same objective
    solution = solve_aps(objective=objective)
    
    if solution["status"] in ("OPTIMAL", "FEASIBLE"):
        # Extract schedule in the format expected by caller
        # (without operator assignment for compatibility)
        schedule_no_operator = {
            (job, op): (machine, start, end)
            for (job, op), (machine, start, end, operator) in solution["schedule"].items()
        }
        return schedule_no_operator
    else:
        # Replanning failed, return original schedule
        print(f"  Warning: Replanning failed with status {solution['status']}")
        return original_schedule


def should_replan(deviations: list[Deviation], threshold: str = "major") -> bool:
    """
    Determine if replanning is necessary based on deviations.

    Parameters
    ----------
    deviations:
        List of detected deviations.
    threshold:
        Trigger level: "minor" | "major" | "critical"

    Returns
    -------
    True if replanning should be triggered.
    """
    severity_rank = {"minor": 1, "major": 2, "critical": 3}
    threshold_rank = severity_rank[threshold]

    for dev in deviations:
        if severity_rank[dev.severity] >= threshold_rank:
            return True

    return False
