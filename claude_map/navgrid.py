"""A walkable grid built from a BSP's collision, and path search over it.

The player is a box, so collision is done in origin space: every solid is
grown by the player's hull (the Minkowski sum the game's own box traces use,
helped by the axial bevel planes q3map2 writes into every brush), and the
player's origin is then a point. Each grid column holds the free height
intervals above solid tops; a walkable top is a node. Edges follow the game's
step, jump and safe-drop rules from movement.py, plus jumps over railings and
holes.
"""

import heapq
import math

import numpy as np

from . import movement as mv
from .bsp import CONTENTS_PLAYERCLIP, CONTENTS_SOLID, SURF_NONSOLID

CELL = 16.0
# Box for growing solids: the crouched hull, so crouch-only gaps stay in the
# grid; a node whose headroom is under STAND_EXTRA is crouch-only.
GROW_MINS = np.array(mv.HULL_MINS)
GROW_MAXS = np.array(mv.HULL_MAXS[:2] + (mv.CROUCH_MAXS_Z,))
STAND_EXTRA = mv.HULL_MAXS[2] - mv.CROUCH_MAXS_Z
# Patch facets become slabs this thick: the game collides with both sides.
PATCH_THICKNESS = 2.0
# Heights live in keys as cell * Z_SPAN + (z + Z_OFFSET).
Z_OFFSET = 65536.0
Z_SPAN = 2 * Z_OFFSET
# Path length a jump must save before the search takes it over walking:
# jumping breaks a run's rhythm, so a near-equal walk is the likelier route.
JUMP_COST = 4 * CELL
# A running jump's apex, and how far it carries: 0.675 s in the air at run speed
# covers about 170 units, so it clears a few cells.
APEX = mv.JUMP_VELOCITY**2 / (2 * mv.GRAVITY)
VAULT_CELLS = 6
DIRS = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]


def brush_solids(bsp, model, offset):
    """The model's player-blocking brushes and patches as plane sets."""
    m = bsp.models[model]
    out = []
    for b in range(m.first_brush, m.first_brush + m.num_brushes):
        if not bsp.shader_contents[bsp.brush_shader[b]] & (CONTENTS_SOLID | CONTENTS_PLAYERCLIP):
            continue
        planes = bsp.brush_planes(b).copy()
        planes[:, 3] += planes[:, :3] @ offset
        out.append(planes)
    for p in bsp.model_patches(model):
        if not bsp.shader_contents[p.shader] & (CONTENTS_SOLID | CONTENTS_PLAYERCLIP):
            continue
        if bsp.shader_surface[p.shader] & SURF_NONSOLID:
            continue
        out.extend(patch_slabs(p.points + offset))
    return out


def patch_slabs(ctrl):
    """Approximate a patch's collision by thin slabs over a tessellation."""
    h, w, _ = ctrl.shape
    rows = []
    for j in range(0, h - 2, 2):
        for i in range(0, w - 2, 2):
            rows.append(_tessellate(ctrl[j : j + 3, i : i + 3]))
    slabs = []
    for grid in rows:
        n = grid.shape[0] - 1
        for j in range(n):
            for i in range(n):
                a, b, c, d = grid[j, i], grid[j, i + 1], grid[j + 1, i + 1], grid[j + 1, i]
                for tri in ((a, b, c), (a, c, d)):
                    s = _slab(*tri)
                    if s is not None:
                        slabs.append(s)
    return slabs


def _tessellate(cp):
    # Finer for bigger patches, so a long ramp keeps its shape.
    size = max(np.linalg.norm(cp[0, 0] - cp[2, 2]), np.linalg.norm(cp[0, 2] - cp[2, 0]))
    steps = int(min(4, max(1, math.ceil(size / 128))))
    t = np.linspace(0, 1, steps + 1)
    basis = np.stack([(1 - t) ** 2, 2 * t * (1 - t), t**2], axis=1)
    return np.einsum("ja,ib,abk->jik", basis, basis, cp)


def _slab(a, b, c):
    n = np.cross(b - a, c - a)
    length = np.linalg.norm(n)
    if length < 1e-3:
        return None
    n /= length
    half = PATCH_THICKNESS / 2
    planes = [np.append(n, n @ a + half), np.append(-n, -(n @ a) + half)]
    centre = (a + b + c) / 3
    for p, q in ((a, b), (b, c), (c, a)):
        e = np.cross(q - p, n)
        el = np.linalg.norm(e)
        if el < 1e-6:
            return None
        e /= el
        if e @ (centre - p) > 0:
            e = -e
        planes.append(np.append(e, e @ p))
    pts = np.array([a, b, c])
    lo, hi = pts.min(0) - half, pts.max(0) + half
    for axis in range(3):
        u = np.zeros(3)
        u[axis] = 1
        planes.append(np.append(u, hi[axis]))
        planes.append(np.append(-u, -lo[axis]))
    return np.array(planes)


