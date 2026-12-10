"""Compare the greedy and Pyomo values for the Part 2(a) example."""
from math import isclose

import numpy as np
import pyomo.environ as pyo

from part1.cfl_data import family
from part1.cfl_model import build_cfl, solve
from part2.lagrangian import FacilityLagrangian


def main():
    inst = family("S", seed=301, ratio=4)
    prices = np.full(len(inst["J"]), 40.0)
    print("Family S | seed 301 | ratio 4 | all demand multipliers = 40")
    print("Model       Greedy w      Pyomo w   Site choices")
    for modular in (False, True):
        greedy, _ = FacilityLagrangian(inst, modular).evaluate(prices, bounded=True)
        model = build_cfl(inst, modular=modular)
        model.demand.deactivate()
        for i, j in model.x:
            model.x[i, j].setub(inst["d"][j])
        adjustment = sum(prices[j] * (inst["d"][j] - sum(model.x[i, j] for i in model.I))
                         for j in model.J)
        model.obj.set_value(model.obj.expr + adjustment)
        optimum, _, _ = solve(model, require_optimal=True, MIPGap=0)
        if not isclose(greedy, optimum, rel_tol=0, abs_tol=1e-5):
            raise ValueError(f"Greedy value {greedy} differs from Pyomo value {optimum}")
        if modular:
            small = sum(round(pyo.value(model.s[i])) for i in model.I)
            large = sum(round(pyo.value(model.ell[i])) for i in model.I)
            choices = f"{small} small, {large} large, {len(model.I)-small-large} closed"
            name = "CFL-C"
        else:
            opened = sum(round(pyo.value(model.y[i])) for i in model.I)
            choices = f"{opened} open, {len(model.I)-opened} closed"
            name = "CFL"
        print(f"{name:<6} {greedy:12,.2f} {optimum:12,.2f}   {choices}")


if __name__ == "__main__":
    main()
