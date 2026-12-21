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


def _first_crossing(ratio, xs):
    """Smallest x in [xs[0], xs[-1]] with ratio(x) >= 1, or None.

    Scan the samples; between samples, also look inside every local maximum
    (golden-section search) so that a narrow peak above 1 is not skipped.
    Then bisect the first bracket that crosses.
    """
    def bisect(lo, hi):
        for _ in range(50):
            mid = (lo + hi) / 2
            if ratio(mid) >= 1:
                hi = mid
            else:
                lo = mid
            if hi - lo < 1e-6 * max(1.0, abs(hi)):
                break
        return hi

    def peak(a, b):
        g = (math.sqrt(5) - 1) / 2
        c, d = b - g * (b - a), a + g * (b - a)
        fc, fd = ratio(c), ratio(d)
        for _ in range(40):
            if fc >= 1:
                return c, fc
            if fd >= 1:
                return d, fd
            if fc > fd:
                b, d, fd = d, c, fc
                c = b - g * (b - a)
                fc = ratio(c)
            else:
                a, c, fc = c, d, fd
                d = a + g * (b - a)
                fd = ratio(d)
            if b - a < 1e-6 * max(1.0, abs(b)):
                break
        return (c, fc) if fc > fd else (d, fd)

    vals = []
    for i, x in enumerate(xs):
        r = ratio(x)
        if r >= 1:
            if i == 0:
                return float(x)
            # A hidden earlier peak between the last two samples?
            if i >= 2 and vals[-2] < vals[-1]:
                px, pr = peak(xs[i - 2], xs[i - 1] + (x - xs[i - 1]) * 0.999)
                if pr >= 1 and px < xs[i - 1]:
                    return bisect(xs[i - 2], px)
            return bisect(xs[i - 1], x)
        vals.append(r)
        if i >= 2 and vals[-3] < vals[-2] > vals[-1]:
            px, pr = peak(xs[i - 2], x)
            if pr >= 1:
                return bisect(xs[i - 2], px)
    return None


def break_load(rows, angle_deg, masses=None, limit=DEFAULT_STRAIN_LIMIT, cap_g=20000.0, samples=60):
    """Smallest tip load (g) that reaches the strain limit, or None up to ``cap_g``.

    0.0 if the rod already exceeds the limit under its own weight. The peak
    strain need not grow monotonically with load (the worst section moves as
    the tip curls over), so the search scans and checks local maxima.
    """
    _check_limit(limit)
    guess = {"theta": None}

    def ratio(g):
        st = state(rows, float(g), angle_deg, masses, limit, guess["theta"])
        guess["theta"] = st["theta"]
        return st["ratio"]

    xs = [0.0] + list(cap_g * np.linspace(0, 1, samples + 1)[1:] ** 2)
    return _first_crossing(ratio, xs)


def break_angle(rows, load_g, masses=None, limit=DEFAULT_STRAIN_LIMIT, samples=46):
    """Smallest butt angle (deg, 0-90) at which ``load_g`` reaches the limit, or None."""
    _check_limit(limit)
    guess = {"theta": None}

    def ratio(a):
        st = state(rows, load_g, float(a), masses, limit, guess["theta"])
        guess["theta"] = st["theta"]
        return st["ratio"]

    return _first_crossing(ratio, list(np.linspace(0, 90, samples)))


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
