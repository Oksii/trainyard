"""The command map, drawn from the compiled BSP (variant D).

Every up-facing surface is rasterised top-down. Over places a player can
reach, anything more than a head above the walk grid is lifted off, so rooms
show their floors. The palette is flat: turf, cream floors under cover, slate
roofs, wood and steel for the track, ink where the height steps. Outside the
play area is black behind an ochre keyline. The hand-drawn trees and gold
door marks from the old levelshot are drawn over it.

    python3 tools/trainyard_cmap.py build/trainyard/trainyard.pk3 out.png
"""
import collections
import io
import sys
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from claude_map import bsp as bspfile, mapscript  # noqa: E402
from claude_map.commandmap import square  # noqa: E402
from claude_map.routes import MapRoutes, State  # noqa: E402
from layouts.trainyard_ground import xy  # noqa: E402

SIDE = 2048
INK = np.array([16, 19, 24.])
KEYLINE = (235, 206, 134)
PALETTE = {
    'grass': (114, 132, 72), 'floor': (240, 227, 194), 'roof': (52, 62, 76),
    'wood': (112, 74, 40), 'rail': (14, 14, 16), 'bed': (150, 146, 138), 'ground': None,
}
WOOD = ('wood/wood_m06a',)
RAIL = ('ametal_m02', 'girder03', 'metal_m04dg', 'metal_m03')
HEAD = 72      # a surface this far above the highest walkable floor is lifted off
COVER = 140    # a floor with something this far over it is indoors


class Textures:
    """Average colours of shaders' images, from the build's own files first."""
    def __init__(self, files, etmain):
        self.files = files
        self.archives = [zipfile.ZipFile(p) for p in sorted(Path(etmain).glob('*.pk3'))]
        self.names = [set(a.namelist()) for a in self.archives]
        self.cache = {}

    def read(self, name):
        if name in self.files:
            return self.files[name]
        for a, n in zip(self.archives, self.names):
            if name in n:
                return a.read(name)
        return None

    def colour(self, shader):
        if shader not in self.cache:
            data = next((d for ext in ('.jpg', '.tga', '.png') if (d := self.read(shader+ext))), None)
            c = None
            if data:
                arr = np.asarray(Image.open(io.BytesIO(data)).convert('RGBA').resize((16, 16))).astype(float)
                w = arr[..., 3:4]/255 + 1e-6
                c = (arr[..., :3]*w).sum((0, 1))/w.sum()
            self.cache[shader] = c
        return self.cache[shader]


def reachable(bsp, script):
    """Walk-grid positions reachable from both first spawns, every gate open."""
    r = MapRoutes(bsp, script)
    g = r.grid(State(open=frozenset({'*gate*', '*entry*', 'side_gate', 'generator', 'coupler',
                                 'south_open', 'runaway*'})))
    seen = {n for team in ('allies', 'axis') for p in r.first_spawns(team)
            if (n := g.nearest(p)) is not None}
    q = collections.deque(seen)
    while q:
        n = q.popleft()
        for k in range(g.indptr[n], g.indptr[n+1]):
            d = g.edge_dst[k]
            if d not in seen:
                seen.add(d)
                q.append(d)
    return np.array([g.position(n) for n in seen])


def maxf(a, r):
    out = a.copy()
    for axis in (0, 1):
        src = out.copy()
        for d in range(1, r+1):
            out = np.maximum(out, np.roll(src, d, axis))
            out = np.maximum(out, np.roll(src, -d, axis))
    return out


# Entities drawn on the map: the carriage, the rail gates and what blocks the tracks.
STANDING = {'carriage', 'rail_gate_east', 'rail_gate_west', 'wash_gate_west', 'runaway_block_a', 'runaway_block_b',
            'runaway_barricade'}


