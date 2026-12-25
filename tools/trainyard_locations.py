"""Fireteam location names for Trainyard: named plan areas, seeded with
points on the compiled walk grid (ET:Legacy names a player after the nearest
location point in their PVS, cg_locations.c).

    python3 tools/trainyard_locations.py build/trainyard/trainyard.pk3

writes layouts/trainyard_loc.dat, which tools/trainyard.py packs as
maps/trainyard_loc.dat. Areas are tried in order; the first that holds a
walk-grid node names it. z is the player origin (floor + 24)."""
import collections
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from claude_map import bsp, mapscript  # noqa: E402
from claude_map.routes import MapRoutes, State  # noqa: E402
from layouts.shapes import Frame, inside as _inside  # noqa: E402

INF = 1e9
# The frames the last stage is laid out in.
D, R = Frame(None, 138.5, 1145.2), Frame(None, 182.5, 1154.5)
K, G = Frame(None, 200.5, 1114.5), Frame(None, 189.7, 1162)
S = Frame(None, 207.7, 1185.6, 58.7)

# name, (u0, v0, u1, v1) or a polygon's corners, (zmin, zmax)
AREAS = [
    # Below ground.
    ('Supply Room', (184, 1007, 188.3, 1015.6), (-INF, 120)),
    ('Cage Stairs', (188, 979, 192, 990.4), (-INF, 150)),
    ('Underpass', (186, 990.4, 198, 1035.6), (-INF, 120)),
    ('Factory Stairs', (183.5, 1039.6, 192.5, 1047), (-INF, 160)),
    ('Factory Drop', (183.5, 1035.6, 226, 1039.6), (-INF, 60)),
    # Rail Works.
    ('Upper Railworks', (140, 980, 200, 1006), (250, INF)),
    ('Generator Cage', (182, 970, 192.3, 983), (130, 300)),
    ('Railworks Stairwell', (192.3, 970, 198.5, 996), (150, 330)),
    ('Courtyard', (198.5, 969, 222, 984), (-INF, 300)),
    ('Alley', (198.5, 984, 207, 990), (-INF, 250)),
    ('Arch', (198.5, 990, 207, 1003), (-INF, 250)),
    ('Side Gate', (222, 965, 247, 985), (-INF, INF)),
    ('Low Road', (247, 955, 265, 1003), (-INF, INF)),
    ('Substation', (228, 984, 247, 1006), (-INF, INF)),
    ('Railworks West', (140, 980, 157, 1003), (-INF, 250)),
    # The delivery building (no 'FTL').
    ('Catwalk', (170, 1030, 214, 1047), (330, INF)),
    ('West Stairs', (168, 1029, 185, 1062), (-INF, INF)),
    ('Factory', (181, 1033, 214, 1047), (-INF, 330)),
    ('Factory', (214, 1033, 228, 1047), (-INF, INF)),
    ('MG Room', (181, 1047, 228, 1066), (-INF, 340)),
    ('Backyard', (226, 1033, 246, 1072), (-INF, INF)),
    ('Side', (246, 1030, 262, 1072), (-INF, INF)),
    # The tracks, west to east.
    ('West Curve', (58, 985, 125, 1062), (-INF, INF)),
    ('West Freight', (118, 1030, 168, 1060), (-INF, INF)),
    ('West Tracks', (125, 996, 185, 1030), (-INF, INF)),
    ('Carriage', (185, 1003, 215, 1033), (-INF, INF)),
    ('Train Wash', (215, 1003, 258, 1033), (-INF, INF)),
    ('Rail Bridge', (258, 1003, 300, 1035), (-INF, INF)),
    ('Track Switch', (300, 1003, 360, 1035), (-INF, INF)),
    ('East Gate', (372, 1000, 394, 1014), (-INF, INF)),
    ('East Tracks', (360, 1003, 410, 1035), (-INF, INF)),
    # The last stage (layouts/trainyard_stage3.py); most of it stands at an angle.
    ('Basement', (109, 1117, 147, 1134), (-INF, -20)),
    ('Broken Building', (88, 1117, 109, 1134), (-INF, INF)),
    ('White Building', (109, 1117, 137.1, 1134), (-INF, INF)),
    ('Balcony', (137.1, 1117, 159, 1127), (0, INF)),
    ('White Building Alley', (87, 1132, 137, 1147), (-INF, INF)),
    ('Canal Locks', (116, 1086, 152.5, 1119), (-INF, INF)),
    ('Warehouse', D.rect(0, 0, 10.7, 33.6), (-INF, INF)),
    ('Warehouse Stairs', D.rect(-1, -5.2, 15.2, 7.2), (-INF, INF)),
    ('Warehouse Alley', [(137, 1147), (137, 1118), (163, 1118), (163, 1122)], (-INF, INF)),
    ('Bridge', R.rect(-.2, 5, 10.4, 56), (-20, INF)),
    ('Under the Bridge', R.rect(-.2, 18, 10.4, 36), (-INF, -20)),
    ('MG Building', K.rect(-.2, -.2, 15.7, 18), (-INF, INF)),
    ('MG Courtyard', [(187, 1103), (199.5, 1090.5), (214, 1105), (221.5, 1126), (214, 1133), (201, 1116)], (-INF, INF)),
    ('Command Post', [(191.4, 1083.6), (195.6, 1079.4), (201, 1084.8), (196.8, 1089)], (-INF, INF)),
    ('Dark Shops', [(152, 1071), (164, 1071), (178, 1073.5), (191, 1081.5), (201, 1091), (188, 1103), (176, 1093),
                    (166, 1088), (152, 1088.5)], (-100, INF)),
    ('Bridge Yard', [(213, 1105), (223, 1103), (238, 1116.5), (230.6, 1122.6), (222, 1116)], (-INF, INF)),
    ('Back Alley', [(218.8, 1133.3), (230.5, 1122.3), (234, 1119.5), (250, 1136), (236.8, 1150.5)], (-100, INF)),
    ('Helipad', [(169.8, 1129), (189.2, 1148.2), (182.5, 1154.6), (189.9, 1161.9), (188.5, 1166), (172.5, 1180),
                 (146, 1153)], (-INF, INF)),
    ('Tower Lobby', G.rect(1, -18.6, 18.6, 1.9), (-INF, INF)),
    ('Towpath', [(163, 1115), (170, 1119), (194, 1143), (189, 1149), (163, 1122)], (-105, INF)),
    ('Axis Warehouse', S.rect(-.5, -.5, 28, 17), (-INF, INF)),
    ('Axis Yard', [(207, 1209.8), (222, 1206), (238, 1209), (249.5, 1225), (236, 1239)], (-INF, INF)),
    ('Canal Bank', [(190, 1178.6), (206, 1163.6), (197, 1155), (202, 1150.5), (215.2, 1164), (237.7, 1202.5),
                    (237, 1210), (208, 1186)], (-105, INF)),
    ('Basin', (150, 1086, 212, 1135), (-INF, INF)),
    ('Lower Canal', (178, 1120, 264, 1216), (-INF, INF)),
    ('Crash Site', (62, 1090, 120, 1119), (-INF, INF)),
    ('Hill', (62, 1062, 120, 1090), (-INF, INF)),
    ('Axis Spawn', (300, 936, 322, 956), (-INF, INF)),
    ('Gas Tower', (258, 925, 322, 1003), (-INF, INF)),
    ('Canal', (322, 925, 352, 1003), (-INF, INF)),
    ('East Yard', (352, 925, 410, 1003), (-INF, INF)),
    ('MG', (266, 1032, 282, 1060), (-INF, INF)),
    ('MG House', (282, 1043, 300, 1060), (-INF, INF)),
    ('Signal House', (360, 1035, 410, 1070), (-INF, INF)),
    ('Canal Corridor', (262, 1035, 300, 1092), (-INF, INF)),
    ('Workshop', (262, 1092, 300, 1112), (-INF, INF)),
    ('South Basin', (255, 1112, 300, 1200), (-INF, INF)),
    ('South Canal', (300, 1035, 410, 1200), (-INF, INF)),
]
# Seed spacing in plan units: close indoors and below ground, wider outside.
CELL_IN, CELL_OUT, ZBAND = 6.0, 18.0, 120.0
OUTDOOR_FROM = 'West Curve'


