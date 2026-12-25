"""Routes between a map's entities, and how long they take.

Generic over the BSP's own entities, so it times claude's builds the same way
it times the reference maps: spawns, flags, delivery triggers, checkpoints,
constructibles and explosives are found by class and named by their
targetname, scriptname or carried-item message.
"""

import fnmatch
import re
from dataclasses import dataclass, field

import numpy as np

from . import mapscript, navgrid, timing

# Brush entities collide through their own brushes unless their class says
# otherwise: triggers and use volumes never block. Constructibles start unbuilt
# and explosives intact; a route's state changes either.
NON_SOLID = {"func_invisible_user"}
DOORS = {"func_door", "func_door_rotating"}
# g_mover.c: script_mover spawnflag SOLID, func_constructible START_BUILT.
SCRIPT_MOVER_SOLID = 2
CONSTRUCTIBLE_START_BUILT = 1
# trigger_hurt this strong is a death pit, so no route may enter it.
LETHAL_DAMAGE = 100
MODEL_REF = re.compile(r"\*\d+")


def slug(text):
    text = re.sub(r"^the\s+", "", text.strip(), flags=re.I)
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def origin_of(ent):
    return np.array([float(v) for v in ent.get("origin", "0 0 0").split()])


def names_of(ent):
    out = {ent.get("targetname"), ent.get("scriptname")}
    if ent.get("classname") in ("team_CTF_redflag", "team_CTF_blueflag"):
        # Carried items go by what the game calls them: the West Radar Parts.
        out.add(slug(ent.get("message", "")))
    if ent.get("model", "").startswith("*"):
        out.add(ent["model"])
    return {n for n in out if n}


@dataclass(frozen=True)
class State:
    """What is open at a route's stage, and which team walks it.

    open: explosives destroyed, movers and statics gone, doors opened for all.
    built: constructibles built. closed: forced solid (a door locked by script).
    Each holds entity names or shell patterns (vaultdoor*).
    """

    team: str = "allies"
    open: frozenset = field(default_factory=frozenset)
    built: frozenset = field(default_factory=frozenset)
    closed: frozenset = field(default_factory=frozenset)


def named(names, patterns):
    # A model reference (*12) is a name, not a pattern.
    return any(n == p or (not MODEL_REF.fullmatch(p) and fnmatch.fnmatchcase(n, p)) for n in names for p in patterns)


def is_solid(ent, state, hidden=frozenset()):
    """Whether the entity blocks state.team; hidden names are gone at round start."""
    cls = ent.get("classname", "")
    names = names_of(ent)
    if named(names, state.closed) or (cls == "func_constructible" and named(names, state.built)):
        return True
    if named(names, state.open) or names & hidden:
        return False
    if cls == "func_constructible":
        return bool(int(ent.get("spawnflags", "0")) & CONSTRUCTIBLE_START_BUILT)
    if cls == "script_mover":
        return bool(int(ent.get("spawnflags", "0")) & SCRIPT_MOVER_SOLID)
    if cls in DOORS:
        allowed = ent.get("allowteams", "").lower()
        return bool(allowed) and state.team not in allowed
    return not cls.startswith("trigger_") and cls not in NON_SOLID


