"""Draft cut plans for a straight tapered mandrel. Millimetres, grams, degrees."""

import argparse
import csv
import json
import math
from collections import Counter
from pathlib import Path
from xml.sax.saxutils import escape

import numpy as np

from . import nesting
from .assembly import seat_span


def develop(length, d0, d1, angle, lap):
    """Unroll a cone at ply mid-thickness. Positive fibre angle goes toward +Y."""
    if not (
        length > 0 and d0 >= d1 > 0 and -90 <= angle <= 90 and 0 <= lap < math.pi * d1
    ):
        raise ValueError("Invalid taper, fibre angle or overlap")
    s = math.hypot(length, (d0 - d1) / 2)
    k = (d0 - d1) / (2 * s)
    # Symmetric sector plus a constant tangential allowance on the two radial edges.
    ends = []
    for x, d in [(0, d0), (s, d1)]:
        u = np.linspace(-math.pi, math.pi, 257)
        a = k * u
        dx = d * np.sin(a / 2) ** 2 / k if k else np.zeros_like(u)
        ends.append(
            np.c_[x + dx, d * u * np.sinc(a / np.pi) / 2 + lap * np.sign(u) / 2]
        )
    p = np.vstack([ends[0], ends[1][::-1]])
    c, b = np.cos(np.deg2rad(angle)), np.sin(np.deg2rad(angle))
    p = p @ np.array([[c, -b], [b, c]])
    p -= p.min(axis=0)
    if not np.isfinite(p).all():
        raise ValueError("Non-finite geometry")
    area = s * (math.pi * (d0 + d1) / 2 + lap)
    return p, area


