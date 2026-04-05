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
    └─────────┘        └─────────┘       └─────────── ┘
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
- Output: event log → Pandas DataFrame → Plotly Gantt chart → `schedule.xlsx` (currently exported to project root; target: `output/schedule.xlsx`)
- Key classes:
  - `Job(sim.Component)` — `process()` coroutine: blank → machine → operator → hold → release; `_acquire_operator()` sub-generator polls for a free qualified operator
  - `Maintenance(sim.Component)` — seizes a machine for the PPR window duration; queues like a job (FIFO)
  - `ShiftManager(sim.Component)` — sets operator resource capacity to 1 at shift start, 0 at shift end; mid-operation claims are honoured past shift end
- Blank inventory modelled as `sim.Resource` (claimed but never released = consumed); one resource per blank type; pre-flight check warns about shortages before simulation starts
- Operators modelled as individual `sim.Resource(capacity=0..1)`; capacity managed by `ShiftManager`; qualified operator selected per operation via `skill_matrix`
- PPR windows modelled as `Maintenance` components; PPR entries appear in event log and Gantt (grey colour)
- Defect sampling: `random.random() < p` at end of each operation; result recorded in `defective` column; defect summary printed after simulation
- All timestamps are absolute `datetime` objects anchored to `PLANNING_START`; simulation internal unit remains **minutes**
- Not modelled: logistics time between operations, inter-operation QC, emergency repair

### AAS — `aas/model.py`

- Library: **basyx-python-sdk** (`pip install basyx-python-sdk`)
- Stores the workshop digital twin as an AAS object model (IEC 62890 / IIoT standard)
- Key submodels:
  - `WorkshopConfiguration` — machines, capacity, availability calendar
  - `ProductionPlan` — jobs with product type and quantity
  - `TechnologicalRoutes` — operation sequences and processing norms
  - `Schedule` — solver output: (job, operation, machine, start, end) tuples
- Persistence: JSON file (`aas/workshop.json`) via `basyx.aas.adapter.json`

### Solver — `solver/scheduler.py`

- Library: **OR-Tools** CP-SAT (`pip install ortools`)
- Problem type: **Flexible Job-Shop Scheduling Problem (FJSSP)** — simplified to fixed-machine (classic JSP) for now
- Objective: minimize **makespan** (total completion time)
- Constraints:
  - Each operation starts after the previous one in the route finishes (precedence)
  - Each machine processes at most one job at a time (no-overlap)
- Output: `dict[tuple[job_id, op], tuple[machine, start, end]]`

---

## Project Structure (target)

```
scheduling/
├── CLAUDE.md
├── requirements.txt
├── main.py                  # Orchestrator: AAS → Solver → DES
├── aas/
│   ├── __init__.py
│   ├── model.py             # Build/read AAS object model
│   └── workshop.json        # Persisted AAS (generated)
├── solver/
│   ├── __init__.py
│   └── scheduler.py         # OR-Tools CP-SAT job-shop solver
├── des/
│   ├── __init__.py
│   └── simulation.py        # Salabim DES, Gantt output
├── data/
│   └── workshop_config.py   # Shared production plan / routes / times
├── output/
│   └── schedule.xlsx        # Gantt export
└── venv/
```

---

## Technology Stack

| Component | Library | Install |
|-----------|---------|---------|
| DES | salabim >= 23.3 | `pip install salabim` |
| AAS | basyx-python-sdk | `pip install basyx-python-sdk` |
| Solver | ortools | `pip install ortools` |
| Data | pandas, openpyxl | already in requirements.txt |
| Viz | plotly | already in requirements.txt |

`simpy` was evaluated as an alternative DES library (des1.py) but **Salabim** is preferred for this prototype due to its built-in resource handling, event logging, and Plotly Gantt integration.

---

## Development Guidelines

- Keep data definitions in one place: `data/workshop_config.py`. AAS, Solver, and DES all import from there.
- AAS is the single source of truth at runtime — Solver reads input from AAS and writes results back.
- Salabim simulation must consume the exact schedule produced by the Solver (not re-schedule itself). Its role is **validation + visualization**, not optimization.
- Use Python type hints throughout. Keep functions pure where possible.
- Time unit: **minutes** (integer). Internal simulation time is offset from `PLANNING_START`; all log/Gantt timestamps are absolute `datetime` objects computed via `to_wall_time()`.
- OR-Tools model variables should scale with `time_units * SCALE` if needed for precision, but keep integer arithmetic.

