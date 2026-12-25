"""The ground of the last stage as one height field: the hill under the
broken bridge, the dry canal, its banks and the alleys behind the buildings.

It was made of steps and flat pieces before; slopes took the place
of every drop into the canal, with an alley that runs downhill with bumps in it, and mud
with some water. The heights of the banks (-95), the bed (-186) and the bend's outline are
the original's. Heights only: no other layout is
imported, so the train (trainyard_runaway.py) can lie on it."""
from math import exp, hypot, pi, sin

from claude_map import terrain
from claude_map.mapfile import Entity
from layouts.trainyard_ground import BASE, xy

BANK, BED, PAD = -95, -186, -27
STEP = 4
WEST, EAST, TOP, BOTTOM = 60, 268, 1062, 1242
# The canal's edges, west to east.
NORTH = [(152, 1088.5), (158, 1089), (164, 1090.5), (170, 1092.3), (176, 1095.5), (181, 1098), (186, 1100),
         (189, 1103), (207.2, 1121.4), (219, 1133.2), (232.5, 1146.5), (236.8, 1150.3), (258.5, 1187)]
SOUTH = [(152, 1114.2), (159, 1113.8), (163, 1115), (167, 1117.8), (174, 1124.5), (194, 1143.2), (202, 1150.9),
         (215, 1164), (237.5, 1202.5)]
CANAL = [(119.9, 1088), *NORTH, (268, 1203), (247, 1218.5), *SOUTH[::-1], (119.9, 1117)]
# Where water stands in the bed: middle, half axes, in plan units.
WATER = -184
PUDDLES = [(166, 1103, 6.5, 4), (181, 1112, 4.5, 6), (197, 1128, 7, 4.5), (213, 1145, 4.5, 6.5), (222, 1160, 6, 5),
           (238, 1178, 5, 7.5), (247, 1195, 6.5, 5)]


def smooth(t):
    t = min(max(t, 0), 1)
    return t*t*(3-2*t)


def inside(points, u, v):
    odd = False
    for (a, b), (c, d) in zip(points, points[1:]+points[:1]):
        if (b > v) != (d > v) and u < a+(v-b)*(c-a)/(d-b):
            odd = not odd
    return odd


def shore(u, v):
    """Distance to the nearer bank (the locks' walls and the canal's ends do not count)."""
    best = 1e9
    for line in (NORTH, SOUTH):
        for (a, b), (c, d) in zip(line, line[1:]):
            dx, dy = c-a, d-b
            k = min(max(((u-a)*dx+(v-b)*dy)/(dx*dx+dy*dy), 0), 1)
            best = min(best, hypot(u-a-k*dx, v-b-k*dy))
    return best


def bumps(u, v):
    return 5*sin(u*.63+v*.41)+3.5*sin(u*.27-v*.71+1.1)


# Heaps and hollows in the open ground west of the locks: middle, radius, height.
HEAPS = [(73, 1073, 5, 26), (80, 1075, 4, -10), (90, 1078, 5.5, 20), (104, 1074, 5, -20), (111, 1080, 5, 24), (77, 1084, 6, -22),
         (97, 1086, 5, 16), (112, 1091, 4.5, -14), (70, 1096, 5, 26), (80, 1101, 4, -10), (74, 1112, 5.5, 30), (87, 1096, 4.5, 14),
         (106, 1109, 5, -16), (112, 1104, 4, 20), (109, 1115, 3.5, 12), (68, 1105, 4, -8)]
# And round the Axis warehouse.
EAST_HEAPS = [(203.5, 1166, 3.5, 13), (206, 1174, 4, 15), (211, 1169, 4, -9), (219.5, 1214.5, 3.5, 12), (226, 1218, 4.5, 20), (233, 1214, 4, -10),
              (233.5, 1221.5, 4.5, 22), (231.5, 1206.5, 3.5, 13), (240, 1221, 4, 14)]


def heaps(u, v):
    return sum(h*exp(-((u-a)**2+(v-b)**2)/r/r) for a, b, r, h in HEAPS)*min(max((v-TOP)/5, 0), 1)*min(max((120-u)/5, 0), 1)


