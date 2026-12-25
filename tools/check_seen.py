"""Does the engine draw all that a player should see, in every stance?

    python3 tools/check_seen.py build/trainyard/trainyard.pk3 [views.json or notes.tsv...] [--random 600]

The drawing passes regroup and join surfaces, and a mistake there is a hole in the picture that comes and goes with the
viewer's place. Three rules, and a package that breaks one is not handed out:

1. No flat surface may face elsewhere than it says. The engine throws a flat surface away by its stored plane; if that
   is true to the triangles, no stance, jump or boost can make it vanish. This is worked out, not sampled.
2. No view may miss more than LEAST of the picture. Every camera is drawn in software from each eye height in
   hidden.STANCES: prone, crouched, standing, jumping, and at twice a jump's height. Each is drawn twice: all surfaces
   that face it, and those the engine keeps by its own rules (vis, then the plane).
3. Nothing that begins FAR behind a sky wall may show in it to players: the engine draws the sky as if at the
   end of the world.

Without files it takes every camera in views/notes and random places round the bots' waypoints. Heights at which not even
a free camera fits are left out and counted.
"""
import argparse
import csv
import ctypes
import json
import subprocess
import sys
import tempfile
import zipfile
from functools import cache
from multiprocessing import get_context
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from claude_map import depthpass, hidden
from claude_map.merge import FACING, untrue

LEAST = .0005       # of the picture, 29 of 57,600 points
FAR = 512           # units behind the sky from which a thing may not show in it
THROUGH = .003      # so much of the picture, for a player: over the roofs only spectators fly
BODY = 14           # half a free camera's box, less a little


def cameras(path):
    """Standing eyes with pitch and yaw. A.tsv has the player's origin."""
    if path.suffix == '.tsv':
        return [(float(r['x']), float(r['y']), float(r['z'])+hidden.EYE, float(r['pitch']), float(r['yaw'])) for r in csv.DictReader(path.open(), delimiter='\t')]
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


def room(lump):
    """The solid and player-clip brushes of the world: their planes and boxes."""
    planes, sides, model = (np.frombuffer(lump[i], t).reshape(-1, w) for i, t, w in ((2, '<f4', 4), (9, '<i4', 2), (7, '<i4', 10)))
    solid = [planes[sides[f:f+n, 0]].astype(float) for f, n, s in np.frombuffer(lump[8], '<i4').reshape(-1, 3)[model[0, 8]:][:model[0, 9]]
             if np.frombuffer(lump[1], '<u4', 1, 72*s+68)[0] & 0x10001]
    # The compiler writes the sides of the box first: -x +x -y +y -z +z.
    return solid, *(np.array([[k*q[i+o, 3] for i in (0, 2, 4)] for q in solid]) for k, o in ((-1, 0), (1, 1)))


def fits(eye):
    """Whether a free camera can be there. A player needs more room than that."""
    near = np.flatnonzero(((LOW < eye+BODY) & (HIGH > eye-BODY)).all(1))
    for i in near:
        q = SOLID[i]
        if ((q[:, :3]*np.where(q[:, :3] > 0, eye-BODY, eye+BODY)).sum(1) < q[:, 3]-.1).all():
            return False
    return True


def afoot(eye):
    """Whether a player can have their eyes here: at most a double jump over ground that bots walk near by."""
    x, y, z = eye[:3]
    near = GROUND[np.hypot(GROUND[:, 0]-x, GROUND[:, 1]-y) < 300]
    return len(near) and z < near[:, 2].max()+max(hidden.STANCES.values())+16


@cache
def gap(sky, thing):
    """How far behind a sky surface's plane another surface begins."""
    i = np.flatnonzero(OWNER == sky)[0]
    size = np.linalg.norm(NORMALS[i])
    return (PLANE[i]-(TRIS[OWNER == thing].reshape(-1, 3)@NORMALS[i]).max())/size


def look(view):
    """Share of the picture that is missing, and the shader most of it has."""
    x, y, z, pitch, yaw = view
    eye = np.array([x, y, z], float)
    leaf = WORLD.leaf(eye)
    if leaf[0] < 0 or not fits(eye):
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

    def picture(want):
        """The surface in each point of the picture, -1 for none."""
        which = np.flatnonzero((NORMALS@eye > PLANE) & want[OWNER])
        corners = TRIS[which]-eye
        corners, which = hidden.cut(np.stack([corners@right, corners@up, corners@ahead], 2), which)
        last = paint(corners)
        return np.where(last >= 0, OWNER[which[np.maximum(last, 0)]], -1)

    whole = picture(NAMED)
    gone, behind = (whole >= 0) & ~IS_SKY[whole] & ~kept[whole], np.zeros(1, bool)
    sky = (whole >= 0) & IS_SKY[whole]
    if sky.any():
        # The engine draws the sky as if at the end of the world: whatever it draws of what is behind shows in it.
        drawn = picture(kept & ~IS_SKY)
        behind = sky & (drawn >= 0)
        # What stands in the sky's wall or just behind it belongs to what one sees: the end of the bridge, a house's back.
        pairs = {(i, j) for i, j in zip(whole[behind], drawn[behind])}
        far = {(i, j) for i, j in pairs if gap(i, j) > FAR}
        behind[behind] = [q in far for q in zip(whole[behind], drawn[behind])]
    most = lambda who: SHADERS[np.bincount(SURFACES[who, 0]).argmax()] if len(who) else ''
    return gone.sum()/whole.size, most(whole[gone]), behind.sum()/whole.size, most(drawn[behind]) if behind.any() else ''


