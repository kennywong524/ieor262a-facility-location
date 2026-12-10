# Part 2 — Lagrangian relaxation

Start in the **repository root** with the [project environment](../README.md). The commands use Team 3's seeds 301–303, capacity ratios 2, 4 and 8, and the same course model as Part 1. Family L requires a full-size Gurobi license.

## 2(a) and 2(b) — Site subproblems and supergradients

```bash
python -m part2.fixed_prices
python -m unittest discover -s tests -p 'test_part2.py' -v
```

The first command compares the [greedy evaluation](lagrangian.py) with a Pyomo/Gurobi solve for Family S, seed 301, ratio 4, with every demand multiplier equal to 40. Both methods give 13,950.68 for CFL and −10,793.31 for Track C. The concavity and supergradient proofs in 2(b) are analytical.

## 2(c) — Subgradient, LP and IP benchmarks

To print the [report excerpt](../report/part2c.tex) and recreate the numerical table from the [saved benchmarks](part2c_results.csv):

```bash
mkdir -p build/part2
python -m part2.part2c_compare --family S --seed 301 --ratio 4 --excerpt
python -m part2.make_part2c_table part2/part2c_results.csv > build/part2/part2c_gurobi_table.tex
```

To recompute all 36 rows (two models for each of 18 instances):

```bash
python -u -m part2.part2c_compare > build/part2/fresh_benchmarks.csv
python -m part2.make_part2c_table build/part2/fresh_benchmarks.csv > build/part2/fresh_bounds.tex
```

The method starts at zero, uses the normalized step `10/sqrt(t)` and evaluates at most 5,000 multipliers. The default IP time limit is 600 seconds per solve. The CSV distinguishes proven optima from feasible incumbents. The published Family L reference costs are the team's reported Gurobi values. [Benchmark runner](part2c_compare.py)

## 2(d) and 2(e) — Shipment limits, LP starts and capacity cover

To regenerate the [submitted table](../report/part2de_table.tex) at its published precision without a solver run:

```bash
mkdir -p build/part2
python -m part2.bounds_table part2/published_bounds.csv > build/part2/part2de_table.tex
```

[published_bounds.csv](published_bounds.csv) contains the 36 model rows transcribed from the committed report at two decimal places. To compute the underlying bounds and regenerate the same columns from full-precision results:

```bash
python -u -m part2.run_part2de
python -m part2.bounds_table part2/part2de_results/part2de_results.csv > build/part2/fresh_part2de_table.tex
```

For one instance, use `python -u -m part2.run_part2de --family S --seed 301 --ratio 4`. The [runner](run_part2de.py) writes checkpoints in `part2/part2de_results/` and reuses finished cases on restart. It uses the checked-in `part2c_results.csv` and `part2c_prices.npz`; a local `part2/part2c_gurobi.csv`, if present, takes precedence. The default is 5,000 evaluations. Fresh solver versions or alternative optimal LP duals can give different finite-iteration bounds.

| Report column | CSV field | Interpretation |
| --- | --- | --- |
| Zero best | `d_zero_best` | Best uncapped bound from zero multipliers |
| LP first / best | `d_lp_first`, `d_lp_best` | First / best uncapped bound from the strengthened LP demand multipliers |
| Cover best | `e_best` | Best bound with shipment limits and aggregate capacity retained |
| IP best | `ip_incumbent` | Best feasible integer cost from 2(c) |

The full CSV also records the bounded LP start (`bounded_lp_first`, `bounded_lp_best`) and the capacity-cover value at zero (`e_at_zero`).
