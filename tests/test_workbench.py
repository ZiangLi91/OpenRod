"""Verification of the browser workbench's solver integration."""

from copy import deepcopy
from importlib.util import module_from_spec, spec_from_file_location
from io import BytesIO
import json
from pathlib import Path
import unittest
from zipfile import ZipFile

spec = spec_from_file_location(
    "workbench", Path(__file__).resolve().parents[1] / "examples/design/workbench.py"
)
workbench = module_from_spec(spec)
spec.loader.exec_module(workbench)

from openrod.design import evaluate


class WorkbenchTest(unittest.TestCase):
    def setUp(self):
        self.case = deepcopy(workbench.preset("lure")["case"])

    def test_replay_matches_integrator(self):
        import numpy as np
        from openrod.design import cast
        for mode in ("lure", "fixed"):
            case = workbench.preset(mode)["case"]
            result = workbench.cast_result(case)
            trace = np.array(result["trace"])
            rods = np.array(result["rods"])
            full, states = cast(case)
            ids = np.searchsorted(full[:,0], trace[:,0])
            self.assertEqual((ids[0], ids[-1]), (0, len(full)-1))
            np.testing.assert_array_equal(trace, full[ids,:9])
            drive = np.array(result["drive"])
            np.testing.assert_array_equal(ids, result["frame_steps"])
            np.testing.assert_array_equal(drive[:,0], full[:,0])
            np.testing.assert_array_equal(drive[:,5], full[:,9])
            expected_weight = (evaluate(case)[0]["mass_g"]+case["motion"]["payload_g"])*.00981
            np.testing.assert_allclose(drive[0,1:4], [0,expected_weight,0], atol=2e-6)
            powers = (drive[:,1:4]*drive[:,6:9]).sum(axis=1)
            np.testing.assert_allclose(powers,drive[:,4],atol=1e-10)
            work = np.cumsum((powers[1:]+powers[:-1])*.5*np.diff(drive[:,0]))
            np.testing.assert_allclose(work,drive[1:,5],atol=1e-10)
            for j, series in enumerate((np.hypot(drive[:,1],drive[:,2]),
                                        abs(drive[:,3]),abs(drive[:,4]))):
                self.assertEqual(ids[result["drive_peaks"][j]], series.argmax())
            np.testing.assert_array_equal(rods[:,-1,:], trace[:,1:3])
            np.testing.assert_array_equal(rods, states[ids,:-3].reshape(len(ids),-1,3)[:,:,:2])
            for column in (5,6,8):
                self.assertEqual(trace[:,column].max(), full[:,column].max())
            if mode=="fixed":
                self.assertEqual(result["path"], [rods.shape[1]-1])
            else:
                stations = sorted(x for g in case["design"]["parts"]
                    if case["catalog"]["parts"][g["id"]]["kind"] in ("guide","tip")
                    for x in g["positions_mm"])
                np.testing.assert_array_equal(workbench.build(case)[0][result["path"]], [0]+stations)

    def test_custom_catalog_bom_round_trip(self):
        import csv
        from io import StringIO
        for supplier, sku, brand, model, source in [
            ("测试供应商,甲", "SKU-测试-001", "虚构品牌，甲", "型号,A", "虚拟资料编号-001"),
            ('测试供应商"乙"', 'SKU-"测试"-002', '虚构品牌"乙"', '型号"B"', "虚拟资料编号-002"),
            ("测试供应商（丙） ", "SKU-测试（003） ", "虚构品牌（丙） ", "型号（C） ", "虚拟资料编号（003） "),
        ]:
            catalog = self.case["catalog"]
            catalog["materials"]["cloth1"] = dict(catalog["materials"]["ud150"],
                supplier=supplier, sku=sku, source=source)
            seat = catalog["parts"]["part1"] = dict(catalog["parts"]["dps"],
                brand=brand, model=model, source=source)
            self.case["design"]["plies"][0]["material"] = "cloth1"
            self.case["design"]["parts"][0]["id"] = "part1"
            with ZipFile(BytesIO(workbench.draft_zip(workbench.validate(self.case)))) as z:
                text = z.read("bom.csv").decode("utf-8-sig")
                entries = [(r["supplier"], r["item"], r["source"])
                           for r in csv.DictReader(StringIO(text))]
                self.assertIn((supplier, sku, source), entries)
                self.assertIn((brand, model+" "+seat["size"], source), entries)

    def test_local_reinforcement(self):
        import numpy as np
        from openrod.design import build, tip_bend
        seat = self.case["catalog"]["parts"]["dps"]
        seat.update(toward_butt_mm=45, toward_tip_mm=55, extra_EI_Nm2=10)
        with self.assertRaisesRegex(ValueError, "依据"):
            workbench.validate(self.case)
        seat["EI_basis"] = "synthetic test"
        workbench.validate(self.case)
        x, beam, rows, _ = build(self.case)
        xb, bare, rb, _ = build(self.case, bare=True)
        np.testing.assert_array_equal(x, xb)
        self.assertIn(155, x)
        self.assertIn(255, x)
        expected = np.where((x[:-1]>=155) & (x[1:]<=255), 10, 0)
        np.testing.assert_allclose((beam.W[:,2]-bare.W[:,2])/beam.h, expected, atol=1e-10)
        self.assertLess(tip_bend(rows, 1)[-1,1], tip_bend(rb, 1)[-1,1])
        result = workbench.static(self.case)
        self.assertFalse([k for c in result["cuts"] for k in c if k.startswith("_")])
        self.assertLess(result["metrics"]["compliance_mm_N"], result["blank"]["compliance_mm_N"])
        guide = self.case["catalog"]["parts"]["kl16"]
        guide.update(toward_butt_mm=620, extra_EI_Nm2=2, EI_basis="synthetic")
        rows = build(self.case)[2]
        self.assertEqual(max(r["extra_EI_Nm2"] for r in rows), 12)
        guide["toward_butt_mm"] = 821
        with self.assertRaisesRegex(ValueError, "超出"):
            workbench.validate(self.case)

    def test_bare_blank_identical_grid(self):
        import numpy as np
        from openrod.design import build, tip_bend
        x, assembled, sections, parts = build(self.case)
        xb, bare, blank_sections, empty = build(self.case, bare=True)
        np.testing.assert_array_equal(x, xb)
        self.assertEqual(empty, [])
        result = workbench.static(self.case)
        self.assertAlmostEqual(result["metrics"]["mass_g"] - result["blank"]["mass_g"],
                               sum(p["mass_g"] for p in parts))
        np.testing.assert_array_equal(tip_bend(sections, 1), tip_bend(blank_sections, 1))
        def sag(beam):
            return tip_bend(sections, 0, beam.M[1::3,1::3].sum(axis=1))[-1,1]
        self.assertGreater(sag(assembled), sag(bare))

    def test_sleeve_tolerances_and_mass(self):
        import math
        import xml.etree.ElementTree as ET
        from openrod.assembly import accessories
        base = evaluate(self.case)[0]["mass_g"]
        f = self.case["finish"] = dict(grip="none", gripLength=0, hoodLength=30,
            hoodDiameter=22, hoodMode="density", hoodMass=100, hoodDensity=2.7,
            hoodBore=18.2, shaftOD=18, boreTol=.05, shaftTol=.05,
            paint="#112233", trim="#abcdef")
        row = accessories(workbench.validate(self.case))[0]
        self.assertAlmostEqual(row["min_wall_mm"], 1.875)
        self.assertAlmostEqual(row["min_gap_mm"], .1)
        self.assertAlmostEqual(row["max_gap_mm"], .3)
        mass = math.pi*(11**2-9.1**2)*30*.0027
        self.assertAlmostEqual(evaluate(self.case)[0]["mass_g"], base+mass)
        with ZipFile(BytesIO(workbench.draft_zip(self.case))) as z:
            svg = ET.fromstring(z.read("accessories.svg"))
            self.assertEqual([float(r.get("r")) for r in svg.findall(".//{*}circle")], [11, 9.1])
        f["hoodMode"] = "smooth"
        self.assertAlmostEqual(evaluate(self.case)[0]["mass_g"], base+100)
        f["shaftTol"] = .15
        with self.assertRaisesRegex(ValueError, "间隙"):
            evaluate(self.case)
        f["hoodBore"] = 21.95
        with self.assertRaisesRegex(ValueError, "壁厚"):
            evaluate(self.case)

    def test_seat_span_and_mass(self):
        from openrod.assembly import accessories
        spec = self.case["catalog"]["parts"]["dps"]
        old = evaluate(self.case)[0]
        spec.update(seat_length_mm=120, seat_od_mm=21)
        result = workbench.static(self.case)
        seat = result["parts"][0]
        self.assertEqual((seat["seat_start_mm"],seat["seat_end_mm"]),(140,260))
        self.assertGreater(seat["max_blank_od_mm"], seat["blank_od_mm"])
        self.assertLess(seat["min_radial_gap_mm"], seat["radial_gap_mm"])
        new = result["metrics"]
        self.assertAlmostEqual(old["cg_mm"],new["cg_mm"])
        self.assertAlmostEqual(new["swing_kg_m2"] - old["swing_kg_m2"],
                               spec["mass_g"]*(120**2-100**2)/12e9, places=12)
        self.case["finish"] = dict(hoodLength=30,hoodDiameter=23)
        self.assertEqual(accessories(self.case)[0]["start_mm"],260)
        spec["bore_mm"] = (seat["blank_od_mm"]+seat["max_blank_od_mm"])/2
        with self.assertRaisesRegex(ValueError, "bore"):
            evaluate(self.case)
        spec["seat_length_mm"] = 410
        with self.assertRaisesRegex(ValueError, "轮座超出"):
            evaluate(self.case)

    def test_installed_accessories(self):
        import xml.etree.ElementTree as ET
        base = evaluate(self.case)[0]
        self.case["finish"] = dict(grip="eva", gripLength=123, gripDiameter=25,
                                   gripMass=12, hoodLength=37, hoodDiameter=22,
                                   hoodMass=3, paint="#112233", trim="#abcdef")
        after = evaluate(workbench.validate(self.case))[0]
        self.assertAlmostEqual(after["mass_g"], base["mass_g"] + 15)
        self.assertAlmostEqual(after["mass_g"]*after["cg_mm"],
                               base["mass_g"]*base["cg_mm"] + 12*61.5 + 3*268.5)
        pivot = self.case["balance_pivot_mm"]
        inertia = sum(m*((center-pivot)**2 + length**2/12) for m, center, length
                      in [(12, 61.5, 123), (3, 268.5, 37)]) / 1e9
        self.assertAlmostEqual(after["swing_kg_m2"]-base["swing_kg_m2"], inertia, places=12)
        self.assertLess(after["frequency_hz"], base["frequency_hz"])
        with ZipFile(BytesIO(workbench.draft_zip(self.case))) as z:
            import csv
            hood = list(csv.DictReader(z.read("accessories.csv").decode().splitlines()))[1]
            self.assertEqual(hood["kind"], "hood")
            self.assertEqual([float(v) for k,v in hood.items() if k != "kind"], [250,287,37,22,3])
            svg = ET.fromstring(z.read("accessories.svg"))
            self.assertEqual([(r.get("width"), r.get("height")) for r in svg.findall(".//{*}rect")],
                             [("123","25"), ("37","22")])
        self.case["finish"]["gripLength"] = 180
        with self.assertRaisesRegex(ValueError, "重叠"):
            evaluate(self.case)

    def test_solver_values_match_direct_evaluation(self):
        for name in workbench.PRESETS:
            case = workbench.preset(name)["case"]
            with self.subTest(name=name):
                result = workbench.static(workbench.validate(case))
                self.assertEqual(result["metrics"], evaluate(case)[0])
                self.assertEqual(result["curve"][-1][0], case["design"]["length_mm"])

    def test_optional_line_guide_and_damping_fields(self):
        # 工作台的可选字段：留空（null）等于不用；填了以后能算，超范围被拒绝
        case = self.case
        m, parts = case["motion"], case["catalog"]["parts"]
        m.update(line_EA_N=None, rod_damping_ratio=None, guide_side=None, end_s=0.05)
        for spec in parts.values():
            spec["ring_height_mm"] = None
        plain = workbench.cast_result(workbench.validate(case))
        m.update(line_EA_N=260.0, rod_damping_ratio=0.01, guide_side="below")
        parts["kl16"]["ring_height_mm"] = 22
        parts["dps"]["reel_height_mm"] = 70
        tuned = workbench.cast_result(workbench.validate(case))
        self.assertNotEqual(plain["trace"], tuned["trace"])
        # 回放画的线点：无高度时就是节点；有高度时偏离节点恰好是设定的高度
        import numpy as np
        for result, gap in ((plain, 0.0), (tuned, 0.022)):
            rods, pts = np.array(result["rods"]), np.array(result["line_points"])
            k = 1  # 第一个导环（kl16）
            dist = np.linalg.norm(pts[:, k] - rods[:, result["path"][k]], axis=1)
            np.testing.assert_allclose(dist, gap, atol=1e-12)
        # EA 模式下 line_N_m 可以不填
        ea_only = deepcopy(case)
        del ea_only["motion"]["line_N_m"]
        workbench.validate(ea_only)
        no_line = deepcopy(ea_only)
        no_line["motion"]["line_EA_N"] = None
        with self.assertRaises(ValueError):
            workbench.validate(no_line)
        for key, bad in (("line_EA_N", -1), ("rod_damping_ratio", 0.9), ("guide_side", "left")):
            with self.subTest(key=key):
                broken = deepcopy(case)
                broken["motion"][key] = bad
                with self.assertRaises(ValueError):
                    workbench.validate(broken)

    def test_diameter_changes_mass_and_compliance(self):
        first = workbench.static(self.case)["metrics"]
        self.case["design"]["mandrel_mm"][0] += .5
        second = workbench.static(self.case)["metrics"]
        self.assertGreater(second["mass_g"], first["mass_g"])
        self.assertLess(second["compliance_mm_N"], first["compliance_mm_N"])

    def test_new_guide_station_is_used_by_the_solver(self):
        self.case["design"]["parts"][1]["positions_mm"][0] = 808.5
        result = workbench.static(workbench.validate(self.case))
        self.assertIn(808.5, [part["x_mm"] for part in result["parts"]])
        self.assertIn(808.5, [x for x, _ in result["curve"]])

    def test_invalid_taper_and_resource_limit_are_rejected(self):
        self.case["design"]["mandrel_mm"][0] = 1
        with self.assertRaisesRegex(ValueError, "芯模梢径"):
            workbench.validate(self.case)
        with self.assertRaisesRegex(ValueError, "网格间距"):
            workbench.validate({**workbench.preset("lure")["case"], "mesh_mm": .001})

    def test_sweep_reports_an_invalid_candidate_without_losing_valid_rows(self):
        job = deepcopy(workbench.preset("lure"))
        job["variables"] = {k: v[:1] for k, v in job["variables"].items()}
        job["variables"]["design.mandrel_mm.0"] = [10, 1]
        job["limits"] = {}
        result = workbench.sweep(job, self.case)
        self.assertEqual(len(result["rows"]), 2)
        self.assertEqual(result["best"]["id"], 1)
        self.assertIn("芯模梢径", result["rows"][1]["error"])

    def test_roll_preview(self):
        import csv
        from io import StringIO
        import numpy as np
        for mode in ("lure", "fixed"):
            case = workbench.preset(mode)["case"]
            result = workbench.static(case)
            with ZipFile(BytesIO(workbench.draft_zip(case))) as z:
                bom = csv.DictReader(StringIO(z.read("bom.csv").decode("utf-8-sig")))
                lengths = [float(row["qty"])*1000 for row in bom if row["unit"]=="roll_m"]
            self.assertEqual(len(result["rolls"]),len(lengths))
            orders = []
            for sheet, length in zip(result["rolls"], lengths):
                self.assertAlmostEqual(sheet["length_mm"], length, delta=.00051)
                self.assertLessEqual(sheet["area_m2"]*1e6, sheet["width_mm"]*sheet["length_mm"])
                total = 0
                for piece in sheet["pieces"]:
                    orders.append(piece["order"])
                    row = result["cuts"][piece["order"]-1]
                    total += row["prepreg_g"]
                    xy = np.array([list(map(float,p.split(","))) for p in piece["points"].split()])
                    lo, hi = xy.min(axis=0), xy.max(axis=0)
                    np.testing.assert_allclose([lo[0],sheet["width_mm"]-hi[1]],
                        [piece["x_mm"], piece["y_mm"]], atol=1e-5)
                    if piece["copy"] == 1:
                        self.assertEqual([piece["x_mm"], piece["y_mm"]], [row["roll_x_mm"], row["roll_y_mm"]])
                    np.testing.assert_allclose(hi-lo,[row["feed_mm"],row["width_mm"]],atol=1.1e-5)
                self.assertAlmostEqual(total,sheet["prepreg_g"])
            self.assertEqual(sorted(orders),list(range(1,len(result["cuts"])+1)))

    def test_draft_contains_current_design_and_cuts(self):
        self.case["design"]["mandrel_mm"][0] = 10.5
        with ZipFile(BytesIO(workbench.draft_zip(self.case))) as zipf:
            self.assertIsNone(zipf.testzip())
            self.assertIn("roll-1.svg", zipf.namelist())
            self.assertEqual(json.loads(zipf.read("case.json"))["design"]["mandrel_mm"][0], 10.5)




