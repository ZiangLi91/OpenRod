import json
import unittest
from pathlib import Path

import numpy as np

from openrod import nesting
from openrod.manufacturing import plan, roll_layouts

ROOT = Path(__file__).resolve().parents[1]


def _inside(pts, poly):
    """Even-odd point in polygon test, vectorised over pts."""
    x, y = pts[:, 0:1], pts[:, 1:2]
    a, b = poly, np.roll(poly, -1, axis=0)
    cross = (a[:, 1] > y) != (b[:, 1] > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        xi = a[:, 0] + (y - a[:, 1]) * (b[:, 0] - a[:, 0]) / (b[:, 1] - a[:, 1])
    return np.count_nonzero(cross & (x < xi), axis=1) % 2 == 1


def _point_seg(p, a, b):
    d = b - a
    t = np.clip(np.einsum("ijk,ijk->ij", p[:, None] - a[None], d[None]) /
                np.maximum(np.einsum("ij,ij->i", d, d), 1e-30)[None], 0, 1)
    q = a[None] + t[..., None] * d[None]
    return np.linalg.norm(p[:, None] - q, axis=2).min()


def clearance(P, Q):
    """Smallest distance between two polygon outlines, negative if they overlap."""
    if _inside(P, Q).any() or _inside(Q, P).any():
        return -1.0
    d = min(_point_seg(P, Q, np.roll(Q, -1, axis=0)), _point_seg(Q, P, np.roll(P, -1, axis=0)))
    # Crossing edges without contained vertices: check segment intersection.
    a, b = P, np.roll(P, -1, axis=0)
    c, e = Q, np.roll(Q, -1, axis=0)

    def orient(p, q, r):
        return np.sign((q[..., 0] - p[..., 0]) * (r[..., 1] - p[..., 1]) -
                       (q[..., 1] - p[..., 1]) * (r[..., 0] - p[..., 0]))
    o1 = orient(a[:, None], b[:, None], c[None]); o2 = orient(a[:, None], b[:, None], e[None])
    o3 = orient(c[None], e[None], a[:, None]); o4 = orient(c[None], e[None], b[:, None])
    if ((o1 * o2 < 0) & (o3 * o4 < 0)).any():
        return -1.0
    return d


class NestingTest(unittest.TestCase):
    def check_sheet(self, sheet, design):
        width, edge, gap = sheet["width_mm"], design["edge_mm"], design["gap_mm"]
        polys = []
        for piece in sheet["pieces"]:
            xy = np.array([list(map(float, p.split(","))) for p in piece["points"].split()])
            xy[:, 1] = width - xy[:, 1]
            self.assertGreaterEqual(xy[:, 0].min(), -1e-4)
            self.assertGreaterEqual(xy[:, 1].min(), edge - 1e-4)
            self.assertLessEqual(xy[:, 1].max(), width - edge + 1e-4)
            self.assertLessEqual(xy[:, 0].max(), sheet["length_mm"] + 1e-4)
            polys.append(xy)
        for i in range(len(polys)):
            for j in range(i):
                self.assertGreaterEqual(clearance(polys[i], polys[j]), gap - 1e-4,
                                        f"pieces {i} and {j} closer than the cutting gap")

    def test_examples_no_overlap_and_shorter(self):
        for name in ("lure", "fixed"):
            case = json.loads((ROOT / "examples/design" / f"{name}.json").read_text(encoding="utf-8"))["case"]
            for copies in (1, 3):
                with self.subTest(name=name, copies=copies):
                    d = dict(case["design"], copies=copies)
                    cuts, shapes, _, bom = plan(d, case["catalog"])
                    sheets = roll_layouts(d, case["catalog"], cuts, shapes)
                    for sheet in sheets:
                        self.assertEqual(len(sheet["pieces"]), copies * len(cuts))
                        self.assertLessEqual(sheet["length_mm"], sheet["boxes_length_mm"] + 1e-9)
                        self.check_sheet(sheet, d)
                    self.assertAlmostEqual(bom[0]["qty"] * 1000 * copies, sheets[0]["length_mm"])

    def test_batch_saves_material(self):
        case = json.loads((ROOT / "examples/design/fixed.json").read_text(encoding="utf-8"))["case"]
        d = dict(case["design"], copies=5)
        cuts, shapes, _, _ = plan(d, case["catalog"])
        sheet = roll_layouts(d, case["catalog"], cuts, shapes)[0]
        self.assertLess(sheet["length_mm"], 0.85 * sheet["boxes_length_mm"])

    def test_turning_is_rotation_not_mirror(self):
        p = np.array([[0, 0], [10, 0], [10, 2], [3, 5], [0, 5.0]])
        t = nesting.turned(p)
        self.assertAlmostEqual(nesting.polygon_area(t), nesting.polygon_area(p))
        # Signed area keeps its sign under rotation, flips under a mirror.
        def signed(q):
            return 0.5 * np.sum(q[:, 0] * np.roll(q[:, 1], -1) - np.roll(q[:, 0], -1) * q[:, 1])
        self.assertAlmostEqual(signed(t), signed(p))

    def test_interlocking_triangles(self):
        tri = np.array([[0, 0], [200, 0], [0, 100.0]])
        length, place = nesting.skyline([tri, tri], 110, 0, 2)
        self.assertLess(length, 260)          # boxes would need 402
        self.assertTrue(place[0][2] != place[1][2])

    def test_partial_last_row_still_fits(self):
        from openrod.manufacturing import develop
        p = develop(100.000006, 10, 10, 0, 0)[0]          # 31.416 mm across
        length, place = nesting.skyline([p, p], 31.5, 0, 1.000003)
        self.assertAlmostEqual(length, 201.000015, places=5)

    def test_vertical_gap_not_doubled(self):
        r = np.array([[0., 0.], [100., 0.], [100., 10.], [0., 10.]])
        length, place = nesting.skyline([r, r], 22, 0, 2)
        self.assertAlmostEqual(length, 100)
        self.assertGreaterEqual(abs(place[0][1] - place[1][1]), 12 - 1e-9)

    def test_first_copy_matches_cut_row(self):
        case = json.loads((ROOT / "examples/design/lure.json").read_text(encoding="utf-8"))["case"]
        d = dict(case["design"], copies=2)
        cuts, shapes, _, _ = plan(d, case["catalog"])
        sheet = roll_layouts(d, case["catalog"], cuts, shapes)[0]
        firsts = [q for q in sheet["pieces"] if q["copy"] == 1]
        self.assertEqual([(q["x_mm"], q["y_mm"]) for q in firsts],
                         [(c["roll_x_mm"], c["roll_y_mm"]) for c in cuts])

    def test_copies_validation(self):
        case = json.loads((ROOT / "examples/design/lure.json").read_text(encoding="utf-8"))["case"]
        for bad in (0, 51, 2.5, True):
            with self.assertRaises(ValueError):
                plan(dict(case["design"], copies=bad), case["catalog"])


if __name__ == "__main__":
    unittest.main()