def grow(planes):
    """Push each plane out by the hull, so the origin stands for the box."""
    n = planes[:, :3]
    reach = np.where(n > 0, n * GROW_MINS, n * GROW_MAXS).sum(axis=1)
    out = planes.copy()
    out[:, 3] -= reach
    return out


class NavGrid:
    def __init__(self, solids, bounds):
        lo, hi = bounds
        self.x0 = math.floor(lo[0] / CELL) * CELL
        self.y0 = math.floor(lo[1] / CELL) * CELL
        self.nx = int((hi[0] - self.x0) / CELL) + 2
        self.ny = int((hi[1] - self.y0) / CELL) + 2
        self._build_columns(solids)
        self._build_edges()

    # -- columns ---------------------------------------------------------------

    def _build_columns(self, solids):
        cells, bottoms, tops, top_nz = [], [], [], []
        for planes in solids:
            g = grow(planes)
            span = self._xy_span(g)
            if span is None:
                continue
            (ix0, ix1), (iy0, iy1) = span
            xs = self.x0 + np.arange(ix0, ix1 + 1) * CELL
            ys = self.y0 + np.arange(iy0, iy1 + 1) * CELL
            X, Y = (a.ravel() for a in np.meshgrid(xs, ys))
            nx, ny, nz, d = g.T
            rest = d[:, None] - nx[:, None] * X - ny[:, None] * Y
            flat = np.abs(nz) < 1e-6
            inside = (rest[flat] > 0.1).all(axis=0)
            up, down = nz > 1e-6, nz < -1e-6
            if not up.any() or not down.any():
                continue
            zup = rest[up] / nz[up, None]
            k = zup.argmin(axis=0)
            top = zup[k, np.arange(zup.shape[1])]
            bottom = (rest[down] / nz[down, None]).max(axis=0)
            ok = inside & (top > bottom)
            if not ok.any():
                continue
            ci = np.round((Y - self.y0) / CELL).astype(np.int64) * self.nx + np.round((X - self.x0) / CELL).astype(np.int64)
            cells.append(ci[ok])
            bottoms.append(bottom[ok])
            tops.append(top[ok])
            top_nz.append(nz[up][k][ok])
        cell = np.concatenate(cells)
        bottom = np.clip(np.concatenate(bottoms), -Z_OFFSET + 1, Z_OFFSET - 1)
        top = np.clip(np.concatenate(tops), -Z_OFFSET + 1, Z_OFFSET - 1)
        nzs = np.concatenate(top_nz)

        order = np.lexsort((bottom, cell))
        cell, bottom, top, nzs = cell[order], bottom[order], top[order], nzs[order]
        # Merge overlapping intervals per column: a running max of tops keyed by
        # cell, so earlier columns never leak into later ones.
        run = np.maximum.accumulate(cell * Z_SPAN + top + Z_OFFSET) - cell * Z_SPAN - Z_OFFSET
        new = np.ones(len(cell), bool)
        new[1:] = (cell[1:] != cell[:-1]) | (bottom[1:] > run[:-1] + 0.5)
        group = np.cumsum(new) - 1
        starts = np.flatnonzero(new)
        g_cell = cell[starts]
        g_bottom = bottom[starts]
        ends = np.append(starts[1:], len(cell)) - 1
        g_top = run[ends]
        # The surface a merged top stands on is the interval that reaches it.
        last = np.lexsort((nzs, top, group))
        last = last[np.append(np.flatnonzero(np.diff(group[last])), len(last) - 1)]
        g_nz = nzs[last]

        nxt_same = np.append(g_cell[1:] == g_cell[:-1], False)
        gap = np.where(nxt_same, np.append(g_bottom[1:], 0) - g_top, np.inf)
        # Every free interval is kept, so a jump can pass over a slope too steep
        # to stand on; only walkable ones are stood on.
        keep = gap > 1
        self.cell = g_cell[keep]
        self.z = g_top[keep]
        self.gap = gap[keep]
        # The upward normal of each floor: under 1 on a slope, 1 on a stair tread.
        self.nz = g_nz[keep]
        self.walkable = self.nz >= mv.MIN_WALK_NORMAL
        self.key = self.cell * Z_SPAN + self.z + Z_OFFSET
        # Nodes no route may enter, such as a death pit's trigger_hurt.
        self.blocked = np.zeros(len(self.z), bool)

    def _xy_span(self, g):
        def bound(axis, sign):
            hit = (np.abs(g[:, axis] - sign) < 1e-6) & (np.abs(g[:, :3]).sum(axis=1) - 1 < 1e-6)
            return sign * g[hit, 3].min() if hit.any() else None

        xmax, xmin, ymax, ymin = bound(0, 1), bound(0, -1), bound(1, 1), bound(1, -1)
        if None in (xmax, xmin, ymax, ymin):
            return None
        ix0 = max(0, math.ceil((xmin - self.x0) / CELL))
        ix1 = min(self.nx - 1, math.floor((xmax - self.x0) / CELL))
        iy0 = max(0, math.ceil((ymin - self.y0) / CELL))
        iy1 = min(self.ny - 1, math.floor((ymax - self.y0) / CELL))
        if ix1 < ix0 or iy1 < iy0:
            return None
        return (ix0, ix1), (iy0, iy1)

    # -- queries -----------------------------------------------------------------

    def position(self, n):
        c = self.cell[n]
        return np.array([self.x0 + (c % self.nx) * CELL, self.y0 + (c // self.nx) * CELL, self.z[n]])

    def floor_below(self, cell, zmax):
        """Index of the highest node in cell at or below zmax, or -1."""
        cell, zmax = np.asarray(cell), np.asarray(zmax)
        j = np.searchsorted(self.key, cell * Z_SPAN + zmax + Z_OFFSET, side="right") - 1
        j = np.clip(j, 0, len(self.key) - 1)
        return np.where((self.cell[j] == cell) & (self.z[j] <= zmax), j, -1)

    def region(self, cell, z):
        """Index of the node whose free interval holds height z in cell, or -1."""
        j = self.floor_below(cell, z)
        return np.where((j >= 0) & (self.z[j] + self.gap[j] > z), j, -1)

    def _neighbour(self, cell, dx, dy):
        ix, iy = cell % self.nx + dx, cell // self.nx + dy
        ok = (ix >= 0) & (ix < self.nx) & (iy >= 0) & (iy < self.ny)
        return np.where(ok, iy * self.nx + ix, -1)

    def step(self, nodes, dx, dy, jump=True):
        """Where a move by one cell from each node lands, and its cost; -1 where it cannot."""
        z, gap = self.z[nodes], self.gap[nodes]
        to_cell = self._neighbour(self.cell[nodes], dx, dy)
        # Walk, step up or drop: the highest floor in the next column a step
        # above the player or lower, if the player fits there at both heights.
        dst = self.floor_below(to_cell, z + mv.STEPSIZE)
        dz = self.z[dst] - z
        ok = (dst >= 0) & (to_cell >= 0) & self.walkable[dst]
        ok &= np.where(dz > 0, dz < gap, self.z[dst] + self.gap[dst] > z)
        ok &= -dz <= mv.SAFE_DROP
        cost = np.full(len(nodes), np.inf)
        flat = CELL * math.hypot(dx, dy)
        cost[ok] = np.hypot(flat, np.maximum(dz[ok], 0))
        if jump:
            up = self.floor_below(to_cell, z + mv.JUMP_UP)
            jz = self.z[up] - z
            jok = ~ok & (to_cell >= 0) & (up >= 0) & self.walkable[up] & (jz > mv.STEPSIZE) & (jz < gap)
            dst = np.where(jok, up, dst)
            cost[jok] = flat + JUMP_COST
            ok |= jok
        if dx and dy:
            # No cutting a wall's corner: both orthogonal cells must be free at
            # the height the move passes through.
            h = np.maximum(z, self.z[dst])
            for ox, oy in ((dx, 0), (0, dy)):
                side = self._neighbour(self.cell[nodes], ox, oy)
                ok &= (side >= 0) & (self.region(side, h) >= 0)
        crouch = (self.gap[dst] < STAND_EXTRA) | (gap < STAND_EXTRA)
        cost = np.where(crouch, cost * mv.RUN_SPEED / mv.CROUCH_SPEED, cost)
        return np.where(ok, dst, -1), np.where(ok, cost, np.inf)

    def vault(self, nodes, dx, dy, k):
        """Jump k cells over a railing or a hole, landing no higher than a step.

        The player rises to the jump's apex, so every column passed over must
        be free at that height, and the landing is the floor below it.
        """
        z, gap = self.z[nodes], self.gap[nodes]
        h = z + APEX
        ok = gap > APEX
        for i in range(1, k + 1):
            cell = self._neighbour(self.cell[nodes], dx * i, dy * i)
            ok &= (cell >= 0) & (self.region(cell, h) >= 0)
            if dx and dy:
                for ox, oy in ((dx * i, dy * (i - 1)), (dx * (i - 1), dy * i)):
                    side = self._neighbour(self.cell[nodes], ox, oy)
                    ok &= (side >= 0) & (self.region(side, h) >= 0)
        dst = self.region(cell, h)
        dz = self.z[dst] - z
        ok &= (dst >= 0) & self.walkable[dst] & (dz <= mv.STEPSIZE) & (-dz <= mv.SAFE_DROP)
        cost = CELL * k * math.hypot(dx, dy) + JUMP_COST
        return np.where(ok, dst, -1), np.where(ok, cost, np.inf)

    def _build_edges(self):
        n = len(self.z)
        nodes = np.flatnonzero(self.walkable)
        src, dst, cost = [], [], []
        for dx, dy in DIRS:
            d, c = self.step(nodes, dx, dy)
            ok = d >= 0
            src.append(nodes[ok])
            dst.append(d[ok])
            cost.append(c[ok])
            # Where walking on is blocked or falls into a hole, try jumping over.
            todo = nodes[~ok | (self.z[d] < self.z[nodes] - mv.STEPSIZE)]
            for k in range(2, VAULT_CELLS + 1):
                d, c = self.vault(todo, dx, dy, k)
                ok = d >= 0
                src.append(todo[ok])
                dst.append(d[ok])
                cost.append(c[ok])
                todo = todo[~ok]
        src, dst, cost = np.concatenate(src), np.concatenate(dst), np.concatenate(cost)
        order = np.argsort(src, kind="stable")
        self.edge_dst = dst[order].tolist()
        self.edge_cost = cost[order].tolist()
        self.indptr = np.searchsorted(src[order], np.arange(n + 1)).tolist()

    def nearest(self, point, radius=96.0):
        """The open node nearest a point, within radius; None if there is none."""
        p = np.asarray(point, float)
        r = int(math.ceil(radius / CELL))
        cx = round((p[0] - self.x0) / CELL)
        cy = round((p[1] - self.y0) / CELL)
        best, best_d = None, radius
        for iy in range(cy - r, cy + r + 1):
            for ix in range(cx - r, cx + r + 1):
                if not (0 <= ix < self.nx and 0 <= iy < self.ny):
                    continue
                c = iy * self.nx + ix
                lo = np.searchsorted(self.key, c * Z_SPAN)
                hi = np.searchsorted(self.key, (c + 1) * Z_SPAN)
                for j in range(lo, hi):
                    if not self.walkable[j] or self.blocked[j]:
                        continue
                    d = np.linalg.norm(self.position(j) - p)
                    if d < best_d:
                        best, best_d = j, d
        return best

    def in_box(self, lo, hi):
        """Nodes where the standing hull touches the box lo..hi."""
        lo, hi = np.asarray(lo, float), np.asarray(hi, float)
        ix = self.cell % self.nx
        iy = self.cell // self.nx
        x = self.x0 + ix * CELL
        y = self.y0 + iy * CELL
        return np.flatnonzero(
            self.walkable
            & (x + mv.HULL_MAXS[0] >= lo[0]) & (x + mv.HULL_MINS[0] <= hi[0])
            & (y + mv.HULL_MAXS[1] >= lo[1]) & (y + mv.HULL_MINS[1] <= hi[1])
            & (self.z + mv.HULL_MAXS[2] >= lo[2]) & (self.z + mv.HULL_MINS[2] <= hi[2])
        )

    # -- search ------------------------------------------------------------------

    def search(self, sources, goals):
        """Cheapest path from any source node to any goal node, as a node list."""
        avoid = set(np.flatnonzero(self.blocked).tolist())
        goals = np.asarray(sorted(set(int(g) for g in goals)))
        if not len(goals):
            return None
        goal_set = set(goals.tolist())
        gpos = np.stack([self.position(g) for g in goals])
        glo, ghi = gpos.min(0), gpos.max(0)
        xs = self.x0 + (self.cell % self.nx) * CELL
        ys = self.y0 + (self.cell // self.nx) * CELL

        def h(n):
            # Distance to the goals' bounding box: never more than the true cost.
            dx = max(glo[0] - xs[n], 0, xs[n] - ghi[0])
            dy = max(glo[1] - ys[n], 0, ys[n] - ghi[1])
            return math.hypot(dx, dy)

        indptr, edst, ecost = self.indptr, self.edge_dst, self.edge_cost
        best = {}
        prev = {}
        heap = []
        for s in sources:
            s = int(s)
            best[s] = 0.0
            prev[s] = -1
            heapq.heappush(heap, (h(s), 0.0, s))
        while heap:
            _, g, u = heapq.heappop(heap)
            if g > best[u]:
                continue
            if u in goal_set:
                path = []
                while u != -1:
                    path.append(u)
                    u = prev[u]
                return path[::-1]
            for k in range(indptr[u], indptr[u + 1]):
                v = edst[k]
                if v in avoid:
                    continue
                ng = g + ecost[k]
                if ng < best.get(v, math.inf):
                    best[v] = ng
                    prev[v] = u
                    heapq.heappush(heap, (ng + h(v), ng, v))
        return None
