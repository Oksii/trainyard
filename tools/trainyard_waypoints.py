"""Make Omni-bot waypoints for a map from its walk grid.

    python3 tools/trainyard_waypoints.py build/trainyard/trainyard.pk3 omnibot

Writes <out>/<map>.way.csv and, for Trainyard, <map>_goals.gm (the posts
around the switch, the carriage and the beacon). The.way.csv is the text form that Omni-bot's own
waypoint_import reads and waypoint_export writes; tools/omnibot_server.py
turns it into the binary.way on a server. Every link is a straight line the
walk grid can follow without a jump, so bots need no jump flags. Only ground a
bot can also walk back from gets waypoints, so none is led into a hole.

Waypoints inside a gate carry the gate's name (gate_<targetname>) and every
link through a gate goes by such a waypoint, so the goal script can close and
open the way with Wp.SetWaypointFlag.
"""
import heapq
import math
import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from claude_map import bsp as bspmod, navgrid, routes

SPACING = 150.0        # walking distance a waypoint covers around itself
DETOUR = 1.35          # a link is added where the graph is this much longer than the walk
# Flag bits, read back from Omni-bot (Wp.SetWaypointFlag, then waypoint_export).
CLOSED, CROUCH = 0x20, 0x40
SOLID = {'generator', 'east_control'}   # stand (or lie wrecked) all round: nobody walks through it
# What the runaway train opens on its way: the walls and blocks it breaks, and its gates.
BROKEN = {'runaway_barricade', 'runaway_wall', 'runaway_wall2', 'runaway_block_a', 'runaway_block_b'}
TRAIN = BROKEN | {'rail_gate_east', 'rail_gate_west', 'wash_gate_west'}
START_CLOSED = {'works_entry', 'wash_entry', 'side_gate'} | TRAIN
# The carriage is walked in until it is blown up. The train's wreck is the way down into the canal, which nobody
# reaches before it lies there.
STANDS = {'carriage', 'wreck_ramp'}
# The gates that are open to walk in each stage, the side ones as a round begins.
STAGES = [{'east_gate', 'carriage'}, {'east_gate', 'carriage', 'works_entry', 'wash_entry'},
          {'east_gate', 'works_entry', 'wash_entry'} | TRAIN]


def gate_of(e):
    """The name of the gate an entity is, or ''."""
    name, kind = e.get('targetname', ''), e.get('classname')
    if not name or name in SOLID or 'hull' in name or not e.get('model', '').startswith('*'):
        return ''
    if name.endswith('_stop'):
        return name.removesuffix('_stop')      # the train's gates: the leaf moves, this is what stops players
    solid = int(e.get('spawnflags', '0')) & 2
    return name if kind == 'func_constructible' or kind == 'script_mover' and solid or name in BROKEN | {'carriage'} else ''


def load(pk3):
    name = Path(pk3).stem
    with zipfile.ZipFile(pk3) as z, tempfile.NamedTemporaryFile(suffix='.bsp') as f:
        f.write(z.read(f'maps/{name}.bsp'))
        f.flush()
        b = bspmod.load(f.name)
        script = z.read(f'maps/{name}.script').decode(errors='replace')
    return name, b, routes.MapRoutes(b, script)


def walk_links(g):
    """Walk, step and drop links of every open node: node -> [(node, cost)]."""
    out = [[] for _ in range(len(g.z))]
    nodes = np.flatnonzero(g.walkable & ~g.blocked)
    for dx, dy in navgrid.DIRS:
        d, c = g.step(nodes, dx, dy, jump=False)
        ok = (d >= 0) & ~g.blocked[d]
        for a, b, w in zip(nodes[ok].tolist(), d[ok].tolist(), c[ok].tolist()):
            out[a].append((b, w))
    return out


def flood(links, sources):
    seen = set(sources)
    stack = list(sources)
    while stack:
        for b, _ in links[stack.pop()]:
            if b not in seen:
                seen.add(b)
                stack.append(b)
    return seen


