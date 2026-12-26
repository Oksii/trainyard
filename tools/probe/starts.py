"""Is every place of every start free? Reads the built package.

    python3 tools/probe/starts.py PK3

Stands a player's box on each place in the compiled brushes. A start must have 32 places, numbered 1 to 32, none stuck,
none closer than a player is wide, and none more than FALL units over its ground. Moving parts are left out.
"""
import struct
import sys
import zipfile
from itertools import combinations
from math import hypot
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from claude_map import bsp

LOW, HIGH = np.array((-18, -18, -24.)), np.array((18, 18, 48.))
SOLID, PLACES, APART, FALL = 0x10001, 32, 40, 48        # solid and player clip


class Ground:
    def __init__(self, world):
        first, count = struct.unpack_from('<ii', world._data, world._lumps[bsp.LUMP_MODELS][0]+32)
        self.planes = [world.brush_planes(k) for k in range(first, first+count) if world.shader_contents[world.brush_shader[k]] & SOLID]
        # The first four sides of a brush are its box: -x, +x, -y, +y.
        self.box = np.array([(-q[0, 3], q[1, 3], -q[2, 3], q[3, 3]) for q in self.planes])

    def under(self, x, y, z):
        """Where a player at z comes to rest (the origin's height), or None if they are stuck there."""
        b, rest = self.box, -np.inf
        for i in np.flatnonzero((b[:, 0] < x+18) & (b[:, 1] > x-18) & (b[:, 2] < y+18) & (b[:, 3] > y-18)):
            q = self.planes[i]
            off = (np.where(q[:, :3] > 0, LOW, HIGH)*q[:, :3]).sum(1)-q[:, 3]+q[:, 0]*x+q[:, 1]*y
            nz = q[:, 2]
            up, down = nz > 1e-6, nz < -1e-6
            if (off[~up & ~down] >= -.01).any():
                continue
            top = (-off[up]/nz[up]).min()
            if (-off[down]/nz[down]).max() < z < top-.01:
                return None
            if top <= z+.01:
                rest = max(rest, top)
        return rest


def main():
    with zipfile.ZipFile(sys.argv[1]) as z:
        name, = [n for n in z.namelist() if n.endswith('.bsp')]
        world = bsp.Bsp(z.read(name), Path(name).stem)
    ground, starts, wrong = Ground(world), {}, []
    for e in world.entities:
        if e.get('classname') in ('team_CTF_redspawn', 'team_CTF_bluespawn'):
            starts.setdefault(e['targetname'], {})[int(e['id'])] = tuple(map(float, e['origin'].split()))
    for start, places in starts.items():
        if sorted(places) != list(range(1, PLACES+1)):
            wrong.append(f'{start}: numbers {sorted(places)}')
        rest = {k: ground.under(*p) for k, p in places.items()}
        stuck = [k for k, h in rest.items() if h is None]
        falls = {k: places[k][2]-h for k, h in rest.items() if h is not None}
        close = min(hypot(p[0]-q[0], p[1]-q[1]) for p, q in combinations(places.values(), 2))
        print(f'{start}: {len(places)} places, {len(stuck)} stuck, nearest two {close:.0f} apart, fall {min(falls.values()):.0f} to {max(falls.values()):.0f}')
        wrong += [f'{start} {k}: stuck' for k in stuck]+[f'{start} {k}: {f:.0f} over the ground' for k, f in falls.items() if f > FALL]
        if close < APART:
            wrong.append(f'{start}: two places {close:.0f} apart')
    if wrong:
        sys.exit('\n'.join(wrong))


if __name__ == '__main__':
    main()