class InverseEndpoint(unittest.TestCase):
    def setUp(self):
        self.case = workbench.validate(workbench.preset("lure")["case"])

    def test_fits_and_rounds(self):
        res = workbench.inverse(dict(
            variables={"design.mandrel_mm.0": [8, 12], "design.mandrel_mm.1": [1.12, 1.68],
                       "design.plies.2.span_mm.1": [800, 1980]},
            targets=[{"load_g": 100, "drop_mm": 280}, {"load_g": 300, "drop_mm": 640}, {"mass_g": 33}],
            bare=True), self.case)
        self.assertTrue(res["reached"])
        self.assertNotIn("case", res)
        for path, v in res["changes"].items():
            step = 1.0 if "plies" in path else 0.01
            self.assertAlmostEqual(v / step, round(v / step), places=6)
        json.dumps(res, allow_nan=False)

    def test_mass_only_reports_mass(self):
        res = workbench.inverse(dict(variables={"design.mandrel_mm.0": [8, 12]},
                                     targets=[{"mass_g": 33}]), self.case)
        self.assertEqual(res["curves"], [])
        self.assertAlmostEqual(res["mass_g"], res["targets"][0]["predicted"], places=9)
        self.assertTrue(res["reached"])

    def test_rejects_other_fields(self):
        for variables in ({"design.length_mm": [1000, 2000]},
                          {"design.plies.99.span_mm.1": [0, 10]},
                          {"design.plies.0.angle_deg": [0, 10]},
                          {"design.mandrel_mm.0": [12, 8]},
                          {"design.plies.02.span_mm.1": [800, 1980]},
                          {"design.mandrel_mm.0": [10.001, 10.003]}):
            with self.assertRaises(ValueError):
                workbench.inverse(dict(variables=variables,
                                       targets=[{"load_g": 100, "drop_mm": 280}]), self.case)
        with self.assertRaises(ValueError):
            workbench.inverse(dict(variables={"design.mandrel_mm.0": [8, 12]},
                                   targets=[{"load_g": 100, "drop_mm": 280, "extra": 1}]), self.case)


