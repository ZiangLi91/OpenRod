import json
import unittest
from pathlib import Path

from openrod.inverse import check, drop_at, predict, solve
from openrod.design import build, tip_bend
from openrod.search import apply

ROOT = Path(__file__).resolve().parents[1]
CASE = json.loads((ROOT / "examples/design/lure.json").read_text(encoding="utf-8"))["case"]
VARS = {
    "design.mandrel_mm.0": [7, 13],
    "design.mandrel_mm.1": [1, 2.5],
    "design.plies.2.span_mm.1": [800, 1900],
}
TRUE = {"design.mandrel_mm.0": 9.0, "design.mandrel_mm.1": 1.7, "design.plies.2.span_mm.1": 1200}


def targets_for(case, shape):
    values = predict(case, shape)
    return [dict(t, **{("mass_g" if "mass_g" in t else "drop_mm"): float(v)})
            for t, v in zip(shape, values)]


class Forward(unittest.TestCase):
    def test_tip_drop_matches_tip_bend(self):
        _, _, rows, _ = build(CASE, bare=True)
        pts = tip_bend(rows, 0.2 * 9.81)
        self.assertAlmostEqual(predict(CASE, [{"load_g": 200, "drop_mm": 1}])[0], pts[-1, 1], places=9)
        self.assertEqual(drop_at(pts, 0), 0)

    def test_inner_point_drops_less(self):
        a, b = predict(CASE, [{"load_g": 200, "drop_mm": 1, "x_mm": 1000},
                              {"load_g": 200, "drop_mm": 1}])
        self.assertLess(0, a)
        self.assertLess(a, b)

    def test_mass_matches_build(self):
        _, beam, _, _ = build(CASE, bare=True)
        self.assertAlmostEqual(predict(CASE, [{"mass_g": 1}])[0],
                               beam.M[1::3, 1::3].sum() * 1000, places=9)


class Recover(unittest.TestCase):
    def test_recovers_known_design(self):
        shape = [{"load_g": 100}, {"load_g": 300}, {"load_g": 300, "x_mm": 1000}, {"mass_g": 1}]
        targets = targets_for(apply(CASE, TRUE), shape)
        res = solve(dict(case=CASE, variables=VARS, targets=targets, tol_mm=0.2, tol_g=0.05))
        self.assertTrue(res["reached"])
        self.assertTrue(res["identifiable"])
        self.assertEqual(res["termination"], "reached")
        self.assertAlmostEqual(res["changes"]["design.mandrel_mm.0"], 9.0, delta=0.02)
        self.assertAlmostEqual(res["changes"]["design.mandrel_mm.1"], 1.7, delta=0.02)
        self.assertAlmostEqual(res["changes"]["design.plies.2.span_mm.1"], 1200, delta=5)
        for t in res["targets"]:
            want = t.get("drop_mm", t.get("mass_g"))
            self.assertLessEqual(abs(t["predicted"] - want), 0.2)
        # The input case is not modified.
        self.assertEqual(CASE["design"]["mandrel_mm"][0], 10)

    def test_underdetermined_is_flagged(self):
        targets = targets_for(apply(CASE, TRUE), [{"load_g": 200}])
        res = solve(dict(case=CASE, variables=VARS, targets=targets))
        self.assertTrue(res["reached"])
        self.assertFalse(res["identifiable"])
        self.assertTrue(res["underdetermined"])

    def test_unreachable_stops_at_bound(self):
        # Far stiffer than any design within bounds.
        res = solve(dict(case=CASE, variables={"design.mandrel_mm.0": [9, 11]},
                         targets=[{"load_g": 200, "drop_mm": 50}]))
        self.assertFalse(res["reached"])
        self.assertEqual(res["at_bound"], ["design.mandrel_mm.0"])
        self.assertAlmostEqual(res["changes"]["design.mandrel_mm.0"], 11)

    def test_already_met_returns_start(self):
        targets = targets_for(CASE, [{"load_g": 200}])
        res = solve(dict(case=CASE, variables=VARS, targets=targets))
        self.assertTrue(res["reached"])
        self.assertEqual(len(res["history"]), 1)
        self.assertAlmostEqual(res["changes"]["design.mandrel_mm.0"], 10)


class Rounding(unittest.TestCase):
    def test_snaps_inside_unaligned_bounds(self):
        res = solve(dict(case=CASE, variables={"design.mandrel_mm.0": [10.001, 10.013]},
                         targets=[{"load_g": 200, "drop_mm": 50}]),
                    steps={"design.mandrel_mm.0": 0.01})
        self.assertEqual(res["changes"]["design.mandrel_mm.0"], 10.01)
        self.assertFalse(res["reached"])
        self.assertIn(res["termination"], ("stalled", "max_iter"))

    def test_rounded_prediction_is_reevaluated(self):
        targets = targets_for(apply(CASE, TRUE), [{"load_g": 100}, {"load_g": 300}, {"mass_g": 1}])
        res = solve(dict(case=CASE, variables=VARS, targets=targets, tol_mm=2, tol_g=0.5),
                    steps={"design.plies.2.span_mm.1": 1.0, "design.mandrel_mm.0": 0.01,
                           "design.mandrel_mm.1": 0.01})
        again = predict(res["case"], targets)
        for t, v in zip(res["targets"], again):
            self.assertAlmostEqual(t["predicted"], v, places=9)
        self.assertEqual(res["changes"]["design.plies.2.span_mm.1"] % 1, 0)


class Validation(unittest.TestCase):
    def job(self, **kw):
        j = dict(case=CASE, variables=dict(VARS), targets=[{"load_g": 200, "drop_mm": 500}])
        j.update(kw)
        return j

    def test_rejects_bad_jobs(self):
        bad = [
            self.job(variables={}),
            self.job(variables={"mesh_mm": [10, 20]}),
            self.job(variables={"design.name": [0, 1]}),
            self.job(variables={"design.mandrel_mm.0": [5, 5]}),
            self.job(variables={"design.mandrel_mm.0": [5, float("inf")]}),
            self.job(targets=[]),
            self.job(targets=[{"load_g": 200}]),
            self.job(targets=[{"load_g": -1, "drop_mm": 5}]),
            self.job(targets=[{"load_g": True, "drop_mm": 5}]),
            self.job(targets=[{"load_g": 200, "drop_mm": 5, "x_mm": 0}]),
            self.job(targets=[{"mass_g": 0}]),
            self.job(tol_mm=0),
            self.job(targets=[{"mass_g": 100, "load_g": 200, "drop_mm": 30}]),
            self.job(targets=[{"load_g": 200, "drop_mm": 30, "extra": 1}]),
            self.job(targets=["200, 30"]),
            self.job(variables={"design.plies.02.span_mm.1": [800, 1900]}),
            self.job(bare="yes"),
        ]
        for j in bad:
            with self.assertRaises(ValueError, msg=str(j)[:200]):
                check(j)

    def test_off_grid_bounds(self):
        with self.assertRaises(ValueError):
            check(self.job(variables={"design.mandrel_mm.0": [10.001, 10.003]}),
                  {"design.mandrel_mm.0": 0.01})

    def test_position_beyond_tip(self):
        with self.assertRaises(ValueError):
            predict(CASE, [{"load_g": 200, "drop_mm": 5, "x_mm": 5000}])


if __name__ == "__main__":
    unittest.main()
