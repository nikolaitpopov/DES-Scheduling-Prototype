"""
APS Objectives — multi-criteria optimization strategies.
"""

from enum import Enum
from typing import TypedDict


class ObjectiveStrategy(Enum):
    """Supported optimization objectives."""
    MAKESPAN = "makespan"
    TARDINESS = "tardiness"
    WEIGHTED = "weighted"


class ObjectiveWeights(TypedDict, total=False):
    """Weights for multi-objective optimization."""
    makespan: float
    tardiness: float
    setup_time: float
    operator_utilization: float


DEFAULT_WEIGHTS: ObjectiveWeights = {
    "makespan": 0.4,
    "tardiness": 0.4,
    "setup_time": 0.1,
    "operator_utilization": 0.1,
}
