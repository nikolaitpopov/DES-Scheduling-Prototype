"""
DES — Discrete Event Simulation (Salabim).

Two operating modes
-------------------
  "fifo"      — FIFO baseline: jobs compete for machines in arrival order
                with no prescribed start times.
  "scheduled" — Solver schedule: each job holds until its assigned start time
                before seizing the machine.  Validates solver feasibility.

Public API
----------
    from des.simulation import run_simulation, compare_and_show

    df_fifo      = run_simulation(mode="fifo")
    df_scheduled = run_simulation(mode="scheduled", schedule=schedule)
    compare_and_show(df_fifo, df_scheduled)
"""

from __future__ import annotations

import random
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal

import pandas as pd
import plotly.express as px
import salabim as sim

sim.yieldless(False)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from data.workshop_config import (
    PLANNING_START,
    blank_inventory,
    blank_types,
    defect_probability,
    machine_types,
    operator_schedule,
    processing_times,
    production_plan,
    ppr_schedule,
    routes,
    skill_matrix,
)

# ---------------------------------------------------------------------------
# Type aliases
# ---------------------------------------------------------------------------

Schedule = dict[tuple[str, str], tuple[str, int, int]]   # (job_id, op) → (machine, start, end)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _to_sim_time(dt: datetime) -> float:
    """Wall-clock datetime → simulation offset in minutes from PLANNING_START."""
    return (dt - PLANNING_START).total_seconds() / 60.0


def _to_wall_time(sim_minutes: float) -> datetime:
    """Simulation offset in minutes → wall-clock datetime."""
    return PLANNING_START + timedelta(minutes=sim_minutes)


def _build_job_list() -> list[tuple[str, str]]:
    """Expand production_plan → [(product, job_id), ...].
    Example: [("A","A_1"), ("A","A_2"), ..., ("C","C_10")]
    """
    result: list[tuple[str, str]] = []
    for product, qty in production_plan.items():
        for i in range(1, qty + 1):
            result.append((product, f"{product}_{i}"))
    return result


# ---------------------------------------------------------------------------
# Pre-flight checks
# ---------------------------------------------------------------------------

def _preflight_checks(mode: str) -> None:
    sep = "=" * 62
    print(sep)
    print(f"  DES pre-flight  [{mode}]")
    print(sep)

    # Blank inventory
    print("  Blank inventory:")
    required: dict[str, int] = {}
    for p, q in production_plan.items():
        bt = blank_types[p]
        required[bt] = required.get(bt, 0) + q
    for bt, needed in required.items():
        have = blank_inventory.get(bt, 0)
        gap  = needed - have
        if gap > 0:
            status = f"SHORTAGE — {gap} missing!"
        elif gap == 0:
            status = "OK (exact)"
        else:
            status = f"OK (+{-gap} spare)"
        print(f"    {bt:<20s}  need={needed}  have={have}  ->  {status}")

    # Operator coverage
    print("  Operator coverage:")
    for mt in machine_types:
        qualified = [n for n, s in skill_matrix.items() if s.get(mt, False)]
        if qualified:
            print(f"    {mt}  ->  {len(qualified)} qualified: {', '.join(qualified)}")
        else:
            print(f"    {mt}  ->  WARNING: no qualified operator!")

    # PPR windows
    print("  PPR schedule:")
    for ppr in ppr_schedule:
        t = _to_sim_time(ppr["start_dt"])
        if t < 0:
            print(f"    {ppr['label']:<8s}  SKIPPED (before planning start)")
        else:
            print(
                f"    {ppr['label']:<8s}  machine={ppr['machine']}"
                f"  start=+{t:.0f} min ({ppr['start_dt'].strftime('%H:%M')})"
                f"  duration={ppr['duration']} min"
            )
    print()


# ---------------------------------------------------------------------------
# Main simulation function
# ---------------------------------------------------------------------------

