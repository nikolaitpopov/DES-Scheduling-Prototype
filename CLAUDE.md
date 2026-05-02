# Machining Workshop Scheduling Prototype

## Project Overview

A research/demo prototype integrating three components to solve a job-shop scheduling problem for a machining workshop:

1. **DES** — Discrete Event Simulation (Salabim)
2. **AAS** — Asset Administration Shell (Eclipse BaSyx Python SDK)
3. **Solver** — Combinatorial optimization (OR-Tools CP-SAT)

The system models a machining workshop where jobs (workpieces) must be routed through machines in a fixed sequence of operations. The Solver computes an optimal schedule; the AAS stores the digital twin state; the DES validates and animates the schedule execution.

---

## Domain Model

**Job** — a workpiece/batch to be manufactured (product type × quantity).

**Operation** — a single machining step (e.g., turning, milling). Each operation requires a specific machine type and has a fixed processing time (norm).

**Machine** — a resource with capacity = 1 (no parallel processing on a single machine).

**Route** — an ordered list of operations for a product type (technological route / маршрутная карта).

**Schedule** — assignment of (job, operation) pairs to machines with start times, satisfying:
- precedence constraints (route order),
- resource constraints (one job per machine at a time),
- optional: due dates, makespan minimization.

### Current Data (des2.py)

```python
PLANNING_START = datetime(2025, 1, 6, 8, 0)  # planning period start (wall clock)

production_plan = {"A": 2, "B": 2, "C": 3}   # product: quantity

routes = {
    "A": ["op1", "op2", "op3"],
    "B": ["op1", "op3"],
    "C": ["op2", "op3"],
}

processing_times = {          # {product: {operation: minutes}}
    "A": {"op1": 3, "op2": 2, "op3": 4},
    "B": {"op1": 2, "op3": 3},
    "C": {"op2": 4, "op3": 2},
}

machine_types = ["op1", "op2", "op3"]  # 1 machine per type

# Blank type required per product (products can share a blank type)
blank_types = {
    "A": "blank_round",
    "B": "blank_square",
    "C": "blank_round",
}

# Available blank stock at production cycle launch (warehouse inventory)
blank_inventory = {
    "blank_round":  6,   # required: A×2 + C×3 = 5  →  1 spare
    "blank_square": 2,   # required: B×2 = 2         →  exact
}

# PPR schedule: machine id | start datetime | duration (minutes) | label
ppr_schedule = [
    {"machine": "op3", "start_dt": datetime(2025, 1, 6,  8,  0), "duration": 30, "label": "ТО-1"},
    {"machine": "op1", "start_dt": datetime(2025, 1, 6, 12,  0), "duration": 60, "label": "ТО-2"},
]

# Skill matrix: operator id → machine type → certified (True/False)
skill_matrix = {
    "Иванов И.И.":  {"op1": True,  "op2": True,  "op3": False},
    "Петров П.П.":  {"op1": False, "op2": True,  "op3": True},
    "Сидоров С.С.": {"op1": True,  "op2": False, "op3": True},
}

# Staffing schedule: operator id | shift_start_dt | shift_end_dt
operator_schedule = [
    {"operator": "Иванов И.И.",  "shift_start_dt": datetime(2025, 1, 6, 8, 0), "shift_end_dt": datetime(2025, 1, 6, 17, 0)},
    {"operator": "Петров П.П.",  "shift_start_dt": datetime(2025, 1, 6, 8, 0), "shift_end_dt": datetime(2025, 1, 6, 17, 0)},
    {"operator": "Сидоров С.С.", "shift_start_dt": datetime(2025, 1, 6, 8, 0), "shift_end_dt": datetime(2025, 1, 6, 17, 0)},
]

# Defect probability matrix: {product: {machine_type: P(defect)}}
defect_probability = {
    "A": {"op1": 0.05, "op2": 0.02, "op3": 0.10},
    "B": {"op1": 0.03, "op3": 0.07},
    "C": {"op2": 0.04, "op3": 0.06},
}
```

