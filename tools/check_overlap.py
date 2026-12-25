"""Find visible coplanar faces at ET camera positions, as a diagnostic for flicker.

Sample only front-facing world triangles. Shaders are treated as opaque.
Triangles crossing the eye plane are clipped before projection. This check cannot prove the
absence of every GPU precision issue or predict moving brush behaviour.
"""
import argparse
from collections import Counter
import json
from math import cos, radians, sin
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from claude_map import bsp


def clip_near(view, visible, near=1.0):
    """Clip the near-plane straddlers, keeping the original triangle indices."""
    for i in np.flatnonzero(visible):
        q = view[i]
        if q[:, 0].min() >= near:
            yield i, q
            continue
        polygon = []
        for a, b in zip(q, q[[1, 2, 0]]):
            if a[0] >= near:
                polygon.append(a)
            if (a[0] >= near) != (b[0] >= near):
                polygon.append(a+(b-a)*((near-a[0])/(b[0]-a[0])))
        for j in range(2, len(polygon)):
            yield i, np.array([polygon[0], polygon[j-1], polygon[j]])


def overlaps(geometry, camera, width=240, height=135):
    triangles, normals, shaders = geometry
    eye = np.array([camera[k] for k in ('x', 'y', 'z')])
    p, y = map(radians, [camera.get('pitch', 0), camera['yaw']])
    axes = np.array([[cos(p)*cos(y), cos(p)*sin(y), -sin(p)],
                     [sin(y), -cos(y), 0],
                     [sin(p)*cos(y), sin(p)*sin(y), cos(p)]])
    relative = triangles-eye
    visible = (normals*relative[:, 0]).sum(1) < -1e-4
    view = relative @ axes.T
    visible &= view[:, :, 0].max(1) >= 1.0
    for axis, limit in ((1, 1), (2, height/width)):
        for sign in (-1, 1):
            visible &= (view[:, :, 0]*limit + view[:, :, axis]*sign).max(1) > 0

    # Store the nearest surface and discard conflicts hidden behind it.
    nearest = np.full((height, width), -1)
    depth = np.full((height, width), np.inf)
    conflict = np.zeros((height, width), bool)
    for i, q in clip_near(view, visible):
        screen = q[:, 1:]/q[:, :1]*width/2 + [width/2, height/2]
        x0, y0 = np.maximum(0, np.floor(screen.min(0))).astype(int)
        x1, y1 = np.minimum([width, height], np.ceil(screen.max(0))).astype(int)
        if x1 <= x0 or y1 <= y0:
            continue
        yy, xx = np.mgrid[y0:y1, x0:x1]
        # Off-centre samples avoid repeatedly hitting axial seams.
        samples = np.stack([xx+.467, yy+.517, np.ones_like(xx)], axis=-1)
        try:
            weights = samples @ np.linalg.inv(np.column_stack([screen, np.ones(3)]))
        except np.linalg.LinAlgError:
            continue
        inside = (weights > 0).all(2)
        if not inside.any():
            continue
        x, y = xx[inside], yy[inside]
        z = 1/(weights[inside] @ (1/q[:, 0]))
        delta = z-depth[y, x]
        closer = delta < -.001
        tied = abs(delta) < .001
        if tied.any():
            # Crossing surfaces can be equally deep along an edge.
            parallel = np.linalg.norm(normals[nearest[y[tied], x[tied]]] - normals[i], axis=1) < .001
            conflict[y[tied], x[tied]] |= parallel
        conflict[y[closer], x[closer]] = False
        depth[y[closer], x[closer]] = z[closer]
        nearest[y[closer], x[closer]] = i
    return shaders[nearest[conflict]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('package', type=Path)
    parser.add_argument('views', type=Path)
    parser.add_argument('names', nargs='*')
    args = parser.parse_args()
    data = bsp.load(args.package)
    geometry = data.triangles(0)
    cameras = {c['name']: c for c in json.loads(args.views.read_text())['views']}
    for name in args.names or cameras:
        hits = overlaps(geometry, cameras[name])
        counts = Counter(data.shader_names[k] for k in hits)
        print(name, len(hits), counts.most_common(5))


if __name__ == '__main__':
    main()
