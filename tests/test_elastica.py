"""Large-deflection cantilever under a tip dead load against an independent elastica solution.

Literature check (Bisshopp & Drucker 1945; Mattiasson 1981): for P L^2 / EI = 1 the tip
deflects 0.3017 L downward and moves 0.0564 L toward the root.
"""

import math
import unittest

import numpy as np

from openrod.design import tip_bend
from openrod.mechanics import Beam


def elastica(alpha, n=800):
    """Shooting + RK4 on theta'' = -alpha cos(theta), theta(0) = 0, theta'(1) = 0 (unit length).

    Returns (horizontal shortening, downward deflection) of the tip, both / L.
    """
    def run(c):
        h = 1.0 / n
        y = np.array([0.0, c, 0.0, 0.0])  # theta, theta', x, z(down)

        def f(y):
            return np.array([y[1], -alpha * math.cos(y[0]), math.cos(y[0]), math.sin(y[0])])

        for _ in range(n):
            k1 = f(y)
            k2 = f(y + h * k1 / 2)
            k3 = f(y + h * k2 / 2)
            k4 = f(y + h * k3)
            y = y + h * (k1 + 2 * k2 + 2 * k3 + k4) / 6
        return y

    lo, hi = 0.0, alpha  # theta'(0) lies in (0, alpha]
    for _ in range(45):
        mid = (lo + hi) / 2
        if run(mid)[1] > 0:
            hi = mid
        else:
            lo = mid
    y = run((lo + hi) / 2)
    return 1 - y[2], y[3]


def beam_static(alpha, n=64):
    # 几何精确梁（轴向、剪切刚度取得很大，接近不可伸长欧拉梁），竿根固支，竿尖向下恒力
    L, EI = 1.0, 1.0
    b = Beam(np.full(n, L / n), 1e6, 1e6, EI, 1.0, 1e-6)
    q = np.zeros(b.N)
    q[::3] = np.linspace(0, L, n + 1)
    load = np.zeros(b.N)
    for step in range(1, 11):  # 分级加载，沿主平衡路径
        load[-2] = -alpha * EI / L**2 * step / 10
        for _ in range(50):
            F, K, _, _ = b.response(q)
            R = (F - load)[3:]
            if abs(R).max() < 1e-6:  # 舍入下限约 1e-8（轴向刚度很大）
                break
            q[3:] -= np.linalg.solve(K[3:, 3:], R)
        else:
            raise AssertionError("no convergence")
    return L - q[-3], -q[-2]


class Elastica(unittest.TestCase):
    def test_reference_solution_matches_literature(self):
        u, v = elastica(1.0)
        self.assertAlmostEqual(v, 0.3017, delta=2e-4)
        self.assertAlmostEqual(u, 0.0564, delta=2e-4)

    def test_tip_bend_matches_elastica(self):
        # tip_bend：不可伸长、不计剪切的离散悬臂，输出单位 mm、y 向下为正
        L_mm, EI = 1000.0, 2.0
        rows = [dict(start_mm=a, end_mm=a + 50.0, EI_Nm2=EI) for a in np.arange(0, L_mm, 50.0)]
        for alpha in (0.5, 1.0, 2.0, 5.0):
            with self.subTest(alpha=alpha):
                xy = tip_bend(rows, alpha * EI / (L_mm / 1000) ** 2)
                u, v = elastica(alpha)
                self.assertAlmostEqual(1 - xy[-1, 0] / L_mm, u, delta=2e-4)
                self.assertAlmostEqual(xy[-1, 1] / L_mm, v, delta=2e-4)

    def test_dynamic_beam_element_static_limit_matches_elastica(self):
        # 抛投求解器用的梁单元，在静力极限下也要和精确弹性线一致
        for alpha in (1.0, 5.0):
            with self.subTest(alpha=alpha):
                u, v = beam_static(alpha)
                ue, ve = elastica(alpha)
                self.assertAlmostEqual(u, ue, delta=5e-4)
                self.assertAlmostEqual(v, ve, delta=5e-4)


if __name__ == "__main__":
    unittest.main()
