"""Material-saving layout of cut pieces on a prepreg roll.

Pieces keep their fibre direction along the roll (+X). Each piece may be
placed as cut or turned 180 degrees, which leaves the fibre axis unchanged;
mirroring is never used because it would flip a +45 ply into -45.

The method is a left-justified skyline on a row grid across the roll width.
Every piece is described row by row by the exact x-range it occupies inside
each row band (polygon clipped to the band), grown by the cutting gap. A
piece slides in from the far end of the roll until it touches what is
already placed, so the slanted edges of tapered and bias-cut pieces interlock
with their neighbours instead of each piece claiming its whole bounding box.
Several piece orders are tried and the shortest layout is kept.
"""

import math

import numpy as np


def _clip_band(poly, y0, y1):
    """x-range of the polygon inside the horizontal band y0 <= y <= y1, or None."""
    def clip(points, keep, cut):
        out = []
        n = len(points)
        for i in range(n):
            p, q = points[i], points[(i + 1) % n]
            kp, kq = keep(p), keep(q)
            if kp:
                out.append(p)
            if kp != kq:
                out.append(cut(p, q))
        return out

    def at(y):
        return lambda p, q: (p[0] + (q[0] - p[0]) * (y - p[1]) / (q[1] - p[1]), y)

    pts = [tuple(p) for p in poly]
    pts = clip(pts, lambda p: p[1] >= y0, at(y0))
    if not pts:
        return None
    pts = clip(pts, lambda p: p[1] <= y1, at(y1))
    if not pts:
        return None
    xs = [p[0] for p in pts]
    return min(xs), max(xs)


def profile(poly, res):
    """Row extents (left, right) of a polygon whose min corner is at the origin."""
    h = poly[:, 1].max()
    rows = max(1, math.ceil(h / res - 1e-9))
    left = np.full(rows, np.inf)
    right = np.full(rows, -np.inf)
    for r in range(rows):
        band = _clip_band(poly, r * res, min((r + 1) * res, h))
        if band is not None:
            left[r], right[r] = band
    return left, right


def _grow(left, right, gap, res):
    """Dilate row extents by half the cutting gap: gap/2 in x, whole rows in y.

    Both neighbours are dilated, so together they keep at least ``gap`` apart.
    """
    g = math.ceil(gap / 2 / res - 1e-9)
    n = len(left)
    L = np.full(n + 2 * g, np.inf)
    R = np.full(n + 2 * g, -np.inf)
    for d in range(-g, g + 1):
        L[g + d: g + d + n] = np.minimum(L[g + d: g + d + n], left)
        R[g + d: g + d + n] = np.maximum(R[g + d: g + d + n], right)
    return L - gap / 2, R + gap / 2, g


def turned(poly):
    """The piece turned 180 degrees about its bounding box centre."""
    return poly.max(axis=0) - poly


def skyline(pieces, width, edge, gap, *, res=1.0, orders=None, rules=("end", "left")):
    """Place pieces (polygons, min corner at origin) on a roll ``width`` wide.

    Returns (length, placements) with placements[i] = (x, y, turned) for
    piece i, x and y of its min corner. Rows within ``edge`` of either roll
    edge stay empty.
    """
    usable = width - 2 * edge
    rows = math.ceil(usable / res - 1e-9)     # the last row may be a partial band
    if rows <= 0:
        raise ValueError("Roll narrower than its edge margins")
    shapes, cache = [], {}
    for poly in pieces:
        key = id(poly)      # copies of one piece share the same array
        if key not in cache:
            opts = []
            for flip in (False, True):
                p = turned(poly) if flip else poly
                left, right = profile(p, res)
                L, R, g = _grow(left, right, gap, res)
                opts.append((flip, L, R, g, p))
            cache[key] = opts
        shapes.append(cache[key])
    if orders is None:
        area = [0.5 * abs(np.dot(p[:, 0], np.roll(p[:, 1], 1)) - np.dot(p[:, 1], np.roll(p[:, 0], 1)))
                for p in pieces]
        feed = [p[:, 0].max() for p in pieces]
        span = [p[:, 1].max() for p in pieces]
        idx = range(len(pieces))
        orders = [sorted(idx, key=lambda i: -area[i]), sorted(idx, key=lambda i: -feed[i]),
                  sorted(idx, key=lambda i: -span[i])]
    best = None
    for order in orders:
        for rule in rules:
            run = _run(shapes, order, rows, rule, usable, res)
            if run is None:
                continue
            length, place = run
            place = [(x, edge + y0 * res, f) for x, y0, f in place]
            if best is None or length < best[0]:
                best = (length, place)
    if best is None:
        raise ValueError("A piece is wider than the usable roll width")
    return best


