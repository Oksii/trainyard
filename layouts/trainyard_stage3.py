"""The last stage of Trainyard: from the wreck along the canal, back
east, to the helipad. An Allied engineer builds the radio beacon on the steel drum in
the middle of the pad, where Dirty Bomb delivers its detonators.

The layout is Dirty Bomb's own, measured in the map's package files,
at the scale of the rest of the map and turned about the
broken wall so that the viaduct runs down our track (u 97) and the locks run due east.
Heights: rails 178, banks -95, canal bed -186, helipad -27, bridge 72, lock walls 42.

The ground is one
height field (trainyard_canal.py), what is round is round (shapes.py), every house has a
roof and windows, boxes and containers wear pictures that fit them.

Three ways lead to the pad: along the canal through the locks; over the wrecked
locomotive, through the White Building, over the planks and the warehouse's upper
floor; and through the Dark Shops, the courtyard and the MG building to the bridge. Plan
coordinates as everywhere; most of it stands at 45 degrees, so parts are placed in a Frame."""
from math import cos, floor, hypot, pi, radians, sin, tau

from claude_map import logic
from claude_map.mapfile import Brush, Entity, column, origin
from layouts import trainyard as ty
from layouts import trainyard_canal as canal
from layouts import trainyard_runaway as run
from layouts.shapes import (Frame, P, Patch, area, barrel, bent, block, convex, cylinder, dome, lantern, puddle, straight, tube, turned)
from layouts.trainyard_ground import height as ground_height
from layouts.trainyard import BALLAST, BEAM, BRICK, CONCRETE, GOLD, IRON, RUST, SKY, STEEL, WOOD, solid, xy

BASE = ty.BASE
BANK, PAD, BED = canal.BANK, canal.PAD, canal.BED
# The Allies' own start in every stage, by one name and number. Its marker goes along (ALLIED_STARTS).
UPPER, STORE, MG = 16, 64, 20           # the White Building's hall, the warehouse's upper floor, the MG's
CAULK, CLIP = 'common/caulk', 'common/clip'
FLOORING = 'ty_switch/floorboards'      # softened planks (tools/trainyard.py)
PAVING, PLATE = 'ty_switch/trackbed', 'metal_misc/metal_m04g2'
SHEET = 'metal_misc/metal_m04r2'
RED, RENDER, ROOF, SLATE = 'ty_switch/redbrick', 'ty_switch/render', 'ty_switch/roof', 'ty_switch/slate'
MOON, WARM = '.72 .81 1', '1 .82 .58'
CRATE = (171, 1157)
CAST, HOARD, SILO, CLAD = 'ty_switch/castwall', 'ty_switch/hoarding', 'ty_switch/silo', 'ty_switch/cladding'      # not brick again
STONE = 'ty_switch/lockstone'
# What radar's houses are made of: rubble and squared stone, plaster between oak, upright boards, pantiles, stone slates.
RUBBLE, ASHLAR, PLASTER = 'sleepy/wall_c01', 'broken_castle/wall_c04', 'town_wall/town_c61a'
UPRIGHT, OAK, TILE, FLAGS = 'town_wood/wood_c01', 'wood/wood_m16', 'town_roof/roof_c03a', 'town_roof/roof_c02'
NORTH, SOUTH = canal.NORTH, canal.SOUTH
HOUSE = 560


# ---- houses ---------------------------------------------------------------
def roof(yard, points, z, rise, back, slate=SLATE):
    """A steep roof over any plan: every outer edge leans in by `back` units over `rise`. Returns the `back` it took."""
    pts = points if area(points) > 0 else points[::-1]
    if len(convex(pts)) > 1:
        return hipped(yard, pts, z, rise, back, slate)
    outer = {(tuple(a), tuple(b)) for a, b in zip(pts, pts[1:]+pts[:1])}
    for piece in convex(pts):
        cu, cv = (sum(p[i] for p in piece)/len(piece) for i in (0, 1))
        c = P(cu, cv)
        planes = [tuple((*P(u, v), z+rise) for u, v in piece[:3])+(slate,), tuple((*P(u, v), z) for u, v in piece[:3])+(slate,)]
        for a, b in zip(piece, piece[1:]+piece[:1]):
            n = hypot(b[0]-a[0], b[1]-a[1])
            lean = back if (tuple(a), tuple(b)) in outer else 0
            q = (a[0]-(b[1]-a[1])/n*lean, a[1]+(b[0]-a[0])/n*lean)
            planes.append(((*P(*a), z), (*P(*b), z), (*P(*q), z+rise), slate if lean else CAULK))
        yard.brushes.append(Brush(planes, (*c, z+1), detail=True))
    return back


def hipped(yard, pts, z, rise, back, slate):
    """The same roof over a plan with inner corners: a slope for each edge, mitred with its neighbours, and a flat top.
    Cut into convex pieces that each lean on their own, it gaped at every joint."""
    n = len(pts)
    def inset(d):
        lines = []
        for a, b in zip(pts, pts[1:]+pts[:1]):
            w = hypot(b[0]-a[0], b[1]-a[1])
            lines.append((-(b[1]-a[1])/w, (b[0]-a[0])/w))
        out = []
        for i, (u, v) in enumerate(pts):
            (a, b), (c, e) = lines[i-1], lines[i]
            k = d/max(1+a*c+b*e, .2)
            out.append((u+(a+c)*k, v+(b+e)*k))
        return out
    while True:
        top = inset(back)
        if all((q[0]-p[0])*(b[0]-a[0])+(q[1]-p[1])*(b[1]-a[1]) > .05 for a, b, p, q in
               zip(pts, pts[1:]+pts[:1], top, top[1:]+top[:1])):
            break
        back *= .8
    up = lambda p, h: (*P(*p), h)
    for i in range(n):
        a, b, c, d = pts[i], pts[(i+1) % n], top[(i+1) % n], top[i]
        middle = tuple(sum(q)/4 for q in zip(*(P(*p) for p in (a, b, c, d))))
        yard.brushes.append(Brush([(up(a, z), up(b, z), up(c, z+rise), slate), (up(a, z), up(b, z), up(c, z), CAULK),
                                   (up(a, z), up(d, z), up(a, z+64), CAULK), (up(b, z), up(c, z), up(b, z+64), CAULK),
                                   (up(c, z), up(d, z), up(c, z+64), CAULK)], (*middle, z+rise*.2), detail=True))
    for piece in convex(top):
        yard.brushes.append(column([P(*p) for p in piece], z, z+rise, slate, CAULK, CAULK, detail=True))
    return back


def dormer(yard, F, s, z, rise, back, slate, wall, lit, w=2.8):
    """A window in a little gabled house of its own on the roof over the face '+t' of F."""
    deep = lambda h: (h-z)*back/rise
    sill = z+rise*.5/back
    top = sill+42
    assert top+32 <= z+rise, 'the roof is too low for a dormer'
    F.prism([(-.5, sill-8), (-.5, top), (-deep(top)-.1, top)], 's', s-w/2, s+w/2, wall)
    F.panes('+t', -.5, s-.85, s+.85, sill+7, 29, lit)
    F.gable(s-w/2, -deep(top+31), s+w/2, -.5, top, 22, 't', slate, wall, over=.3)


