import json
import unittest
from pathlib import Path

import numpy as np

from openrod.design import build, cast, evaluate
from openrod.laminate import abd, section, transformed
from openrod.search import apply, scan


def job(name="lure"):
    return json.loads(
        (
            Path(__file__).resolve().parents[1] / "examples/design" / (name + ".json")
        ).read_text()
    )


class Laminate(unittest.TestCase):
    def test_isotropic(self):
        E = 90e9
        nu = 0.27
        G = E / (2 * (1 + nu))
        Q = transformed(E, E, G, nu, 0)
        np.testing.assert_allclose(Q, transformed(E, E, G, nu, 37), atol=1e-4)
        R = 0.006
        t = 0.0006
        s = section(R, [(t, Q, 1500, 0)], 0.5)
        A = np.pi * ((R + t) ** 2 - R**2)
        I = np.pi * ((R + t) ** 4 - R**4) / 4
        np.testing.assert_allclose(
            [s[k] for k in ["EA_N", "EI_Nm2", "GA_N", "GJ_Nm2", "mu_kg_m", "j_kg_m"]],
            [E * A, E * I, 0.5 * G * A, 2 * G * I, 1500 * A, 1500 * I],
        )

    def test_balanced(self):
        q = [transformed(120e9, 8e9, 4e9, 0.27, a) for a in (45, -45, -45, 45)]
        A, B, D = abd([0.00015] * 4, q)
        np.testing.assert_allclose(A[:2, 2], 0, atol=1e-7)
        np.testing.assert_allclose(B, 0, atol=1e-8)
        self.assertGreater(min(np.linalg.eigvalsh(D)), 0)

    def test_order(self):
        q = [transformed(120e9, 8e9, 4e9, 0.27, a) for a in (0, 90)]
        a = section(0.002, [(0.0003, x, 1500, 0) for x in q], 0.5)
        b = section(0.002, [(0.0003, x, 1500, 0) for x in q[::-1]], 0.5)
        self.assertGreater(b["EI_Nm2"], a["EI_Nm2"])
        np.testing.assert_allclose(a["abd"][1], -b["abd"][1], atol=1e-9)

    def test_bad_material(self):
        with self.assertRaises(ValueError):
            transformed(2.0, 3.0, 1.0, 1.0, 30)


class Design(unittest.TestCase):
    def test_guide(self):
        c = job()["case"]
        other = apply(c, {"design.parts.1.positions_mm.0": 780})
        a = evaluate(c)[0]
        b = evaluate(other)[0]
        self.assertAlmostEqual(a["mass_g"], b["mass_g"])
        self.assertAlmostEqual(
            (a["cg_mm"] - b["cg_mm"]) * a["mass_g"], 40 * 2.4, places=5
        )
        self.assertGreater(b["frequency_hz"], a["frequency_hz"])

    def test_missing_mass(self):
        c = job()["case"]
        del c["catalog"]["parts"]["kt5"]["mass_g"]
        with self.assertRaisesRegex(ValueError, "mass"):
            build(c)

    def test_no_match(self):
        j = job()
        j["variables"] = {}
        j["limits"] = {"mass_g": [0, 1]}
        rows, best = scan(j)
        self.assertEqual(len(rows), 1)
        self.assertIsNone(best)

    def test_invalid_width(self):
        j = job()
        j["variables"] = {"design.plies.0.angle_deg": [45, 0]}
        rows, best = scan(j)
        self.assertIn("across roll", rows[0]["error"])
        self.assertEqual(best["id"], 2)

    def test_limits_and_grid(self):
        for name, count in [("lure", 72), ("fixed", 36)]:
            j = job(name)
            rows, best = scan(j)
            self.assertEqual(len(rows), count)
            feasible = [r for r in rows if r.get("feasible")]
            self.assertAlmostEqual(
                best["metrics"]["mass_g"], min(r["metrics"]["mass_g"] for r in feasible)
            )
            self.assertLess(best["metrics"]["mass_g"], evaluate(j["case"])[0]["mass_g"])

    def test_initial_tension(self):
        for name in ["lure", "fixed"]:
            c = job(name)["case"]
            c["motion"]["end_s"] = 0.002
            a, _ = cast(c)
            self.assertAlmostEqual(a[0, 6], c["motion"]["payload_g"] * 0.00981)