---

## Architecture

```
┌─────────────────────────────────────────────────────┐
│                  main.py / orchestrator              │
└────────┬──────────────────┬──────────────────┬───────┘
         │                  │                  │
    ┌────▼────┐        ┌────▼────┐       ┌─────▼─────┐
    │  AAS    │        │ Solver  │       │   DES     │
    │ BaSyx   │◄──────►│OR-Tools │──────►│ Salabim   │
    │ Python  │        │ CP-SAT  │       │           │
    └─────────┘        └─────────┘       └───────────┘
    Digital twin        Optimize          Validate &
    state store         schedule          visualize
```

### Data flow

1. **AAS** is populated with the workshop model (machines, jobs, routes, processing times).
2. **Solver** reads the model from AAS, computes an optimal schedule (minimize makespan), writes the resulting schedule back to AAS.
3. **DES** reads the schedule from AAS, replays it event-by-event, collects utilization metrics, generates a Gantt chart.

---

## Component Details

### DES — `des/simulation.py`

- Library: **Salabim** (prototyped in `des2.py`)
- Input: schedule dict `{job_id: [(machine, start, duration), ...]}`
- Behavior: each job first acquires a blank from inventory, then seizes a machine and a qualified operator for each operation in route order; Salabim validates feasibility (no conflicts)
- Output: event log → Pandas DataFrame → Plotly Gantt chart → `output/schedule.xlsx`
- Key classes:
  - `Job(sim.Component)` — `process()` coroutine: blank → machine → operator → hold → release
  - `Maintenance(sim.Component)` — seizes a machine for the PPR window duration
  - `ShiftManager(sim.Component)` — sets operator resource capacity to 1 at shift start, 0 at shift end
- Blank inventory modelled as `sim.Resource` (consumed, not released)
- Operators modelled as individual `sim.Resource(capacity=0..1)`
- PPR windows modelled as `Maintenance` components; appear in Gantt (grey)
- Defect sampling: `random.random() < p` at end of each operation
- All timestamps are absolute `datetime` objects anchored to `PLANNING_START`

### AAS — `aas/model.py`

- Library: **basyx-python-sdk** (`pip install basyx-python-sdk`)
- Key submodels:
  - `WorkshopConfiguration` — machines, capacity, availability calendar
  - `ProductionPlan` — jobs with product type, quantity, due dates
  - `TechnologicalRoutes` — operation sequences and processing norms
  - `Schedule` — solver output: (job, operation, machine, start, end) tuples
- Persistence: JSON file (`aas/workshop.json`)

### Solver — `solver/scheduler.py`

- Library: **OR-Tools** CP-SAT (`pip install ortools`)
- Problem type: Classic Job-Shop Scheduling (JSP)
- Objectives (flag-selectable): `makespan` | `tardiness`
- Output: `dict[tuple[job_id, op], tuple[machine, start, end]]`

---

## Technology Stack

| Component | Library | Install |
|-----------|---------|---------|
| DES | salabim >= 23.3 | `pip install salabim` |
| AAS | basyx-python-sdk | `pip install basyx-python-sdk` |
| Solver | ortools | `pip install ortools` |
| APS | ortools (extended) | same |
| Mobile API | fastapi, uvicorn | `pip install fastapi uvicorn` |
| Data | pandas, openpyxl | already in requirements.txt |
| Viz | plotly | already in requirements.txt |
| Tests | pytest | `pip install pytest` |

---

## Project Structure (target)

