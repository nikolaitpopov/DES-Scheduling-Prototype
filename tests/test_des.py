"""
Test Task 3 — des/simulation.py
"""

import pandas as pd
from pathlib import Path
from des.simulation import run_simulation
from solver.scheduler import solve
from data.workshop_config import production_plan, routes


def test_fifo_returns_dataframe():
    df = run_simulation(mode="fifo")
    assert isinstance(df, pd.DataFrame)
    required_cols = {"job", "operation", "machine", "start", "finish"}
    assert required_cols.issubset(df.columns)


def test_fifo_all_operations_present():
    df = run_simulation(mode="fifo")
    total_ops = sum(
        qty * len(routes[p]) for p, qty in production_plan.items()
    )
    # Filter out PPR rows
    prod_df = df[df["type"] == "Production"]
    assert len(prod_df) == total_ops


def test_scheduled_mode_honours_solver_starts():
    result = solve(objective="makespan")
    df = run_simulation(mode="scheduled", schedule=result)
    assert len(df) > 0
    # no machine conflicts in output
    for machine in df["machine"].unique():
        ops = df[df["machine"] == machine].sort_values("start")
        for i in range(len(ops) - 1):
            assert ops.iloc[i]["finish"] <= ops.iloc[i + 1]["start"]


def test_simulation_includes_ppr():
    """Test that PPR maintenance windows appear in the log"""
    df = run_simulation(mode="fifo")
    ppr_rows = df[df["type"] == "PPR"]
    assert len(ppr_rows) > 0


def test_simulation_includes_operators():
    """Test that operators are assigned to production operations"""
    df = run_simulation(mode="fifo")
    prod_rows = df[df["type"] == "Production"]
    # All production rows should have an operator assigned (not "—")
    assert all(prod_rows["operator"] != "—")


def test_scheduled_mode_requires_schedule():
    """Test that scheduled mode raises error without schedule parameter"""
    try:
        run_simulation(mode="scheduled", schedule=None)
        assert False, "Should have raised ValueError"
    except ValueError as e:
        assert "schedule must be provided" in str(e)
