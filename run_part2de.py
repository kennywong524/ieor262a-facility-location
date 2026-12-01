"""Run Team 3's parts 2(d) and 2(e) with the data, Gurobi setup and benchmarks from 2(c)."""
import argparse
from contextlib import nullcontext
import csv
import datetime as dt
import fcntl
import itertools
import json
import os
import sys
from pathlib import Path

import numpy as np

from lagrangian import FacilityLagrangian, ascent


HERE = Path(__file__).resolve().parent
PARAMETER_NAMES = ("family", "seed", "ratio", "model")


def note(message):
    print(f"[{dt.datetime.now():%H:%M:%S}] {message}", flush=True)


def key(row):
    return "_".join(str(row[field]) for field in PARAMETER_NAMES)


def store_json(path, payload):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, allow_nan=False))
    temporary.replace(path)


def read_json(path):
    return json.loads(path.read_text())


def benchmark_rows(project):
    rows = {}
    # The user's academic Gurobi runs take precedence over preliminary benchmarks.
    for name in ("part2c_results.csv", "part2c_gurobi.csv"):
        path = project / name
        if path.exists():
            with path.open(newline="") as stream:
                for row in csv.DictReader(stream):
                    rows[key(row)] = row
    if not rows:
        raise FileNotFoundError("Could not find the Part 2(c) CSVs in " + str(project))
    return rows


def strengthened_lp_duals(path, instance, modular, benchmark):
    if path.exists():
        data = read_json(path)
    else:
        from cfl_model import build_cfl, solve
        model = build_cfl(instance, relax=True, modular=modular, strengthened=True)
        objective, _, _ = solve(model, require_optimal=True)
        data = {"lp": float(objective),
                "prices": [float(model.dual[model.demand[j]]) for j in instance["J"]]}
        store_json(path, data)
    if abs(data["lp"] - float(benchmark["strengthened_lp"])) > 0.02:
        raise ValueError("Strengthened LP differs from the Part 2(c) benchmark.")
    return np.asarray(data["prices"])


def run_d(model, prices, iterations):
    zeros = np.zeros_like(prices)
    note("  2(d) Removing shipment bounds; starting at zero.")
    cold = ascent(model, zeros, bounded=False, iterations=iterations)
    note("  2(d) Removing shipment bounds; starting at strengthened-LP demand duals.")
    warm = ascent(model, prices, bounded=False, iterations=iterations)
    note("  2(d) Keeping shipment bounds; checking the same LP-dual start.")
    capped = ascent(model, prices, bounded=True, iterations=iterations)
    return {
        "d_zero_first": cold.first, "d_zero_best": cold.best,
        "d_zero_best_iteration": cold.best_at, "d_zero_evaluations": cold.evaluations,
        "d_lp_first": warm.first, "d_lp_best": warm.best,
        "d_lp_best_iteration": warm.best_at, "d_lp_evaluations": warm.evaluations,
        "bounded_lp_first": capped.first, "bounded_lp_best": capped.best,
        "bounded_lp_best_iteration": capped.best_at, "bounded_lp_evaluations": capped.evaluations,
        "bounded_best_prices": capped.best_prices.tolist(),
    }


def run_e(model, lp_prices, c_prices, d_result, iterations):
    note("  2(e) Keeping shipment bounds and solving the capacity-covering knapsack exactly.")
    zeros = np.zeros_like(lp_prices)
    starts = {"zero": zeros, "part2c_best": c_prices,
              "bounded_warm_best": np.asarray(d_result["bounded_best_prices"])}
    at = {name: model.evaluate(prices, bounded=True, cover=True)[0]
          for name, prices in starts.items()}
    search = ascent(model, lp_prices, bounded=True, cover=True, iterations=iterations,
                    progress=lambda t, value: note(f"    Cover evaluations {t:,}/{iterations:,}; best {value:,.2f}"))
    at["lp_start_search"] = search.best
    source = max(at, key=at.get)
    best_prices = search.best_prices if source == "lp_start_search" else starts[source]
    plain, _ = model.evaluate(best_prices, bounded=True)
    return {
        "e_at_zero": at["zero"], "e_at_c_best_prices": at["part2c_best"],
        "e_at_bounded_warm_best_prices": at["bounded_warm_best"],
        "e_lp_first": search.first, "e_lp_search_best": search.best,
        "e_lp_search_best_iteration": search.best_at, "e_lp_evaluations": search.evaluations,
        "e_best": at[source], "e_best_source": source, "bounded_at_e_best_prices": plain,
        "e_best_prices": best_prices.tolist(),
    }


