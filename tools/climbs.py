"""Where a player gets to by jumping, and with one teammate to stand on, that nobody can walk to.

    python3 tools/climbs.py PK3 [--open] [--from x,y,z...]

Finer than the walk grid (claude_map/navgrid.py): 8 units, jumps to every side, strafe jumps up to 420 units/s, and a jump off
a teammate's head. `--open` takes every gate and explosive as gone. Prints each place as an area of its own, largest first, with
the spot the first player came from. Needs gcc."""
import argparse, ctypes, os, subprocess, sys, tempfile, zipfile
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from claude_map import bsp as bspmod, navgrid, routes

MAXI = 24


def library():
    src = ROOT/'claude_map'/'climb.c'
    out = Path(tempfile.gettempdir())/f'climb-{os.getuid()}-{int(src.stat().st_mtime)}.so'
    if not out.exists():
        subprocess.run(['gcc', '-O3', '-march=native', '-ffast-math', '-fopenmp', '-shared', '-fPIC', '-o', out, src, '-lm'], check=True)
    return ctypes.CDLL(str(out))


def extent(planes):
    """The box of a brush: its six axial planes come first."""
    lo, hi = np.full(3, -1e5), np.full(3, 1e5)
    for n, d in ((p[:3], p[3]) for p in planes):
        k = int(np.abs(n).argmax())
        if abs(n[k]) > .99999:
            if n[k] > 0: hi[k] = min(hi[k], d)
            else: lo[k] = max(lo[k], -d)
    return np.concatenate([lo, hi])


def solids(b, script, team, everything):
    """`everything`: True takes every gate and explosive as gone, a list of names only those."""
    mr = routes.MapRoutes(b, script)
    named = lambda cl: frozenset(e['targetname'] for e in b.entities if e.get('classname') in cl and e.get('targetname'))
    state = routes.State(team=team, open=named({'func_explosive', 'script_mover', 'func_static', 'func_door', 'func_door_rotating',
                                                'func_constructible'}) if everything is True else frozenset(everything or ()))
    out = navgrid.brush_solids(b, 0, np.zeros(3))
    solids.world = len(out)           # those after are gates, carriages, things built
    for e in b.entities:
        if e.get('model', '').startswith('*') and routes.is_solid(e, state, mr.hidden):
            out += navgrid.brush_solids(b, int(e['model'][1:]), routes.origin_of(e) if 'origin' in e else np.zeros(3))
    return mr, out


