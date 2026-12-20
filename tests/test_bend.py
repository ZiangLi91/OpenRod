import unittest
import numpy as np
from openrod.design import tip_bend


class BendTests(unittest.TestCase):
    rows = [dict(start_mm=0, end_mm=1000, EI_Nm2=1)]

    def test_linear_limit(self):
        xy = tip_bend(self.rows, 1e-4)
        x = np.linspace(0, 1, len(xy))
        np.testing.assert_allclose(xy[:, 1], .1*x*x*(3-x)/6, atol=3e-7)

    def test_large_rotation(self):
        for force in (0, 1, 10, 50):
            xy = tip_bend(self.rows, force)
            links = np.diff(xy, axis=0)
            np.testing.assert_allclose(np.linalg.norm(links, axis=1), 2.5)
            angles = np.arctan2(links[:, 1], links[:, 0])
            moment = np.diff(angles, prepend=0)/.0025
            moment[0] *= 2
            np.testing.assert_allclose(moment, force*(xy[-1,0]-xy[:-1,0])/1000, atol=1e-8)

    def test_gravity(self):
        np.testing.assert_allclose(tip_bend(self.rows, 0, [5, .1]),
                                   tip_bend(self.rows, .981))
        # Small uniform load w, cantilever tip deflection w L^4 / (8 EI).
        rows = [dict(start_mm=10*i, end_mm=10*i+10, EI_Nm2=1) for i in range(100)]
        mass = np.full(101, 1e-4 / (100*9.81))
        mass[[0, -1]] *= .5
        self.assertAlmostEqual(tip_bend(rows, 0, mass)[-1, 1], .0125, delta=1e-6)
