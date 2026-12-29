"""Подвес для колье на автомобильное зеркало: параметрическая 3D-модель.

Геометрия снята с кадра клипа: плоская дуга с П-образным центральным крюком
и двумя круглыми отверстиями на концах для цепочки.

Запуск:
    python make_hanger.py            # пишет necklace_hanger.stl и necklace_hanger.scad
    python make_hanger.py --preview  # ещё и preview.png
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np
import trimesh
from shapely.geometry import LineString, Point, Polygon

# --- размеры, мм -----------------------------------------------------------
W = 5.0          # ширина планки в плоскости (толщина на виде спереди)
T = 4.0          # толщина детали (высота печати, лежит плашмя)
U_W = 38.0       # расстояние между осями стоек центральной П-образной части
U_H = 40.0       # высота стоек: от оси плеча до оси верхней перекладины
ARM = 68.0       # длина плеча: от оси стойки до центра отверстия
HOLE_D = 2.5     # диаметр отверстия под кольцо цепочки
FILLET = 5.0     # радиус скругления по осевой линии
RES = 0.25       # шаг дискретизации осевой линии, мм

# --- осевая линия ----------------------------------------------------------

def _line(p0, p1, step=RES):
    p0 = np.asarray(p0, float)
    p1 = np.asarray(p1, float)
    n = max(1, int(math.ceil(np.linalg.norm(p1 - p0) / step)))
    return [p0 + (p1 - p0) * i / n for i in range(n)]


def _arc(center, r, a0, a1, step=RES):
    """Дуга против часовой от a0 к a1 (градусы), без последней точки."""
    cx, cy = center
    length = abs(math.radians(a1 - a0)) * r
    n = max(2, int(math.ceil(length / step)))
    return [
        np.array([
            cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
            cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / n)),
        ])
        for i in range(n)
    ]


def centerline_points():
    hw = U_W / 2.0       # половина расстояния между стойками
    span = hw + ARM      # x центра отверстия / конца осевой линии
    r = FILLET
    pts = []

    pts += _line((-span, 0.0), (-hw - r, 0.0))
    pts += _arc((-hw - r, r), r, 270, 360)            # низ левой стойки
    pts += _line((-hw, r), (-hw, U_H - r))
    pts += _arc((-hw + r, U_H - r), r, 180, 90)        # верх левой стойки
    pts += _line((-hw + r, U_H), (hw - r, U_H))
    pts += _arc((hw - r, U_H - r), r, 90, 0)           # верх правой стойки
    pts += _line((hw, U_H - r), (hw, r))
    pts += _arc((hw + r, r), r, 180, 270)              # низ правой стойки
    pts += _line((hw + r, 0.0), (span, 0.0))
    pts.append(np.array([span, 0.0]))
    return np.array(pts)


def make_profile() -> Polygon:
    pts = centerline_points()
    line = LineString(pts)
    body = line.buffer(W / 2.0, cap_style="round", join_style="round", quad_segs=32)
    span = U_W / 2.0 + ARM
    for sx in (-span, span):
        body = body.difference(Point(sx, 0.0).buffer(HOLE_D / 2.0, quad_segs=32))
    assert body.geom_type == "Polygon", body.geom_type
    return body


def make_mesh(profile: Polygon) -> trimesh.Trimesh:
    mesh = trimesh.creation.extrude_polygon(profile, height=T)
    mesh.apply_translation((0.0, 0.0, -T / 2.0))
    mesh.merge_vertices()
    trimesh.repair.fix_normals(mesh)
    return mesh


SCAD_TEMPLATE = """// Подвес для колье на зеркало: параметрическая модель (OpenSCAD)
// W - ширина планки, T - толщина печати, U_W/U_H - стойки, ARM - длина плеча
W = {W};
T = {T};
U_W = {U_W};
U_H = {U_H};
ARM = {ARM};
HOLE_D = {HOLE_D};
FILLET = {FILLET};
$fn = 32;

function arc_pts(c, r, a0, a1, n=12) = [
    for (i=[0:n]) [c[0] + r*cos(a0 + (a1-a0)*i/n), c[1] + r*sin(a0 + (a1-a0)*i/n)]
];

