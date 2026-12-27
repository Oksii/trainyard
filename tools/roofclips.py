"""No longer used to set clips: see layouts/trainyard_handclips.py and tools/clipspots.py.

Close the ways up to the roofs, and no more. A ledge one gets onto at a wall (a sill, a lamp, a pipe's collar) gets a slope
too steep to stand on. A roof that one jump off a teammate still reaches gets a low lip at that spot. Bullets pass.

    python3 tools/roofclips.py PK3 [--to FILE] [--go-on FILE] [--built] # writes layouts/NAME_roofclips.json; then build again

Huts, crates, beams and the fallen wagons stay free to climb: they lead nowhere, and where one leads
onto a roof the roof is closed. It repeats until nothing is left. A clip that would stand in walked ground is not made, and
named. `--built`: the build has the pieces already, add only what is missing. Else the clips of an earlier run are taken out of the build first, and the layout's own high ones are cut down."""
import json, sys, zipfile
from collections import defaultdict
from itertools import combinations
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'tools')]
import climbs, trainyard_clipcaps as caps
from layouts.trainyard import OVER_GATES

LEAST = 40            # places of 8 x 8 units on one surface; less is a sill or a pipe
BROAD = 64            # what is narrower is a beam or a rail, no roof
HUT = 480             # a roof no longer than this, on its own, is a hut
DEPTH = 44            # a ledge is no deeper than this
HIGH = 230            # so far over the ground there is nothing to play on, however narrow
TALL = 96             # a lip higher than this is not made: the foothold one jumps from is closed instead
OPEN = 330            # clips of the layout that reach higher are cut down to what is needed
# x, y, x, y, top: the fallen wagons, and the shed by the way to stage 2: the user asked why those were shut.
FREE = [(-7400, -2520, -6200, -1600, 330), (800, -1990, 1195, -1670, 350)]
# The fenced transformer yard: closed at its walls, so nothing is needed inside.
BARE = [(-2560, 240, -1984, 1130, 0)]
# Roofs near walked ground that are no place to be: x, y, x, y, lowest z.
SHUT = [(-2800, -650, -2150, -335, 436), (-1390, -2660, -1080, -2180, 400), (-1390, -5230, -1340, -2640, 430),
        (-4210, -1270, -2690, -590, 436), (-6035, -1265, -4195, -1010, 420)]
# Never a clip in here: the lamp and the broken window one jumps through on purpose. x, y, z, x, y, z.
KEEP = [(-5570, -3500, 20, -5460, -3400, 180), (-5340, -3670, 40, -5150, -3480, 230)]
# What the build has and the source not any more: the contact wires, now walked through.
GONE = [] if '--built' in sys.argv else [(x, y, 396, X, Y, 398) for x, X, w in ((-2010, 2280, 3), (-5064, -2010, 2.4)) for y in (-180, -30, 120) for Y, y in ((y, y-w),)]
# What the source has and the build does not yet: boxes.
AHEAD = [] if '--built' in sys.argv else [(498, 2537, 0, 1122, 2580, 760), (-132, -4920, 0, 492, -4877, 760), *OVER_GATES]


def box(q):
    e = np.eye(3)
    return np.array([[*s*e[k], v] for k in range(3) for s, v in ((1, q[3+k]), (-1, -q[k]))], float)


def corners(planes):
    m = planes[np.array(list(combinations(range(len(planes)), 3)))]
    m = m[np.abs(np.linalg.det(m[:, :, :3])) > 1e-4]
    if not len(m): return np.zeros((0, 3))
    x = np.linalg.solve(m[:, :, :3], m[:, :, 3:])[:, :, 0]
    x = x[(x@planes[:, :3].T <= planes[:, 3]+.05).all(1)]
    return x[np.unique(np.round(x/.1), axis=0, return_index=True)[1]] if len(x) else x


