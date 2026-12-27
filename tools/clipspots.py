"""Are the user's spots shut, and those meant to be open still open? python3 tools/clipspots.py PK3 [--gone FILE] [--new FILE] [--plan]

The spots are in layouts/trainyard_handclips.py. The search of climbs.py runs on four grids 2 units apart: on one alone it
stepped over rims and ledges that led onto roofs. It is a test of these spots, no proof that nothing else is open.
`--plan`: the build does not have the hand-made clips yet, lay them over it."""
import json, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'tools')]
import climbs
from layouts import trainyard_handclips as hand


def solid(q):
    e = np.eye(3)
    return np.array([[*s*e[k], v] for k in range(3) for s, v in ((1, q[3+k]), (-1, -q[k]))], float)


def turned():
    """Their planes, the box round them first: climbs.py takes its bounds from those."""
    out = []
    for c, lo, hi in hand.turned():
        c = np.array(c, float); d = np.roll(c, -1, 0)-c; n = np.stack([d[:, 1], -d[:, 0]], 1)/np.hypot(*d.T)[:, None]
        sides = np.column_stack([n, np.zeros(len(c)), (n*c).sum(1)])
        out.append(np.concatenate([solid((*c.min(0), lo, *c.max(0), hi)), sides]))
    return out


def trees(pk3):
    """The limbs and the places of the trunks in a build whose limbs are solid yet."""
    import struct, zipfile
    with zipfile.ZipFile(pk3) as z: raw = z.read(next(n for n in z.namelist() if n.endswith('.bsp')))
    at = [struct.unpack_from('<ii', raw, 8+8*i) for i in range(17)]
    lump = lambda i, t, w: np.frombuffer(raw[at[i][0]:sum(at[i])], t).reshape(-1, w)
    names = [raw[at[1][0]+k:at[1][0]+k+64].split(b'\0')[0] for k in range(0, at[1][1], 72)]
    planes, sides = lump(2, '<f4', 4), lump(9, '<i4', 2)
    bark = [climbs.extent(planes[sides[f:f+n, 0]]) for f, n, s in lump(8, '<i4', 3) if names[s].endswith(b'ty_switch/bark')]
    return [e.tolist() for e in bark if e[5]-e[2] < 110], [((e[0]+e[3])/2, (e[1]+e[4])/2) for e in bark if e[5]-e[2] >= 110]


def main():
    pk3 = Path(sys.argv[1]); read = lambda o: json.loads(Path(sys.argv[sys.argv.index(o)+1]).read_text()) if o in sys.argv else []
    gone, new = read('--gone'), read('--new')
    if '--plan' in sys.argv:
        limbs, trunks = trees(pk3)
        gone = gone+limbs+[list(q) for q in hand.OLD]+[hand.box(q) for q in json.loads((ROOT/'layouts/trainyard_roofclips.json').read_text())['pieces'] if hand.cleared(q, trunks)]
        new = new+[list(q) for q in hand.CLIPS]
    found = {n: [] for n in hand.SPOTS}
    for shift in (0, 2, 4, 6):
        R, sol, B = climbs.climbs(pk3, True, extra=[solid(q) for q in new]+(turned() if '--plan' in sys.argv else []), without=gone, shift=shift)
        at = np.full(int(R[:, 5].max())+1, -1); at[R[:, 5].astype(int)] = np.arange(len(R))
        for n, (q, _) in hand.SPOTS.items():
            k = np.flatnonzero((R[:, :3] >= q[:3]).all(1) & (R[:, :3] <= q[3:]).all(1)); way = None
            if len(k):
                i = k[np.argmin(R[k, 3]*0+k)]; way = []
                while i >= 0 and len(way) < 7:
                    way.append((*R[i, :3].round().astype(int).tolist(), 'boost' if R[i, 3] == 3 else '')); i = at[int(R[i, 4])] if R[i, 4] >= 0 else -1
            found[n].append((len(k), way))
    wrong = 0
    for n, (_, open_) in hand.SPOTS.items():
        c = [f[0] for f in found[n]]; ok = min(c) > 0 if open_ else max(c) == 0; wrong += not ok
        print('ok   ' if ok else 'WRONG', n, 'should be', 'open' if open_ else 'shut', '- places', c)
        if not ok and not open_: print('      way, last step first:', max(found[n], key=lambda f: f[0])[1])
    sys.exit(wrong > 0)


if __name__ == '__main__':
    main()
