"""Feed the local Railgun train meshes to q3map2 as coupled static models."""
from math import acos, atan2, tau
from struct import pack
from zipfile import ZipFile

import numpy as np

from claude_map import bsp
from claude_map.mapfile import Entity, origin
from layouts.trainyard_ground import xy
from layouts.trainyard import TUG, TRAILER_LENGTH


def railgun_tug(etmain, home):
    with ZipFile(etmain/'pak0.pk3') as pak:
        rail = bsp.Bsp(pak.read('maps/railgun.bsp'), 'railgun')
        assets = set(pak.namelist())
    vertices = rail._array(bsp.LUMP_DRAWVERTS, np.dtype('<f4')).reshape(-1, 11)
    indices = rail._array(bsp.LUMP_DRAWINDEXES, np.dtype('<i4'))
    # Both movers share a local origin. Preserve their original UVs and normals.
    for name in ('train1', 'train1_back'):
        surfaces = []
        mover = next(e for e in rail.entities if e.get('classname') == 'script_mover'
                     and e.get('scriptname') == name)
        model = rail.models[int(mover['model'][1:])]
        for s in rail._surfaces[model.first_surface:model.first_surface+model.num_surfaces]:
            shader, _, kind, first, count, start, size = map(int, s[:7])
            material = rail.shader_names[shader]
            if kind != bsp.MST_TRIANGLE_SOUP or material+'.tga' not in assets:
                raise ValueError(f'Unexpected Railgun surface {material}')
            verts = vertices[first:first+count]
            triangles = indices[start:start+size].tobytes()
            uv = verts[:, 3:5].tobytes()
            normals = bytearray()
            for x, y, z, nx, ny, nz in verts[:, [0, 1, 2, 7, 8, 9]]:
                lat = round(atan2(ny, nx)*255/tau) % 256
                lng = round(acos(max(-1, min(nz, 1)))*255/tau)
                normals.extend(pack('<3hBB', round(x*64), round(y*64), round(z*64), lng, lat))
            # MD3 surface offsets are relative to its own 108-byte header.
            st = 108+68+len(triangles)
            end = st+len(uv)+len(normals)
            header = pack('<4s64s10i', b'IDP3', material.split('/')[-1].encode(), 0, 1, 1,
                          count, size//3, 176, 108, st, st+len(uv), end)
            surfaces.append(header+pack('<64si', material.encode(), 0)+triangles+uv+normals)
        frame = pack('<10f16s', -226, -73, -25, 288, 73, 147, 0, 0, 0, 340, b'tug')
        data = b''.join(surfaces)
        header = pack('<4si64s9i', b'IDP3', 15, b'tug', 0, 1, 0, len(surfaces), 0,
                      108, 164, 164, 164+len(data))
        path = f'models/trainyard_{name}.md3'
        (home/path).parent.mkdir(exist_ok=True)
        (home/path).write_bytes(header+frame+data)
        positions = [TUG] if name == 'train1' else [TUG, TUG-TRAILER_LENGTH]
        for u in positions:
            yield Entity('misc_model', dict(model=path, origin=origin(*xy(u, 1026), 211)))