def reachable(path):
    b = bsp.load(path)
    r = MapRoutes(b, mapscript.find(path, b.name))
    g = r.grid(State(open=frozenset({'*gate*', '*entry*', 'side_gate', 'generator', 'coupler',
                                 'south_open', 'runaway*'})))
    seen = set()
    for team in ('allies', 'axis'):
        for p in r.first_spawns(team):
            n = g.nearest(p)
            if n is not None:
                seen.add(n)
    q = collections.deque(seen)
    while q:
        n = q.popleft()
        for k in range(g.indptr[n], g.indptr[n + 1]):
            d = g.edge_dst[k]
            if d not in seen:
                seen.add(d)
                q.append(d)
    return np.array([g.position(n) for n in seen])


def points(P):
    u, v, z = 320 + P[:, 0] / 30, 1020 - P[:, 1] / 30, P[:, 2]
    name = np.full(len(P), -1)
    for i, (_, area, (lo, hi)) in enumerate(AREAS):
        shape = [] if len(area) == 4 and not isinstance(area[0], tuple) else area
        a, b, c, d = area if not shape else (*np.min(shape, 0), *np.max(shape, 0))
        m = (name < 0) & (u >= a) & (u < c) & (v >= b) & (v < d) & (z >= lo) & (z < hi)
        if shape:
            m[m] = [_inside(shape, *q) for q in zip(u[m], v[m])]
        name[m] = i
    out, missing = [], np.flatnonzero(name < 0)
    first_out = [a[0] for a in AREAS].index(OUTDOOR_FROM)
    for i, (label, *_) in enumerate(AREAS):
        m = name == i
        CELL = CELL_IN if i < first_out else CELL_OUT
        cells = collections.defaultdict(list)
        for k in np.flatnonzero(m):
            cells[(int(u[k] // CELL), int(v[k] // CELL), int(z[k] // ZBAND))].append(k)
        for ks in cells.values():
            c = P[ks].mean(0)
            k = ks[int(np.argmin(np.linalg.norm(P[ks] - c, axis=1)))]
            out.append((label, P[k]))
    return out, (u[missing], v[missing], z[missing])


def main(path):
    P = reachable(path)
    pts, missing = points(P)
    counts = collections.Counter(label for label, _ in pts)
    lines = ['// Trainyard fireteam locations (tools/trainyard_locations.py).',
             '// Each point names the area around it; the nearest one in view wins.']
    last = None
    for label, (x, y, z) in pts:
        lines.append(f'{round(x)} {round(y)} {round(z)} ' + ('@' if label == last else f'"{label}"'))
        last = label
    (ROOT / 'layouts' / 'trainyard_loc.dat').write_text('\n'.join(lines) + '\n')
    mu, mv, mz = missing
    print(len(pts), 'points;', len(mu), 'nodes outside every area')
    for k in collections.Counter(zip((mu // 5 * 5).astype(int), (mv // 5 * 5).astype(int))).most_common(12):
        print('   outside near', k)
    for label, *_ in AREAS:
        print(f'  {label}: {counts[label]}')
    assert len(pts) < 1024, 'ET:Legacy keeps 1024 locations'


if __name__ == '__main__':
    main(sys.argv[1])
