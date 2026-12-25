"""Which surfaces are worth drawing ahead as depth only (depthpass.py).

A copy saves what is painted behind its surface and costs what it paints itself. Neither
follows from size or height, so thousands of views are drawn in software, in the order
the renderer draws them, and every surface's account is added up. Places are taken at
random round the bots' waypoints, on foot and in the air above them, always the same ones.
"""
import ctypes
import random
import re
import struct
import subprocess
import tempfile
from multiprocessing import get_context
from pathlib import Path

import numpy as np

W, H = 320, 180
FOCAL = 1/np.tan(np.radians(105.3)/2)       # what cg_fov 90 shows across a 16:9 screen
EYE, NEAR = 40, 4
# Eye over the player's origin in every way of being there (bg_public.h; a jump is 270 a second against 800 of
# gravity). The double jump stands for a boost off a teammate, a crate or a blast: players get thrown about.
STANCES = {'prone': -8, 'crouched': 16, 'standing': EYE, 'jumping': EYE+46, 'double jump': EYE+92}
# With 8000 a wall that hides 40% of one view was picked in one build and missed in the next.
VIEWS, IN_AIR = 24000, .25
ROUND_SPOT = 120
# What a depth layer costs next to a painted one. By the pixels alone it is a little under half, but timed at
# 3200x1800 with 8x smoothing.30 beat.45 by.03 ms on foot;.15 and.80 were no better.
PRICE = .30
# Screens a copy must save over all views, its own cost taken off. With 24 bots in sight every surface costs the
# processor too: the best 315 of 8244 copies keep half of the saving, and the slowest frames got faster without the rest.
LEAST = 5
# And a copy that saves this much of the screen in at least OFTEN of the views. By the sum alone a wall that hides a
# lot from one place loses to one that hides a little everywhere: five views on foot had become.4 to.8 ms slower (a8).
MUCH, OFTEN = .15, 3
SORTS = {'portal': 1, 'sky': 2, 'opaque': 3, 'decal': 4, 'seethrough': 5, 'banner': 6, 'underwater': 8, 'additive': 9}


def sorts(scripts):
    """The `sort` lines of shader files, by shader name."""
    found = {}
    for text in scripts:
        for name, body in re.findall(r'^[ \t]*(textures/\S+)\s*\n\s*\{(.*?)^\}', text.replace('\r', ''), re.S | re.M | re.I):
            word = re.search(r'^\s*sort\s+(\S+)', body, re.M | re.I)
            if word:
                w = word[1].lower()
                found[name.lower()] = SORTS[w] if w in SORTS else float(w)
    return found