```
scheduling/
├── CLAUDE.md
├── requirements.txt
├── main.py                        # Orchestrator: AAS → Solver → DES
├── data/
│   ├── workshop_config.py         # Single source of truth for all constants
│   └── erp_config.py              # ERP connection config
├── aas/
│   ├── __init__.py
│   ├── model.py
│   └── workshop.json              # Persisted AAS (generated)
├── solver/
│   ├── __init__.py
│   └── scheduler.py               # Basic JSP (makespan, tardiness)
├── aps/
│   ├── __init__.py
│   ├── scheduler.py               # Extended CP-SAT (personnel, materials)
│   ├── scenarios.py               # Scenario management
│   ├── replanner.py               # Deviation-based replanning
│   └── objectives.py              # Optimisation criteria
├── erp_adapter/
│   ├── __init__.py
│   ├── client.py
│   ├── mapper.py
│   └── mock_server.py
├── mobile_api/
│   ├── __init__.py
│   ├── main.py
│   ├── routes/
│   │   ├── operators.py
│   │   ├── tasks.py
│   │   └── facts.py
│   └── sync.py
├── des/
│   ├── __init__.py
│   └── simulation.py
├── tests/
│   ├── test_config.py
│   ├── test_solver.py
│   ├── test_des.py
│   ├── test_aas.py
│   ├── test_main.py
│   ├── test_erp.py
│   ├── test_aps.py
│   └── test_mobile_api.py
└── output/
    ├── schedule.xlsx
    └── facts.json
```

---

## Development Guidelines

- Keep data definitions in one place: `data/workshop_config.py`.
- AAS is the single source of truth at runtime.
- Salabim simulation must consume the exact schedule produced by the Solver (validation only).
- Use Python type hints throughout. Keep functions pure where possible.
- Time unit: **minutes** (integer). Internal simulation time is offset from `PLANNING_START`.
- Each task has a corresponding test file in `tests/`. Run `pytest tests/test_<module>.py` to verify.

---

## Key Commands

```bash
# Install dependencies
pip install -r requirements.txt

# Run existing DES prototype
python des2.py

# Run full pipeline
python main.py --objective makespan
python main.py --objective tardiness
python main.py --objective weighted --weights '{"makespan":0.5,"tardiness":0.3,"setup_time":0.2}'

# Run scenarios
python main.py --mode scenarios

# Replan from facts file
python main.py --mode replan --facts output/facts.json

# Run all tests
pytest tests/

# Run single task tests
pytest tests/test_config.py -v
```

---

## Current Status

| Component | Status | File |
|-----------|--------|------|
| DES (Salabim) | ✅ Prototype — PPR, operators, skill matrix, defects, Gantt, Excel | `des2.py` |
| data/workshop_config.py | ❌ Not started | — |
| solver/scheduler.py | ❌ Not started | — |
| des/simulation.py | ❌ Not started | — |
| aas/model.py | ❌ Not started | — |
| main.py | ❌ Not started | — |
| aps/ | ❌ Not started | — |
| erp_adapter/ | ❌ Not started | — |
| mobile_api/ + mobile/ | ❌ Not started | — |

---

## Build Tasks

> Each task must pass its auto-test before the pipeline marks it APPROVED.
> Run: `pytest tests/test_<module>.py -v`

---

### Task 1 — `data/workshop_config.py`

**What to build:**
Extract all constants from `des2.py` into a single shared module. Add `due_dates` dict.
All other modules import exclusively from here — no duplicated constants anywhere.

```python
# data/workshop_config.py additions
due_dates = {
    "A": 480,   # minutes from PLANNING_START
    "B": 300,
    "C": 600,
}
```

**Done when:** `pytest tests/test_config.py` passes.

```python
# tests/test_config.py
from data.workshop_config import (
    PLANNING_START, production_plan, routes, processing_times,
    machine_types, blank_types, blank_inventory, ppr_schedule,
    skill_matrix, operator_schedule, defect_probability, due_dates,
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
        assert blank_inventory[blank] >= needed, \
            f"Insufficient stock for {blank}"

def test_skill_matrix_covers_all_operators_and_machines():
    for operator in skill_matrix:
        assert set(skill_matrix[operator].keys()) == set(machine_types)
```

---

### Task 2 — `solver/scheduler.py`

**What to build:**
OR-Tools CP-SAT job-shop solver. Two objectives selectable via `objective` parameter:
- `"makespan"` — minimise `max(end[job, last_op])`
- `"tardiness"` — minimise `∑ max(0, end[job, last_op] − due_date[product])`

