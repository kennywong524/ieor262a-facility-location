"""Instance conventions, feasible MIP starts and independent solution checks."""
import csv
import json
from pathlib import Path

import numpy as np


FORMS = {"CFL": (False, False), "CFL+": (False, True),
         "CFL-C": (True, False), "CFL-C+": (True, True)}
SETTINGS = {
    "baseline": {}, "heur": {"Heuristics": 0.05},
    "fractional": {"VarBranch": 2}, "strong": {"VarBranch": 3},
    "start": {}, "focus1": {"MIPFocus": 1}, "focus3": {"MIPFocus": 3},
    "cuts": {"Cuts": 2}, "implied": {"ImpliedCuts": 2},
}
SEEDS, RATIOS, SIZES = (301, 302, 303), (2, 4, 8), (20, 40, 60, 80, 100)
HERE = Path(__file__).resolve().parent


def benchmarks():
    result = {}
    with (HERE / "part2c_results.csv").open(newline="") as src:
        for row in csv.DictReader(src):
            if not row["ip_proven"]:
                raise ValueError(f"Missing benchmark optimum: {row}")
            key = (row["family"], int(row["seed"]), int(row["ratio"]), row["model"])
            if key in result:
                raise ValueError(f"Duplicate reference: {key}")
            result[key] = tuple(float(row[k]) for k in ("lp", "strengthened_lp", "ip_proven"))
    expected = {(f, s, r, m) for f in ("S", "L") for s in SEEDS
                for r in RATIOS for m in ("CFL", "CFL-C")}
    if result.keys() != expected:
        raise ValueError("Expected all 36 base/Track C references from Part 2(c).")
    return result


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, allow_nan=False, separators=(",", ":")) + "\n")
    temp.replace(path)


class Instance:
    """The course generator numbers both sites and customers consecutively from zero."""
    def __init__(self, data, modular):
        self.data = data
        self.modular = modular
        self.cost = np.array([[data["c"][i, j] for j in data["J"]] for i in data["I"]])
        self.demand = np.array(data["d"])
        self.fixed = np.column_stack([data["f"], data["f2"]] if modular else [data["f"]])
        self.capacity = np.column_stack([data["q"], data["q2"]] if modular else [data["q"]])

    def greedy(self):
        """Choose the cheapest average fixed-plus-shipping cost for the residual demand."""
        order = np.argsort(self.cost, axis=1, kind="stable")
        opening = np.zeros_like(self.fixed)
        ship = np.zeros_like(self.cost)
        remaining = self.demand.copy()
        unused = list(range(len(opening)))
        while remaining.sum():
            best = None
            for i in unused:
                js = order[i]
                demand = remaining[js]
                before = np.cumsum(demand) - demand
                for size, cap in enumerate(self.capacity[i]):
                    take = np.minimum(demand, np.maximum(cap - before, 0))
                    score = (self.fixed[i, size] + self.cost[i, js] @ take) / take.sum()
                    if best is None or score < best[0]:
                        best = (score, i, size, take)
            if best is None:
                raise ValueError("Insufficient capacity in the generator output.")
            _, i, size, take = best
            opening[i, size] = 1
            ship[i, order[i]] = take
            remaining -= ship[i].astype(remaining.dtype)
            unused.remove(i)
        return opening, ship

    def audit(self, opening, ship, strengthened):
        def violation(residual):
            return float(max(0, residual.max()))
        checks = {
            "demand": float(np.abs(ship.sum(axis=0) - self.demand).max()),
            "capacity": violation(ship.sum(axis=1) - (self.capacity * opening).sum(axis=1)),
            "opening_domain": max(violation(-opening), violation(opening - 1),
                                  float(np.abs(opening - np.rint(opening)).max())),
            "one_size": violation(opening.sum(axis=1) - 1),
            "nonnegative_flow": violation(-ship),
        }
        if strengthened:
            checks["shipment_bound"] = violation(ship - opening.sum(axis=1)[:, None] * self.demand)
        objective = float((self.fixed * opening).sum() + (self.cost * ship).sum())
        return objective, checks


def gap_fraction(z_lp, z_root, z_ip):
    if z_root is None or z_ip is None or abs(z_ip - z_lp) <= 1e-8:
        return None
    return (z_root - z_lp) / (z_ip - z_lp)


def cut_list(log):
    """Read only Gurobi's named entries in its end-of-run cutting-planes summary."""
    import re
    match = re.search(r"^Cutting planes:\s*\n((?:[ \t]+[^\n]+:\s*\d+\s*\n)+)", log, re.M)
    if not match:
        return {}
    pairs = re.findall(r"^[ \t]+([^:\n]+):[ \t]*(\d+)[ \t]*$", match[1], re.M)
    return {label.strip(): int(count) for label, count in pairs}


def job_id(family, seed, ratio, form, setting):
    return f"{family}_s{seed}_r{ratio}_{form}_{setting}"
