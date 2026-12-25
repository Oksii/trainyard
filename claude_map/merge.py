"""Draw the small surfaces of one group (detailvis.py) that share a material as one surface.

The compiler leaves a surface for every face, 2-4 triangles each. The OpenGL renderer looks at, sorts and copies each of
them on its own, and that is what its frames go into on this map. Surfaces of one direction are joined
as one flat surface whose first corner lies furthest back, since the engine throws a flat surface away by its first
corner's plane; `turns` also joins what faces different ways, as triangles that are never thrown away.

`add` leaves the joined surfaces after all others; `settle` then puts them in the originals' place.
"""
import struct
from collections import defaultdict

import numpy as np

from .detailvis import _write

SHADERS, NODES, LEAFS, LEAFSURFS, MODELS, VERTS, INDEXES, SURFACES = 1, 3, 4, 5, 7, 10, 11, 13
MOST = 1000            # corners a surface
TRUE = .99999          # cosine between a surface's stored normal and its triangles'
FACING = slice(21, 24) # a surface's normal, the last of its three light vectors; the engine culls by it


def visited(nodes, count):
    """Which of `count` leaves hang on the world's tree. The compiler gives every moving part a leaf too, which the
    engine never reads: it takes a part's surfaces from its model."""
    found, todo = np.zeros(count, bool), [0]
    while todo:
        for child in nodes[todo.pop()][1:3].tolist():
            if child < 0:
                found[-child-1] = True
            else:
                todo.append(child)
    return found


def untrue(surfaces, xyz, index):
    """Flat surfaces that the engine could throw away while part of them faces the viewer, from any place at all."""
    found, normals = [], surfaces[:, FACING].copy().view('<f4').astype(float)
    for i in np.flatnonzero(np.abs(normals).sum(1) > 0):
        s, n = surfaces[i], normals[i]
        if s[2] not in (1, 3) or s[6] < 3:
            continue
        t = xyz[s[3]+index[s[5]:s[5]+s[6]]].reshape(-1, 3, 3).astype(float)
        faces = np.cross(t[:, 2]-t[:, 0], t[:, 1]-t[:, 0])
        size = np.linalg.norm(faces, axis=1)
        real = size > 1
        if (faces[real]@n < TRUE*size[real]).any() or (t@n).min() < xyz[s[3]].astype(float)@n-4:
            found.append(i)
    return found


def loosen(path, report=print):
    """Take the plane off those surfaces: without one the engine never throws them away for facing elsewhere."""
    data = path.read_bytes()
    where = [struct.unpack_from('<ii', data, 8+8*i) for i in range(17)]
    lumps = [data[o:o+n] for o, n in where]
    surfaces = np.frombuffer(lumps[SURFACES], '<i4').reshape(-1, 26).copy()
    found = untrue(surfaces, np.frombuffer(lumps[VERTS], '<f4').reshape(-1, 11)[:, :3], np.frombuffer(lumps[INDEXES], '<i4'))
    for i in found:
        surfaces[i, FACING] = 0
    lumps[SURFACES] = surfaces.tobytes()
    _write(path, data, where, lumps)
    report(f'plane taken off {len(found)} of {len(surfaces)} surfaces that do not face the way they say')


def check(corners, index, normal):
    """Stop the build if the engine could throw a joined flat surface away while part of it faces the viewer: it does so
    8 units behind the plane through the first corner. In a8 the normal was read one column off, and walls, floors and
    ramps vanished with the viewer's height."""
    a, b, c = np.moveaxis(corners[index].reshape(-1, 3, 3), 1, 0)
    faces = np.cross(c-a, b-a)
    size = np.linalg.norm(faces, axis=1)
    real = size > 1
    assert (faces[real]@normal >= .99*size[real]).all(), f'joined surfaces do not all face {normal}'
    assert (corners@normal).min() >= corners[0]@normal-4, 'a joined surface has a corner far behind its first'


