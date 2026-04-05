import random
import sys
from pathlib import Path

# Ensure project root is on sys.path regardless of working directory
sys.path.insert(0, str(Path(__file__).resolve().parent))

import salabim as sim
import pandas as pd
import plotly.express as px
from datetime import datetime, timedelta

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
)

sim.yieldless(False)

# Uncomment for reproducible defect sampling across runs:
# random.seed(42)

# =========================================================
# Helpers  /  Вспомогательные функции
# =========================================================

def to_sim_time(dt: datetime) -> float:
    """Absolute datetime → simulation offset in minutes from PLANNING_START."""
    return (dt - PLANNING_START).total_seconds() / 60.0


def to_wall_time(sim_minutes: float) -> datetime:
    """Simulation offset in minutes → wall-clock datetime."""
    return PLANNING_START + timedelta(minutes=sim_minutes)


# =========================================================
# Pre-flight checks  /  Предстартовые проверки
# =========================================================

# --- Blank inventory ---
print("=" * 62)
print("  Blank inventory  /  Проверка заготовок")
print("=" * 62)
_required_blanks: dict[str, int] = {}
for _p, _q in production_plan.items():
    _bt = blank_types[_p]
    _required_blanks[_bt] = _required_blanks.get(_bt, 0) + _q

_any_shortage = False
for _bt, _needed in _required_blanks.items():
    _have = blank_inventory.get(_bt, 0)
    _gap  = _needed - _have
    if _gap > 0:
        _status = f"SHORTAGE — {_gap} missing!"
        _any_shortage = True
    elif _gap == 0:
        _status = "OK (exact)"
    else:
        _status = f"OK (+{-_gap} spare)"
    print(f"  {_bt:<20s}  need={_needed}  have={_have}  →  {_status}")
if _any_shortage:
    print("\n  WARNING: jobs without blanks will block indefinitely.")
print()

# --- Operator coverage ---
print("=" * 62)
print("  Operator coverage  /  Покрытие операторов")
print("=" * 62)
for _mt in machine_types:
    _q_ops = [n for n, s in skill_matrix.items() if s.get(_mt, False)]
    if _q_ops:
        print(f"  {_mt}  →  {len(_q_ops)} qualified: {', '.join(_q_ops)}")
    else:
        print(f"  {_mt}  →  WARNING: no qualified operator!")
print()

# --- PPR schedule ---
print("=" * 62)
print("  PPR schedule  /  График ППР")
print("=" * 62)
for _ppr in ppr_schedule:
    _t = to_sim_time(_ppr["start_dt"])
    if _t < 0:
        print(f"  {_ppr['label']:<8s}  SKIPPED (before planning start)")
    else:
        print(
            f"  {_ppr['label']:<8s}  machine={_ppr['machine']}  "
            f"start=+{_t:.0f} min ({_ppr['start_dt'].strftime('%H:%M')})  "
            f"duration={_ppr['duration']} min"
        )
print()

# =========================================================
# Event log
# =========================================================

event_log: list[dict] = []

# =========================================================
# Salabim components
# =========================================================

class Maintenance(sim.Component):
    """
    Seizes a machine for the duration of a planned maintenance window (ППР/ТО).
    Enters the machine's request queue like any job — first-come-first-served.
    """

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
            "start":      to_wall_time(t_start),
            "finish":     None,
            "duration":   self.duration,
            "defective":  False,
        }
        event_log.append(record)
        print(
            f"t={t_start:>5.1f} | PPR  {self.machine_id} [{self.label}]:"
            f" maintenance started"
        )

        yield self.hold(self.duration)

        record["finish"] = to_wall_time(self.env.now())
        self.release(machine)
        print(
            f"t={self.env.now():>5.1f} | PPR  {self.machine_id} [{self.label}]:"
            f" maintenance completed"
        )


class ShiftManager(sim.Component):
    """
    Controls one operator's availability by setting the resource capacity
    to 1 during each shift window and 0 outside of it.
    An operator who is mid-operation when the shift ends keeps working
    until that operation is done (capacity goes to 0 but the claim is honoured).
    """

    def __init__(self, operator_name: str, shifts: list[dict], **kwargs):
        self.operator_name = operator_name
        self.shifts = sorted(shifts, key=lambda s: s["shift_start_dt"])
        super().__init__(**kwargs)

    def process(self):
        resource = operators[self.operator_name]
        resource.set_capacity(0)   # unavailable until first shift starts

        for shift in self.shifts:
            start_offset = to_sim_time(shift["shift_start_dt"])
            end_offset   = to_sim_time(shift["shift_end_dt"])

            wait = start_offset - self.env.now()
            if wait > 0:
                yield self.hold(wait)

            resource.set_capacity(1)
            print(
                f"t={self.env.now():>5.1f} | Operator {self.operator_name}:"
                f" shift started"
            )

            yield self.hold(end_offset - start_offset)

            resource.set_capacity(0)
            print(
                f"t={self.env.now():>5.1f} | Operator {self.operator_name}:"
                f" shift ended"
            )


