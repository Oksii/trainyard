"""Player clips set by hand where the user found a way up in the game, and the places that must stay open.
Boxes x, y, z, x, y, z in map units. tools/clipspots.py tests every one of them."""

CLIPS = [
    # The pipe by the crates at the Freight yard: its collar stood out 2 units from the old clip.
    (-2775, -1327, 412, -2753, -1307, 444),
    # The roof edge from that pipe to the corrugated roof, and that roof's eaves.
    (-2808, -1384, 440, -2769, -1366, 640),
    (-2777, -1384, 440, -2769, -830, 640),
    (-2808, -840, 440, -2769, -830, 640),
    (-2787, -642, 436, -2163, -632, 640),
    (-2175, -642, 436, -2163, -348, 640),
    # The brick roof south of it, along the yard.
    (-1238, -2194, 343, -1226, -1346, 640),
    # The low house in the east, boosted from its window, and its neighbour.
    (2087, 688, 262, 2095, 1151, 410),
    (2087, 1143, 262, 2342, 1151, 410),
    (2024, 326, 315, 2284, 364, 640),
    (2024, 326, 326, 2036, 694, 640),
    # The house with the canopy: its windows and eaves.
    (1640, 1696, 252, 2342, 1709, 430),
    (1640, 1696, 283, 1650, 2110, 430),
    # The same kind of house in the north: my clips had a gap there and were a step besides.
    (-2386, 1782, 288, -1754, 1794, 520),
    (-1766, 1782, 306, -1754, 2322, 520),
    (-2386, 1782, 306, -2374, 1900, 520),
    # The tall shed west of it, and the flat roof between.
    (-3314, 1478, 526, -2682, 1494, 720),
    (-2700, 1478, 526, -2682, 2044, 720),
    (-2704, 1490, 296, -2216, 1504, 640),
    (-2232, 1490, 296, -2216, 1804, 640),
    # The wall behind the gangers' hut, round its west end.
    (-6032, -1262, 433, -6020, -1020, 570),
    # The wall north of the canal road, with its gutter and pipes.
    (-7054, 591, 290, -5366, 632, 640),
    (-5380, 588, 304, -5366, 1110, 640),
    # The west wall.
    (-7442, -1270, 422, -7426, 217, 640),
    (-7864, -1270, 422, -7426, -1254, 640),
    # The big shed.
    (-1700, 336, 395, -1030, 352, 640),
    (-1700, 336, 395, -1688, 1040, 640),
    (-1042, 336, 395, -1030, 1040, 640),
    (-1700, 1028, 395, -1030, 1044, 640),
    # The station hall: round it, and along the inside of its walls. The beams in it stay free.
    (-2879, -372, 414, -2006, -262, 640),
    (-2879, 196, 398, -2006, 264, 640),
    (-2044, -274, 436, -2006, 214, 640),
    (-2012, -370, 406, -1932, -272, 640),
    (-2012, -275, 386, -1934, 242, 640),
    # The depot south of the hall.
    (-1758, -1390, 350, -1738, -344, 700),
    (-1758, -354, 350, -1124, -340, 700),
    (-1138, -1390, 350, -1124, -340, 700),
    (-1758, -1390, 400, -1124, -1372, 700),
    # The building beside the brick roof.
    (-1144, -679, 350, -281, -665, 640),
    (-297, -2044, 350, -281, -665, 640),
    (-619, -2044, 350, -281, -2022, 640),
    (-619, -2044, 350, -601, -1205, 640),
    (-1144, -1219, 350, -601, -1205, 640),
    # The freight shed's long roof and the block at its west end.
    (-1384, -2394, 430, 2344, -2366, 640),
    (-1384, -2614, 430, 2344, -2576, 640),
    (-1384, -2650, 406, -1366, -2186, 640),
    (-1384, -2204, 406, -1091, -2186, 640),
    (-1109, -2394, 406, -1091, -2186, 640),
    (-1384, -2650, 406, -1091, -2632, 640),
    (-1109, -2650, 406, -1091, -2576, 640),
    # The gangers' roof, over the yard with the pipe.
    (-4190, -1286, 440, -2769, -1262, 640),
    # The long building at the crash.
    (-6493, -2905, 302, -5470, -2889, 640),
    (-6493, -3441, 302, -5470, -3425, 640),
    (-6493, -3441, 302, -6480, -2889, 640),
    (-5484, -3441, 302, -5470, -2889, 640),
    # The works' south face, over its windows, and the row across from it.
    (-4904, 436, 500, -2716, 452, 700),
    (-4174, -364, 530, -2777, -346, 700),
    # The roofs along the east side.
    (2328, 684, 392, 2344, 2584, 640),
    # The warehouse east of the south basin, and the wall north of it.
    (-1766, -5395, 402, -1744, -4556, 700),
    (-1794, -5054, 402, -1744, -4864, 700),
    (-2031, -4549, 326, -2006, -3611, 640),
    # The long flat roof's edge.
    (-7050, 1488, 422, -5366, 1504, 640),
    (-4896, 1488, 422, -3300, 1504, 640),
    # The fences along the tracks: a smooth top, no ledge to step on.
    (-754, -290, 295, 1684, -243, 372),
    (-784, 290, 295, 1384, 340, 376),
    # The fences round the generators.
    (-2560, 1136, 336, -1932, 1170, 440),
    (-2562, 400, 294, -2516, 1140, 440),
    (-1950, 238, 290, -1912, 1140, 440),
    # The eastern hall and the houses south of it.
    (2233, -252, 386, 2284, 204, 640),
    (2272, -364, 440, 2284, 364, 640),
    (1880, -356, 376, 2284, -344, 640),
    (1876, -575, 376, 1890, -344, 640),
    (1402, -574, 367, 1895, -562, 640),
    (1402, -874, 367, 1414, -562, 640),
]

