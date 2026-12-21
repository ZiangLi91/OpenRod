"""Inverse design: adjust chosen design fields until static bends match targets.

A target says: clamp the butt at ``angle_deg`` above horizontal (default 0),
hang ``load_g`` from the tip, and the point ``x_mm`` along the rod (arc length
from the butt clamp, default the tip) should sit ``drop_mm`` below the butt
(negative = above it).
The bend is the large-deflection solution from ``tip_bend``. Variables are
explicit ``design.*`` fields with lower and upper bounds, the same paths that
``search`` uses. The solver is a bounded Levenberg-Marquardt on relative drop
errors, with a weak pull towards the starting design so that an
underdetermined job tends to stay close to the starting design. The search
is local: it returns the best design it found, not a proven global optimum.
"""

import argparse
import itertools
import json
import math
import re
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
    """Height below the butt (mm, down positive) at arc length ``x_mm`` of a tip_bend polyline."""
    s = np.r_[0.0, np.cumsum(np.hypot(*np.diff(points, axis=0).T))]
    if not 0 <= x_mm <= s[-1] * (1 + 1e-9):
        raise ValueError("Target position outside the rod")
    return float(np.interp(x_mm, s, points[:, 1]))


INDEX = re.compile(r"0|[1-9][0-9]*")
DROP_KEYS = {"load_g", "drop_mm", "x_mm", "angle_deg"}


def _positive(v):
    return not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(v) and v > 0


def action_of(points):
    """Action: where the bend sits, as a fraction of the length measured from the tip.

    Take the tangent angle along the bent rod. The point where half of the
    total rotation (butt to tip) has built up is the bend centre; its distance
    from the tip divided by the length is the action. Small = fast (bends near
    the tip), large = slow (bends through the butt). Roughly 0.2 = 8:2,
    0.3 = 7:3, 0.4 = 6:4, 0.5 = 5:5. An OpenRod definition for comparing
    designs, not an industry standard.
    """
    d = np.diff(points, axis=0)
    ds = np.hypot(d[:, 0], d[:, 1])
    theta = np.arctan2(d[:, 1], d[:, 0])
    s = np.r_[0.0, np.cumsum(ds)]
    total = theta[-1] - theta[0]
    if not total > 1e-9:
        raise ValueError("Rod does not bend; action undefined")
    # Rotation built up at each joint between links (joint i sits at s[i+1]).
    rot = np.r_[0.0, theta[1:] - theta[0]]
    joints = np.r_[s[1] / 2, s[1:-1]]
    half = np.interp(total / 2, np.maximum.accumulate(rot), joints)
    return float((s[-1] - half) / s[-1])


