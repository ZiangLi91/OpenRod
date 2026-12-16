import csv

import numpy as np

out = """<!doctype html><meta charset=utf-8><title>竿线耦合核查</title><style>body{max-width:980px;margin:3em auto;padding:0 3%;font:16px/1.7 system-ui;color:#173546}svg{width:100%;background:#f4f8f8}table{width:100%;text-align:right;font-variant-numeric:tabular-nums}td,th{border-bottom:1px solid #dce5e8;padding:4px}p{max-width:54em}pre{overflow:auto;background:#f4f8f8;padding:15px}</style><h1>抛投与竿形 · 数值核查</h1><p>两组均为合成工况，用来检查算法。模型仅含平面竿、无质量弹性线、单个饵坠和重力。忽略风阻、入水和竿身材料阻尼。左图为每 50 ms 的竿形，颜色越深时间越晚，橙色为饵坠轨迹。右图为张力。图取 32 单元，表列不同网格。</p>"""
for name, title, L in [
    ("lure", "路亚 · 2.1 m / 12 g / 旋转线杯", 2.1),
    ("fixed", "台钓 · 4.5 m / 3 g / 定长线", 4.5),
]:
    q = np.load(name + ".npz")["q"]
    a = np.loadtxt(name + ".csv", delimiter=",", skiprows=1)
    out += "<h2>" + title + '</h2><svg viewBox="0 0 960 320">'

    def path(x, y, c, op=1):
        return (
            '<polyline fill="none" stroke="%s" opacity="%s" stroke-width="2" points="'
            % (c, op)
            + " ".join("%.2f,%.2f" % p for p in zip(x, y))
            + '"/>'
        )

    scale = min(400 / max(q[:, ::3].max(), L * 0.7), 245 / (1.1 * L))
    for i, z in enumerate(q[::200]):
        out += path(
            35 + scale * z[:-3:3], 285 - scale * z[1:-3:3], "#087579", 0.18 + 0.065 * i
        )
    out += path(35 + scale * q[::5, -3], 285 - scale * q[::5, -2], "#c75525")
    out += (
        '<text x="25" y="24">竿形与饵坠轨迹</text><text x="490" y="24">线张力 N</text>'
    )
    for i in range(4):
        out += f'<text x="{525 + 130 * i}" y="310">{i * 0.2:.1f} s</text>'
    for i in range(5):
        y = 285 - 58 * i
        out += f'<text x="480" y="{y}">{a[:, 6].max() * i / 4:.2f}</text><path d="M535 {y}h390" stroke="#d0dddd"/>'
    out += path(535 + a[:, 0] * 650, 285 - 232 * a[:, 6] / a[:, 6].max(), "#096f75")
    out += (
        "</svg><table><tr>"
        + "".join(
            "<th>" + s + "</th>"
            for s in [
                "单元",
                "步长 ms",
                "峰速 m/s",
                "峰张力 N",
                "峰曲率 1/m",
                "末放线 m",
                "最大能量差 J",
            ]
        )
        + "</tr>"
    )
    for r in list(csv.reader(open("convergence.csv")))[1:]:
        if r[0] == name:
            out += (
                "<tr>"
                + "".join(
                    "<td>%.5g</td>" % float(x)
                    for x in [r[1], float(r[2]) * 1000, *r[3:6], r[8], r[9]]
                )
                + "</tr>"
            )
    out += "</table>"
out += (
    """<h2>从软件测试到实竿验证</h2>
<ol><li>每节称重、测重心与搭接长度，单独记录导环质量和位置。多载荷静弯拍摄全竿标记点，拟合分段 EI，另留一组载荷检验。仅用竿尖挠度无法可靠区分各段刚度。</li>
<li>固定相同握持长度，裸竿与装配竿分别自由衰减。测前几阶频率、模态形状与衰减。先核对质量分布和边界条件，再辨识阻尼。</li>
<li>单独测线的力与伸长关系。路亚按轮型分别测放线阻力、线杯惯量或固定线杯出线阻力。台钓记录浮漂、铅坠、钩饵位置及松手前预张力。</li>
<li>同步记录握把位姿、全竿形状、饵轨迹、放线长度和张力。以真实握把运动驱动，预先保留未参与拟合的饵重、动作和释放时刻。重复试验估计测量与动作离散，按用途预先约定误差界。</li>
<li>分别报告全竿位置均方根误差、峰曲率位置与时刻、释放速度矢量、张力冲量、落点分布。用统一触发时刻对齐，禁止逐条平移峰值。网格和步长误差必须小于拟判断的性能差异。</li></ol>
<h2>回归测试记录</h2><pre>"""
    + open("verification.txt").read()
    + "</pre>"
)
open("validation.html", "w").write(out)