def add(path, turns=0, skip=(), report=print):
    """turns: surfaces with at most so many triangles are joined whatever way they face. skip: shaders left alone."""
    data = path.read_bytes()
    where = [struct.unpack_from('<ii', data, 8+8*i) for i in range(17)]
    lumps = [data[o:o+n] for o, n in where]
    arr = lambda n, t, w: np.frombuffer(lumps[n], t).reshape(-1, w)
    names = [lumps[SHADERS][i:i+64].split(b'\0')[0].decode().lower() for i in range(0, len(lumps[SHADERS]), 72)]
    leave = {i for i, n in enumerate(names) if n in skip}

    def true(i):
        """Whether all of a flat surface faces the way it says. The compiler makes a few that do not."""
        s = surfaces[i]
        a, b, c = np.moveaxis(xyz[s[3]+index[s[5]:s[5]+s[6]]].reshape(-1, 3, 3).astype(float), 1, 0)
        faces = np.cross(c-a, b-a)
        size = np.linalg.norm(faces, axis=1)
        return (faces@normals[i] >= .995*size)[size > 1].all()
    surfaces, leafs = arr(SURFACES, '<i4', 26), arr(LEAFS, '<i4', 12).copy()
    leafs[~visited(arr(NODES, '<i4', 9), len(leafs)), 8:10] = 0
    leafsurfs = arr(LEAFSURFS, '<i4', 1)[:, 0]
    verts, index = arr(VERTS, 'u1', 44), arr(INDEXES, '<i4', 1)[:, 0]
    xyz, normals = arr(VERTS, '<f4', 11)[:, :3], arr(SURFACES, '<f4', 26)[:, FACING]
    uses = np.bincount(leafsurfs, minlength=len(surfaces))
    new_v, new_i, new_s, refs = [], [], [], []
    nv, ni, gone = len(verts), len(index), 0
    for q in leafs:
        own = leafsurfs[q[8]:q[8]+q[9]].tolist()
        keep, piles = [], defaultdict(list)
        for i in own:
            s = surfaces[i]
            if s[2] not in (1, 3) or uses[i] != 1 or s[0] in leave or s[6] < 3:
                keep.append(i)
                continue
            n = tuple(np.round(normals[i], 3)+0.) if s[2] == 1 else (0., 0., 0.)
            if any(n) and s[6] > 3*turns and not true(i):
                keep.append(i)
                continue
            piles[int(s[0]), int(s[1]), int(s[7]), None if not any(n) or s[6] <= 3*turns else n].append(i)
        for (*_, n), pile in piles.items():
            if n:
                pile.sort(key=lambda i: float(xyz[surfaces[i][3]]@np.array(n)))
            while pile:
                take, corners = [], 0
                while pile and (not take or corners+surfaces[pile[0]][4] <= MOST):
                    corners += surfaces[pile[0]][4]
                    take.append(pile.pop(0))
                if len(take) == 1:
                    keep += take
                    continue
                r, at = surfaces[take[0]].copy(), 0
                for i in take:
                    s = surfaces[i]
                    new_v.append(verts[s[3]:s[3]+s[4]])
                    new_i.append(index[s[5]:s[5]+s[6]]+at)
                    at += s[4]
                count = sum(int(surfaces[i][6]) for i in take)
                r[2:7] = 1 if n else 3, nv, at, ni, count
                if not n:
                    r[FACING] = 0
                else:
                    check(np.concatenate(new_v[-len(take):]).view('<f4').reshape(-1, 11)[:, :3].astype(float),
                          np.concatenate(new_i[-len(take):]), r[FACING].view('<f4').astype(float))
                keep.append(len(surfaces)+len(new_s))
                new_s.append(r)
                nv, ni, gone = nv+at, ni+count, gone+len(take)
        q[8], q[9] = len(refs), len(keep)
        refs += keep
    if new_s:
        lumps[VERTS] += np.concatenate(new_v).tobytes()
        lumps[INDEXES] += np.concatenate(new_i).astype('<i4').tobytes()
        lumps[SURFACES] += np.array(new_s, '<i4').tobytes()
        lumps[LEAFS], lumps[LEAFSURFS] = leafs.tobytes(), np.array(refs, '<i4').tobytes()
        _write(path, data, where, lumps)
    report(f'merge: {gone} surfaces drawn as {len(new_s)}; the leaves hold {len(refs)}, {len(leafsurfs)} before')


