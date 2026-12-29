"""Serve the private OpenRod workbench on loopback. See docs/workbench.zh-CN.md."""

import argparse
import errno
from functools import lru_cache
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, HTTPServer
from io import BytesIO
import json
import math
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from zipfile import ZIP_DEFLATED, ZipFile

# Dense linear algebra here uses small matrices; avoid oversubscribing a laptop.
for _name in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[_name] = "1"

import numpy as np

from openrod.assembly import reinforcements
from openrod.motion import pose_driver
from openrod.design import cast, evaluate, build, tip_bend
from openrod.manufacturing import plan, roll_layouts
from openrod.search import scan, write_case
from openrod.inverse import solve as inverse_solve, predict as inverse_predict, action_of
from openrod import strength

HERE = Path(__file__).resolve().parent
APPEARANCE = HERE.parent / "appearance"
APPEARANCE_FILES = ("dressup.html", "dressup.js", "three.module.min.js", "GLTFLoader.js", "BufferGeometryUtils.js", "low-vis.glb")
FIXED_PORT = 47615
PRESETS = ("lure", "fixed")
METRICS = (
    "mass_g", "cg_mm", "frequency_hz", "compliance_mm_N",
    "swing_kg_m2", "torque_Nm",
)


@lru_cache(maxsize=2)
def preset(name):
    if name not in PRESETS:
        raise ValueError("Unknown preset")
    return json.loads((HERE / f"{name}.json").read_text(encoding="utf-8"))


def number(value, lo, hi, label):
    if type(value) not in (float, int) or not math.isfinite(value) or not lo <= value <= hi:
        raise ValueError(f"{label} 必须在 {lo:g}–{hi:g} 之间")
    return value


