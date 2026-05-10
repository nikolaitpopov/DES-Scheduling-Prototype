"""
Tests for APS (Advanced Planning and Scheduling) module.
"""

import pytest

from aps.scheduler import solve_aps
from aps.scenarios import run_scenarios, PlanningScenario, ObjectiveStrategy, select_scenario
from aps.replanner import detect_deviations, replan, ProductionFact
from data.workshop_config import skill_matrix


def test_aps_makespan_feasible():
    """Test that APS solver returns a feasible makespan solution."""
    result = solve_aps(objective="makespan")
    assert result["status"] in ("OPTIMAL", "FEASIBLE")
    assert isinstance(result["makespan"], int)
    assert result["makespan"] > 0


def test_aps_tardiness_feasible():
    """Test that APS solver returns a feasible tardiness solution."""
    result = solve_aps(objective="tardiness")
    assert result["status"] in ("OPTIMAL", "FEASIBLE")
    assert "total_tardiness" in result
    assert result["total_tardiness"] >= 0


def test_aps_respects_skill_matrix():
    """Test that APS solver assigns operators only to machines they're qualified for."""
    result = solve_aps(objective="makespan")
    
    for (job, op), (machine, start, end, operator) in result["schedule"].items():
        assert operator in skill_matrix, f"Unknown operator: {operator}"
        assert machine in skill_matrix[operator], \
            f"Operator {operator} has no entry for machine {machine}"
        assert skill_matrix[operator][machine], \
            f"Operator {operator} not certified for {machine}"


def test_aps_operator_no_overlap():
    """Test that no operator is assigned to multiple operations simultaneously."""
    result = solve_aps(objective="makespan")
    
    from collections import defaultdict
    by_operator = defaultdict(list)
    
    for (job, op), (machine, start, end, operator) in result["schedule"].items():
        by_operator[operator].append((start, end, job, op))
    
    for op_id, intervals in by_operator.items():
        # Sort by start time
        intervals.sort(key=lambda x: x[0])
        
        # Check no overlaps
        for i in range(len(intervals) - 1):
            end_i = intervals[i][1]
            start_next = intervals[i + 1][0]
            assert end_i <= start_next, \
                f"Operator {op_id} double-booked: " \
                f"{intervals[i][2]}/{intervals[i][3]} ends at {end_i}, " \
                f"but {intervals[i+1][2]}/{intervals[i+1][3]} starts at {start_next}"


def test_two_scenarios_run():
    """Test that multiple scenarios can be executed."""
    scenarios = [
        PlanningScenario("S1", ObjectiveStrategy.MAKESPAN, {}, {}, "min makespan"),
        PlanningScenario("S2", ObjectiveStrategy.TARDINESS, {}, {}, "min tardiness"),
    ]
    results = run_scenarios(scenarios)
    
    assert len(results) == 2
    assert all(r.solver_status in ("OPTIMAL", "FEASIBLE") for r in results)
    assert results[0].scenario_id == "S1"
    assert results[1].scenario_id == "S2"


def test_select_scenario_by_makespan():
    """Test scenario selection by makespan criterion."""
    scenarios = [
        PlanningScenario("S1", ObjectiveStrategy.MAKESPAN, {}, {}, "min makespan"),
        PlanningScenario("S2", ObjectiveStrategy.TARDINESS, {}, {}, "min tardiness"),
    ]
    results = run_scenarios(scenarios)
    
    best = select_scenario(results, criteria="makespan")
    assert best.scenario_id in ["S1", "S2"]
    # Verify it's actually the one with lowest makespan
    assert best.makespan == min(r.makespan for r in results)


def test_detect_deviations():
    """Test deviation detection from scheduled vs actual times."""
    from solver.scheduler import solve
    
    schedule = solve(objective="makespan")
    
    # Simulate a job starting 30 min late
    first_key = next(iter(schedule))
    job_id, op = first_key
    _, planned_start, _ = schedule[first_key]
    
    facts = [
        ProductionFact(
            job_id=job_id,
            operation=op,
            actual_start=planned_start + 30,
            actual_end=None,
            status="in_progress",
        )
    ]
    
    deviations = detect_deviations(schedule, facts, threshold_minutes=15)
    assert len(deviations) >= 1
    assert deviations[0].job_id == job_id
    assert deviations[0].deviation_minutes == 30


def test_replan_returns_schedule():
    """Test that replanning returns a valid schedule."""
    from solver.scheduler import solve
    
    schedule = solve(objective="makespan")
    facts = []  # No facts yet
    
    new_schedule = replan(schedule, facts, objective="makespan")
    
    assert isinstance(new_schedule, dict)
    assert len(new_schedule) > 0
    # Check structure
    for key, value in new_schedule.items():
        assert isinstance(key, tuple) and len(key) == 2
        assert isinstance(value, tuple) and len(value) == 3


def test_replan_with_completed_operations():
    """Test replanning with some operations marked as completed."""
    from solver.scheduler import solve
    
    schedule = solve(objective="makespan")
    
    # Mark first operation as completed
    first_key = next(iter(schedule))
    job_id, op = first_key
    _, start, end = schedule[first_key]
    
    facts = [
        ProductionFact(
            job_id=job_id,
            operation=op,
            actual_start=start,
            actual_end=end,
            status="done",
        )
    ]
    
    new_schedule = replan(schedule, facts, objective="makespan", current_time=end)
    
    assert isinstance(new_schedule, dict)
    assert len(new_schedule) > 0