# Along the eaves of houses at an angle: x, y to X, Y, z from, z to. 14 units thick, to the left of the way there.
LINES = [
    # The burnt-out house by the canal's last bend.
    (-5220, -4000, -4488, -3268, 296, 480),
    (-4488, -3272, -4736, -3026, 296, 480),
    (-4734, -3026, -5462, -3754, 296, 480),
    (-5460, -3754, -5214, -4000, 296, 480),
    (-5534, -3888, -5424, -3778, 294, 480),
    # The houses west and south of it.
    (-5214, -4182, -5551, -3845, 296, 480),
    (-5547, -3845, -5759, -4057, 296, 480),
    (-5759, -4051, -5418, -4392, 296, 480),
    (-5422, -4392, -5214, -4184, 296, 480),
    (-5123, -4066, -5436, -4379, 326, 500),
    (-5436, -4371, -4953, -4854, 326, 500),
    (-4650, -4543, -5127, -4066, 326, 500),
    (-4957, -4853, -4650, -4541, 326, 500),
    # The big house in the south.
    (-3680, -4033, -4314, -4667, 326, 570),
    (-3409, -4304, -3680, -4033, 326, 570),
    (-3885, -4780, -3409, -4302, 326, 570),
    (-4282, -4647, -4450, -4803, 256, 470),
    (-3634, -5000, -3888, -4750, 296, 470),
    (-3480, -4833, -3638, -5000, 296, 470),
    (-3363, -4950, -3480, -4833, 296, 470),
    # The slate house north of the canal bridge: from the boards on the bridge one stepped on to it, and on to every roof.
    (-3613, -2833, -3256, -3189, 270, 520),
    (-3256, -3189, -2853, -2786, 270, 520),
    # The houses round the south basin.
    (-2371, -3358, -2685, -3046, 296, 520),
    (-2681, -3046, -2937, -3302, 296, 520),
    (-2937, -3294, -2620, -3611, 296, 520),
    (-2626, -3611, -2371, -3356, 296, 520),
    (-2607, -2993, -2003, -3597, 356, 520),
    (-2450, -2844, -2609, -3003, 356, 520),
    (-1998, -3352, -2456, -2844, 356, 520),
    (-2733, -2603, -2452, -2876, 296, 520),
    (-2467, -2863, -2006, -3382, 296, 520),
    (-2632, -2504, -2735, -2611, 296, 520),
    (-2002, -2504, -2640, -2504, 296, 520),
    (-2925, -2511, -2776, -2679, 256, 480),
    (-2803, -2407, -2927, -2519, 256, 480),
    (-2621, -2513, -2815, -2409, 256, 480),
]