def main():
    global WORLD, NORMAL, DIST, SHADERS, SURFACES, NAMED, PAINT, SOLID, LOW, HIGH, TRIS, NORMALS, PLANE, OWNER, IS_SKY, GROUND
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('pk3', type=Path)
    parser.add_argument('views', type=Path, nargs='*')
    parser.add_argument('--random', type=int, default=600)
    a = parser.parse_args()
    GROUND = np.array([[float(x) for x in line.split('\t')[1].split(',')]
                       for line in (ROOT/'omnibot/trainyard.way.csv').read_text().splitlines()])
    views = [(f.stem, v) for f in a.views or sorted((ROOT/'views/notes').glob('*.json')) for v in cameras(f)]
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
        SOLID, LOW, HIGH = room(lump)
        flags = np.frombuffer(lump[1], '<i4').reshape(-1, 18)[:, 16]
        IS_SKY = (flags[SURFACES[:, 0]] & 4) > 0
        xyz, index = np.frombuffer(lump[10], '<f4').reshape(-1, 11)[:, :3], np.frombuffer(lump[11], '<i4')
        sky = [(i, xyz[SURFACES[i, 3]+index[SURFACES[i, 5]:][:SURFACES[i, 6]]].reshape(-1, 3, 3).astype(float)) for i in np.flatnonzero(IS_SKY & NAMED)]
        TRIS = np.concatenate([WORLD.tris, *(t for _, t in sky)])
        OWNER = np.concatenate([WORLD.owner, *(np.full(len(t), i) for i, t in sky)]).astype(int)
        n = np.cross(TRIS[:, 2]-TRIS[:, 0], TRIS[:, 1]-TRIS[:, 0])
        NORMALS = np.concatenate([WORLD.normal, n[len(WORLD.tris):]])
        PLANE = np.concatenate([WORLD.d, (n*TRIS[:, 0]).sum(1)[len(WORLD.tris):]])
        wrong = untrue(SURFACES, np.frombuffer(lump[10], '<f4').reshape(-1, 11)[:, :3], np.frombuffer(lump[11], '<i4'))
        subprocess.run(['gcc', '-O3', '-ffast-math', '-shared', '-fPIC', '-o', f'{folder}/hidden.so', ROOT/'claude_map/hidden.c', '-lm'], check=True)
        PAINT = ctypes.CDLL(f'{folder}/hidden.so').paint
        if a.random and not a.views:
            places = GROUND.tolist()
            some = hidden.views(WORLD, places)
            views += [('random', (x, y, z+hidden.EYE, p, w)) for x, y, z, p, w in some[::max(1, len(some)//a.random)]]
        with get_context('fork').Pool() as pool:
            found = pool.map(look, [(x, y, z-hidden.EYE+h, p, w) for _, (x, y, z, p, w) in views for h in hidden.STANCES.values()], chunksize=8)
    views = [(f'{name}, {stance},', (*v[:2], v[2]-hidden.EYE+h, *v[3:])) for name, v in views for stance, h in hidden.STANCES.items()]
    bad = [(share, name, v, shader) for (name, v), r in zip(views, found) if r for share, shader, *_ in [r] if share > LEAST]
    through = [(share, name, v, shader) for (name, v), r in zip(views, found) if r for *_, share, shader in [r] if share > THROUGH and afoot(v)]
    for share, name, v, shader in sorted(bad, reverse=True)[:25]:
        print(f'{share:6.1%} missing, mostly {shader}: {name} at {" ".join(f"{q:.0f}" for q in v)}')
    for share, name, v, shader in sorted(through, reverse=True)[:25]:
        print(f'{share:6.1%} shows through the sky, mostly {shader}: {name} at {" ".join(f"{q:.0f}" for q in v)}')
    print(f'{len(through)} views show through the sky what is behind it')
    print(f'{len(bad)} of {sum(r is not None for r in found)} views have holes ({len(views)} asked for, the rest have no room for a camera)')
    for stance in hidden.STANCES:
        mine = [r for (name, _), r in zip(views, found) if name.endswith(f' {stance},') and r]
        print(f'  {stance:12s} {sum(r[0] > LEAST for r in mine)} of {len(mine)}')
    print(f'{len(wrong)} of {len(SURFACES)} surfaces do not face the way they say', *(SHADERS[SURFACES[i, 0]] for i in wrong[:5]))
    sys.exit(bool(bad or wrong or through))


if __name__ == '__main__':
    main()