PPR windows from `ppr_schedule` are added as fixed no-overlap intervals per machine.

Return format:
```python
{
    "status": "OPTIMAL" | "FEASIBLE" | "INFEASIBLE",
    "makespan": int,                          # minutes
    "total_tardiness": int,                   # minutes (0 for makespan objective)
    "schedule": {
        (job_id, op): (machine, start, end),  # all integers (minutes)
        ...
    }
}
```

**Done when:** `pytest tests/test_solver.py` passes.

```python
# tests/test_solver.py
from solver.scheduler import solve

def test_makespan_returns_feasible():
    result = solve(objective="makespan")
    assert result["status"] in ("OPTIMAL", "FEASIBLE")
    assert isinstance(result["makespan"], int)
    assert result["makespan"] > 0

def test_tardiness_returns_feasible():
    result = solve(objective="tardiness")
    assert result["status"] in ("OPTIMAL", "FEASIBLE")
    assert "total_tardiness" in result
    assert result["total_tardiness"] >= 0

def test_all_jobs_scheduled():
    from data.workshop_config import production_plan, routes
    result = solve(objective="makespan")
    scheduled_jobs = {job for (job, _) in result["schedule"].keys()}
    for product, qty in production_plan.items():
        for i in range(qty):
            assert f"{product}_{i}" in scheduled_jobs

def test_no_machine_overlap():
    from data.workshop_config import machine_types
    result = solve(objective="makespan")
    for machine in machine_types:
        ops = sorted(
            [(s, e) for (_, _), (m, s, e) in result["schedule"].items() if m == machine],
            key=lambda x: x[0],
        )
        for i in range(len(ops) - 1):
            assert ops[i][1] <= ops[i + 1][0], f"Overlap on machine {machine}"

def test_precedence_constraints():
    from data.workshop_config import routes
    result = solve(objective="makespan")
    schedule = result["schedule"]
    for (job, op), (_, start, end) in schedule.items():
        product = job.split("_")[0]
        op_list = routes[product]
        idx = op_list.index(op)
        if idx > 0:
            prev_op = op_list[idx - 1]
            _, _, prev_end = schedule[(job, prev_op)]
            assert prev_end <= start, \
                f"Precedence violated: {job}/{op}"
```

---

### Task 3 — `des/simulation.py`

**What to build:**
Refactor `des2.py` into a clean module with a single entry point:
```python
def run_simulation(mode: str, schedule: dict | None = None) -> pd.DataFrame:
    ...
```

Two modes:
- `"fifo"` — jobs seize machine as soon as it is free (baseline, no prescribed starts)
- `"scheduled"` — jobs `yield self.hold(prescribed_start − env.now())` before seizing machine

All data imported from `data/workshop_config.py`. Export to `output/schedule.xlsx` via `pathlib.Path`.
Preserve classes `Job`, `Maintenance`, `ShiftManager`.

**Done when:** `pytest tests/test_des.py` passes.

```python
# tests/test_des.py
import pandas as pd
from pathlib import Path
from des.simulation import run_simulation
from solver.scheduler import solve

def test_fifo_returns_dataframe():
    df = run_simulation(mode="fifo")
    assert isinstance(df, pd.DataFrame)
    required_cols = {"job_id", "operation", "machine", "start_dt", "end_dt"}
    assert required_cols.issubset(df.columns)

def test_fifo_all_operations_present():
    from data.workshop_config import production_plan, routes
    df = run_simulation(mode="fifo")
    total_ops = sum(
        qty * len(routes[p]) for p, qty in production_plan.items()
    )
    assert len(df[df["job_id"] != "PPR"]) == total_ops

def test_scheduled_mode_honours_solver_starts():
    result = solve(objective="makespan")
    df = run_simulation(mode="scheduled", schedule=result["schedule"])
    assert len(df) > 0
    # no machine conflicts in output
    for machine in df["machine"].unique():
        ops = df[df["machine"] == machine].sort_values("start_dt")
        for i in range(len(ops) - 1):
            assert ops.iloc[i]["end_dt"] <= ops.iloc[i + 1]["start_dt"]

def test_excel_export_created(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "output").mkdir()
    run_simulation(mode="fifo")
    assert (tmp_path / "output" / "schedule.xlsx").exists()
```