def spread(links, sources, limit=math.inf):
    """Walking distance, owner and previous node of everything within limit of the sources."""
    dist, owner, prev = {s: 0.0 for s in sources}, {s: s for s in sources}, {}
    heap = [(0.0, s) for s in sources]
    while heap:
        d, n = heapq.heappop(heap)
        if d > dist[n]:
            continue
        for m, w in links[n]:
            e = d+w
            if e <= limit and e < dist.get(m, math.inf):
                dist[m], owner[m], prev[m] = e, owner[n], n
                heapq.heappush(heap, (e, m))
    return dist, owner, prev


def clearance(g, keep, links, cap=4):
    """Cells to the nearest edge of the walkable ground, up to cap."""
    level = {n: 0 if sum(1 for m, _ in links[n] if m in keep) < 8 else cap for n in keep}
    edge = [n for n in keep if level[n] == 0]
    for i in range(1, cap):
        nxt = []
        for n in edge:
            for m, _ in links[n]:
                if m in level and level[m] > i:
                    level[m] = i
                    nxt.append(m)
        edge = nxt
    return level


def line_nodes(g, a, b):
    """Nodes a straight walk from a to b steps on, or None."""
    ax, ay, bx, by = int(g.cell[a]) % g.nx, int(g.cell[a])//g.nx, int(g.cell[b]) % g.nx, int(g.cell[b])//g.nx
    n = max(abs(bx-ax), abs(by-ay))
    out, x, y = [a], ax, ay
    for s in range(1, n+1):
        tx, ty = ax+round((bx-ax)*s/n), ay+round((by-ay)*s/n)
        node = routes._line_step(g, out[-1], tx-x, ty-y)
        if node < 0:
            return None
        out.append(node)
        x, y = tx, ty
    return out if out[-1] == b else None


