# Part 1 — Facility-location formulations

Run the commands below from the repository root with the [project environment](../README.md). The course generator and Pyomo model are shared with Part 2.

| Report item | Command or source |
| --- | --- |
| 1(a), base and modular LP/IP example | `python -m part1.part1a --seed 301 --ratio 4 --solver-log` |
| 1(a), all nine Family S instances | `python -m part1.part1a --seed 301 302 303 --ratio 2 4 8` |
| 1(b), strengthened models | `python -m part1.part1a --strengthened --seed 301 --ratio 4` |
| 1(b), fractional counterexamples and integer agreement | `python -m unittest discover -s tests -p 'test_part1b.py' -v` |
| 1(c), single-site convex hull | Analytical proof in [the report](../report/main.tex) |

For S/301/4, both models attain an integer cost of 49,932.72. CFL opens zero-based sites 5, 7 and 9. Track C builds small facilities at those sites. The LP costs are 40,480.69 and 34,970.51 respectively. The LP exports go to `part1/instances/`.

[Part 1 runner](part1a.py) · [Saved Family S results](part1a_results.txt) · [Shared model](cfl_model.py)
