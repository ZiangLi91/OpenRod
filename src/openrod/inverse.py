"""Inverse design: adjust chosen design fields until static bends match targets.

A target says: hang ``load_g`` from the tip, and the point ``x_mm`` along the
rod (arc length from the butt clamp, default the tip) should drop ``drop_mm``.
The bend is the large-deflection solution from ``tip_bend``. Variables are
explicit ``design.*`` fields with lower and upper bounds, the same paths that
``search`` uses. The solver is a bounded Levenberg-Marquardt on relative drop
errors, with a weak pull towards the starting design so that an
underdetermined job returns the nearest design that fits.
"""

import argparse
import json
import math
from pathlib import Path

import numpy as np

from .design import build, tip_bend
from .search import apply

G = 9.81


def _get(case, path):
    node = case
    for key in path.split("."):
        node = node[int(key) if isinstance(node, list) else key]
    return node


def drop_at(points, x_mm):
    """Downward deflection at arc length ``x_mm`` of a tip_bend polyline."""
    s = np.r_[0.0, np.cumsum(np.hypot(*np.diff(points, axis=0).T))]
    if not 0 <= x_mm <= s[-1] * (1 + 1e-9):
        raise ValueError("Target position outside the rod")
    return float(np.interp(x_mm, s, points[:, 1]))


def check(job):
    case = job["case"]
    if case.get("schema") != 1:
        raise ValueError("Unknown design schema")
    variables = job.get("variables")
    if not isinstance(variables, dict) or not variables:
        raise ValueError("No variables")
    for path, bounds in variables.items():
        if not path.startswith("design."):
            raise ValueError("Only design fields may vary")
        value = _get(case, path)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"Not a number: {path}")
        if (not isinstance(bounds, list) or len(bounds) != 2
                or not all(isinstance(b, (int, float)) and not isinstance(b, bool)
                           and math.isfinite(b) for b in bounds)
                or not bounds[0] < bounds[1]):
            raise ValueError(f"Invalid bounds: {path}")
    targets = job.get("targets")
    if not isinstance(targets, list) or not targets:
        raise ValueError("No targets")
    for t in targets:
        if set(t) == {"mass_g"}:
            v = t["mass_g"]
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0:
                raise ValueError("Invalid target mass_g")
            continue
        for key in ("load_g", "drop_mm"):
            v = t.get(key)
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0:
                raise ValueError(f"Invalid target {key}")
        x = t.get("x_mm")
        if x is not None and (isinstance(x, bool) or not isinstance(x, (int, float))
                              or not math.isfinite(x) or x <= 0):
            raise ValueError("Invalid target x_mm")
    for key in ("tol_mm", "tol_g"):
        tol = job.get(key, 1.0)
        if isinstance(tol, bool) or not isinstance(tol, (int, float)) or not math.isfinite(tol) or tol <= 0:
            raise ValueError(f"Invalid {key}")


def predict(case, targets, *, bare=True, gravity=False):
    """Drop (mm) or mass (g) for each target, from one build of the case."""
    x, beam, rows, _ = build(case, bare=bare)
    nodal = beam.M[1::3, 1::3].sum(0)
    masses = nodal if gravity else None
    out = []
    cache = {}
    for t in targets:
        if "mass_g" in t:
            out.append(nodal.sum() * 1000)
            continue
        load = t["load_g"]
        if load not in cache:
            cache[load] = tip_bend(rows, load * G / 1000, masses)
        out.append(drop_at(cache[load], t.get("x_mm", x[-1])))
    return np.array(out)


