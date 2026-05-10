"""
Tests for Mobile API module.
"""

import pytest
from fastapi.testclient import TestClient

from mobile_api.main import app
from mobile_api.routes.tasks import set_schedule
from mobile_api.sync import set_current_schedule, clear_facts_log

client = TestClient(app)


@pytest.fixture(autouse=True)
def clear_state():
    """Clear global state before each test."""
    clear_facts_log()
    set_schedule({})
    set_current_schedule({})
    yield


def test_get_operators():
    """Test GET /operators returns list of operators."""
    response = client.get("/operators")
    assert response.status_code == 200
    
    data = response.json()
    assert isinstance(data, list)
    assert len(data) > 0
    
    # Check structure of first operator
    operator = data[0]
    assert "id" in operator
    assert "name" in operator
    assert "shift_start" in operator
    assert "shift_end" in operator
    assert "skills" in operator


def test_get_tasks_known_operator():
    """Test GET /tasks for a known operator."""
    # First, populate the schedule cache with some test data
    test_schedule = {
        ("A_1", "op1"): ("op1", 0, 3, "Иванов И.И."),
        ("A_1", "op2"): ("op2", 3, 5, "Петров П.П."),
        ("A_2", "op1"): ("op1", 3, 6, "Иванов И.И."),
    }
    set_schedule(test_schedule)
    
    response = client.get("/tasks?operator_id=Иванов И.И.")
    assert response.status_code == 200
    
    tasks = response.json()
    assert isinstance(tasks, list)
    assert len(tasks) == 2  # Two tasks for Иванов
    
    # Check structure
    if tasks:
        task = tasks[0]
        assert "job_id" in task
        assert "operation" in task
        assert "machine" in task
        assert "planned_start" in task
        assert "planned_end" in task
        assert "status" in task


def test_get_tasks_unknown_operator_returns_empty():
    """Test GET /tasks for an unknown operator returns empty list."""
    test_schedule = {
        ("A_1", "op1"): ("op1", 0, 3, "Иванов И.И."),
    }
    set_schedule(test_schedule)
    
    response = client.get("/tasks?operator_id=Неизвестный")
    assert response.status_code == 200
    assert response.json() == []


def test_get_tasks_no_schedule_returns_empty():
    """Test GET /tasks returns empty list when no schedule is set."""
    response = client.get("/tasks?operator_id=Иванов И.И.")
    assert response.status_code == 200
    assert response.json() == []


def test_post_fact_accepted():
    """Test POST /facts accepts a valid fact."""
    # Set up a baseline schedule for deviation detection
    test_schedule = {
        ("A_0", "op1"): ("op1", 0, 3),
        ("A_1", "op1"): ("op1", 3, 6),
    }
    set_current_schedule(test_schedule)
    
    response = client.post("/facts", json={
        "job_id": "A_0",
        "operation": "op1",
        "actual_start": 0,
        "actual_end": 3,
        "status": "done",
    })
    
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "accepted"
    assert "replan_triggered" in body
    assert isinstance(body["replan_triggered"], bool)


def test_post_fact_large_deviation_triggers_replan():
    """Test that a large deviation triggers replanning."""
    # Set up a baseline schedule
    test_schedule = {
        ("A_0", "op1"): ("op1", 0, 3),
        ("A_1", "op1"): ("op1", 3, 6),
    }
    set_current_schedule(test_schedule)
    
    # Submit a fact with 120 minutes delay (should trigger replan)
    response = client.post("/facts", json={
        "job_id": "A_0",
        "operation": "op1",
        "actual_start": 0,
        "actual_end": 120,  # Massive delay
        "status": "done",
    })
    
    assert response.status_code == 200
    body = response.json()
    assert body["replan_triggered"] is True


def test_post_fact_small_deviation_no_replan():
    """Test that a small deviation does not trigger replanning."""
    # Set up a baseline schedule
    test_schedule = {
        ("A_0", "op1"): ("op1", 0, 3),
        ("A_1", "op1"): ("op1", 3, 6),
    }
    set_current_schedule(test_schedule)
    
    # Submit a fact with only 5 minutes delay (below threshold)
    response = client.post("/facts", json={
        "job_id": "A_0",
        "operation": "op1",
        "actual_start": 0,
        "actual_end": 8,  # 5 min delay
        "status": "done",
    })
    
    assert response.status_code == 200
    body = response.json()
    assert body["replan_triggered"] is False


def test_root_endpoint():
    """Test that root endpoint returns API info."""
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert "message" in data
    assert "version" in data
    assert "endpoints" in data
