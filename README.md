# IEOR 262A — Locating Capacitated Facilities

Team 3, Fall 2026. The project compares facility-location formulations, Lagrangian lower bounds and branch-and-cut performance for CFL and Track C (modular capacity).

| Part | Reproduction guide | Reported results |
| --- | --- | --- |
| 1. Formulations and valid inequalities | [Part 1](part1/README.md) | [Family S solver output](part1/part1a_results.txt) |
| 2. Lagrangian relaxation | [Part 2](part2/README.md) | [LP/IP and subgradient bounds](report/part2c_gurobi_table.tex), [shipment and capacity-cover bounds](report/part2de_table.tex) |
| 3. LP gaps, search and scaling | [Part 3](part3/README.md) | [Part 3 write-up](report/part3.tex), [all instance-level tables](report/part3_appendix.tex) |

## Environment

Use Python 3.12, Pyomo and Gurobi 13. The team used Pyomo 6.10.1 and Gurobi 13.0.3. With an activated Python environment, run these commands from the repository root:

```bash
python -m pip install -r part1/requirements.txt
python -m part1.part1a --seed 301 --ratio 4
```

For this installation, the first integer solve should return 49,932.72 with sites 5, 7 and 9 open. Family L requires a Gurobi license that supports full-size models. A local license file can be placed in the home directory or selected through `GRB_LICENSE_FILE`. The batch runners for Parts 2 and 3 use macOS/Linux file locks.

The [course generator](part1/cfl_data.py) and [Pyomo model](part1/cfl_model.py) are shared by Parts 1 and 2. The [Part 3 folder](part3/) includes its benchmark inputs and solver settings. The [original benchmark ZIP](part3/Team3-Part3-source.zip) is archived in that folder. Run the commands in the part guides from the directory each guide specifies.

## Compile the report

On macOS or Linux with TeX Live and latexmk installed, start in the repository root:

```bash
mkdir -p build
TEXINPUTS=.:report//: latexmk -pdf -interaction=nonstopmode -halt-on-error -outdir=build report/main.tex
```

This writes `build/main.pdf` using the committed tables and figures. To regenerate numerical results, follow the corresponding part guide. A fresh run writes into its own results directory so the submitted report stays available for comparison.
