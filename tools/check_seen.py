"""Does the engine draw all that a camera should see?

    python3 tools/check_seen.py build/trainyard/trainyard.pk3 [views.json or notes.tsv...] [--random 600]

The drawing passes regroup and join surfaces, and a mistake there is a hole in the picture that comes and goes with
the viewer's place. Every view is drawn in software twice: all surfaces that face it, and those the engine keeps by its
own rules (vis, then the plane of a flat surface through its first corner). Fails when more than LEAST of the picture is missing in
more than MOST of the views.
Without files it takes every camera in views/notes and random places round the bots' waypoints.
"""
import argparse
import csv
import ctypes
import json
import subprocess
import sys
import tempfile
import zipfile
from multiprocessing import get_context
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from claude_map import depthpass, hidden
from claude_map.merge import FACING

LEAST = .002        # of the picture; detailvis itself misses up to.005% on average
MOST = .01          # of the views


def cameras(path):
    """Eye positions with pitch and yaw."""
    if path.suffix == '.tsv':
        return [tuple(float(r[k]) for k in ('x', 'y', 'z', 'pitch', 'yaw')) for r in csv.DictReader(path.open(), delimiter='\t')]
    data = json.loads(path.read_text())
    if isinstance(data, dict):
        return [(v['x'], v['y'], v['z'], v['pitch'], v['yaw']) for v in data['views']]
    return [tuple(v[:5]) for v in data]


def paint(corners):
    near, last = np.zeros((hidden.H, hidden.W), 'f4'), np.full((hidden.H, hidden.W), -1, 'i4')
    layers, painted = np.zeros((hidden.H, hidden.W), 'u2'), np.zeros(len(corners)+1)
    owner = np.arange(len(corners), dtype='i4')
    corners = np.ascontiguousarray(corners)
    PAINT(*(a.ctypes.data_as(ctypes.c_void_p) for a in (corners, owner)), ctypes.c_long(len(owner)), hidden.W, hidden.H,
          ctypes.c_double(hidden.FOCAL), *(a.ctypes.data_as(ctypes.c_void_p) for a in (near, last, layers, painted)))
    return last


def look(view):
    """Share of the picture that is missing, and the shader most of it has."""
    x, y, z, pitch, yaw = view
    eye = np.array([x, y, z], float)
    leaf = WORLD.leaf(eye)
    if leaf[0] < 0:
        return None                                     # in a wall, or outside
    kept = np.zeros(WORLD.count, bool)
    shown = (WORLD.leafs[:, 0] >= 0) & WORLD.vis[leaf[0]][np.maximum(WORLD.leafs[:, 0], 0)]
    for q in WORLD.leafs[shown]:
        kept[WORLD.leafsurfs[q[8]:q[8]+q[9]]] = True
    flat = np.abs(NORMAL).sum(1) > 0
    kept &= ~(flat & (NORMAL@eye-DIST < -8))
    p, w = np.radians(pitch), np.radians(yaw)
    ahead = np.array([np.cos(w)*np.cos(p), np.sin(w)*np.cos(p), -np.sin(p)])
    right = np.array([np.sin(w), -np.cos(w), 0])
    up = np.cross(right, ahead)
    which = np.flatnonzero((WORLD.normal@eye > WORLD.d) & NAMED[WORLD.owner])
    corners = WORLD.tris[which]-eye
    corners, which = hidden.cut(np.stack([corners@right, corners@up, corners@ahead], 2), which)
    last = paint(corners)
    hit = last >= 0
    owner = WORLD.owner[which[last[hit]]]
    gone = ~kept[owner]
    if not gone.any():
        return 0., ''
    return gone.sum()/last.size, SHADERS[np.bincount(SURFACES[owner[gone], 0]).argmax()]


def main():
    global WORLD, NORMAL, DIST, SHADERS, SURFACES, NAMED, PAINT
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('pk3', type=Path)
    parser.add_argument('views', type=Path, nargs='*')
    parser.add_argument('--random', type=int, default=600)
    a = parser.parse_args()
    views = [(f.stem, v) for f in a.views or sorted((ROOT/'views/notes').glob('*.tsv')) for v in cameras(f)]
    with tempfile.TemporaryDirectory() as folder, zipfile.ZipFile(a.pk3) as z:
        bsp = Path(folder)/'map.bsp'
        bsp.write_bytes(z.read(next(n for n in z.namelist() if n.endswith('.bsp'))))
        scripts = [z.read(n).decode('latin-1') for n in z.namelist() if n.endswith('.shader')]
        WORLD = hidden.World(bsp, depthpass.see_through(scripts), scripts)
        data = bsp.read_bytes()
        lump = [data[s:s+n] for s, n in (np.frombuffer(data, '<i4', 2, 8+8*i) for i in range(17))]
        SHADERS = [lump[1][i:i+64].split(b'\0')[0].decode() for i in range(0, len(lump[1]), 72)]
        SURFACES = np.frombuffer(lump[13], '<i4').reshape(-1, 26)
        NORMAL = np.frombuffer(lump[13], '<f4').reshape(-1, 26)[:, FACING].astype(float)
        first = np.frombuffer(lump[10], '<f4').reshape(-1, 11)[np.minimum(SURFACES[:, 3], len(lump[10])//44-1), :3]
        DIST = (first*NORMAL).sum(1)
        NAMED = np.zeros(WORLD.count, bool)
        NAMED[WORLD.leafsurfs] = True
        subprocess.run(['gcc', '-O3', '-ffast-math', '-shared', '-fPIC', '-o', f'{folder}/hidden.so', ROOT/'claude_map/hidden.c', '-lm'], check=True)
        PAINT = ctypes.CDLL(f'{folder}/hidden.so').paint
        if a.random and not a.views:
            places = [tuple(float(x) for x in line.split('\t')[1].split(','))
                      for line in (ROOT/'omnibot/trainyard.way.csv').read_text().splitlines()]
            some = hidden.views(WORLD, places)
            views += [('random', (x, y, z+hidden.EYE, p, w)) for x, y, z, p, w in some[::max(1, len(some)//a.random)]]
        with get_context('fork').Pool() as pool:
            found = pool.map(look, [v for _, v in views], chunksize=4)
    bad = [(share, name, v, shader) for (name, v), r in zip(views, found) if r for share, shader in [r] if share > LEAST]
    for share, name, v, shader in sorted(bad, reverse=True)[:25]:
        print(f'{share:6.1%} missing, mostly {shader}: {name} at {" ".join(f"{q:.0f}" for q in v)}')
    print(f'{len(bad)} of {sum(r is not None for r in found)} views have holes ({sum(r is None for r in found)} stand in a wall)')
    # A few cameras of old notes and in the air look past what detailvis sampled; a real fault shows in hundreds.
    sys.exit(len(bad) > MOST*len(found))


if __name__ == '__main__':
    main()
