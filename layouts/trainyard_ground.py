"""Plan-space cross sections of the drained canal, from Gas Works to South Canal."""
from math import hypot, sin, cos

from claude_map import terrain
from claude_map.mapfile import Entity

SCALE = 30
BASE = -224
STEP = 4

# Image row, channel centre, half bed width, thalweg, west bank, east bank.
# The path curves around the holder, narrows under the main bridge, then
# opens out into the boat basin on the other side of the high viaduct.
SECTIONS = [
    (890, 351, 12, 118, 130, 144),
    (923, 350, 10, 78, 123, 108),
    (943, 344, 8, 33, 99, 85),
    (960, 333, 7, 4, 83, 61),
    (976, 338, 6, -37, 71, 48),
    (994, 346, 6, -86, 54, 75),
    (1008, 344, 7, -114, 30, 48),
    (1023, 338, 7, -122, 18, 30),
    (1037, 335, 8, -87, 53, 12),
    (1055, 332, 8, -60, 85, 5),
    (1070, 331, 7, -86, 72, 48),
    (1088, 331, 6, -104, 49, 80),
    (1104, 333, 7, -81, 31, 56),
    (1120, 341, 8, -47, 28, 39),
    (1133, 340, 11, -33, 36, 44),
    (1151, 329, 15, -12, 56, 70),
    (1170, 326, 16, 29, 82, 88),
    (1194, 321, 14, 76, 110, 125),
]


def xy(u, v):
    return round((u-320)*SCALE), round((1020-v)*SCALE)


def section(v):
    for a, b in zip(SECTIONS, SECTIONS[1:]):
        if v <= b[0]:
            f = max(0, (v-a[0])/(b[0]-a[0]))
            return [x+f*(y-x) for x, y in zip(a[1:], b[1:])]
    return SECTIONS[-1][1:]


def clamp(t):
    return max(0, min(1, t))


def height(u, v):
    centre, width, bed, west, east = section(v)
    offset = abs(u-centre)
    bank = west if u < centre else east
    blend = clamp((offset-width)/10)
    z = bed + 12*(min(offset/width, 1)**2)
    z += (bank-z)*blend
    # Uneven banks, a crown along the outer west path, and shallow worn hollows.
    z += 5*sin(.24*u+.12*v)+4*cos(.31*v-.1*u)
    z += blend*(15*sin(.145*u+.085*v)+11*cos(.21*u-.17*v))
    z += 41*clamp(1-hypot((u-261)/24, (v-1076)/20))
    # Ease the abrupt shoulder beside the gas holder into the canal slope.
    shoulder = clamp(1-abs(v-996)/16)*clamp(1-abs(u-328)/10)
    z += (32-(v-996)*1.8-(u-328)*5-z)*shoulder
    # Blend locally into the doorway, stair footings and the retaining wall.
    for a, b, c, d, h, reach in [
        # Cover whole terrain cells under the loading bay and pump door.
        (376, 960, 388, 968, 49, 8),
        (348, 1096, 356, 1108, 70, 5),
        (356, 1040, 407, 1060, 0, 10),
        (288, 1072, 300, 1092, 64, 6),
        (280, 1104, 296, 1120, 32, 6),
        (280, 1032, 296, 1040, 80, 8),
        (348, 1076, 364, 1088, 74, 5),
    ]:
        distance = max(a-u, u-c, b-v, v-d, 0)
        z += (h-z)*clamp(1-distance/reach)
    # The ramp runs along the rail-facing side of the signal house.
    # Mesh rows 1032 and 1036 carry the climb. A retaining wall separates
    # the upper end from the lower door on the west face of the building.
    if 1028 <= v <= 1044 and u >= 344:
        approach = clamp((u-348)/28)
        level = -8+186*approach
        # Extend the fan south along the wall. Keep the low door flush
        # while avoiding the steep triangle at the drainpipe.
        across = clamp((1044-v)/8) if u < 368 else float(v <= 1040)
        if 356 <= u <= 368 and v == 1040:
            across = .60
        z += (level-z)*across*clamp((u-344)/8)
    # Dirt roads meet both banks of the rail deck at the tracks' own 178, so nothing catches the feet there. Keep the
    # low canal clear by restricting the slopes to the bridge abutments.
    for a,b,near,far in [(256,264,1008,980), (284,296,1008,984),
                         (376,388,1008,980)]:
        f = (v-far)/(near-far)
        if 0 < f and v <= 1012:
            f = clamp(f)
            side = clamp(1-max(a-u,u-b,0)/8)
            z += (178-z)*f*side
    # Taper the drop past the tank over five columns, instead of two.
    if 296 < u < 320 and 980 < v <= 1012:
        shoulder = clamp((v-980)/28)*clamp((320-u)/20)
        z = max(z, -5+183*shoulder)
    # Round off the ridge where the west road falls past the tank.
    if 296 <= u < 320 and 996 <= v <= 1012:
        shoulder = clamp((v-992)/12)
        z += (178*(320-u)/24-z)*shoulder*clamp((u-296)/4)
    # The passage under the rail bridge has no bank on its west side any more: its walls stand evenly about the bed.
    if 324 <= u <= 332:
        z += (min(z,-74)-z)*clamp((v-1005)/7)*clamp((1036-v)/6)
    # Grade the pump-house forecourt after the East Gate road rises.
    # Otherwise its upper triangles cut across the bottom of the door.
    distance = max(384-u, u-392, 980-v, v-988, 0)
    z += (74-z)*clamp(1-distance/8)
    return round(z)


