"""Analytic checks for laminate.py. Drafted by DeepSeek, tolerances reviewed."""

import math
import unittest

import numpy as np

from openrod.laminate import transformed, abd, section


class TestLaminate(unittest.TestCase):
    def test_isotropic_transformed_angle_invariance(self):
        # 各向同性材料：任意铺层角下刚度矩阵不变，且等于平面应力解析矩阵
        E, nu = 70e9, 0.3
        G = E / (2 * (1 + nu))
        Q0 = transformed(E, E, G, nu, 0.0)
        expected = E / (1 - nu**2) * np.array(
            [[1, nu, 0], [nu, 1, 0], [0, 0, (1 - nu) / 2]]
        )
        for angle in (0, 30, 45, 90):
            Q = transformed(E, E, G, nu, angle)
            np.testing.assert_allclose(Q, Q0, rtol=1e-12, atol=1e-12 * E)
            np.testing.assert_allclose(Q, expected, rtol=1e-12, atol=1e-12 * E)

    def test_orthotropic_90_swaps_directions(self):
        # 正交各向异性：90 度铺层交换 1、2 方向
        E1, E2, G12, nu12 = 140e9, 10e9, 5e9, 0.3
        Q0 = transformed(E1, E2, G12, nu12, 0.0)
        Q90 = transformed(E1, E2, G12, nu12, 90.0)
        swap = np.array([[0, 1, 0], [1, 0, 0], [0, 0, 1]])
        np.testing.assert_allclose(Q90, swap @ Q0 @ swap, rtol=1e-12, atol=1e-3)

    def test_orthotropic_period_180(self):
        # 铺层角加 180 度刚度矩阵不变
        E1, E2, G12, nu12 = 140e9, 10e9, 5e9, 0.3
        for angle in (0, 15, 30, 45, 60, 90):
            Qa = transformed(E1, E2, G12, nu12, angle)
            Qb = transformed(E1, E2, G12, nu12, angle + 180)
            np.testing.assert_allclose(Qa, Qb, rtol=1e-12, atol=1e-3)

    def test_orthotropic_negative_angle_sign_flip(self):
        # 负角度：Q16、Q26 变号，其余项不变
        E1, E2, G12, nu12 = 140e9, 10e9, 5e9, 0.3
        for angle in (15, 30, 45, 60):
            Qp = transformed(E1, E2, G12, nu12, angle)
            Qn = transformed(E1, E2, G12, nu12, -angle)
            np.testing.assert_allclose(Qn[0, 0], Qp[0, 0], rtol=1e-12)
            np.testing.assert_allclose(Qn[1, 1], Qp[1, 1], rtol=1e-12)
            np.testing.assert_allclose(Qn[0, 1], Qp[0, 1], rtol=1e-12)
            np.testing.assert_allclose(Qn[2, 2], Qp[2, 2], rtol=1e-12)
            np.testing.assert_allclose(Qn[0, 2], -Qp[0, 2], rtol=1e-12, atol=1e-3)
            np.testing.assert_allclose(Qn[1, 2], -Qp[1, 2], rtol=1e-12, atol=1e-3)

    def test_abd_symmetric_laminate_B_zero(self):
        # 对称铺层 [0,90,90,0]：B 矩阵为零（无拉弯耦合）
        E1, E2, G12, nu12 = 140e9, 10e9, 5e9, 0.3
        Q0 = transformed(E1, E2, G12, nu12, 0.0)
        Q90 = transformed(E1, E2, G12, nu12, 90.0)
        t = 0.001
        A, B, D = abd([t, t, t, t], [Q0, Q90, Q90, Q0])
        scale = np.max(np.abs(A))
        self.assertLess(np.max(np.abs(B)), 1e-9 * scale)

    def test_abd_single_ply(self):
        # 单层：A = Q*t，D = Q*t^3/12
        E1, E2, G12, nu12 = 140e9, 10e9, 5e9, 0.3
        Q = transformed(E1, E2, G12, nu12, 30.0)
        t = 0.002
        A, B, D = abd([t], [Q])
        np.testing.assert_allclose(A, Q * t, rtol=1e-12)
        np.testing.assert_allclose(B, np.zeros((3, 3)), atol=1e-6)
        np.testing.assert_allclose(D, Q * t**3 / 12, rtol=1e-12)

    def test_section_single_isotropic_tube(self):
        # 单层各向同性圆管：EA、EI、GA、GJ、mu、od 与解析公式一致
        E, nu, rho = 70e9, 0.3, 2700.0
        G = E / (2 * (1 + nu))
        r, t = 0.05, 0.002
        sf = 0.5
        Q = transformed(E, E, G, nu, 0.0)
        res = section(r, [(t, Q, rho, 0.0)], sf)
        area = math.pi * ((r + t) ** 2 - r**2)
        inertia = math.pi / 4 * ((r + t) ** 4 - r**4)
        self.assertAlmostEqual(res["EA_N"], E * area, delta=1e-10 * E * area)
        self.assertAlmostEqual(res["EI_Nm2"], E * inertia, delta=1e-10 * E * inertia)
        self.assertAlmostEqual(res["GA_N"], sf * G * area, delta=1e-10 * sf * G * area)
        self.assertAlmostEqual(res["GJ_Nm2"], 2 * G * inertia, delta=1e-10 * 2 * G * inertia)
        self.assertAlmostEqual(res["mu_kg_m"], rho * area, delta=1e-10 * rho * area)
        self.assertAlmostEqual(res["od_mm"], 2000 * (r + t), delta=1e-10 * 2000 * (r + t))

    def test_section_two_layers_equals_single(self):
        # 两层同材料（各 t/2）等效于单层厚 t
        E, nu, rho = 70e9, 0.3, 2700.0
        G = E / (2 * (1 + nu))
        r, t = 0.05, 0.004
        sf = 0.5
        Q = transformed(E, E, G, nu, 0.0)
        single = section(r, [(t, Q, rho, 0.0)], sf)
        double = section(r, [(t / 2, Q, rho, 0.0), (t / 2, Q, rho, 0.0)], sf)
        for key in ("EA_N", "GA_N", "EI_Nm2", "GJ_Nm2", "mu_kg_m", "od_mm"):
            self.assertAlmostEqual(
                double[key], single[key], delta=1e-10 * abs(single[key])
            )

    def test_section_lap_adds_mass_only(self):
        # lap>0：EA、EI 不变，mu 增加 rho*lap*t
        E, nu, rho = 70e9, 0.3, 2700.0
        G = E / (2 * (1 + nu))
        r, t, lap = 0.05, 0.002, 0.001
        sf = 0.5
        Q = transformed(E, E, G, nu, 0.0)
        base = section(r, [(t, Q, rho, 0.0)], sf)
        lapped = section(r, [(t, Q, rho, lap)], sf)
        self.assertAlmostEqual(lapped["EA_N"], base["EA_N"], delta=1e-10 * base["EA_N"])
        self.assertAlmostEqual(lapped["EI_Nm2"], base["EI_Nm2"], delta=1e-10 * base["EI_Nm2"])
        self.assertAlmostEqual(
            lapped["mu_kg_m"], base["mu_kg_m"] + rho * lap * t,
            delta=1e-10 * base["mu_kg_m"],
        )

    def test_invalid_inputs_raise(self):
        # 非法输入抛 ValueError
        with self.assertRaises(ValueError):
            transformed(0.0, 10e9, 5e9, 0.3, 0.0)
        with self.assertRaises(ValueError):
            transformed(-1e9, 10e9, 5e9, 0.3, 0.0)
        with self.assertRaises(ValueError):
            transformed(10e9, 10e9, 5e9, 1.0, 0.0)  # nu12^2*E2 >= E1
        E, nu, rho = 70e9, 0.3, 2700.0
        G = E / (2 * (1 + nu))
        Q = transformed(E, E, G, nu, 0.0)
        with self.assertRaises(ValueError):
            section(0.0, [(0.002, Q, rho, 0.0)], 0.5)
        with self.assertRaises(ValueError):
            section(-0.05, [(0.002, Q, rho, 0.0)], 0.5)
        with self.assertRaises(ValueError):
            section(0.05, [(0.002, Q, rho, 0.0)], 1.5)


if __name__ == "__main__":
    unittest.main()
