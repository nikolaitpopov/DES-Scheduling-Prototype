Machining Workshop Scheduling Prototype

Project Overview

A research/demo prototype integrating three components to solve a job-shop scheduling problem for a machining workshop:

1. **DES** — Discrete Event Simulation (Salabim)
2. **AAS** — Asset Administration Shell (Eclipse BaSyx Python SDK) - this component is not developed yet
3. **Solver** — Combinatorial optimization (OR-Tools CP-SAT)

The system models a machining workshop where jobs (workpieces) must be routed through machines in a fixed sequence of operations. The Solver computes an optimal schedule; the AAS stores the digital twin state; the DES validates and animates the schedule execution.

see details is CLAUDE.md