---

### Task 4 — `aas/model.py`

**What to build:**
BaSyx AAS with four submodels. Key public functions:
```python
def build_aas() -> basyx.aas.model.AssetAdministrationShell
def write_schedule_to_aas(aas, schedule: dict) -> None
def read_schedule_from_aas(aas) -> dict
def save_aas(aas, path: Path) -> None
def load_aas(path: Path) -> basyx.aas.model.AssetAdministrationShell
```

Submodels: `WorkshopConfiguration`, `ProductionPlan` (incl. due_dates), `TechnologicalRoutes`, `Schedule`.

**Done when:** `pytest tests/test_aas.py` passes.

```python
# tests/test_aas.py
from pathlib import Path
from aas.model import build_aas, write_schedule_to_aas, read_schedule_from_aas, save_aas, load_aas
from solver.scheduler import solve

def test_aas_builds():
    aas = build_aas()
    assert aas is not None

def test_schedule_roundtrip():
    aas = build_aas()
    schedule = solve(objective="makespan")["schedule"]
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
    from data.workshop_config import due_dates
    aas = build_aas()
    # due_dates must be readable back from ProductionPlan submodel
    recovered = read_schedule_from_aas(aas)  # indirect: build doesn't fail
    assert aas is not None
```

---

### Task 5 — `main.py`

**What to build:**
Orchestrator pipeline:
1. `build_aas()` — populate digital twin
2. `solve(objective)` — compute schedule
3. `write_schedule_to_aas()` — persist result
4. `run_simulation(mode="scheduled")` — validate
5. `run_simulation(mode="fifo")` — compute baseline
6. Print comparison: FIFO makespan vs optimal makespan
7. CLI: `--objective [makespan|tardiness]`

**Done when:** `pytest tests/test_main.py` passes.

```python
# tests/test_main.py
import subprocess
from pathlib import Path

def _run(args=""):
    return subprocess.run(
        f"python main.py {args}".split(),
        capture_output=True, text=True
    )

def test_pipeline_makespan():
    r = _run("--objective makespan")
    assert r.returncode == 0, r.stderr
    assert Path("output/schedule.xlsx").exists()

def test_pipeline_tardiness():
    r = _run("--objective tardiness")
    assert r.returncode == 0, r.stderr

def test_comparison_printed():
    r = _run("--objective makespan")
    assert "FIFO" in r.stdout
    assert "optimal" in r.stdout.lower()

def test_invalid_objective_exits_cleanly():
    r = _run("--objective unknown")
    assert r.returncode != 0
```

---

### Task 6 — `erp_adapter/`

**What to build:**
- `client.py` — `fetch_production_orders(base_url, auth)` and `post_operation_facts(base_url, auth, facts)`
- `mapper.py` — maps raw 1С dicts → internal `production_plan`, `due_dates`, `routes`
- `mock_server.py` — FastAPI app serving test orders from `data/workshop_config.py`; run with `python -m erp_adapter.mock_server`

**Done when:** `pytest tests/test_erp.py` passes.