def check(job, steps=None):
    case = job["case"]
    if case.get("schema") != 1:
        raise ValueError("Unknown design schema")
    variables = job.get("variables")
    if not isinstance(variables, dict) or not variables:
        raise ValueError("No variables")
    for path, bounds in variables.items():
        if not path.startswith("design."):
            raise ValueError("Only design fields may vary")
        node = case
        for key in path.split("."):
            if isinstance(node, list):
                # One spelling per list index, so two paths never alias one field.
                if not INDEX.fullmatch(key):
                    raise ValueError(f"Invalid list index in {path}")
                node = node[int(key)]
            else:
                node = node[key]
        if isinstance(node, bool) or not isinstance(node, (int, float)) or not math.isfinite(node):
            raise ValueError(f"Not a number: {path}")
        if (not isinstance(bounds, list) or len(bounds) != 2
                or not all(isinstance(b, (int, float)) and not isinstance(b, bool)
                           and math.isfinite(b) for b in bounds)
                or not bounds[0] < bounds[1]):
            raise ValueError(f"Invalid bounds: {path}")
        if steps and path in steps and _grid(bounds, steps[path])[0] > _grid(bounds, steps[path])[1]:
            raise ValueError(f"No value on the {steps[path]:g} step within the bounds of {path}")
    targets = job.get("targets")
    if not isinstance(targets, list) or not targets:
        raise ValueError("No targets")
    for t in targets:
        if not isinstance(t, dict):
            raise ValueError("Target must be an object")
        if set(t) == {"mass_g"}:
            if not _positive(t["mass_g"]):
                raise ValueError("Invalid target mass_g")
            continue
        if "action" in t:
            if not {"action", "load_g"} <= set(t) <= {"action", "load_g", "angle_deg"}:
                raise ValueError("An action target is {action, load_g[, angle_deg]}")
            a = t["action"]
            if not _positive(a) or a >= 1:
                raise ValueError("Invalid target action")
            if not _positive(t["load_g"]):
                raise ValueError("Invalid target load_g")
            ang = t.get("angle_deg", 0)
            if isinstance(ang, bool) or not isinstance(ang, (int, float)) or not 0 <= ang <= 90:
                raise ValueError("Invalid target angle_deg")
            continue
        if not {"load_g", "drop_mm"} <= set(t) <= DROP_KEYS:
            raise ValueError("A target is either {mass_g} or {load_g, drop_mm[, x_mm]}")
        for key in ("load_g", "x_mm"):
            if key in t and not _positive(t[key]):
                raise ValueError(f"Invalid target {key}")
        d = t["drop_mm"]
        if isinstance(d, bool) or not isinstance(d, (int, float)) or not math.isfinite(d):
            raise ValueError("Invalid target drop_mm")
        a = t.get("angle_deg", 0)
        if isinstance(a, bool) or not isinstance(a, (int, float)) or not 0 <= a <= 90:
            raise ValueError("Invalid target angle_deg")
    for key in ("tol_mm", "tol_g", "tol_action"):
        if not _positive(job.get(key, 1.0)):
            raise ValueError(f"Invalid {key}")
    for key in ("bare", "gravity"):
        if key in job and not isinstance(job[key], bool):
            raise ValueError(f"{key} must be true or false")


def _grid(bounds, step):
    """Integer index range k with k*step inside the bounds."""
    return math.ceil(bounds[0] / step - 1e-9), math.floor(bounds[1] / step + 1e-9)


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
        key = (t["load_g"], t.get("angle_deg", 0))
        if key not in cache:
            cache[key] = tip_bend(rows, key[0] * G / 1000, masses, angle_deg=key[1])
        if "action" in t:
            out.append(action_of(cache[key]))
        else:
            out.append(drop_at(cache[key], t.get("x_mm", x[-1])))
    return np.array(out)


