"""Team 3 Part 3 checks. Run with python -m unittest discover -s tests -v."""
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from cfl_data import family
from part3_core import FORMS, HERE, RATIOS, SEEDS, SETTINGS, Instance, benchmarks, cut_list, gap_fraction
from part3_report import check_results, select_pairs, write_gaps


class Part3Checks(unittest.TestCase):
    def test_formulations_and_controls(self):
        self.assertEqual(set(FORMS.values()), {(False, False), (False, True), (True, False), (True, True)})
        self.assertEqual(len(SETTINGS), 9)
        self.assertEqual(SETTINGS["implied"], {"ImpliedCuts": 2})
        self.assertEqual(SETTINGS["start"], {})
        self.assertTrue(all(len(p) == 1 for k,p in SETTINGS.items() if k not in ("baseline","start")))

    def test_gaps_for_both_families_and_both_models(self):
        refs = benchmarks()
        self.assertEqual(len(refs),36)
        with TemporaryDirectory() as temp:
            out=Path(temp)
            write_gaps(out,out)
            self.assertEqual(len((out/"gaps.csv").read_text().splitlines()),37)
        for lp,plus,ip in refs.values():
            self.assertLessEqual(lp,plus+.01)
            self.assertLessEqual(plus,ip+.01)

    def test_mip_starts_on_all_assigned_instances(self):
        for fam in ("S","L"):
            for seed in SEEDS:
                for ratio in RATIOS:
                    inst=family(fam,ratio,seed)
                    for modular in (False,True):
                        with self.subTest(family=fam,seed=seed,ratio=ratio,modular=modular):
                            test=Instance(inst,modular)
                            opening,ship=test.greedy()
                            cost,checks=test.audit(opening,ship,True)
                            self.assertLessEqual(max(checks.values()),1e-7)
                            ref=benchmarks()[fam,seed,ratio,"CFL-C" if modular else "CFL"][2]
                            self.assertGreaterEqual(cost+.02,ref)
                            if (fam,seed,ratio)==("S",301,4):
                                self.assertAlmostEqual(cost,52442.77,places=2)

    def test_gap_formula_and_cut_classes(self):
        self.assertIsNone(gap_fraction(100,None,120))
        self.assertIsNone(gap_fraction(100,100,100))
        self.assertAlmostEqual(gap_fraction(100,115,120),.75)
        log="Cutting planes:\n  Cover: 1\n  Flow cover: 4\n  Implied bound: 22\n\nExplored 8 nodes\n"
        self.assertEqual(cut_list(log),{"Cover":1,"Flow cover":4,"Implied bound":22})
        self.assertEqual(cut_list("Explored 1 nodes\n"),{})

    def test_completed_solver_checkpoints(self):
        cases=[json.loads(p.read_text()) for p in (HERE/"part3_results"/"runs").glob("*.json")]
        if not cases:
            self.skipTest("No checkpoints available yet")
        failures=[v for v in check_results(cases) if v["result"]=="FAIL"]
        self.assertFalse(failures,failures[:5])
        for r in cases:
            if r["root_source"]=="root_end_unobserved":
                self.assertIsNone(r["z_root"])
            if r["status"]=="optimal":
                self.assertIsNotNone(r["first_inc_s"])

    def test_censored_nodes_excluded_from_solved_pair_rankings(self):
        a=dict(family="S",seed=301,ratio=4,form="CFL",setting="baseline",status="optimal",
               hardware="machine",gurobi="13.0.3")
        b={**a,"setting":"cuts","status":"time_limit"}
        self.assertEqual(len(select_pairs([a,b],"S","baseline","cuts")),1)
        self.assertEqual(select_pairs([a,b],"S","baseline","cuts",solved=True),[])
        self.assertEqual(select_pairs([a,{**b,"hardware":"different"}],"S","baseline","cuts"),[])


if __name__=="__main__":
    unittest.main()
