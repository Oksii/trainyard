"""A copy of the map for looking only, with what tools/climbs.py finds painted into it.

    python3 tools/climbview.py PK3 [OUT_FOLDER]      # writes trainyard_review.pk3 beside it; then /devmap trainyard_review

Green: a place a player gets to alone by jumping. Orange: only off a teammate's head. Neither can be walked to. Blue, see-through:
the clips only players bump into. The layers have no collision, and spectators fly through the high clips as in the map itself.
The copy takes its models, textures and sounds from the map's own pk3, which has to be installed too. Not for a release."""
import re, struct, sys, zipfile
from collections import defaultdict
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'tools')]
import climbs, trainyard_clipcaps as caps
from claude_map import bsp as bspmod

COLOURS = {'alone': ('0.1 1 0.2', .6), 'boost': ('1 0.5 0', .6), 'clip': ('0.2 0.45 1', .07)}
CELL = 2048                                                 # one inline model for each square of this and colour
ENTITIES, SHADERS, MODELS, VERTS, INDEXES, SURFACES = 0, 1, 7, 10, 11, 13


def shader():
    return ''.join(f'''textures/ty_review/{n}
{{
    cull none
    surfaceparm nolightmap
    surfaceparm nonsolid
    surfaceparm trans
    polygonOffset
    {{
        map $whiteimage
        blendFunc GL_SRC_ALPHA GL_ONE_MINUS_SRC_ALPHA
        rgbGen const ( {c} )
        alphaGen const {a}
    }}
}}
''' for n, (c, a) in COLOURS.items())


def floors(rows):
    """Quads over the places, rows of the same height as one."""
    at = {(int(x)//8, int(y)//8, round(z)) for x, y, z in rows[:, :3]}
    for i, j, z in sorted(at, key=lambda q: (q[1], q[2], q[0])):
        if (i-1, j, z) in at: continue
        n = i
        while (n+1, j, z) in at: n += 1
        x, X, y, Y = i*8-4, n*8+4, j*8-4, j*8+4
        yield np.array([(x, y, z+2), (X, y, z+2), (X, Y, z+2), (x, Y, z+2)], float), (0, 0, 1)


def sides(planes):
    """The faces of a brush: each side's square cut by the others."""
    for k, (n, d) in enumerate(zip(planes[:, :3], planes[:, 3])):
        if (np.abs(planes[:k]-planes[k]).max(1) < 1e-3).any(): continue
        u = np.cross(n, (0, 0, 1) if abs(n[2]) < .9 else (1, 0, 0)); u /= np.linalg.norm(u); v = np.cross(n, u)
        p = [n*d+u*a*9e3+v*b*9e3 for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        for q in (q for i, q in enumerate(planes) if i != k):
            out = []
            for a, b in zip(p, p[1:]+p[:1]):
                s, t = a@q[:3]-q[3], b@q[:3]-q[3]
                if s <= .01: out.append(a)
                if (s > .01) != (t > .01): out.append(a+(b-a)*s/(s-t))
            p = out
            if len(p) < 3: break
        if len(p) >= 3: yield np.array(p), n


def paint(data, layers):
    """The BSP with every layer as inline models, and an entity for each."""
    where = [list(struct.unpack_from('<ii', data, 8+8*i)) for i in range(17)]
    lump = [bytearray(data[o:o+n]) for o, n in where]
    ents = lump[ENTITIES].rstrip(b'\0').decode('latin-1')
    nv, ni, ns, nm = len(lump[VERTS])//44, len(lump[INDEXES])//4, len(lump[SURFACES])//104, len(lump[MODELS])//40
    count = 0
    for name, faces in layers.items():
        number = len(lump[SHADERS])//72
        lump[SHADERS] += struct.pack('<64sii', f'textures/ty_review/{name}'.encode(), 0x4000 | 0x400, 0x20000000)
        cells = defaultdict(list)
        for p, n in faces: cells[tuple((p[:, :2].mean(0)//CELL).astype(int))].append((p, n))
        for group in cells.values():
            first = ns; box = np.concatenate([p for p, _ in group])
            k = 0
            while k < len(group):
                verts, index = [], []
                while k < len(group) and len(verts)+len(group[k][0]) < 1000:
                    p, n = group[k]; k += 1; b = len(verts)
                    verts += [(*q, *n) for q in p]
                    index += [b+i for t in range(1, len(p)-1) for i in (0, t, t+1)]
                for x, y, z, a, b, c in verts: lump[VERTS] += struct.pack('<10f4B', x, y, z, 0, 0, 0, 0, a, b, c, 255, 255, 255, 255)
                lump[INDEXES] += struct.pack(f'<{len(index)}i', *index)
                lump[SURFACES] += struct.pack('<12i12f2i', number, -1, 3, nv, len(verts), ni, len(index), -3, 0, 0, 0, 0, *[0.]*12, 0, 0)
                nv += len(verts); ni += len(index); ns += 1
            lump[MODELS] += struct.pack('<6f4i', *(box.min(0)-1), *(box.max(0)+1), first, ns-first, 0, 0)
            ents += f'\n{{\n"classname" "func_static"\n"model" "*{nm}"\n}}'; nm += 1; count += 1
    lump[ENTITIES] = bytearray(ents.encode('latin-1')+b'\n\0')
    head, body, at = bytearray(data[:8]), bytearray(), 8+17*8
    head += bytes(17*8)
    for i, l in enumerate(lump):
        struct.pack_into('<ii', head, 8+8*i, at+len(body), len(l)); body += l+bytes(-len(l) % 4)
    return bytes(head+body), count, nm


def main():
    pk3 = Path(sys.argv[1]); name = pk3.stem; new = name+'_review'
    out = Path(sys.argv[2] if len(sys.argv) > 2 else pk3.parent)/f'{new}.pk3'
    feet = caps.reachable(pk3)-[0, 0, 24]
    R, _, _ = climbs.climbs(pk3, True)
    R = R[~climbs.near(R[:, :3], feet, xy=32, z=16)]
    with zipfile.ZipFile(pk3) as z, zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as w:
        data = z.read(f'maps/{name}.bsp'); b = bspmod.Bsp(data, name)
        only = (b.shader_contents[b.brush_shader] & 0x10001) == 0x10000
        layers = dict(alone=list(floors(R[R[:, 3] < 3])), boost=list(floors(R[R[:, 3] == 3])),
                      clip=[f for i in np.flatnonzero(only) for f in sides(b.brush_planes(i))])
        data, count, models = paint(data, layers)
        w.writestr(f'maps/{new}.bsp', data)
        for n in z.namelist():
            if n == f'maps/{name}.bsp' or not re.match(rf'(maps|levelshots)/{name}|scripts/{name}\.arena', n): continue
            d = z.read(n)
            if n.endswith('.arena'): d = d.replace(name.encode(), new.encode())
            w.writestr(re.sub(rf'/{name}', f'/{new}', n, count=1), d)
        coords = z.read(f'scripts/{name}.shader').decode()
        cc = ''.join(m.replace(f'levelshots/{name}', f'levelshots/{new}') for m in re.findall(rf'(?ms)^levelshots/{name}\S*\s*\{{.*?^\}}\n', coords))
        w.writestr(f'scripts/{new}.shader', cc+shader())
    print(out, {k: len(v) for k, v in layers.items()}, 'faces,', count, 'entities,', models, 'models,', int((R[:, 3] < 3).sum()), 'places alone,', int((R[:, 3] == 3).sum()), 'with a boost')


if __name__ == '__main__':
    main()
