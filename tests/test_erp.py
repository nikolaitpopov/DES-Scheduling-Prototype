"""
Tests for ERP adapter module.
"""

import threading
import time

import pytest
import requests

from erp_adapter.mapper import map_to_production_plan


def test_mapper_basic():
    """Test basic mapping of a single order."""
    raw = [
        {
            "order_id": "ПЗ-001",
            "product_type": "A",
            "quantity": 2,
            "due_date_iso": "2025-01-06T17:00:00",
            "priority": 1,
            "route_code": "МАРШРУТ-А",
        }
    ]
    result = map_to_production_plan(raw)
    assert result["production_plan"]["A"] == 2
    assert "due_dates" in result
    assert result["due_dates"]["A"] > 0


def test_mapper_aggregates_same_product():
    """Test that multiple orders for the same product are aggregated."""
    raw = [
        {
            "order_id": "ПЗ-001",
            "product_type": "A",
            "quantity": 2,
            "due_date_iso": "2025-01-06T17:00:00",
            "priority": 1,
            "route_code": "МАРШРУТ-А",
        },
        {
            "order_id": "ПЗ-002",
            "product_type": "A",
            "quantity": 3,
            "due_date_iso": "2025-01-06T17:00:00",
            "priority": 1,
            "route_code": "МАРШРУТ-А",
        },
    ]
    result = map_to_production_plan(raw)
    assert result["production_plan"]["A"] == 5


def test_mapper_takes_earliest_due_date():
    """Test that the earliest due date is selected when multiple exist."""
    raw = [
        {
            "order_id": "ПЗ-001",
            "product_type": "A",
            "quantity": 2,
            "due_date_iso": "2025-01-06T17:00:00",
            "priority": 1,
            "route_code": "МАРШРУТ-А",
        },
        {
            "order_id": "ПЗ-002",
            "product_type": "A",
            "quantity": 3,
            "due_date_iso": "2025-01-06T12:00:00",  # Earlier
            "priority": 1,
            "route_code": "МАРШРУТ-А",
        },
    ]
    result = map_to_production_plan(raw)
    # The earlier due date (12:00) should be selected
    assert result["due_dates"]["A"] < 540  # Less than 9 hours


def test_mock_server_returns_orders():
    """Test that the mock ERP server returns production orders."""
    from erp_adapter.mock_server import create_app
    import uvicorn

    app = create_app()
    
    # Start server in background thread
    server_thread = threading.Thread(
        target=uvicorn.run,
        kwargs={
            "app": app,
            "host": "127.0.0.1",
            "port": 18765,
            "log_level": "error",
        },
        daemon=True,
    )
    server_thread.start()
    time.sleep(2)  # Give server time to start

    try:
        response = requests.get("http://127.0.0.1:18765/production_orders", timeout=5)
        assert response.status_code == 200
        data = response.json()
        assert "production_orders" in data
        assert len(data["production_orders"]) > 0
    except requests.exceptions.RequestException as e:
        pytest.skip(f"Mock server not accessible: {e}")