# The holes in the burnt-out house's roof: corners, z from, z to.
LIDS = [
    ([(-4733, -3118), (-4632, -3233), (-4692, -3290), (-4798, -3175)], 300, 372),
    ([(-4858, -3388), (-4760, -3492), (-4842, -3573), (-4940, -3475)], 300, 372),
]


def strip(x, y, X, Y, out=4, thick=18):
    """The corners of a line, `out` past the cornice and past both ends."""
    from math import hypot
    n = hypot(X-x, Y-y); c, s = (X-x)/n, (Y-y)/n
    x, y, X, Y = x-c*out+s*out, y-s*out-c*out, X+c*out+s*out, Y+s*out-c*out
    return [(x, y), (X, Y), (X-s*thick, Y+c*thick), (x-s*thick, y+c*thick)]


def turned():
    """Every clip that does not lie along the axes, as (corners, z from, z to)."""
    out = [(strip(*q[:4]), *q[4:]) for q in LINES]+LIDS
    area = lambda c: sum(c[i-1][0]*c[i][1]-c[i][0]*c[i-1][1] for i in range(len(c)))
    return [(c if area(c) > 0 else c[::-1], a, b) for c, a, b in out]


# Taken out of the pieces tools/roofclips.py made: x, y, x, y, z from, z to.
CLEAR = [
    (-6240, -2908, -5000, -2030, -230, 420),     # the three lock walls, walked on
    (790, -1650, 860, -1600, 150, 420),          # the end of the gangway
    (-6000, -1022, -5730, -700, 280, 432),       # the gangers' hut
    (-2536, 241, -1940, 1138, 150, 600),         # the generators; the fences round them keep theirs
    (-800, -350, 1700, -236, 100, 330),          # the side of the bridge wall, and its pipes
    (-800, 285, 1400, 380, 100, 330),            # the same on the other side of the tracks
    (790, 286, 1400, 346, 330, 500),             # one smooth top on the fences along the tracks instead
    (-790, 286, 790, 346, 330, 500),
    (-760, -305, 1690, -236, 330, 500),
    (-1240, -365, -1150, 285, 330, 600),         # the signal bridges: these were steps up
    (-560, -365, -455, 285, 380, 600),
    (985, -365, 1085, 285, 380, 600),
    (1500, -365, 1590, 285, 380, 600),
    (-3700, -320, -3200, 300, 380, 600),
    (-5100, -190, -1900, -170, 450, 600),        # on the wires
    (-5100, 110, -1900, 128, 450, 600),
    (-1950, 205, -1850, 245, 340, 600),          # on the board fence beside the hall
    (-1960, 215, -1900, 530, 370, 480),
    (-2910, -262, -2020, 196, 380, 560),         # on the beams in the station hall
    (-1700, 280, -1030, 345, 340, 600),          # the lean-to at the big shed
    (-5600, -4950, -4400, -3000, 294, 600),      # the houses at an angle in the south have LINES
    (-4460, -5130, -3350, -4000, 296, 600),
    (-2230, 1195, -2180, 1240, 230, 275),        # a step up to the generators' fence
    (-2386, 1780, -1754, 2110, 300, 425),        # one clip along the eaves instead
    (-3520, -3190, -2850, -3090, 270, 400),      # low blocks before the slate house's eaves: LINES has them
]

# The same along a line at an angle: x, y to X, Y, and how far to either side. The canal bridge's parapet, its boards
# with the window in them, and the container: people jump out of that window and walk the ledge outside.
CLEAR_ALONG = [(-3990, -3922, -3350, -3275, 70)]
CLEAR.append((-3830, -2660, -3760, -2590, 30, 90))      # the hat of the gate's second pier: free, as the first one's is

