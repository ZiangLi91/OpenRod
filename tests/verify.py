import numpy as np

from openrod.mechanics import Beam, basis, cable, example, simulate


def check(label, err, tol):
    print("%-32s %.5g  limit %.5g" % (label, err, tol))
    if not 0 <= err < tol:
        raise AssertionError(label)


def uniform(n):
    return Beam(np.full(n, 1 / n), 1e6, 4e5, 1.0, 1.0, 1e-6)


n = 32
beam = uniform(n)


def arc(phi, start):
    theta = np.linspace(start, start + phi, n + 1)
    dirs = basis((theta[1:] + theta[:-1]) / 2)[0]
    return np.column_stack(
        [np.r_[[[0.1, 0.2]], np.array([0.1, 0.2]) + dirs.cumsum(0) / n], theta]
    ).ravel()


for i, total in enumerate([1, 1, 1e-6]):
    check("mass sum " + str(i), abs(beam.M[i::3, i::3].sum() - total), 1e-12)
    check("cross mass " + str(i), np.linalg.norm(beam.M[i::3, (i + 1) % 3 :: 3]), 1e-12)
q = arc(0, 2.74)
F, K, E, _ = beam.response(q)
check("rigid rotation force", max(abs(F)), 1e-7)
check("rigid rotation energy", abs(E), 1e-19)
q = arc(np.pi, 0)
F, K, E, _ = beam.response(q)
F[-1] -= np.pi
check("pi bending residual", max(abs(F[3:])), 1e-7)
check(
    "pi bending tip position", np.linalg.norm(q[-3:-1] - [0.1, 0.2 + 2 / np.pi]), 0.0003
)
check("pi bending energy", abs(E - np.pi**2 / 2), 1e-10)


def tangent(fn, x, label):
    d = np.random.default_rng(11).normal(size=len(x))
    eps = 1e-6
    num = (fn(x + d * eps)[0] - fn(x - d * eps)[0]) / (2 * eps)
    check(label, np.linalg.norm(fn(x)[1] @ d - num) / np.linalg.norm(num), 1e-7)


tangent(beam.response, q, "beam tangent relative")
q = arc(0, 0)
K = beam.response(q)[1][3:, 3:]
f = np.zeros(len(K))
f[-2] = 1
check(
    "linear tip compliance relative",
    abs(np.linalg.solve(K, f)[-2] / (1 / 3 + 1 / 4e5) - 1),
    0.0003,
)
check(
    "axial compliance relative",
    abs(np.linalg.solve(K, np.roll(f, -1))[-3] * 1e6 - 1),
    1e-9,
)
omega = 1 / np.sqrt(np.linalg.eigvals(np.linalg.solve(K, beam.M[3:, 3:])).real.max())
check("first freq vs slender limit", abs(omega / 1.8751040687**2 - 1), 0.001)
z = np.array([0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 1.0, 1.0, 0.2])
fn = lambda x: cable(x, np.array([0, 3, 6]), 1.7, 100.0)
tangent(fn, z, "guide tangent relative")
g, H, U, T = fn(z)
check("taut line and spool load", abs(T - 10) + abs(g[-1] + T), 1e-10)
check("net internal force", np.linalg.norm(g.reshape(-1, 3)[:, :2].sum(0)), 1e-12)
check("right angle guide load", abs(np.linalg.norm(g[3:5]) - np.sqrt(2) * T), 1e-10)
z[-1] = 0.4
check("slack line", np.linalg.norm(fn(z)[0]), 1e-12)
for name in ["fixed", "lure"]:
    a, x = simulate(*example(name, 16))
    check(
        name + " work balance relative", max(abs(a[:, -1])) / max(abs(a[:, 9])), 0.0002
    )
    check(name + " initial tension", abs(a[0, 6] - example(name, 16)[1] * 9.81), 1e-9)
    check(
        name + " locked payout",
        max(abs(a[: 721 if name == "lure" else None, 7])),
        1e-12,
    )
    if name == "lure":
        check("payout after unlock", float(a[-1, 7] <= 0), 0.5)
    check(name + " tension nonnegative", max(0, -min(a[:, 6])), 1e-12)