class AnimateEndpoint(unittest.TestCase):
    def setUp(self):
        self.case = workbench.validate(workbench.preset("lure")["case"])

    def test_load_ramp_ends_at_break(self):
        seq = workbench.animate(dict(mode="load", angle_deg=30), self.case)
        self.assertEqual(seq["end"], "break")
        self.assertEqual(seq["frames"][0]["load_g"], 0)
        self.assertAlmostEqual(seq["frames"][-1]["ratio"], 1, delta=0.01)
        self.assertTrue(all(f["ratio"] < 1 for f in seq["frames"][:-1]))
        json.dumps(seq, allow_nan=False)

    def test_angle_ramp_reaches_90_or_breaks(self):
        light = workbench.animate(dict(mode="angle", load_g=200), self.case)
        self.assertEqual(light["end"], "limit")
        self.assertEqual(light["frames"][-1]["angle_deg"], 90)
        heavy = workbench.animate(dict(mode="angle", load_g=4000), self.case)
        self.assertEqual(heavy["end"], "break")
        self.assertLess(heavy["top"], 90)
        self.assertAlmostEqual(heavy["frames"][-1]["ratio"], 1, delta=0.01)

    def test_rejects_bad_requests(self):
        for body in (dict(mode="spin"), dict(mode="angle", load_g=0),
                     dict(mode="load", strain_limit_pct=0), dict(mode="load", angle_deg=120)):
            with self.assertRaises(ValueError):
                workbench.animate(body, self.case)


