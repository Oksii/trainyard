"""Draw every surface only from where it can be seen.

A vis leaf of the open yard is up to 1024 units across, and whoever sees a corner of it
draws all that is in it: nine tenths of the triangles in the worst views were hidden, and
the hidden walls among them still cost the graphics card time even with the depth pass.
Here the world's surfaces leave their leaves for groups
of their own, and which leaf sees which group is measured, by drawing the map in software
from many points in each leaf.

The groups are leaves that only the renderer reaches: they hang below a new root node
whose plane has the whole map on its other side, and have clusters of their own. The
map's own leaves and their vis stay as they were, so what the server sends (players,
items, movers) and all collision are untouched. A leaf draws what vis let it see before and is
in sight, and the little that is in sight though vis left it out.

A group missed by the sampling would be a hole in the picture, so what is near a leaf, and
what the leaves that touch it see, is always drawn, and the result is checked from new
points each time; the build prints what those miss.
"""
import ctypes
import re
import struct
import subprocess
import tempfile
from pathlib import Path

import numpy as np

SHADERS, PLANES, NODES, LEAFS, LEAFSURFS, MODELS, BRUSHES, SIDES, VERTS, INDEXES, SURFACES, VIS = \
    1, 2, 3, 4, 5, 7, 8, 9, 10, 11, 13, 16
LEAFBRUSHES = 6
SKY = 4                 # surface flag
GRID = 224, 224, 160    # size of a group
STEP = 80, 80, 56       # distance between the points a leaf is looked from
# Points a leaf: with 4 and 60 thin slots and the largest leaves missed up to a fifth of the picture (a7 to a9).
LEAST, MOST = 12, 200
NEAR = 256              # what is this close to a leaf is always drawn
PIXELS = 256            # a view's width; six views a point
TWO_SIDED = re.compile(r'^\s*cull\s+(none|disable|twosided)', re.I | re.M)


def _library(folder):
    subprocess.run(['gcc', '-O3', '-march=native', '-ffast-math', '-fopenmp', '-shared', '-fPIC', '-o', f'{folder}/look.so',
                    str(Path(__file__).with_name('detailvis.c')), '-lm'], check=True)
    return ctypes.CDLL(f'{folder}/look.so')


def _two_sided(scripts):
    found = set()
    for text in scripts:
        text = re.sub(r'//[^\n]*', '', text)
        for name, body in re.findall(r'^[ \t]*([\w/\-.]+)[ \t]*\r?\n\s*\{((?:[^{}]|\{[^{}]*\})*)\}', text, re.M):
            if TWO_SIDED.search(body):
                found.add(name.lower())
    return found


def _write(path, data, where, lumps):
    begin_at = min(o for o, _ in where)
    head, body = bytearray(data[:begin_at]), b''
    for i, lump in enumerate(lumps):
        struct.pack_into('<ii', head, 8+8*i, begin_at+len(body), len(lump))
        body += lump+bytes(-len(lump) % 4)
    path.write_bytes(bytes(head)+body)