def validate(case):
    if case["schema"] != 1:
        raise ValueError("不支持的设计版本")
    if "finish" in case:
        import re
        finish = case["finish"]
        if not isinstance(finish, dict) or finish.get("grip") not in ("none", "wrap", "eva", "cork"):
            raise ValueError("握把样式无效")
        for key in ("paint", "trim"):
            if not re.fullmatch(r"#[0-9a-fA-F]{6}", finish[key]):
                raise ValueError("配色无效")
        if finish.get("hoodMode", "manual") not in ("manual", "smooth", "density"):
            raise ValueError("轮帽模式无效")
        if finish.get("hoodMode", "manual") != "manual":
            for k in ("hoodBore", "shaftOD"):
                number(finish[k], 1, 50, k)
            for k in ("shaftTol", "boreTol"):
                number(finish[k], 0, 2, k)
            if finish["hoodMode"] == "density":
                number(finish["hoodDensity"], .01, 30, "轮帽密度")
        number(finish.get("gripMass", 0), 0, 1000, "后握附加质量")
        number(finish.get("hoodMass", 0), 0, 1000, "轮帽附加质量")
        number(finish.get("gripDiameter", 23), 10, 50, "后握外径")
        number(finish["gripLength"], 0, 1000, "后握长度")
        number(finish["hoodLength"], 5, 80, "轮帽长度")
        number(finish["hoodDiameter"], 12, 50, "轮帽外径")
    d, c, p = case["design"], case["catalog"], case["motion"]
    L = number(d["length_mm"], 50, 12000, "竿长")
    mesh = number(case["mesh_mm"], L / 110, L, "网格间距")
    number(case["balance_pivot_mm"], 0, L, "握持点")
    number(case["shear_factor"], 0.01, 1, "剪切修正")
    root, tip = d["mandrel_mm"]
    number(root, 0.1, 150, "芯模根径")
    number(tip, 0.1, root, "芯模梢径")
    number(d["edge_mm"], 0, 500, "卷材边距")
    number(d["gap_mm"], 0, 500, "裁片间距")
    copies = d.get("copies", 1)
    if not (isinstance(copies, int) and not isinstance(copies, bool) and 1 <= copies <= 50):
        raise ValueError("一次排版支数应为 1–50 的整数")
    if not 1 <= len(d["plies"]) <= 16 or len(d["parts"]) > 16:
        raise ValueError("最多支持 16 层铺层和 16 组配件")
    breaks = {0, L}
    for i, ply in enumerate(d["plies"], 1):
        a, b = ply["span_mm"]
        number(a, 0, L, f"第 {i} 层起点")
        number(b, a, L, f"第 {i} 层终点")
        if a == b:
            raise ValueError(f"第 {i} 层长度不能为零")
        breaks.update((a, b))
        number(ply["angle_deg"], -90, 90, f"第 {i} 层纤维角")
        number(ply["seam_deg"], 0, 359.999999, f"第 {i} 层接缝角")
        number(ply["lap_mm"], 0, 300, f"第 {i} 层搭接")
        mat = c["materials"][ply["material"]]
        for key in ("supplier", "sku", "source"):
            if not isinstance(mat.get(key), str) or not mat[key].strip():
                raise ValueError("请填写碳布供应商、型号和资料来源")
        for k, lo, hi in (
            ("cured_mm", .001, 10), ("roll_mm", 10, 4000),
            ("fibre_gsm", 1, 3000), ("resin_fraction", 0, .99),
        ):
            number(mat[k], lo, hi, k)
        for k, lo, hi in (
            ("E1_GPa", .001, 2000), ("E2_GPa", .001, 2000),
            ("G12_GPa", .001, 2000), ("density", 1, 30000), ("nu12", -.49, .49),
        ):
            number(mat["elastic"][k], lo, hi, k)
    if sum(len(row["positions_mm"]) for row in d["parts"]) > 40:
        raise ValueError("最多支持 40 个配件安装位置")
    for row in d["parts"]:
        spec = c["parts"][row["id"]]
        if spec.get("kind") not in ("seat", "guide", "tip", "other"):
            raise ValueError("配件类别无效")
        for key in ("brand", "model", "size"):
            if not isinstance(spec.get(key), str) or not spec[key].strip():
                raise ValueError("请填写配件品牌、型号和规格")
        if spec.get("bore_mm") is not None:
            number(spec["bore_mm"], .01, 200, "安装孔径")
        number(spec["mass_g"], 0, 1000, "配件质量")
        for key, hi, label in (("ring_height_mm", 200, "导环高度"), ("reel_height_mm", 300, "渔轮出线高度")):
            if spec.get(key) is not None:
                number(spec[key], 0, hi, label)
        for x in row["positions_mm"]:
            breaks.add(number(x, 0, L, "配件位置"))
    reels = [x for row in d["parts"] if c["parts"][row["id"]].get("kind") == "seat"
             and c["parts"][row["id"]].get("reel_height_mm") is not None for x in row["positions_mm"]]
    if len(reels) > 1:
        raise ValueError("只能有一个轮座填写渔轮出线高度")
    for a, b, extra in reinforcements(case):
        number(extra, 0, 1e6, "附加 EI")
        breaks.update((a, b))
    cuts = sorted(breaks)
    if sum(math.ceil((b - a) / mesh) for a, b in zip(cuts, cuts[1:])) > 140:
        raise ValueError("网格单元过多，请增大间距")
    if p["mode"] not in PRESETS:
        raise ValueError("未知抛投模式")
    for k, lo, hi in (
        ("stroke_s", .02, 5), ("stroke_deg", 1, 175), ("payload_g", .01, 500),
        ("drop_m", .005, 30), ("spool_g", .01, 500),
        ("brake", 0, 10), ("release_s", 0, 5), ("dt_s", .00002, .003),
        ("end_s", .01, 3),
    ):
        number(p[k], lo, hi, k)
    if p.get("line_EA_N") is not None:
        number(p["line_EA_N"], .01, 1e6, "线拉伸刚度 EA")
    else:
        number(p.get("line_N_m"), .01, 2000, "line_N_m")
    if p.get("rod_damping_ratio") is not None:
        number(p["rod_damping_ratio"], 0, .5, "竿身阻尼比")
    if p.get("guide_side") not in (None, "below", "above"):
        raise ValueError("导环朝向无效")
    if "poses" in p:
        pose_driver(p)
    if p["end_s"] / p["dt_s"] > 6000:
        raise ValueError("抛投积分步数超过 6000，请缩短时长或检查步长")
    return case


