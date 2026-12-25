"""Terrain brushes and the index image q3map2 blends their layers from. The
height field is layouts/trainyard_ground.py's.

Each surface triangle is a detail column from the base up, so the ground
splits no vis portals.
"""

import struct
from .mapfile import CAULK, Brush

TERRAIN_SHADER = "common/terrain"  # the stock face q3map2 swaps for the terrain's blend shaders


def _column(tri, z_base, flat=None, top_texture=TERRAIN_SHADER, sides=(CAULK, CAULK, CAULK)):
    """The column under one surface triangle from z_base: up to the surface, or to `flat`."""
    if flat is None:
        top = (tri[0], tri[1], tri[2], top_texture)
        zmid = min(p[2] for p in tri)
    else:
        top = ((0, 0, flat), (1, 0, flat), (0, 1, flat), top_texture)
        zmid = flat
    planes = [top, ((0, 0, z_base), (1, 0, z_base), (0, 1, z_base), CAULK)]
    for k in range(3):
        p, q = tri[k], tri[(k + 1) % 3]
        planes.append(((p[0], p[1], z_base), (q[0], q[1], z_base), (p[0], p[1], z_base + 64), sides[k]))
    inside = (sum(p[0] for p in tri) / 3, sum(p[1] for p in tri) / 3, (z_base + zmid) / 2)
    return Brush(planes, inside, detail=True)


def index_tga(rows, layer_count):
    """An 8-bit greyscale TGA whose grey levels q3map2 reads as terrain layers:
    each layer in the middle of its band of 256 / layer_count."""
    height, width = len(rows), len(rows[0])
    header = struct.pack("<BBBHHBHHHHBB", 0, 0, 3, 0, 0, 0, 0, 0, width, height, 8, 0x20)
    body = bytes(int((layer + 0.5) * 256 / layer_count) for row in rows for layer in row)
    return header + body
