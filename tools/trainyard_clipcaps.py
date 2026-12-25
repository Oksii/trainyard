"""Cap a Trainyard stage's player clips at what players can reach, so free spectators
(who collide with player clip like players do: ET:Legacy g_active.c gives
them MASK_PLAYERSOLID) are not walled in by clip columns running to the sky
(21 notes).

    python3 tools/trainyard_clipcaps.py build/trainyard/trainyard.pk3

Reads a build made with the clips uncapped (or capped: caps only ever lower
a clip, and an uncapped layout is rebuilt here to get the original clips).
Floods the walk grid (claude_map/navgrid.py) from both teams' spawns, once
with every constructible built and every mover in place, once with every
door, explosive and mover open, and takes the union. For each clip it takes
the highest a player's feet can get near it: a reachable node's origin less
24, plus a jump's rise at that horizontal distance (a strafe jump at
FLIGHT_SPEED, the step-up on landing included), plus one teammate boost. The
cap is MARGIN above that; a clip whose cap is at or below its bottom goes.

Writes layouts/<stage>_clipcaps.json: the caps, and the reach summary that
the stage's reach check holds a new build to.
"""
import json
import sys
import zipfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from claude_map import bsp as bspmod, movement as mv, routes

FLIGHT_SPEED = 520.0   # above the measured 471 ups strafe speed
BOOST = 72.0           # standing on a teammate's head
MARGIN = 16.0
FEET = 24.0            # origin above the feet


def rise(d):
    """Most a jump lifts the feet at horizontal distance d, landing step included."""
    t = d/FLIGHT_SPEED
    apex = mv.JUMP_VELOCITY/mv.GRAVITY
    up = np.where(t <= apex, mv.JUMP_VELOCITY**2/(2*mv.GRAVITY),
                  mv.JUMP_VELOCITY*t-mv.GRAVITY*t*t/2)
    return up+mv.STEPSIZE


def reachable(pk3):
    """World positions (origins) of every node reachable from a spawn."""
    name = Path(pk3).stem
    with zipfile.ZipFile(pk3) as z:
        tmp = Path(pk3).resolve().with_name('clipcaps.bsp')
        tmp.write_bytes(z.read(f'maps/{name}.bsp'))
        script = z.read(f'maps/{name}.script').decode(errors='replace')
    b = bspmod.load(str(tmp))
    mr = routes.MapRoutes(b, script)
    named = lambda classes: frozenset(e['targetname'] for e in b.entities
                                      if e.get('classname') in classes and e.get('targetname'))
    built = named({'func_constructible'})
    shut = named({'func_explosive'}) | named(routes.DOORS)
    every = named({'func_explosive', 'script_mover', 'func_static', 'func_door', 'func_door_rotating',
                   'func_constructible'})
    points = []
    for team in ('allies', 'axis'):
        for state in (routes.State(team=team, open=shut, built=built), routes.State(team=team, open=every)):
            g = mr.grid(state)
            cls = 'team_CTF_bluespawn' if team == 'allies' else 'team_CTF_redspawn'
            src = [g.nearest(routes.origin_of(e)) for e in mr.entities(cls)]
            src = [s for s in src if s is not None]
            seen = np.zeros(len(g.z), bool)
            seen[src] = True
            stack = list(src)
            while stack:
                n = stack.pop()
                for j in range(g.indptr[n], g.indptr[n+1]):
                    d = g.edge_dst[j]
                    if not seen[d]:
                        seen[d] = True
                        stack.append(d)
            idx = np.flatnonzero(seen)
            points.append(np.stack([g.position(n) for n in idx]))
    pts = np.unique(np.round(np.concatenate(points)), axis=0)
    return pts


def summary(pts):
    """What a later build must still reach, exactly: node count per 32-unit band."""
    bands = np.floor(pts[:, 2]/32).astype(int)
    return {'nodes': int(len(pts)), 'max_z': float(pts[:, 2].max()),
            'bands': {str(k): int(v) for k, v in zip(*np.unique(bands, return_counts=True))}}


def out(name):
    return ROOT/'layouts'/f'{name}_clipcaps.json'


def clips():
    from layouts.trainyard import Yard
    Yard.clip_caps = {}
    y = Yard()
    y.build()
    every = y.brushes+[b for e in y.entities for b in getattr(e, 'brushes', [])]
    return [b for b in every if hasattr(b, 'mins') and set(b.textures.values()) == {'common/clip'}]


def key(b):
    return ','.join(f'{v:.1f}' for v in (*b.mins, *b.maxs))


def main():
    name = Path(sys.argv[1]).stem
    pts = reachable(sys.argv[1])
    caps = {}
    for b in clips():
        (x0, y0, z0), (x1, y1, z1) = b.mins, b.maxs
        dx = np.maximum(0, np.maximum(x0-pts[:, 0], pts[:, 0]-x1))
        dy = np.maximum(0, np.maximum(y0-pts[:, 1], pts[:, 1]-y1))
        feet = pts[:, 2]-FEET+rise(np.hypot(dx, dy))+BOOST
        top = float(np.ceil((feet.max()+MARGIN)/8)*8)
        if top < z1:
            caps[key(b)] = top if top > z0 else None
    OUT = out(name)
    OUT.write_text(json.dumps({'reach': summary(pts), 'caps': caps}, indent=1)+'\n')
    lowered = sum(v is not None for v in caps.values())
    print(f'{len(pts)} reachable nodes, max origin {pts[:, 2].max():.0f}; '
          f'{lowered} clips lowered, {len(caps)-lowered} dropped -> {OUT}')


if __name__ == '__main__':
    main()
