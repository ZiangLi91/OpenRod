"""Static strength estimates on top of the large-deflection bend.

Failure is taken as the outer-fibre bending strain anywhere along the rod
reaching ``strain_limit``. That is a deliberately simple screening rule: it
ignores ovalisation, local buckling of thin walls, joints, guide feet and
stress concentrations, and the limit itself has to come from tests of the
actual blank. Treat the answers as comparisons between designs, not as
guaranteed breaking loads.
"""

import math

import numpy as np

from .design import bend_state

G = 9.81
DEFAULT_STRAIN_LIMIT = 0.01  # 1 %, illustrative, not measured


def _check_limit(limit):
    if isinstance(limit, bool) or not isinstance(limit, (int, float)) or not 0 < limit < 0.1:
        raise ValueError("Strain limit must be between 0 and 10 %")


def state(rows, load_g, angle_deg, masses=None, limit=DEFAULT_STRAIN_LIMIT, guess=None):
    """Bend state plus ``ratio`` = max strain / limit and where it occurs."""
    _check_limit(limit)
    st = bend_state(rows, load_g * G / 1000, masses, angle_deg=angle_deg, guess=guess)
    i = int(np.argmax(st["strain"]))
    st["ratio"] = float(st["strain"][i] / limit)
    st["worst_mm"] = float(st["station_mm"][i])
    return st


def break_load(rows, angle_deg, masses=None, limit=DEFAULT_STRAIN_LIMIT, cap_g=20000.0, samples=60):
    """Smallest tip load (g) that reaches the strain limit, or None below ``cap_g``.

    The peak strain need not grow monotonically with load (the worst section
    moves as the tip curls over), so scan upwards first and bisect only inside
    the first bracket that crosses the limit.
    """
    _check_limit(limit)
    loads = cap_g * np.linspace(0, 1, samples + 1)[1:] ** 2
    prev, guess = 0.0, None
    for g in loads:
        st = state(rows, float(g), angle_deg, masses, limit, guess)
        guess = st["theta"]
        if st["ratio"] >= 1:
            lo, hi = prev, float(g)
            for _ in range(40):
                mid = (lo + hi) / 2
                if state(rows, mid, angle_deg, masses, limit, guess)["ratio"] >= 1:
                    hi = mid
                else:
                    lo = mid
                if hi - lo < max(0.05, 1e-4 * hi):
                    break
            return hi
        prev = float(g)
    return None


def break_angle(rows, load_g, masses=None, limit=DEFAULT_STRAIN_LIMIT, samples=46):
    """Smallest butt angle (deg, 0-90) at which ``load_g`` reaches the limit, or None."""
    _check_limit(limit)
    angles = np.linspace(0, 90, samples)
    prev, guess = None, None
    for a in angles:
        st = state(rows, load_g, float(a), masses, limit, guess)
        guess = st["theta"]
        if st["ratio"] >= 1:
            if prev is None:
                return 0.0
            lo, hi = prev, float(a)
            for _ in range(30):
                mid = (lo + hi) / 2
                if state(rows, load_g, mid, masses, limit, guess)["ratio"] >= 1:
                    hi = mid
                else:
                    lo = mid
                if hi - lo < 0.01:
                    break
            return hi
        prev = float(a)
    return None


def _thin(points, count=160):
    pick = np.unique(np.r_[np.linspace(0, len(points) - 1, min(len(points), count)).round().astype(int),
                           len(points) - 1])
    return points[pick].round(2).tolist()


def sequence(rows, mode, load_g, angle_deg, masses=None, limit=DEFAULT_STRAIN_LIMIT,
             frames=40, cap_g=20000.0):
    """Frames for a load ramp (0 -> break or cap) or an angle ramp (0 -> 90 or break).

    Each frame: load_g, angle_deg, points (x, y mm, y down), ratio, worst_mm.
    ``end`` says how the ramp stops: "break" or "limit" (cap or 90 degrees).
    """
    _check_limit(limit)
    if mode == "load":
        top = break_load(rows, angle_deg, masses, limit, cap_g)
        end = "break" if top is not None else "limit"
        top = cap_g if top is None else top
        values = [(top * i / frames, angle_deg) for i in range(frames + 1)]
    elif mode == "angle":
        top = break_angle(rows, load_g, masses, limit)
        end = "break" if top is not None else "limit"
        top = 90.0 if top is None else top
        values = [(load_g, top * i / frames) for i in range(frames + 1)]
    else:
        raise ValueError("Unknown mode")
    out, guess = [], None
    for load, angle in values:
        st = state(rows, load, angle, masses, limit, guess)
        guess = st["theta"]
        out.append(dict(load_g=float(load), angle_deg=float(angle), points=_thin(st["points"]),
                        ratio=st["ratio"], worst_mm=st["worst_mm"],
                        worst_xy=st["points"][int(np.searchsorted(st["station_mm"], st["worst_mm"]))].round(2).tolist()))
    return dict(frames=out, end=end, top=float(top), mode=mode, strain_limit=limit)