```python
# tests/test_erp.py
import threading, time, requests
from erp_adapter.mapper import map_to_production_plan

def test_mapper_basic():
    raw = [{
        "order_id": "ПЗ-001", "product_type": "A", "quantity": 2,
        "due_date_iso": "2025-01-06T17:00:00", "priority": 1,
        "route_code": "МАРШРУТ-А",
    }]
    result = map_to_production_plan(raw)
    assert result["production_plan"]["A"] == 2
    assert "due_dates" in result
    assert result["due_dates"]["A"] > 0

def test_mapper_aggregates_same_product():
    raw = [
        {"order_id": "ПЗ-001", "product_type": "A", "quantity": 2,
         "due_date_iso": "2025-01-06T17:00:00", "priority": 1, "route_code": "МАРШРУТ-А"},
        {"order_id": "ПЗ-002", "product_type": "A", "quantity": 3,
         "due_date_iso": "2025-01-06T17:00:00", "priority": 1, "route_code": "МАРШРУТ-А"},
    ]
    result = map_to_production_plan(raw)
    assert result["production_plan"]["A"] == 5

def test_mock_server_returns_orders():
    from erp_adapter.mock_server import create_app
    import uvicorn, threading
    app = create_app()
    server = threading.Thread(
        target=uvicorn.run,
        kwargs={"app": app, "host": "127.0.0.1", "port": 18765, "log_level": "error"},
        daemon=True,
    )
    server.start()
    time.sleep(1)
    r = requests.get("http://127.0.0.1:18765/production_orders")
    assert r.status_code == 200
    assert "production_orders" in r.json()
```

---

### Task 7 — `aps/`

**What to build:**
Extended CP-SAT solver with personnel and material constraints, multi-criteria objectives,
scenario management, and deviation-based replanning.

Files:
- `aps/objectives.py` — `ObjectiveStrategy` enum + weights
- `aps/scheduler.py` — `solve_aps(objective, weights=None)` with operator assignment
- `aps/scenarios.py` — `PlanningScenario`, `ScenarioResult`, `run_scenarios()`, `select_scenario()`
- `aps/replanner.py` — `ProductionFact`, `detect_deviations()`, `replan()`

**Done when:** `pytest tests/test_aps.py` passes.

```python
# tests/test_aps.py
from aps.scheduler import solve_aps
from aps.scenarios import run_scenarios, PlanningScenario, ObjectiveStrategy
from aps.replanner import detect_deviations, replan, ProductionFact

def test_aps_makespan_feasible():
    result = solve_aps(objective="makespan")
    assert result["status"] in ("OPTIMAL", "FEASIBLE")

def test_aps_respects_skill_matrix():
    from data.workshop_config import skill_matrix
    result = solve_aps(objective="makespan")
    for (job, op), (machine, start, end, operator) in result["schedule"].items():
        assert skill_matrix[operator][machine], \
            f"Operator {operator} not certified for {machine}"

def test_aps_operator_no_overlap():
    result = solve_aps(objective="makespan")
    from collections import defaultdict
    by_operator = defaultdict(list)
    for (_, _), (_, start, end, operator) in result["schedule"].items():
        by_operator[operator].append((start, end))
    for op_id, intervals in by_operator.items():
        intervals.sort()
        for i in range(len(intervals) - 1):
            assert intervals[i][1] <= intervals[i + 1][0], \
                f"Operator {op_id} double-booked"

def test_two_scenarios_run():
    scenarios = [
        PlanningScenario("S1", ObjectiveStrategy.MAKESPAN, {}, {}, "min makespan"),
        PlanningScenario("S2", ObjectiveStrategy.TARDINESS, {}, {}, "min tardiness"),
    ]
    results = run_scenarios(scenarios)
    assert len(results) == 2
    assert all(r.solver_status in ("OPTIMAL", "FEASIBLE") for r in results)

def test_detect_deviations():
    from solver.scheduler import solve
    schedule = solve(objective="makespan")["schedule"]
    # Simulate a job starting 30 min late
    first_key = next(iter(schedule))
    _, planned_start, _ = schedule[first_key]
    job_id, op = first_key
    facts = [ProductionFact(job_id, op,
                            actual_start=planned_start + 30,
                            actual_end=None, status="in_progress")]
    deviations = detect_deviations(schedule, facts, threshold_minutes=15)
    assert len(deviations) >= 1

def test_replan_returns_schedule():
    from solver.scheduler import solve
    schedule = solve(objective="makespan")["schedule"]
    facts = []
    new_schedule = replan(schedule, facts, objective="makespan")
    assert isinstance(new_schedule, dict)
    assert len(new_schedule) > 0
```

---

