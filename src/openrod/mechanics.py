"""Planar large rotation beam + massless elastic line. SI, y up, angles CCW.
Nodes (x,y,theta), payload (x,y), spool payout s. All positions absolute.
"""

# 平面大转动梁 + 无质量弹性线（鱼线）模型。全部采用国际单位制（SI）。
# 坐标系：y 轴向上，角度逆时针为正（CCW）。
# 节点自由度：(x, y, theta)，即每个节点的水平位移、竖直位移、转角。
# 载荷（拟饵/配重）自由度：(x, y)。
# 线盘放出量：s（鱼线从线盘放出的长度）。
# 所有位置都是绝对坐标（不是增量）。

import numpy as np


class NewtonFailure(ArithmeticError):
    """Newton iterations did not converge (after step splitting, if any)."""

    def __init__(self, t, h, residual, depth=0, step=None):
        self.t, self.h, self.residual, self.depth, self.step = t, h, residual, depth, step
        super().__init__(f"Newton did not converge at t={t:.6g} s (step {step}, dt={h:.3g} s, "
                         f"split depth {depth}, residual {residual:.3g})")


def basis(q):
    """由角度 q 构造局部正交基。

    参数：
        q：角度数组（弧度），形状任意。

    返回：
        u：沿杆轴方向的单位向量 (cos q, sin q)，形状 (..., 2)。
        v：垂直于杆轴的单位向量 (-sin q, cos q)，形状 (..., 2)。
           （u 逆时针旋转 90° 得到 v，即法向。）
    """
    # u 是切向单位向量（沿杆轴方向）
    u = np.stack([np.cos(q), np.sin(q)], -1)
    # 返回切向 u 和法向 v（v 由 u 逆时针旋转 90° 得到）
    return u, np.stack([-u[..., 1], u[..., 0]], -1)


