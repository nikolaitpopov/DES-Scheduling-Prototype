"""
Shared workshop data — single source of truth for AAS, Solver, and DES.
All time values are in **minutes**; wall-clock timestamps are absolute datetimes
anchored to PLANNING_START.
"""

from datetime import datetime

# =========================================================
# Configuration  /  Параметры запуска
# =========================================================

# Planning period start — shift this to move the entire schedule on the wall clock
PLANNING_START: datetime = datetime(2025, 1, 6, 8, 0)

# Solver objective: "makespan" | "tardiness"
criterium: str = "tardiness"

# =========================================================
# Production plan  /  Производственная программа
# =========================================================

production_plan: dict[str, int] = {"A": 8, "B": 6, "C": 10}

# =========================================================
# Technological routes  /  Маршрутные карты
# =========================================================

routes: dict[str, list[str]] = {
    "A": ["op1", "op2", "op3"],
    "B": ["op1", "op3"],
    "C": ["op2", "op3"],
}

# Processing times per product per operation (minutes)
processing_times: dict[str, dict[str, int]] = {
    "A": {"op1": 3, "op2": 2, "op3": 4},
    "B": {"op1": 2, "op3": 3},
    "C": {"op2": 4, "op3": 2},
}

# One machine per type (capacity = 1)
machine_types: list[str] = ["op1", "op2", "op3"]

# =========================================================
# Due dates  /  Директивные сроки
# Minutes from PLANNING_START by which ALL jobs of a product type must finish.
# Used by the solver when objective="tardiness".
# =========================================================

due_dates: dict[str, int] = {
    "A": 50,   # tight — likely partial tardiness given op3 bottleneck + PPR
    "B": 100,    # tight
    "C": 130,   # moderate
}

# =========================================================
# Blank inventory  /  Склад заготовок
# =========================================================

# Blank type required per product (products can share a blank type)
blank_types: dict[str, str] = {
    "A": "blank_round",
    "B": "blank_square",
    "C": "blank_round",    # A and C share the same blank type
}

# Available stock at production cycle launch
# NOTE: blank_round required = A×8 + C×10 = 18, inventory = 16 → shortage of 2.
# The DES pre-flight check will report this; increase to 18+ to clear the warning.
blank_inventory: dict[str, int] = {
    "blank_round":  16,
    "blank_square": 22,    # required: B×6 = 6  →  16 spare
}

# =========================================================
# PPR — Planned Preventive Maintenance  /  График ППР
# Columns: machine id | start datetime | duration (minutes) | label
# =========================================================

ppr_schedule: list[dict] = [
    {
        "machine":  "op3",
        "start_dt": datetime(2025, 1, 6,  8,  0),
        "duration": 30,
        "label":    "ТО-1",
    },
    {
        "machine":  "op1",
        "start_dt": datetime(2025, 1, 6, 12,  0),
        "duration": 60,
        "label":    "ТО-2",
    },
]

# =========================================================
# Operators  /  Операторы
# =========================================================

# Skill matrix: operator → machine type → certified (True / False)
skill_matrix: dict[str, dict[str, bool]] = {
    "Иванов И.И.":  {"op1": True,  "op2": False, "op3": False},
    "Петров П.П.":  {"op1": True,  "op2": True,  "op3": False},
    "Сидоров С.С.": {"op1": False, "op2": False, "op3": True},
}

# Staffing schedule: wall-clock datetimes; supports multiple shifts per operator
operator_schedule: list[dict] = [
    {
        "operator":       "Иванов И.И.",
        "shift_start_dt": datetime(2025, 1, 6,  8, 0),
        "shift_end_dt":   datetime(2025, 1, 6, 17, 0),
    },
    {
        "operator":       "Петров П.П.",
        "shift_start_dt": datetime(2025, 1, 6,  8, 0),
        "shift_end_dt":   datetime(2025, 1, 6, 17, 0),
    },
    {
        "operator":       "Сидоров С.С.",
        "shift_start_dt": datetime(2025, 1, 6,  8, 0),
        "shift_end_dt":   datetime(2025, 1, 6, 17, 0),
    },
]

# =========================================================
# Defect probability matrix  /  Матрица вероятностей брака
# {product: {machine_type: P(defect)}}
# =========================================================

defect_probability: dict[str, dict[str, float]] = {
    "A": {"op1": 0.05, "op2": 0.02, "op3": 0.10},
    "B": {"op1": 0.03, "op3": 0.07},
    "C": {"op2": 0.04, "op3": 0.06},
}