def run_simulation(
    mode:     Literal["fifo", "scheduled"],
    schedule: Schedule | None = None,
) -> pd.DataFrame:
    """
    Run the Salabim DES and return the event log as a DataFrame.

    Parameters
    ----------
    mode:
        "fifo"      — No prescribed start times; machines seized on FIFO basis.
        "scheduled" — Jobs hold until Solver-prescribed start, then seize machine.
    schedule:
        Required for mode="scheduled".
        Format: {(job_id, op): (machine, start_min, end_min)}

    Returns
    -------
    pd.DataFrame with columns:
        job, type, product, blank_type, operation, machine,
        operator, start, finish, duration, defective
    """
    if mode == "scheduled" and schedule is None:
        raise ValueError("schedule must be provided when mode='scheduled'")

    _preflight_checks(mode)

    env        = sim.Environment(trace=False)
    event_log: list[dict] = []

    # ---- Resources --------------------------------------------------------

    blank_resources: dict[str, sim.Resource] = {
        bt: sim.Resource(name=bt, capacity=qty, env=env)
        for bt, qty in blank_inventory.items()
    }
    machines: dict[str, sim.Resource] = {
        op: sim.Resource(name=op, capacity=1, env=env)
        for op in machine_types
    }
    # Operators start off-shift (capacity=0); ShiftManager activates them
    operators: dict[str, sim.Resource] = {
        name: sim.Resource(name=name, capacity=0, env=env)
        for name in skill_matrix
    }

    # ---- Component classes (closures over local resources) ----------------

    class Maintenance(sim.Component):
        """Blocks a machine for a planned maintenance window (ППР/ТО)."""

        def __init__(
            self,
            machine_id:   str,
            start_offset: float,
            duration:     float,
            label:        str = "PPR",
            **kwargs,
        ):
            self.machine_id   = machine_id
            self.start_offset = start_offset
            self.duration     = duration
            self.label        = label
            super().__init__(**kwargs)

        def process(self):
            if self.start_offset > 0:
                yield self.hold(self.start_offset)

            machine = machines[self.machine_id]
            yield self.request(machine)

            t_start = self.env.now()
            record: dict = {
                "job":        f"{self.label}_{self.machine_id}",
                "type":       "PPR",
                "product":    "—",
                "blank_type": "—",
                "operation":  self.label,
                "machine":    self.machine_id,
                "operator":   "—",
                "start":      _to_wall_time(t_start),
                "finish":     None,
                "duration":   self.duration,
                "defective":  False,
            }
            event_log.append(record)
            print(
                f"t={t_start:>5.1f} | PPR  {self.machine_id}"
                f" [{self.label}]: maintenance started"
            )

            yield self.hold(self.duration)

            record["finish"] = _to_wall_time(self.env.now())
            self.release(machine)
            print(
                f"t={self.env.now():>5.1f} | PPR  {self.machine_id}"
                f" [{self.label}]: maintenance completed"
            )

    class ShiftManager(sim.Component):
        """Sets operator resource capacity to 1/0 at shift start/end."""

        def __init__(self, operator_name: str, shifts: list[dict], **kwargs):
            self.operator_name = operator_name
            self.shifts = sorted(shifts, key=lambda s: s["shift_start_dt"])
            super().__init__(**kwargs)

        def process(self):
            resource = operators[self.operator_name]
            resource.set_capacity(0)

            for shift in self.shifts:
                start_off = _to_sim_time(shift["shift_start_dt"])
                end_off   = _to_sim_time(shift["shift_end_dt"])

                wait = start_off - self.env.now()
                if wait > 0:
                    yield self.hold(wait)

                resource.set_capacity(1)
                print(
                    f"t={self.env.now():>5.1f} |"
                    f" Operator {self.operator_name}: shift started"
                )

                yield self.hold(end_off - start_off)

                resource.set_capacity(0)
                print(
                    f"t={self.env.now():>5.1f} |"
                    f" Operator {self.operator_name}: shift ended"
                )

    class Job(sim.Component):
        def __init__(self, product_type: str, job_id: str, **kwargs):
            self.product_type = product_type
            self.job_id       = job_id
            super().__init__(**kwargs)

        def process(self):
            blank_type = blank_types[self.product_type]
            blank_res  = blank_resources[blank_type]

            # Consume one blank from inventory (never released)
            yield self.request(blank_res)
            print(
                f"t={self.env.now():>5.1f} | {self.job_id:<6s}"
                f" ({self.product_type}): blank '{blank_type}' acquired"
                f"  [stock left: {int(blank_res.available_quantity())}]"
            )

            for op in routes[self.product_type]:
                duration = processing_times[self.product_type][op]
                machine  = machines[op]

                # --- mode-specific: wait until prescribed start ---
                if mode == "scheduled":
                    _, prescribed_start, _ = schedule[(self.job_id, op)]
                    wait = prescribed_start - self.env.now()
                    if wait > 0:
                        yield self.hold(wait)

                yield self.request(machine)
                op_resource = yield from self._acquire_operator(op)

                t_start = self.env.now()
                record: dict = {
                    "job":        self.job_id,
                    "type":       "Production",
                    "product":    self.product_type,
                    "blank_type": blank_type,
                    "operation":  op,
                    "machine":    machine.name(),
                    "operator":   op_resource.name(),
                    "start":      _to_wall_time(t_start),
                    "finish":     None,
                    "duration":   duration,
                    "defective":  False,
                }
                event_log.append(record)

                yield self.hold(duration)

                p            = defect_probability.get(self.product_type, {}).get(op, 0.0)
                is_defective = random.random() < p
                record["defective"] = is_defective
                record["finish"]    = _to_wall_time(self.env.now())

                self.release(op_resource)
                self.release(machine)

                if is_defective:
                    print(
                        f"t={self.env.now():>5.1f} | {self.job_id:<6s}"
                        f" ({self.product_type}) op={op}: DEFECT detected"
                    )

            print(
                f"t={self.env.now():>5.1f} | {self.job_id:<6s}"
                f" ({self.product_type}): completed"
            )

        def _acquire_operator(self, machine_type: str):
            """
            Sub-generator: polls every 1 sim-minute for a free qualified operator.
            Machine is already held — no circular deadlock risk.
            """
            qualified = [
                n for n, s in skill_matrix.items()
                if s.get(machine_type, False)
            ]
            if not qualified:
                raise RuntimeError(
                    f"No operator is qualified for machine type '{machine_type}'"
                )
            while True:
                for name in qualified:
                    if operators[name].available_quantity() >= 1:
                        yield self.request(operators[name])
                        return operators[name]
                yield self.hold(1)

    # ---- Setup ------------------------------------------------------------

    # Maintenance windows
    for ppr in ppr_schedule:
        offset = _to_sim_time(ppr["start_dt"])
        if offset >= 0:
            Maintenance(
                machine_id   = ppr["machine"],
                start_offset = offset,
                duration     = ppr["duration"],
                label        = ppr.get("label", "PPR"),
                name         = f"PPR_{ppr['machine']}",
                env          = env,
            )

    # Shift managers (one per operator)
    op_shift_map: dict[str, list[dict]] = {}
    for entry in operator_schedule:
        op_shift_map.setdefault(entry["operator"], []).append(entry)
    for op_name, shifts in op_shift_map.items():
        ShiftManager(operator_name=op_name, shifts=shifts, env=env)

    # Jobs
    for product, job_id in _build_job_list():
        Job(product_type=product, job_id=job_id, name=job_id, env=env)

    # ---- Run --------------------------------------------------------------
    env.run()

    return pd.DataFrame(event_log)


