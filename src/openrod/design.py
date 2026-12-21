"""From a manufacturing draft and explicit engineering inputs to a planar beam."""

import math

import numpy as np

from .assembly import accessories, add_mass, reinforcements
from .laminate import section, transformed
from .manufacturing import plan
from .motion import pose_driver
from .mechanics import Beam, simulate


def build(case, *, bare=False):
    d, c = case["design"], case["catalog"]
    _, _, hardware, _ = plan(d, c, pack=False)
    L = d["length_mm"]
    mesh = case["mesh_mm"]
    if not math.isfinite(mesh) or mesh <= 0:
        raise ValueError("Invalid element length")
    specs = []
    for ply in d["plies"]:
        mat = c["materials"][ply["material"]]
        m = mat["elastic"]
        if not m.get("basis"):
            raise ValueError("Document elastic property provenance")
        Q = transformed(
            m["E1_GPa"] * 1e9,
            m["E2_GPa"] * 1e9,
            m["G12_GPa"] * 1e9,
            m["nu12"],
            ply["angle_deg"],
        )
        specs.append((mat["cured_mm"] / 1000, Q, m["density"], ply["lap_mm"] / 1000))
    spans = reinforcements(case)
    breaks = sorted(
        {
            0,
            L,
            *(x for p in d["plies"] for x in p["span_mm"]),
            *(p["x_mm"] for p in hardware),
            *(edge for a, b, _ in spans for edge in (a, b)),
        }
    )
    x = np.concatenate(
        [[0.0]]
        + [
            np.linspace(a, b, math.ceil((b - a) / mesh) + 1)[1:]
            for a, b in zip(breaks, breaks[1:])
        ]
    )
    D, d1 = d["mandrel_mm"]
    rows = []
    correction = []
    for lo, hi in zip(x, x[1:]):
        mid = (lo + hi) / 2
        active = [
            s
            for p, s in zip(d["plies"], specs)
            if p["span_mm"][0] <= mid < p["span_mm"][1]
        ]
        if not active:
            raise ValueError("Uncovered shaft")
        r = (D + (d1 - D) * mid / L) / 2000
        # Linear taper implies linear mass per length within a constant stack.
        # Integrate mu*N_i*N_j exactly. Only the diagonal needs a correction.
        delta_r = (D - d1) * (hi - lo) / (2000 * L)
        delta_mu = 2 * math.pi * delta_r * sum(t * rho for t, _, rho, _ in active)
        correction.append(delta_mu * (hi - lo) / 12000)
        rows.append(
            dict(start_mm=lo, end_mm=hi, **section(r, active, case["shear_factor"]))
        )
        extra = 0.0 if bare else sum(ei for a, b, ei in spans if a <= mid < b)
        rows[-1]["blank_EI_Nm2"] = rows[-1]["EI_Nm2"]
        rows[-1]["extra_EI_Nm2"] = extra
        rows[-1]["EI_Nm2"] += extra
    cols = ["EA_N", "GA_N", "EI_Nm2", "mu_kg_m", "j_kg_m"]
    beam = Beam(np.diff(x) / 1000, *[np.array([r[k] for r in rows]) for k in cols])
    for i, shift in enumerate(correction):
        for dof in (3 * i, 3 * i + 1):
            beam.M[dof, dof] += shift
            beam.M[dof + 3, dof + 3] -= shift
    # Keep identical section boundaries for paired blank/assembly tests.
    if bare:
        return x, beam, rows, []
    for p in hardware:
        mass = p["mass_g"]
        if not isinstance(mass, (float, int)) or not math.isfinite(mass) or mass < 0:
            raise ValueError(f"Missing or invalid installed mass: {p['part']}")
        if p["kind"] == "seat":
            a, b = p["seat_start_mm"], p["seat_end_mm"]
            add_mass(beam.M, x, [dict(start_mm=a, end_mm=b, length_mm=b-a, extra_mass_g=mass)])
            continue
        i = int(np.searchsorted(x, p["x_mm"])) * 3
        beam.M[i : i + 2, i : i + 2] += np.eye(2) * mass / 1000
    add_mass(beam.M, x, accessories(case))
    return x, beam, rows, hardware


