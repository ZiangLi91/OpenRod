"""Optional Kelvin-Voigt rod damping on objective strain rates."""

import copy
import json
import unittest
from pathlib import Path

import numpy as np

from openrod.design import cast
from openrod.mechanics import Beam, basis, example, simulate

ROOT = Path(__file__).resolve().parents[1]


def beam(n=8):
    h = np.full(n, 0.25)
    return Beam(h, 2e6, 8e5, 50.0, 0.1, 1e-6)


def bent(n=8):
    # 一段弯曲的构形：节点沿圆弧
    th = np.linspace(0.3, 1.2, n + 1)
    mid = basis((th[1:] + th[:-1]) / 2)[0]
    xy = np.vstack([[0, 0], np.cumsum(0.25 * mid, 0)])
    return np.column_stack([xy, th]).ravel()


class Viscous(unittest.TestCase):
    def test_rigid_motion_has_no_damping_force(self):
        # 刚体平移和绕任意点的刚体转动：应变率为 0，阻尼力和耗散都为 0
        b, q = beam(), bent()
        xy = q.reshape(-1, 3)[:, :2]
        for v in (np.tile([0.3, -0.7, 0.0], 9),
                  np.column_stack([-(xy[:, 1] - 0.2), xy[:, 0] - 0.1, np.ones(9)]).ravel()):
            F, C, power = b.viscous(q, v, 0.01)
            self.assertLess(abs(F).max(), 1e-9)
            self.assertLess(abs(power), 1e-12)

    def test_damping_matrix_is_velocity_tangent_and_dissipative(self):
        b, q = beam(), bent()
        rng = np.random.default_rng(0)
        v = rng.standard_normal(len(q))
        F, C, power = b.viscous(q, v, 0.004)
        np.testing.assert_allclose(F, C @ v, rtol=1e-12, atol=1e-12)
        self.assertAlmostEqual(power, v @ C @ v, places=9)
        self.assertGreater(power, 0)
        np.testing.assert_allclose(C, C.T, atol=1e-12 * abs(C).max())

    def test_straight_beam_C_equals_tau_K(self):
        # 无预应力直梁：C = tau·K，于是每个模态的阻尼比 ζ = tau·ω/2
        b = beam()
        q = np.zeros(b.N)
        q[::3] = np.r_[0, b.h.cumsum()]
        tau = 0.003
        K = b.response(q)[1]
        C = b.viscous(q, np.zeros(b.N), tau)[1]
        np.testing.assert_allclose(C, tau * K, rtol=1e-12, atol=1e-9 * abs(K).max())


class Cast(unittest.TestCase):
    def test_energy_balance_with_damping(self):
        args = example("lure", 16)
        rows, _ = simulate(*args, dt=0.0005, end=0.4, rod_damping_s=5e-4)
        plain, _ = simulate(*args, dt=0.0005, end=0.4)
        self.assertLess(abs(rows[:, -1]).max() / abs(rows[:, 9]).max(), 2e-4)
        # 材料阻尼多耗散了能量
        self.assertGreater(rows[-1, 10], plain[-1, 10] + 1e-4)

    def test_design_damping_ratio(self):
        job = json.loads((ROOT / "examples/design/lure.json").read_text())
        case = copy.deepcopy(job["case"])
        case["motion"]["end_s"] = 0.3
        plain = cast(case)[0]
        case["motion"]["rod_damping_ratio"] = 0.01
        damped = cast(case)[0]
        self.assertGreater(damped[-1, 10], plain[-1, 10])
        self.assertLess(abs(damped[:, -1]).max() / abs(damped[:, 9]).max(), 1e-3)
        # τ = 2ζ₁/ω₁，ω₁ 取竿底固支一阶频率
        from unittest import mock

        import openrod.design as design
        case["motion"]["rod_damping_ratio"] = 0.02
        with mock.patch.object(design, "simulate", wraps=design.simulate) as spy:
            cast(case)
        f1 = design.evaluate(case)[0]["frequency_hz"]
        self.assertAlmostEqual(spy.call_args.kwargs["rod_damping_s"], 2 * 0.02 / (2 * np.pi * f1), places=15)
        for bad in (-0.1, 1.0, True):
            case["motion"]["rod_damping_ratio"] = bad
            with self.assertRaises(ValueError):
                cast(case)


if __name__ == "__main__":
    unittest.main()
