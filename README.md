# Machining Workshop Scheduling Prototype

A research/demo prototype integrating three components to solve a job-shop scheduling problem for a machining workshop:

1. **DES** — Discrete Event Simulation (Salabim)
2. **AAS** — Asset Administration Shell (Eclipse BaSyx Python SDK)
3. **Solver** — Combinatorial optimization (OR-Tools CP-SAT)

The system models a machining workshop where jobs (workpieces) must be routed through machines in a fixed sequence of operations. The Solver computes an optimal schedule; the AAS stores the digital twin state; the DES validates and animates the schedule execution.

## Project Status

All 8 tasks completed:

- ✅ Task 1 — `data/workshop_config.py` — Single source of truth for all constants
- ✅ Task 2 — `solver/scheduler.py` — OR-Tools CP-SAT job-shop solver
- ✅ Task 3 — `des/simulation.py` — Salabim DES with FIFO and scheduled modes
- ✅ Task 4 — `aas/model.py` — BaSyx AAS with four submodels
- ✅ Task 5 — `main.py` — Orchestrator pipeline
- ✅ Task 6 — `erp_adapter/` — ERP client, mapper, and mock server
- ✅ Task 7 — `aps/` — Advanced Planning & Scheduling with operator assignment
- ✅ Task 8 — `mobile_api/` — FastAPI backend for operator terminals

## Installation

```bash
# Install dependencies
pip install -r requirements.txt
```

## Usage

### Basic Pipeline

```bash
# Run the full optimization pipeline
python main.py
```

This will:
1. Solve the job-shop problem using the objective from `data/workshop_config.py`
2. Run FIFO baseline simulation
3. Run scheduled simulation with solver results
4. Display comparison Gantt chart
5. Export results to `output/schedule.xlsx`

### Run Prototype DES (des2.py)

```bash
# Run the original prototype
python des2.py
```

### ERP Integration

```bash
# Start the mock ERP server
python -m erp_adapter.mock_server

# Or with uvicorn
uvicorn erp_adapter.mock_server:app --host 127.0.0.1 --port 18765
```

### Mobile API

```bash
# Start the mobile API server
uvicorn mobile_api.main:app --host 0.0.0.0 --port 8000
```

Then access the API at:
- http://localhost:8000/operators
- http://localhost:8000/tasks?operator_id=Иванов%20И.И.
- http://localhost:8000/facts (POST)

### APS (Advanced Planning & Scheduling)

```python
from aps.scheduler import solve_aps

# Solve with operator assignment
schedule = solve_aps(objective="makespan")
# schedule[(job_id, op)] = (machine, start, end, operator)
```

### Scenario Planning

```python
from aps.scenarios import run_scenarios, PlanningScenario, ObjectiveStrategy

scenarios = [
    PlanningScenario("S1", ObjectiveStrategy.MAKESPAN, {}, {}, "min makespan"),
    PlanningScenario("S2", ObjectiveStrategy.TARDINESS, {}, {}, "min tardiness"),
]
results = run_scenarios(scenarios)
```

### Replanning

```python
from aps.replanner import detect_deviations, replan, ProductionFact

# Detect deviations
deviations = detect_deviations(schedule, facts, threshold_minutes=15)

# Replan if needed
new_schedule = replan(schedule, facts, objective="makespan")
```

## Testing

```bash
# Run all tests
pytest tests/ -v

# Run specific task tests
pytest tests/test_config.py -v
pytest tests/test_solver.py -v
pytest tests/test_des.py -v
pytest tests/test_aas.py -v
pytest tests/test_main.py -v
pytest tests/test_erp.py -v
pytest tests/test_aps.py -v
pytest tests/test_mobile_api.py -v
```

## Configuration

All workshop parameters are centralized in `data/workshop_config.py`:

- `PLANNING_START` — Planning period start datetime
- `criterium` — Solver objective ("makespan" | "tardiness")
- `production_plan` — Product types and quantities
- `routes` — Technological routes (operation sequences)
- `processing_times` — Processing duration per operation
- `due_dates` — Due dates in minutes from planning start
- `blank_inventory` — Available blank stock
- `ppr_schedule` — Planned preventive maintenance windows
- `skill_matrix` — Operator qualifications per machine type
- `operator_schedule` — Shift times
- `defect_probability` — Probability of defects per operation

