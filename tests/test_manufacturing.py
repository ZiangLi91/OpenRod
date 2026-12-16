import json
import math
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree

import numpy as np

from openrod.manufacturing import develop, export, plan


class Manufacturing(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[1] / "examples/manufacturing"
        self.catalog = json.loads((root / "catalog.json").read_text())
        self.design = json.loads((root / "spinning.json").read_text())

    def test_rectangle(self):
        p, a = develop(150, 10, 10, 90, 1)
        np.testing.assert_allclose(p.max(axis=0), [math.pi * 10 + 1, 150])
        self.assertAlmostEqual(a, 150 * (10 * math.pi + 1))

    def test_area(self):
        for angle in [-45, 0, 45, 90]:
            p, a = develop(500, 12, 3, angle, 1)
            x, y = p.T
            self.assertAlmostEqual(
                abs(x @ np.roll(y, 1) - y @ np.roll(x, 1)) / 2 / a, 1, places=5
            )

    def test_packing(self):
        rows, _, parts, bom = plan(self.design, self.catalog)
        self.assertEqual(len(parts), 9)
        self.assertEqual(sum(r["qty"] for r in bom if r["unit"] == "pcs"), 9)
        self.assertAlmostEqual(
            rows[1]["butt_arc_mm"] - rows[0]["butt_arc_mm"], math.pi * 0.3
        )
        for i, r in enumerate(rows):
            x, y = r["roll_x_mm"], r["roll_y_mm"]
            self.assertLessEqual(y + r["width_mm"], 285)
            self.assertLessEqual(x + r["feed_mm"], bom[0]["qty"] * 1000 + 1e-8)
            for s in rows[:i]:
                u, v = s["roll_x_mm"], s["roll_y_mm"]
                self.assertTrue(
                    x >= u + s["feed_mm"] + 5
                    or y >= v + s["width_mm"] + 5
                    or u >= x + r["feed_mm"] + 5
                    or v >= y + r["width_mm"] + 5
                )

    def test_roll_width(self):
        self.design["plies"][0]["angle_deg"] = 45
        with self.assertRaisesRegex(ValueError, "across roll"):
            plan(self.design, self.catalog)

    def test_step(self):
        self.design["plies"][-1]["span_mm"] = [0, 350]
        with self.assertRaisesRegex(ValueError, "thickness step"):
            plan(self.design, self.catalog)

    def test_bore(self):
        self.catalog["parts"]["dps"]["bore_mm"] = 9
        with self.assertRaisesRegex(ValueError, "bore"):
            plan(self.design, self.catalog)

    def test_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            export(self.design, self.catalog, tmp)
            svg = ElementTree.parse(Path(tmp) / "roll-1.svg")
            self.assertEqual(len(svg.findall(".//{*}polygon")), 6)
            self.assertTrue((Path(tmp) / "profile.csv").exists())
