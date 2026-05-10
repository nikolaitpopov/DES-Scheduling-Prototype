"""
Sync module — processes facts, updates AAS, triggers replanning if needed.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from aps.replanner import ProductionFact, detect_deviations, should_replan, replan

# Global storage for facts and current schedule
_facts_log: list[ProductionFact] = []
_current_schedule: dict[tuple[str, str], tuple[str, int, int]] = {}
_deviation_threshold_minutes: int = 15


def set_current_schedule(schedule: dict[tuple[str, str], tuple[str, int, int]]) -> None:
    """
    Set the current baseline schedule for deviation detection.

    Parameters
    ----------
    schedule:
        Schedule dictionary {(job_id, op): (machine, start, end)}
    """
    global _current_schedule
    _current_schedule = schedule


def process_fact(fact_dict: dict[str, Any]) -> bool:
    """
    Process an incoming fact from the shop floor.

    Steps:
      1. Record fact in log
      2. Detect deviations from current schedule
      3. If deviations exceed threshold, trigger replan
      4. Update schedule if replanning occurred

    Parameters
    ----------
    fact_dict:
        Dictionary with keys: job_id, operation, actual_start, actual_end, status

    Returns
    -------
    bool: True if replanning was triggered, False otherwise
    """
    global _facts_log, _current_schedule

    # Create ProductionFact
    fact = ProductionFact(
        job_id=fact_dict["job_id"],
        operation=fact_dict["operation"],
        actual_start=fact_dict.get("actual_start"),
        actual_end=fact_dict.get("actual_end"),
        status=fact_dict["status"],
    )

    _facts_log.append(fact)

    # Detect deviations
    if _current_schedule:
        deviations = detect_deviations(
            _current_schedule,
            _facts_log,
            threshold_minutes=_deviation_threshold_minutes,
        )

        # Check if replanning should be triggered
        if should_replan(deviations, threshold="major"):
            print(f"Replanning triggered by fact: {fact.job_id}/{fact.operation}")
            new_schedule = replan(
                _current_schedule,
                _facts_log,
                objective="makespan",
            )
            _current_schedule = new_schedule
            return True

    return False


def get_facts_log() -> list[ProductionFact]:
    """Return all recorded facts."""
    return _facts_log.copy()


def clear_facts_log() -> None:
    """Clear the facts log (for testing)."""
    global _facts_log
    _facts_log = []
