#!/usr/bin/env python3
"""How much a compiled map draws at the tour's views, and how much of it ends up hidden.

    overdraw.py MAP BSP [--views]

For the 32 places and 4 directions of views/perf/MAP.json it takes what the engine
would draw (surfaces of the leaves the PVS allows, inside the view) and rasterises it
small in software. Prints per view: triangles drawn, layers (surface painted over the
screen, summed, in screens; what is in front does not save what is behind it), and the
share of the triangles that no pixel shows. Entities, sky and model shadows are left out.
"""
import argparse, ctypes, json, struct, subprocess, tempfile
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
W, H = 480, 270
FOCAL = 1/np.tan(np.radians(90)/2)      # 90 degrees across


def raster(cam, ids, z, owner):
    """Camera-space triangles (right, up, ahead), already cut at the near plane."""
    p, i = np.ascontiguousarray(cam, 'f8'), np.ascontiguousarray(ids, 'i4')
    ptr = lambda v: v.ctypes.data_as(ctypes.c_void_p)
    LIB.raster.restype = ctypes.c_long
    return LIB.raster(ptr(p), ptr(i), ctypes.c_long(len(p)), W, H, ptr(z), ptr(owner))


with tempfile.TemporaryDirectory() as _d:
    subprocess.run(['gcc', '-O3', '-shared', '-fPIC', '-o', f'{_d}/raster.so', Path(__file__).with_name('raster.c'), '-lm'], check=True)
    LIB = ctypes.CDLL(f'{_d}/raster.so')
F = FOCAL


