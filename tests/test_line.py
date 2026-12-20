"""Variable line stiffness EA/(rest + payout): derivatives, limits and energy."""

import unittest

import numpy as np

from openrod.mechanics import cable, example, simulate


def state(rng):
    # 三个导环点加饵，最后一个自由度为放线量 s
    q = np.zeros(3 * 3 + 3)
    q[0:2], q[3:5], q[6:8] = [0, 0], [0.1, 0.9], [0.05, 2.0]
    q[9:11] = [0.6, 1.2]
    q[-1] = 0.2
    return q + 0.01 * rng.standard_normal(len(q)) * (np.arange(len(q)) % 3 != 2)


class LineStiffness(unittest.TestCase):
    ids = np.array([0, 3, 6, 9])

    def test_gradient_and_hessian_match_finite_differences(self):
        # 解析梯度和切线刚度必须与势能的数值差分一致
        rng = np.random.default_rng(1)
        q = state(rng)
        rest, EA = 2.0, 400.0
        g, H, U, ten = cable(q, self.ids, rest, 0.0, EA)
        self.assertGreater(ten, 0)
        eps = 1e-6
        for i in range(len(q)):
            dq = np.zeros_like(q)
            dq[i] = eps
            gp, _, Up, _ = cable(q + dq, self.ids, rest, 0.0, EA)
            gm, _, Um, _ = cable(q - dq, self.ids, rest, 0.0, EA)
            self.assertAlmostEqual(g[i], (Up - Um) / (2 * eps), delta=1e-5 * max(1, abs(g[i])))
            np.testing.assert_allclose(H[:, i], (gp - gm) / (2 * eps), atol=1e-4 * max(1, abs(H).max()))

    def test_reduces_to_constant_stiffness_at_zero_payout(self):
        # 放线量为 0 时，EA/rest 的变刚度线与常刚度线完全相同（梯度中放线项除外）
        rng = np.random.default_rng(2)
        q = state(rng)
        q[-1] = 0.0
        rest, k = 2.0, 150.0
        g1, H1, U1, t1 = cable(q, self.ids, rest, k)
        g2, H2, U2, t2 = cable(q, self.ids, rest, 0.0, k * rest)
        self.assertAlmostEqual(U1, U2, places=12)
        self.assertAlmostEqual(t1, t2, places=10)
        np.testing.assert_allclose(g1[:-1], g2[:-1], rtol=1e-12, atol=1e-12)

    def test_softens_with_payout(self):
        # 张力 = EA × 伸长量 / 自由线长（rest + s）：放线越多，同样伸长对应的张力越小
        q = state(np.random.default_rng(3))
        rest, EA = 2.0, 400.0
        length = cable(np.r_[q[:-1], 0.0], self.ids, 0.0, 1.0)[3]
        for s in (0.0, 0.3, 0.6):
            q[-1] = s
            e = length - rest - s
            self.assertGreater(e, 0)
            self.assertAlmostEqual(cable(q, self.ids, rest, 0.0, EA)[3], EA * e / (rest + s), places=10)

    def test_slack_line_has_no_force(self):
        q = state(np.random.default_rng(4))
        q[-1] = 10.0
        g, H, U, ten = cable(q, self.ids, 2.0, 0.0, 400.0)
        self.assertEqual((U, ten), (0.0, 0.0))
        self.assertFalse(g.any() or H.any())


class LureCast(unittest.TestCase):
    def test_energy_balance_and_softer_line_late_in_cast(self):
        # 路亚算例：变刚度线仍要满足能量收支；放线后同等条件下张力不应更大
        args = list(example("lure", 16))
        rest, k = args[3], args[4]
        const, _ = simulate(*args, dt=0.0005, end=0.4)
        var, _ = simulate(*args, dt=0.0005, end=0.4, line_EA=k * rest)
        work = max(abs(var[:, 9]).max(), 1e-9)
        self.assertLess(abs(var[:, -1]).max() / work, 1e-3)
        before = var[:, 0] < 0.18
        np.testing.assert_allclose(var[before, 6], const[before, 6], rtol=1e-6, atol=1e-9)
        self.assertGreater(var[-1, 7], 0.1)



class FineMesh(unittest.TestCase):
    def test_fine_mesh_static_start_converges(self):
        # 回归：台钓模板网格加密到 25 mm 时，旧的绝对容差 1e-7 低于舍入误差，第 0 步就报不收敛
        import copy
        import json
        from pathlib import Path

        from openrod.design import cast

        job = json.loads((Path(__file__).resolve().parents[1] / "examples/design/fixed.json").read_text())
        case = copy.deepcopy(job["case"])
        case["mesh_mm"] = 25
        case["motion"]["end_s"] = 2 * case["motion"]["dt_s"]
        rows = cast(case)[0]
        self.assertEqual(len(rows), 3)


if __name__ == "__main__":
    unittest.main()