def solve(job, *, max_iter=40, validate_trial=None, steps=None):
    """Fit the targets. ``steps`` maps a path to a rounding step applied to the answer."""
    check(job)
    case, targets = job["case"], job["targets"]
    bare = job.get("bare", True)
    gravity = job.get("gravity", False)
    tol = job.get("tol_mm", 1.0)
    paths = list(job["variables"])
    lo = np.array([job["variables"][p][0] for p in paths], float)
    hi = np.array([job["variables"][p][1] for p in paths], float)
    span = hi - lo
    want = np.array([t.get("drop_mm", t.get("mass_g")) for t in targets], float)
    tols = np.array([tol if "drop_mm" in t else job.get("tol_g", 1.0) for t in targets])
    start = np.array([_get(case, p) for p in paths], float)
    u0 = np.clip((start - lo) / span, 0, 1)
    pull = 1e-3

    def design(u):
        trial = apply(case, {p: float(v) for p, v in zip(paths, lo + span * u)})
        if validate_trial is not None:
            validate_trial(trial)
        return trial

    def residual(u):
        try:
            got = predict(design(u), targets, bare=bare, gravity=gravity)
        except (ValueError, KeyError, IndexError, np.linalg.LinAlgError):
            return None, None
        return np.r_[(got - want) / want, pull * (u - u0)], got

    u = u0.copy()
    last_J = None
    r, got = residual(u)
    if r is None:
        raise ValueError("Starting design is invalid")
    cost = r @ r
    damp = 1e-2
    history = [dict(iteration=0, cost=cost, worst=float(np.max(np.abs(got - want) / tols)))]
    h = 1e-4
    for it in range(1, max_iter + 1):
        if np.all(np.abs(got - want) <= tols):
            break
        J = np.empty((len(r), len(u)))
        for j in range(len(u)):
            step = h if u[j] + h <= 1 else -h
            e = np.zeros_like(u)
            e[j] = step
            rj, _ = residual(u + e)
            if rj is None:
                rj, _ = residual(u - e)
                step = -step
            if rj is None:
                J[:, j] = 0
            else:
                J[:, j] = (rj - r) / step
        last_J = J
        g = J.T @ r
        A = J.T @ J
        improved = False
        while damp < 1e8:
            du = -np.linalg.solve(A + damp * np.diag(np.maximum(np.diag(A), 1e-12)), g)
            trial = np.clip(u + du, 0, 1)
            rt, gt = residual(trial)
            if rt is not None and rt @ rt < cost:
                u, r, got, cost = trial, rt, gt, rt @ rt
                damp = max(damp / 3, 1e-9)
                improved = True
                break
            damp *= 4
        history.append(dict(iteration=it, cost=cost, worst=float(np.max(np.abs(got - want) / tols))))
        if not improved:
            break
    # Identifiability: do the targets pin down every variable?
    # Rank of the target rows of the Jacobian, ignoring the weak pull.
    if last_J is None:
        unique = None
    else:
        sv = np.linalg.svd(last_J[: len(targets)], compute_uv=False)
        unique = bool(len(sv) == len(u) and sv[-1] > 1e-3 * sv[0])
    values = lo + span * u
    if steps:
        values = np.array([
            min(max(round(round(v / steps[p]) * steps[p], 9), a), b) if p in steps else v
            for p, v, a, b in zip(paths, values, lo, hi)
        ])
        rounded = (values - lo) / span
        rr, rg = residual(rounded)
        if rr is not None:
            u, got = rounded, rg
        else:
            values = lo + span * u
    result = design(u)
    reached = bool(np.all(np.abs(got - want) <= tols))
    return dict(
        reached=reached,
        case=result,
        changes={p: float(v) for p, v in zip(paths, values)},
        unique=unique,
        at_bound=[p for p, v in zip(paths, u) if v <= 1e-6 or v >= 1 - 1e-6],
        targets=[dict(t, predicted=float(p)) for t, p in zip(targets, got)],
        start=[float(v) for v in predict(case, targets, bare=bare, gravity=gravity)],
        history=history,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    res = solve(json.loads(args.job.read_text(encoding="utf-8")))
    args.out.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    for t, s in zip(res["targets"], res["start"]):
        if "mass_g" in t:
            print(f"mass  target {t['mass_g']:.1f}  start {s:.1f}  now {t['predicted']:.1f} g")
        else:
            print(f"{t['load_g']:>7g} g  x={t.get('x_mm', 'tip')}  target {t['drop_mm']:.1f}  start {s:.1f}  now {t['predicted']:.1f} mm")
    if res["unique"] is False:
        print("note: these targets do not fix every variable; other designs fit too")
    print("reached" if res["reached"] else "closest feasible", res["changes"], "at bound:", res["at_bound"])