### Task 8 — `mobile_api/`

> **Note:** Mobile app UI screens are specified as ASCII mockups below.
> These mockups are the authoritative UI spec for the Builder.
> Full visual mockups (if needed for stakeholder presentation) are prepared
> after Task 7 is complete, when API contracts are stable.

**What to build:**
FastAPI server with three route groups. No React Native app in this task —
backend only. The mobile/ directory is out of scope for automated build.

```
mobile_api/
├── main.py          # FastAPI app factory
├── routes/
│   ├── operators.py # GET /operators
│   ├── tasks.py     # GET /tasks?operator_id=...
│   └── facts.py     # POST /facts
└── sync.py          # write fact to AAS + trigger replan if deviation > threshold
```

**Done when:** `pytest tests/test_mobile_api.py` passes.

```python
# tests/test_mobile_api.py
from fastapi.testclient import TestClient
from mobile_api.main import app

client = TestClient(app)

def test_get_operators():
    r = client.get("/operators")
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, list)
    assert len(data) > 0
    assert "id" in data[0] and "name" in data[0]

def test_get_tasks_known_operator():
    r = client.get("/tasks?operator_id=Иванов И.И.")
    assert r.status_code == 200
    tasks = r.json()
    assert isinstance(tasks, list)
    if tasks:
        assert "job_id" in tasks[0]
        assert "operation" in tasks[0]
        assert "planned_start" in tasks[0]

def test_get_tasks_unknown_operator_returns_empty():
    r = client.get("/tasks?operator_id=Неизвестный")
    assert r.status_code == 200
    assert r.json() == []

def test_post_fact_accepted():
    r = client.post("/facts", json={
        "job_id": "A_0", "operation": "op1",
        "actual_start": 0, "actual_end": 3, "status": "done"
    })
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "accepted"
    assert "replan_triggered" in body

def test_post_fact_large_deviation_triggers_replan():
    r = client.post("/facts", json={
        "job_id": "A_0", "operation": "op1",
        "actual_start": 0, "actual_end": 120,   # 117 min late → deviation > threshold
        "status": "done"
    })
    assert r.status_code == 200
    assert r.json()["replan_triggered"] is True
```

---

## Mobile App UI Specification (ASCII Mockups)

> Used as Builder input for Task 8 and any future React Native implementation.
> UX constraints: buttons ≥ 60px, work-glove friendly, colour-coded status,
> offline queue with sync-on-reconnect, no password — operator selected from list.

### Screen 1 — LoginScreen

```
┌─────────────────────────────────┐
│     🏭 Цеховой терминал         │
│                                 │
│     Выберите оператора:         │
│                                 │
│  ┌───────────────────────────┐  │
│  │  Иванов И.И.              │  │  ← tap → enters ShiftTaskScreen
│  ├───────────────────────────┤  │
│  │  Петров П.П.              │  │
│  ├───────────────────────────┤  │
│  │  Сидоров С.С.             │  │
│  └───────────────────────────┘  │
│                                 │
│  Дата: 06.01.2025  Смена: день  │
└─────────────────────────────────┘

Interactions:
- Tap row → immediate login, no password
- Operator list fetched from GET /operators on app start
- If offline: last cached list shown, badge "офлайн" displayed
```

### Screen 2 — ShiftTaskScreen

```
┌─────────────────────────────────┐
│  ← Иванов И.И.  08:00–17:00    │
│  Смена: 5 операций              │
├─────────────────────────────────┤
│ ░░ ожидание                     │
│  ПЗ-000123 · Изделие A · op1   │
│  Станок: op1  │  Норма: 3 мин  │
│  Плановый старт: 08:00         │
│         [ НАЧАТЬ ОПЕРАЦИЮ ]    │  ← 60px+ button, grey → active on tap
├─────────────────────────────────┤
│ ░░ ожидание                     │
│  ПЗ-000124 · Изделие A · op1   │
│  Станок: op1  │  Норма: 3 мин  │
│  Плановый старт: 08:03         │
│         [ НАЧАТЬ ОПЕРАЦИЮ ]    │
├─────────────────────────────────┤
│ ✅ выполнено                    │
│  ПЗ-000121 · Изделие B · op1   │
│  Факт: 08:00 – 08:02           │
└─────────────────────────────────┘

Status colours:
  grey   = ожидание (waiting)
  yellow = в работе (in progress)
  green  = выполнено (done)
  red    = брак (defect)

Interactions:
- [ НАЧАТЬ ОПЕРАЦИЮ ] → navigates to OperationDetailScreen
- Completed rows collapsed by default, expandable
- Pull-to-refresh fetches GET /tasks?operator_id=...
- Banner shown when schedule is updated: "📅 Расписание обновлено"
```