def evaluate(case, *, bare=False):
    x, beam, rows, parts = build(case, bare=bare)
    m = beam.M[1::3, 1::3]
    total = m.sum()
    q = np.zeros(beam.N)
    q[::3] = x / 1000
    K = beam.response(q)[1][3:, 3:]
    force = np.zeros(len(K))
    force[-2] = 1
    shape = np.r_[0.0, np.linalg.solve(K, force)[1::3]] * 1000
    # Largest eigenvalue of L^-1 M L^-T is 1/omega_min^2.
    chol = np.linalg.cholesky(K)
    y = np.linalg.solve(chol, beam.M[3:, 3:])
    f = 1 / (2 * np.pi * np.sqrt(np.linalg.eigvalsh(np.linalg.solve(chol, y.T))[-1]))
    pivot = case["balance_pivot_mm"]
    if not 0 <= pivot <= x[-1]:
        raise ValueError("Invalid pivot")
    arm = (x - pivot) / 1000
    swing = arm @ m @ arm + beam.M[2::3, 2::3].sum()
    summary = dict(
        mass_g=total * 1000,
        cg_mm=m.sum(0) @ x / total,
        frequency_hz=f,
        compliance_mm_N=shape[-1],
        swing_kg_m2=swing,
        torque_Nm=9.81 * m.sum(0) @ arm,
    )
    if not np.isfinite(list(summary.values())).all():
        raise ValueError("Nonfinite prediction")
    return summary, np.column_stack([x, shape]), rows


