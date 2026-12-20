"""Optional installed mass beyond the catalog, all positions from the butt."""

import math
import csv

import numpy as np


def reinforcements(case):
    """Effective incremental bending rigidity, calibrated per installed part."""
    design = case["design"]
    spans = []
    for group in design["parts"]:
        spec = case["catalog"]["parts"][group["id"]]
        back, front, extra = (spec.get(key, 0) for key in
                              ("toward_butt_mm", "toward_tip_mm", "extra_EI_Nm2"))
        if any(type(v) not in (int, float) or not math.isfinite(v) or v < 0
               for v in (back, front, extra)):
            raise ValueError("配件加固长度和附加 EI 必须为非负有限数")
        if not extra:
            continue
        if not back + front or not str(spec.get("EI_basis") or "").strip():
            raise ValueError("请填写配件加固长度和附加 EI 依据")
        for x in group["positions_mm"]:
            start, end = x - back, x + front
            if not 0 <= start < end <= design["length_mm"]:
                raise ValueError("配件加固区间超出竿身")
            spans.append((start, end, extra))
    return spans


def sleeve(finish):
    """Concentric smooth sleeve. Symmetric diameter tolerances, exact OD."""
    bore, shaft = finish["hoodBore"], finish["shaftOD"]
    bt, st = finish["boreTol"], finish["shaftTol"]
    outer = finish["hoodDiameter"]
    if not (0 <= bt < bore and 0 <= st < shaft and 0 < bore < outer):
        raise ValueError("请检查轮帽内外径及公差")
    wall = (outer - bore - bt) / 2
    gap = bore - shaft - bt - st
    if wall <= 1e-10:
        raise ValueError("轮帽最小壁厚必须大于零")
    if gap <= 1e-10:
        raise ValueError("轮帽与配合轴未保证正间隙")
    volume = math.pi * (outer**2 - bore**2) * finish["hoodLength"] / 4000
    return dict(bore_mm=bore, bore_tol_mm=bt, shaft_od_mm=shaft, shaft_tol_mm=st,
                min_wall_mm=wall, min_gap_mm=gap, max_gap_mm=bore-shaft+bt+st,
                volume_cm3=volume)


def seat_span(spec, x, length):
    size = spec.get("seat_length_mm", 100)
    od = spec.get("seat_od_mm", 20)
    if any(type(v) not in (int, float) or not math.isfinite(v) or v <= 0
           for v in (size, od)):
        raise ValueError("轮座长度和外径必须为正")
    if od <= (spec.get("bore_mm") or 0):
        raise ValueError("轮座外径必须大于安装孔径")
    a, b = x - size/2, x + size/2
    if not 0 <= a < b <= length:
        raise ValueError("轮座超出竿体，请检查轮座长度和中心位置")
    return a, b


def accessories(case):
    finish = case.get("finish", {})
    d = case["design"]
    seats = sorted(seat_span(spec, x, d["length_mm"])
                   for group in d["parts"]
                   if (spec := case["catalog"]["parts"][group["id"]])["kind"] == "seat"
                   for x in group["positions_mm"])
    if any(b + finish.get("hoodLength", 0) > c
           for (_, b), (c, _) in zip(seats, seats[1:])):
        raise ValueError("轮座或轮帽与下一轮座重叠")
    rows = []

    def add(kind, start, length, diameter, mass):
        end = start + length
        if not (math.isfinite(mass) and 0 <= mass <= 1000):
            raise ValueError("配件附加质量超出范围")
        if not 0 <= start < end <= d["length_mm"]:
            raise ValueError("握把或轮帽超出竿体，请检查安装位置与长度")
        rows.append(dict(kind=kind, start_mm=start, end_mm=end, length_mm=length,
                         outer_diameter_mm=diameter, extra_mass_g=mass))

    if finish.get("grip", "none") != "none" and finish.get("gripLength", 0):
        if seats and finish["gripLength"] > seats[0][0]:
            raise ValueError("后握与轮座重叠，请缩短后握或移动轮座")
        add(finish["grip"], 0, finish["gripLength"], finish.get("gripDiameter", 23),
            finish.get("gripMass", 0))
    if "hoodLength" in finish:
        for _, end in seats:
            mode = finish.get("hoodMode", "manual")
            info = sleeve(finish) if mode in ("smooth", "density") else {}
            mass = finish.get("hoodMass", 0)
            if mode == "density":
                mass = info["volume_cm3"] * finish["hoodDensity"]
                info["density_g_cm3"] = finish["hoodDensity"]
            add("hood", end, finish["hoodLength"], finish["hoodDiameter"], mass)
            rows[-1].update(info)
    return rows