class Beam:
    """平面大转动梁单元集合：二维 Reissner 几何精确梁（可伸长、可剪切，类似有限转动的 Timoshenko 梁，不是欧拉-伯努利梁）。

    每个单元有 6 个自由度：两端节点各 (x, y, theta)。
    单元长度 h，轴向刚度 EA，剪切刚度 GA，弯曲刚度 EI，
    线密度 mu，转动惯量密度 j。
    """

    def __init__(self, h, EA, GA, EI, mu, j):
        """初始化梁模型。

        参数：
            h：各单元长度数组（m），长度 n。
            EA：各单元轴向刚度（N），长度 n。
            GA：各单元剪切刚度（N），长度 n。
            EI：各单元弯曲刚度（N·m²），长度 n。
            mu：各单元线密度（kg/m），长度 n。
            j：各单元转动惯量密度（kg·m），长度 n。
        """
        h = np.asarray(h, float)
        self.h = h
        n = len(h)
        # 总自由度数：n 个单元，n+1 个节点，每节点 3 个自由度
        self.N = 3 * (n + 1)
        # 每个单元对应的 6 个全局自由度编号（3*i + 0..5）
        self.ids = 3 * np.arange(n)[:, None] + np.arange(6)
        # 差分矩阵 G：由两端节点坐标求单元中心线的方向导数 r' = (Δx/h, Δy/h)
        # 它本身不是应变；后面把 r' 投影到截面局部基上才得到轴向和剪切应变
        self.G = np.array([[-1, 0, 0, 1, 0, 0], [0, -1, 0, 0, 1, 0]]) / h[:, None, None]
        # 线性形函数在单元中点的取值：单元中点转角 = 两端转角的平均值
        self.b = np.array([0, 0, 0.5, 0, 0, 0.5])
        # 曲率矩阵 c：曲率 = 两端转角差 / 初始单元长度 h
        self.c = np.array([0, 0, -1, 0, 0, 1]) / h[:, None]
        # 各单元刚度权重 W = [EA*h, GA*h, EI*h]（乘以应变得到内力）
        self.W = np.stack([EA * h, GA * h, EI * h], 1)
        # 一致质量矩阵：对每个单元，用 [[2,1],[1,2]]/6 的形函数积分
        # 分别对平动质量 mu*h 和转动惯量 j*h 组装
        self.M = self.assemble(
            np.kron(
                np.array([[2, 1], [1, 2]]),
                np.stack([mu * h, mu * h, j * h], 1)[:, :, None] * np.eye(3),
            )
            / 6
        )

    def assemble(self, B):
        """把各单元的局部矩阵 B 组装成全局矩阵。

        参数：
            B：单元矩阵数组，形状 (n, 6, 6)。

        返回：
            K：全局矩阵，形状 (N, N)。
        """
        K = np.zeros((self.N, self.N))
        # 用 add.at 把每个单元的 6x6 块累加到全局矩阵对应位置
        np.add.at(K, (self.ids[:, :, None], self.ids[:, None, :]), B)
        return K

    def response(self, q):
        """计算梁在当前节点位移下的内力、切线刚度、应变能和曲率。

        参数：
            q：全局自由度向量，长度 N（节点 x, y, theta 依次排列）。

        返回：
            F：全局内力向量，长度 N（N）。
            K：全局切线刚度矩阵，形状 (N, N)（N/m 或 N·m/rad）。
            U：梁的弹性应变能（J）。
            curv：各单元曲率（1/m），长度 n。
        """
        # 取出每个单元的 6 个节点自由度
        z = q[self.ids]
        b, c = self.b, self.c
        # 由单元平均转角构造局部切向 u 和法向 v
        u, v = basis(z @ b)
        # U·z、V·z 分别是 r' 在截面切向 u、法向 v 上的投影
        U, V = (np.einsum("ni,nij->nj", a, self.G) for a in (u, v))
        # p：轴向伸长比（轴向应变 = p - 1），r：剪切应变
        p = (U * z).sum(1)
        r = (V * z).sum(1)
        # 应变-位移矩阵 B（大转动几何非线性下的切线映射）
        # 第一块：轴向；第二块：剪切；第三块：曲率
        B = np.stack([U + r[:, None] * b, V - p[:, None] * b, c], 1)
        # 应变向量：[轴向应变, 剪切应变, 曲率]
        strain = np.stack([p - 1, r, (z * c).sum(1)], 1)
        # 内力 S = W * strain（轴向力、剪力、弯矩）
        S = self.W * strain
        # 把单元内力组装成全局内力向量 F
        F = np.bincount(self.ids.ravel(), (B * S[:, :, None]).sum(1).ravel())
        # 几何刚度项 H（由轴力/剪力引起的二阶效应）
        H = (V * S[:, 0, None] - U * S[:, 1, None])[:, :, None] * b
        # 切线刚度矩阵 K = B^T W B + H + H^T - (p*N + r*Q) * b b^T
        # 这是大转动梁的切线刚度（含材料刚度和几何刚度）
        K = (
            B.transpose(0, 2, 1) @ (self.W[:, :, None] * B)
            + H
            + H.transpose(0, 2, 1)
            - (p * S[:, 0] + r * S[:, 1])[:, None, None] * np.outer(b, b)
        )
        # 返回：内力、组装后的切线刚度、应变能、各单元曲率
        return F, self.assemble(K), 0.5 * (strain * S).sum(), strain[:, 2]

    def viscous(self, q, v, tau):
        """Kelvin-Voigt material damping on the objective strain rates.

        Stress = W * tau * d(strain)/dt with tau (s, scalar or per element), i.e.
        stiffness-proportional damping: modal ratio zeta = tau * omega / 2. Rigid
        motion produces no strain rate, so the swing itself is not resisted.
        Returns force, damping matrix C = B^T W tau B (tangent w.r.t. velocity;
        the small dB/dq term is left out of the tangent) and dissipated power.
        """
        # 材料阻尼（Kelvin-Voigt）：内力加上 刚度 × tau × 应变率。
        # 应变率只来自真实变形，整根竿刚体转动时为 0，所以不会阻碍挥竿本身。
        # 模态阻尼比 ζ = tau·ω/2，频率越高阻尼越大。
        z = q[self.ids]
        b, c = self.b, self.c
        u, w = basis(z @ b)
        U, V = (np.einsum("ni,nij->nj", a, self.G) for a in (u, w))
        p = (U * z).sum(1)
        r = (V * z).sum(1)
        B = np.stack([U + r[:, None] * b, V - p[:, None] * b, np.broadcast_to(c, U.shape)], 1)
        rate = np.einsum("nkj,nj->nk", B, v[self.ids])
        Wd = self.W * np.reshape(tau, (-1, 1))
        S = Wd * rate
        F = np.bincount(self.ids.ravel(), (B * S[:, :, None]).sum(1).ravel(), minlength=self.N)
        C = self.assemble(B.transpose(0, 2, 1) @ (Wd[:, :, None] * B))
        return F, C, float((rate * S).sum())