class CurvesEndpoint(unittest.TestCase):
    def test_curves_match_tip_bend(self):
        case = workbench.validate(workbench.preset("lure")["case"])
        data = workbench.curves(dict(cases=[{"load_g": 100}, {"load_g": 300, "angle_deg": 45}],
                                     targets=[{"load_g": 100, "drop_mm": 5}]), case)
        self.assertEqual([(c["load_g"], c["angle_deg"]) for c in data["curves"]], [(100, 0), (300, 45)])
        self.assertLess(data["curves"][1]["points"][-1][1], 0)  # raised rod: tip above the butt
        _, _, rows, _ = workbench.build(case, bare=True)
        tip = workbench.tip_bend(rows, 0.1 * 9.81)[-1, 1]
        self.assertAlmostEqual(data["curves"][0]["points"][-1][1], tip, places=2)
        self.assertAlmostEqual(data["curves"][0]["points"][-1][2], case["design"]["length_mm"], places=2)
        self.assertTrue(0 < data["curves"][0]["action"] < 1)
        self.assertAlmostEqual(data["predicted"][0], tip, places=6)
        self.assertLessEqual(len(data["curves"][0]["points"]), 241)
        json.dumps(data, allow_nan=False)

    def test_rejects_bad_requests(self):
        case = workbench.validate(workbench.preset("lure")["case"])
        one = [{"load_g": 100}]
        for body in (dict(cases=[]), dict(cases=[{"load_g": 0}]), dict(cases=one, bare="no"),
                     dict(cases=[{"load_g": g} for g in range(1, 10)]),
                     dict(cases=[{"load_g": 100, "angle_deg": 91}]),
                     dict(cases=one, targets=[{"load_g": 1}]),
                     dict(cases=one, targets=[{"action": 1.5, "load_g": 100}])):
            with self.assertRaises(ValueError):
                workbench.curves(body, case)


if __name__ == "__main__":
    unittest.main()
