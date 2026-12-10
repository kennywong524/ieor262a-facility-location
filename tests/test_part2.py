"""Check the exact covering knapsack and the bounds used in Parts 2(d) and 2(e)."""
import itertools
import unittest

import numpy as np

from part1.cfl_data import family
from part2.lagrangian import FacilityLagrangian, cover_choices
from part2.part2a import evaluate_w


class Part2Tests(unittest.TestCase):
    def test_cover_matches_enumeration_with_one_or_two_sizes(self):
        capacities = np.array([[0, 3, 6], [0, 5, 10], [0, 4, 8]])
        costs = np.array([[0, -2, 4], [0, 3, 3], [0, 2, 1]])
        sites = np.arange(len(costs))
        for sizes in (2, 3):
            q, h = capacities[:, :sizes], costs[:, :sizes]
            for demand in range(int(q[:, -1].sum()) + 1):
                with self.subTest(sizes=sizes, demand=demand):
                    feasible = (choice for choice in itertools.product(range(sizes), repeat=len(q))
                                if q[sites, choice].sum() >= demand)
                    expected = min(h[sites, choice].sum() for choice in feasible)
                    picked = cover_choices(h, q, demand)
                    self.assertGreaterEqual(q[sites, picked].sum(), demand)
                    self.assertEqual(h[sites, picked].sum(), expected)

    def test_demand_relaxations_at_fixed_prices(self):
        instance = family("S", ratio=4, seed=301)
        for modular in (False, True):
            model = FacilityLagrangian(instance, modular)
            for price in (0.0, 40.0):
                with self.subTest(modular=modular, price=price):
                    lam = np.full(len(instance["J"]), price)
                    uncapped, _ = model.evaluate(lam, bounded=False)
                    bounded, _ = model.evaluate(lam, bounded=True)
                    covered, _ = model.evaluate(lam, bounded=True, cover=True)
                    self.assertLessEqual(uncapped, bounded + 1e-7)
                    self.assertLessEqual(bounded, covered + 1e-7)
                    self.assertLessEqual(covered, 49932.72 + 1e-7)
                    if price == 0.0:
                        self.assertAlmostEqual(covered, 24380 if modular else 28125)
                    if not modular:
                        expected, _, _ = evaluate_w(dict(enumerate(lam)), instance)
                        self.assertAlmostEqual(bounded, expected, places=6)


if __name__ == "__main__":
    unittest.main()
