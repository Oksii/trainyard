"""Read the parts of an ET (IBSP v47) BSP that collision and the 3D view need.

Decoded: entities, shaders, planes, models, brushes, brush sides, the patch
surfaces with their control points (for the route timer) and every draw
surface as triangles. The layouts follow ET: Legacy's
qfiles.h.
"""

import re
import struct
import zipfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np

IDENT = b"IBSP"
VERSION = 47

LUMP_ENTITIES, LUMP_SHADERS, LUMP_PLANES = 0, 1, 2
LUMP_MODELS, LUMP_BRUSHES, LUMP_BRUSHSIDES = 7, 8, 9
# Copies of surfaces that only fill the depth buffer (depthpass.py): not part of the look.
DEPTH_ONLY = 'textures/ty_switch/depth'
LUMP_DRAWVERTS, LUMP_DRAWINDEXES, LUMP_SURFACES = 10, 11, 13

# surfaceflags.h
CONTENTS_SOLID = 0x1
CONTENTS_PLAYERCLIP = 0x10000
SURF_NONSOLID = 0x4000

MST_PLANAR, MST_PATCH, MST_TRIANGLE_SOUP = 1, 2, 3


@dataclass
class Model:
    mins: np.ndarray
    maxs: np.ndarray
    first_surface: int
    num_surfaces: int
    first_brush: int
    num_brushes: int


@dataclass
class Patch:
    shader: int
    points: np.ndarray  # (height, width, 3) control points
    normals: np.ndarray  # the control points' normals, same shape


