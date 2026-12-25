"""Take the landmine flag off parts of a compiled map.

Where a mine can go is a flag of the material, and blended ground shares its materials between a canal's bed and the
grass beside it. Here the triangles and brushes inside given areas change to a twin of their material that looks the
same and lacks the flag. The twins have names of their own, since r_debugShaderSurfaceFlags finds flags by name.
"""
import re
import struct
from itertools import combinations

import numpy as np

from .detailvis import _write

SHADERS, PLANES, LEAFSURFS, MODELS, BRUSHES, SIDES, VERTS, INDEXES, SURFACES = 1, 2, 5, 7, 8, 9, 10, 11, 13
LANDMINE = 0x80000000


def twin(name, prefix):
    return prefix+name.rsplit('/', 1)[1]


def twins(scripts, wanted, prefix):
    """Shader text of the twins of the materials whose names match the pattern `wanted`."""
    out = {}
    for text in scripts:
        for name, body in re.findall(r'^[ \t]*(textures/\S+)[ \t]*\r?\n\s*(\{(?:[^{}]|\{[^{}]*\})*\})', text, re.M):
            if re.fullmatch(wanted, name):
                body = re.sub(r'^[ \t]*(q3map_\w+|surfaceparm\s+landmine)[^\n]*\n', '', body, flags=re.M | re.I)
                out[twin(name, prefix)] = body
    return ''.join(f'{n}\n{b}\n' for n, b in out.items())


def _middle(planes):
    """Mean corner of a brush."""
    found = []
    for three in combinations(planes, 3):
        a = np.array([p[:3] for p in three], float)
        if abs(np.linalg.det(a)) > 1e-4:
            x = np.linalg.solve(a, [p[3] for p in three])
            if (planes[:, :3]@x <= planes[:, 3]+.2).all():
                found.append(np.round(x))
    return np.unique(found, axis=0).mean(0) if found else None


def clear(path, wanted, inside, prefix, everywhere=(), report=print):
    """wanted: pattern of the shared materials; inside(x, y): whether mines are barred there; everywhere: materials that
    lose the flag wherever they are."""
    data = path.read_bytes()
    where = [struct.unpack_from('<ii', data, 8+8*i) for i in range(17)]
    lumps = [data[o:o+n] for o, n in where]
    arr = lambda n, t, w: np.frombuffer(lumps[n], t).reshape(-1, w).copy()
    raw = bytearray(lumps[SHADERS])
    names = [raw[i:i+64].split(b'\0')[0].decode() for i in range(0, len(raw), 72)]
    new = {}
    for i, name in enumerate(names[:]):
        flags, contents = struct.unpack_from('<II', raw, 72*i+64)
        if name in everywhere:
            struct.pack_into('<I', raw, 72*i+64, flags & ~LANDMINE)
        elif re.fullmatch(wanted, name) and flags & LANDMINE:
            new[i] = len(raw)//72
            raw += twin(name, prefix).encode().ljust(64, b'\0')+struct.pack('<II', flags & ~LANDMINE, contents)
    # What players and mines stand on.
    planes, brushes, sides = arr(PLANES, '<f4', 4), arr(BRUSHES, '<i4', 3), arr(SIDES, '<i4', 2)
    changed = 0
    for first, count, _ in brushes:
        own = sides[first:first+count]
        if any(s in new for s in own[:, 1].tolist()):
            m = _middle(planes[own[:, 0]])
            if m is not None and inside(m[0], m[1]):
                own[:, 1] = [new.get(s, s) for s in own[:, 1].tolist()]
                changed += 1
    # What one sees. A surface over the edge becomes two on the same corners.
    surfaces, models = arr(SURFACES, '<i4', 26), arr(MODELS, '<i4', 10)
    xy, index, leafsurfs = arr(VERTS, '<f4', 11)[:, :2], arr(INDEXES, '<i4', 1)[:, 0], arr(LEAFSURFS, '<i4', 1)[:, 0]
    first, count = models[0, 6:8]
    assert first == 0
    extra, other = [], {}
    for i in range(count):
        s = surfaces[i]
        if s[0] not in new or s[2] not in (1, 3):
            continue
        tris = index[s[5]:s[5]+s[6]].reshape(-1, 3)
        barred = np.array([inside(*xy[s[3]+t].mean(0)) for t in tris])
        if barred.all():
            s[0] = new[s[0]]
        elif barred.any():
            index[s[5]:s[5]+s[6]] = np.concatenate([tris[~barred], tris[barred]]).ravel()
            part = s.copy()
            s[6] = 3*(~barred).sum()
            part[0], part[5], part[6] = new[part[0]], s[5]+s[6], 3*barred.sum()
            other[i] = count+len(extra)
            extra.append(part)
    if extra:
        more = len(extra)
        surfaces = np.concatenate([surfaces[:count], np.array(extra, '<i4'), surfaces[count:]])
        models[1:, 6] += more
        models[0, 7] += more
        leafs, refs = np.frombuffer(lumps[4], '<i4').reshape(-1, 12).copy(), []
        for q in leafs:
            own = leafsurfs[q[8]:q[8]+q[9]].tolist()
            own = [i+more if i >= count else i for i in own]+[other[i] for i in own if i in other]
            q[8], q[9] = len(refs), len(own)
            refs += own
        lumps[4], leafsurfs = leafs.tobytes(), np.array(refs, '<i4')
    lumps[SHADERS], lumps[SIDES], lumps[INDEXES] = bytes(raw), sides.tobytes(), index.tobytes()
    lumps[SURFACES], lumps[MODELS], lumps[LEAFSURFS] = surfaces.tobytes(), models.tobytes(), leafsurfs.tobytes()
    _write(path, data, where, lumps)
    report(f'no landmines on {changed} pieces of ground and {len(everywhere)} materials; {len(extra)} surfaces cut at the edge')