def house(yard, points, z1, side, rows=(), wide=3, tall=76, gap=2.6, blind=(), lit=7, rise=70, back=2.4, slate=SLATE,
          foot=None, z0=BASE, solid_=True, bare=(), centre=(), base=None, timber=None, dormers=()):
    """A block with rows of windows on its outer faces, a cornice and a roof. `blind`: the
    numbers of faces without windows, counted from the first corner as given; `bare`: places
    (u, v, radius, height) with no window below that height, where something stands against the wall; `centre`:
    (face, u, v) puts the middle of a face's windows at that place.
    No two houses alike (after the stock map radar): `base` (n, texture) builds the storeys under the n-th row
    of windows of something else, `timber` n frames those from the n-th row up in oak, `dormers` names the faces with
    windows in the roof over them."""
    # No row runs into the cornice, nor into the one above it.
    limit, clear = z1-24-tall, []
    for z in sorted(rows, reverse=True):
        clear.insert(0, min(z, limit))
        limit = clear[0]-tall-18
    rows = clear
    turn = area(points) < 0
    seam = lambda j: (rows[j-1]+tall+rows[j])/2 if j else (rows[0]-34 if foot is None else foot+26)
    thick = lambda j: min(10, rows[j]-rows[j-1]-tall-13) if j else 8
    if solid_ and base:
        block(yard, points, z0, seam(base[0]), base[1])
        block(yard, points, seam(base[0]), z1, side)
    elif solid_:
        block(yard, points, z0, z1, side)
    fronts = {}
    n = len(points)
    for i in range(n):
        a, b = points[i], points[(i+1) % n]
        if turn:
            a, b = b, a
        F, long = Frame.along(yard, a, b)
        fronts[i] = F, long
        F.box(-.2, -.02, long+.2, .4, z1-4, z1+7, CONCRETE)
        F.box(-.1, -.02, long+.1, .2, z1-16, z1-4, CONCRETE)
        if i in blind:
            continue
        if foot is not None:
            F.box(-.05, -.02, long+.05, .16, foot-30, foot+26, CONCRETE)
        k = floor((long-1.6+gap)/(wide+gap))
        start = (long-k*(wide+gap)+gap)/2
        for face, u, v in centre:
            if face == i:
                q0, q1 = F.at(0, 0), F.at(long, 0)
                m = ((u-q0[0])*(q1[0]-q0[0])+(v-q0[1])*(q1[1]-q0[1]))/long
                k = floor((2*min(m, long-m)-1.2+gap)/(wide+gap))
                start = m-(k*(wide+gap)-gap)/2
        for j in range(k):
            for z in rows:
                q = F.at(start+j*(wide+gap)+wide/2, 0)
                if any(hypot(q[0]-u, q[1]-v) < r and z < h for u, v, r, h in bare):
                    continue
                # Nor with its sill in a hill.
                out = F.at(start+j*(wide+gap)+wide/2, .6)
                if canal.TOP < out[1] < canal.BOTTOM and canal.WEST < out[0] < canal.EAST and canal.height(*out) > z-24:
                    continue
                F.panes('+t', 0, start+j*(wide+gap), start+j*(wide+gap)+wide, z, tall, (i*5+j*3+z//10) % lit == 0)
        for j in range(timber if timber is not None else len(rows), len(rows)):
            z = seam(j)
            F.box(-.05, -.02, long+.05, .12, z-thick(j)/2, z+thick(j)/2, OAK)
        if timber is not None:
            for x in {.1, long-.6, *(start+j*(wide+gap)-gap/2-.25 for j in range(k+1))}:
                if x in (.1, long-.6) or .9 < x < long-1.4:
                    F.box(x, -.02, x+.5, .18, seam(timber), z1-16, OAK)
        if base and base[0] != timber:
            z = seam(base[0])
            F.box(-.05, -.02, long+.05, .2, z-thick(base[0])/2, z+thick(base[0])/2, CONCRETE)
    if rise:
        back = roof(yard, points, z1+7, rise, back, slate)
    for i in dormers:
        F, long = fronts[i]
        n = max(1, min(4, floor((long-2*back-1.6)/4.4)))
        for j in range(n):
            dormer(yard, F, long*(j+.5)/n if n > 1 else long/2, z1+7, rise, back, slate, UPRIGHT if side != UPRIGHT else PLASTER, (i+j) % 3 == 1)


def pilasters(frame, face, at, places, z0, z1, side=BRICK, w=.9):
    # The earth beside a floor dips up to 20 under it: piers hung in the air there.
    z0 -= 26 if z0 == BANK else 0
    for x in places:
        frame.slab(face, at, x, x+w, 0, .38, z0, z1, side)
        frame.slab(face, at, x-.1, x+w+.1, 0, .5, z1, z1+9, CONCRETE)


def pave(yard, points, z, top, side=CONCRETE):
    block(yard, points, BASE, z, side, top)


def culvert(yard, F, mid, floor_, spring, r=250):
    """The mouth of a sewer in a wall, face '+t' at 0: a dark round arch behind bars, in a ring
    of stones, as at the ends of Stage 1's canal."""
    n = 16
    at = lambda k, q: (mid-q/30*cos(pi*k/n), spring+.86*q*sin(pi*k/n))
    F.prism([(mid-r/30, floor_), (mid+r/30, floor_), *(at(n-k, r) for k in range(n+1))], 't', -.02, .12, 'ty_switch/culvert')
    for k in range(n):
        F.prism([at(k, r), at(k+1, r), at(k+1, r+36), at(k, r+36)], 't', -.02, .8 if k % 2 else .7,
                CONCRETE if k % 2 else 'miltary_wall/concrete_c07bcmp')
    for a in (-r-36, r):
        F.box(mid+a/30, -.02, mid+(a+36)/30, .75, floor_, spring, CONCRETE)
    k = int((r-14)/27)
    for i in range(-k, k+1):
        a = i*.9
        z = spring+.86*(r*r-(30*a)**2)**.5
        # Eight flat sides: as curves these thin bars cost.2 ms from close by, and nobody can tell.
        x, y, _ = F.xyz(mid+a, .5, 0)
        yard.brushes.append(column([(x+2.6*cos((k+.5)*tau/8), y+2.6*sin((k+.5)*tau/8)) for k in range(8)], floor_-4, z, IRON, IRON, detail=True))
    for z in (floor_+60, spring+20, spring+.55*r):
        w = r/30 if z <= spring else (r*r-((z-spring)/.86)**2)**.5/30
        tube(yard, RUST, [F.xyz(mid-w, .62, z), F.xyz(mid+w, .62, z)], 4)
    # Flush with the stones and far above them: nobody climbs on them.
    F.box(mid-r/30-1.25, -.02, mid+r/30+1.25, .82, floor_, spring+r+320, CLIP)


def outlet(yard, frame, s, t, z, r=22):
    """A drain that sticks out of a wall toward +t."""
    axis = (*(b-a for a, b in zip(frame.xyz(0, 0, 0)[:2], frame.xyz(0, 1, 0)[:2])), 0)
    base = frame.xyz(s, t, z)
    turned(yard, CONCRETE, [(0, r), (9, r), (18, r), (18, r-3), (18, r-6)], base, axis, wrap=2)
    frame.box(s-r/30-.05, t-.05, s+r/30+.05, t+.64, z-r, z+r+320, CLIP)
    q = tuple(b+a/30*17 for a, b in zip(axis, base))
    turned(yard, 'ty_switch/culvert', [(0, r-6), (0, r/2), (0, .01)], q, axis, wrap=1)


def bars(yard, F, at, a, b, z0, z1, gap=.42, hole=None):
    """Iron bars in an opening of a wall along s, at t = `at`: one sees and shoots through, no more. `hole` (i, k, z): those
    between the i-th and the k-th are broken off below z, and one gets through there."""
    n = round((b-a)/gap)
    i0, k0, top = hole or (n, n, 0)
    for i in range(1, n):
        s = a+(b-a)*i/n
        if i0 < i < k0:
            way = -1 if i % 2 else 1
            tube(yard, IRON, [F.xyz(s, at, z1), F.xyz(s, at, top+16), F.xyz(s+.05*way, at+.14*way, top+3*(i % 3))], 1.6)
            tube(yard, IRON, [F.xyz(s, at, z0), F.xyz(s+.04*way, at+.05*way, z0+4+3*(i % 3))], 1.6)
        else:
            tube(yard, IRON, [F.xyz(s, at, z0), F.xyz(s, at, z1)], 1.6)
    p, q = (a+(b-a)*i/n for i in (i0, k0))
    for z in (z0+(z1-z0)*.2, z0+(z1-z0)*.75):
        for c, d in ((a, p+.12), (q-.12, b)) if hole and z < top else ((a, b), ):
            tube(yard, IRON, [F.xyz(c, at, z), F.xyz(d, at, z)], 1.9)
    if hole:
        F.box(a, at-.12, p+.06, at+.12, z0, z1, CLIP)
        F.box(q-.06, at-.12, b, at+.12, z0, z1, CLIP)
        F.box(p, at-.12, q, at+.12, top, z1, CLIP)
    else:
        F.box(a, at-.12, b, at+.12, z0, z1, CLIP)


def shelf(yard, F, a, b, c, d, z, n=3, step=40, full=False):
    """Racking along s with goods on it; `full`: packed, one hardly sees through."""
    for s in (a, (a+c)/2-.08, c-.16):
        for t in (b, d-.16):
            F.box(s, t, s+.16, t+.16, z, z+n*step+8, IRON)
    for i in range(n):
        F.box(a+.04, b+.04, c-.04, d-.04, z+8+i*step, z+12+i*step, WOOD)      # inside the posts
        s = a+.3
        k = 0
        while s < c-1.1:
            w = .75+.35*((k*7+i*3) % 3)/2
            if full:
                F.box(s-.02, b+.14, min(s+w+.12, c-.2), d-.14, z+12+i*step, z+12+i*step+step-7-3*((k*2+i) % 4),
                      ('wood/wood_m02', 'metal_misc/metal_m04g2', 'wood/wood_m06a', RUST)[(k+i*2) % 4])
            elif (k*3+i*5) % 4:
                F.box(s, b+.15, min(s+w, c-.2), d-.15, z+12+i*step, z+12+i*step+round(16+8*((k+i) % 3)),
                      ('wood/wood_m02', 'metal_misc/metal_m04g2', 'wood/wood_m06a', RUST)[(k+i*2) % 4])
            s += w+.22
            k += 1


def framing(F, face, at, a, b, z0, z1, posts):
    """Oak on a plastered wall: a sill, a head and posts between them."""
    for z in (z0-4, z1-9):
        F.slab(face, at, a, b, 0, .12, z, z+9, OAK)
    for x in posts:
        F.slab(face, at, x, x+.5, 0, .18, z0, z1, OAK)


def tower(yard, F, a, b, c, d, deck=176, top=330):
    """A tower of upright boards on tall braced stilts under a wide roof of sheet iron."""
    for s in (a, (a+c)/2-.25, c-.5):
        for t in (b, (b+d)/2-.25, d-.5):
            F.box(s, t, s+.5, t+.5, BASE, deck, OAK)
    for t in (b, d-.5):             # braces from the posts to the floor's beams
        for p, q in ((a+.5, a+2), (c-.5, c-2)):
            F.prism([(p, deck-90), (p, deck-76), (q+(.3 if q < p else -.3), deck-8), (q, deck-8)][::1 if q > p else -1], 't', t+.1, t+.35, OAK)
    for s in (a, c-.5):
        for p, q in ((b+.5, b+2), (d-.5, d-2)):
            F.prism([(p, deck-90), (p, deck-76), (q+(.3 if q < p else -.3), deck-8), (q, deck-8)][::1 if q > p else -1], 's', s+.1, s+.35, OAK)
    F.box(a-.3, b-.3, c+.3, d+.3, deck-8, deck+4, OAK)
    F.box(a, b, c, d, deck+4, top, UPRIGHT)
    mid = deck+74
    for face, at, lo, hi in (('-t', b, a, c), ('+t', d, a, c), ('-s', a, b, d), ('+s', c, b, d)):
        for z in (deck+4, mid, top-10):
            F.slab(face, at, lo-.12, hi+.12, 0, .12, z, z+8, OAK)
        for x in (lo-.12, (lo+hi)/2-.2, hi-.28):
            F.slab(face, at, x, x+.4, 0, .16, deck+4, top, OAK)
        for x in ((lo*3+hi)/4, (lo+hi*3)/4):
            F.panes(face, at, x-.7, x+.7, mid+22, 34, face == '-t' and x < (lo+hi)/2)
    F.gable(a, b, c, d, top, 104, 's', ROOF, UPRIGHT, over=1.1)


def chute(yard, F, s, t0, z0, t1, z1, wide=1.8):
    """An open trough of boards on posts, from (t0, z0) on a tower down to (t1, z1)."""
    z = lambda t: z0+(z1-z0)*(t-t0)/(t1-t0)
    run = lambda a, b, lo, hi, tex: F.prism([(t1, z1+lo), (t0, z0+lo), (t0, z0+hi), (t1, z1+hi)], 's', a, b, tex)
    run(s-wide/2, s+wide/2, -6, 0, OAK)
    # Its boards lie lengthwise: laid by the compiler, their grain ran aslant.
    long = hypot((t1-t0)*30, z1-z0)
    for up, inside in ((.6, -40), (-6.6, 40)):
        rows = [[(*F.xyz(s+w*wide/2, t0+(t1-t0)*k, z0+(z1-z0)*k+up), k*long/128, (w+1)*wide*30/128) for w in (-1, 0, 1)] for k in (0, .5, 1)]
        yard.brushes.append(Patch('wood/wood_m02', rows, F.xyz(s, (t0+t1)/2, (z0+z1)/2+inside)))
    for a in (s-wide/2-.12, s+wide/2):
        run(a, a+.12, -9, 15, WOOD)
    for k in (.42, .72):
        t = t0+(t1-t0)*k
        for a in (s-wide/2-.3, s+wide/2+.05):
            F.box(a, t, a+.25, t+.25, BASE, z(t), OAK)
        F.box(s-wide/2-.3, t+.03, s+wide/2+.3, t+.22, z(t)-26, z(t)-16, OAK)
    # Nobody is wedged under its foot.
    t = t0+(t1-t0)*.62
    F.prism([(t1, BANK-10), (t, BANK-10), (t, z(t)-6), (t1, z1-6)], 's', s-wide/2-.12, s+wide/2+.12, CLIP)


# ---- ground --------------------------------------------------------------
def hull(yard):
    """Room for it: the open field and the mesh behind the FTL yard, and a new piece south
    of the old shell."""
    yard.carve(226.5, 1104, 253, 1194, BASE, 920)
    yard.carve(253, 1172, 262, 1194, BASE, 920)
    yard.carve(226.5, 1100, 227.5, 1104, 258, 340)         # the old yard wall's end stuck out by the tower
    yard.carve(8.5, 1194, 268, 1198, BASE, 920)
    mesh = next(e for e in yard.entities if '_indexmap' in e.keys)
    gone = 0
    for b in list(mesh.brushes):
        pts = [q for p in b.planes[2:] for q in p[:3]]
        u1, v0 = 320+max(q[0] for q in pts)/30, 1020-max(q[1] for q in pts)/30
        if v0 >= 1103.9 and (u1 <= 256.1 or v0 >= 1171.9 and u1 <= 264.1):
            mesh.brushes.remove(b)
            gone += 1
    assert gone > 200, gone
    # What of the mesh is cut off at u 253 stands on inside the warehouse.
    B = lambda *r: yard.box(*r, True)
    B(8, 1198, 271, 1250, BASE-64, BASE, CAULK)
    B(8, 1198, 271, 1250, 920, 984, SKY)
    # The sky stands right behind the last row of houses: what lay beyond was dead ground. Everything outside this
    # line is void.
    D, Y = Frame(yard, 138.5, 1145.2), Frame(yard, 207.7, 1209.8)
    C, long = Frame.along(yard, (237.6, 1209.6), (263.4, 1191.4))
    # At the west end it stays empty: houses and then a hill stood there for a day, and neither fitted the map. It
    # stands a hand's breadth clear of the works' west wall, which it hid. Not further: behind the shed a yard opened
    # that one saw into from above.
    line = [(57, 1063), (57, 1133.6), (85.2, 1133.6), (85.2, 1158), (127.2, 1158), (140, 1170.5), (140, 1193.4), (158.5, 1193.4), (158.5, 1179), D.at(38, -2.6), D.at(49.4, -2.6), (183.4, 1192),
            (206.8, 1211.6), Y.at(-1.4, -7), Y.at(47, -7), Y.at(47, 19.4), (271.4, 1195.6)]
    for a, b in ((9, 1063), (57, 1063)), *zip(line, line[1:]):
        F, n = Frame.along(yard, a, b)
        F.box(-.5, -.5, n+.5, .5, BASE, 920, SKY, struct=True)


WHITE_PLAN = [(88.5, 1118), (137, 1118), (137, 1134), (88.5, 1134)]
DIRT = 'temperate_sd/dirt3'
STORE_PLAN = [(138.5, 1145.2), (162.3, 1121.4), (169.9, 1129), (146, 1152.8)]
PAD_PLAN = [(169.8, 1129), (189, 1148.2), (182.5, 1154.5), (189.9, 1161.9), (189.7-.4*.5**.5, 1162+2.6*.5**.5), (189.7-17.4*.5**.5, 1162+19.6*.5**.5),
            (172.5, 1179.8), (149, 1156.4), (145.9, 1152.9)]
# Along the real north wall: past it the ground was left out, and one saw through.
SHOPS_PLAN = [(152, 1064), (166, 1064), (178, 1066), (190, 1075), (190.5, 1082), (199.5, 1091), (214, 1105.5), (201, 1115.2), *NORTH[7::-1]]


def ground(yard):
    covered = [WHITE_PLAN, [(136, 1122), (148, 1122), (148, 1126), (136, 1126)], [(116, 1062), (152, 1062), (152, 1088), (116, 1088)], STORE_PLAN, PAD_PLAN, SHOPS_PLAN]
    entity, yard.canal_index = canal.mesh(yard.stage.name, covered)
    yard.entities.append(entity)
    # Under the balcony a ramp goes down to the basement, between low walls. The ground round it is the mesh alone: a
    # second floor in its plane flickered.
    F = Frame(yard, 0, 0, 0)
    F.prism([(137, BASE), (148.3, BASE), (148.3, BANK-3), (137, -129)], 't', -1126, -1122, CONCRETE)
    for v in (1121.7, 1126):
        yard.box(137, v, 148.2, v+.3, BASE, BANK+2, BRICK, True)
        # Flush on the ramp's side: the cap's end caught one coming out of the door.
        yard.box(137, v-(.04 if v < 1124 else 0), 148.25, v+(.3 if v < 1124 else .34), BANK+2, BANK+6, CONCRETE, True)
    # The wing's walls stand a little inside its plan: earth fills the slits along them.
    for a in range(88, 104, 4):
        for v, lo, hi in ((1118, -1119.1, -1118), (1134, -1134, -1132.4)):
            F.prism([(a, BASE), (a+4, BASE), (a+4, canal.node(a+4, v)), (a, canal.node(a, v))], 't', lo, hi, DIRT)
    # The Dark Shops' floor, the courtyard's and the ground behind it.
    pave(yard, [(152, 1071.5), (164, 1071.5), (172, 1072), (178, 1074), (184, 1076.5), (190.5, 1082), (214, 1105.5),
                (201, 1115.2), *NORTH[7::-1]], BANK, PAVING)
    pave(yard, PAD_PLAN, PAD, CONCRETE)
    # Out through the far hole of the wing: earth up from the pit's floor.
    u0, u1 = run.HOLE[:2]
    v = run.WALL_V+run.FAR/30
    # One long easy slope, stone as far as the wall and earth outside.
    top = max(canal.height(u, v+3.6) for u in range(91, 104, 2))+1
    mid = run.FLOOR+(top-run.FLOOR)*.62
    F.prism([(-v-1, BASE), (-v+3.4, BASE), (-v+3.4, run.FLOOR), (-v-1, mid)], 's', u0, u1, CONCRETE)
    F.prism([(-v-3.6, BASE), (-v-1, BASE), (-v-1, mid), (-v-3.6, top)], 's', u0, u1, DIRT)
    # Behind the bridge's far end and down to the alley.
    A = Frame(yard, 230.5, 1122)
    # Its corner lies under the house, or a slit is left along the wall.
    pave(yard, [(218.4, 1108.1), (217.4, 1107), (223, 1103.2), (227.4, 1108.8), (229.4, 1106.9), (238.2, 1115.3), (233.6, 1119.9), A.at(.3, 3.68), A.at(.3, -.2),
                (229.3, 1122.1), (222.1, 1114.9)], PAD, CONCRETE)
    # A stone kerb along both banks, with mooring posts, reeds and drains below it.
    for line, face in ((NORTH, 1), (SOUTH, -1)):
        for i, (a, b) in enumerate(zip(line, line[1:])):
            # None below the pad, from the fence's end to the bridge: it ran beside the beds' own wall.
            if line is SOUTH and a == (174, 1124.5):
                continue
            F, long = Frame.along(yard, a, b)
            lo, hi = sorted((.45*face, -.45*face))
            F.box(-.12, lo, long+.12, hi, BANK-26, BANK+5, CONCRETE)
            if long > 5 and i % 2:
                u, v = F.at(long*.45, .1*face)
                cylinder(yard, WOOD, u, v, BANK-10, BANK+38, 7, cap=BEAM)
    for i, (u, v) in enumerate(((158, 1093.4), (164, 1094.8), (171, 1118.2), (178.6, 1124), (189, 1108), (194, 1113.6), (206, 1125),
                                (199, 1143.6), (209, 1153.2), (223, 1141.8), (228, 1147), (220.6, 1168), (238, 1158), (244.6, 1169),
                                (231, 1185), (251, 1181))):
        yard.entities.append(Entity('misc_model', dict(model='models/mapobjects/plants_sd/catailfoliage.md3', angle=str(i*67 % 360),
                                                       modelscale=str(round(.8+.1*(i % 4), 2)),
                                                       origin=origin(*(round(q) for q in xy(u, v)), round(canal.height(u, v))-3))))
    # Water lies in the hollows of the bed, and only there: `puddle` ends it inside the ground all round.
    for u, v, a, b in canal.PUDDLES:
        z, rim = puddle(canal.height, u, v, a, b)
        mid = (sum(p[0] for p in rim)/len(rim), sum(p[1] for p in rim)/len(rim))
        for p, q in zip(rim, rim[1:]+rim[:1]):
            yard.brushes.append(column([P(*mid), P(*p), P(*q)], z-30, z, 'ty_switch/pool',
                                       'common/nodrawwater', 'common/nodrawwater', detail=True))
    # What closes the canal's west end: the sewer it came from.
    W = Frame(yard, 64, 1088, 90)
    W.box(-2, -4, 32, 0, BASE, 176, BRICK, struct=True)
    W.box(-2, -4.2, 32, .3, 176, 188, CONCRETE)
    W.box(-2, -4.2, 32, .3, 188, 920, CLIP)
    culvert(yard, W, 16.5, -100, -60, 270)
    outlet(yard, W, 4.4, 0, 20)
    outlet(yard, W, 28.6, 0, 0, 16)


def edge(yard):
    """The yard's south edge beside the broken bridge: open ground on both sides,
    fenced off with boards until the train takes them along."""
    # The west wall swings back in a curve, and a siding runs off into a tunnel in it.
    F = Frame(yard, 0, 0, 0)
    ground = lambda pts, name: yard.brushes.append(column([P(*p) for p in pts][::-1], BASE, 178, 'ty_switch/'+name, BRICK, BRICK))
    yard.box(58, 996, 85, 1062, BASE, 178, 'ty_switch/turf')
    F.wall('t', 58, 72, -1062, -1012.9, 178, 422, [(-1030, -1019.5, 178, 400, 'arch')], BRICK, CONCRETE)
    F.box(58, -1062, 72, -1012.9, BASE, 178, BRICK)
    F.box(58, -1062.2, 72.2, -1012.9, 422, 433, CONCRETE)
    F.box(58, -1062, 72, -1012.9, 433, 920, CLIP)
    F.box(58, -1030, 58.4, -1019.5, 178, 400, 'ty_switch/culvert')
    F.box(70.6, -1030, 71, -1019.5, 178, 400, CLIP)
    at = lambda k, r: (85-r*cos(k*pi/20), 1013-r*sin(k*pi/20))
    for k in range(10):
        for r0, r1, z0, z1, tex in ((13, 17, BASE, 422, BRICK), (12.8, 17.2, 422, 433, CONCRETE), (13, 17, 433, 920, CLIP)):
            block(yard, [at(k, r0), at(k, r1), at(k+1, r1), at(k+1, r0)], z0, z1, tex)
    # The siding: on past the bend from the outermost track. It swings out and back again, so it runs straight and in
    # the middle into the tunnel and on to its end. `a` runs along it.
    R0, U0, turn = 130, 127, .2602
    def line(a, n):
        if a <= turn:
            return U0-(R0-n)*sin(a), 1016+R0-(R0-n)*cos(a)
        if a <= 2*turn:
            b = 2*turn-a
            return U0-2*R0*sin(turn)+(R0+n)*sin(b), 1016+2*R0*(1-cos(turn))-R0+(R0+n)*cos(b)
        return U0-2*R0*sin(turn)-(a-2*turn)*R0, 1016+2*R0*(1-cos(turn))+n
    N, end = 20, 2*turn+.013
    for i in range(N):
        a, b = end*i/N, end*(i+1)/N
        for n0, n1, z0, z1, tex in ((-3.1, 3.1, 170, 178.5+.2*(i % 2), 'ty_switch/trackbed'), (-1.64, -1.4, 181, 187, ty.TRACK_STEEL),
                                    (1.4, 1.64, 181, 187, ty.TRACK_STEEL)):
            if tex != 'ty_switch/trackbed' or line(a, 0)[0] < 116:
                block(yard, [line(a, n0), line(b, n0), line(b, n1), line(a, n1)], z0, z1, tex)
    k = round(R0*end/1.8)
    for i in range(6, k):
        a = end*(i+.5)/k
        block(yard, [line(a-.0021, -2.25), line(a+.0021, -2.25), line(a+.0021, 2.25), line(a-.0021, 2.25)], 178, 181.5, ty.TRACK_WOOD)
    yard.lamp(79, 1024, 330, 420, MOON)
    yard.lamp(66, 1026, 330, 90, WARM)
    world, yard.brushes = yard.brushes, []
    F = Frame(yard, 0, 0, 0)
    F.boards((72.1, -1060.6), (87, -1060.6), 178, 62, 3)
    F.boards((106.9, -1060.6), (118.9, -1060.6), 178, 62, 8)
    # They belong to the barricade, which breaks (runaway.Event.crash).
    yard.edge_fence, yard.brushes = yard.brushes, world


# ---- the locks -----------------------------------------------------------
def locks(yard):
    B = yard.box
    TOP = 42

    def pier(a, b, v0, v1, left=True, right=True):
        """A lock wall with round ends."""
        r, mid = (v1-v0)/2, (v0+v1)/2
        end = lambda u, s: [(u+s*r*sin(pi*k/12), mid-s*r*cos(pi*k/12)) for k in range(13)]
        pts = (end(b-r, 1) if right else [(b, v0), (b, v1)])+(end(a+r, -1) if left else [(a, v1), (a, v0)])
        block(yard, pts, BASE, TOP-9, 'ty_switch/lockstone')
        block(yard, pts, TOP-9, TOP, CONCRETE)
    pier(116, 152, 1088, 1092, False, False)
    pier(116, 152.5, 1098.4, 1104.8)
    pier(114.5, 152.5, 1111, 1117)
    # Gates stand open, folded into the walls; one leaf of the lower pair is still shut.
    N = Frame(yard, 0, 0, 0)
    for v, out in ((1092, '-t'), (1098.4, '+t'), (1104.8, '-t'), (1111, '+t')):
        for u0, u1 in ((121.4, 125.4), (142.6, 146.6)):
            if (v, u0) == (1098.4, 142.6):
                continue
            N.slab(out, -v, u0, u1, 0, .42, -200, TOP-8, 'ty_switch/lockgate')      # old oak, wet walls
            for z in (-130, -60, 10):
                N.slab(out, -v, u0, u1, .42, .5, z, z+9, IRON)
    B(144.3, 1095.2, 144.75, 1098.4, -205, TOP-8, 'ty_switch/lockgate')
    for z in (-120, -40):
        B(144.1, 1095.3, 144.3, 1098.3, z, z+12, IRON)
    # Footbridges over the lower gates, and balance beams on the walls.
    for v0, v1 in ((1091.6, 1098.8), (1104.4, 1111.4)):
        B(144.9, v0, 146.6, v1, TOP, TOP+5, WOOD)
        N.railing((146.6, -v0-.2), (146.6, -v1+.2), TOP+5, 36, 3)
    for a, v in ((126, 1090), (128, 1101.6), (126, 1114)):
        N.box(a, -v-.3, a+7, -v+.3, TOP+20, TOP+32, BEAM)
        N.box(a-.1, -v-.35, a+.5, -v+.35, TOP+18, TOP+34, IRON)
        for s in (a+1, a+5.6):
            cylinder(yard, IRON, s, v, TOP, TOP+20, 5)
    # A tall fence on the south wall, as in the original (16_1051_canal_corner_lock_gates). Only from the White
    # Building's corner on to where the wall's round end begins.
    N.boards((137.2, -1116.5), (149.4, -1116.5), TOP, 96, 9)
    # Bollards along the edges.
    for u, v in ((133, 1099.4), (139, 1103.8), (133, 1112), (149, 1101.6), (121, 1101.6), (136, 1091.2)):
        cylinder(yard, IRON, u, v, TOP, TOP+17, 6, solid=False, r1=5)
        dome(yard, IRON, u, v, TOP+17, 9, 7)
    for u, v, z, p in ((134, 1094.8, 20, 260), (134, 1108, 20, 260), (156, 1102, 40, 520)):
        yard.lamp(u, v, z, p, MOON)


# ---- the White Building --------------------------------------------------
def white(yard):
    """The broken building: the pit the train fell into, a landing across from it with a door
    on to the lean-to's roof, the hall one comes back into, and the basement."""
    B, V = yard.box, yard.facade
    F = Frame(yard, 0, 0, 0)
    TOP, WING = 300, 292
    u0, u1, z0, z1 = run.HOLE
    n, f = run.WALL_V+run.FACTORY/30, run.WALL_V+run.FAR/30
    west, pit, land, hall, east = 88.5, 105.2, 109, 123, 137
    # The west wing's two walls, which the locomotive goes through.
    for v in (n, f):
        V(v, v+1, west, pit-1, BASE, WING, [(u0, u1, z0, z1, 0)])
        run.ragged(yard, v)
    B(west, n+1, west+1, f, BASE, WING, BRICK, True)
    B(pit-1, 1117, pit, n+1, BASE, TOP, BRICK, True)
    B(pit-1, f, pit, 1134, BASE, TOP, BRICK, True)
    B(pit-1, n+1, pit, f, 190, TOP, BRICK)
    V(1117, 1118, pit, east, BASE, TOP, [])
    # South: the landing's door, the hall's, and the basement's under it.
    for a, b, holes in ((pit, hall, [(109.8, 112.8, UPPER, UPPER+146, 'arch')]),
                        (hall, east, [(126.4, 129.6, UPPER, UPPER+146, 'arch')])):
        F.wall('s', -1134, -1133, a, b, UPPER, TOP, holes, BRICK, 'miltary_wall/concrete_c07bcmp')
    V(1133, 1134, pit, east, BASE, UPPER, [(126.4, 129.6, -97, -2, 0)])
    F.wall('t', east-1, east, -1133, -1118, UPPER, TOP, [(-1125.8, -1122.2, UPPER, UPPER+146, 'arch')], BRICK, CONCRETE)      # over the basement's
    V_ = lambda v0, v1: B(east-1, v0, east, v1, BASE, UPPER-8, BRICK)
    V_(1118, 1122), V_(1126, 1133)
    B(east-1, 1122, east, 1126, -12, UPPER-8, BRICK)
    B(east-1, 1118, east, 1133, UPPER-8, UPPER, CONCRETE)
    B(east-1, 1122, east, 1126, BASE, -129, CONCRETE)
    # Floors.
    B(west+1, n+1, pit, f, BASE, run.FLOOR, CONCRETE)
    B(pit, 1118, land, 1133, BASE, run.FLOOR, CONCRETE)
    B(land, 1118, 125.2, 1133, BASE, UPPER-8, BRICK)
    B(land-.15, 1118, 125.2, 1133, UPPER-8, UPPER, CONCRETE)
    for r in ((133.7, 1118, 136, 1121.6), (125.2, 1121.6, 136, 1133)):
        B(*r, 0, UPPER, CONCRETE)
    B(125.2, 1118, 136, 1133, BASE, -129, CONCRETE)
    # The slow way up from the pit: stairs along the landing, up to the south. A good landing before the first step
    # (one could not get on to it).
    F.steps(106.2, -1128.2, land, -1121, '-t', run.FLOOR, UPPER, 14)
    B(106.2, 1128.2, land, 1130, BASE, UPPER, CONCRETE)
    B(pit, 1130, land, 1133, BASE, UPPER, CONCRETE)
    F.railing((105.3, -1130.1), (105.3, -1132.8), UPPER, 38)
    F.railing((105.3, -1130.1), (106.3, -1130.1), UPPER, 38, 1)
    F.railing((106.3, -1121.3), (106.3, -1128.2), (run.FLOOR+8, UPPER), 38)
    F.railing((106.3, -1128.2), (106.3, -1129.9), UPPER, 38)
    # From the hall down to the basement, and up again to the alley. They come up by the east door, not against the
    # boiler room's wall. Room to turn at their foot, and no hollow behind them. The very stair of Stage 2's hall:
    # open plate treads between two strings.
    yard.open_flight(127.6, 1118.05, 133.7, 1121.6, '+u', -129, UPPER, 10)
    B(133.7, 1118, 136, 1121.6, BASE, 0, BRICK)
    F.railing((125.1, -1121.7), (133.7, -1121.7), UPPER, 38)          # they meet in one post
    F.railing((125.1, -1118.1), (125.1, -1121.7), UPPER, 38, last=False)
    F.steps(126.4, -1133, 129.6, -1130.2, '-t', -129, BANK, 5)
    # The landing and the hall do not join inside: a boiler house stands between them.
    B(115.6, 1118, hall, 1133, UPPER, TOP, BRICK)
    F.wall('s', -1133, -1130, hall, 136, UPPER, TOP, [(126.4, 129.6, UPPER, UPPER+146, 'arch')])
    # Plaster below, brick above, a rail of wood between: all four walls of the hall and the landing.
    for face, at, a, b, holes in (('+t', -1130, hall, 136, [(126, 130)]), ('-t', -1118, hall, 136, []), ('+s', hall, -1130, -1118, []),
                                  ('-s', 136, -1130, -1118, [(-1126.2, -1121.8)]),
                                  ('-t', -1118, pit, 115.6, []), ('-s', 115.6, -1133, -1118, []), ('+t', -1133, pit, 115.6, [(109.4, 113.2)])):
        x = a
        for p, q in holes+[(b, b)]:
            if p-x > .2:
                F.slab(face, at, x, p, 0, .1, UPPER, UPPER+58, 'wood/wood_m06a')
                F.slab(face, at, x, p, 0, .18, UPPER+58, UPPER+64, BEAM)
            x = q
    # Beside the stairs the panelling and its rail are one flat wall to a player, from the basement to the ceiling:
    # heads got stuck under the rail.
    F.box(125.2, -1118.19, 136, -1118, -129, TOP, CLIP)
    # What hangs at head height is solid.
    F.box(134.7, -1130, 136, -1118, 188, 212, CLIP)
    F.box(hall+1.4, -1130, hall+2, -1118, 228, 244, CLIP)
    # Boilers with their pipes, along the hall's west wall and in the pit's corner.
    for v in (1123.6, 1127.4):
        u = hall+1.7
        cylinder(yard, RUST, u, v, UPPER, UPPER+104, 38, wrap=3)
        dome(yard, RUST, u, v, UPPER+104, 38, 20)
        for z in (UPPER+14, UPPER+88):
            turned(yard, IRON, [(0, 39.5), (4, 39.5), (8, 39.5)], (*P(u, v), z), wrap=3)
        tube(yard, IRON, [(*P(u, v), UPPER+120), (*P(u, v), 236)], 7)
    tube(yard, IRON, [(*P(hall+1.7, 1117.9), 236), (*P(hall+1.7, 1124), 236), (*P(hall+1.7, 1130.1), 236)], 7)
    tube(yard, IRON, [(*P(135.4, 1117.9), 206), (*P(135.4, 1130.1), 206)], 4)
    tube(yard, IRON, [(*P(135.1, 1117.9), 194), (*P(135.1, 1130.1), 194)], 3)
    shelf(yard, F, 130.4, -1129.8, 135.6, -1128.6, UPPER, 3, 38)
    barrel(yard, 114.6, 1119, UPPER)
    barrel(yard, 113.6, 1119, UPPER, texture='props/barrel_m02')
    F.crate(113, -1132.8, UPPER, 2.2)
    F.crate(113.3, -1130.4, UPPER, 1.7, True)
    yard.panel(115.45, 1122, 115.6, 1124.4, UPPER+70, UPPER+128, '-x', 'swf/fuse_box', (256, 256))
    tube(yard, IRON, [(*P(115.4, 1123.2), UPPER+128), (*P(115.4, 1123.2), 262)], 2.2)
    # The basement: stores. No pipes under the slab, one hit one's head on them.
    F.crate(133.4, -1132.6, -129, 2.2)
    F.crate(133.6, -1130.2, -129, 1.8, True)
    barrel(yard, 135.2, 1127.4, -129)
    barrel(yard, 131, 1132.2, -129)
    # Rubble the wall left in the pit.
    for i, (u, v, r) in enumerate(((91.4, 1121.6, 26), (92.4, 1129.6, 32), (103.4, 1122.4, 22), (90.4, 1117.2, 24),
                                   (104.6, 1116, 20), (91.4, 1134.2, 24), (103.2, 1134, 22))):
        x, y = P(u, v)
        z = run.FLOOR if n+1 < v < f else canal.height(u, v)
        pts = [(x+r*(.8+.3*sin(k*2.1+i))*cos(k*tau/7), y+r*(.8+.3*sin(k*2.1+i))*sin(k*tau/7)) for k in range(7)]
        yard.brushes.append(column(pts, z-12, ((x, y, z+16), (x+10, y, z+16+3*sin(i)), (x, y+10, z+16-3*cos(i))), BRICK, BRICK, detail=True))
    # Roof timbers, lanterns.
    B(west+1, n+1, pit-1, f, WING-10, WING, WOOD)
    B(pit, 1118, 136, 1133, TOP-10, TOP, WOOD)
    for u in (93, 98.4):
        F.box(u, -f, u+.6, -n-1, WING-26, WING-10, BEAM)
    for u in (107, 112, 126, 131):
        F.box(u, -1133, u+.6, -1118, TOP-34, TOP-10, BEAM)
        for s in (-1, 1):
            t = -1118 if s > 0 else -1130 if u > hall else -1133
            F.prism([(t, TOP-84), (t-s*2.4, TOP-34), (t-s*1.8, TOP-34), (t, TOP-72)], 's', u+.1, u+.5, BEAM)
    for u, v, z, p in ((97, 1125.4, WING-26, 330), (111, 1124, TOP-34, 340), (127.6, 1125.4, TOP-34, 380), (133, 1125, TOP-34, 320)):
        lantern(yard, u, v, z, p, WARM, 60)
    lantern(yard, 130.6, 1124.4, 0, 280, WARM, 22)
    # Outside: a slated roof with chimneys, a cornice, tall round-headed windows between pilasters.
    F.gable(west, -1132.5, pit-.6, -1119, WING, 84, 's', SLATE)
    F.gable(pit-1, -1134, east, -1117, TOP+10, 140, 's', SLATE)
    F.box(pit-1.3, -1134.4, east+.4, -1116.6, TOP, TOP+10, CONCRETE)
    F.box(west-.3, -1132.8, pit-1, -1118.7, WING-1, WING+6, CONCRETE)
    F.chimney(119, -1123, TOP+60, 520, 1.6)
    F.chimney(130, -1129.4, TOP+20, 480)
    for i, u in enumerate((90.6, 95.2, 99.8)):
        F.arched('+t', -n, u, u+2.8, 198, 270, i == 1)
        F.arched('-t', -f-1, u, u+2.8, 198, 270, i == 2)
    for i, u in enumerate((106.6, 111.4, 117, 121.8, 127.2, 132.2)):
        F.arched('+t', -1117, u, u+3, 96, 226, i in (1, 4))
        F.arched('-t', -1134, u, u+3, 192, 276, i in (0, 3))
    for i, u in enumerate((127.2, 132.2)):
        F.arched('-t', -1118, u, u+3, 96, 226)          # the same two seen from the hall
    # One over the door, one beside it.
    F.arched('+s', east, -1125.3, -1122.7, 194, 276, True)
    # None beside the door: there is no window behind it.
    pilasters(F, '+t', -1117, (104.4, 109.9), BANK-10, TOP-12)
    pilasters(F, '+t', -1117, (115.2, 120.4, 125.5, 130.6, 135.8), 30, TOP-12)
    pilasters(F, '-t', -1134, (104.4, 115.4, 125.35, 135.8), BANK, TOP-12)
    # The lean-to along the alley: out of the landing's door, over its roof, in at the hall's.
    block(yard, [(108, 1134), (125.9, 1134), (125.9, 1137.6), (108, 1137.6)], BASE, 8, BRICK)
    # Its last bay is open: the way to the basement's door. Level with the floors, no lip at the doors.
    F.box(131.4, -1137.7, 131.9, -1137.2, BASE, 8, BEAM)
    F.box(125.9, -1137.7, 131.9, -1137.3, -2, 8, BEAM)
    F.box(107.7, -1137.9, 131.9, -1134, 8, UPPER, WOOD, ROOF)
    # One pipe: down, along the edge and down, round at its corners.
    tube(yard, IRON, bent([(*P(108.2, 1138.1), BANK-8), (*P(108.2, 1138.1), 12), (*P(131.4, 1138.1), 12), (*P(131.4, 1138.1), BANK-8)], 14), 4)
    for i, u in enumerate((109.4, 114.8, 120.2)):
        F.picture_on('-t', -1137.6, u, u+3.8, -92, -4, 'ty_switch/shutter', (512, 512))
        F.slab('-t', -1137.6, u-.2, u+4, 0, .24, -4, 4, CONCRETE)
    # The balcony over the basement ramp, on round posts, with the planks beyond. Its middle over the ramp's, and its
    # posts outside the ramp's walls, not in the way.
    B(east, 1120.4, 147, 1127.6, 6, UPPER, WOOD)
    for u in (137.2, 141.8, 146.4):
        B(u, 1120.4, u+.4, 1127.6, -4, 6, BEAM)
    for u, v in ((141.9, 1127.1), (146.6, 1127.1), (146.6, 1120.9), (141.9, 1120.9)):
        cylinder(yard, IRON, u, v, BANK-20, -4, 5)
    F.railing((137.1, -1127.5), (146.9, -1127.5), UPPER, 38)
    F.railing((137.1, -1120.5), (146.9, -1120.5), UPPER, 38)


def wreck_ramp(yard):
    """The side of a goods van leans on the fallen locomotive: the way up on to it.
    It is there with the train, not before."""
    # Up from the Allied start, slantwise on to the flat rear of its frame, which lies at 10: one goes on past it to
    # the canal, round its foot into the pit, or up.
    F = Frame(yard, 88.9, 1111.2, 40)       # s climbs south-east
    world, yard.brushes = yard.brushes, []
    low = min(canal.height(*F.at(0, t)) for t in (-1.95, 0, 1.95))-4
    slope = lambda s: low+(12-low)*min(s, 8)/8
    for i in range(6):
        t = -1.9+i*.64
        F.prism([(0, slope(0)-5), (8, 7), (8, 12), (0, slope(0))], 't', t, t+.6, 'ty_switch/redsteel')
        F.box(8, t, 9.7, t+.6, 7, 12, 'ty_switch/redsteel')
    for s in (1, 4.4):
        F.prism([(s, slope(s)-11), (s+.4, slope(s+.4)-11), (s+.4, slope(s+.4)-5), (s, slope(s)-5)], 't', -2, 2, IRON)
    # Trestles carry its upper end.
    for s in (5.6, 8.6):
        for t in (-1.8, 1.5):
            F.box(s, t, s+.3, t+.3, -118, slope(s)-6, BEAM)
        F.box(s, -1.95, s+.3, 1.95, slope(s)-13, slope(s)-5, BEAM)
    F.prism([(5.7, -100), (6.1, -100), (8.8, -4), (8.4, -4)], 't', -1.75, -1.55, BEAM)
    F.prism([(5.7, -100), (6.1, -100), (8.8, -4), (8.4, -4)], 't', 1.55, 1.75, BEAM)
    parts, yard.brushes = yard.brushes, world
    F.prism([(-.1, slope(0)-24), (8, -12), (8, 12), (-.1, slope(0))], 't', -1.95, 1.95, CLIP)
    F.box(8, -1.95, 9.7, 1.95, 2, 12, CLIP)
    yard.entities.append(Entity('func_static', dict(targetname='wreck_ramp', scriptname='wreck_ramp'), parts))


def alley(yard):
    """What closes the White Building's alley and the canal's west bank."""
    B = yard.box
    F = Frame(yard, 0, 0, 0)
    B(86.5, 1131.9, 88.9, 1149.4, BASE, 120, BRICK)          # up to the works, not into them
    B(86.3, 1132.6, 89.1, 1149.38, 120, 130, CONCRETE)
    # It ends inside the warehouse's landing. Its face meets the warehouse's very corner: a strip of the rubble behind
    # showed between them.
    F.box(88.5, -1146.4, 138.8, -1145.1, BASE, 10, BRICK)
    F.box(88.5, -1146.6, 138.9, -1144.9, 10, 19, CONCRETE)
    # To the sky: players boost each other. One may walk on it, but not get on to the works' roof or sills.
    F.box(86.5, -1149.4, 135, -1148.9, 10, 920, CLIP)
    F.box(86.3, -1150, 89.1, -1131.9, 120, 920, CLIP)
    F.box(86.3, -1132.4, 88.5, -1119, 130, 920, CLIP)
    pilasters(F, '+t', -1145.1, (94, 102, 110, 118, 126, 134), -110, 14)
    # The wedge between the works and the warehouse's landing was a pit behind bare clip. The corner house comes
    # forward here, and round the landing's end: its rubble, its oak and plaster above, its tiles.
    wedge = [(130.9, 1148.9), (135, 1148.7), (130.9, 1152.8)]
    block(yard, wedge, BASE, 183, RUBBLE)
    block(yard, wedge, 183, 296, PLASTER)
    W, long = Frame.along(yard, *wedge[:2])
    framing(W, '+t', 0, .05, long-.1, 183, 296, (.05, 1.8, long-.6))
    # One low slope of tiles over it and over the landing's end, that runs in under the big roof behind: a peak, a fin
    # and a ridge beam stood about there.
    slope = lambda q: 301+6*(q[1]-1148.4)
    eaves = [(130.5, 1148.4), (135.3, 1148.4), (136.1, 1149.2), (131.4, 1153.9), (130.5, 1153)]
    yard.brushes.append(column([P(*q) for q in eaves][::-1], 294, tuple((*P(*q), slope(q)) for q in eaves[:3]), TILE, OAK, CAULK, detail=True))
    # The works behind it, under two round roofs.
    house(yard, [(86.5, 1149.4), (110, 1149.4), (110, 1156), (86.5, 1156)], 190, RED, (50, ), 3.4, 104, 1.6, (1, 2, 3), 5, 0)
    F.vault(86.5, -1156, 110, -1149.4, 197, 74, 's', ROOF, RED)
    house(yard, [(110, 1149.4), (131, 1149.4), (131, 1156), (110, 1156)], 230, BRICK, (40, 140), 3, 72, 2.2, (1, 2, 3), 6, 0)
    F.vault(110, -1156, 131, -1149.4, 237, 74, 's', ROOF, BRICK)
    F.chimney(107, -1155, 200, 470, 1.8)
    B(88.5, 1146.4, 137, 1149.4, BASE, 10, CONCRETE)
    # West of the broken wing: a shed joined to its wall.
    house(yard, [(64, 1119.5), (89, 1119.5), (89, 1132.4), (64, 1132.4)], 130, RED, (0,), 3, 96, 2.6, (1, 2, 3), 5, 0)
    F.gable(64, -1132.4, 88, -1119.5, 137, 96, 's', ROOF, RED)
    # Lived-in: pipes along the works' wall, stores, a cart of coal. On top of the wall, along the works, behind what
    # stops a player there: below they ran through the pipes and crates on the ground and stopped nobody. They come
    # out of the cross wall; at the house the big one goes down through the ledge, the small one up the works' wall
    # and into it over the lower windows, each through a flange.
    flange = lambda u, v, z, r, axis: turned(yard, STEEL, straight([(0, r+3.5), (3, r+3.5), (3, r)]), (*P(u, v), z), axis, wrap=1)
    v, u = 1149.17, 130.35
    tube(yard, RUST, [(*P(88.7, v), 21), (*P(u-.15, v), 21), (*P(u, v), 17), (*P(u, v), 6)], 5)
    tube(yard, IRON, [(*P(88.7, v), 33), (*P(u-.12, v), 33), (*P(u, v), 37), (*P(u, v), 122), (*P(u, v+.08), 126), (*P(u, v+.5), 126)], 3.5)
    flange(88.9, v, 21, 5, (1, 0, 0))
    flange(88.9, v, 33, 3.5, (1, 0, 0))
    flange(u, v, 10, 5, (0, 0, 1))
    flange(u, 1149.4, 126, 3.5, (0, 1, 0))
    for z in (62, 98):
        F.box(u-.18, -1149.42, u+.18, -1149.02, z, z+5, STEEL)
    for u in range(91, 131, 6):
        F.box(u, -1149.42, u+.25, -1148.95, 10, 38, STEEL)
    z = lambda u, v: round(canal.height(u, v))-2
    F.crate(119, -1144.9, z(120, 1144), 2.4)
    F.crate(121.6, -1144.9, z(122, 1144), 2, True)
    F.crate(96.4, -1144.9, z(97.5, 1144), 2.2, True)
    for u, v in ((99.4, 1144.4), (124.6, 1144.5), (125.8, 1144.3), (106.6, 1135.2)):
        barrel(yard, u, v, z(u, v))
    barrel(yard, 100.8, 1143.6, z(100.8, 1143.6), 25)
    for u, v, zz, p in ((95, 1140, 50, 560), (104, 1141, 40, 460), (112, 1141.6, 40, 520), (121, 1141, 40, 460), (130, 1141, 40, 520),
                        (146, 1138, 30, 420), (156, 1118, 40, 480)):
        yard.lamp(u, v, zz, p, MOON)
    # On the White Building's wall by its corner, not beside the lean-to nor off the corner. One can stand on it: the
    # arm, the shade and the rod in one plain body.
    x, y = P(136.25, 1134.38)
    tube(yard, IRON, [(x, y+4, 66), (x, y-34, 66)], 2.6)
    tube(yard, IRON, [(x, y+2, 40), (x, y-20, 65)], 1.8)
    lantern(yard, 136.25, 1135.4, 65, 340, WARM, 12)     # lower
    F.box(135.65, -1136, 136.85, -1134.3, 53, 68, CLIP)


# ---- the warehouse and the pad -------------------------------------------
def warehouse(yard):
    """Shut at the ground; its upper floor joins the planks to the stairs on the pad."""
    D = Frame(yard, 138.5, 1145.2)
    TOP = 296
    L, S = 33.6, 10.7
    D.box(0, 0, S, L, BASE, STORE-8, BRICK)
    D.box(0, 0, S, L, STORE-8, STORE, BRICK, FLOORING)
    ring = 'miltary_wall/concrete_c07bcmp'
    # From the end wall on: its own end lay in that wall's plane.
    D.wall('t', 0, .9, .9, L, STORE, TOP, [(7.4, 11, STORE+30, STORE+128, 'arch'), (25.4, 29.4, STORE+8, STORE+126, 'arch')], BRICK, ring)
    D.wall('t', S-.9, S, 0, L, STORE, TOP, [(17.8, 22, STORE+34, STORE+132, 'arch')], BRICK, ring)
    # Behind the gable it has no face: light crept along the joint.
    D.wall('s', 0, .9, .7, S, STORE, TOP, [(3.4, 6.8, STORE, STORE+118, 'arch', STORE+84)], BRICK, ring)
    end = D.box(0, 0, .7, .9, STORE, TOP, BRICK)
    p, q, r, _ = end.planes[D.EDGES['-t']]
    end.planes[D.EDGES['-t']] = (p, q, r, CAULK)
    D.wall('s', L-.9, L, 0, S, STORE, TOP)
    for a in (7.4, 17.8):
        lo, hi = ((-.15, 1.05), (S-1.05, S+.15))[a > 10]
        D.box(lo, a-.2, hi, a+(3.8 if a < 10 else 4.4), STORE+(26 if a < 10 else 30), STORE+(31 if a < 10 else 35), CONCRETE)
    # Its roof is round, over a ceiling of boards on beams. Boards have come down in four places, and one looks up
    # into the roof.
    holes = [(2.6, 8.2, 1.3, 6.1), (.9, 4.5, 11.6, 16.2), (5.5, 9.8, 18.6, 22.4), (1.8, 6.4, 28.5, 31.8)]
    n = 10
    wide = (S-1.8)/n
    runs = {}
    for i in range(n):
        s = .9+wide*(i+.5)
        cuts, t = [], .9
        for k, (a, b, c, d) in enumerate(holes):
            if a < s < b:
                # Broken off, not sawn: every board ends somewhere else.
                cuts.append((t, c+(i*7+k*3) % 5*.17))
                t = d-(i*3+k*5) % 4*.2
        for q in cuts+[(t, L-.9)]:
            runs.setdefault(q, []).append(i)
    for (t0, t1), rows in runs.items():
        while rows:
            m = 1
            while m < len(rows) and rows[m] == rows[0]+m:
                m += 1
            D.box(.9+wide*rows[0], t0, .9+wide*(rows[0]+m), t1, TOP, TOP+4, WOOD)
            rows = rows[m:]
    # A few hang down by one end.
    for s, t, d, drop in ((3.4, 2, 1.9, 34), (6.9, 5.7, -1.7, 26), (2.2, 15.9, -2, 38), (7.6, 18.9, 1.8, 30), (4.1, 31.2, -1.8, 30)):
        D.prism([(t, TOP), (t+d, TOP-drop), (t+d, TOP-drop+4), (t, TOP+4)][::1 if d > 0 else -1], 's', s, s+.8, WOOD)
    D.box(.9, .9, S-.9, L-.9, TOP+4, TOP+5, CLIP)         # nobody climbs in
    # The roof is open over them, for grenades and artillery.
    D.vault(0, 0, S, L, TOP+5, 76, 't', ROOF, BRICK, lining=ROOF, holes=holes)
    for a, b, c, d in holes:
        yard.lamp(*D.at((a+b)/2, (c+d)/2), TOP+36, 150, MOON)
    for t in (4.4, 10.6, 16.8, 23, 29.2):
        D.box(.9, t, S-.9, t+.5, TOP-12, TOP, BEAM)
    # Four of them broken off: a crouching player gets through, a standing one does not.
    bars(yard, Frame(yard, *D.at(0, 0), -45), -.45, 7.4, 11, STORE+30, STORE+128, hole=(2, 7, STORE+88))
    # Windows, both sides of the wall alike.
    for a, lit in ((2.2, 0), (13.4, 1), (17.8, 0), (22, 0)):
        for face, at in (('-s', 0), ('+s', .9)):
            D.arched(face, at, a, a+2.6, STORE+40, STORE+122, bool(lit) and face == '-s')
        D.panes('-s', 0, a, a+2.6, -56, 72, False)
    for a, lit in ((2.4, 1), (8, 0), (12.9, 0), (24.3, 1), (29.35, 0)):
        for face, at in (('+s', S), ('-s', S-.9)):
            D.arched(face, at, a, a+2.6, STORE+40, STORE+122, bool(lit) and face == '+s')
    # None at the corner by the alley: the lamp there lit its narrow side as an orange line.
    pilasters(D, '-s', 0, (5.8, 11.8, 16.6, 21, 24.4, 32.4), BANK, TOP-8)
    pilasters(D, '+s', S, (10.9, 16.6, 22.3, 28, 32.4), PAD, TOP-8)
    for face, at in (('-s', 0), ('+s', S)):
        D.slab(face, at, 0, L, 0, .2, STORE+168, STORE+178, CONCRETE)
    # A cornice round it, no slab: it had hidden the boards.
    for a, b, c, d in ((-.3, -.3, S+.3, .9), (-.3, L-.9, S+.3, L+.3), (-.3, .9, .9, L-.9), (S-.9, .9, S+.3, L-.9)):
        D.box(a, b, c, d, TOP, TOP+6, CONCRETE)       # on the brick: below its top the two shared a plane inside
    # Three pairs of loading doors on the pad, each in a round-headed frame of its own.
    for a in (12.4, 18.1, 23.8):       # each in the middle of its bay
        D.arched('+s', S, a, a+3.6, PAD, PAD+118, image='ty_switch/shutter', size=(512, 512), ring=CONCRETE)
        D.slab('+s', S, a-.3, a+3.9, 0, .5, PAD, PAD+5, CONCRETE)
    # A rack across the room: cover for who comes in over the planks.
    shelf(yard, D, .9, 21, 5.7, 22.2, STORE, 3, 38, full=True)
    D.crate(7.2, 28.4, STORE, 2.1, True)
    D.crate(7.2, 26, STORE, 2.1)
    D.crate(7.4, 27.2, STORE+63, 1.7)
    D.crate(7.1, 2, STORE, 2.2)
    for s, t in ((1.8, 2), (2.9, 1.7), (9, 14.6), (9, 15.8), (1.8, 31.8)):
        barrel(yard, *D.at(s, t), STORE)
    # Out of its end door: a landing, and the stairs down along the pad side, in one stone. The warehouse's own brick,
    # and one plane under the stairs' side.
    D.box(.7, -5, 15.2, 0, BASE, STORE-8, BRICK)          # west of.7 stands the house's gable
    D.box(.7, -5, 15.3, 0, STORE-8, STORE, CONCRETE)
    D.box(S, 0, 15.2, .9, BASE, STORE-8, BRICK)
    D.box(S, 0, 15.3, .9, STORE-8, STORE, CONCRETE)
    D.steps(S, .9, 15, 8.4, '-t', PAD, STORE, 13)
    D.prism([(.9, PAD-20), (8.4, PAD-20), (8.4, PAD+8), (.9, STORE)], 's', 15, 15.2, BRICK)
    D.railing((15.15, .9), (15.15, 8.3), (STORE, PAD+7), 38)
    D.railing((15.15, 0), (15.15, .9), STORE, 38)
    # The landing's end is the gable of the house beside it, built as that is: rubble, oak and plaster, a window,
    # tiles. Nobody is to look over it. Brick, cast concrete and bare stone all belonged to neither neighbour. From
    # the ground up: on the landing's brick and its ledge it looked stuck on.
    D.box(0, -5, .7, 0, BASE, 183, RUBBLE)
    D.box(0, -5, .7, 0, 183, TOP, PLASTER)
    for face, at in (('-s', 0), ('+s', .7)):
        framing(D, face, at, -5, 0, 183, TOP, (-5, -4.05, -1.45, -.5))
        D.panes(face, at, -3.3, -1.7, 207, 58, face == '-s')
    D.prism([(-.35, TOP-2), (1, TOP-2), (1, TOP+19), (-.35, TOP+5)], 't', -5.1, -.1, TILE)
    D.box(0, -5, .7, 0, TOP, 920, CLIP)
    D.box(1, -5, 15.2, -4.62, STORE, TOP, CLIP)       # nobody stands on the house's sills
    # The planks from the balcony. They lie on the opening's sill, which is bare brick: they ended against it before.
    # From the floor to their ends is one step.
    K, long = Frame.along(yard, (146.3, 1123), D.at(.1, 27.4))
    into = lambda s, t: (lambda q: ((q[0]-D.u)*D.c+(q[1]-D.v)*D.s))(K.at(s, t))
    reach = lambda s, t, d: s+(d-into(s, t))/(into(1, 0)-into(0, 0))
    ends = [max(reach(long, t, .36), reach(long, t+.96, .36)) for t in (-1.5, -.48, .54)]
    touch = min(reach(long, t, 0) for t in (-1.5, 1.5))
    rise = lambda s: UPPER+(STORE+12.4-UPPER)*s/touch
    for i, (t, b) in enumerate(zip((-1.5, -.48, .54), ends)):
        a = -.3+.2*(i % 2)
        K.prism([(a, rise(a)-4), (b, rise(b)-4), (b, rise(b)+1), (a, rise(a)+1)], 't', t, t+.96, WOOD)
    for s in (2.4, long-2.6):
        K.prism([(s, rise(s)-9), (s+.5, rise(s+.5)-9), (s+.5, rise(s+.5)-4), (s, rise(s)-4)], 't', -1.5, 1.5, BEAM)
    # The house on the corner and the long one beside it, with the shut gate.
    house(yard, [D.at(0, -14), D.at(0, -5), D.at(15.2, -5), D.at(15.2, -14)], 300, PLASTER, (94, 196), 3, 74, 2, (0, 2, 3), 5, 100, 3, TILE, base=(1, RUBBLE), timber=1, dormers=(1, ),
          centre=[(1, *D.at(8.1, -5))])          # in the middle of what one sees of it
    house(yard, [D.at(15.2, -14), D.at(15.2, -.2), D.at(37, -.2), D.at(37, -14)], 330, RENDER, (40, 136, 228), 3, 76, 2.4, (0, 2, 3), 6, 100, 3, TILE,
          base=(1, ASHLAR), dormers=(1, ), foot=PAD, bare=[(*D.at(25.8, -.2), 4.4, 100)])
    D.picture_on('+t', -.2, 24.2, 27.4, PAD, PAD+106, 'ty_switch/shutter', (512, 512), .2)
    for s in (23.8, 27.4):
        D.box(s, -.22, s+.4, .16, PAD, PAD+112, CONCRETE)
    D.box(23.6, -.22, 28, .3, PAD+106, PAD+118, CONCRETE)
    D.wall('s', -1.2, -.2, 37, 48.6, BASE, 150, side=RED)
    D.box(36.9, -1.35, 48.7, -.05, 150, 160, CONCRETE)
    pilasters(D, '+t', -.2, (37, 46.6), PAD, 140, RED)
    D.picture_on('+t', -.2, 39.6, 42.8, PAD, PAD+124, 'ty_switch/box_grey_doors', (256, 256), .16)
    D.picture_on('+t', -.2, 42.9, 46.1, PAD, PAD+124, 'ty_switch/box_grey_doors', (256, 256), .16)
    D.box(36.9, -.2, 48.7, .24, PAD, 420, CLIP)      # nobody stands on the doors' frames
    for s, t in ((5.2, 7), (5.2, 17.6), (5.2, 27.4)):
        lantern(yard, *D.at(s, t), TOP, 380, WARM, 40)
    # Between two windows, not on one. Lower and weaker: it lit the roof next door.
    lantern(yard, *D.at(10.6, -2.6), STORE+160, 230, WARM, 24)
    D.box(10.5, -5, 10.7, -2.5, STORE+158, STORE+163, IRON)


# Pad frame, in plan units. Keep the footprints shared with the pliers trigger.
CHEST = (29.95, 10.55, 32.5, 11.98)
TIES = (32.6, 9.35, 34.1, 12.12)
COVER_HEIGHT = 36


def pad_cover(D):
    """A low ammunition chest and a strapped bundle of spare railway sleepers."""
    a, b, c, d = CHEST
    lid = ('ty_switch/ammo_lid', (512, 256))
    side = ('ty_switch/ammo_case', (512, 256))
    end = ('ty_switch/ammo_end', (256, 256))
    D.box(a, b, c, d, PAD, PAD+COVER_HEIGHT, side[0],
          faces={'top': lid, '+t': side, '-t': side, '+s': end, '-s': end})

    a, b, c, d = TIES
    # Three layers with narrow seams. A smooth clip spans the seams.
    for i in range(3):
        for j in range(3):
            s = a+j*.5
            z = PAD+i*12
            D.box(s, b, s+.48, d, z, z+11, WOOD)
    for t in (b+.4, d-.56):
        D.box(a-.02, t, c, t+.16, PAD, PAD+COVER_HEIGHT, ty.WIRE)
    D.box(a, b, c, d, PAD, PAD+COVER_HEIGHT, CLIP)


def pad(yard):
    D = Frame(yard, 138.5, 1145.2)
    # Its edge over the towpath, measured in the original (and its three pictures): one broad stair in the middle
    # between low walls, a raised bed on either side, tall boards on the edge above the beds.
    E = Frame(yard, 169.8, 1129)
    E.steps(9.1, 0, 17.9, 3.4, '-t', BANK-3, PAD, 9)
    for a, b in ((-.8, 8.3), (18.7, 27.2)):
        E.prism([(0, BASE), (3.2, BASE), (3.2, -62), (0, -31)], 's', a, b, CONCRETE, DIRT)
        E.prism([(3.2, BASE), (5.2, BASE), (5.2, -67), (3.2, -62)], 's', a, b, CONCRETE, DIRT)
        E.box(a, 5.2, b, 5.75, BASE, -61, CONCRETE)
    for s, top in ((-1.6, -34), (8.3, PAD+8), (17.9, PAD+8)):       # the first is low: the planks go over it
        E.prism([(0, BASE), (3.3, BASE), (3.3, -61), (0, top)], 's', s, s+.8, CONCRETE)
        E.box(s, 3.3, s+.8, 5.75, BASE, -61, CONCRETE)
    for i, (a, b) in enumerate(((.1, 9.1), (17.9, 27))):
        # Painted steel plate between posts: neither boards nor the brick of every other wall. Falling apart: plates
        # hang askew, one has dropped, some are patched with roofing sheets, the top rail is broken. To a player it is
        # one smooth wall.
        n, w = 4, (b-a)/4
        for j in range(n):
            x, y = a+w*j, a+w*(j+1)
            plate = lambda p, q, lo, l, r, near, tex: E.prism([(p, PAD+lo), (q, PAD+lo), (q, PAD+r), (p, PAD+l)], 't', near-.1, near, tex)
            k = (j+2*i) % 4
            if k == 0:
                plate(x, y-.05, -3, 124, 114, -.08, HOARD)
                plate(x+.5, x+1.7, 8, 60, 66, .03, RUST)
            elif k == 1:
                plate(x, y, -3, 84, 96, -.08, HOARD)
                plate(x+.1, y-.7, 58, 121, 128, -.2, ROOF)
            elif k == 2:
                plate(x, x+w*.52, -3, 118, 122, -.08, HOARD)
                plate(x+w*.55, y, -3, 97, 88, -.08, HOARD)
                plate(x+w*.42, y+.2, 70, 116, 104, -.2, CLAD)
            else:
                plate(x, y, -3, 112, 121, -.08, ROOF)
                plate(x+.2, y-.9, 20, 52, 46, .03, HOARD)
            if k != 2:
                E.prism([(x, PAD+121), (y, PAD+(121 if k != 1 else 104)), (y, PAD+(127 if k != 1 else 110)), (x, PAD+127)], 't', -.42, -.32, STEEL)
        for j in range(n+1):
            x = a+(b-a-.3)*j/n
            E.box(x, -.52, x+.3, -.3, PAD, PAD+(132, 122, 128, 116, 130)[j], IRON)
        E.box(a, -.54, b, .1, PAD-3, PAD+128, CLIP)
    # A timber fence, a man and a half high, stands on the bank's stone kerb all the way to the pad, with two gaps
    # down to the canal.
    N = Frame(yard, 0, 0, 0)
    for k, (a, b) in enumerate((((152.6, 1114.2), (158.4, 1113.8)), ((163, 1115), (167, 1117.8)),
                                ((167, 1117.8), (168.2, 1118.9)), ((170.2, 1120.9), (173.4, 1123.9)))):
        N.boards((a[0], -a[1]), (b[0], -b[1]), BANK+5, 118, 2+k, wide=2.1, texture=ROOF)       # sheet iron
    # The climb at the warehouse's corner: planks along its wall, two crates that lie aslant and carry on the slope, level
    # with the red container beside them, and one more crate on top as cover. From up there one jumps on to the stair or
    # round the boards on to the pad.
    foot, rise = BANK-1, (-8-(BANK-1))/5.45
    slope = lambda q: foot+rise*(q+6.5)
    for i in range(3):
        t = .14+i*.66
        E.prism([(-6.5, foot-6), (-1.05, -14), (-1.05, -8), (-6.5, foot)], 't', t, t+.62, WOOD)
    for q in (-4.6, -2.6):
        E.box(q, .2, q+.4, 2, BANK-10, slope(q)-6, BEAM)
    for (a, z0), (b, z1) in (((-1.05, -8), (2.15, 25)), ((2.15, 25), (5.05, 33))):
        E.prism([(a, -76), (b, -76), (b, z1), (a, z0)], 't', .14, 2.1, 'wood/wood_m02', WOOD)
        h = lambda q: z0+(z1-z0)*(q-a)/(b-a)
        for q in (a+.35, b-.65):                # straps, one unit proud
            E.prism([(q, h(q)-3), (q+.3, h(q+.3)-3), (q+.3, h(q+.3)+1), (q, h(q)+1)], 't', .14, 2.1, BEAM)
    E.crate(5.1, .04, -55, 2.1)
    E.crate(5.3, .02, 8, 2.1, True)
    E.container(-.3, 2.15, 6.5, 5.1, -74, 107, 'red')
    # The landing circle, its lamps let into the ground: bollards were in everyone's way.
    u, v = CRATE
    x, y = P(u, v)
    for r in (8, 5):
        turned(yard, GOLD, [(0, r*30), (0, r*30-7), (0, r*30-14)], (x, y, PAD+.7), wrap=16)
    for k in range(8):
        a = radians(22.5+45*k)
        p, q = u+8.6*cos(a), v+8.6*sin(a)
        if (q-1129)+(p-169.8)*-1 < -.5 and p > 176:
            continue
        turned(yard, STEEL, [(0, 13), (1, 11), (1.5, 9)], (*P(p, q), PAD), wrap=1)
        turned(yard, 'ty_switch/amber', [(1.5, 9), (2, 5), (2.2, .01)], (*P(p, q), PAD), wrap=1)
        yard.lamp(p, q, PAD+30, 110, '1 .45 .2')
    # Cover: stores, drums, a container, a drum of cable.
    D.crate(16.4, 17.6, PAD, 2.4, True)
    D.crate(16.6, 20.2, PAD, 2.2)
    D.crate(16.6, 18.8, PAD+72, 1.8)
    pad_cover(D)
    D.crate(37.4, 6.6, PAD, 2.4, True)
    # Two crates behind the eastern boards, as in the original, and stores in the corner by the bridge.
    E.crate(19.5, -4, PAD, 2.5)
    E.crate(19.6, -6.8, PAD, 2.5, True)
    E.crate(24.7, -2.7, PAD, 2.1)
    E.crate(24.9, -2.5, PAD+63, 1.5, True)
    for q, t in ((23.7, -1.2), (24, -3.6), (22.9, -1.1)):
        barrel(yard, *E.at(q, t), PAD, texture='props/barrel_m02' if t < -3 else 'props/barrel_m01')
    D.container(20.4, 1.6, 27.6, 4.6, PAD, 84, 'red')
    for s, t in ((29.2, 2), (30.4, 1.9), (29.8, 3), (18.9, 21), (13, 25.6), (13, 24.4), (36.2, 7.4)):
        barrel(yard, *D.at(s, t), PAD)
    barrel(yard, *D.at(32, 3.2), PAD, 15)
    a = D.xyz(34.2, 13.4, PAD+30)
    axis = (cos(radians(D.yaw+20)), sin(radians(D.yaw+20)), 0)
    for k in (-20, 20):
        q = tuple(p+w*k for p, w in zip(a, axis))
        for way in (1, -1):
            turned(yard, WOOD, [(0, 30), (0, 15), (0, .01)], tuple(p+w*2*way for p, w in zip(q, axis)), tuple(way*w for w in axis), wrap=1)
        turned(yard, BEAM, [(-2, 30), (0, 30), (2, 30)], q, axis, wrap=2)
    turned(yard, IRON, [(-20, 19), (0, 19), (20, 19)], a, axis, wrap=6)
    c, s = axis[0], axis[1]
    yard.brushes.append(column([(a[0]+p*c*22-q*s*26, a[1]+p*s*22+q*c*26) for p, q in ((-1, -1), (1, -1), (1, 1), (-1, 1))], PAD, PAD+56,
                               CAULK, CAULK, CAULK, detail=True))
    # Suspend the four shades from the warehouse and the opposite brick wall.
    # Keep the former light origins. The loaded spans dip between the hangers.
    for t in (7.0, 22.3):
        left, right = 21, 41.6
        span = [(10.7, 198), (16, 176), (left, 161), (31.3, 153),
                (right, 161), (45, 177), (48.48, 198)]
        tube(yard, ty.WIRE, [D.xyz(s, t, z) for s, z in span], 1.15)
        for s, direction in ((10.7, 1), (48.48, -1)):
            axis = (direction*D.c, -direction*D.s, 0)
            turned(yard, IRON, [(-2, 7), (2, 7), (4, 2)], D.xyz(s, t, 198), axis)
        for s in (left, right):
            turned(yard, IRON, [(-4, 2), (0, 4), (3, 2)], D.xyz(s, t, 161))
            lantern(yard, *D.at(s, t), 161, 440, WARM, 30)
    # Where the walls of different houses meet, a pier of brick between them.
    for q in (D.at(37, -.4), D.at(48.4, -.4)):
        cylinder(yard, RED, *q, PAD, 150, 20, cap=CONCRETE, wrap=2)


def greengrid(yard):
    """The office tower: its lobby is the short way from the Axis warehouse to the pad."""
    G = Frame(yard, 189.7, 1162)
    TOP, CEIL = 330, 140
    ring = CONCRETE
    G.box(1.1, -18.5, 11.4, -1.5, BASE, PAD, CONCRETE)
    G.box(11.4, -18.5, 12.3, -.8, BASE, PAD, BRICK, CONCRETE)      # part of the house, so brick
    G.box(.6, -18.6, 1.6, .4, BASE, PAD-1, CONCRETE)      # under the joint with the pad's floor
    G.wall('t', 1.1, 2, -18.5, -.8, PAD, CEIL, [(-7, -3, PAD, PAD+128, 'arch', PAD+84), (-16.9, -12.9, PAD, PAD+128, 'arch', PAD+84)], BRICK, ring)      # each in the middle of its bay
    G.wall('t', 11.4, 12.3, -18.5, -.8, PAD, CEIL, [(-11, -7, PAD, PAD+128, 'arch', PAD+84)], BRICK, ring)
    G.wall('s', -18.5, -17.6, 1.1, 12.3, PAD, CEIL, (), BRICK)
    G.box(2, -17.6, 11.4, -1.5, CEIL-3, CEIL, WOOD)
    # Two lifts in the north-east wall: one stands open and lit, the other is shut.
    G.wall('s', -1.5, -.8, 2, 11.4, PAD, CEIL, [(2.8, 5.8, PAD, PAD+104), (7.4, 10.4, PAD, PAD+104)], BRICK)
    # Brick on the ground floor on the Axis side, under one band, all along it.
    G.box(.4, 1.8, 11.4, 10.4, BASE, CEIL, RED)          # the house below fills it from there up
    G.box(11.4, 1.8, 12.3, 10.4, BASE, CEIL, BRICK)
    G.box(.4, -.8, 7.4, 1.8, BASE, TOP, CONCRETE)
    G.box(10.4, -.8, 12.3, 1.8, BASE, TOP, BRICK)
    # The right one is open.
    G.box(7.4, -1.5, 10.4, 1.8, BASE, PAD, PLATE)
    G.box(1.1, -1.5, 7.4, -.8, BASE, PAD, CONCRETE)
    G.box(10.4, -1.5, 11.4, -.8, BASE, PAD, CONCRETE)
    G.box(7.4, -.8, 10.4, 1.8, PAD+110, TOP, IRON)
    G.picture_on('-t', 1.8, 7.4, 10.4, PAD, PAD+110, 'ty_switch/box_grey_end', (256, 256))
    G.picture_on('-t', -.8, 2.8, 5.8, PAD, PAD+104, 'ty_switch/lift', (128, 256))
    for a in (2.8, 7.4):
        G.box(a-.3, -1.7, a+.05, -1.4, PAD, PAD+112, STEEL)
        G.box(a+2.95, -1.7, a+3.3, -1.4, PAD, PAD+112, STEEL)
        G.box(a-.3, -1.74, a+3.3, -1.4, PAD+102, PAD+114, STEEL)          # proud of its posts
        turned(yard, 'ty_switch/amber', [(0, 5), (3, 4), (5, .01)], G.xyz(a+1.5, -1.7, PAD+121),
               tuple(p-q for p, q in zip(G.xyz(0, -1, 0), G.xyz(0, 0, 0))), wrap=1)
    G.box(6.4, -1.62, 6.8, -1.5, PAD+56, PAD+70, STEEL)          # its button, over the dado
    # Steel all round and a lit panel in its ceiling.
    for face, at in (('+s', 7.4), ('-s', 10.4)):
        G.slab(face, at, -.8, 1.7, 0, .1, PAD, PAD+110, PLATE)
        G.slab(face, at, -.8, 1.7, 0, .18, PAD+36, PAD+41, STEEL)
    G.box(8.1, -.2, 9.7, 1.1, PAD+108, PAD+110, 'ty_switch/lampglow')
    yard.lamp(*G.at(8.9, .4), PAD+94, 200, WARM)
    # The body over the lobby and its roof.
    house(yard, [G.at(.4, -18.7), G.at(.4, 10.4), G.at(12.5, 10.4), G.at(12.5, -18.7)], TOP, RED, (158, 238), 3, 62, 2, (), 5, 90, 3,
          z0=CEIL)
    for face, at in (('-s', 1.1), ('+s', 12.3)):
        G.slab(face, at, -18.6, 10.4, 0, .5, CEIL-8, CEIL+4, CONCRETE)
    for t in (-18.4, -12.3, -8.5, -2.3):
        G.slab('-s', 1.1, t, t+.8, 0, .3, PAD, CEIL-8, CONCRETE)
    # Its floor in the lobby: tiles, a dado on every wall, a desk. No columns.
    G.box(2, -17.6, 11.4, -1.5, PAD, PAD+1, CONCRETE, 'ty_switch/tiles')
    for face, at, a, b in (('+t', -17.6, 2, 11.4), ('-s', 11.4, -7, -1.5), ('-s', 11.4, -17.6, -11), ('+s', 2, -17.6, -16.9), ('+s', 2, -12.9, -7),
                           ('+s', 2, -3, -1.5), ('-t', -1.5, 2, 2.5), ('-t', -1.5, 6.1, 7.1), ('-t', -1.5, 10.7, 11.4)):
        G.slab(face, at, a, b, 0, .12, PAD, PAD+46, 'wood/wood_m06a')
        G.slab(face, at, a, b, 0, .2, PAD+46, PAD+51, BEAM)
    # A table: a top of boards on four legs, a stretcher, a drawer, a ledger and a lamp.
    G.box(3.2, -16.8, 7.8, -15, PAD+36, PAD+40, 'wood/wood_m02')
    for s in (3.4, 7.3):
        for t in (-16.6, -15.5):
            G.box(s, t, s+.3, t+.3, PAD, PAD+36, OAK)
        G.box(s+.08, -16.3, s+.22, -15.5, PAD+8, PAD+13, OAK)
    G.box(3.62, -16, 7.38, -15.85, PAD+8, PAD+13, OAK)
    G.box(3.5, -16.52, 7.5, -15.28, PAD+29, PAD+36, OAK)
    G.box(5, -16.3, 5.9, -15.6, PAD+40, PAD+43, 'wood/wood_m06a')
    turned(yard, IRON, [(0, 6), (2, 5), (4, 2)], G.xyz(6.9, -16, PAD+40), wrap=1)
    turned(yard, 'ty_switch/lampglow', [(4, 3), (9, 4), (14, .01)], G.xyz(6.9, -16, PAD+40), wrap=1)
    G.box(3.2, -16.8, 7.8, -15, PAD, PAD+40, CLIP)
    G.crate(9, -17.2, PAD, 2.1)
    G.crate(9.1, -14.9, PAD, 1.8, True)
    for t in (-14.6, -8.8, -3.6):
        for s, power in ((4.6, 280), (9.4, 200)):
            lantern(yard, *G.at(s, t), CEIL-3, power, WARM, 16)
            G.box(s-.6, t-.6, s+.6, t+.6, CEIL-21, CEIL, CLIP)          # the lamps stop one too
    # A slope down to the Axis warehouse, not stairs. It runs on into the ground, so no edge is left at its foot. The
    # steel ramp of Stage 2's wagon: slats on two strings over a smooth clip.
    z = lambda s: PAD+(BANK-9-PAD)*(s-12.3)/5
    G.prism([(12.3, BASE), (17.3, BASE), (17.3, z(17.3)), (12.3, z(12.3))], 't', -11, -7, CLIP)
    for t in (-11, -7.2):
        G.prism([(12.3, z(12.3)-14), (17.3, z(17.3)-14), (17.3, z(17.3)), (12.3, z(12.3))], 't', t, t+.2, IRON)
        G.box(14.4, t+.02, 14.6, t+.18, BASE, z(14.6)-12, IRON)
    for i in range(12):
        s = 12.36+i*.41
        G.prism([(s, z(s)-4), (s+.3, z(s+.3)-4), (s+.3, z(s+.3)), (s, z(s))], 't', -10.8, -7.2, PLATE)
    # A lamp over it, and moonlight in the corner beside: it was much darker than all round.
    G.box(12.3, -9.08, 13.7, -8.92, 126, 131, IRON)
    lantern(yard, *G.at(13.6, -9), 127, 420, WARM, 12)
    for q in ((198, 1181, 40, 460), (205, 1176, 40, 460)):
        yard.lamp(*q, MOON)
    # And the slit between the bridge's side and the tower: a base of the tower's own wall under its stone band, and
    # stone where the pad ends. No turret in the corner any more.
    G.box(-.35, -1.3, 1.1, 10.35, BASE, CEIL-8, RED)
    G.box(-.5, -1.45, 1.1, 10.5, CEIL-8, CEIL+4, CONCRETE)
    pilasters(G, '-s', -.35, (.6, 3.4, 6.2, 9), PAD-60, CEIL-17, RED)       # brick, not a bare white face
    G.box(-.5, -1.45, 1.1, 10.5, CEIL+4, 420, CLIP)       # nobody jumps on to it from the bridge
    G.box(-.3, -2.2, 1.2, .4, BASE, PAD-1, CONCRETE)
    # The houses round the Axis yard; the long one touches the warehouse.
    S = Frame(yard, 207.7, 1185.6, 58.7)
    house(yard, [(172.2, 1180.1), (177.2, 1175.4), (185.3, 1183.8), (184, 1190.2), (182, 1188.5)], 260, UPRIGHT, (20, 102, 170), 2.8, 62, 2.2,
          (2, 3, 4), 6, 100, 3, TILE, foot=PAD, base=(1, RUBBLE), timber=1, dormers=(1, ))
    house(yard, [(185.3, 1183.8), (190.4, 1178.9), (198.6, 1186.9), (204, 1181.6), S.at(-.3, .12), S.at(20.5, .12), (208.4, 1210.5),
                 (184, 1190.2)], 300, BRICK, (120, 204), 3, 70, 2.4, (5, 6, 7), 5, 100, 3, FLAGS, dormers=(1, ))


# ---- the Dark Shops, the courtyard and the MG building -------------------
def shops(yard):
    """A low passage under the long house, round the outside of the canal's corner."""
    B = yard.box
    CEIL = 72
    # The house over the locks: the freight viaduct ends in it. Two storeys of arches, then windows.
    F = Frame(yard, 0, 0, 0)
    house(yard, [(116, 1061.8), (152, 1061.8), (152, 1088), (116, 1088)], HOUSE, RENDER, (178, 274, 370, 466), 3, 72, 2.6, (0, 1), 6, 104, 3, TILE,
          base=(1, RUBBLE), timber=3, dormers=(2, ))
    for i, u in enumerate(range(119, 146, 5)):
        F.arched('-t', -1088, u, u+3.2, 54, 156, i % 4 == 1)
    # The passage's walls under its ceiling.
    for pts in ([(152, 1064), (166, 1064), (166, 1071.5), (152, 1071.5)],
                [(166, 1064), (178, 1066), (178, 1074), (172, 1072), (166, 1071.5)],
                [(178, 1066), (190, 1075), (190.5, 1082), (184, 1076.5), (178, 1074)]):
        block(yard, pts, BASE, CEIL-3, BRICK)
    legs = [(163.2, 1087.3), (167, 1079), (174, 1082.3), (184, 1087), (191, 1092), (194.3, 1095.7), (188.4, 1101.8),
            (184, 1097), (175, 1091.2), (166.3, 1087.4)]
    block(yard, legs, BASE, CEIL-3, BRICK)
    over = [[(152, 1064), (166, 1064), (166.3, 1087.4), (152, 1087.4)],
            [(166, 1064), (178, 1066), (175, 1091.2), (166.3, 1087.4)],
            [(178, 1066), (190, 1075), (184, 1097), (175, 1091.2)],
            [(190, 1075), (202.4, 1087.9), (188.4, 1102), (184, 1097)]]
    whole = [(152, 1064), (166, 1064), (178, 1066), (190, 1075), (202.4, 1087.9), (188.4, 1102), (184, 1097), (175, 1091.2),
             (166.3, 1087.4), (152, 1087.4)]
    for pts in over:
        block(yard, pts, CEIL, 169, BRICK)
        block(yard, pts, 169, HOUSE, RENDER)
        block(yard, pts, CEIL-3, CEIL, WOOD)
    house(yard, whole, HOUSE, RENDER, (82, 178, 274, 370, 466), 2.8, 72, 2.2, (0, 1, 2, 3, 4, 5, 9), 7, 104, 3, TILE, solid_=False,
          base=(1, BRICK), timber=4, dormers=(6, 8))
    # The room in its outer wall, with the command post: (190.5, 1082) to (199.5, 1091), 45 degrees.
    C, long = Frame.along(yard, (190.5, 1082), (199.5, 1091))
    a, b, back = 2.2, 8.4, 5.4
    C.box(0, 0, a, 7, BASE, CEIL, BRICK)
    C.box(b, 0, long-1.32, 7, BASE, CEIL, BRICK)
    C.box(a, back, b, 7, BASE, CEIL, BRICK)
    C.box(a, 0, b, back, BASE, BANK, CONCRETE, PAVING)
    C.box(a, .9, b, back, 54, CEIL, WOOD)
    C.wall('s', 0, .9, a, b, BANK, CEIL, [(a+.7, b-.7, BANK, BANK+128, 'arch', BANK+84)], BRICK, CONCRETE)
    for face, at, p, q in (('+s', a, .9, back), ('-s', b, .9, back), ('-t', back, a, b)):
        C.slab(face, at, p, q, 0, .16, BANK+44, BANK+50, BEAM)
    lantern(yard, *C.at((a+b)/2, 2.6), 54, 280, WARM, 14)
    # Stores in the corner; racking stood in the wall's plane there and flickered.
    C.crate(a+.12, 1.1, BANK, 1.5)
    C.crate(a+.14, 2.8, BANK, 1.3, True)
    C.crate(a+.2, 1.3, BANK+45, 1.1)
    # Pipes, cables and iron ribs under the ceiling.
    line = [(152.2, 1073.2), (164.4, 1073.2), (171.8, 1073.7), (177.2, 1075.5), (183.4, 1078), (189.4, 1083.4), (195.4, 1089.7), (197.6, 1087.9)]
    for off, z, r, t in ((0, CEIL-9, 6, RUST), (.62, CEIL-7, 4, IRON), (1.1, CEIL-6, 2.4, IRON)):
        tube(yard, t, [(*P(u-off*.35, v+off), z) for u, v in line], r)
    other = [(152.2, 1086.4), (162, 1086.4), (166.2, 1078.2), (174.4, 1081.4), (184.4, 1086.2), (191.2, 1091), (192.6, 1092.6), (191.8, 1094.6)]
    tube(yard, IRON, [(*P(u, v-.4), CEIL-8) for u, v in other], 3.4)
    for (u, v), (U, W) in (((156, 1071.5), (156, 1087.4)), ((162, 1071.5), (162, 1087.2)), ((168.6, 1071.7), (167.4, 1079.2)),
                           ((174, 1072.7), (172, 1081.4)), ((180.6, 1075.2), (177.4, 1083.9)), ((186.6, 1078.8), (182.4, 1086.2)),
                           ((190.5, 1082.2), (187.4, 1089.4))):
        H, w = Frame.along(yard, (u, v), (U, W))
        H.box(0, -.25, w, .25, CEIL-14, CEIL, IRON)
        for s, d in ((.1, 1), (w-.1, -1)):
            tube(yard, IRON, [H.xyz(s, 0, BANK), H.xyz(s, 0, CEIL-50), H.xyz(s+d*.5, 0, CEIL-26), H.xyz(s+d*1.7, 0, CEIL-10)], 4)
    yard.panel(159, 1071.5, 161, 1071.65, BANK+50, BANK+104, '-y', 'swf/fuse_box', (256, 256))
    # Shutters, crates and lamps in the passage.
    for a, b in ((153, 157), (163.4, 165.8)):
        F.picture_on('-t', -1071.5, a, b, BANK, BANK+112, 'ty_switch/shutter', (512, 512))
        F.slab('-t', -1071.5, a-.2, b+.2, 0, .3, BANK+112, BANK+122, STEEL)
    L, _ = Frame.along(yard, (174, 1082.3), (184, 1087))          # flush with the wall
    L.crate(3.2, .04, BANK, 2.4, True)
    L.crate(5.8, .04, BANK, 2.1)
    F.crate(153, -1075.4, BANK, 2.4)
    barrel(yard, 156.2, 1074.2, BANK)
    barrel(yard, *Frame(yard, 191, 1092, 48).at(1, .8), BANK)
    for u, v in ((159, 1080), (170.4, 1076.6), (181.4, 1081), (188.4, 1085.8)):
        lantern(yard, u, v, CEIL-3, 380, WARM, 14)


def courtyard(yard):
    # The building at its back, with a round tower on the corner that is seen from everywhere here.
    house(yard, [(198.6, 1090.1), (206, 1079.5), (226.4, 1096.8), (226.4, 1100.8), (223, 1103.8), (213.6, 1105.1)],
          430, RENDER, (40, 136, 232, 328), 3.2, 76, 2.4, (0, 1, 2, 3), 5, 100, 3, FLAGS, dormers=(5, ),
          bare=[(218.3, 1104.4, 4.6, 230)])           # none behind the lean-to's roof
    # A lean-to in the corner under one plain slope.
    lean = [(214.2, 1105), (223, 1103.8), (217.8, 1107.5)]
    block(yard, lean, BASE, 150, BRICK)
    eaves = [(213.7, 1104.9), (223.6, 1103.5), (217.8, 1107.9)]
    yard.brushes.append(column([P(*q) for q in eaves][::-1], 148, tuple((*P(*q), z) for q, z in zip(eaves, (206, 206, 158))), SLATE, BEAM, CAULK, detail=True))
    cylinder(yard, RED, 226.6, 1100, BASE, 470, 90, wrap=8, tall=128)
    turned(yard, CONCRETE, [(0, 92), (8, 98), (16, 98)], (*P(226.6, 1100), 462), wrap=8)
    turned(yard, SLATE, [(0, 100), (90, 60), (200, .01)], (*P(226.6, 1100), 478), wrap=10)
    # The wall to the canal, with its gate of iron bars open.
    K = Frame(yard, 200.5, 1114.5)
    for a, b in ((-15.6, -10.2), (-5.2, 0)):
        K.box(a, -.4, b, .5, BASE, BANK+118, BRICK)
        K.box(a-.05, -.5, b+.05, .6, BANK+118, BANK+126, CONCRETE)
    for s in (-10, -5.2):
        cylinder(yard, BRICK, *K.at(s, .05), BASE, BANK+132, 17, wrap=1)
        turned(yard, CONCRETE, [(0, 21), (6, 21), (12, .01)], K.xyz(s, .05, BANK+132), wrap=2)
    for hinge, way in ((-9.5, 1), (-5.7, -1)):
        for k in range(6):
            t = .8+k*.42
            tube(yard, IRON, [K.xyz(hinge, t, BANK+5), K.xyz(hinge, t, BANK+88+16*sin(pi*(k+1)/12))], 1.8)
        for z in (BANK+12, BANK+80):
            tube(yard, IRON, [K.xyz(hinge, .5, z), K.xyz(hinge, 3.1, z)], 2.2)
        K.box(hinge-.06, .5, hinge+.06, 3.1, BANK, BANK+104, CLIP)
    # The MG building: two rooms round a stair well, 115 over the courtyard. Brick outside, plaster inside.
    TOP = 190
    K.box(-.2, 0, 15.56, 5.7, BASE, MG-8, BRICK)
    K.box(8.3, 5.7, 15.56, 17.9, BASE, MG-8, BRICK)
    K.box(-.2, -.1, 15.66, 5.7, MG-8, MG, CONCRETE, FLOORING)
    K.box(8.3, 5.7, 15.66, 17.9, MG-8, MG, CONCRETE, FLOORING)
    K.box(3.4, 5.7, 8.3, 17.5, BASE, TOP, BRICK)
    # One window over the canal, with a broken machine gun in it.
    K.wall('s', 0, .9, 0, 15.56, MG, TOP, [(6, 9.4, MG+38, MG+132, 'arch')], BRICK, CONCRETE)
    K.box(5.8, -.2, 9.6, 1, MG+34, MG+39, CONCRETE)
    yard.broken_mg('mg_building', *K.at(7.7, 1), MG+22, round(K.yaw-90) % 360)
    K.wall('t', -.2, .7, 0, 6.5, MG, TOP)
    K.wall('s', 5.7, 6.5, -.2, 3.4, MG, TOP, [(.6, 3.2, MG, MG+122, 'arch')], BRICK, CONCRETE)
    K.wall('t', 14.4, 15.56, 0, 17.9, MG, TOP, [(10.4, 13.4, MG+40, MG+124, 'arch')], BRICK, CONCRETE)
    K.wall('s', 17, 17.9, 8.3, 15.56, MG, TOP, [(10, 13.4, MG, MG+122, 'arch', MG+84)], BRICK, CONCRETE)
    # The roof follows the rooms; the stairs lie open to the sky.
    plan = [K.at(-.2, 0), K.at(-.2, 6.5), K.at(3.4, 6.5), K.at(3.4, 17.9), K.at(15.56, 17.9), K.at(15.56, 0)]
    block(yard, plan, TOP-12, TOP, WOOD)
    house(yard, plan, TOP, BRICK, (), rise=0, solid_=False)
    # Two roofs that run into each other: the wing by the stairs is the lower one.
    roof(yard, K.rect(3.4, 0, 15.56, 17.9)[::-1], TOP+7, 96, 5.4)
    roof(yard, K.rect(-.2, 0, 9.4, 6.5)[::-1], TOP+7, 44, 2.9)
    # Nobody climbs on it from the bridge.
    K.box(-.7, -.6, 16.1, 18.4, TOP-20, 560, CLIP)
    for face, at, a, b, holes in (('+t', .9, .7, 14.4, ()), ('+s', 8.3, 5.7, 17, ()), ('+s', .7, .9, 5.7, ()), ('-s', 14.4, .9, 17, ())):
        K.slab(face, at, a, b, 0, .1, MG, MG+30, 'wood/wood_m06a')
        K.slab(face, at, a, b, 0, .18, MG+30, MG+36, FLOORING)
    K.chimney(4.6, 12, TOP+20, TOP+150)
    # Every window shows on both sides of its wall.
    for a, b in ((1.4, 4), (11.4, 14)):
        K.arched('-t', 0, a, b, MG+40, MG+124, a > 5)
        K.arched('+t', .9, a, b, MG+40, MG+124)
    K.arched('-s', -.2, 1.8, 4.4, MG+40, MG+124, True)
    K.arched('+s', .7, 1.8, 4.4, MG+40, MG+124)
    pilasters(K, '-t', 0, (-.2, 4.5, 10, 14.7), BANK, TOP-22)
    # Stairs from the courtyard with a steel railing, and down to the bridge's end. Wall, floor and stairs in one
    # line; brick shuts the slit behind them (51).
    K.box(-.2, 5.7, 3.4, 6.5, BASE, MG, CONCRETE)
    K.box(2.3, 16, 3.6, 19, BASE, 150, BRICK)
    K.box(1, 14.15, 3.5, 16.1, BASE, BANK+.4, CONCRETE, PAVING)
    K.steps(.2, 6.5, 3.4, 14.2, '-t', BANK, MG, 14)
    K.prism([(6.5, BANK-20), (14.2, BANK-20), (14.2, BANK+8), (6.5, MG)], 's', -.05, .2, CONCRETE)
    K.railing((.08, 6.6), (.08, 14.1), (MG, BANK+8), 38)
    K.steps(9.6, 17.9, 13.8, 21, '-t', PAD, MG, 6)
    K.crate(1, 1, MG, 1.9)
    K.crate(8.5, 6.8, MG, 2.1, True)          # out of the doorway
    K.crate(11.9, 1.2, MG, 2.1, True)
    barrel(yard, *K.at(9.2, 15.9), MG)
    barrel(yard, *K.at(9.2, 14.8), MG, texture='props/barrel_m02')
    # The corner by the stairs: stores, where the cabinets were.
    K.crate(-2.3, .7, BANK, 2.4)
    K.crate(-2.1, 3.3, BANK, 2.1, True)
    K.crate(-1.9, 1.5, BANK+72, 1.7)
    barrel(yard, *K.at(-3.2, 1.2), BANK)
    barrel(yard, *K.at(-3.3, 2.4), BANK, texture='props/barrel_m02')
    barrel(yard, *K.at(-.5, 6), BANK)
    # One in the corner, one beside it on the wall, a small one on top.
    K.crate(-17.4, 1.7, BANK, 2.2, True)
    K.crate(-15.1, .8, BANK, 1.9)
    K.crate(-17.2, 1.9, BANK+66, 1.5)
    barrel(yard, *K.at(-12.6, 1.2), BANK)
    for s, t, z, p in ((4.4, 3, TOP-12, 330), (11.6, 4, TOP-12, 300), (11.5, 12, TOP-12, 330)):
        lantern(yard, *K.at(s, t), z, p, WARM, 26)
    yard.lamp(*K.at(-6, 8), 40, 420, WARM)
    # The wedge between the wall and the passage's corner.
    block(yard, [(187.6, 1101.4), (189, 1103.1), K.at(-15.4, -.4), K.at(-15.4, .5), (190.4, 1102.4), (188.6, 1100.8)], BASE, BANK+118, BRICK)
    wedge = [(187.5, 1101.5), (189, 1103.25), K.at(-15.3, -.5), K.at(-15.3, .6), (190.5, 1102.2), (188.6, 1100.7)]
    block(yard, wedge, BANK+118, BANK+126, CONCRETE)


# ---- the bridge and the east bank ----------------------------------------
FENCE = 126         # the boards on the bridge's parapet
ROADWAY = [(0, PAD), (12, 35), (20, 62), (28, 74), (36, 68), (44, 40), (52, -5), (56, PAD)]


def deck(t):
    """A smooth hump through ROADWAY."""
    t = min(max(t, 0), 56)
    value = 0
    for d, w in ((-3, 1), (-1.5, 2), (0, 3), (1.5, 2), (3, 1)):
        x = min(max(t+d*min(1, t/3, (56-t)/3), 0), 56)
        for (a, z), (b, y) in zip(ROADWAY, ROADWAY[1:]):
            if x <= b:
                value += w*(z+(y-z)*(x-a)/(b-a))
                break
    return value/9


def bridge(yard):
    R = Frame(yard, 182.5, 1154.5)
    W = 10.2
    left, right, spring, rise = 20, 34.6, -118, 104
    mid, r = (left+right)/2, (right-left)/2
    n = 18
    curve = [(mid-r*cos(pi*i/n), spring+rise*sin(pi*i/n)) for i in range(n+1)]
    # The road in short lengths, on solid ground at both ends and on the arch between.
    ends = [k*2 for k in range(11)]
    for a, b in zip(ends, ends[1:]):
        R.prism([(a, BASE), (b, BASE), (b, deck(b)), (a, deck(a))], 's', 0, W, BRICK, PAVING)
    ends = [34.6, 36, 38, 40, 42, 44, 46, 48, 50, 52, 54, 56]
    for a, b in zip(ends, ends[1:]):
        R.prism([(a, BASE), (b, BASE), (b, deck(b)), (a, deck(a))], 's', 0, W, BRICK, PAVING)
    for (a, z), (b, y) in zip(curve, curve[1:]):
        R.prism([(a, z), (b, y), (b, deck(b)), (a, deck(a))], 's', 0, W, BRICK, PAVING)
    # A ring of stones round the arch on both faces.
    ring = [(mid-(r+.75)*cos(pi*i/n), spring+(rise+22)*sin(pi*i/n)) for i in range(n+1)]
    # It starts a little outside the arch, or the two would share a face.
    foot = [(mid-(r+.05)*cos(pi*i/n), spring+(rise+1.5)*sin(pi*i/n)) for i in range(n+1)]
    for i in range(n):
        for lo, hi in ((-.22-.08*(i % 2), .3), (W-.3, W+.22+.08*(i % 2))):
            R.prism([foot[i], foot[i+1], ring[i+1], ring[i]], 's', lo, hi, CONCRETE if i % 2 else 'miltary_wall/concrete_c07bcmp')
    # Parapets with stone caps that follow the hump. They begin and end where the road does. The gap over the crates
    # at the tower's corner: small crate, big crate, bridge.
    for s, first, stop in ((0, .4, 40.3), (W-.7, .4, 10.8), (W-.7, 13.8, 55.6)):
        k = round((stop-first)/2)
        ts = [first+(stop-first)*i/k for i in range(k+1)]
        for a, b in zip(ts, ts[1:]):
            R.prism([(a, deck(a)-2), (b, deck(b)-2), (b, deck(b)+38), (a, deck(a)+38)], 's', s+(0 if s else .04), s+(.66 if s else .7), BRICK)      # not in the plane of the bridge's side
            R.prism([(a, deck(a)+38), (b, deck(b)+38), (b, deck(b)+46), (a, deck(a)+46)], 's', s-.12, s+.82, CONCRETE)
        for t in (first, stop):
            cylinder(yard, BRICK, *R.at(s+.35, t), deck(t)-30, deck(t)+52, 15, wrap=1)
            turned(yard, CONCRETE, [(0, 19), (5, 19), (12, .01)], R.xyz(s+.35, t, deck(t)+52), wrap=2)
    # Tall boards on the canal's side, so nobody looks down the attackers' path from up here. One break in them, to
    # look down through.
    for a, b in ((6.4, 22), (24.2, 37.6)):
        R.boards((.35, a), (.35, b), lambda x, a=a: deck(a+x)+44, FENCE, 5, wide=1.9, texture=ROOF)
    # No clip over them: whoever gets up there may go over. Cover on it: a container, crates, drums.
    base = min(deck(24), deck(31))-2
    R.container(1.2, 24, 4.2, 31, base, 96, 'green')      # from its top one sees over the boards
    R.crate(7, 19.4, deck(20)-3, 2.2)
    R.crate(1.3, 41, deck(42)-10, 2.2, True)
    barrel(yard, *R.at(8.6, 22.6), deck(22.6))
    barrel(yard, *R.at(8.8, 33.8), deck(33.8))
    R.crate(W+.3, 10.85, BANK-2, 3)
    R.crate(W+.3, 14.0, BANK-2, 1.5, True)
    barrel(yard, *R.at(W+4, 11.6), BANK-2)
    for t in (17, 38):
        x, y, _ = R.xyz(W-.35, t, 0)
        X, Y, _ = R.xyz(W-1.9, t, 0)
        z = deck(t)+40
        tube(yard, IRON, [(x, y, z), (x, y, z+92), (x+(X-x)*.3, y+(Y-y)*.3, z+110), (X, Y, z+114)], 3)
        lantern(yard, *R.at(W-1.9, t), z+114, 440, WARM, 12)
        # Its pipes are curves, which nobody can touch: the post, the arm and the lamp in clip.
        yard.brushes.append(column([(x+5*cos(k*tau/6), y+5*sin(k*tau/6)) for k in range(6)], z, z+116, CLIP, CLIP, CLIP, detail=True))
        R.box(W-2.4, t-.45, W-.35, t+.45, z+90, z+118, CLIP)
    yard.lamp(*R.at(5, 27.4), -60, 280, WARM)
    # The two houses at the far end, with the alley between them.
    A = Frame(yard, 230.5, 1122)
    house(yard, [A.at(0, -11.2), A.at(0, 0), A.at(14.1, 0), A.at(14.1, -11.2)], 300, PLASTER, (24, 116, 208), 3, 70, 1.8, (1, ), 5, 100, 3, TILE,
          foot=BANK, base=(2, ASHLAR), timber=2, dormers=(0, ),
          bare=[(*A.at(9.4, 0), 3, 60)])
    house(yard, [(223, 1103.8), (227.4, 1108.8), (232.2, 1104), (226.4, 1100.8)], 260, UPRIGHT, (30, 130), 2.8, 72, 2, (1, 2, 3), 4, 60,
          base=(1, BRICK), timber=1)
    house(yard, [(229.4, 1106.9), (232.2, 1104), (253, 1104), (253, 1132.3), (238.2, 1115.3)], 300, BRICK, (136, 220), 3, 70, 2.4,
          (0, 1, 2, 3), 4, 80, slate=FLAGS, foot=PAD)
    house(yard, [(233.6, 1119.9), (238.2, 1115.3), (252.9, 1131.8), (253, 1139.4)], 360, RENDER, (-10, 86, 182, 274), 3, 70, 2.2, (1, 2), 5, 100, 3, TILE,
          foot=BANK, base=(1, ASHLAR), timber=3, dormers=(3, ),
          bare=[(*A.at(9.4, 3.7), 3, 60), (235.5, 1121.8, 1.9, 60)])       # no window at the second
    # In the corner of the bank under the bridge: stores, a drum of cable, sleepers.
    A.crate(.3, -13.7, BANK-6, 2.2, True)
    A.crate(2.8, -13.3, BANK-6, 1.8)
    A.crate(.6, -13.3, BANK+60, 1.4)
    barrel(yard, *A.at(5.4, -12), BANK-5)
    barrel(yard, *A.at(1.2, -14.7), BANK-5, texture='props/barrel_m02')
    timber(yard, A, 6.6, -12.7, 9.8, -11.5, BANK-5, 2)
    # The corner before the alley: a doorway with its lamp, stores.
    H, long = Frame.along(yard, (229.4, 1106.9), (238.2, 1115.3))
    H.arched('-t', 0, 4.4, 7.6, PAD, PAD+110, image='ty_switch/shutter', size=(512, 512), ring=CONCRETE)
    H.slab('-t', 0, 4, 8, 0, .8, PAD, PAD+5, CONCRETE)
    H.crate(long-2.03, -2.03, PAD, 2, True)
    H.crate(1.2, -2.5, PAD, 2.1)
    barrel(yard, *H.at(3.8, -1), PAD)
    H.box(5.95, -1.6, 6.05, 0, 104, 109, IRON)
    lantern(yard, *H.at(6, -1.5), 106, 300, WARM, 12)
    # The alley to the east bank: a wall across it with a ramp on its far side, so one gets over from there only.
    A.steps(.3, .1, 4.9, 3.68, '-s', BANK, PAD, 9)
    A.box(9, .02, 9.7, 3.7, BASE, 36, BRICK)
    A.box(8.9, .02, 9.8, 3.7, 36, 43, CONCRETE)
    for a, b in ((0, .45), (3.27, 3.72)):       # piers where it meets the houses
        A.box(8.7, a, 10, b, BASE, 52, BRICK)
        A.box(8.6, a, 10.1, b+(.06 if a == 0 else 0), 52, 60, CONCRETE)
    # Planks propped on drums and a crate; to a player still the same smooth ramp.
    A.box(9.7, .1, 11.2, 3.5, BANK-10, 8, CLIP)
    lie = lambda s: 8+(BANK-18)*(s-11.2)/8
    # As wide as the planks, and its foot's corners cut off: one caught on them.
    A.prism([(11.2, BANK-20), (16.8, BANK-20), (16.8, lie(16.8)), (11.2, 8)], 't', .16, 3.36, CLIP)
    yard.brushes.append(column([P(*A.at(*q)) for q in ((16.8, .16), (17.6, .16), (19.1, 1), (19.1, 2.5), (17.6, 3.36), (16.8, 3.36))][::-1], BANK-20,
                               tuple((*P(*A.at(s, t)), lie(s)) for s, t in ((16.8, .16), (19.1, .16), (16.8, 3.36))), CLIP, CLIP, detail=True))
    for i, (t, w, end) in enumerate(((.16, 1, 19.1), (1.24, 1.06, 18.8), (2.38, .98, 19.1))):
        A.prism([(9.75+.2*i, 4), (11.2, 4), (11.2, 8), (9.75+.2*i, 8)], 't', t, t+w, WOOD)
        A.prism([(11.2, 4), (end, lie(end)-4), (end, lie(end)), (11.2, 8)], 't', t, t+w, WOOD)
    for t in (.75, 1.8, 2.85):
        for z in (BANK-2, BANK+44):
            barrel(yard, *A.at(10.5, t), z, texture='props/barrel_m02' if t == 1.8 else 'props/barrel_m01')
    A.crate(12.6, .3, BANK-2, 1.5)
    A.crate(12.7, 2, BANK-2, 1.4, True)
    A.prism([(13.9, lie(13.9)-11), (14.3, lie(14.3)-11), (14.3, lie(14.3)-4), (13.9, lie(13.9)-4)], 't', .1, 3.5, BEAM)
    # Nobody stands on the sills along it. As deep as the sills, from the ground up, and only where the houses are.
    A.box(0, 0, 14.1, .3, BANK-10, 200, CLIP)
    A.box(.3, 3.4, 26, 3.72, BANK-10, 200, CLIP)
    # Low walls by the steps, so the ground ends where the houses do.
    for t in (.02, 3.5):
        A.prism([(.3, BANK-10), (4.9, BANK-10), (4.9, BANK+4), (.3, PAD+2)], 't', t, t+.2, CONCRETE)
    lantern(yard, *A.at(7, 1.9), 206, 460, WARM, 16)
    A.box(6.9, 0, 7.1, 3.8, 204, 209, IRON)
    # The gaps at the bridge's far end.
    block(yard, [R.at(W-.05, 53.8), R.at(W-.05, 56.2), A.at(-.05, .2), A.at(.4, .2), A.at(.4, -1.2)], BASE, PAD+46, BRICK)
    # And the slit between it and the red house.
    R.box(W-.12, 45.7, 11.2, 56, BASE, PAD+40, BRICK)
    R.box(W-.05, 45.6, 11.3, 56, PAD+40, PAD+49, CONCRETE)
    block(yard, [R.at(-.02, 40.2), R.at(.9, 40.2), R.at(.9, 43.4), R.at(-.02, 43.4)], BASE, deck(41)+38, BRICK)
    # The wall that shuts the east bank: brick bays between round piers, iron palings, drains with rust under them,
    # ivy.
    for (a, b), (c, d) in (((249.7, 1136.1), (236.9, 1150.2)), ((236.9, 1150.2), (258.6, 1187.1))):
        F, long = Frame.along(yard, (a, b), (c, d))
        F.box(0, -.4, long, .3, BASE, BANK+30, BRICK)
        F.box(0, -.5, long, .4, BANK+30, BANK+38, CONCRETE)
        k = round(long/6)
        for i in range(k+1):
            s = long*i/k
            cylinder(yard, BRICK, *F.at(s, 0), BED-10, BANK+124, 16, wrap=1)
            turned(yard, CONCRETE, [(0, 20), (5, 20), (14, .01)], F.xyz(s, 0, BANK+124), wrap=2)
            if i == k:
                break
            if i == k-1 and c > 250:
                # The last bay is brick, as high as the wall it runs into.
                F.box(s, -.4, long+.3, .5, BANK+30, 40, BRICK)
                F.box(s-.1, -.5, long+.3, .6, 40, 50, CONCRETE)
                for x in (s, long):
                    cylinder(yard, BRICK, *F.at(x, 0), BED-10, 60, 21, wrap=1)
                    turned(yard, CONCRETE, [(0, 25), (6, 25), (16, .01)], F.xyz(x, 0, 60), wrap=2)
                break
            m = round(long/k/.72)
            for j in range(1, m):
                x = s+long/k*j/m
                tube(yard, IRON, [F.xyz(x, 0, BANK+36), F.xyz(x, 0, BANK+104+12*sin(pi*j/m))], 1.6)
            for z in (BANK+48, BANK+96):
                tube(yard, IRON, [F.xyz(s, .08, z), F.xyz(s+long/k, .08, z)], 2)
        F.box(0, -.2, long, .2, BANK+38, 220, CLIP)


# ---- the south end -------------------------------------------------------
def backdrop(yard):
    """The far buildings over the east bank stood blank: storeys of windows, bands of stone."""
    F = Frame(yard, 0, 0, 0)
    # Two different buildings: a mill of brick with a tarred upper storey, and a cold store without windows, its hoist
    # doors one above the other and a fire stair beside them.
    at, a, b = 253, 1140.5, 1171.5
    for z in (30, 130, 230):
        for i in range(5):
            v = a+(b-a)*(i+.5)/5
            F.panes('-s', at, -v-1.6, -v+1.6, z, 76, (i*3+z//10) % 7 == 0)
        F.slab('-s', at, -b, -a, 0, .2, z-24, z-16, CONCRETE)
    pilasters(F, '-s', at, [-b, *(-(a+(b-a)*i/5)-.45 for i in range(1, 5)), -a-.9], BANK, 316)
    F.slab('-s', at, -b, -a, 0, .56, 326, 336, STEEL)
    F.slab('-s', at, -b, -a, 0, .3, 330, 520, CLAD)
    for i in range(3):
        v = a+(b-a)*(i+.5)/3
        F.panes('-s', at-.3, -v-2.6, -v+2.6, 396, 44, i == 1)
    # All of its front in one stone, not a slab of cast on a brick house, and at every landing of the stair a door and
    # a window.
    at = 262
    F.slab('-s', at, -1194, -1172, 0, .25, BANK-20, 590, ASHLAR)
    for z in (168, 284, 400, 516):
        F.slab('-s', at-.25, -1194, -1172, 0, .12, z-2, z+6, CONCRETE)
    for z in (60, 176, 292, 408):
        F.picture_on('-s', at-.25, -1186.4, -1184.5, z, z+88, 'ty_switch/door', (256, 512))
        F.panes('-s', at-.25, -1192.4, -1190.2, z+28, 52, z == 176)
    for z in (60, 176, 292, 408):
        F.picture_on('-s', at-.25, -1179.4, -1175.6, z, z+96, 'ty_switch/shutter', (512, 512), .16)
        F.slab('-s', at-.25, -1179.8, -1175.2, 0, .9, z-8, z, STEEL)
        F.slab('-s', at-.25, -1188.4, -1182.2, 0, 1.5, z-6, z, STEEL)
        F.railing((at-1.7, -1188.4), (at-1.7, -1182.2), z, 34, 1.6)
    for k, z in enumerate((60, 176, 292)):
        p, q = (-1188, -1182.8) if k % 2 else (-1182.8, -1188)
        F.prism([(p, z-4), (p, z+3), (q, z+119), (q, z+112)], 's', at-1.6, at-.6, IRON)
    F.box(at-3.2, -1177.7, at-.25, -1177.3, 520, 532, STEEL)


def boats(yard):
    """Narrowboats aground in the bed, well clear of the walls."""
    for u, v, angle, length, tilt in ((160.4, 1101.6, 8, 7, 0), (191.6, 1123.4, 47, 7.4, 0), (219.6, 1157.6, 52, 6.6, 0), (240.6, 1183.4, 58, 7.2, 0)):
        F = Frame(yard, u, v, angle)
        F.boat(round(canal.height(u, v))+13, length)


def spawn(yard):
    """The Axis warehouse beside the canal, their yard, and the sewer the canal ends in."""
    S = Frame(yard, 207.7, 1185.6, 58.7)
    TOP, L, W = 90, 27.4, 16.4
    S.box(0, 0, L, W, BASE, BANK+1, CONCRETE, PAVING)
    # Its floor runs out into the ground at the three doors.
    for pts, along, lo, hi in (([(W-.1, BASE), (W+1.9, BASE), (W+1.9, BANK-9), (W-.1, BANK+1)], 's', 15.4, 19.4),
                               ([(-1.9, BASE), (.1, BASE), (.1, BANK+1), (-1.9, BANK-9)], 't', 4.2, 12.2),
                               ([(L-.1, BASE), (L+1.9, BASE), (L+1.9, BANK-9), (L-.1, BANK+1)], 't', 4.2, 12.2)):
        S.prism(pts, along, lo, hi, CONCRETE, PAVING)
    # Sheet metal over a concrete foot, as the original's. Windows one can jump out of, towards the canal.
    out = [(2.6, 6.2), (8.6, 12.2), (22.4, 26)]
    door = (15.4, 19.4)
    S.wall('s', 0, .8, 0, L, BANK, BANK+38, (), CONCRETE)
    S.wall('s', 0, .8, 0, L, BANK+38, TOP, (), ROOF)
    S.wall('s', W-.8, W, 0, L, BANK, BANK+38, [(*door, BANK, BANK+38)], CONCRETE)
    S.wall('s', W-.8, W, 0, L, BANK+38, TOP, [(*door, BANK+38, BANK+134, 'arch'), *((a, b, BANK+38, BANK+130) for a, b in out)], ROOF)
    for a, b in out:
        S.box(a-.15, W-1, b+.15, W+.25, BANK+34, BANK+39, CONCRETE)
        S.box(a-.2, W-.95, b+.2, W+.15, BANK+129, BANK+137, STEEL)
        for s in (a-.12, b-.03):
            S.box(s, W-.95, s+.15, W+.15, BANK+39, BANK+130, STEEL)
        if a != 8.6:        # one gets out by the middle one only
            bars(yard, Frame(yard, *S.at(0, 0), 58.7), W-.4, a, b, BANK+39, BANK+130)
    # The gables stand open under a round roof.
    for lo, hi, a, b in ((0, .8, 4.2, 12.2), (L-.8, L, 4.2, 12.2)):
        # On the same stone foot as the long sides.
        S.wall('t', lo, hi, .8, W-.8, BANK, BANK+38, [(a, b, BANK, BANK+38)], CONCRETE)
        S.wall('t', lo, hi, .8, W-.8, BANK+38, TOP, [(a, b, BANK+38, BANK+164, 'arch')], ROOF, STEEL)
    for t in (.8, W-.8):
        for s in (1.4, 7.2, 13.6, 20.6):
            S.box(s, t-.3, s+.4, t+.3, BANK, TOP-1, IRON)
    n, R0 = 12, W/2
    rise = 92
    head = [(R0-R0*cos(pi*k/n), TOP+rise*sin(pi*k/n)) for k in range(n+1)]
    over = [(R0-(R0+.15)*cos(pi*k/n), TOP+rise*sin(pi*k/n)) for k in range(n+1)]
    for lo, hi in ((0, .8), (L-.8, L)):
        S.prism(head, 's', lo, hi, ROOF)
    for (a, za), (b, zb) in zip(over, over[1:]):
        S.prism([(a, za-2), (b, zb-2), (b, zb+8), (a, za+8)], 's', -.5, L+.5, ROOF)
    # Nobody climbs on it, nor on the lean-to behind.
    for (a, za), (b, zb) in zip(over, over[1:]):
        S.prism([(a, za+6), (b, zb+6), (b, 640), (a, 640)], 's', -.6, L+.6, CLIP)
    for s in (4.6, 11.4, 17.2, 22.8):
        tube(yard, IRON, [S.xyz(s, t, z-12) for t, z in head[1:-1]], 3.4)
        tube(yard, IRON, [S.xyz(s, .8, TOP+6), S.xyz(s, W-.8, TOP+6)], 2.6)
        for t in (5, R0, W-5):
            tube(yard, IRON, [S.xyz(s, t, TOP+6), S.xyz(s, t, TOP+rise*(1-((t-R0)/R0)**2)**.5-12)], 1.8)
    for s, t, w, z in ((1.6, 1.2, 2.4, 1), (4.2, 1.2, 2, 0), (13, 12.6, 2.2, 1), (21, 1.2, 2.5, 0), (23.7, 1.2, 1.9, 1)):
        S.crate(s, t, BANK, w, bool(z))
    S.crate(1.8, 1.4, BANK+72, 1.9)
    shelf(yard, S, 8, 1, 14, 2.2, BANK, 3, 42)
    for s, t in ((16, 1.6), (17, 1.6), (16.5, 2.6)):
        barrel(yard, *S.at(s, t), BANK)
    barrel(yard, *S.at(19, 2), BANK, 70)
    for s in (6.6, 14.4, 21.2):
        lantern(yard, *S.at(s, R0), TOP+6, 380, WARM, 26)
    # The yard behind it: a wall, houses with roofs over it, and a brick end wall.
    Y = Frame(yard, 207.7, 1209.8)
    house(yard, [Y.at(-.4, -6), Y.at(-.4, -.02), Y.at(19, -.02), Y.at(19, -6)], 210, ASHLAR, (-46, 52, 136), 3.2, 66, 2, (0, 2, 3), 5, 100, 2.9, TILE,
          foot=BANK, dormers=(1, ))
    house(yard, [Y.at(19, -6), Y.at(19, -.02), Y.at(40.4, -.02), Y.at(40.4, -6)], 250, UPRIGHT, (-46, 60, 152), 3.2, 70, 2.4, (0, 2, 3), 6, 80,
          foot=BANK, base=(1, BRICK), timber=1)
    Y.box(39.6, 0, 40.6, 18.2, BASE, 40, CAST)
    Y.box(39.5, -.02, 40.8, 18.3, 40, 49, CONCRETE)
    # The clips stand over the whole of the walls' caps: one stood on the lip of this one.
    Y.box(39.4, -1, 41, 20, 49, 220, CLIP)
    # Behind the end wall a water tower and one tree, no more house fronts.
    x, y = Y.at(44, 10)
    for p, q in ((-1.7, -1.7), (1.7, -1.7), (1.7, 1.7), (-1.7, 1.7)):
        yard.box(x+p-.15, y+q-.15, x+p+.15, y+q+.15, BASE, 236, STEEL)
    for z in (90, 170):
        for q in (-1.7, 1.7):
            yard.box(x-1.85, y+q-.08, x+1.85, y+q+.08, z, z+6, IRON)
            yard.box(x+q-.08, y-1.7, x+q+.08, y+1.7, z, z+6, IRON)
    yard.box(x-2.4, y-2.4, x+2.4, y+2.4, 236, 244, STEEL)
    cylinder(yard, RUST, x, y, 244, 344, 70, wrap=4)
    turned(yard, ROOF, [(0, 76), (26, 38), (44, .01)], (*P(x, y), 344), wrap=4)
    tube(yard, IRON, [(*P(x, y), BASE), (*P(x, y), 244)], 6)
    yard.tree(*Y.at(43.4, 3.4), 290, 72)
    # An embankment behind it all, up to the sky: over the wall one saw where the ground ends.
    corner, end = Y.at(47, 19.4), (271.4, 1195.6)
    Y.prism([(40.9, BASE), (46.6, BASE), (46.6, 150), (40.9, 20)], 't', -7, 19.4, ty.TURF)
    Y.prism([(-6.6, BASE), (-1.5, BASE), (-1.5, 20), (-6.6, 150)], 's', 40.7, 46.6, ty.TURF)
    G, n = Frame.along(yard, corner, end)
    G.prism([(.4, BASE), (6.5, BASE), (6.5, 20), (.4, 150)], 's', 0, n, ty.TURF)
    pilasters(Y, '-s', 39.6, (1, 6, 11, 16), BANK, 34, CAST)
    Y.crate(4, .5, BANK, 2.4)
    Y.crate(27, .5, BANK, 2.3, True)
    Y.container(30.4, 1, 37.4, 4, BANK, 84, 'grey')
    Y.crate(22, 13, BANK, 2.4)
    for s, t in ((6.8, 1), (7.8, 1.2), (25.8, 1)):
        barrel(yard, *Y.at(s, t), BANK)
    for s in (12, 31):
        x, y, _ = Y.xyz(s, 0, 0)
        X, Y_, _ = Y.xyz(s, 2, 0)
        tube(yard, IRON, [(x, y, 46), (x+(X-x)*.3, y+(Y_-y)*.3, 62), (x+(X-x)*.7, y+(Y_-y)*.7, 68), (X, Y_, 66)], 3)
        lantern(yard, *Y.at(s, 2), 66, 460, MOON if s > 20 else WARM, 12)
    # The canal's far end: the sewer it runs into, in a wall from bank to bank.
    C, long = Frame.along(yard, (237.6, 1209.6), (263.4, 1191.4))
    C.box(-.6, -1.6, long+4, 0, BASE, 40, STONE)
    C.box(-.6, -1.8, long+4, .3, 40, 50, CONCRETE)
    C.box(-.6, -1.6, long+4, .4, 50, 260, CLIP)
    # A row of grain silos behind it, with a gallery over their tops and the lift they are filled by.
    for i, s in enumerate((11.4, 17.2, 23)):
        cylinder(yard, SILO, *C.at(s, -5), BASE, 318, 78, wrap=4)
        turned(yard, ROOF, [(0, 82), (24, 40), (40, 12)], C.xyz(s, -5, 318), wrap=4)
        turned(yard, STEEL, [(0, 80), (6, 80), (12, 80)], C.xyz(s, -5, 200), wrap=4)
    C.box(9.2, -5.9, 26.4, -4.1, 360, 408, CLAD)
    C.gable(8.9, -6.1, 26.4, -3.9, 408, 26, 's', ROOF, CLAD)
    C.box(26.2, -6.8, 29.6, -3.4, BASE, 452, CLAD)
    C.gable(26, -7, 29.8, -3.2, 452, 34, 't', ROOF, CLAD)
    for s in (10.6, 15.8, 21):
        C.panes('+t', -4.1, s, s+1.8, 374, 24, s == 15.8)
    C.panes('+t', -3.4, 27.2, 28.6, 390, 40, True)
    # The corner behind the palings is shut.
    Z, far = Frame.along(yard, (258.5, 1186.4), C.at(long-6.1, -.5))
    Z.box(0, -.4, far, .5, BASE, 40, STONE)
    Z.box(-.1, -.5, far, .6, 40, 50.5, CONCRETE)
    Z.box(-.1, -.5, far, .7, 50, 260, CLIP)
    # From there to the yard's end wall.
    Q, far = Frame.along(yard, (237.3, 1209.2), (249.2, 1226))
    Q.box(-.2, -.3, far, 1, BASE, 40, CAST)
    Q.box(-.3, -.45, far+.2, 1.1, 40, 49.6, CONCRETE)
    Q.box(-.3, -.55, far+.2, 1.1, 49, 260, CLIP)
    pilasters(Q, '-t', -.3, (6.6, 12.4, 18.6), BANK, 34, CAST)
    # Round the corner a tower of boards on braced stilts, with an open chute over the wall down into the yard and a
    # low shed against its foot, as on the stock map radar (no closed conveyor).
    tower(yard, Q, 11, 2.2, 17, 8.2)
    Q.box(4.6, 2, 10.9, 6.4, BASE, 96, RUBBLE)
    Q.prism([(1.6, 88), (6.8, 150), (6.8, 157), (1.6, 95)], 's', 4.2, 10.9, ROOF)
    Q.prism([(2.3, 96), (6.4, 96), (6.4, 145)], 's', 4.6, 10.9, UPRIGHT)
    for a in (5.6, 8.4):
        Q.panes('-t', 2, a, a+1.5, 50, 32, a > 6)
    chute(yard, Q, 14, 2.2, 236, -6, BANK+34)
    # What came down it, and the corner beside it.
    heap(yard, *Q.at(14, -7.3), 1.7, 34, BALLAST, 2)
    timber(yard, Y, 36.6, 8.4, 39.3, 11.6, BANK, 4)
    cable(yard, *Y.at(37.9, 13.4), BANK, 30, 20)
    Y.crate(36.9, 15, BANK, 2.2, True)
    for q, t in ((35.9, 16.2), (35.2, 17), (36.2, 17.6)):
        barrel(yard, *Y.at(q, t), BANK, texture='props/barrel_m02' if t == 17 else 'props/barrel_m01')
    # And the nook behind the warehouse: a lean-to with racking, stores and a lamp. `long` stays the end wall's: named
    # so here too, it moved the sewer off the canal's middle.
    W, _ = Frame.along(yard, S.at(20.5, .12), (208.4, 1210.5))
    for s in (.5, 3.7, 6.9):
        W.box(s, 2.5, s+.3, 2.8, BANK-8, BANK+112, OAK)
    W.box(.4, 2.46, 7.3, 2.84, BANK+112, BANK+119, OAK)
    W.prism([(0, BANK+146), (3.2, BANK+114), (3.2, BANK+121), (0, BANK+153)], 's', .2, 7.5, ROOF)
    W.prism([(0, BANK+146), (3.3, BANK+114), (3.3, 640), (0, 640)], 's', .1, 7.6, CLIP)
    shelf(yard, W, .7, .2, 4.3, 1.3, BANK, 3, 34, full=True)
    W.crate(4.7, .2, BANK, 1.9, True)
    W.crate(4.9, .4, BANK+57, 1.2)
    barrel(yard, *W.at(7.5, .8), BANK)
    barrel(yard, *W.at(8.5, .7), BANK, texture='props/barrel_m02')
    timber(yard, W, 9.3, .2, 12, 1.7, BANK, 3)
    lantern(yard, *W.at(3.4, 1.9), BANK+128, 260, WARM, 14)
    cylinder(yard, CAST, 256, 1216.6, BASE, 520, 30, cap=IRON, wrap=1, r1=19)
    for z, w in ((300, 26), (500, 22)):
        turned(yard, STEEL, [(0, w), (5, w), (10, w)], (*P(256, 1216.6), z), wrap=2)
    culvert(yard, C, long/2, -200, -140, 230)
    for s in (3, long-3):
        outlet(yard, C, s, 0, -60, 15)
    pilasters(C, '+t', 0, (long-1.5, ), BED-14, 30, STONE)
    for u, v, z, p in ((178, 1108, 30, 700), (192, 1126, 30, 620), (214, 1150, 30, 680), (232, 1166, 30, 720), (246, 1190, 30, 680),
                       (208, 1160, 40, 460), (198, 1115, -30, 420), (224, 1143, -30, 420), (241, 1161, -30, 420), (222, 1176, -30, 360),
                       (228, 1216, 20, 420)):
        yard.lamp(u, v, z, p, MOON)
    yard.tree(179.1, 1102.5, 300, -128)
    yard.tree(208.2, 1154.6, 300, -118)
    yard.tree(246.6, 1150, 320, BANK)
    yard.tree(76, 1089, 300, round(canal.height(76, 1089)))


def wreck(yard):
    """What the train leaves is solid. Nobody gets here before it lies still, so it stands from the
    start. The hulls follow each body's round or square section, a little inside it."""
    for car in run.TRAIN:
        at, angles = car.pose(run.END/1000)
        m = run.axes(*angles)
        half, top = -car.corners[:, 1].min()-2, car.corners[:, 2].max()-2
        front, back = car.front-6, car.back+6
        def hull_(x0, x1, ring):
            world = lambda x, y, z: tuple(float(q) for q in np_dot((x, y, z), m, at))
            a, b = [world(x0, *p) for p in ring], [world(x1, *p) for p in ring]
            middle = tuple(sum(q[i] for q in a+b)/len(a+b) for i in range(3))
            k = len(ring)
            planes = [(a[0], a[k//3], a[2*k//3], CLIP), (b[0], b[k//3], b[2*k//3], CLIP)]
            planes += [(a[i], a[(i+1) % k], b[i], CLIP) for i in range(k)]
            yard.brushes.append(Brush(planes, middle, detail=True))
        if car.model == 'loco':
            # The model's own outline: a low, narrow flat behind, the cab, the bonnet before it.
            hull_(-225, 8, [(-48, -8), (46, -8), (46, 72), (-48, 72)])
            hull_(8, 150, [(-52, -14), (52, -14), (52, 142), (-52, 142)])
            hull_(150, 285, [(-54, -14), (54, -14), (54, 108), (-54, 108)])
        else:
            r = half
            ring = [(r*cos(pi*k/6), top-r+r*sin(pi*k/6)) for k in range(7)]
            hull_(back, front, [(-r, 20), (r, 20), *ring] if car.model == 'van' else
                  [(r*cos(tau*k/10), top-r+r*sin(tau*k/10)) for k in range(10)])
            hull_(back, front, [(-r*.8, -16), (r*.8, -16), (r*.8, 30), (-r*.8, 30)])


def np_dot(p, m, at):
    return [sum(p[i]*m[i][j] for i in range(3))+at[j] for j in range(3)]


# ---- the objective -------------------------------------------------------
# The Axis at the back of their warehouse, looking down it; the Allies west of the wreck; with the post, in the
# passage before it. The set faces south-east; one works on it from every side.
FACE = 45


def objective(yard):
    """A lattice mast on a round steel drum, with its set, dishes and power (the first was a pile of boxes)."""
    C = Frame(yard, *CRATE, FACE)
    # As high as a crouching player's head, straight down to the ground: no plinth to step on, no rim to get caught
    # under.
    top = PAD+42
    u, v = CRATE
    x, y = P(u, v)
    cylinder(yard, SHEET, u, v, PAD, top, 78, cap=PLATE, wrap=4)
    turned(yard, 'ty_switch/stripes', [(0, 78.6), (5, 78.6), (10, 78.6)], (x, y, top-12), wrap=8, tall=32)
    for k in range(8):
        a = tau*k/8+.2
        turned(yard, IRON, [(0, 3), (1.5, 3), (2, .01)], (x+70*cos(a), y+70*sin(a), top), wrap=1)
    world, yard.brushes = yard.brushes, []
    parts = yard.brushes
    # Three legs that lean together, tied by rings and braces.
    high, bays = 264, 3
    leg = lambda k, f: (x+(34-26*f)*cos(tau*k/3+radians(C.yaw)+pi), y+(34-26*f)*sin(tau*k/3+radians(C.yaw)+pi), top+high*f)
    for k in range(3):
        tube(yard, STEEL, [leg(k, 0), leg(k, 1)], 2.6)
        turned(yard, IRON, [(0, 7), (3, 7), (6, 3)], leg(k, 0), wrap=1)
        for i in range(bays):
            f, g = (i+1)/bays, i/bays
            tube(yard, STEEL, [leg(k, f), leg(k+1, f)], 1.3)
            tube(yard, STEEL, [leg(k+i % 2, g), leg(k+1-i % 2, f)], 1.1)
    # The pole above them, whips, and the red lamp.
    tube(yard, IRON, [(x, y, top+high*.8), (x, y, top+330)], 2.2)
    turned(yard, IRON, [(0, 9), (3, 9), (6, 4)], (x, y, top+high-2), wrap=1)
    turned(yard, 'ty_switch/amber', [(0, 5), (6, 5), (11, .01)], (x, y, top+330), wrap=1)
    for z, w in ((top+286, 1.3), (top+304, 1), (top+318, .7)):
        tube(yard, STEEL, [C.xyz(0, -w, z), C.xyz(0, w, z)], 1)
    # A big dish toward the set's front and a small one to the side.
    ahead = tuple(p-q for p, q in zip(C.xyz(1, 0, 0), C.xyz(0, 0, 0)))
    side = tuple(p-q for p, q in zip(C.xyz(0, 1, 0), C.xyz(0, 0, 0)))
    for (at, way, r, tilt) in ((C.xyz(.75, 0, top+178), ahead, 46, 9), (C.xyz(0, .6, top+226), side, 24, 5)):
        axis = (way[0], way[1], tilt)
        turned(yard, STEEL, [(r*.42, r), (r*.12, r*.62), (0, .01)], at, axis, wrap=4)
        bowl = parts[-1]           # and its back, which a curve does not have
        parts.append(Patch('ty_switch/box_roof', bowl.rows, tuple(p+q/30*r for p, q in zip(at, axis))))
        tube(yard, IRON, [at, tuple(p+q/30*r*.62 for p, q in zip(at, axis))], 1.2)
        turned(yard, IRON, [(0, 4), (5, 4), (8, 1)], tuple(p+q/30*r*.55 for p, q in zip(at, axis)), axis, wrap=1)
    # The set: a cabinet with a sloping front, a hood over it and two lamps.
    C.prism([(1.05, top), (2.15, top), (2.15, top+20), (1.75, top+62), (1.05, top+62)], 't', -1.5, 1.5, SHEET)
    C.box(1.62, -1.35, 1.8, 1.35, top+14, top+56, SHEET, faces={'+s': ('ty_switch/radio', (512, 256))})
    C.prism([(1, top+62), (2.3, top+66), (2.3, top+69), (1, top+66)], 't', -1.6, 1.6, IRON)
    for t in (-1.2, 1.2):
        turned(yard, 'ty_switch/amber', [(0, 3), (4, 3), (7, .01)], C.xyz(1.3, t, top+67), wrap=1)
    # Its power: two bottles, a drum, and cables down to them.
    for s, t in ((-1.3, -1.35), (-1.75, -.6)):
        cylinder(yard, RUST, *C.at(s, t), top, top+42, 8, wrap=1)
        dome(yard, RUST, *C.at(s, t), top+42, 8, 7)
    cylinder(yard, 'metal_misc/metal_m04g2', *C.at(-1.3, 1), top, top+34, 17, cap=IRON, wrap=2)
    for a, b in (((-1.3, 1, top+34), (-.2, .3, top+90)), ((-1.3, -1.35, top+48), (-.3, -.2, top+120))):
        p, q = C.xyz(*a), C.xyz(*b)
        tube(yard, IRON, [p, tuple((m+n)/2-(10 if k == 2 else 0) for k, (m, n) in enumerate(zip(p, q))), q], 1.3)
    parts.append(column([(x+36*cos(k*tau/8), y+36*sin(k*tau/8)) for k in range(8)], top, top+150, CLIP, CLIP, CLIP, detail=True))
    beacon, yard.brushes = yard.brushes, world
    # A prone player reaches 40 units above the ground. Keep the rim just
    # above that, within reach of a crouched player and anyone on the drum.
    rim = [(x+82*cos(k*tau/24), y+82*sin(k*tau/24)) for k in range(24)]
    triggers = [column(rim, PAD+41, top+20, *['common/trigger']*3, detail=True)]
    # A standing player on the ground reaches 72 units. A prone player
    # on the low cover reaches 76. Only extend the zone over the two props.
    D = Frame(yard, 138.5, 1145.2)
    for footprint in (CHEST, TIES):
        corners = [P(*p) for p in D.rect(*footprint)][::-1]
        triggers.append(column(corners, PAD+73, PAD+COVER_HEIGHT+46, *['common/trigger']*3, detail=True))
    yard.entities += [
        Entity('func_constructible', dict(scriptname='beacon', targetname='beacon', spawnflags='8'), beacon),
        Entity('trigger_objective_info', dict(scriptname='beacon_zone', targetname='beacon_zone', target='beacon',
               track='the Radio Beacon', shortname='Radio Beacon', spawnflags='2'), triggers),
        Entity('target_script_trigger', dict(scriptname='last_stage', targetname='last_stage', origin=origin(0, 80, 700))),
        ]
    S = Frame(yard, 207.7, 1185.6, 58.7)
    # Starts: 32 places each. The Axis' between the crates and the shelves, four a row.
    middle = P(*S.at(11.9, 8.1))
    yard.entities += logic.start_block('axis', 'axis_last', middle, 180+S.yaw, 121, 4, 8, 66, 66, lambda x, y: BANK+33)
    yard.entities.append(logic.start_marker('Warehouse', (*middle, BANK+40), 'axis_south', 'axis'))

    def ground(x, y):
        u, v = 320+x/30, 1020-y/30
        return max(canal.height(u+a, v+b) for a in (-.6, 0, .6) for b in (-.6, 0, .6))+32
    # The Allies' reaches back to the west: the train's wreck comes down south-east of it.
    yard.entities += logic.start_block('allies', 'allies_last', ty.ALLIED_STARTS[2], 0, 0, 4, 8, 78, 64, ground)
    yard.entities.append(logic.start_marker(ty.ALLIED_NAMES[0], ty.ALLIED_STARTS[0], 'allies_south', 'allies', True))


def command_post(yard):
    """A neutral command post in the Dark Shops' side room, wired as on Gold Rush. While the Allies hold it
    they may also start beside it."""
    C, _ = Frame.along(yard, (190.5, 1082), (199.5, 1091))
    s, t = 6, 4.76          # its back to the wall
    x, y, _ = C.xyz(s, t, 0)
    x, y = round(x), round(y)
    yaw = round(C.yaw) % 360
    box = lambda r, z0, z1, tex: column([P(*p) for p in C.rect(s-r, t-.6, s+r, t+.6)][::-1], z0, z1, tex, tex, tex, detail=True)
    zone = column([P(*p) for p in C.rect(s-2.2, t-3.4, s+2.2, t+.6)][::-1], BANK, BANK+90, *['common/trigger']*3, detail=True)
    yard.entities.append(Entity('trigger_objective_info', dict(
        targetname='neutral_compost_toi', scriptname='neutral_compost_toi', target='neutral_compost_built', track='the Command Post',
        shortname='Command Post', objflags='96', spawnflags='64', score='5'), [zone]))
    for side, flags in (('allied', 8), ('axis', 4)):
        yard.entities.append(Entity('func_constructible', dict(targetname='neutral_compost_built', scriptname=f'{side}_compost_built',
                                                               spawnflags=str(flags)), [box(1.45, BANK, BANK+62, CLIP)]))
    yard.brushes.append(box(1.4, BANK, BANK+58, CLIP))
    for name, model in (('allied_compost_built_model', 'compostalliedopened'), ('axis_compost_built_model', 'compostaxisopened'),
                        ('neutral_compost_closed_model', 'compostneutralclosed')):
        path = 'models/mapobjects/radios_sd/'+model
        yard.entities.append(Entity('misc_gamemodel', dict(model=path+'.md3', skin=path+'.skin', targetname=name, scriptname=name,
                                                           modelscale='1.5', angle=str(yaw), origin=origin(x, y, BANK))))
    # In the straight of the passage, clear of both its ends.
    middle = (-4628, -1672)
    yard.entities += logic.start_block('allies', 'allies_forward', middle, 0, 322, 4, 8, 48, 64, lambda x, y: BANK+32)
    yard.entities.append(logic.start_marker('Command Post', (*middle, BANK+40), 'allies_post', 'allies'))


def marks(yard):
    """The beacon's sign on the command map for the Axis, who have nothing to build there. The Allies see the engine's own.
    Where a server forces every stage they need one too: the engine forgets a construction's sign when its zone is
    switched off, and does not make it again."""
    for name, (u, v), image, flags, long, short in (
            ('beacon_mark', CRATE, 'const', 17, 'the Radio Beacon', 'Radio Beacon'),
            ('beacon_mark_allies', CRATE, 'const', 18, 'the Radio Beacon', 'Radio Beacon')):
        x, y = map(round, P(u, v))
        pics = dict(customaxisimage=logic.DEFEND_ICONS['beacon'],
                    customalliesimage=f'gfx/limbo/cm_{image}allied')
        # Its zone hangs in the sky: nobody touches it.
        zone = column([(x-8, y-8), (x+8, y-8), (x+8, y+8), (x-8, y+8)], 700, 716, *['common/trigger']*3, detail=True)
        yard.entities += [
            Entity('misc_commandmap_marker', dict(targetname=name, scriptname=name, origin=origin(x, y, BANK+60))),
            Entity('trigger_objective_info', dict(targetname=name+'_toi', target=name, track=long, shortname=short, spawnflags=str(flags), **pics), [zone])]


# ---- what fills the corners nobody fights in ------------------------------
def timber(yard, F, a, b, c, d, z, n=4):
    """A stack of old sleepers, crosswise in turn, and a clip as smooth as a crate."""
    for i in range(n):
        across = i % 2
        k = max(2, round((c-a if across else d-b)/.75))
        for j in range(k):
            p = (c-a if across else d-b)/k
            r = (a+p*j+.04, b, a+p*(j+1)-.1, d) if across else (a, b+p*j+.04, c, b+p*(j+1)-.1)
            F.box(*r, z+i*9, z+i*9+8, ty.TRACK_WOOD if (i+j) % 3 else WOOD)          # wood: the steel beams' picture looked like stone
    F.box(a, b, c, d, z-6, z+n*9-1, CLIP)


def heap(yard, u, v, r, h, texture, seed=0):
    """A heap of coal, ballast or earth."""
    n = 9
    z = round(canal.height(u, v)) if v > 1062 else 178
    rim = [(u+r*(.85+.2*sin(i*2.4+seed))*cos(i*tau/n), v+r*(.85+.2*sin(i*2.4+seed))*sin(i*tau/n)) for i in range(n)]
    low = [z-14]*n
    x, y = P(u, v)
    for (p, a), (q, b) in zip(zip(rim, low), zip(rim[1:]+rim[:1], low[1:]+low[:1])):
        yard.brushes.append(column([(x, y), P(*p), P(*q)], z-60, ((x, y, z+h), (*P(*p), a), (*P(*q), b)), texture, texture, detail=True))


def conduit(yard, F, a, c, t, z, r=16, rows=2):
    """Concrete pipes in a pyramid, along s."""
    for i in range(rows):
        for j in range(rows-i):
            q = t+(j+i/2)*2.12*r/30
            ends = [F.xyz(x, q, z+r+i*r*1.74) for x in (a, c)]
            tube(yard, CONCRETE, ends, r, wrap=2)
            # A rim and a dark mouth: open, one looked through the far side, which has no back.
            for at, way in zip(ends, (-1, 1)):
                axis = tuple(way*(p-o) for o, p in zip(*ends))
                turned(yard, CONCRETE, [(0, r), (0, r*.88), (0, r*.76)], at, axis, wrap=2)
                turned(yard, 'ty_switch/culvert', [(0, r*.76), (0, r*.38), (0, .01)], at, axis, wrap=1)
    w, h = (2*rows-1)*r/30, z+2*r+(rows-1)*r*1.74
    F.prism([(t-r/30, z-6), (t+w, z-6), (t+w, z+r), (t+(rows-1)*r/30+.3, h), (t+(rows-1)*r/30-.3, h), (t-r/30, z+r)], 's', a, c, CAULK)


def cable(yard, u, v, z, r, yaw):
    """A wooden drum of cable on its side, r units high to the axle."""
    x, y = P(u, v)
    a = (cos(radians(yaw)), sin(radians(yaw)), 0)
    for k in (-r*.62, r*.62):
        q = (x+a[0]*k, y+a[1]*k, z+r)
        for way in (1, -1):
            turned(yard, WOOD, [(0, r), (0, r/2), (0, .01)], tuple(p+w*2*way for p, w in zip(q, a)), tuple(way*w for w in a), wrap=1)
        turned(yard, BEAM, [(-2, r), (0, r), (2, r)], q, a, wrap=2)
    turned(yard, IRON, [(-r*.62, r*.64), (0, r*.64), (r*.62, r*.64)], (x, y, z+r), a, wrap=5)
    c, s, w = a[0], a[1], r*.72
    yard.brushes.append(column([(x+p*c*w-q*s*r*.86, y+p*s*w+q*c*r*.86) for p, q in ((-1, -1), (1, -1), (1, 1), (-1, 1))], z-4, z+r*1.9,
                               CAULK, CAULK, CAULK, detail=True))


def decor(yard):
    F = Frame(yard, 0, 0, 0)
    g = lambda *q: round(min(canal.height(u, v) for u, v in q))-2
    # The field behind the bend: a platelayers' hut, sleepers, rails, ballast.
    F.box(72, -1050.4, 77, -1045.2, 178, 286, RED)
    F.gable(71.9, -1050.6, 77.2, -1045, 286, 44, 's', ROOF, RED)
    F.picture_on('+s', 77, -1049.6, -1047.7, 178, 266, 'ty_switch/shutter', (512, 512))
    F.panes('+s', 77, -1047.1, -1045.7, 218, 40, True)
    F.chimney(73, -1046.6, 300, 372, 1)
    timber(yard, F, 73, -1056.6, 77.6, -1053.6, 178, 4)
    timber(yard, F, 78.4, -1056.2, 81, -1054, 178, 2)
    heap(yard, 74.6, 1034.6, 2.4, 40, BALLAST, 1)
    barrel(yard, 78, 1046.2, 178)
    barrel(yard, 78.2, 1049.8, 178, texture='props/barrel_m02')
    G = Frame(yard, 77.4, 1006.2, -38)
    timber(yard, G, -2.4, -1.4, 2.4, 1.4, 178, 3)
    for i in range(4):
        G.box(-4, 2.2+i*.34, 4.4, 2.36+i*.34, 178, 187, ty.TRACK_STEEL)
    G.crate(3, -1, 178, 1.9)
    barrel(yard, *G.at(-3.3, .2), 178)
    barrel(yard, 75.4, 1012.4, 178, texture='props/barrel_m02')
    for u, v, s in ((73.6, 1041.6, .9), (81.2, 1003.4, .8), (74, 1014.6, .7)):
        yard.entities.append(Entity('misc_model', dict(model='models/mapobjects/plants_sd/catailfoliage.md3', angle=str(round(u*41) % 360), modelscale=str(s),
                                                       origin=origin(*(round(q) for q in xy(u, v)), 175))))
    # What stood along the wall behind the fence, where nobody sees it, stands before the fence now: a lean-to with a
    # bench, sleepers, rails on trestles, drums of cable, pipes, a platelayers' trolley, a container.
    for u in (107, 111.8, 116.6):
        F.box(u, -1003.9, u+.3, -1003.6, 178, 262, STEEL)
    F.prism([(-1004.3, 258), (-1000.2, 282), (-1000.2, 288), (-1004.3, 264)], 's', 106.6, 117.3, ROOF)
    F.box(107.2, -1003.84, 116.8, -1003.7, 250, 258, STEEL)
    F.box(108, -1001.9, 114, -1000.4, 214, 219, WOOD)
    for u in (108.2, 110.9, 113.6):
        F.box(u, -1001.8, u+.2, -1000.5, 178, 214, BEAM)
    F.crate(114.6, -1002.2, 178, 1.7)
    F.crate(108.6, -1001.8, 219, .9)
    for u, tex in ((111.3, 'm01'), (112.4, 'm02')):
        barrel(yard, u, 1003, 178, texture='props/barrel_'+tex)
    lantern(yard, 112, 1002, 266, 300, WARM, 12)
    timber(yard, F, 99.6, -1003.6, 104.6, -1001, 178, 4)
    for u in (90.6, 96.4):
        F.box(u, -1003.4, u+.4, -1000.8, 178, 196, WOOD)
    for i in range(5):
        F.box(88.8, -1003.2+i*.46, 98.6, -1003+i*.46, 196, 205, ty.TRACK_STEEL)
    cable(yard, 119.6, 1002.4, 178, 34, 20)
    cable(yard, 121.8, 1004, 178, 26, 65)
    F.container(124, -1003.8, 131, -1000.8, 178, 84, 'green')
    # The trolley, on its own bit of ground by the pipes.
    F.box(133.4, -1003.6, 137.2, -1001.4, 196, 202, WOOD)
    for u in (134.1, 136.5):
        for v in (1001.6, 1003.4):
            turned(yard, IRON, [(-3, 11), (0, 11), (3, 11)], (*P(u, v), 189), (0, 1, 0), wrap=1)
            turned(yard, IRON, [(3, 11), (3, 5), (3, .01)], (*P(u, v), 189), (0, 1, 0), wrap=1)
            turned(yard, IRON, [(3, 11), (3, 5), (3, .01)], (*P(u, v), 189), (0, -1, 0), wrap=1)
    F.box(133.4, -1003.6, 137.2, -1001.4, 178, 202, CLIP)
    F.crate(134.6, -1003.2, 202, 1.3, True)
    # Along the low field's retaining wall by the first start: pipes on brackets, a valve chest, a drain and stores,
    # on the ground as it lies. They come out of the ground and go back into it (one ended in the air, open).
    for z, r, i in ((112, 7, 0), (96, 4, 1)):
        a, b = 296.6+i*.7, 323.4-i*.7
        low = [ground_height(q, 1029.75) for q in (a, b)]
        tube(yard, RUST if r > 5 else IRON, bent([(*P(a, 1029.75), low[0]-8), (*P(a, 1029.75), z), (*P(b, 1029.75), z), (*P(b, 1029.75), low[1]-8)], 2.4*r), r)
        for q, zz in zip((a, b), low):
            turned(yard, STEEL, straight([(-3, r+4), (5, r+4), (5, r)]), (*P(q, 1029.75), zz), wrap=1)
    for u in (296.2, 322.5):
        F.box(u, -1030, u+1.3, -1029.2, -70, 86, CLIP)
    for u in range(298, 324, 5):
        F.box(u, -1029.95, u+.25, -1029.2, 88, 122, STEEL)
    F.box(296, -1030, 324, -1029.2, 86, 122, CLIP)
    # The lowest ground under it: on the slope one drum stood in the air.
    e = lambda u, v, r=.6: floor(min(ground_height(u+a, v+b) for a in (-r, 0, r) for b in (-r, 0, r)))-2
    yard.panel(305.4, 1029.2, 307, 1029.4, 66, 84, '-y', 'swf/fuse_box', (256, 256))
    F.crate(299, -1032.2, e(300, 1031), 2.2)
    F.crate(301.6, -1032, e(302.4, 1031), 1.8, True)
    cable(yard, 309.6, 1031.4, e(309.6, 1031.4), 30, 15)
    conduit(yard, F, 313, 318.4, -1032.6, e(315.5, 1031.4), 14)
    for u, v, tex in ((304.4, 1030.8, 'm01'), (320.4, 1030.9, 'm02'), (321.6, 1031.3, 'm01')):
        barrel(yard, u, v, e(u, v), texture='props/barrel_'+tex)
    # A gangers' hut with its stove, coal and tools where the wall was, and a water crane by the track.
    F.box(121, -1050.6, 128, -1044.6, 178, 284, RED)
    F.gable(120.8, -1050.8, 128.2, -1044.4, 284, 52, 's', ROOF, RED)
    F.picture_on('+t', -1044.6, 122, 123.9, 178, 266, 'ty_switch/door', (256, 512))
    F.panes('+t', -1044.6, 124.8, 127, 214, 44, True)
    F.panes('+s', 128, -1048.8, -1046.4, 214, 44, True)
    F.panes('-s', 121, -1048.8, -1046.4, 214, 44)
    F.box(126, -1050, 127, -1048.6, 300, 384, RED)
    F.box(125.85, -1050.15, 127.15, -1048.45, 376, 388, CONCRETE)
    cylinder(yard, IRON, 126.5, 1049.3, 388, 420, 9, cap='ty_switch/culvert')          # one pot, shut on top
    # The hut may be climbed; the wall behind it is closed along its edge instead. A boost off the stove's pot reaches
    # 541, off the ridge 457.
    for a, c, z in ((119, 140, 570), (140, 171, 480)):
        block(yard, [(a, 1054), (c, 1054), (c, 1054.4), (a, 1054.4)], 433, z, CLIP)
    # Across the long flat roof north of the yard, in case somebody gets up there after all.
    block(yard, [(164.4, 960), (164.8, 960), (164.8, 970), (164.4, 970)], 433, 560, CLIP)
    F.box(121.7, -1044.6, 124.2, -1043.5, 178, 184, CONCRETE)
    yard.lamp(125, 1043, 250, 240, WARM)
    heap(yard, 130, 1049, 1.9, 34, 'ty_switch/culvert', 4)
    timber(yard, F, 114.4, -1049.4, 118.8, -1046.8, 178, 4)
    F.crate(129.2, -1046.6, 178, 1.8, True)
    barrel(yard, 120.2, 1045.4, 178)
    # The corner by the sewer.
    z = g((64.4, 1119), (67, 1117))
    F.crate(64.3, -1119.3, z, 2.4)
    F.crate(66.9, -1119.2, z, 2, True)
    F.crate(64.6, -1119.1, z+72, 1.6)
    barrel(yard, 69.8, 1118.7, z)
    barrel(yard, 70.9, 1118.6, z, texture='props/barrel_m02')
    barrel(yard, 68.8, 1115.4, z, 30)
    conduit(yard, F, 72.4, 79, -1119.1, g((73, 1118.6), (78, 1118.6)))
    # The blind end of the White Building's alley: a goods container, pipes, coal, timber.
    H = Frame(yard, 91, 1140, 84)
    H.container(-3.4, -1.3, 3.4, 1.7, g((91, 1137), (91, 1143)), 84, 'grey')
    H.crate(-2.6, -.6, g((91, 1137), (91, 1143))+84, 1.8)
    conduit(yard, F, 93.4, 97.6, -1145.1, g((94, 1144.5), (97, 1144.5)))
    timber(yard, F, 89.2, -1136.2, 92.6, -1134.4, g((90, 1135), (92, 1135)), 5)
    barrel(yard, 94.2, 1141.4, g((94.2, 1141.4)))
    barrel(yard, 95.4, 1141.8, g((95.4, 1141.8)), texture='props/barrel_m02')


def viaduct(yard):
    """The freight line runs on over the whole map and out of it, on a brick pier and two steel trestles, with wagons
    standing on it (it ended in a roof)."""
    B, Z = yard.box, ty.VIADUCT
    F = Frame(yard, 0, 0, 0)
    L = ty.LINE
    B(L-4.4, 1071, L+4.4, 1076, HOUSE, Z-28, BRICK)
    B(L-4.8, 1070.6, L+4.8, 1076.4, Z-28, Z-16, CONCRETE)
    def trestle(u, v, foot, ties):
        """Four thin legs under the deck, tied and braced."""
        for a in (u, u+2.8):
            for b in (v, v+4.2):
                B(a, b, a+.5, b+.5, foot, Z-16, STEEL)
                B(a-.2, b-.2, a+.7, b+.7, foot, foot+8, IRON)
        for z in ties:
            for b in (v+.1, v+4.3):
                B(u+.05, b, u+3.25, b+.3, z, z+9, STEEL)
            for a in (u+.1, u+2.9):
                B(a, v+.05, a+.3, v+4.65, z, z+9, STEEL)
        for i, (z, y) in enumerate(zip(ties, ties[1:])):
            a, b = (u+.3, u+2.7) if i % 2 else (u+2.7, u+.3)
            for t in (-v-.35, -v-4.55):
                F.prism([(a, z), (a+.35, z), (b+.35, y), (b, y)], 't', t, t+.2, IRON)
        B(L-5.5, v-.2, L+5.5, v+4.8, Z-28, Z-16, STEEL)
    # On the middle lock wall, tied above head height.
    trestle(146.8, 1099.2, 42, [200+121*k for k in range(5)])
    # No pier through the warehouse and no store at its end: it runs on into the night, carried by a second trestle
    # that stands on the long house.
    trestle(146.8, 1165.2, 344, [420+66*k for k in range(4)])
    # Its far end lies on a pier, like the one in the north; the sky line runs round it.
    B(L-6.8, 1187, L+6.8, 1192.9, BASE, Z, CAST)
    B(L-7.1, 1186.6, L+7.1, 1192.9, Z-34, Z-18, CONCRETE)
    # Track one can see, and one whole train: wagons stood about without a locomotive.
    for x in (L-1.52, L+1.52):
        B(x-.14, 931, x+.14, 1192.9, Z+24, Z+31, ty.TRACK_STEEL)
    for v in range(932, 1192, 2):
        B(L-2.4, v, L+2.4, v+.7, Z+24, Z+27, ty.TRACK_WOOD)
    cars = {car.model: car for car in run.TRAIN}
    v = 1030
    for i, model in enumerate(('loco', 'van', 'tank', 'van', 'van', 'tank', 'van')):
        at, _ = cars[model].pose(0)
        yard.entities.append(Entity('misc_gamemodel', dict(model=f'models/trainyard/{model}.md3', angle='90',
                                                           origin=origin(*P(L, v), round(at[2]-187+Z+31)))))
        v += (470 if i == 0 else 460)/30          # coupled up as the runaway is


def build(yard):
    hull(yard)
    wreck(yard)
    for part in (ground, backdrop, edge, locks, white, wreck_ramp, alley, warehouse, pad, greengrid, shops, courtyard, bridge, boats, spawn,
                 objective, command_post, marks, decor, viaduct):
        part(yard)


# ---- the script ---------------------------------------------------------
# By team: 0 the Axis, 1 the Allies.
BUILD_POST = 'axis_hq_compost_construct', 'allies_hq_compost_construct'
# The global accum that says who holds the post: 0 nobody, 1 the Allies, 2 the Axis.
POST = 5


def post_script():
    """Either team may build it from the first minute, unless the last stage is off."""
    blocks = [logic._block('neutral_compost_toi', [('spawn', ['wait 1000', 'setstate allies_post invisible'])]),
              logic._block('neutral_compost_closed_model', [('spawn', [])])]
    for side, team, other in (('allied', 1, 'Axis'), ('axis', 0, 'Allied')):
        name, model = f'{side}_compost_built', f'{side}_compost_built_model'
        charge = lambda k: [f'setchargetimefactor {team} {c} {k}' for c in ('soldier', 'lieutenant', 'medic', 'engineer', 'covertops')]
        up, down = [f'setstate {model} default', 'setstate neutral_compost_closed_model invisible'], [
            f'setstate {model} invisible', 'setstate neutral_compost_closed_model default']
        label = 'Allied' if team else 'Axis'
        # Headquarters' words as on the stock maps: who lost the post hears so, the others are told to build theirs.
        said = {True: logic.voices('allies_hq_compost_constructed', 'axis_hq_compost_constructed_allies'),
                False: logic.voices('allies_hq_compost_constructed_axis', 'axis_hq_compost_constructed')}[bool(team)]
        lost = {True: logic.voices('allies_hq_compost_damaged', 'axis_hq_compost_construct'),
                False: logic.voices('allies_hq_compost_construct', 'axis_hq_compost_damaged')}[bool(team)]
        # Alerting a start turns it on, and alerting it again turns it off.
        extra = [['alertentity allies_forward', 'setstate allies_post default', 'setautospawn "Command Post" 1'],
                 ['alertentity allies_forward', 'setstate allies_post invisible', 'trigger allies_south auto']] if team else [[], []]
        note = ' The Allies can start in the courtyard!' if team else ''
        blocks += [
            logic._block(name, [('spawn', ['wait 400', *charge(1), f'sethqstatus {team} 0', 'constructible_class 2']),
                                ('buildstart final', [f'setstate {model} underconstruction', 'setstate neutral_compost_closed_model invisible']),
                                ('built final', [f'globalaccum {POST} set {1 if team else 2}', *up, *charge(.75), f'sethqstatus {team} 1', *extra[0],
                                                 f'wm_announce "{label} Command Post constructed. Charge speed increased!{note}"', *said,
                                                 logic.remind('remove', team, BUILD_POST[team])]),
                                ('decayed final', down),
                                ('death', [f'globalaccum {POST} set 0', *down, *charge(1), f'sethqstatus {team} 0', *extra[1],
                                           f'wm_announce "{other} team has destroyed the {label} Command Post!"', *lost,
                                           *(logic.remind('add', t, line) for t, line in enumerate(BUILD_POST))])]),
            logic._block(model, [('spawn', ['wait 400', f'setstate {model} invisible'])])]
    return blocks


# What the beacon costs, for a server to change. The engine's own number.
CHARGE = [
    '',
    '//====OPTIONAL SETTING================================================',
    '// How much of an engineer\'s charge bar the radio beacon takes to build. Default 1.5',
    '// 0.5 = half a bar, 1 = one full bar (100%), 1.5 = one and a half (150%), 2 = two full bars (200%)',
    '//',
    'constructible_chargebarreq 1.5',
    '//====================================================================',
]


def script():
    start = ['trigger runaway start',
             'wm_announce "Carriage destroyed! Runaway train on the middle track!"',
             *logic.voices('allies_hq_objective_destroyed', 'axis_hq_objective_destroyed'),
             # Both starts move at once, before the train is through: its wreck comes down beside the Allied one, 45 units clear.
             'alertentity axis_next', 'setstate axis_west invisible', 'setautospawn "Warehouse" 0',
             'alertentity allies_next', 'alertentity allies_last', 'trigger allies_south third',
             f'setautospawn "{ty.ALLIED_NAMES[2]}" 1', logic.KEEP_POST]
    skip = ['wm_announce "Carriage destroyed!"', *logic.voices('allies_hq_objective_destroyed', 'axis_hq_objective_destroyed'), 'wm_setwinner 1', 'wait 1500', 'wm_endround']
    landed = [*logic._status(5, 0, 0), *logic._main_objective(5), 'setstate beacon_zone default',
              'wm_announce "The way to the canal is open! Build the radio beacon on the helipad!"',
              f'globalaccum {POST} trigger_if_equal 0 last_stage post_open', f'globalaccum {POST} trigger_if_equal 2 last_stage post_axis']
    built = [*logic._status(5, 1, 2), 'wm_announce "Radio beacon built!"',
             *logic.voices('allies_hq_objective_captured', 'axis_hq_objective_lost'), 'wm_setwinner 1', 'wait 1500', 'wm_endround']
    hide = ['wait 1000', 'setstate car_mark invisible', 'setstate beacon_mark_allies invisible',
            f'globalaccum {logic.FORCED} trigger_if_equal 1 last_stage forced',
            'globalaccum 1 trigger_if_equal 0 beacon_zone closed', 'globalaccum 1 abort_if_equal 0', 'wm_number_of_objectives 5',
            # Only the Axis can walk to the post before the last stage.
            logic.remind('add', 0, BUILD_POST[0])]
    return '\n\n'.join([
        logic._block('last_stage', [('spawn', hide), ('trigger skip', skip), ('trigger start', start),
                                    ('trigger open', landed),
                                    ('trigger forced', ['setstate car_zone invisible', 'setstate car_hint invisible', 'setstate car_mark default',
                                                        'setstate beacon_zone invisible', 'setstate beacon_mark_allies default']),
                                    ('trigger post_open', [*logic.voices(BUILD_POST[1], BUILD_POST[0]), logic.remind('add', 1, BUILD_POST[1])]),
                                    ('trigger post_axis', [logic.remind('add', 1, BUILD_POST[1])])]),
        # Without the last stage the Axis have no start there.
        logic._block('beacon_zone', [('spawn', []), ('trigger start', ['alertentity axis_last']),
                                    ('trigger closed', ['setstate beacon_zone invisible', 'setstate axis_south invisible',
                                                                             'setstate beacon_mark invisible', 'setstate beacon_mark_allies invisible', 'setstate neutral_compost_toi invisible'])]),
        # Only a change of state sends the marker's new name and place to the clients and to who picks a start, so it goes off and on.
        # `accum 0` is the stage. 0 gives the command post while the Allies hold it, else the stage's own start: `setautospawn`
        # with a name no start has at the moment stops the server.
        logic._block('allies_south', [('spawn', ['accum 0 set 0']), *((f'trigger {word}', ['set', '{', '\torigin "%d %d %d"' % at, f'\tmessage "{called}"', '}', 'setstate allies_south invisible',
                                                                             'setstate allies_south default', f'accum 0 set {n}'])
                                                       for n, word, at, called in zip((1, 2), ('second', 'third'), ty.ALLIED_STARTS[1:], ty.ALLIED_NAMES[1:])),
                                      # The post last: an event goes on after what it triggers, so the last choice stands.
                                      ('trigger auto', [*(f'accum 0 trigger_if_equal {n} allies_south auto_{n}' for n in range(3)),
                                                        f'globalaccum {POST} trigger_if_equal 1 allies_south auto_post']),
                                      ('trigger auto_post', ['setautospawn "Command Post" 1']),
                                      *((f'trigger auto_{n}', [f'setautospawn "{called}" 1']) for n, called in enumerate(ty.ALLIED_NAMES))]),
        logic._block('wreck_ramp', [('spawn', ['wait 200', 'setstate wreck_ramp invisible'])]),
        logic._block('beacon', [('spawn', ['wait 200', 'constructible_class 3', *CHARGE]), ('built final', built)]), *post_script(),
        # On the map from the start, as every objective.
        *(logic._block(m, [('spawn', [])]) for m in ('beacon_mark', 'beacon_mark_allies', 'car_mark', 'generator_mark'))])
