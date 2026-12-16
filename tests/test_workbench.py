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

    def test_solver_values_match_direct_evaluation(self):
        for name in workbench.PRESETS:
            case = workbench.preset(name)["case"]
            with self.subTest(name=name):
                result = workbench.static(workbench.validate(case))
                self.assertEqual(result["metrics"], evaluate(case)[0])
                self.assertEqual(result["curve"][-1][0], case["design"]["length_mm"])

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

    def test_draft_contains_current_design_and_cuts(self):
        self.case["design"]["mandrel_mm"][0] = 10.5
        with ZipFile(BytesIO(workbench.draft_zip(self.case))) as zipf:
            self.assertIsNone(zipf.testzip())
            self.assertIn("roll-1.svg", zipf.namelist())
            self.assertEqual(json.loads(zipf.read("case.json"))["design"]["mandrel_mm"][0], 10.5)


if __name__ == "__main__":
    unittest.main()