def static(case):
    metrics, curve, sections = evaluate(case)
    cuts, shapes, parts, _ = plan(case["design"], case["catalog"])
    return dict(
        rolls=roll_layouts(case["design"], case["catalog"], cuts, shapes),
        metrics=metrics, blank=evaluate(case, bare=True)[0], curve=curve.tolist(), parts=parts,
        cuts=[{k: v for k, v in c.items() if not k.startswith("_")} for c in cuts],
        stiffness=[[s["start_mm"], s["end_mm"], s["EI_Nm2"], s["blank_EI_Nm2"]] for s in sections],
    )


def validate_search(body, case):
    original = preset(case["motion"]["mode"])
    variables, limits = body["variables"], body["limits"]
    if not isinstance(variables, dict) or not isinstance(limits, dict):
        raise ValueError("候选值和约束应为对象")
    if body["minimize"] not in ("mass_g", "swing_kg_m2", "cg_mm"):
        raise ValueError("工作台仅支持质量、挥动惯量和重心三个目标")
    if set(variables) != set(original["variables"]):
        raise ValueError("请保留当前模板支持的搜索参数")
    total = 1
    for key, values in variables.items():
        if not isinstance(values, list) or not 1 <= len(values) <= 12:
            raise ValueError("每个搜索参数需有 1–12 个候选值")
        total *= len(values)
        for value in values:
            if key.endswith(".material"):
                if type(value) is not str or value not in case["catalog"]["materials"]:
                    raise ValueError("未知候选材料")
            else:
                number(value, -90, 12000, key)
    if total > 144:
        raise ValueError("组合太多，每次最多计算 144 组")
    if not set(limits) <= set(METRICS):
        raise ValueError("未知约束")
    for low, high in limits.values():
        number(low, -1e10, 1e10, "约束下限")
        number(high, low, 1e10, "约束上限")


def sweep(body, case):
    validate_search(body, case)
    variables, limits = body["variables"], body["limits"]
    rows, best = scan(
        dict(case=case, variables=variables, limits=limits, minimize=body["minimize"]),
        validate_trial=validate,
    )
    for row in rows:
        row["outside"] = [
            key for key, (lo, hi) in limits.items()
            if "metrics" in row and not lo <= row["metrics"][key] <= hi
        ]
    return dict(current=evaluate(case)[0], best=best, rows=[
        {k: v for k, v in row.items() if k not in ("curve", "EI")} for row in rows
    ])


def check_targets(targets, L):
    for t in targets:
        if not isinstance(t, dict):
            raise ValueError("目标格式不对")
        if set(t) == {"mass_g"}:
            number(t["mass_g"], 0.1, 5000, "目标竿重 g")
            continue
        if "action" in t:
            if not {"action", "load_g"} <= set(t) <= {"action", "load_g", "angle_deg"}:
                raise ValueError("目标格式不对")
            number(t["action"], 0.05, 0.95, "目标调性")
            number(t["load_g"], 0.1, 20000, "挂重 g")
            number(t.get("angle_deg", 0), 0, 90, "举竿角度")
            continue
        if not {"load_g", "drop_mm"} <= set(t) <= {"load_g", "x_mm", "drop_mm", "angle_deg"}:
            raise ValueError("目标格式不对")
        number(t["load_g"], 0.1, 20000, "挂重 g")
        number(t["drop_mm"], -L, L, "下垂 mm")
        if "angle_deg" in t:
            number(t["angle_deg"], 0, 90, "举竿角度")
        if "x_mm" in t:
            number(t["x_mm"], 1, L, "位置 mm")


