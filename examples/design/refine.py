"""Recheck the original selections with finer elements and shorter time steps."""

import csv
import json
import sys
from pathlib import Path

from openrod.design import cast, evaluate
from openrod.search import scan

root = Path(sys.argv[1])
with (root / "refinement.csv").open("w", newline="") as f:
    w = csv.writer(f, lineterminator="\n")
    w.writerow(
        [
            "case",
            "variant",
            "mesh_mm",
            "dt_s",
            "best_id",
            "frequency_hz",
            "compliance_mm_N",
            "peak_speed_m_s",
            "peak_tension_N",
            "max_balance_error_J",
        ]
    )
    for name in ["lure", "fixed"]:
        data = json.loads((root / name / "search.json").read_text())
        job = data["job"]
        for scale, time in [(1, 1), (2, 1), (2, 2)]:
            if scale == 2 and time == 1:
                job["case"]["mesh_mm"] /= 2
                _, best = scan(job)
            for variant in ["base", "selected"]:
                case = json.loads((root / name / variant / "case.json").read_text())
                case["mesh_mm"] /= scale
                case["motion"]["dt_s"] /= time
                metrics = evaluate(case)[0]
                a, _ = cast(case)
                w.writerow(
                    [
                        name,
                        variant,
                        case["mesh_mm"],
                        case["motion"]["dt_s"],
                        data["selected"] if scale == 1 else (best and best["id"]),
                        metrics["frequency_hz"],
                        metrics["compliance_mm_N"],
                        max(a[:, 5]),
                        max(a[:, 6]),
                        max(abs(a[:, -1])),
                    ]
                )
                f.flush()
