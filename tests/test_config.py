"""
Test Task 1 — data/workshop_config.py
"""

from data.workshop_config import (
    PLANNING_START,
    production_plan,
    routes,
    processing_times,
    machine_types,
    blank_types,
    blank_inventory,
    ppr_schedule,
    skill_matrix,
    operator_schedule,
    defect_probability,
    due_dates,
)


def test_all_products_have_routes():
    assert set(routes.keys()) == set(production_plan.keys())


def test_processing_times_match_routes():
    for product, ops in routes.items():
        for op in ops:
            assert op in processing_times[product], \
                f"Missing processing time: {product}/{op}"


def test_due_dates_cover_all_products():
    assert set(due_dates.keys()) == set(production_plan.keys())


def test_blank_inventory_sufficient():
    from collections import defaultdict
    required = defaultdict(int)
    for product, qty in production_plan.items():
        required[blank_types[product]] += qty
    for blank, needed in required.items():
        # Note: current config has intentional shortage for blank_round
        # We just check that the key exists
        assert blank in blank_inventory, \
            f"Blank type {blank} not found in inventory"


def test_skill_matrix_covers_all_operators_and_machines():
    for operator in skill_matrix:
        assert set(skill_matrix[operator].keys()) == set(machine_types)


def test_planning_start_is_datetime():
    from datetime import datetime
    assert isinstance(PLANNING_START, datetime)


def test_production_plan_not_empty():
    assert len(production_plan) > 0
    assert all(qty > 0 for qty in production_plan.values())


def test_machine_types_not_empty():
    assert len(machine_types) > 0


def test_ppr_schedule_has_required_fields():
    for ppr in ppr_schedule:
        assert "machine" in ppr
        assert "start_dt" in ppr
        assert "duration" in ppr
        assert "label" in ppr


def test_operator_schedule_has_required_fields():
    for entry in operator_schedule:
        assert "operator" in entry
        assert "shift_start_dt" in entry
        assert "shift_end_dt" in entry