class Bsp:
    def __init__(self, data, name):
        self.name = name
        ident, version = struct.unpack_from("<4si", data, 0)
        if ident != IDENT or version != VERSION:
            raise ValueError(f"{name}: not an IBSP v{VERSION} file")
        lumps = struct.unpack_from("<" + "ii" * 17, data, 8)
        self._lumps = [(lumps[2 * i], lumps[2 * i + 1]) for i in range(17)]
        self._data = data

        ofs, size = self._lumps[LUMP_ENTITIES]
        self.entities = parse_entities(data[ofs : ofs + size].rstrip(b"\0").decode("latin-1"))

        shaders = self._array(LUMP_SHADERS, np.dtype([("name", "S64"), ("surface", "<i4"), ("contents", "<i4")]))
        self.shader_names = [n.decode("latin-1").lower() for n in shaders["name"]]
        self.shader_surface = shaders["surface"].astype(np.int64) & 0xFFFFFFFF
        self.shader_contents = shaders["contents"].astype(np.int64) & 0xFFFFFFFF

        self.planes = self._array(LUMP_PLANES, np.dtype("<f4")).reshape(-1, 4).astype(np.float64)
        brushes = self._array(LUMP_BRUSHES, np.dtype("<i4")).reshape(-1, 3)
        self.brush_first_side, self.brush_num_sides, self.brush_shader = brushes.T
        self.brush_sides = self._array(LUMP_BRUSHSIDES, np.dtype("<i4")).reshape(-1, 2)

        models = self._array(LUMP_MODELS, np.dtype("<f4")).reshape(-1, 10)
        ints = models.view("<i4")
        self.models = [
            Model(m[0:3].astype(np.float64), m[3:6].astype(np.float64), *map(int, i[6:10]))
            for m, i in zip(models, ints)
        ]

        # Ten floats a vertex (xyz, st, lightmap st, normal); the eleventh word is its colour bytes.
        drawverts = self._array(LUMP_DRAWVERTS, np.dtype("<f4")).reshape(-1, 11)[:, :10].astype(np.float64)
        verts = drawverts[:, 0:3]
        surfaces = self._array(LUMP_SURFACES, np.dtype("<i4")).reshape(-1, 26)
        self._verts, self._vert_normals, self._surfaces = verts, drawverts[:, 7:10], surfaces
        # Patches keyed by surface index, so a model's surface range finds its own.
        self.patches = {}
        for i, s in enumerate(surfaces):
            if s[2] != MST_PATCH:
                continue
            width, height = int(s[24]), int(s[25])
            pts = verts[s[3] : s[3] + s[4]].reshape(height, width, 3)
            self.patches[i] = Patch(int(s[0]), pts, drawverts[s[3] : s[3] + s[4], 7:10].reshape(height, width, 3))

    def _array(self, lump, dtype):
        ofs, size = self._lumps[lump]
        return np.frombuffer(self._data, dtype=dtype, count=size // dtype.itemsize, offset=ofs)

    def brush_planes(self, brush):
        """The brush's planes as (n, 4) rows of normal and dist, outward facing."""
        first = self.brush_first_side[brush]
        sides = self.brush_sides[first : first + self.brush_num_sides[brush], 0]
        return self.planes[sides]

    def triangles(self, model, offset=(0.0, 0.0, 0.0), patch_steps=4):
        """The model's drawn geometry: (n, 3, 3) corners, the shader of each and
        the outward normal q3map2 gave it (winding differs between faces and
        patches, so the vertex normals say which way a triangle faces).

        Planar faces and triangle soups come from the index lump; patches are
        tessellated patch_steps times per 3x3 piece. Flares and foliage (ET's
        instanced grass) are left out: they have no shape worth drawing.
        """
        m = self.models[model]
        indexes = self._array(LUMP_DRAWINDEXES, np.dtype("<i4"))
        tris, normals, shaders = [], [], []
        for i in range(m.first_surface, m.first_surface + m.num_surfaces):
            s = self._surfaces[i]
            if self.shader_names[s[0]] == DEPTH_ONLY:
                continue
            kind = s[2]
            if kind in (MST_PLANAR, MST_TRIANGLE_SOUP):
                idx = indexes[s[5] : s[5] + s[6]].reshape(-1, 3) + s[3]
                tris.append(self._verts[idx])
                normals.append(self._vert_normals[idx].mean(axis=1))
            elif kind == MST_PATCH:
                p = self.patches[i]
                tris.append(_patch_triangles(p.points, patch_steps))
                normals.append(_patch_triangles(p.normals, patch_steps).mean(axis=1))
            else:
                continue
            shaders.append(np.full(len(tris[-1]), s[0]))
        if not tris:
            return np.zeros((0, 3, 3)), np.zeros((0, 3)), np.zeros(0, int)
        return np.concatenate(tris) + np.asarray(offset, float), np.concatenate(normals), np.concatenate(shaders)

    def model_patches(self, model):
        m = self.models[model]
        return [p for i, p in self.patches.items() if m.first_surface <= i < m.first_surface + m.num_surfaces]


def _patch_triangles(ctrl, steps):
    """Triangles over a patch, each 3x3 piece of control points evaluated steps x steps."""
    h, w, _ = ctrl.shape
    t = np.linspace(0, 1, steps + 1)
    basis = np.stack([(1 - t) ** 2, 2 * t * (1 - t), t**2], axis=1)
    out = []
    for j in range(0, h - 2, 2):
        for i in range(0, w - 2, 2):
            g = np.einsum("ja,ib,abk->jik", basis, basis, ctrl[j : j + 3, i : i + 3])
            a, b = g[:-1, :-1].reshape(-1, 3), g[:-1, 1:].reshape(-1, 3)
            c, d = g[1:, 1:].reshape(-1, 3), g[1:, :-1].reshape(-1, 3)
            out.append(np.stack([a, b, c], 1))
            out.append(np.stack([a, c, d], 1))
    return np.concatenate(out) if out else np.zeros((0, 3, 3))


_ENTITY_RE = re.compile(r'\{([^{}]*)\}')
_PAIR_RE = re.compile(r'"([^"]*)"\s+"([^"]*)"')


def parse_entities(text):
    return [dict(_PAIR_RE.findall(block)) for block in _ENTITY_RE.findall(text)]


def load(path, map_name=None):
    """Load a.bsp, or the BSP inside a.pk3 (map_name picks one if it holds several)."""
    path = Path(path)
    if path.suffix.lower() != ".pk3":
        return Bsp(path.read_bytes(), path.stem)
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n.lower().startswith("maps/") and n.lower().endswith(".bsp")]
        if map_name:
            names = [n for n in names if Path(n).stem.lower() == map_name.lower()]
        if len(names) != 1:
            raise ValueError(f"{path}: expected one BSP, found {names or 'none'}; pass the map name")
        return Bsp(z.read(names[0]), Path(names[0]).stem)
