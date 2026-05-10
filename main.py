"""
Orchestrator: AAS → Solver → AAS → DES (FIFO baseline) + DES (scheduled) → Gantt comparison.

Pipeline
--------
  1. Build AAS digital twin from workshop_config.py
  2. Solve the job-shop problem (OR-Tools CP-SAT)
  3. Write schedule back to AAS  ← AAS is now the source of truth
  4. Save AAS to aas/workshop.json
  5. Read schedule from AAS → DES
  6. Simulate FIFO baseline (no prescribed start times)
  7. Simulate with schedule from AAS (prescribed start times)
  8. Display dual-panel Gantt comparison; export to output/

Usage
-----
    python main.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from data.workshop_config import criterium
from solver.scheduler import solve
from des.simulation import compare_and_show, run_simulation
from aas.model import build_aas, write_schedule_to_aas, read_schedule_from_aas, save_aas

OUTPUT_DIR = Path(__file__).resolve().parent / "output"
AAS_PATH   = Path(__file__).resolve().parent / "aas" / "workshop.json"


def main() -> None:
    OUTPUT_DIR.mkdir(exist_ok=True)

    # ------------------------------------------------------------------
    # Step 1 — Build AAS digital twin
    # ------------------------------------------------------------------
    print("=" * 62)
    print("  Building AAS digital twin")
    print("=" * 62)
    aas = build_aas()
    print("  AAS built — submodels: " + ", ".join(aas._submodels_dict.keys()))

    # ------------------------------------------------------------------
    # Step 2 — Solve
    # ------------------------------------------------------------------
    print(f"\nObjective (criterium): {criterium}\n")
    solver_result = solve(objective=criterium)

    # ------------------------------------------------------------------
    # Step 3 — Write schedule to AAS
    # ------------------------------------------------------------------
    write_schedule_to_aas(aas, solver_result["schedule"])
    print("  Schedule written to AAS")

    # ------------------------------------------------------------------
    # Step 4 — Persist AAS to JSON
    # ------------------------------------------------------------------
    save_aas(aas, AAS_PATH)
    print(f"  AAS saved  →  {AAS_PATH}")

    # ------------------------------------------------------------------
    # Step 5 — Read schedule back from AAS (AAS is now source of truth)
    # ------------------------------------------------------------------
    schedule = read_schedule_from_aas(aas)
    print(f"  Schedule read from AAS — {len(schedule)} operations\n")

    # ------------------------------------------------------------------
    # Step 6 — FIFO baseline
    # ------------------------------------------------------------------
    print("=" * 62)
    print("  Running FIFO simulation  /  Симуляция FIFO")
    print("=" * 62 + "\n")
    df_fifo = run_simulation(mode="fifo")

    # ------------------------------------------------------------------
    # Step 7 — Scheduled (from AAS)
    # ------------------------------------------------------------------
    print("\n" + "=" * 62)
    print("  Running scheduled simulation  /  Симуляция по расписанию")
    print("=" * 62 + "\n")
    df_scheduled = run_simulation(mode="scheduled", schedule=schedule)

    # ------------------------------------------------------------------
    # Step 8 — Compare and visualise
    # ------------------------------------------------------------------
    compare_and_show(df_fifo, df_scheduled)

    # ------------------------------------------------------------------
    # Step 9 — Export to Excel
    # ------------------------------------------------------------------
    import pandas as pd

    df_fifo["mode"]      = "fifo"
    df_scheduled["mode"] = "scheduled"
    df_all = pd.concat([df_fifo, df_scheduled], ignore_index=True)

    out_path = OUTPUT_DIR / "schedule.xlsx"
    with pd.ExcelWriter(out_path, engine="openpyxl") as writer:
        df_fifo.drop(columns=["mode"]).to_excel(writer, sheet_name="FIFO",      index=False)
        df_scheduled.drop(columns=["mode"]).to_excel(writer, sheet_name="Scheduled", index=False)
        df_all.to_excel(writer, sheet_name="Combined", index=False)

    print(f"Excel exported  →  {out_path}\n")


if __name__ == "__main__":
    main()