def plan(design, catalog, *, pack=True):
    """Cut list, piece outlines, hardware and BOM. ``pack=False`` skips roll nesting."""
    L = design["length_mm"]
    D, d = design["mandrel_mm"]
    if not (L > 0 and D >= d > 0 and design["plies"]):
        raise ValueError("Check mandrel")

    def core(x):
        return D + (d - D) * x / L

    cuts = []
    shapes = []
    layers = []
    hardware = []
    totals = Counter()
    packing = {}
    for i, p in enumerate(design["plies"], 1):
        a, b = p["span_mm"]
        if not (0 <= a < b <= L and 0 <= p["seam_deg"] < 360):
            raise ValueError(f"Check ply {i}")
        if any(a < x < b for lo, hi, t in layers for x in (lo, hi)):
            raise ValueError(
                f"Ply {i} crosses a thickness step. Review geometry before cutting."
            )
        under = sum(t for lo, hi, t in layers if lo <= a and hi >= b)
        m = catalog["materials"][p["material"]]
        t = m["cured_mm"]
        if not (
            t > 0
            and m["roll_mm"] > 0
            and m["fibre_gsm"] > 0
            and 0 <= m["resin_fraction"] < 1
        ):
            raise ValueError("Check material data")
        r0, r1 = core(a) + 2 * under + t, core(b) + 2 * under + t
        lap = p["lap_mm"]
        poly, area = develop(b - a, r0, r1, p["angle_deg"], lap)
        feed, width = poly.max(axis=0)
        if width > m["roll_mm"] - design["edge_mm"] * 2:
            raise ValueError(
                f"Ply {i} needs {width:.2f} mm across roll; redesign or qualify a splice"
            )
        layers.append((a, b, t))
        mass = area * 1e-6 * m["fibre_gsm"] / (1 - m["resin_fraction"])
        cuts.append(
            dict(
                order=i,
                role=p["role"],
                supplier=m["supplier"],
                sku=m["sku"],
                angle_deg=p["angle_deg"],
                seam_deg=p["seam_deg"],
                from_mm=a,
                to_mm=b,
                lap_mm=lap,
                shape="rectangle" if D == d else "sector",
                butt_arc_mm=math.pi * r0 + lap,
                tip_arc_mm=math.pi * r1 + lap,
                feed_mm=feed,
                width_mm=width,
                area_m2=area * 1e-6,
                prepreg_g=mass,
            )
        )
        shapes.append(poly)

    for part in design["parts"]:
        spec = catalog["parts"][part["id"]]
        for x in part["positions_mm"]:
            if not 0 <= x <= L:
                raise ValueError("Part outside blank")
            def diameter(station):
                return core(station) + 2 * sum(t for lo, hi, t in layers if lo <= station <= hi)

            od = diameter(x)
            seat = spec["kind"] == "seat"
            a, b = seat_span(spec, x, L) if seat else (x, x)
            stations = {a, b, *(v for lo, hi, _ in layers for v in (lo, hi) if a < v < b)}
            max_od = max(map(diameter, stations))
            bore = spec.get("bore_mm")
            if bore is not None and bore < max_od:
                raise ValueError("Part bore smaller than nominal blank · 安装孔径小于覆盖区间最大竿径")
            hardware.append(
                dict(
                    part=part["id"],
                    kind=spec["kind"],
                    brand=spec["brand"],
                    model=spec["model"],
                    size=spec["size"],
                    x_mm=x,
                    blank_od_mm=od,
                    radial_gap_mm=(bore - od) / 2 if bore else "",
                    seat_start_mm=a if seat else "",
                    seat_end_mm=b if seat else "",
                    seat_od_mm=spec.get("seat_od_mm", 20) if seat else "",
                    max_blank_od_mm=max_od,
                    min_radial_gap_mm=(bore-max_od)/2 if bore else "",
                    mass_g=spec.get("mass_g", ""),
                    review=spec["review"],
                )
            )
    if design["edge_mm"] < 0 or design["gap_mm"] < 0:
        raise ValueError("Negative cutting margin")
    copies = design.get("copies", 1)
    if not (isinstance(copies, int) and not isinstance(copies, bool) and 1 <= copies <= 50):
        raise ValueError("Copies per layout must be a whole number 1-50")
    # Shape-aware strip packing (see nesting.py). Fibre stays along +X: pieces
    # may turn 180 degrees but are never mirrored. The older bounding-box
    # packing is kept as a fallback and for comparison.
    gap, edge = design["gap_mm"], design["edge_mm"]
    for key in dict.fromkeys(p["material"] for p in design["plies"]) if pack else ():
        roll = catalog["materials"][key]["roll_mm"]
        idx = [j for j, p in enumerate(design["plies"]) if p["material"] == key]
        pieces = [shapes[j] for j in idx for _ in range(copies)]
        old_len, old = nesting.boxes(pieces, roll, edge, gap)
        try:
            new_len, new = nesting.skyline(pieces, roll, edge, gap)
        except ValueError:          # the box layout above already fits
            new_len, new = math.inf, None
        length, place, method = (new_len, new, "shape") if new_len < old_len else (old_len, old, "boxes")
        for n, j in enumerate(idx):
            mine = place[n * copies:(n + 1) * copies]
            x, y, flip = mine[0]
            cuts[j].update(roll_x_mm=x, roll_y_mm=y, turned=bool(flip))
            cuts[j]["_copies"] = [(float(a), float(b), bool(c)) for a, b, c in mine]
            cuts[j]["_boxes_length_mm"] = old_len
        totals[key] = length
        packing[key] = dict(method=method, length_mm=length, boxes_length_mm=old_len, copies=copies)
    bom = []
    for key, length in totals.items():
        m = catalog["materials"][key]
        bom.append(
            dict(
                supplier=m["supplier"],
                item=m["sku"],
                qty=length / 1000 / packing[key]["copies"],
                unit="roll_m",
                source=m["source"],
            )
        )
    for key, count in Counter(p["part"] for p in hardware).items():
        spec = catalog["parts"][key]
        bom.append(
            dict(
                supplier=spec["brand"],
                item=spec["model"] + " " + spec["size"],
                qty=count,
                unit="pcs",
                source=spec.get("source") or catalog["parts_source"],
            )
        )
    return cuts, shapes, hardware, bom


