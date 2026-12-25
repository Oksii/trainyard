"""Take the collision off curved surfaces, in a compiled map.

The engine blocks players with a hull of planes round every facet of a patch. For thin, slanted curves, such as
a stair's round handrail, those planes reach far past what one sees: a player walked into nothing half-way up
the stairs (Trainyard). Brushes and clips behind the curves do that job.

A surface's contents come from its entry in the shader lump, so the curves get entries of their own: same
name, same picture, no contents."""
import struct

import numpy as np

SHADERS, VERTS, SURFACES = 1, 10, 13
PATCH = 2


def add(path, where):
    """Every patch whose middle (x, y, z) satisfies `where` stops blocking. Returns their number."""
    data = bytearray(path.read_bytes())
    lump = lambda n: struct.unpack_from('<ii', data, 8+8*n)
    (so, sn), (vo, vn), (fo, fn) = lump(SHADERS), lump(VERTS), lump(SURFACES)
    xyz = np.frombuffer(bytes(data[vo:vo+vn]), '<f4').reshape(-1, 11)[:, :3]
    faces = np.frombuffer(bytes(data[fo:fo+fn]), '<i4').reshape(-1, 26)
    table, own, count = bytearray(data[so:so+sn]), {}, 0
    for i, face in enumerate(faces):
        if face[2] != PATCH or not where(*xyz[face[3]:face[3]+face[4]].mean(0)):
            continue
        k = int(face[0])
        if k not in own:
            own[k] = len(table)//72
            table += table[k*72:k*72+68]+struct.pack('<i', 0)
        struct.pack_into('<i', data, fo+i*104, own[k])
        count += 1
    # The longer table goes to the end of the file.
    data += bytes(-len(data) % 4)
    struct.pack_into('<ii', data, 8+8*SHADERS, len(data), len(table))
    data += table
    path.write_bytes(bytes(data))
    return count