def climbs(pk3, everything=False, starts=None, boosts=1, team='allies', extra=(), without=(), halt=None, shift=0):
    """Rows x, y, feet z, how (1 a start, 2 alone, 3 with a boost), from, index, brush; and the solids.
    `halt(rows, bounds)` says which places nobody goes on from: every row of those is then a direct way in."""
    with zipfile.ZipFile(pk3) as z, tempfile.TemporaryDirectory() as d:
        name = next(n for n in z.namelist() if n.endswith('.bsp'))
        (Path(d)/'m.bsp').write_bytes(z.read(name))
        b = bspmod.load(str(Path(d)/'m.bsp'))
        mr, sol = solids(b, z.read(name[:-3]+'script').decode(errors='replace'), team, everything)
    if len(without):                    # clips an earlier run made: boxes x, y, z, x, y, z
        old = np.array(without)
        keep = [np.abs(old-extent(p)).max(1).min() > .6 for p in sol]
        solids.world = sum(keep[:solids.world])
        sol = [p for p, k in zip(sol, keep) if k]
    sol = sol+list(extra)
    if starts is None:
        starts = [routes.origin_of(e) for c in ('team_CTF_bluespawn', 'team_CTF_redspawn') for e in mr.entities(c)]
    lib = library()
    count = np.array([len(p) for p in sol], np.int32)
    first = np.concatenate([[0], np.cumsum(count)[:-1]]).astype(np.int32)
    planes = np.ascontiguousarray(np.concatenate(sol), np.float64)
    bounds = np.array([extent(p) for p in sol], np.float64)
    m = b.models[0]
    x0, y0 = np.floor(np.array(m.mins[:2])/8)*8-8+shift      # `shift`: a rim of 2 units lies between the places of one grid
    w, h = (int((m.maxs[k]-(x0, y0)[k])/8)+3 for k in (0, 1))
    p = lambda a: a.ctypes.data_as(ctypes.c_void_p)
    lib.build(w, h, ctypes.c_double(x0), ctypes.c_double(y0), len(sol), p(first), p(count), p(planes), p(bounds))
    src = np.ascontiguousarray(np.array(starts, float).reshape(-1, 3))
    def flood(stop):
        mark, came = np.zeros(w*h*MAXI, np.uint8), np.full(w*h*MAXI, -1, np.int32)
        lib.flood(len(src), p(src), p(mark), p(came), boosts, stop)
        out = np.zeros((int((mark > 0).sum()), 7))
        lib.nodes(p(mark), p(came), p(out), len(out))
        return out
    if halt:                            # asked of every floor there is, reached or not: one flood instead of two
        every = np.ones(w*h*MAXI, np.uint8); none = np.full(w*h*MAXI, -1, np.int32)
        out = np.zeros((lib.count(), 7)); lib.nodes(p(every), p(none), p(out), len(out))
        stop = np.zeros(w*h*MAXI, np.uint8)
        stop[out[halt(out, bounds), 5].astype(int)] = 1
        out = flood(p(stop))
        climbs.halted = stop[out[:, 5].astype(int)] > 0
    else: out = flood(None)
    return out, sol, bounds


def chain(rows, r):
    """The way back to the start: list of rows."""
    at = {int(q[5]): k for k, q in enumerate(rows)}
    out = [r]
    while rows[out[-1]][4] >= 0 and len(out) < 60:
        out.append(at[int(rows[out[-1]][4])])
    return out


def near(points, others, xy=40, z=40):
    """Which of the points have one of the others about them."""
    lo = np.minimum(points.min(0), others.min(0))-200
    cell = np.array([16, 16, 16])
    a, b = (((q-lo)//cell).astype(int) for q in (points, others))
    v = np.zeros(np.maximum(a.max(0), b.max(0))+8, bool)
    v[tuple(b.T)] = True
    for axis, n in ((0, round(xy/16)), (1, round(xy/16)), (2, round(z/16))):
        v = np.logical_or.reduce([np.roll(v, k, axis) for k in range(-n, n+1)])
    return v[tuple(a.T)]


def areas(rows, step=18):
    """A label per row: those a step apart belong together."""
    from collections import defaultdict
    at = defaultdict(list)
    for k, (x, y, z) in enumerate(rows[:, :3]):
        at[int(x)//8, int(y)//8].append((k, z))
    label = np.full(len(rows), -1)
    n = 0
    for s in range(len(rows)):
        if label[s] >= 0: continue
        label[s] = n; todo = [s]
        while todo:
            x, y, z = rows[todo.pop(), :3]
            for i in (-1, 0, 1):
                for j in (-1, 0, 1):
                    for k, h in at.get((int(x)//8+i, int(y)//8+j), ()):
                        if label[k] < 0 and abs(h-z) <= step: label[k] = n; todo.append(k)
        n += 1
    return label


if __name__ == '__main__':
    a = argparse.ArgumentParser(); a.add_argument('pk3'); a.add_argument('--open', action='store_true'); a.add_argument('--save')
    a = a.parse_args()
    rows, sol, bounds = climbs(a.pk3, a.open)
    if a.save: np.savez(a.save, rows=rows, bounds=bounds)
    print(len(rows), 'places,', *(f'{int((rows[:, 3] == k).sum())} {t}' for k, t in ((2, 'alone'), (3, 'with a boost'))))
