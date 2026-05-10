"""
APS Scheduler — Extended CP-SAT solver with operator assignment.

Adds personnel constraints on top of basic job-shop scheduling:
  - Each operation must be assigned to a qualified operator
  - Operators can only work one operation at a time
  - Operator shifts are respected (simplified: assume all on shift)

Public API
----------
    from aps.scheduler import solve_aps

    schedule = solve_aps(objective="makespan")
    # schedule[(job_id, op)] = (machine, start_min, end_min, operator_id)
"""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path
from typing import Literal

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
    skill_matrix,
)

# ---------------------------------------------------------------------------
# Type aliases
# ---------------------------------------------------------------------------

JobId = str
OpId = str
# Extended schedule now includes operator assignment
ScheduleAPS = dict[tuple[JobId, OpId], tuple[str, int, int, str]]  # (machine, start, end, operator)

Objective = Literal["makespan", "tardiness"]


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _to_sim_time(dt: datetime) -> int:
    """Wall-clock datetime → integer offset in minutes from PLANNING_START."""
    return int((dt - PLANNING_START).total_seconds() / 60)


def _build_jobs() -> list[tuple[str, JobId]]:
    """Expand production_plan into individual job instances."""
    jobs: list[tuple[str, JobId]] = []
    for product, qty in production_plan.items():
        for i in range(1, qty + 1):
            jobs.append((product, f"{product}_{i}"))
    return jobs


def _compute_horizon() -> int:
    """Conservative upper bound on makespan."""
    total_proc = sum(
        processing_times[product][op]
        for product, qty in production_plan.items()
        for op in routes[product]
        for _ in range(qty)
    )
    total_ppr = sum(p["duration"] for p in ppr_schedule)
    return total_proc + total_ppr