def settle(path, apart=(), report=print):
    """Put the surfaces the leaves draw in the world model's own range, and leave out those they no longer name.
    A client holds every surface of the file: with the originals beside the joined ones the map did not load in
    96 MB. Tools that read the world's surfaces find the joined ones too. `apart`: shaders whose surfaces
    stay outside the range, as the depth copies must."""
    data = path.read_bytes()
    where = [struct.unpack_from('<ii', data, 8+8*i) for i in range(17)]
    lumps = [data[o:o+n] for o, n in where]
    arr = lambda n, t, w: np.frombuffer(lumps[n], t).reshape(-1, w)
    names = [lumps[SHADERS][i:i+64].split(b'\0')[0].decode().lower() for i in range(0, len(lumps[SHADERS]), 72)]
    away = np.isin(arr(SURFACES, '<i4', 26)[:, 0], [i for i, n in enumerate(names) if n in apart])
    surfaces, models = arr(SURFACES, '<i4', 26).copy(), arr(MODELS, '<i4', 10).copy()
    leafs, old, refs = arr(LEAFS, '<i4', 12).copy(), arr(LEAFSURFS, '<i4', 1)[:, 0], []
    leafs[~visited(arr(NODES, '<i4', 9), len(leafs)), 8:10] = 0
    at = 0
    for q in leafs:
        refs.append(old[q[8]:q[8]+q[9]])
        q[8] = at
        at += int(q[9])
    leafsurfs, verts, index = np.concatenate(refs), arr(VERTS, 'u1', 44), arr(INDEXES, '<i4', 1)[:, 0]
    named = np.zeros(len(surfaces), bool)
    named[leafsurfs] = True
    moving = np.zeros(len(surfaces), bool)
    for m in models[1:]:
        moving[m[6]:m[6]+m[7]] = True
    order = [np.flatnonzero(named & ~moving & ~away)]
    starts, end = [0], len(order[0])
    for m in models[1:]:
        order.append(np.arange(m[6], m[6]+m[7]))
        starts.append(end)
        end += m[7]
    order.append(np.flatnonzero(named & ~moving & away))
    order = np.concatenate(order)
    assert len(np.unique(order)) == len(order), 'two models share a surface'
    models[0, 7] = len(np.flatnonzero(named & ~moving & ~away))
    models[:, 6] = starts
    new = np.full(len(surfaces), -1)
    new[order] = np.arange(len(order))
    surfaces, before = surfaces[order], len(surfaces)
    new_v, new_i, at_v, at_i, had = [], [], 0, 0, {}
    for s in surfaces:                       # depth copies share the corners of what they copy
        for first, count, lump, out in ((3, 4, verts, new_v), (5, 6, index, new_i)):
            key = first, int(s[first]), int(s[count])
            if key not in had:
                had[key] = at_v if first == 3 else at_i
                out.append(lump[s[first]:s[first]+s[count]])
                if first == 3:
                    at_v += key[2]
                else:
                    at_i += key[2]
            s[first] = had[key]
    lumps[SURFACES], lumps[MODELS] = surfaces.tobytes(), models.tobytes()
    lumps[LEAFS], lumps[LEAFSURFS] = leafs.tobytes(), new[leafsurfs].astype('<i4').tobytes()
    lumps[VERTS], lumps[INDEXES] = np.concatenate(new_v).tobytes(), np.concatenate(new_i).astype('<i4').tobytes()
    assert (new[leafsurfs] >= 0).all()
    _write(path, data, where, lumps)
    report(f'surfaces in the file: {before} before, {len(surfaces)} now, {models[0, 7]} of them the world\'s own')
