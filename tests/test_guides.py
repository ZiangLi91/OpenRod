"""Guide ring height: line points offset from the beam axis along the section normal."""

import copy
import json
import unittest
from pathlib import Path

import numpy as np

from openrod.design import cast
from openrod.mechanics import cable

ROOT = Path(__file__).resolve().parents[1]
# 三个竿节点（x, y, θ）+ 饵（x, y）+ 放线量 s
IDS = np.array([0, 3, 6, 9])


def state():
    q = np.zeros(12)
    q[0:3] = [0.0, 0.0, 1.4]
    q[3:6] = [0.15, 0.9, 1.3]
    q[6:9] = [0.35, 1.8, 1.1]
    q[9:11] = [1.2, 1.5]
    q[-1] = 0.1
    return q


class Derivatives(unittest.TestCase):
    def test_finite_differences_with_offsets(self):
        # 有导环偏置时，梯度和切线刚度（含转角自由度）与差分一致，且对称
        q = state()
        off = np.array([0.0, -0.02, -0.012, 0.0])
        for axial in (None, 300.0):
            g, H, U, ten = cable(q, IDS, 2.0, 120.0, axial, off)
            self.assertGreater(ten, 0)
            np.testing.assert_allclose(H, H.T, atol=1e-11 * abs(H).max())
            h = 1e-6
            for i in range(len(q)):
                dq = np.zeros_like(q)
                dq[i] = h
                gp, _, Up, _ = cable(q + dq, IDS, 2.0, 120.0, axial, off)
                gm, _, Um, _ = cable(q - dq, IDS, 2.0, 120.0, axial, off)
                self.assertAlmostEqual(g[i], (Up - Um) / (2 * h), delta=1e-6 * max(1, abs(g[i])))
                np.testing.assert_allclose(H[:, i], (gp - gm) / (2 * h), rtol=1e-6, atol=1e-6)

    def test_zero_offsets_change_nothing(self):
        q = state()
        a = cable(q, IDS, 2.0, 120.0)
        b = cable(q, IDS, 2.0, 120.0, None, np.zeros(4))
        for x, y in zip(a, b):
            np.testing.assert_array_equal(x, y)

    def test_moment_equals_offset_cross_force(self):
        # 转角自由度上的广义力 = 偏置向量 × 线对该导环的合力（平面叉积）
        q = state()
        off = np.array([0.0, -0.025, 0.0, 0.0])
        g, _, _, ten = cable(q, IDS, 2.0, 120.0, None, off)
        th = q[5]
        r = off[1] * np.array([-np.sin(th), np.cos(th)])
        P = np.array([q[0:2], q[3:5] + r, q[6:8], q[9:11]])
        u0 = (P[0] - P[1]) / np.linalg.norm(P[0] - P[1])
        u1 = (P[2] - P[1]) / np.linalg.norm(P[2] - P[1])
        force = ten * (u0 + u1)  # 线拉导环的力
        moment = r[0] * force[1] - r[1] * force[0]
        # g 是势能梯度，等于外力广义力取负
        self.assertAlmostEqual(-g[5], moment, places=10)

    def test_rejects_bad_offsets(self):
        q = state()
        with self.assertRaises(ValueError):
            cable(q, IDS, 2.0, 120.0, None, np.array([0, 0, 0, 0.01]))  # 饵点不能偏置
        with self.assertRaises(ValueError):
            cable(q, IDS, 2.0, 120.0, None, np.zeros(3))