function centerline() = concat(
    [[-U_W/2 - ARM, 0]],
    arc_pts([-U_W/2 - FILLET, FILLET], FILLET, 270, 360),
    arc_pts([-U_W/2 + FILLET, U_H - FILLET], FILLET, 180, 90),
    arc_pts([ U_W/2 - FILLET, U_H - FILLET], FILLET, 90, 0),
    arc_pts([ U_W/2 + FILLET, FILLET], FILLET, 180, 270),
    [[U_W/2 + ARM, 0]]
);

module stroke(pts, d) {{
    for (i = [0:len(pts)-2])
        hull() {{
            translate(pts[i])   circle(d=d);
            translate(pts[i+1]) circle(d=d);
        }}
}}

linear_extrude(height=T)
difference() {{
    stroke(centerline(), W);
    for (x = [-U_W/2 - ARM, U_W/2 + ARM])
        translate([x, 0]) circle(d=HOLE_D);
}}
"""


def write_scad(path: Path) -> None:
    path.write_text(
        SCAD_TEMPLATE.format(W=W, T=T, U_W=U_W, U_H=U_H, ARM=ARM, HOLE_D=HOLE_D, FILLET=FILLET),
        encoding="utf-8",
    )


def render_preview(mesh: trimesh.Trimesh, path: Path, size=(1400, 700)) -> None:
    """Простой ортографический рендер STL через PIL (painter's algorithm)."""
    from PIL import Image, ImageDraw

    v = mesh.vertices.copy()
    f = mesh.faces.copy()
    n = mesh.face_normals.copy()

    # чтобы деталь лежала «лицом» к камере, но с объёмом: поворот вокруг X и Y
    def rot(axis, deg):
        a = math.radians(deg)
        c, s = math.cos(a), math.sin(a)
        if axis == "x":
            return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
        return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])

    R = rot("x", -62) @ rot("y", 22) @ rot("z", -10)
    p = v @ R.T
    n2 = n @ R.T
    # экран: x -> вправо, z (после поворота) -> вверх? берём x и y проекции
    xs, ys, zs = p[:, 0], p[:, 1], p[:, 2]
    minx, maxx, miny, maxy = xs.min(), xs.max(), ys.min(), ys.max()
    w, h = size
    pad = 90
    scale = min((w - 2 * pad) / (maxx - minx), (h - 2 * pad) / (maxy - miny))
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    sx = (xs - cx) * scale + w / 2
    sy = -(ys - cy) * scale + h / 2

    img = Image.new("RGB", (w, h), (247, 248, 250))
    d = ImageDraw.Draw(img)
    light = np.array([0.25, -0.35, 0.9])
    light = light / np.linalg.norm(light)
    order = np.argsort(zs[f].mean(axis=1))  # дальние раньше
    for fi in order:
        tri = f[fi]
        pts = [(sx[i], sy[i]) for i in tri]
        shade = 0.35 + 0.65 * max(0.0, float(n2[fi] @ light))
        col = (int(42 * shade + 20), int(45 * shade + 22), int(52 * shade + 26))
        d.polygon(pts, fill=col)
    img.save(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", action="store_true")
    args = ap.parse_args()

    here = Path(__file__).resolve().parent
    profile = make_profile()
    mesh = make_mesh(profile)
    stl = here / "necklace_hanger.stl"
    mesh.export(stl)
    write_scad(here / "necklace_hanger.scad")

    vol_cm3 = mesh.volume / 1000.0
    print(f"STL: {stl}")
    print(f"габариты, мм: X={mesh.extents[0]:.1f}  Y={mesh.extents[1]:.1f}  Z={mesh.extents[2]:.1f}")
    print(f"объём: {vol_cm3:.2f} см3  масса PLA ~{vol_cm3 * 1.24:.1f} г")
    print(f"watertight={mesh.is_watertight}  faces={len(mesh.faces)}")

    if args.preview:
        render_preview(mesh, here / "preview.png")


if __name__ == "__main__":
    main()
