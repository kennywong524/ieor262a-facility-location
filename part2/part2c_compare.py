"""Team 3, IEOR 262A, Part 2(c). Run from the repository root.

python -m part2.part2c_compare --family L --seed 301 --ratio 4
python -m part2.part2c_compare --family S --seed 301 --ratio 4 --excerpt
python -m part2.part2c_compare --dual-only
By default all S/L instances and both models are included. Results are CSV.
"""
import argparse
import csv
import math
import sys
from itertools import product

from part1.cfl_data import family


def best_bound(instance, modular, max_iter=5000, tolerance=1e-3):
    """Normalized ascent with demand minus shipments as the supergradient."""
    import numpy as np

    sites, customers = instance["I"], instance["J"]
    demand = np.asarray(instance["d"], dtype=float)
    cost = np.array([[instance["c"][i, j] for j in customers] for i in sites])
    sizes = [(np.array(instance["q"]), np.array(instance["f"]))]
    if modular:
        sizes.append((np.array(instance["q2"]), np.array(instance["f2"])))

    multipliers = np.zeros(len(customers))
    best = float("-inf")
    for iteration in range(1, max_iter + 1):
        reduced = cost - multipliers
        order = np.argsort(reduced, axis=1, kind="stable")
        reduced = np.take_along_axis(reduced, order, axis=1)
        ordered_demand = demand[order]
        demand_before = ordered_demand.cumsum(axis=1) - ordered_demand

        # A closed site costs zero and ships nothing. Compare each admissible size.
        site_value = np.zeros(len(sites))
        selected_shipments = np.zeros_like(reduced)
        for capacity, fixed_cost in sizes:
            residual_capacity = np.maximum(capacity[:, None] - demand_before, 0)
            shipment = np.minimum(ordered_demand, residual_capacity)
            shipment[reduced >= 0] = 0
            open_cost = fixed_cost + (shipment * reduced).sum(axis=1)
            choose = open_cost < site_value
            site_value[choose] = open_cost[choose]
            selected_shipments[choose] = shipment[choose]

        value = multipliers @ demand + site_value.sum()
        if value > best:
            best = float(value)
            best_iteration = iteration
        received = np.bincount(order.ravel(), weights=selected_shipments.ravel(),
                               minlength=len(customers))
        residual = demand - received
        if np.max(np.abs(residual)) <= tolerance:
            break
        multipliers += (10.0 / np.sqrt(iteration)) * residual / np.linalg.norm(residual)
    return best, best_iteration, iteration


def gurobi_benchmarks(instance, modular, time_limit, progress=None):
    """Return the two LP values, a proven IP value or any incumbent, and status."""
    import pyomo.environ as pyo
    from part1.cfl_model import GUROBI_SETTINGS, build_cfl, solve

    lp_values = []
    for strengthened in (False, True):
        if progress is not None:
            progress("Solving the strengthened LP" if strengthened else "Solving the original LP")
        model = build_cfl(instance, relax=True, modular=modular, strengthened=strengthened)
        value, _, _ = solve(model, require_optimal=True)
        lp_values.append(value)

    # The strengthened IP has the same integer feasible set and optimum.
    if progress is not None:
        progress(f"Solving the IP (limit {time_limit:g} seconds)" if time_limit else "Solving the IP")
    model = build_cfl(instance, modular=modular, strengthened=True)
    opt = pyo.SolverFactory("gurobi_direct")
    options = {**GUROBI_SETTINGS, "MIPGap": 0.0, "OutputFlag": 0}
    if time_limit:
        options["TimeLimit"] = time_limit
    results = opt.solve(model, options=options, load_solutions=False)
    status = results.solver.termination_condition
    incumbent = None
    if results.problem.number_of_solutions > 0:
        model.solutions.load_from(results)
        incumbent = pyo.value(model.obj)
    optimal = status == pyo.TerminationCondition.optimal
    if optimal and incumbent is None:
        raise RuntimeError("Gurobi reported optimality without returning a solution.")
    lower_bound = results.problem.lower_bound
    lower_bound = float(lower_bound) if lower_bound is not None else None
    if lower_bound is not None and not math.isfinite(lower_bound):
        lower_bound = None
    return (*lp_values, incumbent if optimal else None, incumbent, str(status), lower_bound)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--family", nargs="+", choices=("S", "L"), default=["S", "L"])
    parser.add_argument("--seed", nargs="+", type=int, default=[301, 302, 303])
    parser.add_argument("--ratio", nargs="+", type=int, choices=(2, 4, 8), default=[2, 4, 8])
    parser.add_argument("--dual-only", action="store_true",
                        help="Skip LP and IP comparisons; no solver required.")
    parser.add_argument("--ip-time-limit", type=int, default=600,
                        help="Seconds per IP. Use 0 for no time limit.")
    parser.add_argument("--excerpt", action="store_true",
                        help="Print a short report excerpt for one instance instead of CSV.")
    args = parser.parse_args()
    if args.excerpt and (args.dual_only or any(
            len(values) != 1 for values in (args.family, args.seed, args.ratio))):
        parser.error("--excerpt needs one family, one seed, one ratio, and solver benchmarks")
    if args.ip_time_limit < 0:
        parser.error("--ip-time-limit must be nonnegative")
    writer = csv.writer(sys.stdout)
    if not args.excerpt:
        writer.writerow(("family", "seed", "ratio", "model", "best_w", "best_iteration",
                         "evaluations", "lp", "strengthened_lp", "ip_proven",
                         "ip_incumbent", "ip_status", "ip_solver_lb", "benchmark_solver",
                         "ip_limit_sec"))
    for fam, seed, ratio in product(args.family, args.seed, args.ratio):
        instance = family(fam, ratio=ratio, seed=seed)
        if args.excerpt:
            print(f"Family {fam} | ratio {ratio} | seed {seed}")
            print(f"{'Model':<6} {'LP':>11} {'LP+':>11} {'Best w':>11} {'IP':>11}")
        for modular in (False, True):
            best, when, total = best_bound(instance, modular)
            benchmarks = (None, None, None, None, "not_run", None)
            if not args.dual_only:
                benchmarks = gurobi_benchmarks(instance, modular, args.ip_time_limit)
            lp, strong, ip, incumbent, status, solver_lb = benchmarks
            if args.excerpt:
                name = "CFL-C" if modular else "CFL"
                ip_text = f"{ip:,.2f}" if ip is not None else f"[{status}]"
                print(f"{name:<6} {lp:>11,.2f} {strong:>11,.2f} {best:>11,.2f} {ip_text:>11}")
                continue
            values = ["" if v is None else f"{v:.2f}" for v in (lp, strong, ip, incumbent)]
            writer.writerow((fam, seed, ratio, "CFL-C" if modular else "CFL",
                             f"{best:.2f}", when, total, *values, status,
                             "" if solver_lb is None else f"{solver_lb:.8f}",
                             "" if args.dual_only else "Pyomo/Gurobi", args.ip_time_limit))
            sys.stdout.flush()


if __name__ == "__main__":
    main()
