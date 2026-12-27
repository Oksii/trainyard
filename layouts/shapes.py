"""Shapes for places that do not stand square on the grid: a turned frame, curved
surfaces (patches), arches, round things and roofs. Plan coordinates as everywhere:
u east, v south, 30 units each."""
from math import copysign, atan2, ceil, cos, degrees, hypot, pi, radians, sin, tau

from claude_map.mapfile import FACE_NAMES, Brush, column
from layouts import trainyard_windows as win
from layouts.trainyard import BEAM, BRICK, CONCRETE, IRON, STEEL, WOOD

CAULK, CLIP = 'common/caulk', 'common/clip'


def P(u, v):
    return (u-320)*30, (1020-v)*30


# ---- curves ---------------------------------------------------------------
class Patch:
    """A curved surface: rows of control points (x, y, z, s, t), an odd number each way.
    It is seen from the side away from `inside`, a point behind it."""
    def __init__(self, texture, rows, inside):
        assert len(rows) % 2 and len(rows[0]) % 2 and len(rows) > 2 and len(rows[0]) > 2
        i, j = len(rows)//2, len(rows[0])//2
        a, b, c = rows[i-1][j], rows[i][j], rows[i][j-1]
        r, q = [p-w for p, w in zip(b, a)], [p-w for p, w in zip(b, c)]
        n = (r[1]*q[2]-r[2]*q[1], r[2]*q[0]-r[0]*q[2], r[0]*q[1]-r[1]*q[0])
        if sum(k*(p-w) for k, p, w in zip(n, b, inside)) < 0:
            rows = rows[::-1]
        self.texture, self.rows = texture, rows
        self.textures = dict.fromkeys(FACE_NAMES, texture)

    def lines(self, offset=(0, 0, 0)):
        yield '{\npatchDef2\n{\n'+self.texture+f'\n( {len(self.rows)} {len(self.rows[0])} 0 0 0 )\n('
        for row in self.rows:
            yield '( '+' '.join('( '+' '.join(f'{p-o:.2f}' for p, o in zip(q, offset))+f' {q[3]:.4f} {q[4]:.4f} )'
                                for q in row)+' )'
        yield ')\n}\n}'


def arc(a0, a1, r=1.0, fine=True):
    """Control points (angle, radius) of a circle's arc: every other one lies outside it. Eight pieces
    to a circle, or four where it is too thin for anyone to tell."""
    n = max(1, ceil(abs(a1-a0)/(pi/(3.9 if fine else 1.95))))
    step = (a1-a0)/n
    out = [(a0, r)]
    for i in range(n):
        out += [(a0+step*(i+.5), r/cos(step/2)), (a0+step*(i+1), r)]
    return out


def _sides(axis):
    """Two unit vectors square to an axis."""
    x, y, z = axis
    n = hypot(x, y, z)
    x, y, z = x/n, y/n, z/n
    if abs(z) > .9:
        a = (1, 0, 0)
    else:
        k = hypot(x, y)
        a = (-y/k, x/k, 0)
    return a, (y*a[2]-z*a[1], z*a[0]-x*a[2], x*a[1]-y*a[0])


