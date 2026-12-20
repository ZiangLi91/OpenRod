"""Planar large rotation beam + massless elastic line. SI, y up, angles CCW.
Nodes (x,y,theta), payload (x,y), spool payout s. All positions absolute.
"""

import numpy as np


def basis(q):
    u = np.stack([np.cos(q), np.sin(q)], -1)
    return u, np.stack([-u[..., 1], u[..., 0]], -1)


class Beam:
    def __init__(self, h, EA, GA, EI, mu, j):
        h = np.asarray(h, float)
        self.h = h
        n = len(h)
        self.N = 3 * (n + 1)
        self.ids = 3 * np.arange(n)[:, None] + np.arange(6)
        self.G = np.array([[-1, 0, 0, 1, 0, 0], [0, -1, 0, 0, 1, 0]]) / h[:, None, None]
        self.b = np.array([0, 0, 0.5, 0, 0, 0.5])
        self.c = np.array([0, 0, -1, 0, 0, 1]) / h[:, None]
        self.W = np.stack([EA * h, GA * h, EI * h], 1)
        self.M = self.assemble(
            np.kron(
                np.array([[2, 1], [1, 2]]),
                np.stack([mu * h, mu * h, j * h], 1)[:, :, None] * np.eye(3),
            )
            / 6
        )

    def assemble(self, B):
        K = np.zeros((self.N, self.N))
        np.add.at(K, (self.ids[:, :, None], self.ids[:, None, :]), B)
        return K

    def response(self, q):
        z = q[self.ids]
        b, c = self.b, self.c
        u, v = basis(z @ b)
        U, V = (np.einsum("ni,nij->nj", a, self.G) for a in (u, v))
        p = (U * z).sum(1)
        r = (V * z).sum(1)
        B = np.stack([U + r[:, None] * b, V - p[:, None] * b, c], 1)
        strain = np.stack([p - 1, r, (z * c).sum(1)], 1)
        S = self.W * strain
        F = np.bincount(self.ids.ravel(), (B * S[:, :, None]).sum(1).ravel())
        H = (V * S[:, 0, None] - U * S[:, 1, None])[:, :, None] * b
        K = (
            B.transpose(0, 2, 1) @ (self.W[:, :, None] * B)
            + H
            + H.transpose(0, 2, 1)
            - (p * S[:, 0] + r * S[:, 1])[:, None, None] * np.outer(b, b)
        )
        return F, self.assemble(K), 0.5 * (strain * S).sum(), strain[:, 2]


def cable(q, ids, rest, k):
    """Line potential k/2 * positive_part(path_length - rest - payout)^2."""
    P = q[ids[:, None] + np.arange(2)]
    d = np.diff(P, axis=0)
    l = np.linalg.norm(d, axis=1)
    if min(l) < 1e-9:
        raise ValueError("coincident guides")
    e = l.sum() - rest - q[-1]
    H = np.zeros((len(q), len(q)))
    g = np.zeros_like(q)
    if e <= 0:
        return g, H, 0.0, 0.0
    u = d / l[:, None]
    g[-1] = -1
    for idx, sign in [(ids[:-1], -1), (ids[1:], 1)]:
        g[idx] += sign * u[:, 0]
        g[idx + 1] += sign * u[:, 1]
    D = (np.eye(2) - u[:, :, None] * u[:, None, :]) / l[:, None, None]
    for a, b, s in [(0, 0, 1), (1, 1, 1), (0, 1, -1), (1, 0, -1)]:
        i = ids[a : a + len(l), None] + np.arange(2)
        j = ids[b : b + len(l), None] + np.arange(2)
        H[i[:, :, None], j[:, None, :]] += s * D
    return k * e * g, k * (e * H + np.outer(g, g)), 0.5 * k * e**2, k * e


