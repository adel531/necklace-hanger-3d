// Подвес для колье на зеркало: параметрическая модель (OpenSCAD)
// W - ширина планки, T - толщина печати, U_W/U_H - стойки, ARM - длина плеча
W = 5.0;
T = 4.0;
U_W = 38.0;
U_H = 40.0;
ARM = 68.0;
HOLE_D = 2.5;
FILLET = 5.0;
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

module stroke(pts, d) {
    for (i = [0:len(pts)-2])
        hull() {
            translate(pts[i])   circle(d=d);
            translate(pts[i+1]) circle(d=d);
        }
}

linear_extrude(height=T)
difference() {
    stroke(centerline(), W);
    for (x = [-U_W/2 - ARM, U_W/2 + ARM])
        translate([x, 0]) circle(d=HOLE_D);
}