def render(bsp_path, stage, yard, files=None, etmain=None):
    left, top, right, bottom = square(stage)
    scale = SIDE/(right-left)

    def px(x, y):
        return (x-left)*scale, (top-y)*scale

    def pt(u, v):
        return px(*xy(u, v))

    bsp = bspfile.load(bsp_path)
    script = mapscript.find(bsp_path, bsp.name)
    # The world, and what stands in it from the start as an entity of its own.
    parts = [bsp.triangles(0)]
    for e in bsp.entities:
        if e.get('targetname', '') in STANDING and e.get('model', '').startswith('*'):
            parts.append(bsp.triangles(int(e['model'][1:]), tuple(map(float, e.get('origin', '0 0 0').split()))))
    T, N, S = (np.concatenate(p) for p in zip(*parts))
    names = bsp.shader_names
    tex = Textures(files or {}, etmain or Path.home()/'Games/ETLegacy-dev/etmain')

    # Per-shader kind and colour.
    kinds, colours = [], []
    for n in names:
        if ('common/' in n or 'sky' in n or 'leaves' in n or n.startswith('textures/alpha/mesh')
                or n.endswith(('/pool', '/glass'))):
            kinds.append('skip')
        elif 'lmterrain' in n or n.startswith(stage.name+'/') or 'turf' in n or 'grass' in n:
            kinds.append('grass')
        elif n.endswith('/trackbed'):
            kinds.append('gravel')
        elif n.endswith(WOOD):
            kinds.append('wood')
        elif n.endswith(RAIL):
            kinds.append('rail')
        elif 'roof' in n:
            kinds.append('roof')
        else:
            kinds.append('ground')
        c = tex.colour(n)
        colours.append(c if c is not None else np.array([128, 128, 128.]))
    KIND = ['skip', 'grass', 'wood', 'rail', 'roof', 'ground', 'gravel']
    kind = np.array([KIND.index(k) for k in kinds])[S]
    colour = np.array(colours)[S]
    keep = (N[:, 2] > .15) & (kind != 0)

    # Head height over the walk grid.
    P = reachable(bsp, script)
    x, y = px(P[:, 0], P[:, 1])
    ok = (x >= 0) & (x < SIDE) & (y >= 0) & (y < SIDE)
    xi, yi, zs = x[ok].astype(int), y[ok].astype(int), P[ok, 2]
    floor = np.full((SIDE, SIDE), -np.inf)
    lowest = np.full((SIDE, SIDE), np.inf)
    for dx in range(-2, 3):
        for dy in range(-2, 3):
            at = (np.clip(yi+dy, 0, SIDE-1), np.clip(xi+dx, 0, SIDE-1))
            np.maximum.at(floor, at, zs)
            np.minimum.at(lowest, at, zs)
    # A floor counts for a little way round it, but only over places that are reachable at some level: walls and
    # parked wagons on the deck have no walkable top, and the canal under the deck must not lift them off.
    reach = np.isfinite(floor)
    floor = np.where(reach, maxf(np.where(reach, floor, -1e4), 40), -np.inf)
    cut = np.where(reach, floor+HEAD, np.inf)

    # Play area: the walk grid grown a little, holes filled.
    occ = np.zeros((SIDE, SIDE), 'uint8')
    occ[yi, xi] = 255
    m = Image.fromarray(maxf(occ, 12)).copy()
    ImageDraw.floodfill(m, (0, 0), 128)
    m = Image.fromarray(np.where(np.asarray(m) == 128, 0, 255).astype('uint8'))
    inside = np.asarray(m.filter(ImageFilter.GaussianBlur(5))) > 127

    # Rasterise twice: everything (what is overhead), and below head height.
    feats = np.concatenate([colour, kind[:, None].astype(float)], 1)
    ztop, _ = raster(T, keep, feats, px)
    zcut, fcut = raster(T, keep, feats, px, cut)
    empty = zcut < -1e8
    k = fcut[..., 3].round().astype(int)
    tc = fcut[..., :3]
    covered = np.isfinite(cut) & (ztop > floor + COVER)
    nearfloor = maxf(np.where(np.isfinite(floor), floor, -1e4), 14)
    high = zcut > np.maximum(nearfloor, -1e3) + 90

    img = np.zeros((SIDE, SIDE, 3))
    # Outdoor ground keeps its own texture colour, with more contrast.
    lift = 255*(tc/255)**.7
    grey = lift.mean(-1, keepdims=True)
    img[:] = np.clip(128 + (lift - 128)*1.25 + (lift - grey)*.7, 0, 255)
    img[k == 1] = PALETTE['grass']
    # The track: a ballast bed wherever sleepers are dense, then sleepers
    # and rails thickened a pixel so they read at compass size.
    ties = (k == 2) & ~covered
    density = np.asarray(Image.fromarray((ties*255).astype('uint8')).filter(ImageFilter.BoxBlur(9)))/255
    near_rail = maxf((k == 3).astype('uint8'), 8).astype(bool)
    bed = (density > .1) & near_rail & ~covered
    img[bed | ((k == 6) & ~covered)] = PALETTE['bed']
    img[(k == 2) & ~bed] = PALETTE['wood']
    img[maxf(ties.astype('uint8'), 1).astype(bool) & bed] = PALETTE['wood']
    rails = (k == 3) & bed
    img[maxf(rails.astype('uint8'), 1).astype(bool) & bed] = PALETTE['rail']
    img[(k == 3) & ~bed] = PALETTE['rail']
    # Indoors reads cream; grass under a bridge stays grass, in shade.
    img[covered & (k != 3) & (k != 1)] = PALETTE['floor']
    img[covered & (k == 1)] = np.array(PALETTE['grass'])*.72
    # So do the tracks under the viaduct and the footbridges.
    gravel = covered & (k == 6)
    img[gravel] = np.array(PALETTE['bed'])*.72
    img[covered & (k == 2) & maxf(gravel.astype('uint8'), 6).astype(bool)] = np.array(PALETTE['wood'])*.72
    roof = (~np.isfinite(cut)) & (high | (k == 4))
    img[roof] = PALETTE['roof']

    # Hill shade from the height field, then ink on height steps.
    z = np.where(empty, np.nan, zcut)
    gy, gx = np.gradient(np.nan_to_num(z, nan=np.nanmin(z)))
    img *= np.clip(1 - .010*(gx - gy), .7, 1.2)[..., None]
    zz = np.where(empty, -2000, zcut)
    dz = np.maximum.reduce([abs(zz - np.roll(zz, s, a)) for a in (0, 1) for s in (1, -1)])
    edge = (dz > 30) & ~empty
    img[edge] = INK
    # Roofs get a lighter inner keyline like the old drawing.
    open_ = (~roof).astype('uint8')
    rim = roof & maxf(open_, 4).astype(bool) & ~maxf(open_, 2).astype(bool)
    img[rim] = (96, 106, 112)

    # Passages below ground (the underpass): a shade over what lies on top
    # and a dashed outline, like the old drawing's edges below.
    below = np.isfinite(lowest) & (lowest < 20) & (floor - lowest > 150)
    # Only the yard's own underground rooms: the canal under the deck is not drawn.
    area = np.zeros_like(below)
    for a, b, c, d in getattr(yard, 'underground', []):
        (x0, y0), (x1, y1) = pt(a, b), pt(c, d)
        area[int(min(y0, y1)):int(max(y0, y1)), int(min(x0, x1)):int(max(x0, x1))] = True
    below &= area
    bm = Image.fromarray((maxf(below.astype('uint8'), 3)*255).astype('uint8')).filter(ImageFilter.GaussianBlur(3))
    below = np.asarray(bm) > 127
    img[below] = img[below]*.5 + np.array((58, 44, 32))*.5
    ring = below & ~(np.asarray(bm.filter(ImageFilter.MinFilter(7))) > 127)
    yy, xx = np.mgrid[0:SIDE, 0:SIDE]
    img[ring & (((xx + yy)//10) % 2 == 0)] = (255, 220, 120)

    # Where the Allies plant or destroy (objectives the Axis defend): a faint red over the objective's trigger and a
    # red outline. The game draws the icons; this shows the area.
    for e in yard.entities:
        if e.classname != 'trigger_objective_info' or not int(e.keys.get('spawnflags', '0')) & 1:
            continue
        for b in e.brushes:
            if not hasattr(b, 'mins'):
                continue
            (x0, y0, _), (x1, y1, _) = b.mins, b.maxs
            (a, c), (d, f) = px(x0, y1), px(x1, y0)
            a, c, d, f = int(a), int(c), int(np.ceil(d)), int(np.ceil(f))
            img[c:f, a:d] = img[c:f, a:d]*.8 + np.array((230, 74, 62))*.2
            for r0, r1, q0, q1 in ((c, c+2, a, d), (f-2, f, a, d), (c, f, a, a+2), (c, f, d-2, d)):
                img[r0:r1, q0:q1] = img[r0:r1, q0:q1]*.35 + np.array((226, 84, 70))*.65

    img[~inside] = 0
    image = Image.fromarray(np.clip(img, 0, 255).astype('uint8'))
    draw = ImageDraw.Draw(image)

    def disc(u, v, r, fill, outline=None, w=2):
        (a, b), (c, d) = pt(u-r, v-r), pt(u+r, v+r)
        draw.ellipse([min(a, c), min(b, d), max(a, c), max(b, d)], fill, outline, w)

    # The old levelshot's trees and doors.
    for u, v, h in yard.trees:
        cx, cy = pt(u, v)
        if not (0 <= cx < SIDE and 0 <= cy < SIDE and inside[int(cy), int(cx)]):
            continue
        r = h/132
        disc(u+.65, v+.7, r, (60, 70, 34))
        disc(u, v, r, (62, 104, 40), (30, 52, 26))
        disc(u-.35, v-.5, r*.58, (110, 146, 56))
        disc(u, v, .44, tuple(INK.astype(int)))
    for a, b, c, d in yard.map_doors + EXTRA_DOORS:
        (x0, y0), (x1, y1) = pt(a, b), pt(c, d)
        draw.rectangle([min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)], (255, 218, 103))

    # Keyline round the play area and a soft shadow inside it.
    edge_mask = Image.fromarray((inside*255).astype('uint8'))
    ring = np.asarray(edge_mask.filter(ImageFilter.MaxFilter(7))) & ~np.asarray(edge_mask)
    out = np.asarray(image).astype(float)
    out[ring > 0] = KEYLINE
    shadow = np.asarray(edge_mask.filter(ImageFilter.GaussianBlur(24)))/255
    out *= (.72 + .28*shadow)[..., None]
    image = Image.fromarray(np.clip(out, 0, 255).astype('uint8')).resize((1024, 1024), Image.Resampling.LANCZOS)
    a = np.asarray(image).astype(float)
    grain = np.random.default_rng(42).normal(0, 4, a.shape[:2])
    return Image.fromarray(np.clip(a*(1 + grain/150)[..., None], 0, 255).astype('uint8'))


# Doors drawn besides yard.map_doors.
EXTRA_DOORS = [(300.75, 1088.3, 302, 1092.7), (384.5, 1039, 388.5, 1041.8),
               (284, 1107, 287.5, 1109), (298, 1088, 299.6, 1092.8), (283, 1059, 287.5, 1060)]


def raster(T, keep, feats, px, cut=None):
    """Topmost kept triangle per pixel (below cut, if given): z and features."""
    zbuf = np.full((SIDE, SIDE), -1e9)
    fbuf = np.zeros((SIDE, SIDE, feats.shape[1]))
    idx = np.flatnonzero(keep)
    X, Y = px(T[idx, :, 0], T[idx, :, 1])
    Z = T[idx, :, 2]
    for j, i in enumerate(idx):
        xs, ys, z = X[j], Y[j], Z[j]
        x0, x1 = max(int(xs.min()), 0), min(int(np.ceil(xs.max())), SIDE-1)
        y0, y1 = max(int(ys.min()), 0), min(int(np.ceil(ys.max())), SIDE-1)
        if x1 < x0 or y1 < y0:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1+1)+.5, np.arange(y0, y1+1)+.5)
        d = (ys[1]-ys[2])*(xs[0]-xs[2]) + (xs[2]-xs[1])*(ys[0]-ys[2])
        if abs(d) < 1e-9:
            continue
        l1 = ((ys[1]-ys[2])*(gx-xs[2]) + (xs[2]-xs[1])*(gy-ys[2]))/d
        l2 = ((ys[2]-ys[0])*(gx-xs[2]) + (xs[0]-xs[2])*(gy-ys[2]))/d
        l3 = 1 - l1 - l2
        inside = (l1 >= -1e-3) & (l2 >= -1e-3) & (l3 >= -1e-3)
        zz = l1*z[0] + l2*z[1] + l3*z[2]
        if cut is not None:
            inside &= zz <= cut[y0:y1+1, x0:x1+1]
        sub = zbuf[y0:y1+1, x0:x1+1]
        upd = inside & (zz > sub)
        if upd.any():
            sub[upd] = zz[upd]
            fbuf[y0:y1+1, x0:x1+1][upd] = feats[i]
    return zbuf, fbuf


if __name__ == '__main__':
    from layouts.trainyard import Yard
    pk3, target = sys.argv[1:3]
    yard = Yard()
    yard.build()
    with zipfile.ZipFile(pk3) as z:
        files = {n: z.read(n) for n in z.namelist() if n.startswith('textures/')}
    render(pk3, yard.stage, yard, files).save(target)