def cable(q, ids, rest, k, axial=None, offsets=None):
    """Line potential k/2 * positive_part(path_length - rest - payout)^2.

    With axial = EA (N) the stiffness follows the free line length L = rest + payout:
    U = EA/(2L) * positive_part(path_length - L)^2, differentiated in full,
    including the payout dependence of EA/L. k is then ignored.

    offsets (m, one per point, optional) move a guide off the beam axis along the
    section normal v = (-sin theta, cos theta) of its node, so line tension also
    loads the node rotation. Only beam nodes (ids[i] + 2 is a rotation) may have
    a nonzero offset.
    """
    # 鱼线（无质量弹性线）的势能：k/2 * max(0, 路径长度 - 原长 - 放出量)^2
    # 即线只能受拉不能受压（松弛时势能为 0）。
    #
    # 参数：
    #   q：全局自由度向量（末尾元素 q[-1] 是线盘放出量 s）。
    #   ids：鱼线经过的点的自由度编号（每个编号 i 指向该点的 x、y：q[i]、q[i+1]）。
    #   rest：鱼线原长（m）。
    #   k：鱼线刚度（N/m），axial 为空时使用，全程不变。
    #   axial：鱼线拉伸刚度 EA（N）。给出时刚度 = EA / 当前自由线长，放线越长线越软。
    #   offsets：每个点离竿轴的距离（m，沿截面法向 v，可正可负），即导环高度。
    #            导环点 = 节点位置 + d·v(θ)，所以线张力还会对节点产生力矩。
    #
    # 返回：
    #   g：势能对 q 的梯度（广义力），长度 len(q)。
    #   H：势能对 q 的 Hessian（切线刚度），形状 (len(q), len(q))。
    #   U：鱼线弹性势能（J）。
    #   ten：鱼线张力（N）。
    n_pts = len(ids)
    off = np.zeros(n_pts) if offsets is None else np.asarray(offsets, float)
    if off.shape != (n_pts,) or not np.isfinite(off).all():
        raise ValueError("offsets must give one finite value per line point")
    P = q[ids[:, None] + np.arange(2)].copy()
    # J：各点坐标对全局自由度的雅可比矩阵（2·点数 × 自由度数）
    J = np.zeros((2 * n_pts, len(q)))
    J[2 * np.arange(n_pts), ids] = 1
    J[2 * np.arange(n_pts) + 1, ids + 1] = 1
    turned = np.flatnonzero(off)
    # 饵点（编号 len(q)-3）后面跟的是放线量，不是转角，不能偏置
    if np.any(ids[turned] >= len(q) - 3):
        raise ValueError("only beam nodes can carry a guide offset")
    th = q[ids[turned] + 2]
    ut = np.stack([np.cos(th), np.sin(th)], 1)
    vt = np.stack([-np.sin(th), np.cos(th)], 1)
    P[turned] += off[turned, None] * vt
    # ∂(d·v)/∂θ = -d·u
    J[2 * turned, ids[turned] + 2] = -off[turned] * ut[:, 0]
    J[2 * turned + 1, ids[turned] + 2] = -off[turned] * ut[:, 1]
    # 相邻点之间的位移差和各段长度
    d = np.diff(P, axis=0)
    l = np.linalg.norm(d, axis=1)
    if min(l) < 1e-9:
        raise ValueError("coincident guides")
    # 总伸长量 e = 路径总长 - 原长 - 放出量
    e = l.sum() - rest - q[-1]
    H = np.zeros((len(q), len(q)))
    g = np.zeros_like(q)
    # 若 e <= 0，鱼线松弛，无势能、无张力
    if e <= 0:
        return g, H, 0.0, 0.0
    # 各段单位方向向量
    u = d / l[:, None]
    # 路径长度对各点坐标的梯度：每段对两端点分别贡献 ∓u
    gP = np.zeros((n_pts, 2))
    gP[:-1] -= u
    gP[1:] += u
    g = J.T @ gP.ravel()
    # 势能对放出量 s 的梯度为 -k*e（放出越多，伸长越小）
    g[-1] = -1
    # 每段的几何 Hessian：D = (I - u u^T) / l，按段两端点组装成点坐标的 Hessian
    D = (np.eye(2) - u[:, :, None] * u[:, None, :]) / l[:, None, None]
    HP = np.zeros((2 * n_pts, 2 * n_pts))
    for i in range(len(l)):
        a, b = slice(2 * i, 2 * i + 2), slice(2 * i + 2, 2 * i + 4)
        HP[a, a] += D[i]
        HP[b, b] += D[i]
        HP[a, b] -= D[i]
        HP[b, a] -= D[i]
    H = J.T @ HP @ J
    # 导环偏置的二阶项：∂²(d·v)/∂θ² = -d·v
    H[ids[turned] + 2, ids[turned] + 2] += np.einsum("ij,ij->i", gP[turned], -off[turned, None] * vt)
    if axial is None:
        # 梯度 = k*e*g，Hessian = k*(e*H + g g^T)，势能 = k/2*e^2，张力 = k*e
        return k * e * g, k * (e * H + np.outer(g, g)), 0.5 * k * e**2, k * e
    # 变刚度：自由线长 Lf = rest + s，U = EA e^2 / (2 Lf)。
    # 记 a = ∂ℓ/∂q（路径长度的梯度），对 (ℓ, s) 两个变量求一、二阶偏导：
    #   U_ℓ = EA e/Lf = 张力 T，U_s = -T (1 + e/(2Lf))
    #   U_ℓℓ = EA/Lf，U_ℓs = -(EA/Lf)(1 + e/Lf)，U_ss = (EA/Lf)(1 + e/Lf)^2
    if isinstance(axial, bool) or not np.isfinite(axial) or axial <= 0:
        raise ValueError("line EA must be positive and finite")
    Lf = rest + q[-1]
    if Lf <= 0:
        raise ValueError("free line length must stay positive")
    stiff = axial / Lf
    ten = stiff * e
    r = e / Lf
    a = g.copy()
    a[-1] = 0
    es = np.zeros_like(q)
    es[-1] = 1
    grad = ten * a - ten * (1 + r / 2) * es
    direction = a - (1 + r) * es
    hess = ten * H + stiff * np.outer(direction, direction)
    return grad, hess, 0.5 * ten * e, ten