def _get_qualified_operators(machine_type: str) -> list[str]:
    """Return list of operators qualified for the given machine type."""
    return [
        op_name
        for op_name, skills in skill_matrix.items()
        if skills.get(machine_type, False)
    ]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def solve_aps(
    objective: Objective = "makespan",
    time_limit_seconds: float = 120.0,
) -> dict:
    """
    Solve the APS problem with operator assignment.

    Parameters
    ----------
    objective:
        "makespan" | "tardiness"
    time_limit_seconds:
        CP-SAT solver time limit.

    Returns
    -------
    Dictionary with keys:
        - status: str ("OPTIMAL" | "FEASIBLE" | "INFEASIBLE")
        - makespan: int (minutes)
        - total_tardiness: int (minutes)
        - schedule: dict[(job_id, op)] → (machine, start, end, operator)
    """
    model = cp_model.CpModel()
    jobs = _build_jobs()
    horizon = _compute_horizon()

    # ------------------------------------------------------------------
    # Decision variables
    # ------------------------------------------------------------------
    starts: dict[tuple[JobId, OpId], cp_model.IntVar] = {}
    ends: dict[tuple[JobId, OpId], cp_model.IntVar] = {}
    intervals: dict[tuple[JobId, OpId], cp_model.IntervalVar] = {}
    
    # Operator assignment: which operator is assigned to which (job, op)
    operator_vars: dict[tuple[JobId, OpId], dict[str, cp_model.IntVar]] = {}

    for product, job_id in jobs:
        for op in routes[product]:
            duration = processing_times[product][op]
            s = model.NewIntVar(0, horizon, f"s_{job_id}_{op}")
            e = model.NewIntVar(0, horizon, f"e_{job_id}_{op}")
            iv = model.NewIntervalVar(s, duration, e, f"iv_{job_id}_{op}")
            starts[(job_id, op)] = s
            ends[(job_id, op)] = e
            intervals[(job_id, op)] = iv

            # Operator assignment variables (one-hot encoding)
            qualified = _get_qualified_operators(op)
            if not qualified:
                raise RuntimeError(f"No operator qualified for machine {op}")

            op_vars = {}
            for op_name in qualified:
                op_vars[op_name] = model.NewBoolVar(f"assign_{job_id}_{op}_{op_name}")
            operator_vars[(job_id, op)] = op_vars

            # Exactly one operator must be assigned
            model.Add(sum(op_vars.values()) == 1)

    # ------------------------------------------------------------------
    # Precedence constraints
    # ------------------------------------------------------------------
    for product, job_id in jobs:
        ops = routes[product]
        for i in range(len(ops) - 1):
            model.Add(starts[(job_id, ops[i + 1])] >= ends[(job_id, ops[i])])

    # ------------------------------------------------------------------
    # No-overlap per machine
    # ------------------------------------------------------------------
    machine_intervals: dict[str, list[cp_model.IntervalVar]] = {
        m: [] for m in machine_types
    }

    for product, job_id in jobs:
        for op in routes[product]:
            machine_intervals[op].append(intervals[(job_id, op)])

    # Add PPR windows
    for ppr in ppr_schedule:
        offset = _to_sim_time(ppr["start_dt"])
        if offset < 0:
            continue
        ppr_iv = model.NewFixedSizeIntervalVar(
            offset,
            ppr["duration"],
            f"ppr_{ppr['machine']}_{ppr['label']}",
        )
        machine_intervals[ppr["machine"]].append(ppr_iv)

    for machine, ivs in machine_intervals.items():
        model.AddNoOverlap(ivs)

    # ------------------------------------------------------------------
    # No-overlap per operator (key APS constraint)
    # ------------------------------------------------------------------
    # For each operator, collect all intervals where they might be assigned
    operator_names = list(skill_matrix.keys())
    for op_name in operator_names:
        # Optional intervals: only active if operator is assigned
        optional_intervals = []
        for (job_id, op), op_vars in operator_vars.items():
            if op_name in op_vars:
                # Create optional interval for this operator
                presences = op_vars[op_name]
                opt_iv = model.NewOptionalIntervalVar(
                    starts[(job_id, op)],
                    processing_times[job_id.split("_")[0]][op],
                    ends[(job_id, op)],
                    presences,
                    f"opt_{op_name}_{job_id}_{op}",
                )
                optional_intervals.append(opt_iv)

        if optional_intervals:
            model.AddNoOverlap(optional_intervals)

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
            last_op = routes[product][-1]
            due = due_dates[product]
            tard_raw = model.NewIntVar(-horizon, horizon, f"tard_raw_{job_id}")
            model.Add(tard_raw == ends[(job_id, last_op)] - due)
            tard = model.NewIntVar(0, horizon, f"tard_{job_id}")
            model.AddMaxEquality(tard, [tard_raw, model.NewConstant(0)])
            tard_vars.append(tard)
        model.Minimize(cp_model.LinearExpr.Sum(tard_vars))

    else:
        raise ValueError(f"Unknown objective '{objective}'")

    # ------------------------------------------------------------------
    # Solve
    # ------------------------------------------------------------------
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_seconds
    status = solver.Solve(model)

    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return {
            "status": solver.StatusName(status),
            "makespan": 0,
            "total_tardiness": 0,
            "schedule": {},
        }

    # ------------------------------------------------------------------
    # Extract solution
    # ------------------------------------------------------------------
    schedule: ScheduleAPS = {}
    for product, job_id in jobs:
        for op in routes[product]:
            s = solver.Value(starts[(job_id, op)])
            e = solver.Value(ends[(job_id, op)])
            # Find which operator was assigned
            assigned_op = None
            for op_name, var in operator_vars[(job_id, op)].items():
                if solver.Value(var) == 1:
                    assigned_op = op_name
                    break
            schedule[(job_id, op)] = (op, s, e, assigned_op)

    makespan_val = max(
        schedule[(job_id, routes[product][-1])][2]
        for product, job_id in jobs
    )

    total_tard = 0
    if objective == "tardiness":
        for product, job_id in jobs:
            last_op = routes[product][-1]
            finish = schedule[(job_id, last_op)][2]
            total_tard += max(0, finish - due_dates[product])

    _print_summary(solver, status, makespan_val, total_tard, objective)

    return {
        "status": solver.StatusName(status),
        "makespan": makespan_val,
        "total_tardiness": total_tard,
        "schedule": schedule,
    }


def _print_summary(
    solver: cp_model.CpSolver,
    status: int,
    makespan: int,
    total_tard: int,
    objective: str,
) -> None:
    sep = "=" * 62
    print(sep)
    print(f"  APS Solver result  [{objective}]")
    print(sep)
    print(f"  Status      : {solver.StatusName(status)}")
    print(f"  Obj. value  : {solver.ObjectiveValue():.0f}")
    print(f"  Wall time   : {solver.WallTime():.2f} s")
    print(f"  Makespan    : {makespan} min")
    if objective == "tardiness":
        print(f"  Total tard. : {total_tard} min")
    print(sep)
    print()
