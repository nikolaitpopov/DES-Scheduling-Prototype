"""
BaSyx AAS implementation for the machining workshop digital twin.
Compatible with basyx-python-sdk >= 2.0

Four submodels:
  1. WorkshopConfiguration — machines, operators, PPR, blank inventory
  2. ProductionPlan        — jobs with product type, quantity, due dates
  3. TechnologicalRoutes   — operation sequences and processing norms
  4. Schedule              — solver output: (job, op) → (machine, start, end)

Public API
----------
    from aas.model import (
        build_aas, write_schedule_to_aas, read_schedule_from_aas,
        save_aas, load_aas,
    )
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import basyx.aas.model as model
from basyx.aas.adapter import json as aas_json

from data.workshop_config import (
    PLANNING_START, blank_inventory, blank_types, due_dates,
    machine_types, operator_schedule, processing_times,
    production_plan, ppr_schedule, routes, skill_matrix,
)

# ---------------------------------------------------------------------------
# Type alias
# ---------------------------------------------------------------------------

Schedule = dict[tuple[str, str], tuple[str, int, int]]  # (job_id, op) → (machine, start, end)

# IDs
_AAS_ID      = "https://example.com/aas/workshop"
_ASSET_ID    = "https://example.com/assets/workshop"
_SM_IDS = {
    "WorkshopConfiguration": "https://example.com/submodels/WorkshopConfiguration",
    "ProductionPlan":        "https://example.com/submodels/ProductionPlan",
    "TechnologicalRoutes":   "https://example.com/submodels/TechnologicalRoutes",
    "Schedule":              "https://example.com/submodels/Schedule",
}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def build_aas() -> model.AssetAdministrationShell:
    """Build the complete AAS with all four submodels."""

    asset_info = model.AssetInformation(
        global_asset_id=_ASSET_ID,
    )

    aas = model.AssetAdministrationShell(
        id=_AAS_ID,
        id_short="WorkshopAAS",
        asset_information=asset_info,
    )

    submodels = {
        "WorkshopConfiguration": _build_workshop_configuration_submodel(),
        "ProductionPlan":        _build_production_plan_submodel(),
        "TechnologicalRoutes":   _build_technological_routes_submodel(),
        "Schedule":              _build_schedule_submodel(),
    }

    for sm in submodels.values():
        aas.submodel.add(model.ModelReference.from_referable(sm))

    # Attach submodels dict for easy access
    aas._submodels_dict = submodels
    return aas


def write_schedule_to_aas(aas: model.AssetAdministrationShell, schedule: Schedule) -> None:
    """Write solver schedule into the Schedule submodel."""
    sm = aas._submodels_dict["Schedule"]
    sm.submodel_element.clear()

    for (job_id, op), (machine, start, end) in schedule.items():
        entry = model.SubmodelElementCollection(
            id_short=f"{job_id}__{op}",   # __ avoids hyphen issues in id_short
        )
        entry.value.add(model.Property(id_short="job_id",    value_type=model.datatypes.String, value=job_id))
        entry.value.add(model.Property(id_short="operation", value_type=model.datatypes.String, value=op))
        entry.value.add(model.Property(id_short="machine",   value_type=model.datatypes.String, value=machine))
        entry.value.add(model.Property(id_short="start",     value_type=model.datatypes.Int,    value=start))
        entry.value.add(model.Property(id_short="end",       value_type=model.datatypes.Int,    value=end))
        sm.submodel_element.add(entry)


def read_schedule_from_aas(aas: model.AssetAdministrationShell) -> Schedule:
    """Read schedule from the Schedule submodel."""
    sm = aas._submodels_dict["Schedule"]
    schedule: Schedule = {}

    for element in sm.submodel_element:
        if not isinstance(element, model.SubmodelElementCollection):
            continue
        props = {p.id_short: p.value for p in element.value
                 if isinstance(p, model.Property)}
        job_id  = props.get("job_id")
        op      = props.get("operation")
        machine = props.get("machine")
        start   = props.get("start")
        end     = props.get("end")
        if all(v is not None for v in [job_id, op, machine, start, end]):
            schedule[(job_id, op)] = (machine, int(start), int(end))

    return schedule


def save_aas(aas: model.AssetAdministrationShell, path: Path) -> None:
    """Persist the AAS and all submodels to a JSON file."""
    obj_store: model.DictObjectStore[model.Identifiable] = model.DictObjectStore()
    obj_store.add(aas)
    for sm in aas._submodels_dict.values():
        obj_store.add(sm)

    with open(path, "w", encoding="utf-8") as f:
        aas_json.write_aas_json_file(f, obj_store)


def load_aas(path: Path) -> model.AssetAdministrationShell:
    """Load AAS from a JSON file."""
    with open(path, "r", encoding="utf-8") as f:
        obj_store = aas_json.read_aas_json_file(f)

    for obj in obj_store:
        if isinstance(obj, model.AssetAdministrationShell):
            aas = obj
            aas._submodels_dict = {}
            for sm_ref in aas.submodel:
                try:
                    sm = obj_store.get_identifiable(sm_ref.key[0].value)
                    if sm is not None:
                        aas._submodels_dict[sm.id_short] = sm
                except KeyError:
                    pass
            return aas

    raise ValueError("No AssetAdministrationShell found in file")


# ---------------------------------------------------------------------------
# Internal submodel builders
# ---------------------------------------------------------------------------

def _prop(id_short: str, value: Any, value_type=model.datatypes.String) -> model.Property:
    return model.Property(id_short=id_short, value_type=value_type, value=value)


def _collection(id_short: str, *children) -> model.SubmodelElementCollection:
    col = model.SubmodelElementCollection(id_short=id_short)
    for child in children:
        col.value.add(child)
    return col


def _build_workshop_configuration_submodel() -> model.Submodel:
    sm = model.Submodel(id=_SM_IDS["WorkshopConfiguration"], id_short="WorkshopConfiguration")

    # Machines
    machines = model.SubmodelElementCollection(id_short="Machines")
    for mt in machine_types:
        machines.value.add(_collection(mt, _prop("capacity", 1, model.datatypes.Int)))
    sm.submodel_element.add(machines)

    # PPR schedule
    ppr_col = model.SubmodelElementCollection(id_short="PPRSchedule")
    for i, ppr in enumerate(ppr_schedule):
        ppr_col.value.add(_collection(
            f"PPR_{i}",
            _prop("machine",  ppr["machine"]),
            _prop("start_dt", ppr["start_dt"].isoformat()),
            _prop("duration", ppr["duration"], model.datatypes.Int),
            _prop("label",    ppr.get("label", "PPR")),
        ))
    sm.submodel_element.add(ppr_col)

    # Operators
    operators = model.SubmodelElementCollection(id_short="Operators")
    for op_name, skills in skill_matrix.items():
        safe_id = op_name.replace(" ", "_").replace(".", "")
        operators.value.add(_collection(
            safe_id,
            _prop("name",   op_name),
            _prop("skills", json.dumps(skills, ensure_ascii=False)),
        ))
    sm.submodel_element.add(operators)

    # Shift schedules
    shifts = model.SubmodelElementCollection(id_short="ShiftSchedules")
    for i, s in enumerate(operator_schedule):
        safe_id = s["operator"].replace(" ", "_").replace(".", "")
        shifts.value.add(_collection(
            f"Shift_{safe_id}",
            _prop("operator",       s["operator"]),
            _prop("shift_start_dt", s["shift_start_dt"].isoformat()),
            _prop("shift_end_dt",   s["shift_end_dt"].isoformat()),
        ))
    sm.submodel_element.add(shifts)

    # Blank inventory
    blanks = model.SubmodelElementCollection(id_short="BlankInventory")
    for blank_type, qty in blank_inventory.items():
        blanks.value.add(_prop(blank_type, qty, model.datatypes.Int))
    sm.submodel_element.add(blanks)

    return sm


def _build_production_plan_submodel() -> model.Submodel:
    sm = model.Submodel(id=_SM_IDS["ProductionPlan"], id_short="ProductionPlan")

    sm.submodel_element.add(_prop("planning_start", PLANNING_START.isoformat()))

    for product, qty in production_plan.items():
        sm.submodel_element.add(_collection(
            f"Product_{product}",
            _prop("product_type", product),
            _prop("quantity",     qty,                          model.datatypes.Int),
            _prop("due_date",     due_dates.get(product, 0),   model.datatypes.Int),
            _prop("blank_type",   blank_types.get(product, "")),
        ))

    return sm


def _build_technological_routes_submodel() -> model.Submodel:
    sm = model.Submodel(id=_SM_IDS["TechnologicalRoutes"], id_short="TechnologicalRoutes")

    for product, ops in routes.items():
        sm.submodel_element.add(_collection(
            f"Route_{product}",
            _prop("product",          product),
            _prop("operations",       json.dumps(ops)),
            _prop("processing_times", json.dumps(processing_times.get(product, {}))),
        ))

    return sm


def _build_schedule_submodel() -> model.Submodel:
    """Initially empty — populated by write_schedule_to_aas()."""
    return model.Submodel(id=_SM_IDS["Schedule"], id_short="Schedule")
