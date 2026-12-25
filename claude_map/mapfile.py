"""Writes q3map2.map files: entities holding key/value pairs and convex brushes."""

from dataclasses import dataclass, field
from math import atan2, degrees, hypot, sqrt

CAULK = "common/caulk"
CLIP = "common/clip"
TRIGGER = "common/trigger"
# The content flag q3map2 reads from a face line to make its brush detail:
# it fills the world without splitting vis, so it may not seal the map.
DETAIL = 134217728

# Outward normal of each box face, keyed by name, and the two in-plane axes
# (u, v) ordered so that q3map2's PlaneFromPoints, normal = (p2 - p0) x (p1 - p0),
# comes out pointing along it for p1 = p0 + u, p2 = p0 + v.
_FACES = {
    "-x": ((-1, 0, 0), (0, 1, 0), (0, 0, 1)),
    "+x": ((1, 0, 0), (0, 0, 1), (0, 1, 0)),
    "-y": ((0, -1, 0), (0, 0, 1), (1, 0, 0)),
    "+y": ((0, 1, 0), (1, 0, 0), (0, 0, 1)),
    "-z": ((0, 0, -1), (1, 0, 0), (0, 1, 0)),
    "+z": ((0, 0, 1), (0, 1, 0), (1, 0, 0)),
}
FACE_NAMES = tuple(_FACES)


def _num(v):
    return str(int(v)) if float(v).is_integer() else f"{v:.3f}"


def _face_line(points, texture, scale, detail=False, mapping=None):
    pts = " ".join("( " + " ".join(_num(c) for c in p) + " )" for p in points)
    uv = mapping or f"0 0 0 {scale} {scale}"
    return f"{pts} {texture} {uv} {DETAIL if detail else 0} 0 0"


@dataclass
class Box:
    """An axis-aligned brush; faces not named in `textures` are caulked."""

    mins: tuple[int, int, int]
    maxs: tuple[int, int, int]
    textures: dict[str, str] = field(default_factory=dict)
    scale: float = 0.5
    detail: bool = False

    # Per-face image dimensions in pixels. Unspecified sides keep world tiling.
    fit: dict[str, tuple[int, int]] = field(default_factory=dict)

    def mapping(self, name, offset):
        if name not in self.fit:
            return None
        # Quake projects both sides of each axis in the same direction.
        # Reverse S on the back faces so writing reads from left to right.
        w, h = self.fit[name]
        i, j = int(name[1] == "x"), 1 if name[1] == "z" else 2
        sx = (self.maxs[i]-self.mins[i])/w
        sy = (self.maxs[j]-self.mins[j])/h
        if name in ("-x", "+y"):
            sx = -sx
        u = (offset[i]-self.mins[i])/sx % w
        v = (self.maxs[j]-offset[j])/sy % h
        return f"{u:.6f} {v:.6f} 0 {sx:.9f} {sy:.9f}"

    def lines(self, offset=(0, 0, 0)):
        yield "{"
        for name, (normal, u, v) in _FACES.items():
            p0 = tuple((self.maxs[i] if normal[i] > 0 else self.mins[i]) - offset[i] for i in range(3))
            p1 = tuple(p0[i] + 64 * u[i] for i in range(3))
            p2 = tuple(p0[i] + 64 * v[i] for i in range(3))
            yield _face_line((p0, p1, p2), self.textures.get(name, CAULK), self.scale, self.detail, self.mapping(name, offset))
        yield "}"


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


