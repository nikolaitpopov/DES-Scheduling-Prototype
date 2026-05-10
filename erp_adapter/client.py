"""
ERP Client — HTTP client for fetching production orders and posting facts.
"""

from __future__ import annotations

import requests
from typing import Any


def fetch_production_orders(
    base_url: str,
    auth: tuple[str, str] | None = None,
) -> list[dict[str, Any]]:
    """
    Fetch production orders from ERP system.

    Parameters
    ----------
    base_url:
        Base URL of the ERP HTTP service (e.g., "http://localhost:8000").
    auth:
        Optional (username, password) tuple for HTTP Basic Auth.

    Returns
    -------
    List of order dictionaries with keys:
        - order_id: str
        - product_type: str
        - quantity: int
        - due_date_iso: str (ISO 8601 format)
        - priority: int
        - route_code: str

    Raises
    ------
    requests.HTTPError if the request fails.
    """
    url = f"{base_url}/production_orders"
    response = requests.get(url, auth=auth, timeout=10)
    response.raise_for_status()
    data = response.json()
    return data.get("production_orders", [])


def post_operation_facts(
    base_url: str,
    facts: list[dict[str, Any]],
    auth: tuple[str, str] | None = None,
) -> dict[str, Any]:
    """
    Post operation completion facts to ERP system.

    Parameters
    ----------
    base_url:
        Base URL of the ERP HTTP service.
    facts:
        List of fact dictionaries with keys:
            - job_id: str
            - operation: str
            - actual_start: int (minutes from planning start)
            - actual_end: int (minutes from planning start)
            - status: str ("done", "in_progress", "defect")
    auth:
        Optional (username, password) tuple for HTTP Basic Auth.

    Returns
    -------
    Response dictionary from ERP.

    Raises
    ------
    requests.HTTPError if the request fails.
    """
    url = f"{base_url}/operation_facts"
    response = requests.post(url, json={"facts": facts}, auth=auth, timeout=10)
    response.raise_for_status()
    return response.json()