### Screen 3 — OperationDetailScreen

```
┌─────────────────────────────────┐
│  ← Назад                        │
│                                 │
│   op1 · ПЗ-000123 · Изделие A  │
│   Станок: op1                   │
│                                 │
│        ⏱  00:02:14              │  ← live timer (норма: 3 мин)
│        норма: 3 мин             │
│                                 │
│  ┌─────────────────────────┐   │
│  │      ЗАВЕРШИТЬ          │   │  ← 60px+, green
│  └─────────────────────────┘   │
│                                 │
│  Результат:                     │
│                                 │
│  Годных:    [ − ]  2  [ + ]    │
│  Брак:      [ − ]  0  [ + ]    │
│  Отходы:    [ − ]  0  [ + ]    │
│                                 │
│  Итого: 2 из 2                  │
└─────────────────────────────────┘

Interactions:
- Timer starts when screen opens (operation start recorded)
- [ + ] / [ − ] buttons adjust counters; Годных + Брак ≤ production_plan qty
- [ ЗАВЕРШИТЬ ] → POST /facts, returns to ShiftTaskScreen
- If POST fails (offline): fact stored in AsyncStorage queue, synced on reconnect
- Timer colour: green < норма, yellow 100–150% норма, red > 150%
```

### Screen 4 — ReportScreen

```
┌─────────────────────────────────┐
│  Итоги смены — Иванов И.И.      │
│  06.01.2025  08:00–17:00        │
├─────────────────────────────────┤
│  Выполнено операций:   4 / 5   │
│  Годных изделий:       7       │
│  Брак:                 0       │
│  Отходы:               0       │
├─────────────────────────────────┤
│  Среднее время операции:        │
│    op1: 2.8 мин  (норма 3 мин) │
├─────────────────────────────────┤
│  Статус синхронизации: ✅ OK    │
│                                 │
│       [ ЗАКРЫТЬ СМЕНУ ]        │
└─────────────────────────────────┘

Interactions:
- [ ЗАКРЫТЬ СМЕНУ ] → logs out, returns to LoginScreen
- Sync status shows ✅ / ⚠️ N pending (if offline queue not empty)
```

---

## Extended Architecture (full)

```
┌──────────────────────────────────────────────────────────────────┐
│                        1С ERP                                    │
│   HTTP-сервис: производственные заказы, запись факта             │
└────────────────────────┬─────────────────────────────────────────┘
                         │ erp_adapter/
                         ▼
┌──────────────────────────────────────────────────────────────────┐
│                    main.py / orchestrator                        │
└───┬──────────────────┬──────────────────┬────────────────────────┘
    │                  │                  │
┌───▼───┐        ┌─────▼─────┐      ┌────▼────┐
│  AAS  │◄──────►│    APS    │─────►│   DES   │
│ BaSyx │        │ aps/      │      │ Salabim │
│       │        │ scheduler │      │         │
│       │        │ scenarios │      └─────────┘
│       │        │ replanner │
└───────┘        └─────▲─────┘
                        │ ProductionFact
                 ┌──────┴──────┐
                 │ mobile_api/ │◄─── 📱 React Native (Expo)
                 │  FastAPI    │     mobile/ (out of MAS scope)
                 └─────────────┘
```

---

*Last updated: 2026-05-02*