@dataclass
class Brush:
    """A convex brush given as planes, each by three points on it and a texture.

    Point order does not matter: each plane is turned to face away from
    `inside`, any point strictly inside the brush.
    """

    planes: list[tuple[tuple, tuple, tuple, str]]
    inside: tuple[float, float, float]
    scale: float = 0.5
    detail: bool = False

    # Plane index -> (name, smin, smax, zmin, zmax, w, h): fit a w x h pixel image to a vertical face whose projection
    # on its dominant axis ("+x", "-y",...) spans smin..smax (world y for x faces, x for y faces) and zmin..zmax, as
    # Box.fit does for an axial face.
    fit: dict[int, tuple] = field(default_factory=dict)

    # An image laid along a direction on the top face (plane 0): where its top
    # left corner lies, the unit direction its rows run, units per pixel along
    # and down, and how many pixels to shift it along.
    turned: tuple | None = None

    # Keep the texture's scale on walls that stand at an angle to the axes.
    even: bool = False

    def mapping(self, index, offset):
        if index == 0 and self.turned:
            (x, y), (dx, dy), sx, sy, along = self.turned
            x, y = x-offset[0], y-offset[1]
            u, v = along-(x*dx+y*dy)/sx, -(x*dy-y*dx)/sy
            return f"{u:.6f} {v:.6f} {degrees(atan2(dy, dx)):.6f} {sx:.9f} {sy:.9f}"
        if index not in self.fit:
            if self.even:
                # The projection on the nearest axis stretches an angled wall's texture.
                a, b, c = self.planes[index][:3]
                nx, ny, nz = _cross(_sub(b, a), _sub(c, a))
                flat, long = hypot(nx, ny), sqrt(nx*nx+ny*ny+nz*nz)
                if long and abs(nz) < .02*long:
                    return f"0 0 0 {self.scale*max(abs(nx), abs(ny))/flat:.6f} {self.scale}"
            return None
        name, smin, smax, zmin, zmax, w, h = self.fit[index]
        i = int(name[1] == "x")
        sx = (smax-smin)/w
        sy = (zmax-zmin)/h
        if name in ("-x", "+y"):
            sx = -sx
        u = (offset[i]-smin)/sx % w
        v = (zmax-offset[2])/sy % h
        return f"{u:.6f} {v:.6f} 0 {sx:.9f} {sy:.9f}"

    def lines(self, offset=(0, 0, 0)):
        yield "{"
        for index, (a, b, c, texture) in enumerate(self.planes):
            normal = _cross(_sub(c, a), _sub(b, a))
            if _dot(normal, _sub(self.inside, a)) > 0:
                b, c = c, b
            yield _face_line((_sub(a, offset), _sub(b, offset), _sub(c, offset)), texture, self.scale, self.detail,
                             self.mapping(index, offset))
        yield "}"


def wedge(rect, z_base, z_low, z_high, rises, top, sides=CAULK, bottom=CAULK):
    """A box over rect whose top slopes from z_low up to z_high toward `rises`
    ("+x", "-x", "+y" or "-y"); the low end may sit flush with the base.

    A clip wedge needs clip on every face: one caulk face makes the brush solid."""
    x0, y0, x1, y1 = rect
    axis = 0 if rises[1] == "x" else 1
    lo, hi = (rect[axis], rect[axis + 2]) if rises[0] == "+" else (rect[axis + 2], rect[axis])
    across0, across1 = (y0, y1) if axis == 0 else (x0, x1)

    def point(along, across, z):
        return (along, across, z) if axis == 0 else (across, along, z)

    planes = [
        (point(lo, across0, z_low), point(hi, across0, z_high), point(lo, across1, z_low), top),
        ((x0, y0, z_base), (x1, y0, z_base), (x0, y1, z_base), bottom),
        (point(hi, across0, z_base), point(hi, across1, z_base), point(hi, across0, z_high), sides),
        (point(lo, across0, z_base), point(hi, across0, z_base), point(lo, across0, z_high), sides),
        (point(lo, across1, z_base), point(hi, across1, z_base), point(lo, across1, z_high), sides),
    ]
    if z_low > z_base:
        planes.append((point(lo, across0, z_base), point(lo, across1, z_base), point(lo, across0, z_low), sides))
    # A point a quarter of the way up the slope's midline is inside any such wedge.
    inside = point(0.75 * hi + 0.25 * lo, (across0 + across1) / 2, z_base + (z_low + z_high - 2 * z_base) / 4)
    return Brush(planes, inside)