def raw(u, v):
    if v < 1094 and u < 120:
        # The hill: steepest in the middle, easy at both ends.
        t = (v-TOP)/32
        k = .72*t+.28*smooth(t)
        # Level with the yard beside the bridge, lower under its deck. The deck covers u 88.4 to 105.6: beside it the
        # ground stays level.
        z = 178 if u <= 88 or u >= 104 else 150
        if z == 178:
            # The first cells lie flat, so the light on them runs on from the yard's own ground.
            t = max(v-TOP-STEP, 0)/(32-STEP)
            k = .72*t+.28*smooth(t)
        return z-(z+94)*k+bumps(u, v)*1.2*sin(pi*min(max(t, 0), 1))+heaps(u, v)
    if inside(CANAL, u, v):
        # Between the locks it sinks along their walls, past them from both banks.
        k = smooth((u-120)/24) if u < 150 else smooth((shore(u, v)-.8)/10.5)
        z = BANK-3+(BED-BANK+3)*k+bumps(u, v)*(.35+.25*k)
        for a, b, r, s in PUDDLES:
            d = hypot((u-a)/r, (v-b)/s)
            z -= 9*(1-smooth(d/1.35)) if k > .8 else 0
        return max(z, -205)
    if v >= 1131 and u < 139:
        # The alley behind the White Building runs downhill to the east.
        k = smooth((u-93)/43)
        return -74-27*k+bumps(u*1.6, v)*.75*sin(pi*min(max((u-92)/46, 0), 1))
    if u < 120:
        return BANK-3+bumps(u, v)*.8*min(max((118-u)/6, 0), 1)+heaps(u, v)
    if u > 134 and u < 154 and v > 1112:
        return BANK-3           # level with the floor before the warehouse
    # Always a little under the floors at BANK, so no bump comes up through one.
    return BANK-3+bumps(u, v)*.3+sum(h*exp(-((u-a)**2+(v-b)**2)/r/r) for a, b, r, h in EAST_HEAPS)


def node(u, v):
    return round(raw(u, v))


def split(u, v):
    """Which way the cell with its north-west corner here is cut."""
    a, b, c, d = node(u, v), node(u+STEP, v), node(u+STEP, v+STEP), node(u, v+STEP)
    return abs(a-c) <= abs(b-d), (a, b, c, d)


def height(u, v):
    """On the same triangles the mesh has."""
    u, v = min(max(u, WEST), EAST-.01), min(max(v, TOP), BOTTOM-.01)
    x, y = WEST+(u-WEST)//STEP*STEP, TOP+(v-TOP)//STEP*STEP
    f, g = (u-x)/STEP, (v-y)/STEP
    way, (a, b, c, d) = split(x, y)
    if way:
        return a+(b-a)*f+(c-b)*g if f >= g else a+(d-a)*g+(c-d)*f
    return a+(b-a)*f+(d-a)*g if f+g <= 1 else c+(d-c)*(1-f)+(b-c)*(1-g)


def surface(u, v):
    """The layer of layouts/trainyard_ground.py's blend: 0 grass over dirt, 2 grass, 3 rock and
    mud, 4 dirt."""
    n = sin(u*.9+v*.37)+sin(v*.83-u*.21)
    if v < 1090 and u < 120:
        return 2 if n > -.9 else 0
    if inside(CANAL, u, v):
        if u < 122:
            return 4 if n > -.2 else 0
        d = shore(u, v)
        if any(hypot((u-a)/r, (v-b)/s) < 1.5 for a, b, r, s in PUDDLES):
            return 3
        if u > 150 and d < 7:
            return 2 if n > .1 else 0
        return 3 if n > .5 else 0 if n < -1.1 else 4
    if v >= 1131 and u < 139:
        return 4 if n > -1 else 0
    if u > 232 and v < 1190:
        return 2 if n > -.6 else 0
    return 4 if n > -.4 else 0


def mesh(name, covered):
    """The ground, without the cells wholly under a floor in `covered` (plan polygons)."""
    brushes = []
    us, vs = range(WEST, EAST, STEP), range(TOP, BOTTOM, STEP)
    used = []
    for v in vs:
        for u in us:
            grid = [(u+STEP*i/4, v+STEP*j/4) for i in range(5) for j in range(5)]
            if any(all(inside(p, a*.998+(u+2)*.002, b*.998+(v+2)*.002) for a, b in grid) for p in covered):
                continue
            used.append((u, v))
            way, z = split(u, v)
            q = [(*xy(*p), h) for p, h in zip(((u, v), (u+STEP, v), (u+STEP, v+STEP), (u, v+STEP)), z)]
            for tri in ((0, 1, 2), (0, 2, 3)) if way else ((0, 1, 3), (1, 2, 3)):
                brushes.append(terrain._column(tuple(q[i] for i in tri), BASE))
    # The picture of the layers is stretched over what is there.
    u0, u1 = min(u for u, _ in used), max(u for u, _ in used)+STEP
    v0, v1 = min(v for _, v in used), max(v for _, v in used)+STEP
    rows = [[surface(u, v) for u in range(u0, u1+1, STEP)] for v in range(v0, v1+1, STEP)]
    keys = dict(_indexmap=f'maps/{name}_canal.tga', _layers='5', _shader='radar/lmterrain2')
    return Entity('func_group', keys, brushes), terrain.index_tga(rows, 5)