class Map:
    def __init__(self, path):
        d = Path(path).read_bytes()
        L = [struct.unpack_from('<ii', d, 8+8*i) for i in range(17)]
        def arr(n, t, w):
            return np.frombuffer(d, t, count=L[n][1]//4, offset=L[n][0]).reshape(-1, w)
        names = [d[L[1][0]+72*i:L[1][0]+72*i+64].split(b'\0')[0].decode() for i in range(L[1][1]//72)]
        flags = np.array([struct.unpack_from('<i', d, L[1][0]+72*i+64)[0] for i in range(len(names))])
        self.planes, self.nodes, self.leafs = arr(2, '<f4', 4), arr(3, '<i4', 9), arr(4, '<i4', 12)
        self.leafsurfs, S, V, I = arr(5, '<i4', 1)[:, 0], arr(13, '<i4', 26), arr(10, '<f4', 11), arr(11, '<i4', 1)[:, 0]
        n, c = struct.unpack_from('<ii', d, L[16][0])
        # Rows only for the clusters a viewer can be in (detailvis.py).
        rows = min(n, (L[16][1]-8)//c)
        self.vis = np.unpackbits(np.frombuffer(d, 'u1', count=rows*c, offset=L[16][0]+8).reshape(rows, c), axis=1,
                                 bitorder='little')[:, :n].astype(bool)
        world = struct.unpack_from('<ii', d, L[7][0]+24)
        tris, owner = [], []
        for i in range(world[0], sum(world)):
            s = S[i]
            # sky 0x4, nodraw 0x80
            if s[2] not in (1, 3) or s[6] < 3 or flags[s[0]] & 0x84:
                continue
            t = V[s[3]+I[s[5]:s[5]+s[6]], :3].reshape(-1, 3, 3)
            tris.append(t)
            owner.append(np.full(len(t), i))
        self.tris, self.owner, self.surfs = np.concatenate(tris).astype(float), np.concatenate(owner), len(S)
        a, b, c3 = self.tris[:, 0], self.tris[:, 1], self.tris[:, 2]
        self.normal = np.cross(c3-a, b-a)
        self.d = (self.normal*a).sum(1)

    def leaf(self, p):
        i = 0
        while i >= 0:
            q = self.planes[self.nodes[i][0]]
            i = self.nodes[i][1] if np.dot(q[:3], p)-q[3] >= 0 else self.nodes[i][2]
        return self.leafs[-1-i]

    def view(self, eye, yaw, pitch=5):
        cluster = self.leaf(eye)[0]
        y, q = np.radians(yaw), np.radians(pitch)
        ahead = np.array([np.cos(y)*np.cos(q), np.sin(y)*np.cos(q), -np.sin(q)])
        right = np.array([np.sin(y), -np.cos(y), 0])
        up = np.cross(right, ahead)
        frustum = [(ahead, 4)] + [((ahead*k+s*v)/np.hypot(k, 1), 0) for v, k in ((right, 1/F), (up, H/W/F)) for s in (1, -1)]
        seen = np.zeros(self.surfs, bool)
        for f in self.leafs[(self.leafs[:, 0] >= 0) & self.vis[cluster][np.maximum(self.leafs[:, 0], 0)]]:
            lo, hi = f[2:5]-eye, f[5:8]-eye
            if all((np.where(n > 0, hi, lo)*n).sum() >= m for n, m in frustum):
                seen[self.leafsurfs[f[8]:f[8]+f[9]]] = True
        pick = seen[self.owner]
        drawn = int(pick.sum())
        # Single-sided: back faces cost no pixels.
        pick &= (self.normal@eye) > self.d
        ids = np.flatnonzero(pick)
        rel = self.tris[ids]-eye
        cam = np.stack([rel@right, rel@up, rel@ahead], 2)
        cam, ids = clip(cam, ids)
        z, owner = np.zeros((H, W)), np.full((H, W), -1, "i4")
        painted = raster(cam, ids, z, owner)
        return drawn, painted/(W*H), len(np.unique(self.owner[owner[owner >= 0]])), len(np.unique(self.owner[ids])), \
            int(seen.sum()), z, owner


def clip(cam, ids, near=4.0):
    ahead = cam[:, :, 2] > near
    k = ahead.sum(1)
    out, who = [cam[k == 3]], [ids[k == 3]]
    for t, i, a in zip(cam[(k == 1) | (k == 2)], ids[(k == 1) | (k == 2)], ahead[(k == 1) | (k == 2)]):
        poly = []
        for m in range(3):
            p, q = t[m], t[(m+1) % 3]
            if a[m]:
                poly.append(p)
            if a[m] != a[(m+1) % 3]:
                poly.append(p+(q-p)*(near-p[2])/(q[2]-p[2]))
        for m in range(1, len(poly)-1):
            out.append(np.array([[poly[0], poly[m], poly[m+1]]]))
            who.append(np.array([i]))
    return np.concatenate(out), np.concatenate(who)


def tour(mapname):
    for x, y, z in json.loads((ROOT/'views'/'perf'/f'{mapname}.json').read_text())['spots']:
        for yaw in (0, 90, 180, 270):
            yield np.array([x, y, z+40.]), yaw


def main():
    a = argparse.ArgumentParser()
    a.add_argument('map')
    a.add_argument('bsp')
    a.add_argument('--views', action='store_true')
    a = a.parse_args()
    m, rows = Map(a.bsp), []
    for eye, yaw in tour(a.map):
        v = m.view(eye, yaw)
        rows.append(v[:5])
        if a.views:
            print(eye.astype(int), yaw, f'{v[0]} tris, {v[1]:.2f} layers, {v[4]} surfaces drawn, {v[2]} of them seen')
    r = np.array(rows, float)
    print(f'{a.map}: triangles {r[:,0].mean():.0f} (90th {np.percentile(r[:,0],90):.0f}, most {r[:,0].max():.0f}); '
          f'layers {r[:,1].mean():.2f} (90th {np.percentile(r[:,1],90):.2f}, most {r[:,1].max():.2f}); '
          f'surfaces drawn {r[:,4].mean():.0f}, seen {r[:,2].mean():.0f}; clusters {len(m.vis)}, '
          f'visible {m.vis.mean():.1%}')


if __name__ == '__main__':
    main()