def column(poly, z_base, top, top_texture, sides=CAULK, bottom=CAULK, side_textures=None, detail=False):
    """A vertical prism over the convex polygon `poly` [(x, y),...] from
    z_base up to `top`: a height, or three (x, y, z) points on a sloping top.
    `side_textures` gives a texture per edge (poly[i] to poly[i + 1])."""
    poly, side_textures = _distinct(poly, side_textures)
    if isinstance(top, (int, float)):
        top = ((0, 0, top), (1, 0, top), (0, 1, top))
    planes = [(*top, top_texture), ((0, 0, z_base), (1, 0, z_base), (0, 1, z_base), bottom)]
    n = len(poly)
    for i in range(n):
        (ax, ay), (bx, by) = poly[i], poly[(i + 1) % n]
        texture = side_textures[i] if side_textures else sides
        planes.append(((ax, ay, z_base), (bx, by, z_base), (ax, ay, z_base + 64), texture))
    cx, cy = sum(p[0] for p in poly) / n, sum(p[1] for p in poly) / n
    ztop = _plane_z(top, cx, cy)
    return Brush(planes, (cx, cy, z_base + (ztop - z_base) * 0.25), detail=detail)


def _plane_z(points, x, y):
    """The height at (x, y) of the plane through three points."""
    a, b, c = points
    n = _cross(_sub(b, a), _sub(c, a))
    return a[2] - (n[0] * (x - a[0]) + n[1] * (y - a[1])) / n[2]


def extrude(poly, axis, a0, a1, texture, ends=None, sides=None, detail=False):
    """A horizontal prism: the convex polygon `poly` [(u, z),...] in the
    vertical plane across `axis` ("x": u is y; "y": u is x), from a0 to a1
    along `axis`. `ends` textures both end caps; `sides` gives a texture per
    edge (poly[i] to poly[i + 1]), else `texture` everywhere."""

    def at(along, u, z):
        return (along, u, z) if axis == "x" else (u, along, z)

    poly, sides = _distinct(poly, sides)
    n = len(poly)
    planes = [(at(a0, 0, 0), at(a0, 1, 0), at(a0, 0, 1), ends or texture), (at(a1, 0, 0), at(a1, 1, 0), at(a1, 0, 1), ends or texture)]
    for i in range(n):
        (u0, z0), (u1, z1) = poly[i], poly[(i + 1) % n]
        planes.append((at(a0, u0, z0), at(a0, u1, z1), at(a1, u0, z0), sides[i] if sides else texture))
    cu, cz = sum(p[0] for p in poly) / n, sum(p[1] for p in poly) / n
    return Brush(planes, at((a0 + a1) / 2, cu, cz), detail=detail)


def loft(a, b, texture, ends=None, detail=False):
    """The convex solid between two parallel, similar and like-turned polygons
    a and b [(x, y, z),...], corresponding points in order: a hull section."""
    n = len(a)
    planes = [(a[0], a[1], a[2], ends or texture), (b[0], b[1], b[2], ends or texture)]
    for i in range(n):
        planes.append((a[i], a[(i + 1) % n], b[i], texture))
    inside = tuple(sum(p[k] for p in a + b) / (2 * n) for k in range(3))
    return Brush(planes, inside, detail=detail)


def _distinct(poly, sides=None):
    """A polygon without repeated consecutive corners (an arc meeting its
    spring line), and its per-edge list cut to match."""
    keep = [i for i in range(len(poly)) if any(abs(a - b) > 0.01 for a, b in zip(poly[i], poly[(i + 1) % len(poly)]))]
    return [poly[i] for i in keep], ([sides[i] for i in keep] if sides else None)


@dataclass
class Entity:
    """Brushes are given in world coordinates. With an "origin" key they are
    written relative to it, as q3map2 expects: it moves brushes only for an
    origin brush, and the game draws the model at the origin."""

    classname: str
    keys: dict[str, str] = field(default_factory=dict)
    brushes: list = field(default_factory=list)

    def lines(self):
        yield "{"
        yield f'"classname" "{self.classname}"'
        for key, value in self.keys.items():
            yield f'"{key}" "{value}"'
        offset = tuple(float(v) for v in self.keys["origin"].split()) if "origin" in self.keys else (0, 0, 0)
        for brush in self.brushes:
            yield from brush.lines(offset)
        yield "}"


def write_map(path, entities):
    with open(path, "w", encoding="ascii") as f:
        for entity in entities:
            for line in entity.lines():
                f.write(line + "\n")


def origin(x, y, z):
    return f"{_num(x)} {_num(y)} {_num(z)}"