def cast(case, *, include_path=False, include_drive=False):
    x, beam, _, parts = build(case)
    p = case["motion"]
    mode = p["mode"]
    if mode not in ("lure", "fixed"):
        raise ValueError("Unknown line mode")
    guides = sorted(a["x_mm"] for a in parts if a["kind"] in ("guide", "tip"))
    if mode == "lure":
        if (
            not guides
            or guides[-1] != x[-1]
            or guides[0] <= 0
            or len(set(guides)) != len(guides)
        ):
            raise ValueError("Need distinct positive guide stations ending at tip")
        ids = np.r_[0, 3 * np.searchsorted(x, guides), beam.N]
    else:
        ids = np.array([beam.N - 3, beam.N])
    # 导环高度：catalog 里配件的 ring_height_mm 是导环中心到竿轴的距离（可选，缺省 0）。
    # motion.guide_side 为 below（纺车竿，导环在竿下方，默认）或 above（枪柄竿，导环在上方）。
    side = p.get("guide_side")
    side = "below" if side is None else side
    if side not in ("below", "above"):
        raise ValueError("guide_side must be below or above")
    sign = -1.0 if side == "below" else 1.0
    height = {}
    for a in parts:
        if a["kind"] in ("guide", "tip"):
            h = case["catalog"]["parts"][a["part"]].get("ring_height_mm")
            h = 0 if h is None else h
            if isinstance(h, bool) or not isinstance(h, (int, float)) or not math.isfinite(h) or h < 0:
                raise ValueError("ring_height_mm must be a non-negative number")
            height[a["x_mm"]] = h
    offsets = None
    start_mm, start_off = 0.0, 0.0
    if mode == "lure":
        # 渔轮出线点（可选）：轮座配件的 reel_height_mm 是线杯出线点到竿轴的距离。
        # 给出时线从轮座中心那一点、偏离竿轴这个高度处出发，而不是从竿底沿竿轴出发。
        reels = []
        for a in parts:
            if a["kind"] == "seat":
                # 不填（None）= 不启用；0 = 从轮座中心、竿轴线上出线；正数 = 偏离竿轴这个高度
                h = case["catalog"]["parts"][a["part"]].get("reel_height_mm")
                if h is None:
                    continue
                if isinstance(h, bool) or not isinstance(h, (int, float)) or not math.isfinite(h) or h < 0:
                    raise ValueError("reel_height_mm must be a non-negative number")
                reels.append((a["x_mm"], h))
        if len(reels) > 1:
            raise ValueError("Only one reel seat may set reel_height_mm")
        if reels:
            start_mm, h = reels[0]
            if not 0 <= start_mm < guides[0]:
                raise ValueError("Reel seat must lie below the first guide")
            start_off = sign * h / 1000
            ids[0] = 3 * np.searchsorted(x, start_mm)
        if any(height.values()) or reels:
            offsets = np.r_[start_off, [sign * height[g] / 1000 for g in guides], 0.0]
    T = p["stroke_s"]
    stroke = np.deg2rad(p["stroke_deg"])

    def grip(t):
        u = min(1, t / T)
        return np.array(
            [
                [0, 0, np.pi / 2 - stroke * u**3 * (10 - 15 * u + 6 * u * u)],
                [0, 0, -stroke * 30 * u * u * (1 - u) ** 2 / T],
                [0, 0, -stroke * 60 * u * (1 - u) * (1 - 2 * u) / T**2],
            ]
        )

    rest = p["drop_m"] + (x[-1] / 1000 if mode == "lure" else 0)
    if offsets is not None:
        # 有导环高度时，竿内那段线是折线，比竿长略长；原长按竖直初态的实际路径算，避免初始额外拉伸
        pts = np.column_stack([-offsets[:-1], np.r_[start_mm, guides] / 1000])
        rest = p["drop_m"] + np.linalg.norm(np.diff(pts, axis=0), axis=1).sum()
    # 鱼线二选一：line_EA_N（拉伸刚度 EA，N，随放线变软）或 line_N_m（常刚度 N/m）
    line_EA = p.get("line_EA_N")
    if line_EA is not None:
        if isinstance(line_EA, bool) or not isinstance(line_EA, (int, float)) \
                or not math.isfinite(line_EA) or line_EA <= 0:
            raise ValueError("Invalid motion: line_EA_N")
        line_k = 0.0
    else:
        line_k = p["line_N_m"]
        if isinstance(line_k, bool) or not isinstance(line_k, (int, float)) or line_k <= 0:
            raise ValueError("Invalid motion: line_N_m")
    if (
        min(
            T,
            p["drop_m"],
            p["payload_g"],
            p["dt_s"],
            p["end_s"],
            p["spool_g"],
        )
        <= 0
        or p["brake"] < 0
    ):
        raise ValueError("Invalid motion")
    # 竿身材料阻尼（可选）：rod_damping_ratio 是一阶模态阻尼比 ζ₁（实测自由衰减得到），
    # 换成刚度比例阻尼的时间常数 tau = 2ζ₁/ω₁，ω₁ 取竿底固支的一阶频率。高阶模态阻尼按频率成正比增大。
    tau = None
    if p.get("rod_damping_ratio") is not None:
        zeta = p["rod_damping_ratio"]
        if isinstance(zeta, bool) or not isinstance(zeta, (int, float)) or not math.isfinite(zeta) \
                or not 0 <= zeta < 1:
            raise ValueError("rod_damping_ratio must be in [0, 1)")
        if zeta:
            tau = 2 * zeta / (2 * np.pi * evaluate(case)[0]["frequency_hz"])
    result = simulate(
        beam,
        p["payload_g"] / 1000,
        ids,
        rest,
        line_k,
        p["spool_g"] / 1000,
        p["brake"],
        p["release_s"] if mode == "lure" else np.inf,
        pose_driver(p) if "poses" in p else grip,
        dt=p["dt_s"],
        end=p["end_s"],
        include_drive=include_drive,
        line_EA=line_EA,
        guide_offsets=offsets,
        rod_damping_s=tau,
    )
    if include_path:
        # 线经过的节点编号，以及每个点沿截面法向的偏置（m，导环高度；无偏置时为 0）
        line_offsets = np.zeros(len(ids) - 1) if offsets is None else np.asarray(offsets[:-1])
        return (*result, ids[:-1] // 3, line_offsets)
    return result


def tip_bend(rows, force_n, nodal_mass_kg=None, *, angle_deg=0.0):
    """Inextensible planar cantilever, fixed downward dead load and optional nodal gravity.

    The butt is clamped at ``angle_deg`` above horizontal (0 = horizontal,
    90 = vertical). Returns node coordinates in mm, x forward, y DOWN.
    See ``bend_state`` for strains.
    """
    return bend_state(rows, force_n, nodal_mass_kg, angle_deg=angle_deg)["points"]


def bend_state(rows, force_n, nodal_mass_kg=None, *, angle_deg=0.0, guess=None):
    """Large-deflection static bend with link angles, curvature and fibre strain.

    Piecewise constant EI. Midpoint link angles, with half-link bending
    compliances in series. Newton steps use a tridiagonal tangent. Angles are
    measured downward from horizontal, so the butt link starts at -angle.
    Returned ``strain`` is the bending strain at the outer fibre of each joint
    (curvature x outer radius, the larger tube of the two neighbours), and
    ``station_mm`` its arc length from the butt. ``guess`` is a previous
    ``theta`` for continuation.
    """
    if not math.isfinite(force_n) or force_n < 0:
        raise ValueError("Invalid tip force")
    if not (isinstance(angle_deg, (int, float)) and math.isfinite(angle_deg) and 0 <= angle_deg <= 90):
        raise ValueError("Invalid butt angle")
    weights = np.zeros(len(rows)+1) if nodal_mass_kg is None else np.asarray(nodal_mass_kg)*9.81
    if weights.shape != (len(rows)+1,) or not np.all(np.isfinite(weights) & (weights >= 0)):
        raise ValueError("Invalid nodal mass")
    downstream = weights[::-1].cumsum()[::-1][1:]
    lengths, compliance, forces, radius = [], [], [], []
    for row, weight in zip(rows, downstream):
        length = row["end_mm"] - row["start_mm"]
        if not (length > 0 and row["EI_Nm2"] > 0):
            raise ValueError("Section lengths and EI must be positive")
        count = max(1, math.ceil(length / 2.5))
        forces.extend([force_n + weight] * count)
        lengths.extend([length / count] * count)
        compliance.extend([length / count / 1000 / row["EI_Nm2"]] * count)
        radius.extend([row.get("od_mm", 0.0) / 2000] * count)
    ds = np.asarray(lengths)
    c = np.asarray(compliance)
    if not (np.all(ds > 0) and np.all(np.isfinite(c)) and np.all(c > 0)):
        raise ValueError("Section lengths and EI must be positive")
    k = 2 / (c + np.r_[0, c[:-1]])
    load = np.asarray(forces) * ds / 1000
    base = -math.radians(angle_deg)
    s_mid = np.cumsum(ds) - ds / 2
    if guess is not None and len(guess) == len(ds):
        theta = np.clip(np.asarray(guess, float), base, np.pi / 2)
    else:
        # A slight forward bow picks the forward branch when the butt is
        # vertical and the straight rod is an (unstable) equilibrium.
        theta = base + 1e-3 * s_mid / s_mid[-1]
    def energy(th):
        jump = th - np.r_[base, th[:-1]]
        return 0.5 * np.dot(k, jump * jump) - np.dot(load, np.sin(th))

    def factor(diag, off):
        """LDL^T of a symmetric tridiagonal matrix; None if not positive definite."""
        d = diag.copy()
        for i in range(1, len(d)):
            if d[i-1] <= 0:
                return None
            d[i] -= off[i] ** 2 / d[i-1]
        return d if d[-1] > 0 else None

    def solve_tri(d, off, rhs):
        y = rhs.copy()
        for i in range(1, len(y)):
            y[i] -= off[i] / d[i-1] * y[i-1]
        y[-1] /= d[-1]
        for i in range(len(y)-2, -1, -1):
            y[i] = (y[i] - off[i+1] * y[i+1]) / d[i]
        return y

    # Minimise the potential energy with a Newton method: shift the Hessian
    # until it is positive definite, then backtrack on the energy. A stationary
    # point with an indefinite Hessian (for example the straight vertical rod
    # above its buckling load) is unstable, so nudge it forward and go on.
    off = np.r_[0, -k[1:]]
    scale = float(max(np.max(k), np.max(load), 1e-12))
    boost = 0.0   # extra Hessian shift after a failed line search
    for it in range(400):
        moment = k * (theta - np.r_[base, theta[:-1]])
        rhs = load * np.cos(theta) - moment + np.r_[moment[1:], 0]   # -dV/dtheta
        diag = k + np.r_[k[1:], 0] + load * np.sin(theta)
        if not np.all(np.isfinite(rhs)) or not np.all(np.isfinite(diag)):
            raise ValueError("静载平衡未收敛")
        shift = boost
        d = factor(diag + shift, off)
        tries = 0
        while d is None:
            shift = max(2 * shift, 1e-8 * scale)
            d = factor(diag + shift, off)
            tries += 1
            if tries > 200:
                raise ValueError("静载平衡未收敛")
        step = solve_tri(d, off, rhs)
        if shift == 0 and np.max(np.abs(step)) < 1e-9:
            break
        if np.max(np.abs(step)) < 1e-12:
            # Stationary but unstable: push towards the forward bend.
            theta = np.clip(theta + 1e-2 * s_mid / s_mid[-1], base, np.pi / 2)
            boost = 0.0
            continue
        e0, t, accepted = energy(theta), 1.0, False
        while t > 1e-6:
            trial = np.clip(theta + t * step, base, np.pi / 2)
            if energy(trial) <= e0 + 1e-14 * abs(e0):
                accepted = True
                break
            t /= 2
        if accepted:
            theta = trial
            boost = 0.0 if boost < 1e-10 * scale else boost / 10
        else:
            # No descent along this step: stiffen the model Hessian and retry.
            boost = max(10 * boost, 1e-6 * scale)
            if boost > 1e12 * scale:
                raise ValueError("静载平衡未收敛")
    else:
        raise ValueError("静载平衡未收敛")
    xy = np.column_stack((ds * np.cos(theta), ds * np.sin(theta)))
    # Joint moment from the series half-link springs; the outer-fibre strain
    # on each side is M r / EI, and the joint reports the larger side.
    jump = theta - np.r_[base, theta[:-1]]
    moment = k * jump
    EI = ds / 1000 / c
    r = np.asarray(radius)
    flex = r / EI
    side = np.maximum(flex, np.r_[flex[0], flex[:-1]])
    gap = (ds + np.r_[0, ds[:-1]]) / 2000
    gap[0] = ds[0] / 2000
    kappa = jump / gap
    return dict(
        points=np.vstack(([0., 0.], xy.cumsum(axis=0))),
        theta=theta,
        station_mm=np.r_[0, np.cumsum(ds)[:-1]],
        curvature=kappa,
        strain=np.abs(moment) * side,
    )