class LureTemplate(unittest.TestCase):
    def run_case(self, heights, side="below", end=None):
        job = json.loads((ROOT / "examples/design/lure.json").read_text())
        case = copy.deepcopy(job["case"])
        for part, h in heights.items():
            key = "reel_height_mm" if case["catalog"]["parts"][part]["kind"] == "seat" else "ring_height_mm"
            case["catalog"]["parts"][part][key] = h
        case["motion"]["guide_side"] = side
        if end:
            case["motion"]["end_s"] = end
        return cast(case)[0]

    def test_static_start_not_prestretched(self):
        # 有导环高度时原长按折线路径算，初始张力仍等于饵重
        rows = self.run_case({"kl16": 22, "kl8": 14, "kt5": 9, "top": 3}, end=0.001)
        m = 0.008
        self.assertAlmostEqual(rows[0, 6], m * 9.81, delta=1e-6)

    def test_heights_change_result_and_keep_energy_balance(self):
        base = self.run_case({})
        tall = self.run_case({"kl16": 22, "kl8": 14, "kt5": 9, "top": 3})
        work = abs(tall[:, 9]).max()
        self.assertLess(abs(tall[:, -1]).max() / work, 1e-3)
        self.assertGreater(abs(tall[:, 6].max() - base[:, 6].max()), 1e-6)

    def test_reel_start_point(self):
        # 线从渔轮出线点（轮座中心、偏离竿轴 70 mm）出发：初始张力仍等于饵重，能量收支闭合
        rows = self.run_case({"dps": 70, "kl16": 22, "kl8": 14, "kt5": 9, "top": 3}, end=0.3)
        self.assertAlmostEqual(rows[0, 6], 0.008 * 9.81, delta=1e-6)
        self.assertLess(abs(rows[:, -1]).max() / abs(rows[:, 9]).max(), 1e-3)

    def test_initial_lure_hangs_under_offset_tip_ring(self):
        # 竖直初态：竿轴法向 v = (-1, 0)。纺车（below）偏置为 -h，梢环点在 x = +h（前方）；枪柄（above）在 x = -h
        job = json.loads((ROOT / "examples/design/lure.json").read_text())
        for side, x0 in (("below", 0.003), ("above", -0.003)):
            case = copy.deepcopy(job["case"])
            case["catalog"]["parts"]["top"]["ring_height_mm"] = 3
            case["motion"].update(guide_side=side, end_s=case["motion"]["dt_s"])
            rows, states = cast(case)
            # 静平衡后竿会被偏心张力和自重略微压弯，所以只要求在 0.5 mm 内、方向正确
            self.assertAlmostEqual(states[0][-3], x0, delta=5e-4)
            self.assertGreater(states[0][-3] * x0, 0)
            # 垂线长度（静平衡后梢环点到饵）= drop + 静伸长
            q = states[0]
            th = q[-4]
            tip = q[-6:-4] + (-0.003 if side == "below" else 0.003) * np.array([-np.sin(th), np.cos(th)])
            hang = np.linalg.norm(q[-3:-1] - tip)
            m, k = case["motion"]["payload_g"] / 1000, case["motion"]["line_N_m"]
            self.assertAlmostEqual(hang, case["motion"]["drop_m"] + m * 9.81 / k, delta=2e-4)

    def test_reel_height_semantics(self):
        # 不填 = 从竿底出线；0 = 从轮座中心、竿轴线上出线；正数 = 再偏离竿轴。0 到很小的正数之间不能跳变
        from unittest import mock

        import openrod.design as design
        job = json.loads((ROOT / "examples/design/lure.json").read_text())
        seat_x = job["case"]["design"]["parts"][0]["positions_mm"][0]
        seen = {}
        for h in (None, 0, 1e-6, 70):
            case = copy.deepcopy(job["case"])
            case["catalog"]["parts"]["dps"]["reel_height_mm"] = h
            case["motion"]["end_s"] = case["motion"]["dt_s"]
            with mock.patch.object(design, "simulate", wraps=design.simulate) as spy:
                cast(case)
            args, kw = spy.call_args
            x = design.build(case)[0]
            start = x[args[2][0] // 3]
            off = kw["guide_offsets"]
            seen[h] = (start, 0.0 if off is None else off[0], args[3])
        self.assertEqual(seen[None][0], 0.0)
        for h in (0, 1e-6, 70):
            self.assertEqual(seen[h][0], seat_x)
            self.assertAlmostEqual(seen[h][1], -h / 1000, places=12)  # 纺车：向下偏置为负
        # 原长 = 垂线 + 从轮座到梢环的折线长；0 与 1e-6 mm 几乎相同
        self.assertAlmostEqual(seen[0][2], seen[1e-6][2], places=9)
        self.assertAlmostEqual(seen[None][2] - seen[0][2], seat_x / 1000, places=9)

    def test_bad_side_rejected(self):
        with self.assertRaises(ValueError):
            self.run_case({"kl16": 22}, side="left", end=0.001)


if __name__ == "__main__":
    unittest.main()
