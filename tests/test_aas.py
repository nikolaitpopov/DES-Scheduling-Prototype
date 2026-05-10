"""
Test Task 4 — aas/model.py
"""

from pathlib import Path
from aas.model import (
    build_aas,
    write_schedule_to_aas,
    read_schedule_from_aas,
    save_aas,
    load_aas,
)
from solver.scheduler import solve
from data.workshop_config import due_dates


def test_aas_builds():
    aas = build_aas()
    assert aas is not None
    assert hasattr(aas, '_submodels_dict')
    assert len(aas._submodels_dict) == 4


def test_schedule_roundtrip():
    aas = build_aas()
    schedule = solve(objective="makespan")
    write_schedule_to_aas(aas, schedule)
    recovered = read_schedule_from_aas(aas)
    assert set(recovered.keys()) == set(schedule.keys())
    for key in schedule:
        assert recovered[key] == schedule[key]


def test_json_persistence(tmp_path):
    aas = build_aas()
    path = tmp_path / "workshop.json"
    save_aas(aas, path)
    assert path.exists()
    loaded = load_aas(path)
    assert loaded is not None


def test_due_dates_stored_in_aas():
    """Test that due dates are included in ProductionPlan submodel"""
    aas = build_aas()
    # Check that ProductionPlan submodel exists
    assert "ProductionPlan" in aas._submodels_dict
    sm = aas._submodels_dict["ProductionPlan"]
    
    # Check that due dates are stored for each product
    found_due_dates = {}
    for element in sm.submodel_element:
        if hasattr(element, 'value'):
            for prop in element.value:
                if prop.id_short == "due_date":
                    product = None
                    for p in element.value:
                        if p.id_short == "product_type":
                            product = p.value
                            break
                    if product:
                        found_due_dates[product] = prop.value
    
    assert len(found_due_dates) > 0


def test_all_submodels_present():
    """Test that all four submodels are present"""
    aas = build_aas()
    expected_submodels = {
        "WorkshopConfiguration",
        "ProductionPlan",
        "TechnologicalRoutes",
        "Schedule",
    }
    assert set(aas._submodels_dict.keys()) == expected_submodels


def test_empty_schedule_roundtrip():
    """Test that empty schedule can be read/written"""
    aas = build_aas()
    # Don't write any schedule, just read
    schedule = read_schedule_from_aas(aas)
    assert isinstance(schedule, dict)
    assert len(schedule) == 0