def check_values(row, d, e):
    # The old CSV is rounded to cents. All new calculations use full precision.
    tol = 0.021
    lp, stronger, c_best = (float(row[k]) for k in ("lp", "strengthened_lp", "best_w"))
    if max(d["d_zero_best"], d["d_lp_best"]) > lp + tol:
        raise ValueError("Uncapped Lagrangian bound exceeds the ordinary LP.")
    if row["model"] == "CFL" and abs(d["bounded_lp_first"] - stronger) > tol:
        raise ValueError("Base capped first value at LP duals differs from the strengthened LP.")
    if d["d_lp_first"] > d["bounded_lp_first"] + tol:
        raise ValueError("Removing shipment bounds increased the value at the same prices.")
    comparisons = [(e["e_at_c_best_prices"], c_best),
                   (e["e_lp_first"], d["bounded_lp_first"]),
                   (e["e_at_bounded_warm_best_prices"], d["bounded_lp_best"]),
                   (e["e_best"], e["bounded_at_e_best_prices"])]
    if any(covered + tol < plain for covered, plain in comparisons):
        raise ValueError("Adding capacity cover lowered the value at fixed prices.")
    integer_upper = row["ip_proven"] or row["ip_incumbent"]
    if integer_upper and max(e["e_best"], d["d_zero_best"], d["d_lp_best"],
                             d["bounded_lp_best"]) > float(integer_upper) + tol:
        raise ValueError("A reported Lagrangian bound exceeds the Part 2(c) integer cost.")


def write_outputs(out, benchmarks):
    results = []
    for path in out.glob("*.done.json"):
        data = read_json(path)
        b = benchmarks[data["case"]]
        line = {k: b[k] for k in (*PARAMETER_NAMES, "lp", "strengthened_lp", "ip_proven",
                                  "ip_incumbent", "ip_status", "benchmark_solver")}
        line["part2c_best"] = float(b["best_w"])
        line.update(data["numbers"])
        results.append(line)
    results.sort(key=lambda r: (r["family"] == "L", int(r["seed"]), int(r["ratio"]), r["model"]))
    if not results:
        return
    temporary = out / "part2de_results.csv.tmp"
    with temporary.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=results[0].keys())
        writer.writeheader()
        writer.writerows(results)
    temporary.replace(out / "part2de_results.csv")

    # Each row spans one instance and both formulations. Machine-readable values
    # and both capped and uncapped LP-start diagnostics are in the CSV.
    groups = {}
    for row in results:
        groups.setdefault((row["family"], row["seed"], row["ratio"]), {})[row["model"]] = row
    lines = [r"\begin{center}{\small\setlength{\tabcolsep}{3pt}",
             r"\begin{tabular}{@{}lrr@{\quad}rrrr@{\quad}rrrr@{}}\toprule",
             r"& & & \multicolumn{4}{c}{(CFL)} & \multicolumn{4}{c}{Track C} \\",
             r"\cmidrule(lr){4-7}\cmidrule(lr){8-11}",
             r"Family & Seed & Ratio & Zero best & LP first & LP best & Cover best & Zero best & LP first & LP best & Cover best \\ \midrule"]
    last_family = None
    for (fam, seed, ratio), models in groups.items():
        if last_family and fam != last_family:
            lines.append(r"\midrule")
        cells = [fam, seed, ratio]
        for name in ("CFL", "CFL-C"):
            row = models.get(name)
            for col in ("d_zero_best", "d_lp_first", "d_lp_best", "e_best"):
                cells.append(f"{row[col]:,.0f}" if row is not None else "---")
        lines.append(" & ".join(cells) + r" \\")
        last_family = fam
    lines += [r"\bottomrule\end{tabular}\par}\end{center}",
              r"\noindent{\small Values are rounded to the nearest unit. The first three columns for each model give uncapped bounds from 2(d). Zero best starts at zero. LP first and LP best start at the strengthened LP's demand duals. Cover best is the best bound in 2(e) with shipment bounds and aggregate capacity retained.\par}"]
    temp_table = out / "part2de_table.tex.tmp"
    temp_table.write_text("\n".join(lines) + "\n")
    temp_table.replace(out / "part2de_table.tex")


