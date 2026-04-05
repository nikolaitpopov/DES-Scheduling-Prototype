"""
Orchestrator: Solver → DES (FIFO baseline) + DES (scheduled) → Gantt comparison.

Pipeline
--------
  1. Read criterium from data/workshop_config.py
  2. Solve the job-shop problem (OR-Tools CP-SAT)
  3. Simulate FIFO baseline (no prescribed start times)
  4. Simulate with optimal schedule (prescribed start times from solver)
  5. Display dual-panel Gantt comparison; export both logs to output/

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

OUTPUT_DIR = Path(__file__).resolve().parent / "output"


def main() -> None:
    OUTPUT_DIR.mkdir(exist_ok=True)

    # ------------------------------------------------------------------
    # Step 1 — Solve
    # ------------------------------------------------------------------
    print(f"Objective (criterium): {criterium}\n")
    schedule = solve(objective=criterium)

    # ------------------------------------------------------------------
    # Step 2 — FIFO baseline
    # ------------------------------------------------------------------
    print("\n" + "=" * 62)
    print("  Running FIFO simulation  /  Симуляция FIFO")
    print("=" * 62 + "\n")
    df_fifo = run_simulation(mode="fifo")

    # ------------------------------------------------------------------
    # Step 3 — Scheduled (optimal)
    # ------------------------------------------------------------------
    print("\n" + "=" * 62)
    print("  Running scheduled simulation  /  Симуляция по расписанию")
    print("=" * 62 + "\n")
    df_scheduled = run_simulation(mode="scheduled", schedule=schedule)

    # ------------------------------------------------------------------
    # Step 4 — Compare and visualise
    # ------------------------------------------------------------------
    compare_and_show(df_fifo, df_scheduled)

    # ------------------------------------------------------------------
    # Step 5 — Export to Excel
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
