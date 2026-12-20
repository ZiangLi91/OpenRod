"""Enumerate explicit design choices. Keep all other parameters fixed."""

import argparse
import csv
import json
import math
from copy import deepcopy
from itertools import product
from pathlib import Path

import numpy as np

from .assembly import export_accessories
from .design import cast, evaluate
from .manufacturing import export


def apply(case, changes):
    result = deepcopy(case)
    for path, value in changes.items():
        if not path.startswith("design."):
            raise ValueError("Only design fields may vary")
        node = result
        for key in path.split("."):
            parent = node
            idx = int(key) if isinstance(node, list) else key
            node = node[idx]
        parent[idx] = value
    return result


def scan(job, *, validate_trial=None):
    case = job["case"]
    if case["schema"] != 1:
        raise ValueError("Unknown design schema")
    variables = job["variables"]
    if any(not isinstance(v, list) or not v for v in variables.values()):
        raise ValueError("Empty choices")
    base = evaluate(case)[0]
    if job["minimize"] not in base:
        raise ValueError("Unknown objective")
    for key, (low, high) in job["limits"].items():
        if key not in base or not (math.isfinite(low) and math.isfinite(high) and low <= high):
            raise ValueError("Invalid limits")
    rows = []
    for i, opts in enumerate(product(*variables.values())):
        changes = dict(zip(variables, opts))
        row = dict(id=i + 1, changes=changes)
        try:
            trial = apply(case, changes)
            if validate_trial is not None:
                validate_trial(trial)
            metrics, curve, sections = evaluate(trial)
        except (ValueError, KeyError, IndexError, np.linalg.LinAlgError) as err:
            row.update(error=str(err))
        else:
            ok = all(lo <= metrics[k] <= hi for k, (lo, hi) in job["limits"].items())
            row.update(
                metrics=metrics,
                feasible=ok,
                curve=curve.tolist(),
                EI=[[s["start_mm"], s["end_mm"], s["EI_Nm2"]] for s in sections],
            )
        rows.append(row)
    best = min(
        (r for r in rows if r.get("feasible")),
        key=lambda r: (
            r["metrics"][job["minimize"]],
            -r["metrics"]["frequency_hz"],
            r["id"],
        ),
        default=None,
    )
    return rows, best


def write_case(case, out, dynamic):
    metrics, curve, sections = evaluate(case)
    out.mkdir(exist_ok=True, parents=True)
    export(case["design"], case["catalog"], out)
    export_accessories(case, out)
    (out / "case.json").write_text(
        json.dumps(case, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    np.savez_compressed(
        out / "laminate.npz", abd=np.array([s.pop("abd") for s in sections])
    )
    with (out / "sections.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=sections[0])
        w.writeheader()
        w.writerows(sections)
    np.savetxt(
        out / "compliance.csv",
        curve,
        delimiter=",",
        header="x_mm,dy_mm_per_N",
        comments="",
    )
    if dynamic:
        a, q = cast(case)
        np.savetxt(
            out / "cast.csv",
            a,
            delimiter=",",
            header="time_s,tipX,tipY,payloadX,payloadY,speed,tension,payout,max_abs_curvature,work,damping_loss,balance_error",
            comments="",
        )
        np.savez_compressed(out / "states.npz", q=q, t=a[:, 0])
        metrics.update(
            peak_speed_m_s=a[:, 5].max(),
            peak_tension_N=a[:, 6].max(),
            max_balance_error_J=abs(a[:, -1]).max(),
        )
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2, allow_nan=False))


def run(job, out, dynamic=True):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    rows, best = scan(job)
    with (out / "candidates.csv").open("w", newline="", encoding="utf-8-sig") as f:
        keys = list(evaluate(job["case"])[0])
        w = csv.DictWriter(f, fieldnames=["id", "status", *job["variables"], *keys])
        w.writeheader()
        for r in rows:
            w.writerow(
                dict(
                    id=r["id"],
                    status=r.get(
                        "error", "pass" if r.get("feasible") else "outside limits"
                    ),
                    **r["changes"],
                    **r.get("metrics", {}),
                )
            )
    data = dict(job=job, rows=rows, selected=best and best["id"])
    (out / "search.json").write_text(
        json.dumps(data, ensure_ascii=False, allow_nan=False), encoding="utf-8"
    )
    write_case(job["case"], out / "base", dynamic)
    if best:
        write_case(apply(job["case"], best["changes"]), out / "selected", dynamic)
    print(out, "selected", data["selected"], "of", len(rows))
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--skip-cast", action="store_true")
    args = parser.parse_args()
    run(json.loads(args.job.read_text(encoding="utf-8")), args.out, not args.skip_cast)
