"""Bundle the included two search grids into one offline HTML viewer."""

import json
import sys
from pathlib import Path

root = Path(sys.argv[1])
studies = []
for name in ["lure", "fixed"]:
    p = root / name
    study = json.loads((p / "search.json").read_text())
    study["base"] = json.loads((p / "base/metrics.json").read_text())
    study["reference"] = next(
        row
        for row in study["rows"]
        if all(abs(v - study["base"][k]) < 1e-9 for k, v in row["metrics"].items())
    )
    studies.append(study)
html = Path(__file__).with_name("studio.html").read_text(encoding="utf-8")
(root / "OpenRod.html").write_text(
    html.replace(
        "/*STUDIES*/", json.dumps(studies, ensure_ascii=False).replace("<", "\\u003c")
    ),
    encoding="utf-8",
)
