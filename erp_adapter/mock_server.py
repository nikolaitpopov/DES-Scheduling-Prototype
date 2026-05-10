"""
Mock ERP Server — FastAPI app for testing ERP integration.

Run with:
    python -m erp_adapter.mock_server

Or:
    uvicorn erp_adapter.mock_server:app --host 127.0.0.1 --port 18765
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from data.workshop_config import (
    PLANNING_START,
    production_plan,
    due_dates,
    routes,
)


def create_app() -> FastAPI:
    """Create and configure the FastAPI app."""
    app = FastAPI(title="Mock 1C ERP Server")

    @app.get("/production_orders")
    def get_production_orders() -> dict[str, Any]:
        """
        Return production orders based on workshop_config.py.

        Each product in production_plan becomes an order.
        """
        orders = []
        for product, qty in production_plan.items():
            due_minutes = due_dates.get(product, 480)
            due_dt = PLANNING_START.replace(
                hour=8, minute=0
            ) + __import__("datetime").timedelta(minutes=due_minutes)

            orders.append({
                "order_id": f"ПЗ-{product}-001",
                "product_type": product,
                "quantity": qty,
                "due_date_iso": due_dt.isoformat(),
                "priority": 1,
                "route_code": f"МАРШРУТ-{product}",
            })

        return {"production_orders": orders}

    class FactsRequest(BaseModel):
        facts: list[dict[str, Any]]

    @app.post("/operation_facts")
    def post_operation_facts(request: FactsRequest) -> dict[str, str]:
        """
        Accept operation facts from the workshop.

        In a real system, this would write to 1C database.
        Here, we just acknowledge receipt.
        """
        print(f"Received {len(request.facts)} operation facts:")
        for fact in request.facts:
            print(f"  {fact}")
        return {"status": "accepted", "count": len(request.facts)}

    return app


# Application instance for uvicorn
app = create_app()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=18765)
