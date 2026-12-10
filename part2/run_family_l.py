"""Recompute the Family L LP/IP benchmarks and build the Part 2(c) Overleaf table."""
import argparse
import csv
import fcntl
import os
from contextlib import redirect_stdout
from pathlib import Path

from part1.cfl_data import family
from part2.make_part2c_table import render
from part2.part2c_compare import gurobi_benchmarks

DIRECTORY = Path(__file__).resolve().parent


def case_key(row):
    return row["family"], row["seed"], row["ratio"], row["model"]


def read_csv(path):
    with path.open(newline="") as source:
        return list(csv.DictReader(source))


def save_csv(path, results, original):
    """Keep the previous checkpoint intact if writing the new one is interrupted."""
    temporary = path.with_suffix(".csv.tmp")
    with temporary.open("w", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=original[0].keys())
        writer.writeheader()
        writer.writerows(results[case_key(row)] for row in original if case_key(row) in results)
    temporary.replace(path)


def run(directory, seconds):
    original = read_csv(directory / "part2c_results.csv")
    results = {case_key(row): row for row in original if row["family"] == "S"}
    output = directory / "part2c_gurobi.csv"
    if output.exists():
        for row in read_csv(output):
            if row["family"] == "L" and row["benchmark_solver"] == "Pyomo/Gurobi":
                results[case_key(row)] = row

    large = [row for row in original if row["family"] == "L"]
    for index, row in enumerate(large, start=1):
        key = case_key(row)
        label = f"[{index}/{len(large)}] Family L | seed {row['seed']} | ratio {row['ratio']} | {row['model']}"
        previous = results.get(key)
        if previous and (previous["ip_status"] == "optimal" or
                         (previous["ip_status"] == "maxTimeLimit" and seconds > 0
                          and int(previous["ip_limit_sec"]) >= seconds)):
            print(f"{label} | already saved", flush=True)
            continue

        print(label, flush=True)
        instance = family("L", ratio=int(row["ratio"]), seed=int(row["seed"]))
        lp, stronger, optimum, incumbent, status, solver_bound = gurobi_benchmarks(
            instance, row["model"] == "CFL-C", seconds,
            progress=lambda message: print(f"  {message}", flush=True))
        if status not in ("optimal", "maxTimeLimit"):
            raise RuntimeError(f"{label} stopped with status {status}. Earlier cases are saved.")

        new = dict(row, lp=f"{lp:.2f}", strengthened_lp=f"{stronger:.2f}",
                   ip_proven="" if optimum is None else f"{optimum:.2f}",
                   ip_incumbent="" if incumbent is None else f"{incumbent:.2f}",
                   ip_status=status, ip_limit_sec=str(seconds),
                   ip_solver_lb="" if solver_bound is None else f"{solver_bound:.8f}",
                   benchmark_solver="Pyomo/Gurobi")
        results[key] = new
        save_csv(output, results, original)
        if optimum is not None:
            print(f"  Saved. Optimal IP = {optimum:,.2f}", flush=True)
        elif incumbent is not None:
            print(f"  Saved. Time limit. Best feasible IP = {incumbent:,.2f}", flush=True)
        else:
            print("  Saved. Time limit without an integer solution.", flush=True)

    ordered = [results[case_key(row)] for row in original]
    table = directory / "part2c_gurobi_table.tex"
    temporary = table.with_suffix(".tex.tmp")
    with temporary.open("w") as stream:
        with redirect_stdout(stream):
            render(ordered)
    temporary.replace(table)
    confirmed = sum(results[case_key(row)]["ip_status"] == "optimal" for row in large)
    print(f"Done. {confirmed} of {len(large)} Family L IP optima proved.")
    print(f"Upload to Overleaf: {table}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ip-time-limit", type=int, default=600,
                        help="Seconds per integer solve. Zero means unlimited.")
    args = parser.parse_args()
    if args.ip_time_limit < 0:
        parser.error("The time limit must be nonnegative.")
    local_license = Path.home() / "gurobi.lic"
    if local_license.is_file():
        os.environ.setdefault("GRB_LICENSE_FILE", str(local_license))
    with (DIRECTORY / ".family_l.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.exit(1, "A Family L run is already active in this folder.\n")
        run(DIRECTORY, args.ip_time_limit)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        raise SystemExit("Stopped. Run the same command again to resume completed cases.")
