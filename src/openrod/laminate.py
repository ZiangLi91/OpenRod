"""Plane stress (engineering shear), SI units. z increases outwards."""

import math

import numpy as np


def transformed(E1, E2, G12, nu12, angle):
    if (
        min(E1, E2, G12) <= 0
        or not np.isfinite([E1, E2, G12, nu12, angle]).all()
        or nu12**2 * E2 >= E1
    ):
        raise ValueError("Unstable plane stress properties")
    compliance = np.array(
        [[1 / E1, -nu12 / E1, 0], [-nu12 / E1, 1 / E2, 0], [0, 0, 1 / G12]]
    )
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    T = np.array(
        [
            [c * c, s * s, c * s],
            [s * s, c * c, -c * s],
            [-2 * c * s, 2 * c * s, c * c - s * s],
        ]
    )
    return T.T @ np.linalg.solve(compliance, T)


def abd(t, Q):
    """Laminate matrices about the wall mid-plane, inside ply first."""
    z = np.r_[0.0, np.cumsum(t)] - np.sum(t) / 2
    return tuple(np.einsum("i,ijk->jk", np.diff(z**k) / k, Q) for k in (1, 2, 3))


def section(radius, stack, shear_factor):
    """Concentric ring approximation with common generalized strain modes."""
    t, Q, rho, lap = zip(*stack)
    if not (
        radius > 0
        and 0 < shear_factor <= 1
        and min(t) > 0
        and min(rho) > 0
        and min(lap) >= 0
    ):
        raise ValueError("Invalid section")
    r = radius + np.r_[0.0, np.cumsum(t)]
    area = math.pi * np.diff(r**2)
    inertia = math.pi / 4 * np.diff(r**4)
    # Overlap adds mass only, smeared on the ply midsurface.
    extra = np.multiply(lap, t)
    mu = np.dot(rho, area + extra)
    j = np.dot(rho, inertia + extra * ((r[1:] + r[:-1]) / 2) ** 2 / 2)

    def relaxed(weights):
        C = np.einsum("i,ijk->jk", weights, Q)
        return 1 / np.diag(np.linalg.inv(C))

    EA, _, GA = relaxed(area)
    EI, _, GJ = relaxed(inertia)
    return dict(
        EA_N=EA,
        GA_N=GA * shear_factor,
        EI_Nm2=EI,
        GJ_Nm2=2 * GJ,
        mu_kg_m=mu,
        j_kg_m=j,
        od_mm=2000 * r[-1],
        abd=np.array(abd(t, Q)),
    )