def solve(job, *, max_iter=40, validate_trial=None, steps=None):
    """Fit the targets with a local bounded Levenberg-Marquardt search.

    ``steps`` maps a path to a manufacturing step. The answer is snapped to
    that grid inside the bounds and re-evaluated. Residuals are scaled by the
    tolerances, so "every target within tolerance" is what the cost measures.
    """
    check(job, steps)
    case, targets = job["case"], job["targets"]
    bare = job.get("bare", True)
    gravity = job.get("gravity", False)
    steps = steps or {}
    paths = list(job["variables"])
    lo = np.array([job["variables"][p][0] for p in paths], float)
    hi = np.array([job["variables"][p][1] for p in paths], float)
    span = hi - lo
    want = np.array([t["drop_mm"] if "drop_mm" in t else t["action"] if "action" in t else t["mass_g"]
                     for t in targets], float)
    tols = np.array([job.get("tol_mm", 1.0) if "drop_mm" in t
                     else job.get("tol_action", 0.01) if "action" in t
                     else job.get("tol_g", 1.0) for t in targets], float)
    start = np.array([_get(case, p) for p in paths], float)
    u0 = np.clip((start - lo) / span, 0, 1)
    pull = 1e-3  # weak preference for the starting design

    def design(u):
        trial = apply(case, {p: float(v) for p, v in zip(paths, lo + span * u)})
        if validate_trial is not None:
            validate_trial(trial)
        return trial

    def residual(u):
        try:
            got = predict(design(u), targets, bare=bare, gravity=gravity)
        except (ValueError, KeyError, IndexError, ArithmeticError, np.linalg.LinAlgError):
            return None, None
        if not np.all(np.isfinite(got)):
            return None, None
        return np.r_[(got - want) / tols, pull * (u - u0)], got

    def jacobian(u, r):
        J = np.zeros((len(r), len(u)))
        for j in range(len(u)):
            for h in (1e-4, 1e-5):
                for step in (h, -h):
                    if not 0 <= u[j] + step <= 1:
                        continue
                    e = np.zeros_like(u)
                    e[j] = step
                    rj, _ = residual(u + e)
                    if rj is not None:
                        J[:, j] = (rj - r) / step
                        break
                else:
                    continue
                break
        return J

    def met(got):
        return bool(np.all(np.abs(got - want) <= tols))

    u = u0.copy()
    r, got = residual(u)
    if r is None:
        raise ValueError("Starting design is invalid")
    cost = r @ r
    damp = 1e-2
    history = [dict(iteration=0, cost=cost, worst=float(np.max(np.abs(got - want) / tols)))]
    termination = "max_iter"
    for it in range(1, max_iter + 1):
        if met(got):
            termination = "reached"
            break
        J = jacobian(u, r)
        g = J.T @ r
        A = J.T @ J
        improved = False
        while damp < 1e8:
            du = -np.linalg.solve(A + damp * np.diag(np.maximum(np.diag(A), 1e-12)), g)
            trial = np.clip(u + du, 0, 1)
            rt, gt = residual(trial)
            # Accept a lower cost, or the first point that meets every tolerance.
            if rt is not None and (rt @ rt < cost or (met(gt) and not met(got))):
                u, r, got, cost = trial, rt, gt, rt @ rt
                damp = max(damp / 3, 1e-9)
                improved = True
                break
            damp *= 4
        history.append(dict(iteration=it, cost=cost, worst=float(np.max(np.abs(got - want) / tols))))
        if not improved:
            termination = "stalled"
            break
    else:
        if met(got):
            termination = "reached"

    # Snap to the manufacturing grid. Try the nearest grid point first, then
    # its neighbours (floor/ceil per variable), and keep the best valid one.
    values = lo + span * u
    snap = [j for j, p in enumerate(paths) if p in steps]
    if snap:
        options = []
        for j in range(len(paths)):
            if j not in snap:
                options.append([values[j]])
                continue
            step = steps[paths[j]]
            k0, k1 = _grid([lo[j], hi[j]], step)
            near = min(max(round(values[j] / step), k0), k1)
            ks = [near] + [k for k in (math.floor(values[j] / step), math.ceil(values[j] / step))
                           if k0 <= k <= k1 and k != near]
            options.append([round(k * step, 9) for k in ks])
        best = None
        for combo in itertools.islice(itertools.product(*options), 256):
            uu = (np.array(combo) - lo) / span
            rr, gg = residual(uu)
            # Rank by "meets every tolerance" first, then by cost.
            score = (not met(gg), float(rr @ rr)) if rr is not None else None
            if score is not None and (best is None or score < best[0]):
                best = (score, uu, rr, gg, np.array(combo))
        if best is None:
            raise ValueError("No valid design on the manufacturing grid near the answer")
        _, u, r, got, values = best
    # Local identifiability at the returned design (first order only).
    J = jacobian(u, r)[: len(targets)]
    sv = np.linalg.svd(J, compute_uv=False)
    identifiable = bool(len(targets) >= len(paths) and sv[-1] > 1e-3 * sv[0] and sv[0] > 0)
    reached = met(got)
    return dict(
        reached=reached,
        termination="reached" if reached else ("rounding" if termination == "reached" else termination),
        case=design(u),
        changes={p: float(v) for p, v in zip(paths, values)},
        identifiable=identifiable,
        underdetermined=len(targets) < len(paths),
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
    if not res["identifiable"]:
        print("note: near this answer the targets do not pin down every variable")
    print("reached" if res["reached"] else "best found (" + res["termination"] + ")", res["changes"], "at bound:", res["at_bound"])
