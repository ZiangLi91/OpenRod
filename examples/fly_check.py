"""Wang & Wereley (2011) forward cast. SI. Python 3 + numpy."""

from pathlib import Path

import numpy as np

root = Path(__file__).resolve().parent
L = 2.69
a = np.deg2rad(100000)
ts = (6 * 55 / 100000) ** (1 / 3)


def angle(t):
    return (
        np.deg2rad(75)
        + a * min(t, ts) ** 3 / 6
        + a * ts**2 / 2 * 0.03 * (1 - np.exp(-max(t - ts, 0) / 0.03))
    )


def basis(q):
    u = np.stack([np.cos(q), np.sin(q)], -1)
    return u, np.stack([-u[..., 1], u[..., 0]], -1)


def rod(n=24, dt=0.0001, eta=None):
    # 2-node planar Reissner elements, one-point internal forces
    h = L / n
    x = (np.arange(n) + 0.5) * h
    j = np.searchsorted([0.886, 1.754], x)
    f = (x - np.array([0, 0.886, 1.754])[j]) / np.array([0.9398, 0.93823, 0.93663])[j]
    D, d = (
        np.array([[10.97, 9.14], [9.20, 7.72], [6.10, 4.72]])[j] * (1 - f[:, None])
        + np.array([[7.29, 5.49], [4.25, 3.01], [1.68, 0.76]])[j] * f[:, None]
    ).T * 0.001
    E = np.array([97.6, 112.4, 147])[j] * 1e9
    A = np.pi * (D**2 - d**2) / 4
    I = np.pi * (D**4 - d**4) / 64
    N = 3 * (n + 1)
    idx = 3 * np.arange(n)[:, None] + np.arange(6)

    def assemble(B):
        K = np.zeros((N, N))
        np.add.at(K, (idx[:, :, None], idx[:, None, :]), B)
        return K

    M = assemble(
        np.kron(
            np.array([[2, 1], [1, 2]]), np.stack([A, A, I], 1)[:, :, None] * np.eye(3)
        )
        * 1600
        * h
        / 6
    )
    G = np.array([[-1, 0, 0, 1, 0, 0], [0, -1, 0, 0, 1, 0]]) / h
    b = np.array([0, 0, 0.5, 0, 0, 0.5])
    c = np.array([0, 0, -1, 0, 0, 1]) / h
    W = np.stack([E * A, E * A / 2, E * I], 1) * h

    def internal(q):
        z = q[idx]
        u, v = basis(z @ b)
        U, V = u @ G, v @ G
        p = (U * z).sum(1)
        r = (V * z).sum(1)
        B = np.stack(
            [U + r[:, None] * b, V - p[:, None] * b, np.broadcast_to(c, U.shape)], 1
        )
        S = W * np.stack([p - 1, r, z @ c], 1)
        F = np.bincount(idx.ravel(), (B * S[:, :, None]).sum(1).ravel())
        H = (V * S[:, 0, None] - U * S[:, 1, None])[:, :, None] * b
        K = (
            B.transpose(0, 2, 1) @ (W[:, :, None] * B)
            + H
            + H.transpose(0, 2, 1)
            - (p * S[:, 0] + r * S[:, 1])[:, None, None] * np.outer(b, b)
        )
        return F, assemble(K)

    q = np.outer(np.linspace(0, L, n + 1), np.r_[basis(angle(0))[0], 0]).ravel()
    q[2::3] = angle(0)
    if eta is None:
        K = internal(q)[1][3:, 3:]
        eta = 2 / np.sqrt(np.linalg.eigvals(np.linalg.solve(K, M[3:, 3:])).real.max())
    print("critical eta", eta, flush=True)
    vel = acc = q * 0
    out = [q.copy()]
    for k in range(1, round(1 / dt) + 1):
        t = k * dt
        dam = eta if t >= ts else 0
        pred = q + vel * dt + acc * dt**2 / 4
        vp = vel + acc * dt / 2
        q = pred.copy()
        q[2] = angle(t)
        for it in range(30):
            F, K = internal(q)
            acc = 4 * (q - pred) / dt**2
            vel = vp + acc * dt / 2
            R = (F + M @ (acc + dam * vel))[3:]
            if abs(R).max() < 1e-5:
                break
            q[3:] -= np.linalg.solve((K + M * (4 / dt**2 + 2 * dam / dt))[3:, 3:], R)
        else:
            raise ArithmeticError(t)
        out.append(q.copy())
    return np.array(out).reshape(-1, n + 1, 3)[:, :, :2]


def line(pos, dt=0.0001, n=30):
    h = 10 / n
    r = np.interp((np.arange(n) + 0.5) * h, [8, 10], [0.000520, 0.0001])
    m = 1158 * np.pi * r * r * h
    B = (np.tri(n) - 0.5 * np.eye(n)) * h
    P = B.T * m
    J = P @ B
    v = np.gradient(pos, dt, axis=0)
    ac = np.gradient(v, dt, axis=0) + [0, 9.81]

    def rhs(y, w, g):
        phi, s = y
        u, b = basis(phi)
        speed = w + B @ (s[:, None] * b)
        vn = (speed * b).sum(1)
        vt = (speed * u).sum(1)
        Re = np.maximum(1, 1.364e5 * r * np.linalg.norm(speed, axis=1))
        cd = np.where(
            Re < 34, 7.16 * Re**-0.42, np.where(Re < 1580, 3.02 * Re**-0.165, 0.9)
        )
        drag = (
            -1.225
            * h
            * r[:, None]
            * (
                (cd * vn * abs(vn))[:, None] * b
                + (0.005 * np.pi * vt * abs(vt))[:, None] * u
            )
        )
        Q = (b * (B.T @ drag + P @ (B @ (s[:, None] ** 2 * u) - g))).sum(1)
        return np.array([s, np.linalg.solve(J * (b @ b.T), Q)])

    y = np.zeros((2, n))
    frames = []
    for i in range(len(pos)):
        u, b = basis(y[0])
        frames.append(
            (pos[i] + h * u.cumsum(0), v[i] + B[[0, -1]] @ (y[1, :, None] * b))
        )
        if i == len(pos) - 1:
            break
        w = (v[i] + v[i + 1]) / 2
        g = (ac[i] + ac[i + 1]) / 2
        k1 = rhs(y, v[i], ac[i])
        k2 = rhs(y + dt * k1 / 2, w, g)
        k3 = rhs(y + dt * k2 / 2, w, g)
        k4 = rhs(y + dt * k3, v[i + 1], ac[i + 1])
        y += dt * (k1 + 2 * k2 + 2 * k3 + k4) / 6
    return map(np.array, zip(*frames))


for eta in [None, 51.72744128418342]:
    R = rod(eta=eta)
    print("tip .15", R[1500, -1])
    X, V = line(R[:, -1])
    S = np.linalg.norm(V, axis=2)
    print("max and time", S.max(0), S.argmax(0) / 10000)
