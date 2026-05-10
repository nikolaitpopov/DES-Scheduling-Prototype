"""
show_aas.py — читаемый дамп всех четырёх AAS submodel-ов.

Данные тянутся исключительно из AAS (aas/workshop.json или живого объекта).
Если workshop.json не существует — строим AAS на лету и сохраняем.

Запуск:
    python show_aas.py
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from aas.model import build_aas, write_schedule_to_aas, save_aas, load_aas
from solver.scheduler import solve
import basyx.aas.model as model

AAS_PATH = Path(__file__).resolve().parent / "aas" / "workshop.json"
SEP = "=" * 62


def _get_aas():
    """Загружаем AAS из файла или строим заново."""
    if AAS_PATH.exists():
        print(f"Loading AAS from {AAS_PATH}\n")
        aas = load_aas(AAS_PATH)
    else:
        print("workshop.json not found — building AAS and solving...\n")
        aas = build_aas()
        result = solve(objective="tardiness")
        write_schedule_to_aas(aas, result["schedule"])
        save_aas(aas, AAS_PATH)
        print(f"AAS saved to {AAS_PATH}\n")
    return aas


def _get_props(collection) -> dict:
    """Извлечь все Property из SubmodelElementCollection в dict."""
    return {
        el.id_short: el.value
        for el in collection.value
        if isinstance(el, model.Property)
    }


def show_workshop_configuration(aas):
    print(SEP)
    print("  AAS Submodel: WorkshopConfiguration")
    print(SEP)

    sm = aas._submodels_dict["WorkshopConfiguration"]

    for element in sm.submodel_element:
        if not isinstance(element, model.SubmodelElementCollection):
            continue

        if element.id_short == "Machines":
            print("\n  Machines (capacity = 1 each):")
            for machine in element.value:
                if isinstance(machine, model.SubmodelElementCollection):
                    props = _get_props(machine)
                    print(f"    {machine.id_short}  capacity={props.get('capacity', 1)}")

        elif element.id_short == "PPRSchedule":
            print("\n  PPR schedule:")
            for ppr in element.value:
                if isinstance(ppr, model.SubmodelElementCollection):
                    p = _get_props(ppr)
                    print(f"    {p.get('label','PPR'):<8s}  machine={p.get('machine')}  "
                          f"start={p.get('start_dt','')[:16]}  "
                          f"duration={p.get('duration')} min")

        elif element.id_short == "Operators":
            print("\n  Operators & skills:")
            for op in element.value:
                if isinstance(op, model.SubmodelElementCollection):
                    p = _get_props(op)
                    skills = json.loads(p.get("skills", "{}"))
                    certified = [m for m, ok in skills.items() if ok]
                    print(f"    {p.get('name',''):<20s}  certified: {certified}")

        elif element.id_short == "ShiftSchedules":
            print("\n  Shift schedules:")
            for s in element.value:
                if isinstance(s, model.SubmodelElementCollection):
                    p = _get_props(s)
                    print(f"    {p.get('operator',''):<20s}  "
                          f"{p.get('shift_start_dt','')[:16]} – "
                          f"{p.get('shift_end_dt','')[:16]}")

        elif element.id_short == "BlankInventory":
            print("\n  Blank inventory:")
            for blank in element.value:
                if isinstance(blank, model.Property):
                    print(f"    {blank.id_short:<20s}: {blank.value}")


def show_production_plan(aas):
    print(f"\n{SEP}")
    print("  AAS Submodel: ProductionPlan")
    print(SEP)

    sm = aas._submodels_dict["ProductionPlan"]

    for element in sm.submodel_element:
        if isinstance(element, model.Property) and element.id_short == "planning_start":
            print(f"\n  Planning start: {element.value}")
        elif isinstance(element, model.SubmodelElementCollection):
            p = _get_props(element)
            print(f"  {p.get('product_type',''):<10s}  "
                  f"qty={p.get('quantity'):>4}  "
                  f"due={p.get('due_date'):>5} min  "
                  f"blank={p.get('blank_type','')}")


def show_technological_routes(aas):
    print(f"\n{SEP}")
    print("  AAS Submodel: TechnologicalRoutes")
    print(SEP)

    sm = aas._submodels_dict["TechnologicalRoutes"]

    for element in sm.submodel_element:
        if not isinstance(element, model.SubmodelElementCollection):
            continue
        p = _get_props(element)
        product = p.get("product", "")
        ops     = json.loads(p.get("operations", "[]"))
        times   = json.loads(p.get("processing_times", "{}"))
        route   = " → ".join(f"{op}({times.get(op,'?')} min)" for op in ops)
        print(f"\n  Product {product}: {route}")


def show_schedule(aas):
    print(f"\n{SEP}")
    print("  AAS Submodel: Schedule")
    print(SEP)

    sm = aas._submodels_dict["Schedule"]
    entries = list(sm.submodel_element)

    if not entries:
        print("\n  (empty — run main.py first to populate)")
        return

    print(f"\n  {'Job':<8s}  {'Op':<5s}  {'Machine':<10s}  {'Start':>5}  {'End':>5}")
    print("  " + "-" * 45)

    rows = []
    for element in entries:
        if not isinstance(element, model.SubmodelElementCollection):
            continue
        p = _get_props(element)
        rows.append((
            p.get("job_id", ""),
            p.get("operation", ""),
            p.get("machine", ""),
            int(p.get("start", 0)),
            int(p.get("end", 0)),
        ))

    for job, op, machine, start, end in sorted(rows, key=lambda x: (x[3], x[0])):
        print(f"  {job:<8s}  {op:<5s}  {machine:<10s}  {start:>5}  {end:>5}")


if __name__ == "__main__":
    aas = _get_aas()
    show_workshop_configuration(aas)
    show_production_plan(aas)
    show_technological_routes(aas)
    show_schedule(aas)
    print(f"\n{SEP}\n")