def load_cases(cases):
    if not isinstance(cases, list) or not 1 <= len(cases) <= 8:
        raise ValueError("请给出 1–8 组挂重和角度")
    out = []
    for c in cases:
        if not isinstance(c, dict) or not set(c) <= {"load_g", "angle_deg"}:
            raise ValueError("挂重和角度格式不对")
        out.append((number(c["load_g"], 0.1, 20000, "挂重 g"),
                    number(c.get("angle_deg", 0), 0, 90, "举竿角度")))
    return out


def bend_curves(case, cases, bare, gravity):
    """True bent shape (x, y down, arc length; mm) for each load and butt angle."""
    _, beam, rows, _ = build(case, bare=bare)
    nodal = beam.M[1::3, 1::3].sum(0)
    out = []
    for load, angle in load_cases(cases):
        pts = tip_bend(rows, load * 9.81 / 1000, nodal if gravity else None, angle_deg=angle)
        s = np.r_[0.0, np.cumsum(np.hypot(*np.diff(pts, axis=0).T))]
        pick = np.unique(np.r_[np.linspace(0, len(s) - 1, min(len(s), 240)).round().astype(int), len(s) - 1])
        try:
            act = action_of(pts)
        except ValueError:
            act = None
        out.append(dict(load_g=load, angle_deg=angle, action=act,
                        points=np.column_stack([pts[pick], s[pick]]).round(3).tolist()))
    return dict(curves=out, mass_g=float(nodal.sum() * 1000))


def flags(body):
    bare, gravity = body.get("bare", True), body.get("gravity", False)
    if not isinstance(bare, bool) or not isinstance(gravity, bool):
        raise ValueError("试件和自重选项格式不对")
    return bare, gravity


def curves(body, case):
    bare, gravity = flags(body)
    data = bend_curves(case, body["cases"], bare, gravity)
    targets = body.get("targets", [])
    if not isinstance(targets, list) or len(targets) > 12:
        raise ValueError("最多 12 个目标")
    check_targets(targets, case["design"]["length_mm"])
    data["predicted"] = inverse_predict(case, targets, bare=bare, gravity=gravity).tolist() if targets else []
    return data


def animate(body, case):
    """Load ramp to the estimated break, or butt-angle ramp to 90 degrees or the break."""
    bare, gravity = flags(body)
    mode = body["mode"]
    if mode not in ("load", "angle"):
        raise ValueError("未知的播放方式")
    load = number(body.get("load_g", 0), 0, 20000, "挂重 g")
    if mode == "angle" and load <= 0:
        raise ValueError("角度播放需要大于 0 的挂重")
    angle = number(body.get("angle_deg", 0), 0, 90, "举竿角度")
    limit = number(body.get("strain_limit_pct", 1.0), 0.05, 5, "断裂应变 %") / 100
    _, beam, rows, _ = build(case, bare=bare)
    masses = beam.M[1::3, 1::3].sum(0) if gravity else None
    return strength.sequence(rows, mode, load, angle, masses, limit)


