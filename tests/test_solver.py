"""
Test Task 2 — solver/scheduler.py
"""

from solver.scheduler import solve
from data.workshop_config import production_plan, routes, machine_types


def test_makespan_returns_feasible():
    result = solve(objective="makespan")
    assert isinstance(result, dict)
    assert len(result) > 0


def test_tardiness_returns_feasible():
    result = solve(objective="tardiness")
    assert isinstance(result, dict)
    assert len(result) > 0


def test_all_jobs_scheduled():
    result = solve(objective="makespan")
    scheduled_jobs = {job for (job, _) in result.keys()}
    for product, qty in production_plan.items():
        for i in range(1, qty + 1):
            assert f"{product}_{i}" in scheduled_jobs


def test_no_machine_overlap():
    result = solve(objective="makespan")
    for machine in machine_types:
        ops = sorted(
            [(s, e) for (_, _), (m, s, e) in result.items() if m == machine],
            key=lambda x: x[0],
        )
        for i in range(len(ops) - 1):
            assert ops[i][1] <= ops[i + 1][0], f"Overlap on machine {machine}"


def test_precedence_constraints():
    result = solve(objective="makespan")
    for (job, op), (_, start, end) in result.items():
        product = job.split("_")[0]
        op_list = routes[product]
        idx = op_list.index(op)
        if idx > 0:
            prev_op = op_list[idx - 1]
            _, _, prev_end = result[(job, prev_op)]
            assert prev_end <= start, \
                f"Precedence violated: {job}/{op}"


def test_schedule_format():
    """Test that schedule has correct format: (job_id, op) -> (machine, start, end)"""
    result = solve(objective="makespan")
    for key, value in result.items():
        assert isinstance(key, tuple)
        assert len(key) == 2
        job_id, op = key
        assert isinstance(job_id, str)
        assert isinstance(op, str)
        
        assert isinstance(value, tuple)
        assert len(value) == 3
        machine, start, end = value
        assert isinstance(machine, str)
        assert isinstance(start, int)
        assert isinstance(end, int)
        assert start >= 0
        assert end > start