def run(args, project, out):
    from cfl_data import family
    benchmarks = benchmark_rows(project)
    cases = list(itertools.product(args.family, args.seed, args.ratio, ("CFL", "CFL-C")))
    price_file = HERE / "part2c_prices.npz"
    price_archive = np.load(price_file, allow_pickle=False) if price_file.exists() else nullcontext({})
    with price_archive as cached_prices:
        for n, (fam, seed, ratio, name) in enumerate(cases, 1):
            case = f"{fam}_{seed}_{ratio}_{name}"
            note(f"[{n}/{len(cases)}] Family {fam}, seed {seed}, ratio {ratio}, {name}")
            done = out / (case + ".done.json")
            if done.exists():
                note("  Already completed.")
                continue
            b = benchmarks[case]
            modular = name == "CFL-C"
            instance = family(fam, ratio=ratio, seed=seed)
            model = FacilityLagrangian(instance, modular)
            if case in cached_prices:
                c_prices = cached_prices[case]
            else:
                note("  Recovering best 2(c) prices with its original 5,000 greedy iterations.")
                zeros = np.zeros(len(model.demand))
                c_prices = ascent(model, zeros, bounded=True).best_prices
            c_value, _ = model.evaluate(c_prices, bounded=True)
            if abs(c_value - float(b["best_w"])) > 0.021:
                raise ValueError(f"Part 2(c) prices disagree with its saved bound for {case}.")
            note("  Reading demand duals from the strengthened LP (Pyomo/Gurobi).")
            lp_prices = strengthened_lp_duals(out / (case + ".lp.json"), instance, modular, b)
            d_path = out / (case + ".d.json")
            if d_path.exists():
                d = read_json(d_path)
                note("  Loaded completed 2(d) results.")
            else:
                d = run_d(model, lp_prices, args.iterations)
                store_json(d_path, d)
            e = run_e(model, lp_prices, c_prices, d, args.iterations)
            check_values(b, d, e)
            numbers = {k: v for k, v in {**d, **e}.items() if k not in ("bounded_best_prices", "e_best_prices")}
            store_json(done, {"case": case, "numbers": numbers,
                              "e_best_prices": e["e_best_prices"]})
            write_outputs(out, benchmarks)
            note(f"  Saved. 2(d) zero best {d['d_zero_best']:,.2f}, LP-start best {d['d_lp_best']:,.2f}; 2(e) best {e['e_best']:,.2f}.")
    write_outputs(out, benchmarks)
    note(f"Done. Results: {out / 'part2de_results.csv'}")
    note(f"Overleaf table: {out / 'part2de_table.tex'}")


def main():
    candidates = (HERE, Path.cwd(), Path.home() / "Downloads" / "Team3-Gurobi-Mac")
    default_project = next(
        (folder for folder in candidates
         if all((folder / name).is_file() for name in ("cfl_data.py", "cfl_model.py"))
         and any((folder / name).is_file() for name in ("part2c_results.csv", "part2c_gurobi.csv"))),
        HERE,
    )
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=default_project,
                        help="The extracted Part 2(c) folder with cfl_data.py and the benchmark CSV.")
    parser.add_argument("--family", nargs="+", choices=("S", "L"), default=["S", "L"])
    parser.add_argument("--seed", nargs="+", type=int, choices=(301,302,303), default=[301,302,303])
    parser.add_argument("--ratio", nargs="+", type=int, choices=(2,4,8), default=[2,4,8])
    parser.add_argument("--iterations", type=int, default=5000,
                        help="Evaluations per subgradient run. Nondefault runs use a separate folder.")
    args = parser.parse_args()
    if args.iterations < 1:
        parser.error("The iteration count must be positive.")
    project = args.project.expanduser().resolve()
    if not (project / "cfl_model.py").is_file() or not (project / "cfl_data.py").is_file():
        parser.error(f"Could not find cfl_model.py and cfl_data.py in {project}. Use --project to select the Part 2(c) folder.")
    sys.path.insert(0, str(project))
    local_license = Path.home() / "gurobi.lic"
    if local_license.is_file():
        os.environ.setdefault("GRB_LICENSE_FILE", str(local_license))
    suffix = "" if args.iterations == 5000 else f"_{args.iterations}iter"
    out = project / ("part2de_results" + suffix)
    out.mkdir(exist_ok=True)
    with (out / ".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.exit(1, "A run is already active in this output folder.\n")
        run(args, project, out)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        raise SystemExit("Stopped. Use the same command to resume saved cases.")
