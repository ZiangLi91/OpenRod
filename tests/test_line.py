"""Line model: payout-dependent stiffness EA/(rest + payout), spool coupling, solver tolerance."""

import copy
import json
import unittest
from pathlib import Path

import numpy as np

from openrod.design import cast
from openrod.mechanics import cable, example, simulate

ROOT = Path(__file__).resolve().parents[1]
IDS = np.array([0, 3, 6, 9])


def state(seed, payout=0.2):
    # 三个导环点加饵（每点 x, y，中间夹一个转角自由度），最后一个自由度为放线量 s
    rng = np.random.default_rng(seed)
    q = np.zeros(12)
    q[0:2], q[3:5], q[6:8], q[9:11] = [0, 0], [0.1, 0.9], [0.05, 2.0], [0.6, 1.2]
    q += 0.01 * rng.standard_normal(12) * (np.arange(12) % 3 != 2)
    q[-1] = payout
    return q


def path_length(q):
    # 独立于 cable() 的折线长度
    P = np.array([q[i:i + 2] for i in IDS])
    return np.linalg.norm(np.diff(P, axis=0), axis=1).sum()


class Derivatives(unittest.TestCase):
    def check(self, q, rest, EA):
        g, H, U, ten = cable(q, IDS, rest, 0.0, EA)
        self.assertGreater(ten, 0)
        np.testing.assert_allclose(H, H.T, rtol=0, atol=1e-11 * abs(H).max())
        self.assertGreater(np.linalg.eigvalsh(H).min(), -1e-9 * abs(H).max())
        h = 1e-6
        for i in range(len(q)):
            dq = np.zeros_like(q)
            dq[i] = h
            gp, _, Up, _ = cable(q + dq, IDS, rest, 0.0, EA)
            gm, _, Um, _ = cable(q - dq, IDS, rest, 0.0, EA)
            self.assertAlmostEqual(g[i], (Up - Um) / (2 * h), delta=1e-6 * max(1, abs(g[i])))
            np.testing.assert_allclose(H[:, i], (gp - gm) / (2 * h), rtol=1e-6, atol=1e-6)

    def test_large_strain(self):
        # 大应变构形：梯度、切线刚度与差分一致，且对称半正定
        q = state(1)
        self.check(q, 2.0, 400.0)

    def test_small_strain_and_long_payout(self):
        # 小应变、长放线：rest 取得让伸长只有约 0.1%
        q = state(2, payout=5.0)
        rest = path_length(q) / 1.001 - 5.0
        self.check(q, rest, 400.0)


class Limits(unittest.TestCase):
    def test_matches_constant_stiffness_at_zero_payout(self):
        # 放线量为 0 且 EA = k·rest 时，除放线自由度外与常刚度线完全相同
        q = state(3, payout=0.0)
        rest, k = 2.0, 150.0
        g1, H1, U1, t1 = cable(q, IDS, rest, k)
        g2, H2, U2, t2 = cable(q, IDS, rest, 0.0, k * rest)
        self.assertAlmostEqual(U1, U2, places=12)
        self.assertAlmostEqual(t1, t2, places=10)
        np.testing.assert_allclose(g1[:-1], g2[:-1], rtol=1e-12, atol=1e-12)
        np.testing.assert_allclose(H1[:-1, :-1], H2[:-1, :-1], rtol=1e-12, atol=1e-9)
        # 放线方向的广义力多出 T·e/(2·rest)
        e = path_length(q) - rest
        self.assertAlmostEqual(g2[-1], -t2 * (1 + e / (2 * rest)), places=10)

    def test_same_stretch_softer_with_payout(self):
        # 固定伸长量 e0，放线越多张力越小：T = EA·e0/(rest + s)
        rest, EA, e0 = 2.5, 400.0, 0.01
        base = state(4, payout=0.0)
        tensions = []
        for s in (0.0, 1.0, 3.0):
            q = base.copy()
            q[-1] = s
            # 把饵沿最后一段方向挪动，使路径长度 = rest + s + e0
            need = rest + s + e0 - (path_length(q) - np.linalg.norm(q[9:11] - q[6:8]))
            d = (q[9:11] - q[6:8]) / np.linalg.norm(q[9:11] - q[6:8])
            q[9:11] = q[6:8] + need * d
            self.assertAlmostEqual(path_length(q), rest + s + e0, places=12)
            ten = cable(q, IDS, rest, 0.0, EA)[3]
            self.assertAlmostEqual(ten, EA * e0 / (rest + s), places=10)
            tensions.append(ten)
        self.assertTrue(tensions[0] > tensions[1] > tensions[2])

    def test_slack_and_invalid_inputs(self):
        q = state(5, payout=10.0)
        g, H, U, ten = cable(q, IDS, 2.0, 0.0, 400.0)
        self.assertEqual((U, ten), (0.0, 0.0))
        self.assertFalse(g.any() or H.any())
        q = state(5, payout=0.0)
        for bad in (0.0, -1.0, np.inf, True):
            with self.assertRaises(ValueError):
                cable(q, IDS, 2.0, 0.0, bad)
        q[-1] = -3.0
        with self.assertRaises(ValueError):
            cable(q, IDS, 2.0, 0.0, 400.0)


