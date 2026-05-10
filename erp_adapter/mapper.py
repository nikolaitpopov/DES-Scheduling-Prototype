"""
ERP Mapper — transforms raw 1С data into internal workshop_config format.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from data.workshop_config import PLANNING_START, routes, processing_times, blank_types


def map_to_production_plan(raw_orders: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Transform raw ERP orders into production_plan and due_dates dictionaries.

    Parameters
    ----------
    raw_orders:
        List of order dicts from ERP with keys:
            - order_id: str
            - product_type: str
            - quantity: int
            - due_date_iso: str (ISO 8601 timestamp)
            - priority: int
            - route_code: str

    Returns
    -------
    Dictionary with keys:
        - production_plan: dict[str, int]  (product -> total quantity)
        - due_dates: dict[str, int]        (product -> minutes from PLANNING_START)
        - order_mapping: dict[str, list[str]]  (product -> list of order_ids)

    Notes
    -----
    - If multiple orders exist for the same product, quantities are aggregated.
    - Due date is taken as the earliest due date among all orders for that product.
    - Only products with known routes are included.
    """
    from collections import defaultdict

    production_plan_agg: dict[str, int] = defaultdict(int)
    due_dates_agg: dict[str, int] = {}
    order_mapping: dict[str, list[str]] = defaultdict(list)

    for order in raw_orders:
        product = order["product_type"]
        qty = order["quantity"]
        due_iso = order["due_date_iso"]
        order_id = order["order_id"]

        # Skip products without known routes
        if product not in routes:
            continue

        # Aggregate quantity
        production_plan_agg[product] += qty

        # Track order IDs
        order_mapping[product].append(order_id)

        # Parse due date
        try:
            due_dt = datetime.fromisoformat(due_iso)
            due_minutes = int((due_dt - PLANNING_START).total_seconds() / 60)
        except (ValueError, TypeError):
            due_minutes = 999999  # Large default if parsing fails

        # Take earliest due date
        if product not in due_dates_agg:
            due_dates_agg[product] = due_minutes
        else:
            due_dates_agg[product] = min(due_dates_agg[product], due_minutes)

    return {
        "production_plan": dict(production_plan_agg),
        "due_dates": due_dates_agg,
        "order_mapping": dict(order_mapping),
    }


def map_schedule_to_erp_format(schedule: dict[tuple[str, str], tuple[str, int, int]]) -> list[dict[str, Any]]:
    """
    Transform internal schedule to ERP-friendly format.

    Parameters
    ----------
    schedule:
        {(job_id, op): (machine, start_min, end_min)}

    Returns
    -------
    List of operation dictionaries suitable for ERP posting.
    """
    result = []
    for (job_id, op), (machine, start, end) in schedule.items():
        result.append({
            "job_id": job_id,
            "operation": op,
            "machine": machine,
            "planned_start": start,
            "planned_end": end,
        })
    return result