def turned(yard, texture, profile, base, axis=(0, 0, 1), a0=0, a1=tau, wrap=1, tall=128):
    """A body of revolution: profile [(along the axis, radius),...] in units, an odd number
    of points (every second one pulls, as in a curve). `wrap` images go round it."""
    p, q = _sides(axis)
    ring = arc(a0, a1, fine=max(r for _, r in profile) > 12)
    n = hypot(*axis)
    axis = [k/n for k in axis]
    rows, run = [], 0
    for i, (w, r) in enumerate(profile):
        if i:
            run += hypot(w-profile[i-1][0], r-profile[i-1][1])
        rows.append([(*(base[k]+axis[k]*w+r*m*(p[k]*cos(a)+q[k]*sin(a)) for k in range(3)), wrap*(a-a0)/(a1-a0), -run/tall)
                     for a, m in ring])
    mid = profile[len(profile)//2][0]
    inside = tuple(base[k]+axis[k]*mid for k in range(3))
    # A flat cap (a disc) has the axis point in its own plane.
    if len({round(w, 2) for w, _ in profile}) == 1:
        inside = tuple(c-axis[k] for k, c in enumerate(inside))
    yard.brushes.append(Patch(texture, rows, inside))


def straight(points):
    """A profile with corners: a middle point between each two."""
    out = [points[0]]
    for a, b in zip(points, points[1:]):
        out += [((a[0]+b[0])/2, (a[1]+b[1])/2), b]
    return out


def tube(yard, texture, points, r, wrap=1, tall=128):
    """A pipe or a cable through points (x, y, z): straight between them, mitred."""
    rings, run, p = [], 0, None
    for i, c in enumerate(points):
        a, b = points[max(i-1, 0)], points[min(i+1, len(points)-1)]
        axis = [q-p for p, q in zip(a, b)]
        if i:
            run += hypot(*(p-q for p, q in zip(c, points[i-1])))
        # The sides are carried on from ring to ring: chosen afresh, they turn over where a pipe
        # bends from upright to level, and the pipe comes out twisted.
        w = hypot(*axis)
        axis = [k/w for k in axis]
        if p is not None:
            along = sum(a*b for a, b in zip(p, axis))
            side = [a-along*b for a, b in zip(p, axis)]
            w = hypot(*side)
            p = tuple(k/w for k in side) if w > .05 else None
        if p is None:
            p = _sides(axis)[0]
        q = tuple(axis[k-2]*p[k-1]-axis[k-1]*p[k-2] for k in range(3))
        rings.append([(*(c[k]+r*m*(p[k]*cos(w)+q[k]*sin(w)) for k in range(3)), wrap*w/tau, run/tall) for w, m in arc(0, tau, fine=r > 6)])
    rows = [rings[0]]
    for a, b in zip(rings, rings[1:]):
        rows += [[tuple((x+y)/2 for x, y in zip(p, q)) for p, q in zip(a, b)], b]
    # Long runs go into pieces: a patch holds 31 points each way.
    for i in range(0, len(rows)-1, 14):
        part = rows[i:i+15]
        k = len(part)//2
        lo, hi = part[k][0], part[k][len(part[k])//2]
        yard.brushes.append(Patch(texture, part, tuple((a+b)/2 for a, b in zip(lo[:3], hi[:3]))))


def bent(points, r, n=3):
    """The way of a pipe through points with its corners rounded off, r units before and after each: mitred at a right
    angle it looks pinched."""
    out = [points[0]]
    for a, b, c in zip(points, points[1:], points[2:]):
        p, q = ([k+(m-k)*r/hypot(*(i-j for i, j in zip(m_, b))) for k, m in zip(b, m_)] for m_ in (a, c))
        out += [tuple((1-t)**2*x+2*t*(1-t)*y+t*t*z for x, y, z in zip(p, b, q)) for t in (i/n for i in range(n+1))]
    return out+[points[-1]]


def cylinder(yard, texture, u, v, z0, z1, r, cap=None, wrap=2, r1=None, tall=128, solid=True):
    """An upright round body with a flat top."""
    x, y = P(u, v)
    r1 = r if r1 is None else r1
    turned(yard, texture, [(0, r), ((z1-z0)/2, (r+r1)/2), (z1-z0, r1)], (x, y, z0), wrap=wrap, tall=tall)
    if cap:
        turned(yard, cap, [(0, r1), (0, r1/2), (0, .01)], (x, y, z1), wrap=1)
    if solid:
        yard.brushes.append(column([(x+min(r, r1)*cos(i*tau/12), y+min(r, r1)*sin(i*tau/12)) for i in range(12)], z0, z1, CAULK, detail=True)
                            if cap is None else
                            column([(x+min(r, r1)*.96*cos(i*tau/12), y+min(r, r1)*.96*sin(i*tau/12)) for i in range(12)],
                                   z0, z1-.5, CAULK, detail=True))


def dome(yard, texture, u, v, z, r, rise, wrap=4):
    x, y = P(u, v)
    turned(yard, texture, [(0, r), (rise*.98, r*.98), (rise, .01)], (x, y, z), wrap=wrap)


def barrel(yard, u, v, z, lying=None, texture='props/barrel_m01', end='props/barrel_m02'):
    """A round drum, upright, or lying with its axis at an angle in degrees."""
    x, y = P(u, v)
    r, h = 14, 44
    if lying is None:
        turned(yard, texture, [(0, r), (h/2, r), (h, r)], (x, y, z), wrap=2, tall=h)
        turned(yard, end, [(0, r), (0, r/2), (0, .01)], (x, y, z+h), wrap=1)
        yard.brushes.append(column([(x+r*.95*cos(i*tau/8), y+r*.95*sin(i*tau/8)) for i in range(8)], z, z+h-.5, CAULK, detail=True))
        return
    a = radians(lying)
    d = (cos(a), sin(a), 0)
    base = (x-d[0]*h/2, y-d[1]*h/2, z+r)
    turned(yard, texture, [(0, r), (h/2, r), (h, r)], base, d, wrap=2, tall=h)
    for k, s in ((0, -1), (h, 1)):
        turned(yard, end, [(0, r), (0, r/2), (0, .01)], tuple(base[i]+d[i]*k for i in range(3)), tuple(s*q for q in d), wrap=1)
    yard.brushes.append(column([(x+p*d[0]*h/2-q*d[1]*r*.8, y+p*d[1]*h/2+q*d[0]*r*.8) for p, q in ((-1, -1), (1, -1), (1, 1), (-1, 1))],
                               z, z+2*r-3, CLIP, CLIP, CLIP, detail=True))


def lantern(yard, u, v, ceiling, power=300, colour='1 .79 .53', drop=26):
    """A round enamel shade on a rod, its lamp glowing underneath."""
    x, y = P(u, v)
    z = ceiling-drop
    tube(yard, IRON, [(x, y, ceiling), (x, y, z+10)], 1.2)
    turned(yard, 'metal_misc/metal_m04dg', [(0, 17), (4, 15), (10, 3)], (x, y, z), wrap=2)
    turned(yard, 'ty_switch/lampglow', [(0, 16.5), (0, 8), (0, .01)], (x, y, z+.6), (0, 0, -1), wrap=1)
    yard.lamp(u, v, z-10, power, colour)


# ---- plans ----------------------------------------------------------------
def area(points):
    return sum(a[0]*b[1]-b[0]*a[1] for a, b in zip(points, points[1:]+points[:1]))/2


def inside(points, u, v):
    odd = False
    for (a, b), (c, d) in zip(points, points[1:]+points[:1]):
        if (b > v) != (d > v) and u < a+(v-b)*(c-a)/(d-b):
            odd = not odd
    return odd


def distance(points, u, v, closed=True):
    """To a polygon's outline (or a polyline)."""
    best = 1e9
    for (a, b), (c, d) in zip(points, points[1:]+(points[:1] if closed else [])):
        dx, dy = c-a, d-b
        k = min(max(((u-a)*dx+(v-b)*dy)/(dx*dx+dy*dy), 0), 1) if dx or dy else 0
        best = min(best, hypot(u-a-k*dx, v-b-k*dy))
    return best


def convex(points):
    """A simple polygon cut into convex pieces: ears off, then joined while still convex."""
    pts = points if area(points) > 0 else points[::-1]
    turn = lambda a, b, c: (b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0])
    pieces, rest = [], list(pts)
    while len(rest) > 3:
        for i in range(len(rest)):
            a, b, c = rest[i-1], rest[i], rest[(i+1) % len(rest)]
            if turn(a, b, c) <= 1e-9 or any(min(turn(a, b, p), turn(b, c, p), turn(c, a, p)) > -1e-9
                                            for p in rest if p not in (a, b, c)):
                continue
            pieces.append([a, b, c])
            del rest[i]
            break
        else:
            raise ValueError(points)
    pieces.append(rest)
    joined = True
    while joined:
        joined = False
        for i in range(len(pieces)):
            for j in range(i+1, len(pieces)):
                p, q = pieces[i], pieces[j]
                for k in range(len(p)):
                    a, b = p[k], p[(k+1) % len(p)]
                    if a in q and b in q and q[(q.index(b)+1) % len(q)] == a:
                        m = q.index(a)
                        new = p[:k+1]+[q[(m+n) % len(q)] for n in range(1, len(q)-1)]+p[k+1:]
                        if all(turn(new[n-2], new[n-1], new[n]) > -1e-9 for n in range(len(new))):
                            pieces[i] = new
                            del pieces[j]
                            joined = True
                            break
                if joined:
                    break
            if joined:
                break
    return pieces


def block(yard, points, z0, z1, side, top=None, struct=False):
    """An upright solid over any simple plan polygon. In its inner corners the pieces run on into
    each other: a player who slides along walls that only touch gets stuck there (tools/cornertest.py)."""
    pts = [tuple(p) for p in (points if area(points) > 0 else points[::-1])]
    outer = set(zip(pts, pts[1:]+pts[:1]))
    pieces = convex(points)
    for piece in pieces if len(pieces) > 1 else []:
        ring = [tuple(p) for p in piece]
        for i, p in enumerate(ring):
            before, after = (ring[i-1], p) in outer, (p, ring[(i+1) % len(ring)]) in outer
            if before != after:
                o = ring[i-1] if before else ring[(i+1) % len(ring)]
                long = hypot(p[0]-o[0], p[1]-o[1])
                q = tuple(a+(a-b)/long*.4 for a, b in zip(p, o))
                if inside(pts, *q) and distance(pts, *q) > .02:
                    piece[i] = q
    for piece in pieces:
        part = column([P(*p) for p in piece], z0, z1, top or side, side, side, detail=not struct)
        part.even = True
        yard.brushes.append(part)


# ---- a turned frame -------------------------------------------------------
class Frame:
    """Plan coordinates turned: s runs `angle` degrees south of east, t to its left hand."""
    def __init__(self, yard, u, v, angle=45):
        self.yard, self.u, self.v, self.angle = yard, u, v, angle
        self.c, self.s = cos(radians(angle)), sin(radians(angle))

    @classmethod
    def along(cls, yard, a, b):
        """The frame from a to b, and the distance."""
        return cls(yard, *a, degrees(atan2(b[1]-a[1], b[0]-a[0]))), hypot(b[0]-a[0], b[1]-a[1])

    @property
    def yaw(self):
        """The game's yaw of +s; +t is 90 more."""
        return -self.angle % 360

    def at(self, s, t):
        return self.u+s*self.c+t*self.s, self.v+s*self.s-t*self.c

    def xyz(self, s, t, z):
        return (*P(*self.at(s, t)), z)

    def rect(self, a, b, c, d):
        """Corners of s a..c, t b..d."""
        return [self.at(a, b), self.at(c, b), self.at(c, d), self.at(a, d)]

    EDGES = {'top': 0, '+t': 2, '+s': 3, '-t': 4, '-s': 5}

    def box(self, a, b, c, d, z0, z1, side, top=None, struct=False, faces=None):
        """faces: {'+s'... 'top': (image, (w, h))}, pictures fitted to whole faces."""
        part = column([P(*p) for p in self.rect(a, b, c, d)][::-1], z0, z1, top or side, side, side, detail=not struct)
        part.even = True
        for name, (image, size) in (faces or {}).items():
            index = self.EDGES[name]
            p, q, r, _ = part.planes[index]
            part.planes[index] = (p, q, r, image)
            if name == 'top':
                (x, y), (X, Y) = P(*self.at(a, d)), P(*self.at(c, d))
                n = hypot(X-x, Y-y)
                part.turned = ((x, y), ((X-x)/n, (Y-y)/n), n/size[0], (d-b)*30/size[1], 0)
            else:
                self.picture(part, index, z0, z1, size)
        self.yard.brushes.append(part)
        return part

    @staticmethod
    def picture(part, index, z0, z1, size, span=None):
        """Lay an image over an upright face; span: the two ends (x, y) it is measured from."""
        (ax, ay, _), (bx, by, _) = span or part.planes[index][:2]
        cx, cy = part.inside[:2]
        px, py = part.planes[index][0][:2]
        nx, ny = by-ay, ax-bx
        if nx*(px-cx)+ny*(py-cy) < 0:
            nx, ny = -nx, -ny
        # At 45 degrees the compiler takes x unless y is clearly larger; if we chose the other axis the picture would
        # come out shifted or mirrored. The true lengths decide, not rounded ones.
        rx, ry = abs(by-ay), abs(ax-bx)
        axis = 'y' if ry-rx > .0001*hypot(rx, ry) else 'x'
        # A face at just 45 degrees is a tie, which shifted three pictures: tip it by a tenth of a unit, so x wins for
        # certain.
        if abs(rx-ry) <= .002*hypot(rx, ry):
            points = part.planes[index][:3]
            dx, dy = bx-ax, by-ay
            long = dx*dx+dy*dy
            axis = 'x'
            part.planes[index] = (*((x, y+copysign(.1, dy)*((x-ax)*dx+(y-ay)*dy)/long, z) for x, y, z in points), part.planes[index][3])
        face = ('+' if (nx if axis == 'x' else ny) > 0 else '-')+axis
        part.fit = {**part.fit, index: (face, *(sorted((ay, by)) if axis == 'x' else sorted((ax, bx))), z0, z1, *size)}

    def prism(self, points, along, lo, hi, side, top=None):
        """Points (across, z) in the upright plane across `along`, from lo to hi; `top`
        dresses the faces that look up. Planes 0 and 1 are the ends."""
        # A solid can have no dent: the compiler would cut the rest of it away.
        n = len(points)
        turn = [(points[(i+1) % n][0]-points[i][0])*30*(points[(i+2) % n][1]-points[(i+1) % n][1])
                - (points[(i+1) % n][1]-points[i][1])*(points[(i+2) % n][0]-points[(i+1) % n][0])*30 for i in range(n)]
        assert min(turn) > -60 or max(turn) < 60, f'dented outline {points}'
        def at(w, q, z):
            s, t = (w, q) if along == 's' else (q, w)
            return (*P(*self.at(s, t)), z)
        far = max(range(2, len(points)), key=lambda k: abs((points[1][0]-points[0][0])*30*(points[k][1]-points[0][1])
                                                           - (points[k][0]-points[0][0])*30*(points[1][1]-points[0][1])))
        planes = [tuple(at(w, *p) for p in (points[0], points[1], points[far]))+(side,) for w in (lo, hi)]
        middle = tuple(sum(p[i] for p in points)/len(points) for i in (0, 1))
        for a, b in zip(points, points[1:]+points[:1]):
            (q0, z0), (q1, z1) = a, b
            if abs(q0-q1) < 1e-6 and abs(z0-z1) < 1e-6:
                continue
            up = q0 != q1 and z0+(z1-z0)*(middle[0]-q0)/(q1-q0) > middle[1] and abs(z1-z0) <= abs(q1-q0)*30
            planes.append((at(lo, *a), at(lo, *b), at(hi, *a), top if top and up else side))
        part = Brush(planes, at((lo+hi)/2, *middle), detail=True, even=True)
        self.yard.brushes.append(part)
        return part

    def wall(self, along, lo, hi, a, b, z0, z1, holes=(), side=BRICK, ring=None):
        """A wall lo..hi thick, running from a to b along s or t, with holes (from, to, low,
        high[, 'arch'[, spring]]). An arch is round, its crown at `high`, or flatter, from `spring` up: over a door it must
        start above a player's head (84 over the floor), or one snags on its stones; ring dresses them."""
        def put(p, q, l, h):
            if q-p > .01 and h > l:
                self.box(*((p, lo, q, hi) if along == 's' else (lo, p, hi, q)), l, h, side)
        x = a
        for p, q, l, h, *kind in sorted(holes):
            put(x, p, z0, z1)
            put(p, q, z0, l)
            put(p, q, h, z1)
            if kind:
                self.arch(along, lo, hi, p, q, h, side, ring, spring=kind[1] if len(kind) > 1 else None)
            x = q
        put(x, b, z0, z1)

    def arch(self, along, lo, hi, p, q, crown, side, ring=None, n=10, spring=None):
        """The masonry between a round arch and the level of its crown, and its ring of stones."""
        r, mid = (q-p)/2, (p+q)/2
        tall = r*30 if spring is None else crown-spring
        at = lambda k, more=0: (mid-(r+more/30)*cos(pi*k/n), crown-tall+(tall+more)*sin(pi*k/n))
        other = 't' if along == 's' else 's'
        for k in range(n):
            (a, za), (b, zb) = at(k), at(k+1)
            pts = [(a, za), (b, zb), (b, crown), (a, crown)]
            pts = [x for i, x in enumerate(pts) if abs(x[0]-pts[i-1][0])+abs(x[1]-pts[i-1][1]) > .02]
            if len(pts) > 2:
                self.prism(pts, other, lo, hi, side)
        if ring:
            for k in range(n):
                # A little inside the opening, or stone and brick share its face and flicker.
                self.prism([at(k, -1), at(k+1, -1), at(k+1, 13), at(k, 13)], other, lo-.12, hi+.12, ring)

    def steps(self, a, b, c, d, rises, low, high, n, side=CONCRETE, base=-224):
        """A solid flight over s a..c, t b..d, up toward '+s', '-s', '+t' or '-t'."""
        for i in range(n):
            f, g = i/n, (i+1)/n
            if rises[0] == '-':
                f, g = 1-g, 1-f
            r = (a+(c-a)*f, b, a+(c-a)*g, d) if rises[1] == 's' else (a, b+(d-b)*f, c, b+(d-b)*g)
            self.box(*r, base, round(low+(high-low)*(i+1)/n), side)

    def ramp(self, a, b, c, d, rises, low, high, side, top=None, base=-224):
        """A slope over s a..c, t b..d, up toward '+s', '-s', '+t' or '-t'."""
        lo, hi = (low, high) if rises[0] == '+' else (high, low)
        if rises[1] == 's':
            self.prism([(a, base), (c, base), (c, hi), (a, lo)], 't', b, d, side, top)
        else:
            self.prism([(b, base), (d, base), (d, hi), (b, lo)], 's', a, c, side, top)

    # -- windows --
    def _face(self, face, at):
        """(along, distance out) -> plan, for the face s = at or t = at."""
        out = 1 if face[0] == '+' else -1
        return (lambda x, w: self.at(at+out*w, x)) if face[1] == 's' else (lambda x, w: self.at(x, at+out*w))

    def slab(self, face, at, a, b, w0, w1, z0, z1, texture):
        p = self._face(face, at)
        part = column([P(*q) for q in (p(a, w0), p(b, w0), p(b, w1), p(a, w1))], z0, z1, texture, texture, texture, detail=True)
        part.even = True
        self.yard.brushes.append(part)
        return part

    def panes(self, face, at, a, b, z, tall, lit=False):
        """A painted window on a face, with its sill and lintel."""
        part = self.slab(face, at, a, b, 0, .1, z, z+tall, IRON)
        self.yard.fit_window(part, lit)
        self.slab(face, at, a-.12, b+.12, 0, .3, z-6, z, CONCRETE)
        self.slab(face, at, a-.15, b+.15, 0, .16, z+tall, z+tall+6, STEEL)

    def both(self, along, lo, hi, a, b, z, tall, lit=False):
        """A window seen from both sides of the wall lo..hi."""
        across = 't' if along == 's' else 's'
        self.panes('-'+across, lo, a, b, z, tall, lit)
        self.panes('+'+across, hi, a, b, z, tall, False)

    def picture_on(self, face, at, a, b, z0, z1, image, size, thick=.12, casing=IRON):
        """A painted board, door or sign on a face."""
        part = self.slab(face, at, a, b, 0, thick, z0, z1, casing)
        p, q, r, _ = part.planes[4]
        part.planes[4] = (p, q, r, image)
        self.picture(part, 4, z0, z1, size)
        return part

    def arched(self, face, at, a, b, z, crown, lit=False, ring=BRICK, image=None, size=(256, 384)):
        """An arched window: one picture on a slab with a round head, in a ring of brick."""
        n, r, mid = 10, (b-a)/2, (a+b)/2
        spring = crown-r*30
        out = 1 if face[0] == '+' else -1
        lo, hi = sorted((at, at+.1*out))
        head = [(mid-r*cos(pi*k/n), spring+r*30*sin(pi*k/n)) for k in range(n+1)]
        part = self.prism([(b, z), (a, z), *head], face[1], lo, hi, IRON)
        turn = self.yard.__dict__.setdefault('arched_turn', [0])
        turn[0] += 1
        name = image or ('ty_switch/archwin_lit' if lit else f'ty_switch/archwin_{"abc"[turn[0] % 3]}')
        front = 1 if out > 0 else 0
        p, q, s, _ = part.planes[front]
        part.planes[front] = (p, q, s, name)
        line = self._face(face, at)
        self.picture(part, front, z, crown, size, [(*P(*line(x, .1)), 0) for x in (a, b)])
        if ring:
            far = lambda k, more: (mid-(r+more/30)*cos(pi*k/n), spring+(r*30+more)*sin(pi*k/n))
            lo, hi = sorted((at, at+.22*out))
            for k in range(n):
                self.prism([far(k, 0), far(k+1, 0), far(k+1, 14), far(k, 14)], face[1], lo, hi, ring)
        self.slab(face, at, a-.15, b+.15, 0, .32, z-7, z, CONCRETE)

    # -- roofs --
    def gable(self, a, b, c, d, z, rise, along='s', sheet='ty_switch/roof', wall=BRICK, over=.5):
        """Two slopes, the ridge along s or t, and the walls under its ends."""
        lo, hi, p, q = (a, c, b, d) if along == 's' else (b, d, a, c)
        mid, half = (p+q)/2, (q-p)/2
        self.prism([(p, z), (q, z), (mid, z+rise)], along, lo, hi, wall)
        drop = rise*over/half
        for e, w in ((p-over, 1), (q+over, -1)):
            self.prism([(e, z-drop), (mid, z+rise), (mid, z+rise+9), (e, z-drop+9)], along, lo-over, hi+over, sheet)
        far = over+.05           # proud of the sheets' ends
        r = (lo-far, mid-.2, hi+far, mid+.2) if along == 's' else (mid-.2, lo-far, mid+.2, hi+far)
        self.box(*r, z+rise+4, z+rise+13, IRON)

    def vault(self, a, b, c, d, z, rise, along='s', sheet='ty_switch/roof', wall=BRICK, over=.4, n=10, lining=None, holes=()):
        """A round roof: curved sheet over end walls with a curved head. Solid, or with a `lining` hollow, for a broken
        ceiling under it. `holes` (across from, to, along from, to) go through a hollow one, open to the sky."""
        lo, hi, p, q = (a, c, b, d) if along == 's' else (b, d, a, c)
        mid, half = (p+q)/2, (q-p)/2
        # The circle through the eaves and the crown.
        h, w = rise/30, half
        r = (w*w+h*h)/2/h
        top = pi/2
        side = atan2(r-h, w)
        cz = z+rise-r*30
        arcs = [(mid-r*cos(side+(pi-2*side)*k/n), cz+r*30*sin(side+(pi-2*side)*k/n)) for k in range(n+1)]
        strips = []
        if lining:
            self.prism(arcs, along, lo, lo+.9, wall)
            self.prism(arcs, along, hi-.9, hi, wall)
            inner = [(mid-(r-.3)*cos(q), cz+(r-.3)*30*sin(q)) for q in (side+(pi-2*side)*k/n for k in range(n+1))]
            for k in range(n):
                cuts, at = [], lo+.9
                for j, (e, f, g, h) in enumerate(sorted(holes, key=lambda q: q[2])):
                    if e < (arcs[k][0]+arcs[k+1][0])/2 < f:
                        # Torn, not sawn: every strip of sheet ends somewhere else.
                        cuts.append((at, g+(k*7+j*3) % 5*.13))
                        at = h-(k*3+j*5) % 4*.16
                strips.append([*cuts, (at, hi-.9)])
                for g, h in strips[-1]:
                    self.prism([inner[k], inner[k+1], arcs[k+1], arcs[k]], along, g, h, lining)
        else:
            self.prism(arcs, along, lo, hi, wall)
        R = r+.3
        def curve(a0, a1, e0, e1):
            rows = []
            for e in (e0, (e0+e1)/2, e1):
                rows.append([])
                for ang, m in arc(a0, a1):
                    x, zz = mid-R*m*cos(ang), cz+R*30*m*sin(ang)
                    s, t = (e, x) if along == 's' else (x, e)
                    rows[-1].append((*self.xyz(s, t, zz), e*30/128, ang*R*30/128))
            return rows
        if holes:
            # Strips with the same ends are one sheet.
            k = 0
            while k < n:
                m = k+1
                while m < n and strips[m] == strips[k]:
                    m += 1
                turn = (pi-2*side)/n
                a0, a1 = side+turn*k-.06*(k == 0), side+turn*m+.06*(m == n)
                for g, h in strips[k]:
                    e0, e1 = lo-over if g == lo+.9 else g, hi+over if h == hi-.9 else h
                    middle = (a0+a1)/2
                    x, zz = mid-R*cos(middle), cz+R*30*sin(middle)
                    s, t = ((e0+e1)/2, x) if along == 's' else (x, (e0+e1)/2)
                    self.yard.brushes.append(Patch(sheet, curve(a0, a1, e0, e1), self.xyz(s, t, zz-60)))
                    self.yard.brushes.append(Patch(sheet, curve(a0, a1, e0, e1), self.xyz(s, t, zz+4000)))
                k = m
            return
        rows = curve(side-.06, pi-side+.06, lo-over, hi+over)
        self.yard.brushes.append(Patch(sheet, rows, self.xyz(*((lo+hi)/2, mid) if along == 's' else (mid, (lo+hi)/2), z)))
        self.yard.brushes.append(Patch(sheet, rows, self.xyz(*((lo+hi)/2, mid) if along == 's' else (mid, (lo+hi)/2), z+4000)))

    def chimney(self, s, t, z, top, w=1.3):
        self.box(s, t, s+w, t+w*1.4, z, top, BRICK)
        self.box(s-.15, t-.15, s+w+.15, t+w*1.4+.15, top-14, top-4, CONCRETE)
        for k in (.35, 1.05):
            u, v = self.at(s+w/2, t+w*k)
            cylinder(self.yard, 'ty_switch/redbrick', u, v, top-4, top+22, 7, solid=False)

    # -- things --
    def crate(self, s, t, z, span=2.2, tarp=False):
        side, lid, size = ('props/box_t_m01', 'props/box_t_m01a', (256, 256)) if tarp else ('props/box_m04a_sd', 'props/box_m05a', (128, 128))
        self.box(s, t, s+span, t+span, z, z+round(span*30), side, faces={
            'top': (lid, size), **{f: (side, size) for f in ('+s', '-s', '+t', '-t')}})

    def container(self, a, b, c, d, z, high=84, paint='red'):
        """A steel box of the goods line: ribbed sides, doors at one end, posts, rails and feet."""
        image = f'ty_switch/box_{paint}'
        long = c-a >= d-b
        side, end = ('+t', '-t'), ('+s', '-s')
        if not long:
            side, end = end, side
        faces = {f: (image, (512, 256)) for f in side}
        faces[end[0]] = (image+'_doors', (256, 256))
        faces[end[1]] = (image+'_end', (256, 256))
        self.box(a+.12, b+.12, c-.12, d-.12, z+8, z+high-3, 'ty_switch/box_roof', faces=faces)
        for s in (a, c-.3):
            for t in (b, d-.3):
                self.box(s, t, s+.3, t+.3, z, z+high, IRON)
        for lo, hi in ((z+4, z+11), (z+high-7, z+high)):
            for t in (b+.04, d-.24):
                self.box(a+.3, t, c-.3, t+.2, lo, hi, IRON)
            for s in (a+.04, c-.24):
                self.box(s, b+.3, s+.2, d-.3, lo, hi, IRON)

    def railing(self, a, b, z, tall=38, gap=2.2, start=None, end=None, texture=IRON, last=True):
        """Round posts and two round rails from (s, t) a to b; z a height or one for each end.
        last=False: b's post belongs to the next railing."""
        z0, z1 = (z, z) if isinstance(z, (int, float)) else z
        n = max(1, round(hypot(b[0]-a[0], b[1]-a[1])/gap))
        mix = lambda k: (a[0]+(b[0]-a[0])*k, a[1]+(b[1]-a[1])*k)
        for i in range(n+last):
            s, t = mix(i/n)
            zz = z0+(z1-z0)*i/n
            tube(self.yard, texture, [self.xyz(s, t, zz-1), self.xyz(s, t, zz+tall)], 1.6)
        for h in (tall, tall*.52):
            tube(self.yard, texture, [self.xyz(*a, z0+h), self.xyz(*b, z1+h)], 1.7)
        # One thin clip is easier on the feet than round bars.
        fr, long = Frame.along(self.yard, self.at(*a), self.at(*b))
        fr.prism([(0, z0), (long, z1), (long, z1+tall+2), (0, z0+tall+2)], 't', -.06, .06, CLIP)

    def boards(self, a, b, z, tall, seed=0, wide=.62, texture=WOOD):
        """A fence of upright boards from (s, t) a to b, uneven at the top; z and tall a number
        or a function of the distance."""
        fr, long = Frame.along(self.yard, self.at(*a), self.at(*b))
        at = z if callable(z) else lambda x: z
        high = tall if callable(tall) else lambda x: tall
        n = round(long/wide)
        for i in range(n):
            x, wob = long*i/n, sin(i*2.7+seed)*4+sin(i*7.1+seed*2)*3
            fr.box(x+.01, -.06+.03*(i % 2), x+long/n-.03, .06+.03*(i % 2), at(x)-3, at(x)+high(x)+wob, texture)
        m = max(2, round(long/3.4))
        for i in range(m):
            x, y = long*i/m, long*(i+1)/m
            for h in (.25, .75):
                fr.prism([(x, at(x)+high(x)*h), (y, at(y)+high(y)*h), (y, at(y)+high(y)*h+7), (x, at(x)+high(x)*h+7)], 't', -.2, -.06, BEAM)
        # Boards, rails and posts are one smooth wall to a player who slides along.
        for i in range(m):
            x, y = long*i/m, long*(i+1)/m
            fr.prism([(x, at(x)-3), (y, at(y)-3), (y, at(y)+high(y)), (x, at(x)+high(x))], 't', -.42, .1, CLIP)
        for i in range(m+1):
            x = min(long*i/m, long-.2)
            fr.box(x, -.4, x+.25, -.16, at(x)-8, at(x)+high(x)+2, BEAM)

    def boat(self, z, length=8, hull='metal_misc/metal_m04r2', list_=0):
        """A narrowboat along s about the frame's middle, its bow to +s: a rounded hull
        in curved plates, a cabin with a cambered roof."""
        n, y = length, self.yard
        width = lambda k: 2*(1-max(0, (k-.62)/.38)**2.2)*(1-.25*max(0, (.12-k)/.12))
        rise = lambda k: 10*max(0, (k-.7)/.3)**2+4*max(0, (.12-k)/.12)
        ks = [0, .06, .12, .37, .62, .72, .81, .91, 1]
        for way in (1, -1):
            rows = []
            for k in ks:
                s, w, up = -n+2*n*k, max(width(k), .002)*way, rise(k)
                rows.append([(*self.xyz(s, w*f, z+h+up*g), s*30/128, h/128)
                             for f, h, g in ((.55, -14, 0), (.98, -10, .3), (1.0, 12, .6), (1.03, 26, 1), (1.0, 40, 1))])
            y.brushes.append(Patch(hull, rows, self.xyz(0, 0, z+12)))
            # And its inside, above the deck.
            y.brushes.append(Patch(hull, rows, self.xyz(0, 40*way, z+12)))
            rail = [self.xyz(-n+2*n*k, max(width(k), .002)*way*1.03, z+40+rise(k)) for k in ks]
            tube(y, BEAM, rail, 2.4)
        # The stern plate, the deck and what stops a player.
        self.prism([(-1.45, z-12), (1.45, z-12), (1.5, z+42), (-1.5, z+42)], 's', -n-.06, -n+.06, hull)
        for k0, k1 in zip(ks[:-1], ks[1:]):
            a, b = (-n+2*n*k for k in (k0, k1))
            w0, w1 = max(width(k0), .05), max(width(k1), .05)
            block(y, [self.at(a, -w0), self.at(b, -w1), self.at(b, w1), self.at(a, w0)], z-16, z+34, CAULK, 'wood/wood_m02')
        c, d = -n+1.4, n-5.2
        self.box(c, -1.35, d, 1.35, z+34, z+76, 'ty_switch/redsteel')
        # A cambered roof in one piece: a curved sheet cannot be seen from below or behind.
        self.prism([(-1.6, z+74), (1.6, z+74), (1.6, z+77), (1.05, z+83), (.4, z+86), (-.4, z+86), (-1.05, z+83), (-1.6, z+77)],
                   's', c-.2, d+.2, 'metal_misc/metal_m04g2')
        for i in range(3):
            a = c+.8+i*2.6
            if a+1.5 > d:
                break
            for face, w in (('+t', 1.35), ('-t', -1.35)):
                self.picture_on(face, w, a, a+1.5, z+50, z+68, *win.image('blackout_a'), thick=.14)
        u, v = self.at(c+1, .5)
        cylinder(y, IRON, u, v, z+80, z+100, 3.5, cap=IRON, solid=False)


def puddle(ground, u, v, a, b, deepest=11, rays=32, step=.1):
    """Water in the hollow round (u, v), no wider than the half axes a and b: its level and its outline, which ends
    everywhere just inside the ground. As ovals at a set height they stood in the air where the ground fell away.
    None where the ground holds no water."""
    spots = [(u+a*k*cos(i*tau/16), v+b*k*sin(i*tau/16)) for k in (0, .15, .3, .45, .6, .75) for i in range(16)]
    u, v = min(spots, key=lambda p: ground(*p))
    ways = []
    for i in range(rays):
        du, dv = a*cos(i*tau/rays), b*sin(i*tau/rays)
        n = max(2, round(hypot(du, dv)/step))
        ways.append([(u+du*k/n, v+dv*k/n) for k in range(n+1)])
    level = min(min(max(ground(*p) for p in way) for way in ways)-1, ground(u, v)+deepest)
    if level < ground(u, v)+2:
        return None
    rim = []
    for way in ways:
        k = next(k for k, p in enumerate(way) if ground(*p) >= level+1)
        rim.append(way[k])
    # No edge between two of its corners over lower ground.
    for _ in range(40):
        low = [i for i, (p, q) in enumerate(zip(rim, rim[1:]+rim[:1]))
               if min(ground(p[0]+(q[0]-p[0])*t, p[1]+(q[1]-p[1])*t) for t in (.25, .5, .75)) < level]
        if not low:
            return level, rim
        level -= .5
        if level < ground(u, v)+2:
            return None
        rim = [way[next(k for k, p in enumerate(way) if ground(*p) >= level+1)] for way in ways]
    return None