class Job(sim.Component):
    def __init__(self, product_type: str, *args, **kwargs):
        self.product_type = product_type
        super().__init__(*args, **kwargs)

    def process(self):
        blank_type = blank_types[self.product_type]
        blank_res  = blank_resources[blank_type]

        # Acquire one blank from inventory (consumed — never released).
        # Blocks until stock is available.
        yield self.request(blank_res)
        print(
            f"t={self.env.now():>5.1f} | {self.name():<6s} ({self.product_type}):"
            f" blank '{blank_type}' acquired"
            f"  [stock left: {int(blank_res.available_quantity())}]"
        )

        for op in routes[self.product_type]:
            machine  = machines[op]
            duration = processing_times[self.product_type][op]

            # Step 1: seize the machine (blocks if busy or in PPR)
            yield self.request(machine)

            # Step 2: seize a qualified, available operator
            op_resource = yield from self._acquire_operator(op)

            t_start = self.env.now()
            record: dict = {
                "job":        self.name(),
                "type":       "Production",
                "product":    self.product_type,
                "blank_type": blank_type,
                "operation":  op,
                "machine":    machine.name(),
                "operator":   op_resource.name(),
                "start":      to_wall_time(t_start),
                "finish":     None,
                "duration":   duration,
                "defective":  False,
            }
            event_log.append(record)

            yield self.hold(duration)

            # Defect sampling — checked once at end of operation
            p = defect_probability.get(self.product_type, {}).get(op, 0.0)
            is_defective = random.random() < p
            record["defective"] = is_defective
            record["finish"]    = to_wall_time(self.env.now())

            self.release(op_resource)
            self.release(machine)

            if is_defective:
                print(
                    f"t={self.env.now():>5.1f} | {self.name():<6s}"
                    f" ({self.product_type}) op={op}: ⚠ DEFECT detected"
                )

        print(
            f"t={self.env.now():>5.1f} | {self.name():<6s}"
            f" ({self.product_type}): completed"
        )

    def _acquire_operator(self, machine_type: str):
        """
        Sub-generator: polls qualified operators every 1 sim-minute
        until one is available and claimed.  Returns the acquired sim.Resource.

        Design notes:
        - Machine is already held when this runs — no deadlock risk because
          operators never hold machines, so there is no circular dependency.
        - Polling granularity of 1 min is a deliberate prototype trade-off;
          replace with a Salabim State/Queue trigger for production use.
        """
        qualified_names: list[str] = [
            n for n, s in skill_matrix.items()
            if s.get(machine_type, False)
        ]
        if not qualified_names:
            raise RuntimeError(
                f"No operator is qualified for machine type '{machine_type}'"
            )

        while True:
            for name in qualified_names:
                # available_quantity() >= 1  →  operator is on shift and free
                if operators[name].available_quantity() >= 1:
                    yield self.request(operators[name])
                    # Check-then-request is atomic in single-threaded DES:
                    # no other component can run between the guard and the yield.
                    return operators[name]

            # All qualified operators are busy or off-shift — wait and retry
            yield self.hold(1)


# =========================================================
# Simulation setup
# =========================================================

env = sim.Environment(trace=False)

# Consumable blank stock (claimed but never released)
blank_resources: dict[str, sim.Resource] = {
    bt: sim.Resource(name=bt, capacity=qty)
    for bt, qty in blank_inventory.items()
}

# Machines — capacity = 1 (no parallel processing on a single machine)
machines: dict[str, sim.Resource] = {
    op: sim.Resource(name=op, capacity=1)
    for op in machine_types
}

# Operators — capacity starts at 0; ShiftManager activates them at shift start
operators: dict[str, sim.Resource] = {
    name: sim.Resource(name=name, capacity=0)
    for name in skill_matrix
}

# -- Maintenance windows (PPR) --
for _ppr in ppr_schedule:
    _offset = to_sim_time(_ppr["start_dt"])
    if _offset >= 0:
        Maintenance(
            machine_id   = _ppr["machine"],
            start_offset = _offset,
            duration     = _ppr["duration"],
            label        = _ppr.get("label", "PPR"),
            name         = f"PPR_{_ppr['machine']}",
            env          = env,
        )

# -- Shift managers (one per operator) --
_op_shift_map: dict[str, list[dict]] = {}
for _entry in operator_schedule:
    _op_shift_map.setdefault(_entry["operator"], []).append(_entry)

for _op_name, _shifts in _op_shift_map.items():
    ShiftManager(operator_name=_op_name, shifts=_shifts, env=env)

# -- Jobs --
job_counter = 0
for product, qty in production_plan.items():
    for _ in range(qty):
        job_counter += 1
        Job(name=f"J{job_counter}", product_type=product, env=env)

env.run()

# =========================================================
# Results  /  Результаты
# =========================================================

df = pd.DataFrame(event_log)
print()
print(df.to_string(index=False))

# Defect summary
defects = df[df["defective"] == True]
print()
print("=" * 62)
if not defects.empty:
    print("  Defects detected  /  Обнаруженные дефекты")
    print("=" * 62)
    print(
        defects[["job", "product", "operation", "machine", "operator"]]
        .to_string(index=False)
    )
else:
    print("  No defects detected in this run.")
print()

# Gantt chart
# PPR windows → neutral grey; jobs of the same product type → same colour
_color_map: dict[str, str] = {"—": "#95a5a6"}  # "—" is the product value for PPR rows

fig = px.timeline(
    df,
    x_start    = "start",
    x_end      = "finish",
    y          = "machine",
    color      = "product",
    hover_data = [
        "type", "job", "operation",
        "operator", "duration", "defective",
    ],
    title             = "Production Schedule — Machining Workshop",
    color_discrete_map = _color_map,
)
fig.update_yaxes(autorange="reversed")
fig.show()

df.to_excel(r"C:\Users\Nikolai\projects\scheduling\schedule.xlsx", index=False)