class LureCast(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        args = list(example("lure", 16))
        cls.args, cls.rest, cls.k = args, args[3], args[4]
        cls.EA = cls.k * cls.rest
        cls.dt = 0.0005
        cls.rows, cls.states = simulate(*args, dt=cls.dt, end=0.4, line_EA=cls.EA)

    def test_energy_balance(self):
        work = abs(self.rows[:, 9]).max()
        self.assertLess(abs(self.rows[:, -1]).max() / work, 2e-4)

    def test_tension_uses_free_length_after_release(self):
        # 释放后每个时刻的张力都等于 EA·max(0, ℓ − L)/L，L = rest + s，且线确实放长了
        ids = self.args[2]
        checked = 0
        for row, q in zip(self.rows, self.states):
            if row[0] <= 0.18:
                continue
            P = q[ids[:, None] + np.arange(2)]
            ell = np.linalg.norm(np.diff(P, axis=0), axis=1).sum()
            L = self.rest + q[-1]
            expected = self.EA * max(0.0, ell - L) / L
            self.assertAlmostEqual(row[6], expected, delta=1e-9 * max(1, expected))
            checked += expected > 0
        self.assertGreater(checked, 10)
        self.assertGreater(self.rows[-1, 7], 1.0)


class FineMesh(unittest.TestCase):
    def test_fine_mesh_converges_to_static_equilibrium(self):
        # 回归：台钓模板网格加密到 25 mm 时，旧的绝对容差 1e-7 低于舍入误差，第 0 步就报不收敛
        job = json.loads((ROOT / "examples/design/fixed.json").read_text())
        case = copy.deepcopy(job["case"])
        case["mesh_mm"] = 25
        case["motion"]["end_s"] = 2 * case["motion"]["dt_s"]
        rows = cast(case)[0]
        self.assertEqual(len(rows), 3)
        self.assertTrue(np.isfinite(rows).all())
        # 初始静平衡：线张力等于坠重
        m = case["motion"]["payload_g"] / 1000
        self.assertAlmostEqual(rows[0, 6], m * 9.81, delta=1e-6 * m * 9.81)

    def test_ea_only_motion(self):
        # 只给 line_EA_N、不给 line_N_m 也能算；坏的 EA 被拒绝
        job = json.loads((ROOT / "examples/design/lure.json").read_text())
        case = copy.deepcopy(job["case"])
        motion = case["motion"]
        motion["line_EA_N"] = motion.pop("line_N_m") * (motion["drop_m"] + case["design"]["length_mm"] / 1000)
        motion["end_s"] = 4 * motion["dt_s"]
        self.assertTrue(np.isfinite(cast(case)[0]).all())
        for bad in (0, -5, True, float("nan")):
            motion["line_EA_N"] = bad
            with self.assertRaises(ValueError):
                cast(case)



class StepSplitting(unittest.TestCase):
    def test_unsplit_steps_see_exact_grid_times(self):
        # 不拆步时，握把运动在 i·dt 时刻求值（不是 (i−1)·dt + dt 的浮点重建），输出时间也是 i·dt
        args = list(example("lure", 8))
        grip, seen = args[8], []

        def spy(t):
            seen.append(t)
            return grip(t)

        args[8] = spy
        dt = 0.0006
        rows, _ = simulate(*args, dt=dt, end=0.05)
        steps = np.arange(len(rows))
        self.assertTrue(set(steps * dt) <= set(seen))
        np.testing.assert_array_equal(rows[:, 0], steps * dt)

    def test_failure_reports_time_and_residual(self):
        # 拆到底仍不收敛时，报出时间、步号和残差（这里用一个离谱的大步长逼它失败）
        from openrod.mechanics import NewtonFailure
        args = list(example("fixed", 8))
        grip = args[8]

        def teleport(t):
            # 竿底在 0.01 s 后瞬间转 3 rad，任何步长都追不上
            g = grip(t)
            if t > 0.01:
                g[0, 2] += 3.0
            return g

        args[8] = teleport
        with self.assertRaises(NewtonFailure) as ctx:
            simulate(*args, dt=0.002, end=0.04)
        err = ctx.exception
        self.assertIsNotNone(err.step)
        self.assertTrue(np.isfinite(err.residual))

    def test_hard_whip_with_coarse_step_completes(self):
        # 回归：台钓模板 10 g 坠、0.25 s 内挥 60°、步长 0.5 ms，线绷紧瞬间牛顿迭代发散。
        # 现在不收敛的步会自动对半拆小重算，结果仍按整步输出
        job = json.loads((ROOT / "examples/design/fixed.json").read_text())
        case = copy.deepcopy(job["case"])
        case["motion"].update(payload_g=10, stroke_deg=60, stroke_s=0.25, dt_s=0.0005)
        rows = cast(case)[0]
        self.assertEqual(len(rows), round(case["motion"]["end_s"] / 0.0005) + 1)
        self.assertTrue(np.isfinite(rows).all())
        np.testing.assert_allclose(np.diff(rows[:, 0]), 0.0005, rtol=1e-9)
        self.assertLess(abs(rows[:, -1]).max() / abs(rows[:, 9]).max(), 0.1)


if __name__ == "__main__":
    unittest.main()