def add(path, scripts, see_through, seed=1, report=print, eyes=()):
    """Regroup the BSP at path. see_through: names of the shaders one can look through. eyes: places to look from
    besides, where players are known to be."""
    data = path.read_bytes()
    where = [struct.unpack_from('<ii', data, 8+8*i) for i in range(17)]
    lumps = [data[o:o+n] for o, n in where]
    arr = lambda n, t, w: np.frombuffer(lumps[n], t).reshape(-1, w)
    names = [lumps[SHADERS][i:i+64].split(b'\0')[0].decode().lower() for i in range(0, len(lumps[SHADERS]), 72)]
    flags = np.array([struct.unpack_from('<ii', lumps[SHADERS], i+64) for i in range(0, len(lumps[SHADERS]), 72)])
    planes, nodes, leafs = arr(PLANES, '<f4', 4), arr(NODES, '<i4', 9), arr(LEAFS, '<i4', 12)
    leafsurfs, surfaces = arr(LEAFSURFS, '<i4', 1)[:, 0], arr(SURFACES, '<i4', 26)
    xyz, index = arr(VERTS, '<f4', 11)[:, :3], arr(INDEXES, '<i4', 1)[:, 0]
    clusters, width = struct.unpack_from('<ii', lumps[VIS], 0)
    vis = np.unpackbits(np.frombuffer(lumps[VIS], 'u1', count=clusters*width, offset=8).reshape(clusters, width),
                        axis=1, bitorder='little')[:, :clusters].astype(bool)
    first, count = struct.unpack_from('<ii', lumps[MODELS], 24)
    both = _two_sided(scripts)

    # The world's triangles, and the surfaces to group.
    tri, owner, grouped = [], [], np.zeros(len(surfaces), bool)
    lo, hi = np.zeros((len(surfaces), 3)), np.zeros((len(surfaces), 3))
    for i in range(first, first+count):
        s = surfaces[i]
        if s[2] not in (1, 3) or s[6] < 3 or flags[s[0], 0] & 0x80:
            continue
        t = xyz[s[3]+index[s[5]:s[5]+s[6]]].reshape(-1, 3, 3)
        tri.append(t)
        owner.append(np.full(len(t), i))
        lo[i], hi[i] = t.min((0, 1)), t.max((0, 1))
        grouped[i] = not flags[s[0], 0] & SKY
    tri, owner = np.concatenate(tri).astype('f4'), np.concatenate(owner)
    normal = np.cross(tri[:, 2]-tri[:, 0], tri[:, 1]-tri[:, 0])
    plane = np.column_stack([normal, (normal*tri[:, 0]).sum(1)]).astype('f4')
    clear = np.array([n in see_through or n.startswith('models/') for n in names])
    twice = np.array([n in both for n in names]) | clear
    shader = surfaces[owner, 0]
    kind = ((~clear[shader])*1+twice[shader]*2).astype('u1')
    # The sky hides what is behind it from the look, not in the engine: it is drawn at the end of the world. Looked through,
    # it had the whole first stage drawn in the last one's sky (a9, b1).
    kind[(flags[shader, 0] & SKY) > 0] = 1

    # Groups: the surfaces of one box of the grid that vis has in the same leaf.
    home = np.full(len(surfaces), -1)
    for k in range(len(leafs)-1, -1, -1):
        if leafs[k, 0] >= 0:
            home[leafsurfs[leafs[k, 8]:leafs[k, 8]+leafs[k, 9]]] = k
    grouped &= home >= 0
    ids = np.flatnonzero(grouped)
    key = np.column_stack([np.floor((lo[ids]+hi[ids])/2/GRID), home[ids]]).astype(int)
    _, inverse = np.unique(key, axis=0, return_inverse=True)
    inverse = inverse.ravel()
    ngroups = int(inverse.max())+1
    group = np.full(len(surfaces), -1)
    group[ids] = inverse

    # What every cluster may see by the map's own vis.
    leaf_of = {int(q[0]): q for q in leafs if q[0] >= 0}
    has = np.zeros((clusters, ngroups), bool)      # clusters that hold a piece of a group
    for c, q in leaf_of.items():
        g = group[leafsurfs[q[8]:q[8]+q[9]]]
        has[c, g[g >= 0]] = True
    may = (vis.astype('f4')@has.astype('f4')) > 0
    # One looks at everything, not only at that: q3map2 leaves out a few pairs of leaves that do see each other, and
    # surfaces of a leaf (up to a fifth of the picture in a narrow place).
    drawn = np.flatnonzero(home[owner] >= 0).astype('i4')
    drawn = drawn[np.argsort(group[owner[drawn]], kind='stable')]
    block = np.append(np.unique(group[owner[drawn]], return_index=True)[1], len(drawn)).astype('i8')
    low, high = (f.reduceat(g(tri[drawn], 1), block[:-1], axis=0) for f, g in ((np.minimum, np.min), (np.maximum, np.max)))
    block_box = np.hstack([(low+high)/2, (high-low)/2+1]).astype('f4')

    # Points to look from, outside solid brushes.
    sides, brushes, inside = arr(SIDES, '<i4', 2), arr(BRUSHES, '<i4', 3), arr(LEAFBRUSHES, '<i4', 1)[:, 0]

    def leaf(p):
        i = 0
        while i >= 0:
            q = planes[nodes[i, 0]]
            i = nodes[i, 1] if q[:3]@p-q[3] >= 0 else nodes[i, 2]
        return leafs[-1-i, 0]

    def points(c, wanted, rng):
        q = leaf_of[c]
        solid = [planes[sides[b[0]:b[0]+b[1], 0]] for b in brushes[inside[q[10]:q[10]+q[11]]] if flags[b[2], 1] & 1]
        a, b, found = q[2:5].astype(float), q[5:8].astype(float), []
        for k in range(wanted*6):
            u = rng.random(3)
            if k % 3 == 0:                # a third at the walls, where one sees furthest round corners
                u[rng.integers(3)] = rng.integers(2)
            p = a+2+(b-a-4)*u
            if leaf(p) == c and not any((s[:, :3]@p < s[:, 3]).all() for s in solid):
                found.append(p)
                if len(found) == wanted:
                    break
        return found

    lib_dir = tempfile.TemporaryDirectory()
    lib = _library(lib_dir.name)
    ptr = lambda a: a.ctypes.data_as(ctypes.c_void_p)
    tg = group[owner].astype('i4')
    seen = np.zeros((clusters, ngroups), 'u1')

    def look(pts, cell, check=0):
        wrong, missed = np.zeros_like(seen) if check else np.zeros((1, 1), 'u1'), np.zeros(len(pts), 'i4')
        pts, cell = np.ascontiguousarray(pts, 'f4'), np.ascontiguousarray(cell, 'i4')
        lib.look(ptr(tri), ptr(plane), ptr(tg), ptr(kind), ptr(pts), ptr(cell), len(pts), ptr(drawn), ptr(block_box), ptr(block), ctypes.c_long(len(block)-1),
                 ngroups, PIXELS, check, ptr(seen), ptr(wrong), ptr(missed))
        return missed, wrong

    rng, pts, cell, blind = np.random.default_rng(seed), [], [], []
    for c, q in leaf_of.items():
        size = np.maximum(q[5:8]-q[2:5], 1)
        n = min(MOST, LEAST+int(np.prod(np.ceil(size/STEP))))
        got = points(c, n, rng)
        pts += got
        cell += [c]*len(got)
        if not got:
            blind.append(c)
    known = [(p, leaf(np.array(p, float))) for p in eyes]
    pts += [np.array(p, float) for p, c in known if c in leaf_of]
    cell += [c for _, c in known if c in leaf_of]
    look(pts, cell)
    seen[blind] = may[blind]
    # Whatever is close, and what the leaves that touch this one see, counts as seen: that
    # is where a point between the sampled ones could miss a large piece of the picture.
    lows, highs = (np.array([[f(axis) for axis in range(3)] for f in fs]) for fs in (
        [lambda k, g=g: lo[g, k].min() for g in (ids[inverse == n] for n in range(ngroups))],
        [lambda k, g=g: hi[g, k].max() for g in (ids[inverse == n] for n in range(ngroups))]))
    box = np.array([leaf_of[c][2:8] if c in leaf_of else [0]*6 for c in range(clusters)], float)

    def apart(a, b):
        return np.maximum(0, np.maximum(a[None, :3]-b[:, 3:], b[:, :3]-a[None, 3:])).max(1)

    touch = np.zeros((clusters, clusters), bool)
    groups_box = np.hstack([lows, highs])
    for c in leaf_of:
        seen[c, (apart(box[c], groups_box) < NEAR) & may[c]] = 1
        touch[c] = (apart(box[c], box) < 2) & vis[c]
    direct = seen.copy()
    seen = (((touch.astype('f4')@direct.astype('f4')) > 0) & may).astype('u1')
    seen |= direct
    # Look again from other points until what is missed is next to nothing.
    for turn in range(4):
        more, at = [], []
        for c, q in leaf_of.items():
            got = points(c, min(30, 6+int(np.prod(np.ceil(np.maximum(q[5:8]-q[2:5], 1)/STEP)))//4), rng)
            more += got
            at += [c]*len(got)
        missed, wrong = look(more, at, check=1)
        missed_most = np.sort(missed)[-20:]/(6*PIXELS**2)
        share = missed.sum()/(len(more)*6*PIXELS**2)
        report(f'detail vis: look {turn+1} from {len(more)} new points: {(missed > 0).mean():.1%} miss something, '
               f'{share:.5%} of the picture, worst {missed_most[-1]:.3%}, twentieth {missed_most[0]:.3%}')
        seen |= wrong if turn < 3 else 0
    lib_dir.cleanup()
    final = seen > 0
    report(f'detail vis: {(final & ~may).sum()} times a leaf sees a group that vis had left out')

    # The new leaves, their clusters and the tree above them.
    total = clusters+ngroups
    wide = (total+63)//64*8
    # Rows for the map's own clusters only. Nobody stands in a group, so the engine never looks a
    # group's row up; empty rows for them were most of 9 MB, which a client holds twice while it
    # loads, out of a hunk of 128 MB by default. (The experimental renderer2 reads every row.)
    bits = np.zeros((clusters, wide*8), bool)
    bits[:, :clusters], bits[:, clusters:total] = vis, final
    lumps[VIS] = struct.pack('<ii', total, wide)+np.packbits(bits, axis=1, bitorder='little').tobytes()
    new_leafs, surfs = leafs.copy(), []
    for q in new_leafs:
        own = [i for i in leafsurfs[q[8]:q[8]+q[9]] if group[i] < 0]
        q[8], q[9] = len(surfs), len(own)
        surfs += own
    extra, middle = [], []
    for g in range(ngroups):
        own = ids[inverse == g]
        a, b = np.floor(lo[own].min(0)).astype(int)-1, np.ceil(hi[own].max(0)).astype(int)+1
        extra.append([clusters+g, leafs[home[own[0]], 1], *a, *b, len(surfs), len(own), 0, 0])
        middle.append((a+b)/2)
        surfs += own.tolist()
    extra, middle = np.array(extra), np.array(middle)
    tree = [n.copy() for n in nodes]
    tree.append(tree[0].copy())                    # the old root moves to the end
    old_root = len(tree)-1

    def branch(which):
        if len(which) == 1:
            return -1-(len(leafs)+int(which[0]))
        axis = int(np.ptp(middle[which], axis=0).argmax())
        which = which[np.argsort(middle[which, axis])]
        me = len(tree)
        tree.append(None)
        kids = branch(which[:len(which)//2]), branch(which[len(which)//2:])
        tree[me] = np.array([len(planes), *kids, *extra[which, 2:5].min(0), *extra[which, 5:8].max(0)], '<i4')
        return me

    side = branch(np.arange(ngroups))
    tree[0] = np.array([len(planes), old_root, side, *nodes[0, 3:]], '<i4')
    tree[0][3:6] = np.minimum(tree[0][3:6], extra[:, 2:5].min(0))
    tree[0][6:9] = np.maximum(tree[0][6:9], extra[:, 5:8].max(0))
    lumps[PLANES] += struct.pack('<8f', 1, 0, 0, -262144, -1, 0, 0, 262144)
    lumps[NODES] = np.array(tree, '<i4').tobytes()
    lumps[LEAFS] = np.concatenate([new_leafs, extra]).astype('<i4').tobytes()
    lumps[LEAFSURFS] = np.array(surfs, '<i4').tobytes()
    _write(path, data, where, lumps)
    report(f'detail vis: {len(ids)} surfaces in {ngroups} groups, looked at from {len(pts)} points; '
           f'a leaf draws {final.sum(1).mean():.0f} groups where vis alone gave {may.sum(1).mean():.0f}')
