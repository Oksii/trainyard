"""Draw the depth of solid surfaces that hide much before anything else, so the graphics card skips
the texturing and light of all that stands behind them.

Vis can not hide much of an open map: at the walls round the depot 40-70% of the frame
went into pixels nobody sees. Copies of the opaque
surfaces that hide the most (hidden.py), on the same vertices, are drawn first with a shader that writes depth and no
colour. The surfaces themselves are drawn as before, so the picture is the same.

The copies stand after the last model's surfaces, outside the world model's own range:
the leaves point the renderer at them, and tools that read the world's surfaces do not
see them.

Moving parts (the carriage, gates, wagons) are models of their own: theirs are drawn from
a run of surfaces, so each gets a new run at the end that holds its surfaces and copies.
Whoever stands in the carriage would otherwise pay for the whole yard behind its walls.
"""
import re
import struct

import numpy as np

SHADER = 'textures/ty_switch/depth'
SCRIPT = f'''
{SHADER}
{{
    nopicmip
    sort 1
    surfaceparm nolightmap
    surfaceparm nomarks
    surfaceparm nodlight
    {{
        map $whiteimage
        blendFunc GL_ZERO GL_ONE
        depthWrite
    }}
}}
'''
# Models are left out, as leaves and wire are among them, but for these: closed and opaque, and big enough to hide much.
# The parked locomotive hid half a screen of paint from the track beside it.
SOLID_MODELS = 'models/mapobjects/cab_sd/part1', 'models/mapobjects/cab_sd/part2'
# Smaller surfaces of moving parts hide too little.
LEAST_MOVING = 1000
SHADERS, LEAFS, LEAFSURFS, MODELS, VERTS, INDEXES, SURFACES = 1, 4, 5, 7, 10, 11, 13
NODRAW = 0x80
NOMARKS, NOLIGHTMAP, NODLIGHT = 0x20, 0x400, 0x20000
# Contents the game never reads here. gibhub's map model leaves such surfaces out, or it would draw the copies white.
TRANSLUCENT = 0x20000000


def see_through(scripts):
    """Names of the shaders whose first layer does not cover all of the surface, or that
    move it, from the text of shader files."""
    found = set()
    for text in scripts:
        text = re.sub(r'//[^\n]*', '', text)
        depth, name, first = 0, None, None
        for line in text.splitlines():
            for word in re.findall(r'[{}]|[^{}]+', line):
                w = word.strip().lower()
                if w == '{':
                    depth += 1
                    if depth == 2 and not isinstance(first, tuple):
                        first = []
                elif w == '}':
                    depth -= 1
                    if depth == 0:
                        if first is None or any(q.startswith(('blendfunc', 'alphafunc')) for q in first):
                            found.add(name)
                        name, first = None, None
                    elif depth == 1 and first is not None:
                        first = tuple(first)
                elif w and depth == 0:
                    name = w
                elif w and depth == 1 and w.startswith('implicitmap'):
                    first = first or ()
                elif w and depth == 1 and re.match(r'deformvertexes|skyparms|polygonoffset|surfaceparm\s+(sky|nodraw|trans)', w):
                    found.add(name)
                elif w and depth == 2 and isinstance(first, list):
                    first.append(w)
    return found


def add(path, scripts, chosen):
    """Give the BSP at path its depth pass. The shader itself, SCRIPT, is for the caller to ship.
    `chosen` holds the numbers of the world's surfaces that get a copy, if they are solid."""
    data = path.read_bytes()
    where = [struct.unpack_from('<ii', data, 8+8*i) for i in range((min(struct.unpack_from('<i', data, 8+8*i)[0]
                                                                       for i in range(17))-8)//8)]
    lumps = [data[o:o+n] for o, n in where[:17]]
    names = [lumps[SHADERS][i:i+64].split(b'\0')[0].decode().lower() for i in range(0, len(lumps[SHADERS]), 72)]
    flags = [struct.unpack_from('<i', lumps[SHADERS], i+64)[0] for i in range(0, len(lumps[SHADERS]), 72)]
    assert SHADER not in names, f'{path} has a depth pass already'
    clear = see_through(scripts)
    solid = [n not in clear and not f & (NODRAW | 4) and ('models/' not in n or n in SOLID_MODELS) for n, f in zip(names, flags)]
    surfaces = np.frombuffer(lumps[SURFACES], '<i4').reshape(-1, 26)
    xyz = np.frombuffer(lumps[VERTS], '<f4').reshape(-1, 11)[:, :3].astype(float)
    index = np.frombuffer(lumps[INDEXES], '<i4')

    def opaque(i):
        s = surfaces[i]
        return s[2] in (1, 3) and s[6] >= 3 and solid[s[0]]

    def large(first, count):
        found = []
        for i in range(first, first+count):
            s = surfaces[i]
            if opaque(i):
                a, b, c = np.moveaxis(xyz[s[3]+index[s[5]:s[5]+s[6]]].reshape(-1, 3, 3), 1, 0)
                n = np.cross(b-a, c-a)
                size = np.linalg.norm(n, axis=1).sum()
                if size/2 >= LEAST_MOVING:
                    found.append(i)
        return found

    def depth(which):
        made = surfaces[which].copy()
        made[:, 0], made[:, 7] = len(names), -3
        return made

    first, count = struct.unpack_from('<ii', lumps[MODELS], 24)
    big = [i for i in range(first, first+count) if i in chosen and opaque(i)]
    copies, models, moving = [depth(big)], bytearray(lumps[MODELS]), 0
    end = len(surfaces)+len(big)
    for at in range(40, len(models), 40):
        first, count = struct.unpack_from('<ii', models, at+24)
        which = large(first, count)
        if which:
            copies += [surfaces[first:first+count], depth(which)]
            struct.pack_into('<ii', models, at+24, end, count+len(which))
            end += count+len(which)
            moving += len(which)
    copies, lumps[MODELS] = np.concatenate(copies), bytes(models)
    copy = {i: len(surfaces)+k for k, i in enumerate(big)}
    leafs = np.frombuffer(lumps[LEAFS], '<i4').reshape(-1, 12).copy()
    old, new = np.frombuffer(lumps[LEAFSURFS], '<i4'), []
    for leaf in leafs:
        own = old[leaf[8]:leaf[8]+leaf[9]].tolist()
        own += [copy[i] for i in own if i in copy]
        leaf[8], leaf[9] = len(new), len(own)
        new += own
    lumps[SHADERS] += SHADER.encode().ljust(64, b'\0')+struct.pack('<ii', NOMARKS | NOLIGHTMAP | NODLIGHT, TRANSLUCENT)
    lumps[SURFACES] += copies.tobytes()
    lumps[LEAFS], lumps[LEAFSURFS] = leafs.tobytes(), np.array(new, '<i4').tobytes()
    start = min(o for o, _ in where[:17])
    head, body = bytearray(data[:start]), b''
    for i, lump in enumerate(lumps):
        struct.pack_into('<ii', head, 8+8*i, start+len(body), len(lump))
        body += lump+bytes(-len(lump) % 4)
    path.write_bytes(bytes(head)+body)
    return sorted({names[surfaces[i][0]] for i in big}), len(big), moving