# Clips the layout sets elsewhere and that are not wanted: lift_clips drops them.
OLD = [(-3273, -300, 426, -3254, 270, 526),     # on the western signal bridge: a step up to every roof there
       (-3630, 1129, 140, -3618, 1350, 328), (-3630, 1110, 140, -3555, 1129, 344),     # the corner by the arch
       (75, -300, -70, 114, -276, 86), (-720, -300, 86, 120, -276, 122)]               # the pipes along the bridge wall

# Not roofs, though the search takes them for some: the signal bridges, the beams in the station hall, sheds and crates by the tracks.
BEAMS = [(-1225, -365, -1160, 335, 470), (-535, -365, -460, 335, 470), (995, -365, 1075, 335, 470), (1505, -365, 1585, 335, 470),
         (-3300, -320, -3220, 300, 470), (-2900, -262, -2020, 212, 455), (290, -262, 1080, -95, 372), (-230, -255, 40, -145, 372),
         (-770, -310, 1700, -228, 390), (-800, 275, 1400, 355, 392)]

# name: box of places to stand (feet), and whether anybody may get there with one boost.
SPOTS = {
    'pipe roof': ((-3180, -1270, 446, -2769, -835, 700), False),
    'pipe top': ((-2790, -1345, 411, -2740, -1290, 440), False),
    'corrugated roof': ((-2790, -660, 434, -2512, -340, 700), False),
    'low house in the east': ((2095, 690, 262, 2345, 1150, 330), False),
    'house with the canopy': ((1650, 1709, 280, 2345, 2105, 500), False),
    'house in the north': ((-2376, 1798, 305, -1766, 2310, 520), False),
    'roof behind the hut': ((-6030, -1240, 430, -4470, -1035, 600), False),
    'brick roof': ((-1740, -2190, 338, -1240, -1370, 520), False),
    'long flat roof': ((-4650, 1500, 430, -3300, 1800, 600), False),
    'north lock wall': ((-6100, -2150, 30, -5050, -2050, 60), True),
    'middle lock wall': ((-6100, -2535, 30, -5040, -2360, 60), True),
    'south lock wall': ((-6150, -2890, 30, -5040, -2740, 60), True),
    'gangway end': ((800, -1660, 180, 860, -1600, 200), True),
    "gangers' hut": ((-5995, -945, 280, -5735, -710, 350), True),
    'lamp': ((-5570, -3500, 20, -5460, -3400, 180), True),
    'broken window': ((-5340, -3670, 40, -5150, -3480, 230), True),
    'shed': ((815, -1975, 215, 1180, -1685, 300), True),
    'bridge window': ((-3650, -3560, 105, -3610, -3510, 125), True),
    'bridge ledge north': ((-3480, -3375, 105, -3420, -3315, 125), True),
    'bridge ledge south': ((-3870, -3765, 78, -3810, -3705, 100), True),
    'gate pier': ((-3813, -2639, 36, -3779, -2605, 40), True),
    'fallen wagons': ((-7260, -2520, 60, -6220, -1610, 330), True),
}


def box(q):
    return [f(x[k] for face in q['faces'] for x in face) for f in (min, max) for k in range(3)]


def along(x, y):
    from math import hypot
    for a, b, c, d, w in CLEAR_ALONG:
        n = hypot(c-a, d-b); s, t = (c-a)/n, (d-b)/n
        if 0 <= (x-a)*s+(y-b)*t <= n and abs((y-b)*s-(x-a)*t) <= w: return True
    return False


def cleared(q, trees=()):
    """`trees`: where trunks stand; nobody climbs a tree since its limbs are walked through."""
    e = box(q)
    x, y, z = ((e[k]+e[k+3])/2 for k in range(3))
    return q.get('indoors') or along(x, y) or any(abs(x-a) < 80 and abs(y-b) < 80 and e[3]-e[0] < 90 and e[4]-e[1] < 90 for a, b in trees) or any(a <= x <= c and b <= y <= d and lo <= z <= hi for a, b, c, d, lo, hi in CLEAR)


def old(e):
    return any(max(abs(p-q) for p, q in zip(e, o)) < 1.5 for o in OLD)