def fields(R, walked):
    """How high walked ground lies about each place: within 64 units, else within 112; and within 112."""
    lo = np.minimum(R[:, :2].min(0), walked[:, :2].min(0))-256
    ij = lambda q: tuple(((q[:, :2]-lo)//16).astype(int).T)
    top = np.full(tuple(((np.maximum(R[:, :2].max(0), walked[:, :2].max(0))-lo)//16).astype(int)+20), -1e4)
    np.maximum.at(top, ij(walked), walked[:, 2])
    i = ij(R)
    near, far = grow(top, 4)[i], grow(top, 7)[i]
    return np.where(near > -9e3, near, far), far


def grow(a, n):
    for ax in (0, 1): a = np.maximum.reduce([np.roll(a, k, ax) for k in range(-n, n+1)])
    return a


def islands(cells):
    """The extent of the patch each cell of a mask belongs to, by handing the box on to the neighbours."""
    i, j = np.indices(cells.shape); far = 10**6
    box_ = [np.where(cells, v, -far) for v in (i, -i, j, -j)]
    for _ in range(HUT//8+8):                               # further than that and it is no hut
        box_ = [np.where(cells, grow(v, 1), -far) for v in box_]
    return np.maximum(box_[0]+box_[1], box_[2]+box_[3])*8


def out_of_play(R, walked, B):
    """Roofs and what lies outside the map. Not the narrow beams over the play area, not a hut or a shed on its own, and not
    the fallen wagons: those stay free, and what one could get to from them is closed instead."""
    on = R[:, 6].astype(int)
    width = np.minimum(B[:, 3]-B[:, 0], B[:, 4]-B[:, 1])[on]
    near, far = fields(R, walked)
    beyond = (far < -9e3) & (R[:, 2] > -60)
    roof = (near > -9e3) & (R[:, 2] > near+130)
    broad = (beyond | roof) & (width >= BROAD)
    broad &= np.bincount(on[broad], minlength=len(B))[on] >= LEAST
    lo = R[:, :2].min(0)-64; c = tuple(((R[:, :2]-lo)//8).astype(int).T)
    shape = tuple(int(v)+20 for v in (R[:, :2].max(0)-lo)//8)
    mask = np.zeros(shape, bool); mask[tuple(v[broad] for v in c)] = True
    hut = (islands(grow(mask.astype(np.int8), 2) > 0)[c] <= HUT) & (near > -9e3) & (R[:, 2] < near+260)
    broad &= ~hut
    # the parapets, ridges and eaves belong to their roof
    high = np.full(shape, 1e5); np.minimum.at(high, tuple(v[broad] for v in c), R[broad, 2])
    trim = (beyond | roof) & (R[:, 2] >= -grow(-high, 5)[c]-24)
    return (broad | trim | beyond | (near > -9e3) & (R[:, 2] > near+HIGH)) & ~free(R) | shut(R)


def free(R):
    return np.logical_or.reduce([(R[:, 0] > x) & (R[:, 0] < X) & (R[:, 1] > y) & (R[:, 1] < Y) & (R[:, 2] < z) for x, y, X, Y, z in FREE])


def shut(R):
    return np.logical_or.reduce([(R[:, 0] > x) & (R[:, 0] < X) & (R[:, 1] > y) & (R[:, 1] < Y) & (R[:, 2] >= z) for x, y, X, Y, z in SHUT])


def whole(p):
    """The piece with the sides of its box, as the engine has it: a slanted one without them is wider in the search than in the
    game. None if nothing is left of it."""
    c = corners(p)
    if len(c) < 4 or np.ptp(c, 0).min() < 1: return None
    return np.vstack([p, box([*c.min(0), *c.max(0)])])


def boxed(p, q):
    return np.vstack([p, box(q)])


def inside(P, sol, B, skip):
    """Which points lie in a solid other than `skip`."""
    out = np.zeros(len(P), bool)
    for i in np.flatnonzero(((B[:, :3] <= P.max(0)) & (B[:, 3:] >= P.min(0))).all(1)):
        if i != skip: out |= (P@sol[i][:, :3].T <= sol[i][:, 3]+.01).all(1)
    return out


def slope(n, out, top):
    """The plane that rises from the edge at `out` along -n."""
    q = np.array([-.8*n[0], -.8*n[1], .6, 0]); q[3] = q[:3]@(n[:3]*out+[0, 0, top])
    return q


def wedge(b, sol, B, deep=16):
    """A ledge at a wall gets a slope on top, too steep to stand on, from its outer edge and a little into the
    wall: a player's box rests on a tip that stands clear, however steep. None if it is no ledge."""
    p = sol[b]; c = corners(p)
    if len(c) < 4: return None
    top = c[:, 2].max(); best = None; sides = p[np.abs(p[:, 2]) < .01]
    for n in sides:
        s = c@n[:3]; depth = np.ptp(s)
        if not 1 < depth <= DEPTH: continue
        side = c[s > s.max()-.1]; mid = side.mean(0); along = np.array([-n[1], n[0], 0]); half = np.ptp(side@along)/2
        P = np.array([mid*[1, 1, 0]+[0, 0, top+h]+along*half*f+n[:3]*3 for f in (-.7, 0, .7) for h in (6, depth*1.2)])
        hit = inside(P, sol, B, b).mean()
        if hit >= .6 and (best is None or hit > best[0]): best = (hit, n, s.min())
    if best is None: return None
    _, n, out = best
    sides = np.where((np.abs(sides-n).max(1) < 1e-6)[:, None], n+[0, 0, 0, deep], sides)
    return whole(np.vstack([sides, [0, 0, -1, -top], slope(n, out, top)]))


def rise(d, speed):
    t = d/speed
    return np.where(t <= 270/800, 270**2/1600, 270*t-400*t*t)


def kept(p):
    """Would the piece touch what must stay as it is?"""
    c = corners(p)
    return len(c) > 3 and any((c.min(0) < q[3:]).all() and (c.max(0) > q[:3]).all() for q in map(np.array, KEEP))


def cuts(pk3, feet, mine):
    """The layout's own high clips, from the uncut layout: {box: new top, or None for gone}."""
    from claude_map import bsp as bspmod
    b = bspmod.Bsp(zipfile.ZipFile(pk3).read(f'maps/{pk3.stem}.bsp'), pk3.stem); out = {}
    mine = np.array(mine)
    for i in range(len(b.brush_shader)):
        k = b.shader_contents[b.brush_shader[i]]
        if not k & 0x10000 or k & 1: continue
        e = climbs.extent(b.brush_planes(i))
        if len(mine) and np.abs(mine-e).max(1).min() < .6 or e[5] <= OPEN or kept(box(e)): continue
        d = np.maximum(0, np.maximum(e[:2]-feet[:, :2], feet[:, :2]-e[3:5])).max(1)
        at = feet[d < 200, 2]
        need = float(np.ceil((at.max()+160)/8)*8) if len(at) else -1e4
        if need >= e[5]: continue
        out[','.join(f'{v:.0f}' for v in e)] = None if need <= e[2]+8 or e[2] > OPEN-40 else need
    return out


def edges(R, entry, par):
    """Of the places landed on, those where the way there first comes over the edge: a clip there stops the others too."""
    k = np.flatnonzero(entry); to, frm = R[k, :3], R[par[k], :3]
    lo = R[:, :2].min(0)-64
    high = np.full(tuple(((R[:, :2].max(0)-lo)//8).astype(int)+10), -1e4)
    c = ((to[:, :2]-lo)//8).astype(int); np.maximum.at(high, tuple(c.T), to[:, 2])
    way = to[:, :2]-frm[:, :2]; far = np.hypot(*way.T)
    first = np.ones(len(k), bool)
    for d in range(8, 480, 8):                              # back from the landing towards the jump
        on = far > d+24
        if not on.any(): break
        at = to[on, :2]-way[on]*((d+16)/far[on])[:, None]
        first[on] &= np.abs(high[tuple(((at-lo)//8).astype(int).T)]-to[on, 2]) > 72
    return k[first]


def spots(at):
    """Boxes x, y, X, Y about the places landed on: one for each stretch without a gap of 128, split where it turns a corner."""
    cells = {}
    for x, y in at: cells.setdefault((int(x//64), int(y//64)), []).append((x, y))
    todo = set(cells)
    while todo:
        group, edge = [], [todo.pop()]
        while edge:
            c = edge.pop(); group.append(c)
            near = {d for d in todo if abs(d[0]-c[0]) < 3 and abs(d[1]-c[1]) < 3}
            todo -= near; edge += near
        ends = np.ptp(np.array(group), 0)
        if min(ends) <= 2: parts = [group]
        else:                                               # rows of squares, not the whole roof between them
            k = int(len({g[1] for g in group}) > len({g[0] for g in group}))
            parts = []
            for v in sorted({g[k] for g in group}):
                row = sorted(g for g in group if g[k] == v); run = [row[0]]
                for g in row[1:]:
                    if g[1-k]-run[-1][1-k] > 2: parts.append(run); run = []
                    run.append(g)
                parts.append(run)
        for part in parts:
            q = np.array([xy for c in part for xy in cells[c]])
            yield *(float(v) for v in np.floor(q.min(0)/8)*8-24), *(float(v) for v in np.ceil(q.max(0)/8)*8+24)


def main():
    pk3 = Path(sys.argv[1]); ground = pk3.parent/'walked.npy'
    if not ground.exists() or ground.stat().st_mtime < pk3.stat().st_mtime: np.save(ground, caps.reachable(pk3))
    walked = np.load(ground); feet = walked-[0, 0, 24]
    def clear(p):
        c = corners(p)
        if len(c) < 4: return False
        near = walked[((walked[:, :2] > c[:, :2].min(0)-20) & (walked[:, :2] < c[:, :2].max(0)+20)).all(1)]
        grown = p[:, 3]+18*np.abs(p[:, :2]).sum(1)+np.where(p[:, 2] < 0, -p[:, 2]*48, p[:, 2]*24)
        return not ((near@p[:, :3].T) < grown-1).all(1).any()
    path = ROOT/'layouts'/f'{pk3.stem}_roofclips.json'
    was = Path(sys.argv[sys.argv.index('--was')+1]) if '--was' in sys.argv else path      # the pieces in that build, if others
    old = json.loads(was.read_text()) if was.exists() else []
    old = old['pieces'] if isinstance(old, dict) else old
    old = [[f(x[k] for face in q['faces'] for x in face) for f in (min, max) for k in range(3)] for q in old]
    cut = cuts(pk3, feet, old); lower = []
    old += GONE
    for k, top in cut.items():
        e = [float(v) for v in k.split(',')]; old.append(e)
        if top is not None: lower.append(box([*e[:5], top]))
    if '--built' not in sys.argv: print(f'{len(cut)} old high clips: {len(lower)} cut down, {len(cut)-len(lower)} gone', flush=True)
    built = '--built' in sys.argv                          # the pieces are in this build: only add to them
    if built:                                              # what stands where one may climb comes off
        kept_ = json.loads(path.read_text()); cut, lower = kept_['cut'], []
        in_ = [any(x-5 <= e[0] and e[3] <= X+5 and y-5 <= e[1] and e[4] <= Y+5 for x, y, X, Y, _ in FREE+BARE) for e in old]
        kept_['pieces'] = [q for q, k in zip(kept_['pieces'], in_) if not k]; old = [e for e, k in zip(old, in_) if k]
        kept_['closed'] = [v for v in kept_['closed'] if not any(x <= v[0] and v[3] <= X and y <= v[1] and v[4] <= Y for x, y, X, Y, _ in FREE)]
        print(len(old), 'pieces taken off')
    slopes, lips, left, quiet, tried, shut_ = {}, {}, {}, 0, set(), set()
    if '--go-on' in sys.argv:                              # an earlier result without its tall lips: most are not needed any more
        was_ = json.loads(Path(sys.argv[sys.argv.index('--go-on')+1]).read_text())
        shut_ |= {tuple(v) for v in was_['closed']}
        for i, q in enumerate(was_['pieces']):
            p = []
            for f in q['faces']:
                a, b, c = map(np.array, f); n = np.cross(b-a, c-a); n = n/np.linalg.norm(n)
                if n@(np.array(q['inside'])-a) > 0: n = -n
                p.append([*np.where(np.abs(n) > .999, np.round(n), np.where(np.abs(n) < 1e-4, 0, n)), n@a])
            p = whole(np.array(p))
            if p is None: continue
            up = np.flatnonzero(p[:, 2] == 1)
            if not any(.01 < v < .99 for v in p[:, 2]) and np.ptp(corners(p)[:, 2]) <= TALL and not any(x < c < X and y < d < Y for x, y, X, Y, _ in FREE for c, d in [corners(p).mean(0)[:2]]): lips[i] = (p[up, 3].min(), p)
        print('kept', len(slopes), 'slopes', len(lips), 'lips', flush=True)
    def halt(R, B):
        closed = np.array([tuple(q) in shut_ for q in B.round(1).tolist()])[R[:, 6].astype(int)]
        return out_of_play(R, feet, B) | closed & ~free(R) & (R[:, 2] > fields(R, feet)[0]+40) | (R[:, 6] >= len(B)-len(lips))     # nor on top of a lip
    for turn in range(60):
        everything = turn % 2 == 0                         # gates and carriages gone, then in place
        names = list(lips); extra = [box(q) for q in AHEAD]+lower+list(slopes.values())+[lips[k][1] for k in names]
        R, sol, B = climbs.climbs(pk3, everything, extra=extra, without=old, halt=halt)
        bad = climbs.climbs.halted; on = R[:, 6].astype(int); n0 = len(sol)-len(extra); nl = len(sol)-len(names)
        at = np.full(int(R[:, 5].max())+1, -1); at[R[:, 5].astype(int)] = np.arange(len(R))
        par = np.where(R[:, 4] >= 0, at[R[:, 4].astype(int)], -1)
        new = 0; left = {}; near, _ = fields(R, feet)
        for b in np.unique(on[(R[:, 3] > 1) & (R[:, 2] > near+40)]):         # first the ledges
            k = sol[b].tobytes()
            if b >= n0 or k in tried: continue
            tried.add(k); w = next((w for w in (wedge(b, sol, B, deep) for deep in (16, 5)) if w is not None and clear(w)), None)
            if w is not None and not kept(w): slopes[k] = w; new += 1
        entry = bad & (par >= 0) & ~bad[par]; by = defaultdict(list)
        if not new or turn > 3 or '--go-on' in sys.argv:                            # then the roofs a jump still reaches
            for k in edges(R, entry, par): by[int(R[k, 6])].append(k)
        def need_(ks):
            q = par[ks]; how = R[ks, 3] == 3; d = np.hypot(*(R[ks, :2]-R[q, :2]).T)
            return np.maximum(R[q, 2]+np.where(how, 76+rise(d, 352), 3+rise(d, 420)), R[ks, 2])+20
        every = np.array([k for b, ks in by.items() if b < nl for k in ks], int); more = 0
        if len(every):
            place = {k: i for i, k in enumerate(every)}
            q = par[every]; high = (need_(every)-R[every, 2] > TALL) & (R[q, 2] > near[q]+60) & (on[q] < n0)
            found = {tuple(v) for v in B[np.unique(on[q[high]])].round(1).tolist()}-shut_
            more = len(found); shut_ |= found
        if more:
            new += more                                    # the lips for what is jumped to from there wait for the next turn
            by = {b: [k for k in ks if b >= nl or not high[place[k]]] for b, ks in by.items()} if turn > 9 or '--go-on' in sys.argv else {}
            by = {b: ks for b, ks in by.items() if ks}
        for b, ks in by.items():
            ks = np.array(ks)
            need = need_(ks)
            if b >= nl:
                k = names[b-nl]; t = float(np.ceil(need.max()/4)*4); p = lips[k][1]
                if t > lips[k][0]: lips[k] = (t, np.where((p[:, 2:3] == 1), [0, 0, 1, t], p)); new += 1
                continue
            for x, y, X, Y in spots(R[ks, :2]):
                key = (sol[b].tobytes(), x, y, X, Y)
                here = (R[ks, 0] >= x) & (R[ks, 0] <= X) & (R[ks, 1] >= y) & (R[ks, 1] <= Y)
                top = float(np.ceil(need[here].max()/4)*4); low = R[ks[here], 2].min()-8
                f = ks[here][0]; way = (B[b].round().astype(int).tolist(), int(here.sum()), R[par[f], :3].round().astype(int).tolist(), R[f, :3].round().astype(int).tolist())
                sides = sol[b][np.abs(sol[b][:, 2]) < 1e-3]
                p = whole(boxed(sides, [x, y, low, X, Y, top]))
                if p is None or key in lips or kept(p) or not clear(p): left[key] = way; continue
                lips[key] = (top, p); new += 1
        print(f'turn {turn}: {int(entry.sum())} landings on {len(by)} roofs, {new} new, {len(slopes)} slopes, {len(lips)} lips, {len(shut_)} footholds closed', flush=True)
        quiet = 0 if new else quiet+1
        if quiet == 2: break
    for w in sorted(left.values(), key=lambda w: -w[1])[:40]: print('  still open:', *w)
    out = kept_['pieces'] if built else []; tall = [0]
    for q in [*slopes.values(), *(p for _, p in lips.values())]:
        c = corners(q)
        if len(c) < 4 or np.ptp(c, 0).min() < 1: continue
        faces = []
        for n in q[np.sort(np.unique(q.round(3), axis=0, return_index=True)[1])]:
            on = c[np.abs(c@n[:3]-n[3]) < .06]
            wide = lambda f: np.linalg.norm(np.cross(np.subtract(f[1], f[0]), np.subtract(f[2], f[0])))
            if len(on) >= 3:                               # the widest three corners of the face; a sliver crashes q3map2
                f = max(combinations(on.tolist(), 3), key=wide)
                if wide(f) > 8: faces.append(f)
        out.append(dict(inside=c.mean(0).round(3).tolist(), faces=[[[round(v, 3) for v in x] for x in f] for f in faces])); tall.append(np.ptp(c[:, 2]))
    to = Path(sys.argv[sys.argv.index('--to')+1]) if '--to' in sys.argv else path
    to.write_text(json.dumps(dict(pieces=out, cut=cut, closed=sorted(shut_ | ({tuple(v) for v in kept_['closed']} if built else set()))))+'\n')
    print(len(out), 'clips ->', to, 'height: half under', np.median(tall).round(), '90% under', np.percentile(tall, 90).round(), 'most', max(tall).round())


if __name__ == '__main__':
    main()
