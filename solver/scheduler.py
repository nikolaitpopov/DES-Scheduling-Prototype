"""
Job-Shop Scheduler — OR-Tools CP-SAT.

Solves the classic JSP (one machine per type, fixed technological routes)
with optional PPR windows as fixed blocked intervals on each machine.

Two objective modes
-------------------
  "makespan"   — minimize the total completion time (Cmax).
  "tardiness"  — minimize the sum of per-job lateness
                 max(0, completion_time − due_date[product]).

Usage
-----
    from solver.scheduler import solve

    schedule = solve(objective="makespan")
    # schedule[(job_id, op)] = (machine, start_min, end_min)

    schedule = solve(objective="tardiness")
"""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path
from typing import Literal

# Ensure project root is on sys.path when module is run directly
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ortools.sat.python import cp_model

from data.workshop_config import (
    PLANNING_START,
    due_dates,
    machine_types,
    processing_times,
    production_plan,
    ppr_schedule,
    routes,
)

# ---------------------------------------------------------------------------
# Type aliases
# ---------------------------------------------------------------------------

JobId  = str                                          # e.g. "A_1", "B_3"
OpId   = str                                          # e.g. "op1", "op3"
Schedule = dict[tuple[JobId, OpId], tuple[str, int, int]]   # (machine, start, end)

Objective = Literal["makespan", "tardiness"]


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _to_sim_time(dt: datetime) -> int:
    """Wall-clock datetime → integer offset in minutes from PLANNING_START."""
    return int((dt - PLANNING_START).total_seconds() / 60)


def _build_jobs() -> list[tuple[str, JobId]]:
    """
    Expand production_plan into individual job instances.
    Returns list of (product_type, job_id), e.g. [("A","A_1"), ("A","A_2"), ...].
    """
    jobs: list[tuple[str, JobId]] = []
    for product, qty in production_plan.items():
        for i in range(1, qty + 1):
            jobs.append((product, f"{product}_{i}"))
    return jobs