# Dirt tracks crossing the upper terraces, in the same frame as the reference.
PATHS = [
    [(301,1135),(296,1109),(286,1109)],
    [(301,1135),(319,1115),(332,1085)],
    [(315,1093),(290,1094),(296,1091)],
    [(311,947),(303,962),(292,984),(292,1009)],
    [(345,998),(333,1005),(293,1005)],
    [(301,1135),(328,1145),(353,1146),(365,1134),(360,1102),(372,1080),(376,1057)],
    [(311,947),(281,962),(261,990),(261,1009)],
    [(311,947),(344,953),(372,942),(382,972),(382,1009)],
    [(332,1065),(319,1040),(302,1038),(289,1037),(289,1032)],
    [(346,1064),(356,1042),(361,1036),(380,1036),(380,1032)],
    [(354,1054),(362,1041),(368,1038),(377,1035)],
]


def distance_to_path(x, y):
    best = 100
    for route in PATHS:
        for (u, v), (a, b) in zip(route, route[1:]):
            dx, dy = a-u, b-v
            f = clamp(((x-u)*dx+(y-v)*dy)/(dx*dx+dy*dy))
            best = min(best, hypot(x-u-f*dx, y-v-f*dy))
    return best


def surface(u, v):
    centre, width, *_ = section(v)
    distance = min(abs(u-centre)-width, distance_to_path(u, v)-4)
    if distance <= 0:
        return 4
    if distance < 4:
        return 0
    # Layer 1 requests grass MD3s absent from the retail paks.
    return 0 if (u*29+v*13) % 17 < 3 else 2


def mesh(name):
    # Rows run north to south, matching TGA storage. Adjacent columns share
    # exact vertices so the rendered slopes also provide player collision.
    points, layers, brushes = [], [], []
    for v in range(924, 1189, STEP):
        points.append([(*xy(u, v), height(u, v)) for u in range(228, 409, STEP)])
        if 968 <= v <= 984:
            # The low road rises gently to the right gate at z 100. Inside, the climb continues to the tracks. The
            # gate stands at u 246, between two columns: 103 and 97 put 100 there.
            points[-1] = [(x,y,(103 if u <= 244 else round(78+22*clamp((262-u)/16))) if u<=262 else z)
                          for u,(x,y,z) in zip(range(228,409,STEP),points[-1])]
        layers.append([surface(u, v) for u in range(228, 409, STEP)])
    for top, bottom in zip(points, points[1:]):
        for a, b, c, d in zip(top, top[1:], bottom[1:], bottom):
            # Duplicate the edge at the signal-house retaining wall. The
            # north cell ends at ramp height, the floor behind it starts at 0.
            if a[1] == xy(0,1040)[1] and a[0] >= xy(368,0)[0]:
                a, b = (*a[:2],0), (*b[:2],0)
            # Under the tracks the ground would share their plane: sink it.
            if a[1] in (xy(0,1008)[1],xy(0,1028)[1]) and all(q[2] == 178 for q in (a,b,c,d)):
                a, b, c, d = ((*q[:2],170) for q in (a,b,c,d))
            tris = ((a, b, c), (a, c, d)) if abs(a[2]-c[2]) < abs(b[2]-d[2]) else ((a, b, d), (b, c, d))
            brushes.extend(terrain._column(tri, BASE) for tri in tris)
    keys = dict(_indexmap=f'maps/{name}_ground.tga', _layers='5', _shader='radar/lmterrain2')
    return Entity('func_group', keys, brushes), terrain.index_tga(layers, 5)


def ground_at(u, v):
    """Height on the same triangle split used by mesh(), for following curbs."""
    x, y = u-u%STEP, v-v%STEP
    f, g = (u-x)/STEP, (v-y)/STEP
    a, b, c, d = height(x, y), height(x+STEP, y), height(x+STEP, y+STEP), height(x, y+STEP)
    if abs(a-c) < abs(b-d):
        result = a+(b-a)*f+(c-b)*g if f >= g else a+(d-a)*g+(c-d)*f
    else:
        result = a+(b-a)*f+(d-a)*g if f+g <= 1 else c+(d-c)*(1-f)+(b-c)*(1-g)
    return round(result)