def _run(shapes, order, rows, rule, usable, res):
    """One greedy pass. rule "end": smallest right end; "left": leftmost, then lowest."""
    front = np.full(rows, -np.inf)  # rightmost occupied x per row, half gap included
    place = [None] * len(shapes)
    length = 0.0
    for i in order:
        choice = None
        for flip, L, R, g, p in shapes[i]:
            n = len(L)
            body = n - 2 * g
            if body > rows:
                continue
            # Pad the front so grown rows may hang over the edge margins (they are only gap).
            pad = np.r_[np.full(g, -np.inf), front, np.full(g, -np.inf)]
            win = np.lib.stride_tricks.sliding_window_view(pad, n)       # (positions, n)
            Lf = np.where(np.isfinite(L), L, np.inf)
            x = np.max(win - Lf, axis=1)
            x = np.maximum(np.where(np.isfinite(x), x, 0.0), 0.0)
            Rf = np.where(np.isfinite(R), R, -np.inf)
            end = x + np.max(Rf)
            key = end + 1e-6 * x if rule == "end" else x + 1e-9 * np.arange(len(x))
            # True height check: the piece's top must stay inside the usable width.
            fits = np.arange(len(x)) * res + p[:, 1].max() <= usable + 1e-9
            if not fits.any():
                continue
            key = np.where(fits, key, np.inf)
            j = int(np.argmin(key))
            cand = (float(key[j]), flip, float(x[j]), j, L, R, g, p)
            if choice is None or cand[0] < choice[0]:
                choice = cand
        if choice is None:
            return None
        _, flip, x, y0, L, R, g, p = choice
        n = len(L)
        lo, hi = max(0, y0 - g), min(rows, y0 - g + n)
        seg = R[lo - (y0 - g): hi - (y0 - g)]
        ok = np.isfinite(seg)
        front[lo:hi][ok] = np.maximum(front[lo:hi][ok], x + seg[ok])
        place[i] = (x, y0, flip)
        length = max(length, x + p[:, 0].max())
    return length, place


def boxes(pieces, width, edge, gap):
    """The previous method: bottom-left packing of bounding boxes, no turning."""
    placed = []
    out = [None] * len(pieces)
    for i in sorted(range(len(pieces)), key=lambda i: -pieces[i][:, 0].max()):
        w, h = pieces[i].max(axis=0)
        cands = []
        for x in [0] + [b[2] + gap for b in placed]:
            for y in [edge] + [b[3] + gap for b in placed]:
                if y + h > width - edge + 1e-8:
                    continue
                if all(x >= r + gap or y >= t + gap or x + w + gap <= l or y + h + gap <= b
                       for l, b, r, t in placed):
                    cands.append((x, y))
        x, y = min(cands)
        out[i] = (x, y, False)
        placed.append((x, y, x + w, y + h))
    return max(b[2] for b in placed), out


def polygon_area(p):
    return 0.5 * abs(np.dot(p[:, 0], np.roll(p[:, 1], 1)) - np.dot(p[:, 1], np.roll(p[:, 0], 1)))