def example(kind, n):
    # Synthetic inputs for software tests only. Four guide spans for lure.
    if n <= 0 or n % 4 or kind not in ("lure", "fixed"):
        raise ValueError("Use lure or fixed and a positive multiple of four elements")
    L, m, drop, base, tip, stroke, T, unlock = (
        (2.1, 0.012, 0.55, 0.012, 0.0022, 0.95, 0.25, 0.18)
        if kind == "lure"
        else (4.5, 0.003, 3.7, 0.018, 0.0018, 0.48, 0.42, np.inf)
    )
    h = np.full(n, L / n)
    D = np.linspace(base, tip, n + 1)
    D = (D[1:] + D[:-1]) / 2
    d = 0.81 * D
    A = np.pi * (D**2 - d**2) / 4
    I = np.pi * (D**4 - d**4) / 64
    beam = Beam(h, 90e9 * A, 5e9 * A, 90e9 * I, 1550 * A, 1550 * I)
    ids = (
        np.r_[np.arange(0, n + 1, n // 4) * 3, beam.N]
        if kind == "lure"
        else np.array([beam.N - 3, beam.N])
    )

    def grip(t):
        x = min(1, t / T)
        f = 10 * x**3 - 15 * x**4 + 6 * x**5
        return np.array(
            [
                [0, 0, np.pi / 2 - stroke * f],
                [0, 0, -stroke * 30 * x * x * (1 - x) ** 2 / T],
                [0, 0, -stroke * 60 * x * (1 - x) * (1 - 2 * x) / T**2],
            ]
        )

    return (
        beam,
        m,
        ids,
        drop + (L if kind == "lure" else 0),
        100.0,
        0.003,
        0.006,
        unlock,
        grip,
    )


def simulate(
    beam,
    m,
    ids,
    rest,
    k,
    spool_mass,
    brake,
    unlock,
    grip,
    dt=0.00025,
    end=0.6,
    alpha=0.15,
    *, include_drive=False,
):
    # HHT with positive alpha convention; alpha=0 gives Newmark.
    beta = (1 + alpha) ** 2 / 4
    gamma = 0.5 + alpha
    # Bilateral spool rotation once unlocked, equivalent inertia J/r^2.
    N = beam.N
    M = np.zeros((N + 3, N + 3))
    M[:N, :N] = beam.M
    M[N:, N:] = np.diag([m, m, spool_mass])
    g = np.zeros(N + 3)
    g[1::3] = -9.81
    load = M @ g
    L = sum(beam.h)
    q = np.zeros(N + 3)
    q[1:N:3] = np.r_[0, beam.h.cumsum()]
    q[2:N:3] = np.pi / 2
    q[-2] = L - (rest - (L if ids[0] == 0 else 0)) - m * 9.81 / k
    v = q * 0
    acc = q * 0

    def forces(z):
        f, H, U, ten = cable(z, ids, rest, k)
        F, K, E, curv = beam.response(z[:N])
        f[:N] += F
        H[:N, :N] += K
        return f - load, H, E + U - load @ z, ten, curv

    if np.isfinite(unlock) and abs(round(unlock / dt) * dt - unlock) > 1e-10:
        raise ValueError("align unlock to step")
    rows = []
    states = []
    drive = []
    work = loss = power = last = 0.0
    old = np.zeros_like(q)
    for i in range(round(end / dt) + 1):
        t = i * dt
        free = slice(3, None if t > unlock + 1e-12 else -1)
        if i:
            pred = q + dt * v + dt**2 * (0.5 - beta) * acc
            vp = v + dt * (1 - gamma) * acc
            q = pred.copy()
        q[:3], vg, ag = grip(t)
        for _ in range(24):
            if i:
                acc = (q - pred) / (beta * dt**2)
                v = vp + dt * gamma * acc
                v[:3], acc[:3] = vg, ag
            f, H, U, ten, curv = forces(q)
            f[-1] += brake * v[-1]
            R = M @ acc + ((1 - alpha) * f + alpha * old if i else f)
            if np.max(abs(R[free])) < 1e-7:
                break
            if i:
                H[-1, -1] += gamma * brake / (dt * beta)
                H = (1 - alpha) * H + M / (dt**2 * beta)
            q[free] -= np.linalg.solve(H[free, free], R[free])
        else:
            raise ArithmeticError((i, t, np.max(abs(R[free]))))
        if abs(t - unlock) < 1e-12:
            acc[-1] = ten / spool_mass
        old = f.copy()
        # Instantaneous applied load at the prescribed butt, including inertia.
        reaction = (M @ acc + f)[:3]
        p = reaction @ vg
        if i:
            work += dt * (power + p) / 2
            loss += dt * brake * (last**2 + v[-1] ** 2) / 2
        power, last = p, v[-1]
        energy = U + 0.5 * v @ M @ v
        if not i:
            E0 = energy
        rows.append(
            [
                t,
                *q[N - 3 : N - 1],
                *q[N : N + 2],
                np.linalg.norm(v[N : N + 2]),
                ten,
                q[-1],
                max(abs(curv)),
                work,
                loss,
                energy - E0 - work + loss,
            ]
        )
        if include_drive:
            drive.append([t, *reaction, p, work, *vg])
        states.append(q.copy())
    if include_drive:
        return np.array(rows), np.array(states), np.array(drive)
    return np.array(rows), np.array(states)
