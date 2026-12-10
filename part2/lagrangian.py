"""Facility location Lagrangian for parts 2(c), 2(d), and 2(e)."""
from dataclasses import dataclass

import numpy as np


def cover_choices(costs, capacities, demand):
    """Exact minimum-cost choice of one size per site, with total capacity >= demand.

    Column zero represents a closed site. Later columns have increasing capacity.
    Start with each site's cheapest choice. Only upgrades can help cover a deficit:
    a smaller choice costs at least as much as that site's cheapest choice.
    """
    rows = np.arange(len(costs))
    sizes = costs.argmin(axis=1)
    base_capacity = capacities[rows, sizes]
    deficit = int(demand - base_capacity.sum())
    if deficit <= 0:
        return sizes

    # Buying the largest size at selected sites gives a feasible upper bound
    # on the EXTRA cost. An individual upgrade above that bound can be skipped.
    extra_capacity = capacities - base_capacity[:, None]
    base_cost = costs[rows, sizes]
    extra_cost = costs - base_cost[:, None]
    active = np.flatnonzero(extra_capacity[:, -1] > 0)
    increments = extra_capacity[active, -1]
    if increments.sum() < deficit:
        raise ValueError("The available site capacities cannot meet total demand.")
    order = active[np.argsort(extra_cost[active, -1] / increments, kind="stable")]
    end = np.searchsorted(np.cumsum(extra_capacity[order, -1]), deficit)
    upper = extra_cost[order[:end + 1], -1].sum()
    single = extra_cost[extra_capacity >= deficit]
    if single.size:
        upper = min(upper, single.min())
    upper += 1e-10 * max(1.0, abs(upper))

    # values[r] is the least extra cost to cover at least r units of deficit
    # with the sites processed so far. All options for one site read the SAME
    # previous row, so small and large cannot both be purchased at a site.
    values = np.full(deficit + 1, np.inf)
    values[0] = 0.0
    feasible_upgrades = (extra_capacity > 0) & (extra_cost <= upper)
    sites = np.flatnonzero(feasible_upgrades.any(axis=1))
    selected = np.zeros((len(sites), deficit + 1), dtype=np.int8)
    candidate = np.empty_like(values)
    for k, i in enumerate(sites):
        next_values = values.copy()
        for t in np.flatnonzero(feasible_upgrades[i]):
            gain = min(deficit, int(extra_capacity[i, t]))
            price = extra_cost[i, t]
            candidate[:gain + 1] = price
            candidate[gain + 1:] = price + values[1:deficit - gain + 1]
            better = candidate < next_values
            next_values[better] = candidate[better]
            selected[k, better] = t
        values = next_values
    if not np.isfinite(values[deficit]):
        raise RuntimeError("The covering knapsack has no finite solution.")
    remaining = deficit
    for k in range(len(sites) - 1, -1, -1):
        i = sites[k]
        t = selected[k, remaining]
        if t:
            sizes[i] = t
            remaining = max(0, remaining - int(extra_capacity[i, t]))
        if remaining == 0:
            break
    if remaining:
        raise RuntimeError("Failed to recover a feasible knapsack solution.")
    return sizes


class FacilityLagrangian:
    def __init__(self, instance, modular=False):
        sites, customers = instance["I"], instance["J"]
        self.demand = np.asarray(instance["d"], dtype=int)
        self.total = int(self.demand.sum())
        self.shipping = np.array([[instance["c"][i, j] for j in customers] for i in sites])
        capacities = [np.zeros(len(sites), dtype=int), instance["q"]]
        costs = [np.zeros(len(sites)), instance["f"]]
        if modular:
            capacities.append(instance["q2"])
            costs.append(instance["f2"])
        self.capacity = np.column_stack(capacities)
        self.fixed = np.column_stack(costs)
        self.sites = np.arange(len(sites))

    def evaluate(self, prices, *, bounded, cover=False):
        """Return the exact value at these prices and demand minus shipments."""
        reduced = self.shipping - prices
        if not bounded:
            # Without x_ij <= d_j, use all capacity on a cheapest negative arc.
            customer = reduced.argmin(axis=1)
            minimum = reduced[self.sites, customer]
            cost = self.fixed + self.capacity * np.minimum(minimum, 0.0)[:, None]
            size = (cover_choices(cost, self.capacity, self.total) if cover
                    else cost.argmin(axis=1))
            shipped = self.capacity[self.sites, size] * (minimum < 0)
            received = np.bincount(customer, weights=shipped, minlength=len(prices))
        else:
            order = np.argsort(reduced, axis=1, kind="stable")
            sorted_cost = np.take_along_axis(reduced, order, axis=1)
            demand = self.demand[order]
            before = demand.cumsum(axis=1) - demand
            cost = self.fixed.copy()
            fills = []
            for t in range(1, cost.shape[1]):
                left = np.maximum(0, self.capacity[:, t, None] - before)
                fill = np.minimum(demand, left)
                fill[sorted_cost >= 0] = 0
                cost[:, t] += (fill * sorted_cost).sum(axis=1)
                fills.append(fill)
            size = (cover_choices(cost, self.capacity, self.total) if cover
                    else cost.argmin(axis=1))
            shipments = np.zeros_like(demand)
            for t, fill in enumerate(fills, start=1):
                chosen = size == t
                shipments[chosen] = fill[chosen]
            received = np.bincount(order.ravel(), weights=shipments.ravel(),
                                   minlength=len(prices))
        value = float(prices @ self.demand + cost[self.sites, size].sum())
        return value, self.demand - received


@dataclass
class SearchResult:
    first: float
    best: float
    best_at: int
    evaluations: int
    best_prices: np.ndarray


def ascent(model, start, *, bounded, cover=False, iterations=5000, progress=None):
    """Unrestricted multipliers, normalized step 10/sqrt(t), same as part 2(c)."""
    prices = np.array(start, dtype=float, copy=True)
    best = -np.inf
    for t in range(1, iterations + 1):
        value, residual = model.evaluate(prices, bounded=bounded, cover=cover)
        if t == 1:
            first = value
        if value > best:
            best = value
            best_at = t
            best_prices = prices.copy()
        if progress is not None and t % 1000 == 0:
            progress(t, best)
        if np.max(np.abs(residual)) <= 1e-3:
            break
        prices += (10.0 / np.sqrt(t)) * residual / np.linalg.norm(residual)
    return SearchResult(first, best, best_at, t, best_prices)