def inverse(body, case):
    """Fit chosen mandrel diameters and ply ends to static bend targets."""
    variables, targets = body["variables"], body["targets"]
    if not isinstance(variables, dict) or not 1 <= len(variables) <= 8:
        raise ValueError("请选择 1–8 个可调参数")
    if not isinstance(targets, list) or not 1 <= len(targets) <= 12:
        raise ValueError("请填写 1–12 个目标")
    L = case["design"]["length_mm"]
    steps = {}
    for path, bounds in variables.items():
        bits = path.split(".") if isinstance(path, str) else []
        if bits[:2] == ["design", "mandrel_mm"] and len(bits) == 3 and bits[2] in ("0", "1"):
            hi, steps[path] = 150, 0.01
        elif (len(bits) == 5 and bits[:2] == ["design", "plies"] and bits[3] == "span_mm"
              and bits[2] in [str(i) for i in range(len(case["design"]["plies"]))]
              and bits[4] in ("0", "1")):
            hi, steps[path] = L, 1.0
        else:
            raise ValueError("工作台只支持反推芯模直径和铺层起止位置")
        if not isinstance(bounds, list) or len(bounds) != 2:
            raise ValueError("范围应为两个数字")
        low = number(bounds[0], 0, hi, "范围下限")
        number(bounds[1], low, hi, "范围上限")
    check_targets(targets, L)
    bare, gravity = flags(body)
    acts = [t for t in targets if "action" in t]
    if acts:
        try:
            inverse_predict(case, acts, bare=bare, gravity=gravity)
        except ValueError:
            raise ValueError("调性目标所用的挂重和角度下，当前设计的竿基本没有弯，算不出调性。请换个挂重或角度。") from None
    res = inverse_solve(
        dict(case=case, variables=variables, targets=targets, bare=bare,
             gravity=gravity, tol_mm=1.0, tol_g=0.5, tol_action=0.01),
        validate_trial=validate, steps=steps,
    )
    cases = list(body.get("cases", []))
    for t in targets:
        if "load_g" in t:
            c = {"load_g": t["load_g"], "angle_deg": t.get("angle_deg", 0)}
            # Keep the server's number type stable for the client's matching.
            if c not in cases:
                cases.append(c)
    found = res.pop("case")
    res["curves"] = bend_curves(found, cases[:8], bare, gravity)["curves"] if cases else []
    res["mass_g"] = float(inverse_predict(found, [{"mass_g": 1}], bare=bare)[0])
    return res


def cast_result(case):
    a, states, drive, path, offsets = cast(case, include_path=True, include_drive=True)
    if not np.isfinite(a).all() or not np.isfinite(states).all() or not np.isfinite(drive).all():
        raise ValueError("积分未得到有限结果；请检查时间步和输入")
    peak_steps = [np.hypot(drive[:,1], drive[:,2]).argmax(),
                  abs(drive[:,3]).argmax(), abs(drive[:,4]).argmax()]
    step = max(1, math.ceil(len(a) / 480))
    frames = np.unique(np.r_[np.arange(0, len(a), step), len(a)-1, peak_steps,
                             a[:, 5].argmax(), a[:, 6].argmax(), a[:, 8].argmax()])
    nodes = states[frames, :-3].reshape(len(frames), -1, 3)
    rod = nodes[:, :, :2]
    # 线实际经过的点：节点位置 + 偏置 × 截面法向 (-sinθ, cosθ)，与求解器一致
    theta = nodes[:, path, 2]
    line_points = rod[:, path] + offsets[None, :, None] * np.stack([-np.sin(theta), np.cos(theta)], -1)
    return dict(
        rods=rod.tolist(), path=path.tolist(), line_points=line_points.tolist(), drive=drive.tolist(),
        frame_steps=frames.tolist(), drive_peaks=np.searchsorted(frames, peak_steps).tolist(),
        butt_deg=np.rad2deg(np.pi/2-states[frames, 2]).tolist(),
        peak_speed=float(a[:, 5].max()), peak_tension=float(a[:, 6].max()),
        balance_error=float(abs(a[:, -1]).max()),
        trace=a[frames, :9].tolist(),
    )


def draft_zip(case):
    stream = BytesIO()
    with TemporaryDirectory(prefix="openrod-") as tmp, ZipFile(stream, "w", ZIP_DEFLATED) as zipf:
        out = Path(tmp)
        write_case(case, out, dynamic=False)
        for file in sorted(out.iterdir()):
            zipf.write(file, file.name)
        zipf.writestr("DRAFT.txt", "Uncalibrated research draft. Not a released manufacturing pattern.\n")
    return stream.getvalue()


def local_server():
    """优先用固定端口，浏览器里存的外观搭配和自制零件下次启动还在；端口被占用时退回随机端口。"""
    try:
        return HTTPServer(("127.0.0.1", FIXED_PORT), Handler)
    except OSError as exc:
        if exc.errno != errno.EADDRINUSE:
            raise
        return HTTPServer(("127.0.0.1", 0), Handler)