# ---------------------------------------------------------------------------
# Visualisation
# ---------------------------------------------------------------------------

def _makespan_minutes(df: pd.DataFrame) -> float:
    """Return production makespan in minutes (PPR rows excluded)."""
    prod = df[df["type"] == "Production"]["finish"]
    return (prod.max() - PLANNING_START).total_seconds() / 60.0


def compare_and_show(df_fifo: pd.DataFrame, df_scheduled: pd.DataFrame) -> None:
    """
    Print a makespan comparison and display a dual-panel Gantt chart
    (FIFO on top, Scheduled below) in the browser.
    """
    ms_fifo  = _makespan_minutes(df_fifo)
    ms_sched = _makespan_minutes(df_scheduled)
    delta    = ms_fifo - ms_sched

    sep = "=" * 62
    print(sep)
    print("  Makespan comparison  /  Сравнение длительности")
    print(sep)
    print(f"  FIFO      : {ms_fifo:.0f} min")
    print(f"  Scheduled : {ms_sched:.0f} min")
    if delta > 0:
        print(f"  Gain      : -{delta:.0f} min  ({delta / ms_fifo * 100:.1f}% faster)")
    elif delta == 0:
        print("  No difference in makespan.")
    else:
        print(f"  FIFO is faster by {-delta:.0f} min (unexpected — check solver).")
    print()

    # Combine dataframes with a mode label for faceting
    df_f = df_fifo.copy()
    df_f["mode"] = f"FIFO  (makespan={ms_fifo:.0f} min)"

    df_s = df_scheduled.copy()
    df_s["mode"] = f"Scheduled  (makespan={ms_sched:.0f} min)"

    df_combined = pd.concat([df_f, df_s], ignore_index=True)

    color_map: dict[str, str] = {"—": "#95a5a6"}   # PPR rows → grey
    fig = px.timeline(
        df_combined,
        x_start   = "start",
        x_end     = "finish",
        y         = "machine",
        color     = "product",
        facet_row = "mode",
        hover_data = ["type", "job", "operation", "operator", "duration", "defective"],
        title     = "Production Schedule — FIFO vs Optimal",
        color_discrete_map = color_map,
    )
    # Reverse y-axis for each facet panel
    fig.for_each_yaxis(lambda ax: ax.update(autorange="reversed"))
    fig.update_layout(height=600)
    fig.show()
