"""Raised-butt bends, fibre strain, break estimates and the action measure."""

import math
import unittest

import numpy as np

from openrod.design import bend_state, tip_bend
from openrod.inverse import action_of
from openrod import strength

UNIFORM = [dict(start_mm=i * 10.0, end_mm=i * 10.0 + 10, EI_Nm2=1.0, od_mm=5.0) for i in range(100)]


class RaisedButt(unittest.TestCase):
    def test_zero_angle_unchanged(self):
        np.testing.assert_array_equal(tip_bend(UNIFORM, 0.5), tip_bend(UNIFORM, 0.5, angle_deg=0))

    def test_unloaded_rod_follows_the_butt(self):
        for a in (0, 30, 60, 90):
            tip = tip_bend(UNIFORM, 0.0, angle_deg=a)[-1]
            t = math.radians(a)
            np.testing.assert_allclose(tip, [1000 * math.cos(t), -1000 * math.sin(t)], atol=1e-3)

    def test_vertical_rod_buckles_above_euler_load(self):
        # Fixed-free column: P_cr = pi^2 EI / (4 L^2) = 2.467 N for EI = 1, L = 1 m.
        below = tip_bend(UNIFORM, 2.3, angle_deg=90)[-1]
        above = tip_bend(UNIFORM, 2.7, angle_deg=90)[-1]
        self.assertLess(abs(below[0]), 1)
        self.assertGreater(above[0], 100)

    def test_small_load_strain_matches_beam_theory(self):
        # Horizontal cantilever, tip load F: M(s) = F (L - s), strain = M r / EI.
        F = 1e-3
        st = bend_state(UNIFORM, F)
        expect = F * (1 - st["station_mm"] / 1000) * 0.0025 / 1.0
        np.testing.assert_allclose(st["strain"][1:], expect[1:], rtol=2e-2, atol=1e-9)

    def test_strain_at_stiffness_jump_uses_soft_side(self):
        rows = [dict(r, EI_Nm2=10.0 if r["start_mm"] < 500 else 1.0) for r in UNIFORM]
        st = bend_state(rows, 1e-3)
        i = int(np.searchsorted(st["station_mm"], 500))
        self.assertAlmostEqual(st["strain"][i], 1e-3 * 0.5 * 0.0025 / 1.0, delta=1e-9)

    def test_rejects_zero_stiffness(self):
        with self.assertRaises(ValueError):
            tip_bend([dict(UNIFORM[0], EI_Nm2=0.0)], 1)

    def test_rejects_bad_angle(self):
        for a in (-1, 91, float("nan")):
            with self.assertRaises(ValueError):
                tip_bend(UNIFORM, 1, angle_deg=a)


class Breaking(unittest.TestCase):
    def test_break_load_hits_limit(self):
        g = strength.break_load(UNIFORM, 0, limit=0.005)
        self.assertIsNotNone(g)
        st = strength.state(UNIFORM, g, 0, limit=0.005)
        self.assertAlmostEqual(st["ratio"], 1, delta=0.01)
        self.assertLess(strength.state(UNIFORM, g * 0.98, 0, limit=0.005)["ratio"], 1)

    def test_no_break_below_cap(self):
        self.assertIsNone(strength.break_load(UNIFORM, 0, limit=0.09, cap_g=10))

    def test_break_angle(self):
        a = strength.break_angle(UNIFORM, 200, limit=0.0045)
        self.assertIsNotNone(a)
        self.assertAlmostEqual(strength.state(UNIFORM, 200, a, limit=0.0045)["ratio"], 1, delta=1e-3)
        self.assertLess(strength.state(UNIFORM, 200, a - 0.5, limit=0.0045)["ratio"], 1)
        self.assertIsNone(strength.break_angle(UNIFORM, 1, limit=0.05))

    def test_narrow_peak_between_samples(self):
        # Peak strain near 35.6 deg sits between the 2-degree samples and only
        # just exceeds this limit.
        a = strength.break_angle(UNIFORM, 200, limit=0.00471015)
        self.assertIsNotNone(a)
        self.assertGreaterEqual(strength.state(UNIFORM, 200, a, limit=0.00471015)["ratio"], 1)

    def test_already_broken_under_own_weight(self):
        masses = np.zeros(101)
        masses[-1] = 1.0
        self.assertEqual(strength.break_load(UNIFORM, 0, masses, limit=0.005), 0.0)


class Action(unittest.TestCase):
    def test_uniform_cantilever(self):
        # Rotation builds up as L s - s^2 / 2; half of it at s = L (1 - 1/sqrt 2).
        self.assertAlmostEqual(action_of(tip_bend(UNIFORM, 1e-3)), 1 / math.sqrt(2), delta=2e-3)

    def test_soft_tip_is_faster(self):
        soft = [dict(r, EI_Nm2=0.05 if r["start_mm"] >= 700 else 1.0) for r in UNIFORM]
        self.assertLess(action_of(tip_bend(soft, 1e-3)), action_of(tip_bend(UNIFORM, 1e-3)) - 0.2)

    def test_straight_rod_has_no_action(self):
        with self.assertRaises(ValueError):
            action_of(tip_bend(UNIFORM, 0.0))


if __name__ == "__main__":
    unittest.main()