class Handler(BaseHTTPRequestHandler):
    def reply(self, data, kind, *, status=HTTPStatus.OK, filename=None):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(data)

    def json(self, data, status=HTTPStatus.OK):
        self.reply(json.dumps(data, ensure_ascii=False, allow_nan=False).encode(), "application/json; charset=utf-8", status=status)

    def allowed(self):
        hosts = {f"{host}:{self.server.server_port}" for host in ("localhost", "127.0.0.1")}
        host = self.headers.get("Host")
        origin = self.headers.get("Origin")
        return host in hosts and (origin is None or origin == "http://" + host)

    def appearance(self):
        """外观搭配标签页：examples/appearance 里的独立页面，嵌在工作台的 iframe 中。"""
        name = urlsplit(self.path).path.removeprefix("/appearance/") or "dressup.html"
        if name not in APPEARANCE_FILES:
            return self.json({"error": "页面不存在"}, HTTPStatus.NOT_FOUND)
        kind = "text/html; charset=utf-8" if name.endswith(".html") else "text/javascript; charset=utf-8"
        if name.endswith(".glb"):
            kind = "model/gltf-binary"
        data = (APPEARANCE / name).read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'; frame-ancestors 'self'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not self.allowed():
            return self.json({"error": "仅允许本机访问"}, HTTPStatus.FORBIDDEN)
        assets = {
            "/": ("workbench.html", "text/html; charset=utf-8"),
            "/ui.css": ("workbench.css", "text/css; charset=utf-8"),
            "/ui.js": ("workbench.js", "text/javascript; charset=utf-8"),
        }
        if self.path in assets:
            filename, mime = assets[self.path]
            return self.reply((HERE / filename).read_bytes(), mime)
        if urlsplit(self.path).path.startswith("/appearance/"):
            return self.appearance()
        if self.path in [f"/api/preset/{name}" for name in PRESETS]:
            return self.json(preset(self.path.rsplit("/", 1)[1]))
        self.json({"error": "页面不存在"}, HTTPStatus.NOT_FOUND)

    def do_POST(self):
        if not self.allowed() or self.headers.get_content_type() != "application/json":
            return self.json({"error": "仅接受本机 JSON 请求"}, HTTPStatus.FORBIDDEN)
        if self.path not in ("/api/bend", "/api/check", "/api/static", "/api/cast", "/api/sweep", "/api/draft", "/api/inverse", "/api/curves", "/api/animate"):
            return self.json({"error": "接口不存在"}, HTTPStatus.NOT_FOUND)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 1 <= length <= 262144:
                raise ValueError("输入过大或为空")
            body = json.loads(self.rfile.read(length))
            case = validate(body["case"])
            if self.path == "/api/bend":
                force = number(body["force"], 0, 50, "竿尖载荷 N")
                _, beam, rows, _ = build(case, bare=body.get("bare") is True)
                masses = (beam.M[1::3, 1::3].sum(axis=1)
                          if body.get("gravity") is True else None)
                return self.json([tip_bend(rows, force * ratio, masses).tolist()
                                  for ratio in (0.5, 1)])
            if self.path == "/api/check":
                validate_search(body, case)
                static(case)
                return self.json({"ok": True})
            if self.path == "/api/draft":
                data = draft_zip(case)
            else:
                data = {"/api/static": static, "/api/cast": cast_result,
                        "/api/sweep": lambda c: sweep(body, c),
                        "/api/inverse": lambda c: inverse(body, c),
                        "/api/curves": lambda c: curves(body, c),
                        "/api/animate": lambda c: animate(body, c)}[self.path](case)
                return self.json(data)
        except (ValueError, KeyError, IndexError, TypeError, AttributeError, ArithmeticError, RecursionError, np.linalg.LinAlgError) as exc:
            return self.json({"error": f"算不了这份设计：{exc}"}, HTTPStatus.UNPROCESSABLE_ENTITY)
        self.reply(data, "application/zip", filename="OpenRod-manufacturing-draft.zip")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    with HTTPServer(("127.0.0.1", args.port), Handler) as server:
        print(f"OpenRod 工作台：http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