---

## Key Commands

```bash
# Activate virtualenv
source venv/Scripts/activate   # Windows Git Bash

# Install dependencies
pip install -r requirements.txt

# Run current DES prototype (Salabim, Gantt chart, no solver/AAS yet)
python des2.py

# (Future) Run full integrated prototype
python main.py
```

---

## Current Status

| Component | Status | File |
|-----------|--------|------|
| DES (Salabim) | Prototype — PLANNING_START, PPR schedule, operators (skill matrix + shifts), defect probability matrix, event log, Gantt, Excel export | `des2.py` |
| AAS | Not started | — |
| Solver (OR-Tools) | Not started | — |
| Orchestrator | Not started | — |

### Next Steps

#### 1. `data/workshop_config.py` — shared data definitions
- Перенести все константы из `des2.py` в единый модуль данных.
- Добавить `due_dates: dict[str, int]` — директивные сроки завершения по типу продукта (минуты от `PLANNING_START`):
  ```python
  due_dates = {
      "A": 480,   # все изделия A должны быть готовы к t=480 мин
      "B": 300,
      "C": 600,
  }
  ```
- AAS, Solver и DES импортируют данные только отсюда.

---

#### 2. `solver/scheduler.py` — OR-Tools CP-SAT job-shop solver
- Сформулировать классическую JSP-модель (CP-SAT):
  - Переменные: `start[job, op]`, `end[job, op]`, интервальные переменные `interval[job, op]`
  - Ограничения прецедентности: `end[job, op_i] ≤ start[job, op_{i+1}]`
  - Ограничения no-overlap по машинам: `AddNoOverlap` на список интервалов каждой машины
  - Учёт PPR-окон: добавить фиксированные интервалы обслуживания в no-overlap каждой машины
- **Два варианта целевой функции** (выбирается флагом при запуске):
  - `minimize_makespan` — минимизировать `max(end[job, last_op])` по всем задачам
  - `minimize_tardiness` — минимизировать `∑ max(0, end[job, last_op] − due_date[product])`, используя `due_dates` из `workshop_config.py`
- Выходной формат: `dict[tuple[job_id, op], tuple[machine, start, end]]`

---

#### 3. `des/simulation.py` — рефакторинг `des2.py` с двумя режимами работы

Реализовать единый модуль с переключением через параметр `mode`:

**3.1 — `mode="scheduled"` (приём готового расписания)**
- Принимает на вход `schedule: dict[tuple[job_id, op], tuple[machine, start, end]]` от солвера.
- Каждый `Job` в `process()` вызывает `yield self.hold(prescribed_start − env.now())` перед захватом станка — точно воспроизводит расписание.
- Роль: **валидация и визуализация** оптимального расписания; Salabim подтверждает отсутствие конфликтов.
- Подходит для финального прогона в пайплайне `main.py`.

**3.2 — `mode="fifo"` (симуляция без расписания, as-is)**
- Сохраняет текущее поведение `des2.py`: задачи захватывают станок сразу, как только он освобождается, без предписанных стартов.
- Роль: **базовая линия** для сравнения makespan FIFO vs. оптимального расписания.
- Полезен для демонстрации выигрыша от оптимизации на Gantt-диаграмме.

Общие требования к рефакторингу:
- Убрать хардкод пути экспорта; использовать `output/schedule.xlsx` (относительный путь через `pathlib.Path`).
- Все данные брать из `data/workshop_config.py`, не дублировать константы.
- Сохранить классы `Job`, `Maintenance`, `ShiftManager`; добавить входной параметр `mode` в функцию-запускатор `run_simulation(mode, schedule=None) → pd.DataFrame`.

---

#### 4. `aas/model.py` — BaSyx AAS
- Реализовать субмодели `WorkshopConfiguration` и `Schedule`.
- Хранить `due_dates` в субмодели `ProductionPlan`.
- Персистентность: JSON-файл `aas/workshop.json`.

---

#### 5. `main.py` — оркестратор пайплайна
- Последовательность: AAS (populate) → Solver → AAS (write schedule) → DES `mode="scheduled"`.
- Аргумент командной строки `--objective [makespan|tardiness]` пробрасывается в солвер.
- Вывести итоговое сравнение: makespan FIFO (mode=fifo) vs. makespan optimal (mode=scheduled).