class MapRoutes:
    """A BSP's routes for one state; grids are built per state on demand."""

    def __init__(self, bsp, script=None):
        self.bsp = bsp
        states = mapscript.spawn_states(script) if script else {}
        self.hidden = frozenset(n for n, s in states.items() if s == "invisible")
        defenders = mapscript.defending_team(script) if script else None
        self.attackers = "allies" if defenders != "allies" else "axis"
        self.autospawns = mapscript.autospawns(script) if script else {}
        self._grids = {}

    def entities(self, cls):
        return [e for e in self.bsp.entities if e.get("classname") == cls]

    def brush_bounds(self, ent):
        m = self.bsp.models[int(ent["model"][1:])]
        off = origin_of(ent) if "origin" in ent else np.zeros(3)
        return m.mins + off, m.maxs + off

    def grid(self, state):
        if state in self._grids:
            return self._grids[state]
        solids = navgrid.brush_solids(self.bsp, 0, np.zeros(3))
        for e in self.bsp.entities:
            if e.get("model", "").startswith("*") and is_solid(e, state, self.hidden):
                # Brush entities with an origin key hold their brushes about it.
                off = origin_of(e) if "origin" in e else np.zeros(3)
                solids += navgrid.brush_solids(self.bsp, int(e["model"][1:]), off)
        world = self.bsp.models[0]
        g = navgrid.NavGrid(solids, (world.mins, world.maxs))
        for e in self.entities("trigger_hurt"):
            # Spawnflag 1 is START_OFF; a script hiding it at spawn has the same effect.
            off = int(e.get("spawnflags", "0")) & 1 or names_of(e) & self.hidden or named(names_of(e), state.open)
            if not off and float(e.get("dmg", "5")) >= LETHAL_DAMAGE and "model" in e:
                g.blocked[g.in_box(*self.brush_bounds(e))] = True
        self._grids[state] = g
        return g

    # -- endpoints -----------------------------------------------------------------

    def first_spawns(self, team):
        """The team's spawn points at round start.

        Active spawns (g_team.c: spawnflag 2, STARTACTIVE) nearest the
        objective the script's setautospawn names, or failing that the ones
        the team_WOLF_objective spawnflags mark as default (1 axis, 2 allies).
        """
        cls = "team_CTF_redspawn" if team == "axis" else "team_CTF_bluespawn"
        spawns = [e for e in self.entities(cls) if int(e.get("spawnflags", "0")) & 2 and not names_of(e) & self.hidden]
        objectives = [e for e in self.entities("team_WOLF_objective") if not names_of(e) & self.hidden]
        if not objectives:
            return [origin_of(e) for e in spawns]
        pos = np.array([origin_of(o) for o in objectives])
        nearest = [int(np.argmin(np.linalg.norm(pos - origin_of(e), axis=1))) for e in spawns]
        auto = self.autospawns.get(team, "").lower()
        flag = 1 if team == "axis" else 2
        for home in (
            {i for i, o in enumerate(objectives) if auto and o.get("description", "").lower() == auto},
            {i for i, o in enumerate(objectives) if int(o.get("spawnflags", "0")) & flag},
        ):
            out = [origin_of(e) for e, n in zip(spawns, nearest) if n in home]
            if out:
                return out
        return [origin_of(e) for e in spawns]

    def endpoint(self, spec):
        """Points or a box for an endpoint: 'x,y,z', 'spawn:<team>' or an entity name."""
        if re.fullmatch(r"-?[\d.]+,-?[\d.]+,-?[\d.]+", spec):
            return ("points", [np.array([float(v) for v in spec.split(",")])])
        if spec.startswith("spawn:"):
            return ("points", self.first_spawns(spec.split(":", 1)[1]))
        ents = [e for e in self.bsp.entities if spec in names_of(e)]
        if not ents:
            raise KeyError(f"{self.bsp.name}: no entity named {spec!r}")
        boxes = [self.brush_bounds(e) for e in ents if e.get("model", "").startswith("*")]
        if boxes:
            return ("box", boxes)
        return ("points", [origin_of(e) for e in ents])

    def nodes(self, grid, spec):
        kind, items = self.endpoint(spec)
        if kind == "box":
            found = np.concatenate([grid.in_box(lo, hi) for lo, hi in items])
        else:
            # Wide enough to reach the floor under an objective's origin.
            found = [grid.nearest(p, radius=192.0) for p in items]
            found = np.array([n for n in found if n is not None], int)
        found = found[~grid.blocked[found]] if len(found) else found
        if not len(found):
            raise LookupError(f"{self.bsp.name}: {spec!r} is not on walkable ground")
        return found

    # -- routes ------------------------------------------------------------------

    def route(self, start, end, state=State()):
        grid = self.grid(state)
        path = grid.search(self.nodes(grid, start), self.nodes(grid, end))
        if path is None:
            return None
        return Route(start, end, smooth(grid, path))


@dataclass
class Route:
    start: str
    end: str
    points: np.ndarray  # (n, 3) origins along the path

    @property
    def length(self):
        return float(np.linalg.norm(np.diff(self.points, axis=0), axis=1).sum())

    @property
    def run_time(self):
        return timing.run_time(self.points)

    @property
    def strafe_time(self):
        return timing.strafe_time(self.points)


def smooth(grid, path):
    """Pull the grid path taut: drop every corner a straight walk can skip."""
    pts = [grid.position(path[0])]
    i = 0
    while i < len(path) - 1:
        j = i + 1
        # Grow the straight stretch while it stays walkable; probing in
        # doubling steps then backing off keeps long open runs cheap.
        k = 1
        while i + k < len(path) and straight(grid, path[i], path[i + k]):
            j = i + k
            k *= 2
        lo, hi = j, min(i + k, len(path) - 1)
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if straight(grid, path[i], path[mid]):
                lo = mid
            else:
                hi = mid
        j = lo
        pts.append(grid.position(path[j]))
        i = j
    return np.array(pts)


def straight(grid, a, b):
    """Whether walking the straight line from node a to node b follows the grid's moves."""
    ca, cb = int(grid.cell[a]), int(grid.cell[b])
    ax, ay = ca % grid.nx, ca // grid.nx
    bx, by = cb % grid.nx, cb // grid.nx
    n = max(abs(bx - ax), abs(by - ay))
    node = a
    x, y = ax, ay
    for s in range(1, n + 1):
        tx = ax + round((bx - ax) * s / n)
        ty = ay + round((by - ay) * s / n)
        node = _line_step(grid, node, tx - x, ty - y)
        if node < 0:
            return False
        x, y = tx, ty
    return node == b


def _line_step(grid, node, dx, dy):
    """The node a straight line reaches one cell on, or -1.

    A diagonal step must clear both cells beside it, so a line along a
    diagonal wall would fail at every cell; a line passing the corner needs
    only one, so it may go round by either.
    """
    for moves in [((dx, dy),)] + ([((dx, 0), (0, dy)), ((0, dy), (dx, 0))] if dx and dy else []):
        n = node
        for mx, my in moves:
            n = int(grid.step(np.array([n]), mx, my, jump=False)[0][0])
            if n < 0 or grid.blocked[n]:
                break
        else:
            return n
    return -1
