"""From a manufacturing draft and explicit engineering inputs to a planar beam."""

import math

import numpy as np

from .laminate import section, transformed
from .manufacturing import plan
from .mechanics import Beam, simulate


def build(case):
    d, c = case["design"], case["catalog"]
    _, _, hardware, _ = plan(d, c)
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
    breaks = sorted(
        {
            0,
            L,
            *(x for p in d["plies"] for x in p["span_mm"]),
            *(p["x_mm"] for p in hardware),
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
    cols = ["EA_N", "GA_N", "EI_Nm2", "mu_kg_m", "j_kg_m"]
    beam = Beam(np.diff(x) / 1000, *[np.array([r[k] for r in rows]) for k in cols])
    for i, shift in enumerate(correction):
        for dof in (3 * i, 3 * i + 1):
            beam.M[dof, dof] += shift
            beam.M[dof + 3, dof + 3] -= shift
    for p in hardware:
        mass = p["mass_g"]
        if not isinstance(mass, (float, int)) or not math.isfinite(mass) or mass < 0:
            raise ValueError(f"Missing or invalid installed mass: {p['part']}")
        i = int(np.searchsorted(x, p["x_mm"])) * 3
        beam.M[i : i + 2, i : i + 2] += np.eye(2) * mass / 1000
    return x, beam, rows, hardware


def evaluate(case):
    x, beam, rows, parts = build(case)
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


def cast(case):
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
    if (
        min(
            T,
            p["drop_m"],
            p["line_N_m"],
            p["payload_g"],
            p["dt_s"],
            p["end_s"],
            p["spool_g"],
        )
        <= 0
        or p["brake"] < 0
    ):
        raise ValueError("Invalid motion")
    return simulate(
        beam,
        p["payload_g"] / 1000,
        ids,
        rest,
        p["line_N_m"],
        p["spool_g"] / 1000,
        p["brake"],
        p["release_s"] if mode == "lure" else np.inf,
        grip,
        dt=p["dt_s"],
        end=p["end_s"],
    )