def _compute_horizon() -> int:
    """
    Conservative upper bound on makespan:
    sum of all processing times + sum of all PPR durations.
    """
    total_proc = sum(
        processing_times[product][op]
        for product, qty in production_plan.items()
        for op in routes[product]
        for _ in range(qty)
    )
    total_ppr = sum(p["duration"] for p in ppr_schedule)
    return total_proc + total_ppr


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def solve(
    objective: Objective = "makespan",
    time_limit_seconds: float = 60.0,
) -> Schedule:
    """
    Solve the job-shop scheduling problem and return the optimal (or best
    feasible) schedule.

    Parameters
    ----------
    objective:
        "makespan"  — minimize Cmax.
        "tardiness" — minimize ∑ max(0, end_j − due_date[product_j]).
    time_limit_seconds:
        CP-SAT wall-clock time budget.

    Returns
    -------
    schedule : dict[(job_id, op)] → (machine, start_min, end_min)

    Raises
    ------
    RuntimeError if no feasible solution is found within the time limit.
    """
    model   = cp_model.CpModel()
    jobs    = _build_jobs()
    horizon = _compute_horizon()

    # ------------------------------------------------------------------
    # Decision variables
    # ------------------------------------------------------------------
    starts:    dict[tuple[JobId, OpId], cp_model.IntVar]      = {}
    ends:      dict[tuple[JobId, OpId], cp_model.IntVar]      = {}
    intervals: dict[tuple[JobId, OpId], cp_model.IntervalVar] = {}

    for product, job_id in jobs:
        for op in routes[product]:
            duration = processing_times[product][op]
            s  = model.NewIntVar(0, horizon, f"s_{job_id}_{op}")
            e  = model.NewIntVar(0, horizon, f"e_{job_id}_{op}")
            iv = model.NewIntervalVar(s, duration, e, f"iv_{job_id}_{op}")
            starts[(job_id, op)]    = s
            ends[(job_id, op)]      = e
            intervals[(job_id, op)] = iv

    # ------------------------------------------------------------------
    # Precedence constraints: route order must be respected
    # ------------------------------------------------------------------
    for product, job_id in jobs:
        ops = routes[product]
        for i in range(len(ops) - 1):
            model.Add(starts[(job_id, ops[i + 1])] >= ends[(job_id, ops[i])])

    # ------------------------------------------------------------------
    # No-overlap constraints per machine (jobs + PPR windows)
    # ------------------------------------------------------------------
    machine_intervals: dict[str, list[cp_model.IntervalVar]] = {
        m: [] for m in machine_types
    }

    # Job intervals
    for product, job_id in jobs:
        for op in routes[product]:
            machine_intervals[op].append(intervals[(job_id, op)])

    # PPR windows — fixed-size intervals block the machine
    for ppr in ppr_schedule:
        offset = _to_sim_time(ppr["start_dt"])
        if offset < 0:
            continue    # PPR before planning start — skip
        ppr_iv = model.NewFixedSizeIntervalVar(
            offset,
            ppr["duration"],
            f"ppr_{ppr['machine']}_{ppr['label']}",
        )
        machine_intervals[ppr["machine"]].append(ppr_iv)

    for machine, ivs in machine_intervals.items():
        model.AddNoOverlap(ivs)

    # ------------------------------------------------------------------
    # Objective
    # ------------------------------------------------------------------
    if objective == "makespan":
        makespan = model.NewIntVar(0, horizon, "makespan")
        for product, job_id in jobs:
            last_op = routes[product][-1]
            model.Add(makespan >= ends[(job_id, last_op)])
        model.Minimize(makespan)

    elif objective == "tardiness":
        tard_vars: list[cp_model.IntVar] = []
        for product, job_id in jobs:
            last_op  = routes[product][-1]
            due      = due_dates[product]           # minutes from PLANNING_START
            # tard_raw = end − due  (can be negative when job finishes on time)
            tard_raw = model.NewIntVar(-horizon, horizon, f"tard_raw_{job_id}")
            model.Add(tard_raw == ends[(job_id, last_op)] - due)
            # tard = max(0, tard_raw)
            tard = model.NewIntVar(0, horizon, f"tard_{job_id}")
            model.AddMaxEquality(tard, [tard_raw, model.NewConstant(0)])
            tard_vars.append(tard)
        model.Minimize(cp_model.LinearExpr.Sum(tard_vars))

    else:
        raise ValueError(f"Unknown objective '{objective}'. Use 'makespan' or 'tardiness'.")

    # ------------------------------------------------------------------
    # Solve
    # ------------------------------------------------------------------
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_seconds
    status = solver.Solve(model)

    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise RuntimeError(
            f"Solver could not find a feasible solution "
            f"(status: {solver.StatusName(status)})"
        )

    # ------------------------------------------------------------------
    # Extract and return solution
    # ------------------------------------------------------------------
    schedule: Schedule = {}
    for product, job_id in jobs:
        for op in routes[product]:
            s = solver.Value(starts[(job_id, op)])
            e = solver.Value(ends[(job_id, op)])
            schedule[(job_id, op)] = (op, s, e)

    _print_summary(solver, status, jobs, ends, due_dates, objective, schedule)
    return schedule


# ---------------------------------------------------------------------------
# Console summary
# ---------------------------------------------------------------------------

def _print_summary(
    solver:    cp_model.CpSolver,
    status:    int,
    jobs:      list[tuple[str, JobId]],
    ends:      dict[tuple[JobId, OpId], cp_model.IntVar],
    due:       dict[str, int],
    objective: str,
    schedule:  Schedule,
) -> None:
    sep = "=" * 62
    print(sep)
    print(f"  Solver result  /  Результат солвера  [{objective}]")
    print(sep)
    print(f"  Status   : {solver.StatusName(status)}")
    print(f"  Obj.value: {solver.ObjectiveValue():.0f}")
    print(f"  Wall time: {solver.WallTime():.2f} s")
    print()

    makespan = max(
        schedule[(job_id, routes[product][-1])][2]
        for product, job_id in jobs
    )
    print(f"  Makespan : {makespan} min")

    if objective == "tardiness":
        print()
        print(f"  {'Job':<8} {'Product':<10} {'Finish':>8} {'Due':>6} {'Tard':>6}")
        print(f"  {'-'*8} {'-'*10} {'-'*8} {'-'*6} {'-'*6}")
        for product, job_id in jobs:
            last_op = routes[product][-1]
            finish  = schedule[(job_id, last_op)][2]
            d       = due[product]
            tard    = max(0, finish - d)
            flag    = " ⚠" if tard > 0 else ""
            print(f"  {job_id:<8} {product:<10} {finish:>8} {d:>6} {tard:>6}{flag}")

    print(sep)
    print()
