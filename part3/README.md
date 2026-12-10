# Part 3 — LP gaps, branch and cut, and scaling

The runnable source from [Team3-Part3-source.zip](Team3-Part3-source.zip) is unpacked here. Its course model, generator and Part 2(c) reference CSV are pinned copies of the inputs used in the experiments. The [runner](run_part3.py) applies solver settings to individual experiments.

## Read the completed results

[Part 3 write-up](../report/part3.tex) · [All instance-level tables](../report/part3_appendix.tex) · [Run coverage](../report/p3_coverage.tex)

The submitted run contains 324 Family S cases, 324 Family L cases and 20 scaling records. Of the 668 records, 447 proved optimality and 221 reached the time limit. The compiled report files in `report/` can be read independently of a fresh solve.

The standalone [3(a) gap script](part3a.py) also recreates the earlier CFL-only table. Run `python part3a.py` from this folder.

## Run the benchmarks

From the repository root with Python 3.12 on macOS or Linux:

```bash
cd part3
python -m pip install -r requirements.txt
python -u run_part3.py
```

The default output directory is `part3_results/` inside this folder. Each case has a JSON checkpoint. Repeat the same command to resume. On macOS, `caffeinate -i python -u run_part3.py` keeps a plugged-in Mac awake while the batch runs. Family L and the scaling runs require a full-size Gurobi license. Allow several hours for a fresh run. The runner uses one thread and a 60-second limit per solve. Timings, node counts at the cutoff and incumbent histories can differ across machines.

For a quick check of one baseline, and to rebuild just its reports from the resulting checkpoint:

```bash
python run_part3.py --stage bench --family S --seed 301 --ratio 4 --form CFL --setting baseline --out example
python run_part3.py --stage report --out example
```

## Reproduce each table and figure

| Section | Experiment | Generated files under `part3_results/` |
| --- | --- | --- |
| 3(a) | Compute both models' LP gaps over all 18 instances from the saved Part 2(c) benchmarks | `gaps.csv`, `overleaf/p3_a.tex` |
| 3(b), 3(c) | Compare the common baseline with primal heuristics, branching rules and the feasible MIP start | `runs.csv`, `overleaf/p3_b.tex`, `overleaf/p3_c.tex` |
| 3(d) | Compare node selection and plot incumbent and best bound against explored nodes for S/301/4 | `search_progress.csv`, `overleaf/p3_d.tex`, `overleaf/p3_search.pdf` |
| 3(e) | Compare baseline, aggressive cuts and implied-bound cuts at the root | `runs.csv`, `overleaf/p3_e.tex`, solver logs in `logs/` |
| 3(f) | Run 20, 40, 60, 80 and 100 sites with five customers per site | `overleaf/p3_f.tex`, `overleaf/p3_scaling.pdf` |
| Appendix | Report results by instance, formulation and setting | `overleaf/part3_appendix.tex`, `checks.csv` |

Use `python run_part3.py --stage bench` for the S/L benchmark cases or `python run_part3.py --stage scale` for scaling. On identical hardware and settings, the four 100-site cases can reuse matching Family L baselines. To regenerate all tables and plots **from an existing complete run**, point the report stage at its results folder:

```bash
python run_part3.py --stage report --out part3_results
python -m unittest discover -s tests -v
```

The report stage uses the checkpoints and traces in the chosen directory. A fresh clone contains the published tables and figures; the raw Mac checkpoints are separate. The runner writes the generated Overleaf files under `overleaf/` and also creates `Part3-Overleaf.zip` inside the results folder. Keep team edits to `../report/part3.tex` when refreshing numerical output.