class World:
    """The world model of a BSP that has no depth pass yet."""

    def __init__(self, path, clear, scripts):
        data = Path(path).read_bytes()
        lump = [data[a:a+n] for a, n in (struct.unpack_from('<ii', data, 8+8*i) for i in range(17))]

        def table(i, kind, width):
            return np.frombuffer(lump[i], kind).reshape(-1, width)
        names = [lump[1][i:i+64].split(b'\0')[0].decode().lower() for i in range(0, len(lump[1]), 72)]
        flags = [struct.unpack_from('<i', lump[1], i+64)[0] for i in range(0, len(lump[1]), 72)]
        self.planes, self.nodes, self.leafs = table(2, '<f4', 4), table(3, '<i4', 9), table(4, '<i4', 12)
        self.leafsurfs = table(5, '<i4', 1)[:, 0]
        surfaces, verts, index = table(13, '<i4', 26), table(10, '<f4', 11), table(11, '<i4', 1)[:, 0]
        clusters, row = struct.unpack_from('<ii', lump[16])
        # Rows only for the clusters a viewer can be in (detailvis.py).
        bits = np.frombuffer(lump[16], 'u1', offset=8)
        self.vis = np.unpackbits(bits[:len(bits)//row*row].reshape(-1, row), axis=1, bitorder='little')[:, :clusters].astype(bool)
        self.count = len(surfaces)
        first, many = struct.unpack_from('<ii', lump[7], 24)
        tris, owner = [], []
        for i in range(first, first+many):
            s = surfaces[i]
            if s[2] in (1, 3) and s[6] >= 3 and not flags[s[0]] & 0x84:     # sky and nodraw
                tris.append(verts[s[3]+index[s[5]:s[5]+s[6]], :3].reshape(-1, 3, 3))
                owner.append(np.full(len(tris[-1]), i, 'i4'))
        self.tris, self.owner = np.concatenate(tris).astype(float), np.concatenate(owner)
        self.normal = np.cross(self.tris[:, 2]-self.tris[:, 0], self.tris[:, 1]-self.tris[:, 0])
        self.d = (self.normal*self.tris[:, 0]).sum(1)
        # The renderer goes by sort, then by the order in which shader and light page came up.
        sort, seen, self.turn = sorts(scripts), {}, np.zeros(self.count)
        for i, s in enumerate(surfaces):
            came = seen.setdefault((s[0], s[7]), len(seen))
            self.turn[i] = (9 if names[s[0]] in clear else sort.get(names[s[0]], 3))*1e5+came

    def leaf(self, point):
        at = 0
        while at >= 0:
            plane = self.planes[self.nodes[at][0]]
            at = self.nodes[at][1 if plane[:3]@point >= plane[3] else 2]
        return self.leafs[-1-at]

    def triangles(self, view):
        """What the engine draws from a view, seen from the front: camera corners, surfaces."""
        eye = np.array([view[0], view[1], view[2]+EYE], float)
        pitch, yaw = np.radians(view[3]), np.radians(view[4])
        ahead = np.array([np.cos(yaw)*np.cos(pitch), np.sin(yaw)*np.cos(pitch), -np.sin(pitch)])
        right = np.array([np.sin(yaw), -np.cos(yaw), 0])
        up = np.cross(right, ahead)
        cluster, shown = self.leaf(eye)[0], self.leafs[:, 0] >= 0
        if 0 <= cluster < len(self.vis):
            shown = shown & self.vis[cluster][np.maximum(self.leafs[:, 0], 0)]
        leafs = self.leafs[shown]
        sides = [(ahead, NEAR)]+[(ahead*k+s*v, 0) for v, k in ((right, 1/FOCAL), (up, H/W/FOCAL)) for s in (1, -1)]
        for normal, least in sides:
            leafs = leafs[(np.where(normal > 0, leafs[:, 5:8]-eye, leafs[:, 2:5]-eye)*normal).sum(1) >= least]
        drawn = np.zeros(self.count, bool)
        for leaf in leafs:
            drawn[self.leafsurfs[leaf[8]:leaf[8]+leaf[9]]] = True
        which = np.flatnonzero(drawn[self.owner] & (self.normal@eye > self.d))
        corners = self.tris[which]-eye
        corners, which = cut(np.stack([corners@right, corners@up, corners@ahead], 2), which)
        owner = self.owner[which]
        order = np.argsort(self.turn[owner], kind='stable')
        return np.ascontiguousarray(corners[order]), owner[order]

    def account(self, view):
        """Per surface, in screens: what a copy of it would save, and what it would paint."""
        corners, owner = self.triangles(view)
        near, last = np.zeros((H, W), 'f4'), np.full((H, W), -1, 'i4')
        layers, painted = np.zeros((H, W), 'u2'), np.zeros(self.count)
        PAINT(*(a.ctypes.data_as(ctypes.c_void_p) for a in (corners, owner)), ctypes.c_long(len(owner)), W, H,
              ctypes.c_double(FOCAL), *(a.ctypes.data_as(ctypes.c_void_p) for a in (near, last, layers, painted)))
        saved, hit = np.zeros(self.count), last >= 0
        np.add.at(saved, last[hit], layers[hit]-1.)
        return saved/(W*H), painted/(W*H)


def cut(corners, which):
    """Cut triangles off at the near plane."""
    ahead = corners[:, :, 2] > NEAR
    whole, part = ahead.all(1), ahead.any(1) & ~ahead.all(1)
    out, who = [corners[whole]], [which[whole]]
    for t, i, a in zip(corners[part], which[part], ahead[part]):
        shape = []
        for m in range(3):
            p, q = t[m], t[(m+1) % 3]
            if a[m]:
                shape.append(p)
            if a[m] != a[(m+1) % 3]:
                shape.append(p+(q-p)*(NEAR-p[2])/(q[2]-p[2]))
        for m in range(1, len(shape)-1):
            out.append(np.array([[shape[0], shape[m], shape[m+1]]]))
            who.append(np.array([i]))
    return np.concatenate(out), np.concatenate(who)


def views(world, places, spots=()):
    dice, made = random.Random(77), []
    while len(made) < VIEWS*(1-IN_AIR):
        x, y, z = dice.choice(places)
        # Half of them standing, the rest in the other stances.
        z += dice.choice((EYE, EYE, EYE, EYE, *(h for h in STANCES.values() if h != EYE)))-EYE
        if world.leaf(np.array([x, y, z+EYE]))[0] >= 0:
            made.append((x, y, z, dice.choice((-8, 0, 4, 8, 15, 30)), dice.uniform(-180, 180)))
    while len(made) < VIEWS:
        x, y, _ = dice.choice(places)
        x, y, z = x+dice.uniform(-250, 250), y+dice.uniform(-250, 250), dice.choice((300, 380, 473, 560, 700))
        if all(world.leaf(np.array([x, y, z+up]))[0] >= 0 for up in (0, EYE)):
            made.append((x, y, z, dice.choice((5, 15, 30, 50, 80)), dice.uniform(-180, 180)))
    # Where players reported a drop, look closely: random places may miss it. Not from outside the sealed world: there
    # one sees all of it at once, and three such spots made ordinary views up to.5 ms slower.
    for x, y, z, pitch, yaw in spots:
        for _ in range(ROUND_SPOT):
            view = (x+dice.uniform(-90, 90), y+dice.uniform(-90, 90), z+dice.choice((0, 0, 20, 40)),
                    pitch+dice.uniform(-8, 8), yaw+dice.uniform(-25, 25))
            if world.leaf(np.array(view[:3])+[0, 0, EYE])[0] >= 0:
                made.append(view)
    return made


def account(view):
    return WORLD.account(view)


def worth_drawing_first(path, clear, scripts, places, spots=()):
    """Numbers of the world's surfaces whose depth copies save more than they cost. `clear`
    names the see-through shaders, `places` are standing heights round which to look, `spots` are
    views (x y z pitch yaw) that were reported slow."""
    global WORLD, PAINT
    WORLD = World(path, clear, scripts)
    with tempfile.TemporaryDirectory() as folder:
        subprocess.run(['gcc', '-O3', '-ffast-math', '-shared', '-fPIC', '-o', f'{folder}/hidden.so',
                        Path(__file__).with_name('hidden.c'), '-lm'], check=True)
        PAINT = ctypes.CDLL(f'{folder}/hidden.so').paint
        saved, painted, much = np.zeros(WORLD.count), np.zeros(WORLD.count), np.zeros(WORLD.count, int)
        with get_context('fork').Pool() as pool:        # forked, so the workers have the world
            for a, b in pool.imap(account, views(WORLD, places, spots), chunksize=32):
                saved += a
                painted += b
                much += a-PRICE*b >= MUCH
    chosen = (saved-PRICE*painted >= LEAST) | (much >= OFTEN)
    print(f'hidden layers a view: {saved.sum()/VIEWS:.2f}, of which copies save {saved[chosen].sum()/VIEWS:.2f} '
          f'and paint {painted[chosen].sum()/VIEWS:.2f} of depth; '
          f'{(chosen & (saved-PRICE*painted < LEAST)).sum()} of {chosen.sum()} for what they save in single views')
    return set(np.flatnonzero(chosen).tolist())
