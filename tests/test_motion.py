import unittest
import numpy as np
from openrod.motion import pose_driver


class MotionTest(unittest.TestCase):
    def driver(self, keys):
        return pose_driver(dict(poses=keys, dt_s=.001, end_s=1))

    def test_default_stroke(self):
        driver = self.driver([[0,0,0,0],[.5,0,0,60]])
        for time in np.linspace(0, .75, 31):
            u = min(1, time/.5)
            expected = np.array([u**3*(10-15*u+6*u*u), 60*u*u*(1-u)**2,
                                 240*u*(1-u)*(1-2*u)])*(-np.pi/3)
            expected[0] += np.pi/2
            np.testing.assert_allclose(driver(time)[:,2], expected, atol=1e-10)

    def test_pose_and_derivatives(self):
        driver = self.driver([[0,0,0,0],[.12,40,30,-8],[.31,125,-60,40]])
        np.testing.assert_allclose(driver(.12)[0], [.04,.03,np.deg2rad(98)])
        for t in (.04,.12,.2,.3):
            h = 1e-7
            difference = (driver(t+h)-driver(t-h))/(2*h)
            np.testing.assert_allclose(difference[:2],driver(t)[1:],atol=.001)
        np.testing.assert_allclose(driver(.7)[1:],0)
        np.testing.assert_allclose(driver(0)[1:],0)

    def test_invalid(self):
        for keys in ([[0,0,0,0]], [[0,0,0,0],[0,1,2,3]],
                     [[0,0,0,0],[.1,"",1,2]], [[0,0,0,1],[1,0,0,0]]):
            with self.assertRaises(ValueError):
                self.driver(keys)
