"""Assembly checks with hand-computed values. Drafted by DeepSeek, reviewed."""

import math
import unittest

import numpy as np

from openrod.assembly import sleeve, seat_span, add_mass, reinforcements


class TestSleeve(unittest.TestCase):
    def test_sleeve_exact_values(self):
        # 手算精确期望值
        finish = dict(hoodBore=18.2, boreTol=0.05, shaftOD=18.0, shaftTol=0.05,
                      hoodDiameter=22, hoodLength=30)
        r = sleeve(finish)
        self.assertAlmostEqual(r["min_wall_mm"], (22 - 18.2 - 0.05) / 2, delta=1e-12)
        self.assertAlmostEqual(r["min_gap_mm"], 18.2 - 18.0 - 0.05 - 0.05, delta=1e-12)
        self.assertAlmostEqual(r["max_gap_mm"], 18.2 - 18.0 + 0.05 + 0.05, delta=1e-12)
        expected_vol = math.pi * (22**2 - 18.2**2) * 30 / 4000
        self.assertLess(abs(r["volume_cm3"] - expected_vol) / expected_vol, 1e-12)

    def test_sleeve_nonpositive_gap_raises(self):
        # 间隙不为正 -> ValueError
        finish = dict(hoodBore=18.2, boreTol=0.05, shaftOD=18.2, shaftTol=0.05,
                      hoodDiameter=22, hoodLength=30)
        with self.assertRaises(ValueError):
            sleeve(finish)

    def test_sleeve_nonpositive_wall_raises(self):
        # 壁厚不为正 -> ValueError
        finish = dict(hoodBore=18.2, boreTol=0.05, shaftOD=18.0, shaftTol=0.05,
                      hoodDiameter=18.2, hoodLength=30)
        with self.assertRaises(ValueError):
            sleeve(finish)


class TestSeatSpan(unittest.TestCase):
    def test_seat_span_basic(self):
        # 中心 300，长度 120 -> (240, 360)
        spec = {"seat_length_mm": 120, "seat_od_mm": 25, "bore_mm": 15}
        self.assertEqual(seat_span(spec, 300, 2000), (240, 360))

    def test_seat_span_default_length(self):
        # 缺省 seat_length_mm 用 100 -> (250, 350)
        spec = {"seat_od_mm": 25, "bore_mm": 15}
        self.assertEqual(seat_span(spec, 300, 2000), (250, 350))

    def test_seat_span_od_not_greater_than_bore_raises(self):
        # 外径不大于孔径 -> ValueError
        spec = {"seat_length_mm": 120, "seat_od_mm": 15, "bore_mm": 15}
        with self.assertRaises(ValueError):
            seat_span(spec, 300, 2000)

    def test_seat_span_out_of_rod_raises(self):
        # 超出竿体 -> ValueError
        spec = {"seat_length_mm": 120, "seat_od_mm": 25, "bore_mm": 15}
        with self.assertRaises(ValueError):
            seat_span(spec, 50, 2000)

    def test_seat_span_nonpositive_length_raises(self):
        # 长度为 0 或负 -> ValueError
        spec = {"seat_length_mm": 0, "seat_od_mm": 25, "bore_mm": 15}
        with self.assertRaises(ValueError):
            seat_span(spec, 300, 2000)
        spec = {"seat_length_mm": -10, "seat_od_mm": 25, "bore_mm": 15}
        with self.assertRaises(ValueError):
            seat_span(spec, 300, 2000)


class TestAddMass(unittest.TestCase):
    def _make_matrix(self):
        return np.zeros((12, 12))

    def test_add_mass_total_and_moment(self):
        # 总质量 20 g = 0.020 kg，重心在 150 mm = 0.15 m
        x = [0, 100, 200, 300]
        m = self._make_matrix()
        rows = [dict(start_mm=50, end_mm=250, length_mm=200, extra_mass_g=20)]
        add_mass(m, x, rows)

        # x 方向自由度下标 0,3,6,9 子矩阵元素之和 = 0.020 kg
        x_ids = [0, 3, 6, 9]
        self.assertAlmostEqual(m[np.ix_(x_ids, x_ids)].sum(), 0.020, delta=1e-12)
        # y 方向自由度下标 1,4,7,10 子矩阵元素之和 = 0.020 kg
        y_ids = [1, 4, 7, 10]
        self.assertAlmostEqual(m[np.ix_(y_ids, y_ids)].sum(), 0.020, delta=1e-12)
        # θ 自由度下标 2,5,8,11 全为 0
        t_ids = [2, 5, 8, 11]
        self.assertTrue(np.allclose(m[np.ix_(t_ids, t_ids)], 0.0))
        # 矩阵对称
        self.assertTrue(np.allclose(m, m.T))

        # 一阶矩：x(m) · x 子矩阵 · 全 1 = 0.020 * 0.15
        xm = np.array([0.0, 0.1, 0.2, 0.3])
        sub = m[np.ix_(x_ids, x_ids)]
        moment = xm @ sub @ np.ones(4)
        self.assertAlmostEqual(moment, 0.020 * 0.15, delta=1e-12)
        # 二阶矩：均匀分布在 50–250 mm 的 20 g，∫x²dm = m(a²+ab+b²)/3（检出「集中到中点」这类错误）
        # 线性形函数插值 x 本身是精确的，两点 Gauss 积分对二次式精确，所以应严格相等
        second = xm @ sub @ xm
        self.assertAlmostEqual(second, 0.020 * (0.05**2 + 0.05 * 0.25 + 0.25**2) / 3, delta=1e-15)

    def test_add_mass_zero_mass_no_change(self):
        # extra_mass_g=0 时矩阵不变
        x = [0, 100, 200, 300]
        m = self._make_matrix()
        rows = [dict(start_mm=50, end_mm=250, length_mm=200, extra_mass_g=0)]
        add_mass(m, x, rows)
        self.assertTrue(np.allclose(m, 0.0))


class TestReinforcements(unittest.TestCase):
    def _case(self, spec):
        return {
            "design": {
                "length_mm": 1000,
                "parts": [{"id": "g", "positions_mm": [500]}],
            },
            "catalog": {"parts": {"g": spec}},
        }

    def test_reinforcements_basic(self):
        # 500-10=490, 500+20=520
        spec = {"toward_butt_mm": 10, "toward_tip_mm": 20,
                "extra_EI_Nm2": 3.5, "EI_basis": "test"}
        self.assertEqual(reinforcements(self._case(spec)), [(490, 520, 3.5)])

    def test_reinforcements_zero_extra_returns_empty(self):
        # extra_EI_Nm2 为 0 -> 空列表
        spec = {"toward_butt_mm": 10, "toward_tip_mm": 20,
                "extra_EI_Nm2": 0, "EI_basis": "test"}
        self.assertEqual(reinforcements(self._case(spec)), [])

    def test_reinforcements_missing_basis_raises(self):
        # 缺 EI_basis -> ValueError
        spec = {"toward_butt_mm": 10, "toward_tip_mm": 20, "extra_EI_Nm2": 3.5}
        with self.assertRaises(ValueError):
            reinforcements(self._case(spec))

    def test_reinforcements_out_of_rod_raises(self):
        # 区间超出竿身 -> ValueError
        case = {
            "design": {
                "length_mm": 1000,
                "parts": [{"id": "g", "positions_mm": [995]}],
            },
            "catalog": {"parts": {"g": {
                "toward_butt_mm": 10, "toward_tip_mm": 20,
                "extra_EI_Nm2": 3.5, "EI_basis": "test"}}},
        }
        with self.assertRaises(ValueError):
            reinforcements(case)


if __name__ == "__main__":
    unittest.main()