def waypoints(b, mr):
    named = lambda e: e.get('targetname', '')
    every = frozenset(named(e) for e in b.entities if named(e) and e.get('classname') in
                      {'func_constructible', 'script_mover', 'func_explosive', 'func_static', 'func_door', 'func_door_rotating'}
                      and named(e) not in SOLID | STANDS)
    g = mr.grid(routes.State(team='allies', open=every, built=frozenset(SOLID), closed=frozenset(STANDS)))
    links = walk_links(g)
    back = [[] for _ in links]
    for a, ls in enumerate(links):
        for m, w in ls:
            back[m].append((a, w))
    spawns = [g.nearest(routes.origin_of(e)) for c in ('team_CTF_bluespawn', 'team_CTF_redspawn') for e in mr.entities(c)]
    spawns = [s for s in spawns if s is not None]
    keep = flood(links, spawns[:1]) & flood(back, spawns[:1])
    lost = [s for s in spawns if s not in keep]
    if lost:
        print('spawns outside the connected ground:', [g.position(s).tolist() for s in lost])
    links = [[(m, w) for m, w in ls if m in keep] if a in keep else [] for a, ls in enumerate(links)]
    gates = {}
    for e in b.entities:
        gate = gate_of(e)
        if gate:
            # A thin leaf can stand between two rows of the grid. In the carriage only its floor counts.
            lo, hi = mr.brush_bounds(e)
            lo, hi = (lo+(0, 0, 24), hi) if gate == 'carriage' else (lo-(12, 12, 0), hi+(12, 12, 0))
            for n in g.in_box(lo, hi).tolist():
                if n in keep:
                    gates[n] = gate
    clear = clearance(g, keep, links)
    covered, seeds = set(), []
    for n in sorted(keep, key=lambda n: (-clear[n], n)):
        if n not in covered:
            seeds.append(n)
            covered |= spread(links, [n], SPACING)[0].keys()
    dist, owner, prev = spread(links, seeds)
    pairs = {}
    for a in keep:
        for m, w in links[a]:
            if a in owner and m in owner and owner[a] != owner[m]:
                d = dist[a]+w+dist[m]
                key = (owner[a], owner[m])
                if d < pairs.get(key, (math.inf,))[0]:
                    pairs[key] = (d, a, m)
    graph = {n: {} for n in seeds}

    def join(p, q):
        """Link p to q along a straight walk; by way of a waypoint in any gate between."""
        walk = line_nodes(g, p, q)
        if walk is None:
            return False
        stops, inside = [p], None
        for n in walk[1:-1]:
            gate = gates.get(n)
            if gate and gate != inside and gates.get(p) != gate and gates.get(q) != gate:
                stops.append(n)
            inside = gate
        stops.append(q)
        for x, y in zip(stops, stops[1:]):
            graph.setdefault(x, {})[y] = float(np.linalg.norm(g.position(x)-g.position(y)))
            graph.setdefault(y, {})
        return True

    def walk_in_graph(p, q, limit):
        d, _, _ = spread_graph(p, limit)
        return d.get(q, math.inf)

    def spread_graph(p, limit):
        d, heap = {p: 0.0}, [(0.0, p)]
        while heap:
            e, n = heapq.heappop(heap)
            if e > d[n]:
                continue
            for m, w in graph[n].items():
                if e+w <= limit and e+w < d.get(m, math.inf):
                    d[m] = e+w
                    heapq.heappush(heap, (e+w, m))
        return d, None, None

    left = [(d, key, a, m) for key, (d, a, m) in pairs.items() if not join(*key)]
    bent = 0
    for d, (p, q), a, m in sorted(left):
        if walk_in_graph(p, q, d*DETOUR) < math.inf:
            continue
        first, second = [a], [m]
        while first[-1] in prev:
            first.append(prev[first[-1]])
        while second[-1] in prev:
            second.append(prev[second[-1]])
        path = first[::-1]+second
        # prev runs outward from the seed; the second half is walked inward,
        # which a drop may forbid, so every piece is checked by join.
        i, node = 0, {tuple(np.round(g.position(n), 2)): n for n in path}
        corners = [node[tuple(np.round(c, 2))] for c in routes.smooth(g, path)]
        for x, y in zip(corners, corners[1:]):
            join(x, y)
        bent += 1
    first = spawns[0] if spawns[0] in graph else owner[spawns[0]]
    into = {n: [] for n in graph}
    for n, out in graph.items():
        for m in out:
            into[m].append((n, 1))
    both = flood({n: [(m, 1) for m in out] for n, out in graph.items()}, [first]) & flood(into, [first])
    dropped = len(graph)-len(both)
    graph = {n: {m: w for m, w in out.items() if m in both} for n, out in graph.items() if n in both}
    ids = {n: i+1 for i, n in enumerate(graph)}
    print(f'{len(keep)} grid nodes -> {len(graph)} waypoints, {sum(map(len, graph.values()))} links, '
          f'{bent} bent; {dropped} dropped with no way there and back')
    near = [min(np.linalg.norm(g.position(s)-g.position(n)) for n in graph) for s in spawns]
    print(f'furthest spawn from a waypoint: {max(near):.0f} units')
    for name in sorted(set(gates.values())):
        print(' gate', name, 'waypoints:', sum(gates.get(n) == name for n in graph))
    if 'carriage' in gates.values():
        stages(mr, g, graph, gates)
    rows = []
    for n, out in graph.items():
        x, y, z = g.position(n)
        gate = gates.get(n, '')
        flags = (CROUCH if g.gap[n] < navgrid.STAND_EXTRA else 0) | (CLOSED if gate in START_CLOSED else 0)
        rows.append((ids[n], f'{x:f},{y:f},{z+.125:f}', max(20, min(50, 16*clear[n])), f'{flags:x}',
                     f'gate_{gate}' if gate else '', '', '', ','.join(str(ids[m]) for m in out)))
    return g, graph, rows


# The first stage's starts, the second's and the last's, for each team.
STARTS = [('allies_points', 'axis_points'), ('allies_next', 'axis_next'), ('allies_last', 'axis_last')]