def add_mass(matrix, x, rows):
    """Integrate uniform mass times linear shape functions over clipped spans."""
    for row in rows:
        if not row["extra_mass_g"]:
            continue
        density = row["extra_mass_g"] / (1000 * row["length_mm"])
        for i, (a, b) in enumerate(zip(x, x[1:])):
            lo, hi = max(a, row["start_mm"]), min(b, row["end_mm"])
            if hi <= lo:
                continue
            half = (hi - lo) / 2
            for sign in (-1, 1):
                t = ((hi + lo)/2 + sign*half/math.sqrt(3) - a)/(b-a)
                block = density * half * np.outer([1-t, t], [1-t, t])
                for axis in (0, 1):
                    j = i*3 + axis
                    ids = [j, j+3]
                    matrix[np.ix_(ids, ids)] += block


def export_accessories(case, out):
    rows = accessories(case)
    if not rows:
        return
    with (out / "accessories.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for row in rows for k in row)))
        writer.writeheader()
        writer.writerows(rows)
    height = 48 + 85*len(rows)
    width = max(360, max(r["length_mm"] for r in rows)+100)
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}mm" height="{height}mm" viewBox="0 0 {width} {height}">',
           '<g font-family="sans-serif" font-size="5" fill="#173434">',
           '<text x="15" y="12">OpenRod / DRAFT / mm / nominal profiles / seat spans in assembly.csv</text>',
           '<text x="15" y="22">Verify bore, wall, threads and clearances before fabrication. X from butt.</text>']
    for i, row in enumerate(rows):
        y = 72 + 85*i
        length, diameter = row["length_mm"], row["outer_diameter_mm"]
        label = row["kind"] if row["kind"] in ("eva", "cork", "wrap", "hood") else "grip"
        svg.extend([
            f'<text x="15" y="{y-32}">{label} / X {row["start_mm"]:g} to {row["end_mm"]:g} / L {length:g} / OD {diameter:g} / added {row["extra_mass_g"]:g} g</text>',
            f'<rect x="15" y="{y-diameter/2}" width="{length}" height="{diameter}" stroke="#173434" stroke-width=".25" fill="none"/>',
            f'<path d="M10 {y}h{length+10}" stroke="#966331" stroke-width=".2" stroke-dasharray="4 1"/>'])
        if "bore_mm" in row:
            bore = row["bore_mm"]
            for sign in (-1, 1):
                svg.append(f'<path d="M15 {y+sign*bore/2}h{length}" stroke="#173434" stroke-width=".2" stroke-dasharray="2 1"/>')
            for dia in (diameter, bore):
                svg.append(f'<circle cx="{width-45}" cy="{y}" r="{dia/2}" stroke="#173434" stroke-width=".25" fill="none"/>')
            svg.append(f'<text x="15" y="{y+35}">Smooth ID {bore:g} +/-{row["bore_tol_mm"]:g} / shaft {row["shaft_od_mm"]:g} +/-{row["shaft_tol_mm"]:g} / diametral gap {row["min_gap_mm"]:.4f} to {row["max_gap_mm"]:.4f}</text>')
    (out / "accessories.svg").write_text("\n".join(svg + ["</g></svg>"]), encoding="utf-8")
