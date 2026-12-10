"""Check the Part 3(a) gaps against the properties the report relies on."""
import unittest

from part3.part3a import gaps, load_rows


class Part3aTests(unittest.TestCase):
    def setUp(self):
        self.records = gaps(load_rows())

    def test_all_eighteen_instances(self):
        self.assertEqual(len(self.records), 18)

    def test_bounds_are_ordered(self):
        # Adding x_ij <= d_j y_i can only raise the LP bound, and no LP exceeds the IP.
        for r in self.records:
            with self.subTest(r=(r["family"], r["seed"], r["ratio"])):
                self.assertLessEqual(r["lp"], r["lp_plus"] + 0.01)
                self.assertLessEqual(r["lp_plus"], r["ip"] + 0.01)
                self.assertGreaterEqual(r["gap"], r["gap_plus"])

    def test_base_gap_grows_with_ratio(self):
        for fam in ("S", "L"):
            for seed in (301, 302, 303):
                with self.subTest(family=fam, seed=seed):
                    series = [r["gap"] for r in sorted(self.records, key=lambda r: r["ratio"])
                              if r["family"] == fam and r["seed"] == seed]
                    self.assertEqual(series, sorted(series))


if __name__ == "__main__":
    unittest.main()
