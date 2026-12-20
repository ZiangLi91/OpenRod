"""Prescribed butt poses, interpolated with C2 quintic Hermite segments."""

import numpy as np


def pose_driver(motion):
    """Rows are time (s), translation (mm), clockwise rotation from vertical (deg)."""
    keys = motion["poses"]
    if not isinstance(keys, list) or not 2 <= len(keys) <= 500:
        raise ValueError("动作需要 2 至 500 行关键帧")
    if any(not isinstance(row, list) or len(row) != 4 or
           any(type(v) not in (float, int) for v in row) for row in keys):
        raise ValueError("每行需要时间、水平位移、竖向位移、角度四个数字")
    values = np.array(keys, dtype=float)
    if not np.isfinite(values).all() or np.any(values[0] != 0):
        raise ValueError("动作首行须为 0,0,0,0，全部数据须为有限数")
    t = values[:, 0]
    h = np.diff(t)
    if np.any(h < motion["dt_s"] - 1e-12) or t[-1] > motion["end_s"]:
        raise ValueError("动作时间需递增，间隔至少一个时间步，末帧不得晚于计算时长")
    if np.max(abs(values[:, 1:3])) > 5000 or np.max(abs(values[:, 3])) > 360:
        raise ValueError("动作位移超出 ±5000 mm 或转角超出 ±360°")
    q = values[:, 1:] * [0.001, 0.001, -np.pi/180]
    q[:, 2] += np.pi/2
    h = h[:, None]
    slopes = np.diff(q, axis=0)/h
    v, a = np.zeros_like(q), np.zeros_like(q)
    # Quadratic fit through each interior pose and its two neighbours.
    v[1:-1] = (h[1:]*slopes[:-1] + h[:-1]*slopes[1:])/(h[1:]+h[:-1])
    a[1:-1] = 2*np.diff(slopes, axis=0)/(h[1:]+h[:-1])
    c1, c2 = v[:-1]*h, a[:-1]*h*h/2
    dq = np.diff(q, axis=0) - c1 - c2
    dv = v[1:]*h - c1 - 2*c2
    da = a[1:]*h*h - 2*c2
    coeff = np.stack([q[:-1], c1, c2, 10*dq-4*dv+da/2,
                      -15*dq+7*dv-da, 6*dq-3*dv+da/2], axis=1)

    def grip(time):
        if time >= t[-1]:
            return np.stack([q[-1], v[-1], a[-1]])
        i = max(0, int(np.searchsorted(t, time, side="right"))-1)
        dt = h[i, 0]
        u = (time-t[i])/dt
        basis = np.array([[1, u, u**2, u**3, u**4, u**5],
                          [0, 1, 2*u, 3*u**2, 4*u**3, 5*u**4],
                          [0, 0, 2, 6*u, 12*u**2, 20*u**3]])
        return (basis @ coeff[i]) / np.array([[1], [dt], [dt*dt]])

    return grip