## Architecture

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
                 │ mobile_api/ │◄─── 📱 React Native (future)
                 │  FastAPI    │
                 └─────────────┘
```

## Project Structure

```
scheduling/
├── CLAUDE.md                      # Complete specification
├── README.md                      # This file
├── requirements.txt               # Python dependencies
├── main.py                        # Orchestrator pipeline
├── des2.py                        # Original prototype (reference)
├── data/
│   └── workshop_config.py         # Single source of truth
├── aas/
│   └── model.py                   # BaSyx AAS implementation
├── solver/
│   └── scheduler.py               # Basic JSP solver
├── aps/
│   ├── scheduler.py               # Extended solver with operators
│   ├── scenarios.py               # Scenario planning
│   ├── replanner.py               # Deviation detection & replanning
│   └── objectives.py              # Multi-criteria objectives
├── erp_adapter/
│   ├── client.py                  # ERP HTTP client
│   ├── mapper.py                  # Data transformation
│   └── mock_server.py             # Test server
├── mobile_api/
│   ├── main.py                    # FastAPI app
│   ├── routes/
│   │   ├── operators.py           # GET /operators
│   │   ├── tasks.py               # GET /tasks
│   │   └── facts.py               # POST /facts
│   └── sync.py                    # Fact processing & replan trigger
├── des/
│   └── simulation.py              # Salabim simulation
├── tests/                         # Comprehensive test suite
└── output/
    └── schedule.xlsx              # Generated schedule
```

## Key Features

### 1. Multi-Objective Optimization
- Makespan minimization
- Tardiness minimization
- Weighted multi-criteria (future)

### 2. Operator Assignment
- Skill matrix enforcement
- No operator double-booking
- Shift schedule constraints

### 3. PPR (Planned Preventive Maintenance)
- Fixed maintenance windows on machines
- Automatically incorporated into schedule

### 4. Blank Inventory Management
- Pre-flight inventory checks
- Material consumption tracking in DES

### 5. Defect Simulation
- Probabilistic defect sampling per operation
- Tracked in event log

### 6. Deviation Detection & Replanning
- Real-time comparison of plan vs actuals
- Automatic replan trigger on threshold breach
- Severity classification (minor/major/critical)

### 7. Digital Twin (AAS)
- Four submodels: Workshop, ProductionPlan, Routes, Schedule
- JSON persistence
- BaSyx-compliant implementation

### 8. Mobile API
- Operator list endpoint
- Task assignment by operator
- Fact submission with auto-replan

## API Endpoints

### GET /operators
Returns list of operators with shift info and skills.

### GET /tasks?operator_id=<name>
Returns tasks assigned to a specific operator.

### POST /facts
Submit operation completion fact.

Request body:
```json
{
  "job_id": "A_1",
  "operation": "op1",
  "actual_start": 0,
  "actual_end": 3,
  "status": "done",
  "quantity_good": 1,
  "quantity_defect": 0,
  "quantity_scrap": 0
}
```

Response:
```json
{
  "status": "accepted",
  "replan_triggered": false,
  "message": "Fact recorded successfully"
}
```

## Development

### Adding New Products

1. Update `data/workshop_config.py`:
   - Add to `production_plan`
   - Define `routes`
   - Add `processing_times`
   - Set `due_dates`
   - Specify `blank_types`

2. Ensure blank inventory is sufficient

3. Run tests: `pytest tests/test_config.py -v`

### Adding New Machines

1. Add machine type to `machine_types` in `workshop_config.py`
2. Update `skill_matrix` for all operators
3. Add operations to relevant product routes
4. Run tests to verify coverage

### Modifying Solver Objectives

See `aps/objectives.py` for objective strategy definitions.

## Performance Notes

- Small problems (≤30 jobs): ~2-5 seconds
- Medium problems (30-100 jobs): ~10-30 seconds
- Large problems (>100 jobs): may require time limit adjustment

Adjust `time_limit_seconds` parameter in solver calls.

## License

Research/Educational prototype. See project documentation for details.

## See Also

- Full specification: `CLAUDE.md`
- Original prototype: `des2.py`
- Technical documentation: BaSyx, OR-Tools, Salabim official docs