def roll_layouts(design, catalog, cuts, shapes):
    """Roll coordinates in millimetres, with SVG origin at the upper left.

    With ``design["copies"]`` > 1 the sheet holds that many rods' pieces.
    """
    groups = {}
    copies = design.get("copies", 1)
    for ply, row, poly in zip(design["plies"], cuts, shapes, strict=True):
        key = ply["material"]
        mat = catalog["materials"][key]
        width = mat["roll_mm"]
        group = groups.setdefault(key, dict(material=key, width_mm=width, copies=copies,
            length_mm=0, area_m2=0, prepreg_g=0, pieces=[]))
        spots = row.get("_copies") or [(row["roll_x_mm"], row["roll_y_mm"], row.get("turned", False))]
        for copy, (x, y, flip) in enumerate(spots, 1):
            xy = (nesting.turned(poly) if flip else poly) + [x, y]
            points = " ".join(f"{u:.5f},{width-v:.5f}" for u, v in xy)
            group["pieces"].append(dict(order=row["order"], copy=copy, turned=bool(flip),
                x_mm=x, y_mm=y, points=points))
            group["length_mm"] = max(group["length_mm"], x + row["feed_mm"])
            group["area_m2"] += row["area_m2"]
            group["prepreg_g"] += row["prepreg_g"]
    for group in groups.values():
        rows = [r for p, r in zip(design["plies"], cuts) if p["material"] == group["material"]]
        group["boxes_length_mm"] = rows[0].get("_boxes_length_mm", group["length_mm"])
    return list(groups.values())


def export(design, catalog, out):
    cuts, shapes, parts, bom = plan(design, catalog)
    out = Path(out)
    out.mkdir(exist_ok=True, parents=True)
    # Section boundaries for a beam mesh. No assumed elastic constants.
    stations = sorted(
        {
            0,
            design["length_mm"],
            *(x for p in design["plies"] for x in p["span_mm"]),
            *(p["x_mm"] for p in parts),
        }
    )
    profile = []
    for a, b in zip(stations, stations[1:]):
        active = [r for r in cuts if r["from_mm"] <= a and r["to_mm"] >= b]
        if not active:
            raise ValueError("Uncovered mandrel interval")
        wall = sum(
            catalog["materials"][design["plies"][r["order"] - 1]["material"]][
                "cured_mm"
            ]
            for r in active
        )
        D, d = design["mandrel_mm"]
        profile.append(
            dict(
                start_mm=a,
                end_mm=b,
                ply_order="/".join(str(r["order"]) for r in active),
                nominal_wall_mm=wall,
                mid_od_mm=D + (d - D) * (a + b) / (2 * design["length_mm"]) + 2 * wall,
            )
        )
    for name, rows in (
        ("profile", profile),
        ("layup", cuts),
        ("assembly", parts),
        ("bom", bom),
    ):
        with (out / (name + ".csv")).open("w", newline="", encoding="utf-8-sig") as f:
            if name == "assembly" and not rows:
                f.write(
                    "part,kind,brand,model,size,x_mm,blank_od_mm,radial_gap_mm,seat_start_mm,seat_end_mm,seat_od_mm,max_blank_od_mm,min_radial_gap_mm,mass_g,review\n"
                )
            if rows:
                w = csv.DictWriter(f, fieldnames=[k for k in rows[0] if not k.startswith("_")])
                w.writeheader()
                for row in rows:
                    w.writerow(
                        {
                            k: round(v, 6) if isinstance(v, float) else v
                            for k, v in row.items()
                            if not k.startswith("_")
                        }
                    )
    for group, sheet in enumerate(roll_layouts(design, catalog, cuts, shapes), 1):
        m = catalog["materials"][sheet["material"]]
        roll, length = sheet["width_mm"], sheet["length_mm"]
        paths, marks = [], []
        for piece in sheet["pieces"]:
            row = cuts[piece["order"] - 1]
            paths.append(f'<polygon points="{piece["points"]}"/>')
            tag = f'P{row["order"]}' + (f'-{piece["copy"]}' if sheet["copies"] > 1 else "")
            marks.append(
                f'<text x="{piece["x_mm"] + 2}" y="{roll - piece["y_mm"] - 2}">{tag} / {row["angle_deg"]}°{" ↻" if piece["turned"] else ""}</text>'
            )
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="{length}mm" height="{roll}mm" viewBox="0 0 {length} {roll}"><title>DRAFT {escape(m["sku"])} · fibre +X</title><g id="outline" fill="#d6e9e5" stroke="#12525b" stroke-width=".2">{"".join(paths)}</g><g id="notes" font-size="3">{"".join(marks)}</g></svg>'
        (out / f"roll-{group}.svg").write_text(svg, encoding="utf-8")
    for name, obj in [("design", design), ("catalog", catalog)]:
        (out / (name + ".json")).write_text(
            json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("design", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    export(
        json.loads(args.design.read_text(encoding="utf-8")),
        json.loads(args.design.with_name("catalog.json").read_text(encoding="utf-8")),
        args.out,
    )