def stages(mr, g, graph, gates):
    """In every stage the open gates must let both teams reach the objective, and not the next one."""
    goals = [np.array(POSTS['ATTACK_'+k][0], float) for k in ('switch', 'carriage', 'beacon')]
    pos = {n: g.position(n) for n in graph}
    near = lambda p, ns: min(ns, key=lambda n: np.linalg.norm(pos[n]-p))
    for i, open_ in enumerate(STAGES):
        free = {n: [(m, 1) for m in out if gates.get(m, '') in open_ | {''}] for n, out in graph.items()}
        for name in STARTS[i]:
            at = [routes.origin_of(e) for c in ('team_CTF_bluespawn', 'team_CTF_redspawn') for e in mr.entities(c) if e.get('targetname') == name]
            assert at, name
            got = flood(free, [near(at[0], graph)])
            reach = [min(np.linalg.norm(pos[n]-q) for n in got) < 200 for q in goals]
            print(f' stage {i+1} {name}: {len(got)} waypoints; switch, carriage, beacon in reach: {reach}')
            assert reach[i] and (i == 2 or not reach[2]), (name, reach)


class Sight:
    """Sight lines against the world's drawn faces."""

    def __init__(self, b):
        t = b.triangles(0)[0]
        self.v, self.e1, self.e2 = t[:, 0], t[:, 1]-t[:, 0], t[:, 2]-t[:, 0]

    def clear(self, a, c):
        d = c-a
        p = np.cross(d, self.e2)
        det = (self.e1*p).sum(1)
        inv = np.where(np.abs(det) > 1e-9, 1/np.where(np.abs(det) > 1e-9, det, 1), 0)
        s = a-self.v
        u = (s*p).sum(1)*inv
        q = np.cross(s, self.e1)
        w, t = (q*d).sum(1)*inv, (self.e2*q).sum(1)*inv
        return not ((inv != 0) & (u >= 0) & (w >= 0) & (u+w <= 1) & (t > .01) & (t < .97)).any()


# Where each team stands about an objective: goal name -> (centre, near, far, how many).
POSTS = {
    'DEFEND_switch': ((392, 150, 230), 150, 900, 8), 'ATTACK_switch': ((392, 150, 230), 250, 1100, 6),
    'DEFEND_beacon': ((-4470, -4110, 80), 100, 1100, 8), 'ATTACK_beacon': ((-4470, -4110, 80), 250, 1300, 6),
    'DEFEND_carriage': ((-3632, -30, 275), 100, 900, 8), 'ATTACK_carriage': ((-3632, -30, 275), 250, 1100, 6),
}


def posts(b, g, graph):
    """Goal entries: waypoints that see an objective, spread around it."""
    sight, out = Sight(b), []
    pos = {n: g.position(n) for n in graph if g.gap[n] >= navgrid.STAND_EXTRA}
    for name, (centre, near, far, count) in POSTS.items():
        centre = np.array(centre, float)
        spots = sorted((np.linalg.norm(p-centre), n) for n, p in pos.items()
                       if near <= np.linalg.norm(p-centre) <= far)
        chosen = []
        # Attackers come from the far end of the ring, defenders hold the near one.
        for _, n in (spots[::-1] if name.startswith('ATTACK') else spots):
            if len(chosen) < count and all(np.linalg.norm(pos[n]-pos[m]) > 260 for m in chosen) \
                    and sight.clear(pos[n]+(0, 0, 40), centre):
                chosen.append(n)
        for i, n in enumerate(chosen, 1):
            aim = centre-pos[n]-(0, 0, 40)
            aim /= np.linalg.norm(aim)
            out.append(f'\t{name}_{i} =\n\t{{\n\t\tAimVectors =\n\t\t{{\n\t\t\tVec3({aim[0]:.3f}, {aim[1]:.3f}, {aim[2]:.3f}),\n'
                       f'\t\t}},\n\t\tPosition = Vec3({pos[n][0]:.3f}, {pos[n][1]:.3f}, {pos[n][2]+.125:.3f}),\n\t}},\n')
        print(name, len(chosen), 'posts')
    return 'global _MG =\n{\n'+''.join(out)+'\tVersion = 1,\n};\n'


def main():
    pk3, out = sys.argv[1], Path(sys.argv[2])
    name, b, mr = load(pk3)
    g, graph, rows = waypoints(b, mr)
    path = out/f'{name}.way.csv'
    path.write_bytes(''.join('\t'.join(map(str, r))+'\r\n' for r in rows).encode())
    print(path)
    if name.startswith('trainyard'):
        (out/f'{name}_goals.gm').write_text(posts(b, g, graph))


if __name__ == '__main__':
    main()