def example(kind, n):
    """构造用于软件测试的合成算例参数。

    参数：
        kind：算例类型，"lure"（抛投拟饵）或 "fixed"（台钓定长线：只连竿尖和等效坠）。
        n：梁单元数，必须为正且是 4 的倍数。

    返回：
        元组 (beam, m, ids, rest, k, spool_mass, brake, unlock, grip)：
        beam：Beam 对象；
        m：载荷质量（kg）；
        ids：鱼线经过的导环自由度编号；
        rest：鱼线原长（m）；
        k：鱼线刚度（N/m）；
        spool_mass：线盘等效质量（kg）；
        brake：线盘阻尼/刹车系数；
        unlock：线盘解锁时刻（s）；
        grip：握把运动函数 grip(t) -> (位置, 速度, 加速度)。
    """
    # Synthetic inputs for software tests only. Four guide spans for lure.
    # 仅用于软件测试的合成输入。拟饵算例有 4 个导环跨距。
    if n <= 0 or n % 4 or kind not in ("lure", "fixed"):
        raise ValueError("Use lure or fixed and a positive multiple of four elements")
    # 根据算例类型选择参数：
    # L 杆长(m), m 载荷质量(kg), drop 初始垂线长度(m),
    # base 根部外径(m), tip 梢部外径(m), stroke 握把转角幅度(rad),
    # T 握把运动时长(s), unlock 线盘解锁时刻(s)
    L, m, drop, base, tip, stroke, T, unlock = (
        (2.1, 0.012, 0.55, 0.012, 0.0022, 0.95, 0.25, 0.18)
        if kind == "lure"
        else (4.5, 0.003, 3.7, 0.018, 0.0018, 0.48, 0.42, np.inf)
    )
    # 各单元长度（等分）
    h = np.full(n, L / n)
    # 外径沿杆长线性变化（从根部 base 到梢部 tip）
    D = np.linspace(base, tip, n + 1)
    # 取每个单元中点处的外径
    D = (D[1:] + D[:-1]) / 2
    # 内径取外径的 0.81 倍（空心管）
    d = 0.81 * D
    # 截面积 A = π(D² - d²)/4
    A = np.pi * (D**2 - d**2) / 4
    # 截面惯性矩 I = π(D⁴ - d⁴)/64
    I = np.pi * (D**4 - d**4) / 64
    # 构造梁：碳纤维 E=90 GPa，剪切模量 G=5 GPa，密度 1550 kg/m³
    beam = Beam(h, 90e9 * A, 5e9 * A, 90e9 * I, 1550 * A, 1550 * I)
    # 鱼线经过的点：拟饵算例为竿底、1/4、1/2、3/4 处节点和竿尖，再到饵；台钓算例只有竿尖到坠
    ids = (
        np.r_[np.arange(0, n + 1, n // 4) * 3, beam.N]
        if kind == "lure"
        else np.array([beam.N - 3, beam.N])
    )

    def grip(t):
        """握把运动函数：返回 t 时刻的 (位置, 速度, 加速度)。

        参数：
            t：时间（s）。

        返回：
            3x3 数组，每行分别为位置、速度、加速度（各含 x, y, theta）。
        """
        # 归一化时间 x = min(1, t/T)
        x = min(1, t / T)
        # 五次多项式平滑过渡函数 f(x) = 10x³ - 15x⁴ + 6x⁵
        # 满足 f(0)=0, f(1)=1, f'(0)=f'(1)=0, f''(0)=f''(1)=0
        f = 10 * x**3 - 15 * x**4 + 6 * x**5
        # 返回位置、速度、加速度（转角从 π/2 开始，按 stroke 幅度转动）
        return np.array(
            [
                [0, 0, np.pi / 2 - stroke * f],
                [0, 0, -stroke * 30 * x * x * (1 - x) ** 2 / T],
                [0, 0, -stroke * 60 * x * (1 - x) * (1 - 2 * x) / T**2],
            ]
        )

    # 返回算例参数元组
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
    *, include_drive=False, line_EA=None, guide_offsets=None, rod_damping_s=None,
):
    """用 HHT-alpha 时间积分模拟鱼竿-鱼线-载荷系统。

    参数：
        beam：Beam 对象。
        m：载荷质量（kg）。
        ids：鱼线导环自由度编号。
        rest：鱼线原长（m）。
        k：鱼线刚度（N/m）。
        spool_mass：线盘等效质量（kg）。
        brake：线盘阻尼/刹车系数（N·s/m）。
        unlock：线盘解锁时刻（s）。
        grip：握把运动函数 grip(t) -> (位置, 速度, 加速度)。
        dt：时间步长（s）。
        end：模拟总时长（s）。
        alpha：HHT-alpha 参数（正号约定，alpha=0 退化为 Newmark）。
        include_drive：是否额外返回驱动端反力等数据。
        line_EA：鱼线拉伸刚度 EA（N）。给出时鱼线刚度随放线长度变化，此时 k 不再使用。
        guide_offsets：每个线点离竿轴的距离（m，沿截面法向 v），即导环高度；缺省全为 0。
        rod_damping_s：竿身材料阻尼时间常数 tau（s，标量或每单元一个），模态阻尼比 ζ = tau·ω/2；缺省不计。

    返回：
        rows：时间历程数组，每行含时间、杆端位置、载荷位置、载荷速度、
              张力、放出量、最大曲率、输入功、耗散、能量误差。
        states：各时刻的全局自由度状态数组。
        drive（仅当 include_drive=True）：驱动端反力、功率、功、握把速度。
    """
    # HHT with positive alpha convention; alpha=0 gives Newmark.
    # HHT-alpha 时间积分（正 alpha 约定）；alpha=0 时退化为 Newmark 法。
    beta = (1 + alpha) ** 2 / 4
    gamma = 0.5 + alpha
    # Bilateral spool rotation once unlocked, equivalent inertia J/r^2.
    # 线盘解锁后做双向转动，等效惯量 J/r²（这里直接用 spool_mass 表示）。
    N = beam.N
    # 总自由度：梁 N 个 + 载荷 2 个 + 线盘放出量 1 个
    M = np.zeros((N + 3, N + 3))
    M[:N, :N] = beam.M
    # 载荷质量矩阵（x, y 两个方向）和线盘等效质量
    M[N:, N:] = np.diag([m, m, spool_mass])
    # 重力加速度向量（y 方向 -9.81 m/s²）
    g = np.zeros(N + 3)
    g[1::3] = -9.81
    # 重力载荷向量 load = M @ g
    load = M @ g
    L = sum(beam.h)
    q = np.zeros(N + 3)
    # 初始节点 y 坐标沿杆长均匀分布
    q[1:N:3] = np.r_[0, beam.h.cumsum()]
    # 初始杆轴竖直向上（theta = π/2）
    q[2:N:3] = np.pi / 2
    # 初始载荷 y 坐标：由鱼线静力平衡估算
    if line_EA is not None and (isinstance(line_EA, bool) or not np.isfinite(line_EA) or line_EA <= 0):
        raise ValueError("line EA must be positive and finite")
    k0 = k if line_EA is None else line_EA / rest
    # 竖直竿上各线点的位置（含导环偏置；θ = π/2 时法向 v = (-1, 0)），
    # 竿内那段线长 inside，饵挂在最后一个线点（梢环）正下方
    off = np.zeros(len(ids)) if guide_offsets is None else np.asarray(guide_offsets, float)
    pts = q[ids[:-1, None] + np.arange(2)] + off[:-1, None] * np.array([-1.0, 0.0])
    inside = np.linalg.norm(np.diff(pts, axis=0), axis=1).sum()
    q[-3] = pts[-1, 0]
    q[-2] = pts[-1, 1] - (rest - inside) - m * 9.81 / k0
    v = q * 0
    acc = q * 0

    def forces(z):
        """计算当前状态 z 下的总内力、切线刚度、总势能、张力和曲率。"""
        # 鱼线贡献
        f, H, U, ten = cable(z, ids, rest, k, line_EA, guide_offsets)
        # 梁贡献
        F, K, E, curv = beam.response(z[:N])
        f[:N] += F
        H[:N, :N] += K
        # 返回：总力（减去重力）、总切线刚度、总势能（减去重力势）、张力、曲率
        return f - load, H, E + U - load @ z, ten, curv

    # 检查解锁时刻是否与时间步对齐
    if np.isfinite(unlock) and abs(round(unlock / dt) * dt - unlock) > 1e-10:
        raise ValueError("align unlock to step")
    # 用整数步号判断解锁，避免浮点时间比较的容差不一致
    unlock_step = round(unlock / dt) if np.isfinite(unlock) else None
    eps = np.finfo(float).eps
    rows = []
    states = []
    drive = []
    damped = rod_damping_s is not None and np.any(np.asarray(rod_damping_s) != 0)
    if damped and (not np.isfinite(rod_damping_s).all() or np.any(np.asarray(rod_damping_s) < 0)):
        raise ValueError("rod damping must be finite and non-negative")
    def solve(q, v, acc, old, t, h, free, static):
        """One HHT step of length h ending at time t (static: initial equilibrium)."""
        if not static:
            # Newmark/HHT 预测步：由当前 q, v, acc 预测下一步 q 和 v
            pred = q + h * v + h**2 * (0.5 - beta) * acc
            vp = v + h * (1 - gamma) * acc
            q = pred.copy()
        else:
            q, v, acc = q.copy(), v.copy(), acc.copy()
        # 握把（前 3 个自由度）按给定运动函数强制赋值
        q[:3], vg, ag = grip(t)
        pv = 0.0
        # Newton-Raphson 迭代求解非线性方程
        for _ in range(24):
            if not static:
                # 由 q 反算加速度和速度（Newmark 关系）
                acc = (q - pred) / (beta * h**2)
                v = vp + h * gamma * acc
                v[:3], acc[:3] = vg, ag
            # 计算当前内力、切线刚度、势能、张力、曲率
            f, H, U, ten, curv = forces(q)
            # 线盘刹车阻尼力：brake * v[-1]
            f[-1] += brake * v[-1]
            # 竿身材料阻尼（可选）
            if damped:
                Fv, Cv, pv = beam.viscous(q[:N], v[:N], rod_damping_s)
                f[:N] += Fv
            # 残差 R = M*acc + (1-alpha)*f + alpha*old_f（HHT 加权）
            R = M @ acc + (f if static else (1 - alpha) * f + alpha * old)
            if not static:
                # 切线刚度加上阻尼项和惯性项（HHT 有效刚度）
                H[-1, -1] += gamma * brake / (h * beta)
                if damped:
                    H[:N, :N] += gamma / (h * beta) * Cv
                H = (1 - alpha) * H + M / (h**2 * beta)
            # 收敛判据：每个自由自由度的残差 ≤ 1e-7（N 或 N·m）。
            # 网格很细时刚度很大，浮点舍入误差本身就可能超过 1e-7，所以逐行
            # 估计舍入误差：8 × 机器精度 × Σ_j |K_eff[i, j]| × max(|q_j|, 1)，
            # 只放宽确实很硬的那几行，不会让最硬的自由度决定其他自由度的容差。
            Rf = R[free]
            roundoff = 8 * eps * (np.abs(H[free, :]) @ np.maximum(np.abs(q), 1.0))
            if np.all(np.abs(Rf) <= np.maximum(1e-7, roundoff)):
                return q, v, acc, f, U, ten, curv, pv, vg
            # 求解线性方程并更新 q
            q[free] -= np.linalg.solve(H[free, free], R[free])
        raise NewtonFailure(t, h, float(np.max(abs(R[free]))))

    acc_log = dict(work=0.0, loss=0.0, power=0.0, last=0.0, vis=0.0)

    def tally(acc_now, f, v, vg, pv, h):
        """Trapezoidal input work and dissipation over a (sub)step of length h."""
        reaction = (M @ acc_now + f)[:3]
        p = reaction @ vg
        if h:
            acc_log["work"] += h * (acc_log["power"] + p) / 2
            acc_log["loss"] += h * brake * (acc_log["last"] ** 2 + v[-1] ** 2) / 2
            acc_log["loss"] += h * (acc_log["vis"] + pv) / 2
        acc_log.update(power=p, last=v[-1], vis=pv)
        return reaction, p

    def advance(state, t0, t1, free, depth):
        """Step from t0 to t1; if Newton fails, retry as two half steps (up to 1/16 dt).

        The end time is passed in, not rebuilt as t0 + h, so unsplit steps see exactly i * dt.
        """
        q, v, acc, old = state
        h = t1 - t0
        try:
            q, v, acc, f, U, ten, curv, pv, vg = solve(q, v, acc, old, t1, h, free, False)
        except (NewtonFailure, np.linalg.LinAlgError) as err:
            if depth >= 4:
                raise NewtonFailure(t1, h, getattr(err, "residual", float("nan")), depth) from err
            tm = (t0 + t1) / 2
            mid = advance(state, t0, tm, free, depth + 1)
            return advance(mid[:4], tm, t1, free, depth + 1)
        reaction, p = tally(acc, f, v, vg, pv, h)
        return q, v, acc, f.copy(), f, U, ten, curv, reaction, p, vg

    state = (q, v, acc, np.zeros_like(q))
    for i in range(round(end / dt) + 1):
        t = i * dt
        # 自由自由度切片：解锁前线盘自由度被约束（排除 -1），解锁后放开
        free = slice(3, None if unlock_step is not None and i > unlock_step else -1)
        try:
            if i:
                # 牛顿迭代不收敛时自动把这一步拆成两半再算（最多拆到 1/16 步长），结果仍只在整步时刻输出
                q, v, acc, old, f, U, ten, curv, reaction, p, vg = advance(state, (i - 1) * dt, t, free, 0)
            else:
                q, v, acc, f, U, ten, curv, pv, vg = solve(*state, t, dt, free, True)
                reaction, p = tally(acc, f, v, vg, pv, 0.0)
                old = f.copy()
        except (NewtonFailure, np.linalg.LinAlgError) as err:
            raise NewtonFailure(t, dt, getattr(err, "residual", float("nan")),
                                getattr(err, "depth", 0), step=i) from err
        # 解锁瞬间：线盘初始加速度取线对放线自由度的广义力（与之后积分用的方程一致；
        # 常刚度时等于张力，变刚度时为 T + T²/(2EA)）。此刻线杯速度为 0，没有制动力。
        if i == unlock_step:
            acc[-1] = -f[-1] / spool_mass
        state = (q, v, acc, old)
        work, loss = acc_log["work"], acc_log["loss"]
        # 总能量 = 势能 + 动能
        energy = U + 0.5 * v @ M @ v
        if not i:
            E0 = energy
        # 记录一行时间历程数据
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
