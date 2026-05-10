"""
APS Scenarios — planning scenario management and comparison.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from aps.objectives import ObjectiveStrategy, ObjectiveWeights, DEFAULT_WEIGHTS
from aps.scheduler import solve_aps


@dataclass
class PlanningScenario:
    """Represents a single planning scenario configuration."""
    id: str
    objective: ObjectiveStrategy
    weights: ObjectiveWeights
    constraints: dict[str, Any]
    description: str


@dataclass
class ScenarioResult:
    """Results from evaluating a scenario."""
    scenario_id: str
    solver_status: str
    makespan: int
    total_tardiness: int
    schedule: dict[tuple[str, str], tuple[str, int, int, str]]
    metrics: dict[str, float]


def run_scenarios(scenarios: list[PlanningScenario]) -> list[ScenarioResult]:
    """
    Execute multiple planning scenarios and return results.

    Parameters
    ----------
    scenarios:
        List of scenario configurations to evaluate.

    Returns
    -------
    List of ScenarioResult objects, one per input scenario.
    """
    results: list[ScenarioResult] = []

    for scenario in scenarios:
        print(f"\n--- Running scenario: {scenario.id} ---")
        print(f"Description: {scenario.description}")
        print(f"Objective: {scenario.objective.value}")

        # Map ObjectiveStrategy to solver objective string
        if scenario.objective == ObjectiveStrategy.MAKESPAN:
            obj = "makespan"
        elif scenario.objective == ObjectiveStrategy.TARDINESS:
            obj = "tardiness"
        else:
            # For weighted objectives, default to makespan for now
            # (full weighted implementation would need solver extensions)
            obj = "makespan"

        solution = solve_aps(objective=obj)

        # Calculate additional metrics
        metrics = _calculate_metrics(solution["schedule"])

        result = ScenarioResult(
            scenario_id=scenario.id,
            solver_status=solution["status"],
            makespan=solution["makespan"],
            total_tardiness=solution["total_tardiness"],
            schedule=solution["schedule"],
            metrics=metrics,
        )
        results.append(result)

    return results


def select_scenario(results: list[ScenarioResult], criteria: str = "makespan") -> ScenarioResult:
    """
    Select the best scenario from results based on a criterion.

    Parameters
    ----------
    results:
        List of scenario results.
    criteria:
        Selection criterion: "makespan" | "tardiness" | "balanced"

    Returns
    -------
    The best ScenarioResult according to the criterion.
    """
    if not results:
        raise ValueError("No results to select from")

    if criteria == "makespan":
        return min(results, key=lambda r: r.makespan)
    elif criteria == "tardiness":
        return min(results, key=lambda r: r.total_tardiness)
    elif criteria == "balanced":
        # Balanced score: normalized makespan + tardiness
        max_ms = max(r.makespan for r in results) or 1
        max_tard = max(r.total_tardiness for r in results) or 1
        scores = [
            (r.makespan / max_ms + r.total_tardiness / max_tard, r)
            for r in results
        ]
        return min(scores, key=lambda x: x[0])[1]
    else:
        raise ValueError(f"Unknown criteria: {criteria}")


def _calculate_metrics(schedule: dict[tuple[str, str], tuple[str, int, int, str]]) -> dict[str, float]:
    """
    Calculate additional performance metrics from a schedule.

    Returns
    -------
    Dictionary with metrics:
        - avg_operation_time: average duration per operation
        - operator_load_balance: standard deviation of operator workloads
        - machine_utilization: fraction of time machines are busy
    """
    from collections import defaultdict
    import statistics

    if not schedule:
        return {
            "avg_operation_time": 0.0,
            "operator_load_balance": 0.0,
            "machine_utilization": 0.0,
        }

    total_duration = sum(end - start for (_, _, (_, start, end, _)) in schedule.items())
    avg_op_time = total_duration / len(schedule) if schedule else 0.0

    # Operator workload
    operator_workload: dict[str, int] = defaultdict(int)
    for (_, _, (_, start, end, operator)) in schedule.items():
        operator_workload[operator] += (end - start)

    workloads = list(operator_workload.values())
    load_balance = statistics.stdev(workloads) if len(workloads) > 1 else 0.0

    # Machine utilization (simplified)
    makespan = max(end for (_, _, (_, _, end, _)) in schedule.items()) if schedule else 1
    machine_busy_time = sum(end - start for (_, _, (_, start, end, _)) in schedule.items())
    
    # Get unique machines
    machines = set(machine for (_, _, (machine, _, _, _)) in schedule.items())
    num_machines = len(machines) or 1
    
    utilization = machine_busy_time / (makespan * num_machines) if makespan > 0 else 0.0

    return {
        "avg_operation_time": avg_op_time,
        "operator_load_balance": load_balance,
        "machine_utilization": utilization,
    }
