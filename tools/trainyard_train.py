"""The runaway train's own files: md3 models for the locomotive and wagons,
their shaders, and its sounds (layouts/trainyard_runaway.py drives them).

The models are script_mover model2 models, so they are lit by the light grid
wherever they are; a brush model would keep the lightmap of its start.
The horn is a recording (assets/sounds); wheels, brakes and crashes are mixed from the
recordings in the game's paks. All 22050 Hz mono."""
from io import BytesIO
from math import acos, atan2, cos, pi, sin, tau
from pathlib import Path
from struct import pack
import wave
from zipfile import ZipFile

import numpy as np
from PIL import Image

from claude_map import bsp

# The train wash leaves 114 units between its pillars on the middle track, so
# the Railgun tug's body is drawn in to that.
LOCO_WIDTH = .8
# The headlights' height over the model's origin and half the width of their glow.
LAMP_Z, HALO = 62, 62
# Stock image and how much it is brightened: under the night's light grid the plain
# images leave the wagons black.
SHADERS = {
    'body': ('metal_misc/metal_m06', 2.2),
    'iron': ('metal_misc/metal_m04dg', 2.3),
    'wheel': ('metal_misc/diamond_m03', 1.6),
    'steel': ('metal_misc/ametal_m02', 2.5),
    'gold': ('metal_misc/metal_m03', 1.0),
    'planks': ('wood/wood_m06a', 1.9),
}


def shaders():
    return ''.join(f'''
models/trainyard/{name}
{{
    {{
        map models/trainyard/{name}.jpg
        rgbGen lightingDiffuse
    }}
}}
''' for name in SHADERS)+''.join(f'''
models/trainyard/cab_{name}
{{
    {{
        map models/mapobjects/cab_sd/{name}.tga
        rgbGen lightingDiffuse
    }}
}}
''' for name in CAB)+'''
models/trainyard/headlight
{
    cull none
    deformVertexes autosprite
    surfaceparm nomarks
    {
        map models/trainyard/headlight.jpg
        blendFunc GL_ONE GL_ONE
        rgbGen identity
    }
}
'''


def images(etmain):
    out = {}
    with ZipFile(etmain/'pak0.pk3') as pak:
        for name, (stock, gain) in SHADERS.items():
            file = next(n for n in pak.namelist() if n.rsplit('.', 1)[0] == f'textures/{stock}')
            image = Image.open(BytesIO(pak.read(file))).convert('RGB').point(lambda v: min(255, round(v*gain)))
            data = BytesIO()
            image.save(data, 'JPEG', quality=90)
            out[f'models/trainyard/{name}.jpg'] = data.getvalue()
    # The headlights' glow: a hard core in a wide soft halo, black at the rim.
    y, x = np.mgrid[-1:1:128j, -1:1:128j]
    d = np.hypot(x, y)
    glow = np.clip(1.6*np.exp(-(d/.13)**2)+.55*np.exp(-(d/.36)**2), 0, 1)*np.clip((1-d)/.25, 0, 1)
    data = BytesIO()
    Image.fromarray((glow[..., None]*(255, 236, 190)).astype('u1')).save(data, 'JPEG', quality=95)
    out['models/trainyard/headlight.jpg'] = data.getvalue()
    return out


def settle(parts):
    """Faces of a model that lie in one plane and look the same way flicker: the graphics
    card picks another winner every frame. The smaller face moves out in front of the larger
    one. parts: (material, verts, normals, uvs, triangles); returns the same, with every
    triangle wound the way its normals point, as only that side is drawn."""
    faces, out = [], []
    for k, (material, verts, normals, uvs, triangles) in enumerate(parts):
        v, n, t = np.array(verts, float), np.array(normals, float), np.array(triangles, int)
        cross = np.cross(v[t[:, 1]]-v[t[:, 0]], v[t[:, 2]]-v[t[:, 0]])
        turned = (cross*n[t].sum(1)).sum(1) > 0      # the engine's front is clockwise
        t[turned] = t[turned][:, ::-1]
        cross[turned] *= -1
        area = np.linalg.norm(cross, axis=1)
        keep = area > 1e-6
        t, normal, area = t[keep], -cross[keep]/area[keep, None], area[keep]/2
        out.append([material, v, n, np.array(uvs, float), t])
        # A face is all triangles of one plane that hang together.
        level = (normal*v[t[:, 0]]).sum(1)
        groups, at = {}, {}
        parent = list(range(len(t)))
        def root(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i
        for i, tri in enumerate(t):
            for q in tri:
                for j in at.setdefault(int(q), []):
                    if normal[i]@normal[j] > .9999 and abs(level[i]-level[j]) < .1:
                        parent[root(i)] = root(j)
                at[int(q)].append(i)
        for i in range(len(t)):
            groups.setdefault(root(i), []).append(i)
        faces += [(area[g].sum(), k, g, normal[g[0]], level[g[0]], v[t[g]]) for g in groups.values()]
    faces.sort(key=lambda f: -f[0])
    lifts = []
    for i, (_, _, _, n, level, tris) in enumerate(faces):
        axes = [a for a in range(3) if a != abs(n).argmax()]
        # Where the larger faces above and below it ended up; it goes to the first free place.
        taken = sorted(other+up for (_, _, _, m, other, theirs), up in zip(faces, lifts)
                       if n@m > .9999 and abs(level-other) < 8*NEAR and _overlap(tris[:, :, axes], theirs[:, :, axes]))
        place = level
        for other in taken:
            if abs(place-other) < NEAR-.01:
                place = other+NEAR
        lifts.append(place-level)
    for (_, k, g, n, _, _), lift in zip(faces, lifts):
        if lift:
            material, v, normals, uv, t = out[k]
            used, back = np.unique(t[g], return_inverse=True)
            t[g] = back.reshape(-1, 3)+len(v)
            out[k] = [material, np.concatenate((v, v[used]+n*lift)), np.concatenate((normals, normals[used])),
                      np.concatenate((uv, uv[used])), t]
    return [(m, v.tolist(), n.tolist(), uv.tolist(), t) for m, v, n, uv, t in out]


NEAR = .6


def _overlap(a, b):
    """Whether any triangle of a shares more than an edge with one of b, both flat."""
    for t in a:
        near = b[(b.min(1) < t.max(0)).all(1) & (b.max(1) > t.min(0)).all(1)]
        for s in near:
            for p, q in ((t, s), (s, t)):
                edges = np.roll(p, -1, 0)-p
                sides = np.stack((-edges[:, 1], edges[:, 0]), 1)/np.linalg.norm(edges, axis=1)[:, None].clip(1e-6)
                if any((p@w).max() <= (q@w).min()+.03 or (q@w).max() <= (p@w).min()+.03 for w in sides):
                    break
            else:
                return True
    return False


def _surface(material, verts, normals, uvs, triangles):
    st = 108+68+len(triangles)*12
    body = bytearray()
    for (x, y, z), (nx, ny, nz) in zip(verts, normals):
        lat = round(atan2(ny, nx)*255/tau) % 256
        lng = round(acos(max(-1, min(nz, 1)))*255/tau)
        body.extend(pack('<3hBB', round(x*64), round(y*64), round(z*64), lng, lat))
    uv = np.array(uvs, '<f4').tobytes()
    end = st+len(uv)+len(body)
    return (pack('<4s64s10i', b'IDP3', material.split('/')[-1].encode(), 0, 1, 1, len(verts), len(triangles),
                 176, 108, st, st+len(uv), end)
            + pack('<64si', material.encode(), 0)+np.array(triangles, '<i4').tobytes()+uv+bytes(body))


def _md3(surfaces, lo, hi, tag):
    data = b''.join(surfaces)
    radius = max(abs(v) for v in (*lo, *hi))*1.8
    frame = pack('<10f16s', *lo, *hi, 0, 0, 0, radius, tag)
    return pack('<4si64s9i', b'IDP3', 15, tag, 0, 1, 0, len(surfaces), 0, 108, 164, 164, 164+len(data))+frame+data


class Mesh:
    """Boxes and drums gathered by material."""
    def __init__(self):
        self.parts = {}

    def face(self, material, corners, normal, size=128):
        v, n, t, f = self.parts.setdefault(material, ([], [], [], []))
        k = len(v)
        a, b, d = np.array(corners[0], float), np.array(corners[1], float), np.array(corners[-1], float)
        U, V = np.linalg.norm(b-a)/size, np.linalg.norm(d-a)/size
        v += [tuple(map(float, c)) for c in corners]
        n += [normal]*len(corners)
        t += [(0, V), (U, V), (U, 0), (0, 0)][:len(corners)]
        f += [(k, k+i+1, k+i) for i in range(1, len(corners)-1)]

    def box(self, x0, y0, z0, x1, y1, z1, material):
        P = lambda i, j, k: ((x0, x1)[i], (y0, y1)[j], (z0, z1)[k])
        for normal, q in (((1, 0, 0), ((1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1))),
                          ((-1, 0, 0), ((0, 1, 0), (0, 0, 0), (0, 0, 1), (0, 1, 1))),
                          ((0, 1, 0), ((1, 1, 0), (0, 1, 0), (0, 1, 1), (1, 1, 1))),
                          ((0, -1, 0), ((0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1))),
                          ((0, 0, 1), ((0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1))),
                          ((0, 0, -1), ((0, 1, 0), (1, 1, 0), (1, 0, 0), (0, 0, 0)))):
            self.face(material, [P(*c) for c in q], normal)

    def drum(self, axis, centre, radius, a, b, material, n=12, span=(0, tau), squash=1.0):
        """A round bar along axis 0 (x) or 1 (y) from a to b about centre."""
        c0, c1 = centre
        def at(along, t):
            p, q = c0+radius*cos(t), c1+radius*squash*sin(t)
            return (along, p, q) if axis == 0 else (p, along, q)
        def out(t):
            return (0, cos(t), sin(t)) if axis == 0 else (cos(t), 0, sin(t))
        ts = [span[0]+(span[1]-span[0])*i/n for i in range(n+1)]
        for t0, t1 in zip(ts, ts[1:]):
            self.face(material, [at(a, t0), at(b, t0), at(b, t1), at(a, t1)], out((t0+t1)/2))
        for end, sign in ((a, -1), (b, 1)):
            normal = (sign, 0, 0) if axis == 0 else (0, sign, 0)
            middle = (end, c0, c1) if axis == 0 else (c0, end, c1)
            for t0, t1 in zip(ts, ts[1:]):
                self.face(material, [middle, at(end, t0), at(end, t1)], normal)

    def data(self, tag):
        every = np.array([p for v, *_ in self.parts.values() for p in v])
        surfaces = [_surface(*part) for part in settle([('models/trainyard/'+m, *part) for m, part in self.parts.items()])]
        return _md3(surfaces, tuple(map(float, every.min(0))), tuple(map(float, every.max(0))), tag)


def _chassis(m):
    """Two bogies, a frame and buffers. The origin is 24 above the rail."""
    for c in (-150, 150):
        m.box(c-62, -40, -10, c+62, 40, 2, 'iron')
        for x in (c-40, c+40):
            m.box(x-3, -48, -5, x+3, 48, 1, 'steel')
            for y in (-46, 38):
                m.drum(1, (x, -5), 19, y, y+8, 'wheel', 12)
    m.box(-218, -50, 2, 218, 50, 14, 'iron')
    for x0, x1 in ((-228, -218), (218, 228)):
        for y in (-34, 34):
            m.box(x0, y-8, 0, x1, y+8, 16, 'steel')


def van():
    m = Mesh()
    _chassis(m)
    m.box(-214, -56, 14, 214, 56, 118, 'body')
    m.drum(0, (0, 116), 57, -217, 217, 'iron', 8, (0, pi), .5)
    for y in (-57.5, 56):
        for x in range(-210, 211, 60):
            m.box(x-4, y, 14, x+4, y+1.5, 118, 'iron')
        m.box(-46, y, 20, 46, y+1.6, 112, 'planks')
        m.box(-216, y, 14, 216, y+1.8, 20, 'gold')
    return m.data(b'van')


def tank():
    m = Mesh()
    _chassis(m)
    m.drum(0, (0, 74), 55, -200, 200, 'steel', 14)
    for x in (-140, 0, 140):
        m.drum(0, (0, 74), 57, x-5, x+5, 'iron', 14)
        m.box(x-12, -44, 14, x+12, 44, 40, 'iron')
    m.drum(0, (0, 124), 20, -22, 22, 'body', 8)
    for y in (-56, 52):
        m.box(-216, y, 14, 216, y+4, 20, 'gold')
    return m.data(b'tank')


CAB = ('part1', 'part2', 'wheels', 'trailer')


def own(shader):
    """The stock cab's shaders draw a $lightmap stage. A model has no lightmap: the engine
    then shows the page some other surface used last, and that changes with every step
    of the camera. So the train has its own."""
    folder, name = shader.rsplit('/', 1)
    assert folder == 'models/mapobjects/cab_sd' and name in CAB, shader
    return 'models/trainyard/cab_'+name


def loco(etmain):
    """The Railgun tug's cab (tools/trainyard_tug.py lays the parked one)."""
    with ZipFile(etmain/'pak0.pk3') as pak:
        rail = bsp.Bsp(pak.read('maps/railgun.bsp'), 'railgun')
    vertices = rail._array(bsp.LUMP_DRAWVERTS, np.dtype('<f4')).reshape(-1, 11)
    indices = rail._array(bsp.LUMP_DRAWINDEXES, np.dtype('<i4'))
    surfaces, points = [], []
    for name in ('train1', 'train1_back'):
        mover = next(e for e in rail.entities if e.get('classname') == 'script_mover' and e.get('scriptname') == name)
        model = rail.models[int(mover['model'][1:])]
        for s in rail._surfaces[model.first_surface:model.first_surface+model.num_surfaces]:
            shader, _, _, first, count, start, size = map(int, s[:7])
            v = vertices[first:first+count].copy()
            v[:, 1] *= LOCO_WIDTH
            points.append(v[:, :3])
            surfaces.append((own(rail.shader_names[shader]), v[:, :3].tolist(), v[:, 7:10].tolist(),
                             v[:, 3:5], indices[start:start+size].reshape(-1, 3)))
    every = np.concatenate(points)
    surfaces = [_surface(*part) for part in settle(surfaces)]
    # Two headlights ahead of the bonnet, big enough to be seen from the far yard.
    nose = float(every[:, 0].max())+3
    lamps = Mesh()
    for y in (-30, 30):
        lamps.face('headlight', [(nose, y-HALO, LAMP_Z-HALO), (nose, y+HALO, LAMP_Z-HALO),
                                 (nose, y+HALO, LAMP_Z+HALO), (nose, y-HALO, LAMP_Z+HALO)], (1, 0, 0), 2*HALO)
    surfaces.append(_surface('models/trainyard/headlight', *lamps.parts['headlight']))
    return _md3(surfaces, tuple(map(float, every.min(0))), tuple(map(float, every.max(0))), b'loco')


# ---- sounds -------------------------------------------------------------
RATE = 22050


def _t(seconds):
    return np.arange(round(seconds*RATE))/RATE


def _wav(x, peak=.95):
    x = np.tanh(1.4*x/np.abs(x).max())
    x = x/np.abs(x).max()*peak
    out = BytesIO()
    with wave.open(out, 'wb') as w:
        w.setparams((1, 2, RATE, 0, 'NONE', ''))
        w.writeframes((x*32767).astype('<i2').tobytes())
    return out.getvalue()


class Stock:
    """Recordings from the game's own paks, at our rate."""
    def __init__(self, etmain):
        self.pak, self.kept = ZipFile(etmain/'pak0.pk3'), {}

    def __call__(self, name, speed=1.0, high=None):
        """The recording, slowed for a larger thing (speed < 1), dulled above `high` Hz."""
        if name not in self.kept:
            with wave.open(BytesIO(self.pak.read(f'sound/{name}.wav'))) as w:
                assert w.getsampwidth() == 2 and w.getnchannels() == 1, name
                self.kept[name] = np.frombuffer(w.readframes(w.getnframes()), '<i2')/32768, w.getframerate()
        x, rate = self.kept[name]
        step = rate*speed/RATE
        cut = min(high or RATE, .45*RATE)
        spectrum, f = np.fft.rfft(x), np.fft.rfftfreq(len(x), 1/rate)
        x = np.fft.irfft(spectrum/(1+(f*speed/cut)**8), len(x))
        x = np.interp(np.arange(int((len(x)-1)/step))*step, np.arange(len(x)), x)
        return x/np.abs(x).max()


def layers(*parts, seconds):
    """Recordings laid over each other: (samples, start in s, loudness)."""
    out = np.zeros(round(seconds*RATE))
    for x, at, loud in parts:
        k = round(at*RATE)
        x = x[:len(out)-k]
        out[k:k+len(x)] += loud*x
    fade = np.minimum(1, (seconds-_t(seconds))/.6)
    return _wav(out[:len(fade)]*fade)


def crashes(etmain):
    """The wrecking, out of recorded blasts, tearing metal, boards and rubble. Synthesised
    ones rang false (review)."""
    s = Stock(etmain)
    boom = lambda speed, high: s('maps/expl_large', speed, high)
    metal, boards, rubble = 'world/metalbreak', 'world/boardbreak', 'world/debris'
    return {
        # The loco takes the carriage's wreck: sheet metal and planks.
        'smash': layers((boom(1.1, 1800), 0, .7), (s(metal, .8), .02, 1), (s(metal, 1.15), .35, .5), (s(boards, .8), .05, .7),
                        (s('world/debris2'), .5, .4), seconds=3),
        # The barricade: timber first.
        'barricade': layers((s('maps/expl_med', .9, 1200), 0, .6), (s(boards, .75), 0, 1), (s(boards, 1.05), .22, .6), (s(metal, .9), .08, .7),
                            (s('world/debris1'), .5, .4), seconds=2.8),
        # A vehicle comes down on the hill: a dull blow, then its body tears.
        'fall': layers((s('maps/expl_med', .65, 500), 0, 1), (s(metal, .62), .06, .8), (s(rubble, .8, 3000), .25, .45), seconds=3.6),
        # Through the factory wall: a deep blow and a long fall of bricks.
        'breach': layers((boom(.75, 900), 0, 1), (s(rubble, .8), .1, .9), (s('world/debris3', .75), .35, .6), (s('world/debris2', .85), .9, .5),
                         (s(metal, .7), .15, .4), (s('world/glassbreak2'), .3, .25), seconds=5),
    }


def horns():
    """From one recording ("train horn fades", freesound_community on Pixabay; its first blast): the far
    horn with the fade it was recorded with, and the bare blast for the locomotive itself."""
    with wave.open(str(Path(__file__).parents[1]/'assets/sounds/train-horn-fades.wav')) as w:
        assert w.getframerate() == RATE and w.getnchannels() == 1
        x = np.frombuffer(w.readframes(w.getnframes()), '<i2')/32768
    spectrum, f = np.fft.rfft(x), np.fft.rfftfreq(len(x), 1/RATE)
    x = np.fft.irfft(spectrum/(1+(110/np.maximum(f, 1))**6), len(x))      # without the street's hum
    ends = lambda y, last: y*np.minimum(1, _t(len(y)/RATE)/.03)*np.minimum(1, (len(y)-np.arange(len(y)))/RATE/last)
    return {'horn_far': _wav(ends(x, 1.2), .8), 'horn': _wav(ends(x[round(.15*RATE):round(2.75*RATE)], .35))}


def _ring(x, bands):
    """Lift narrow bands (Hz, times): steel that rings."""
    f = np.fft.rfftfreq(len(x), 1/RATE)
    gain = 1+sum(g*np.exp(-((f-c)/(.035*c))**2) for c, g in bands)
    out = np.fft.irfft(np.fft.rfft(x)*gain, len(x))
    return out/np.abs(out).max()


def _fill(x, seconds, lap=.4):
    """A recording as long as asked, its ends lapped over each other."""
    k, n = round(lap*RATE), round(seconds*RATE)
    out = x
    while len(out) < n:
        up = np.linspace(0, 1, k)
        out = np.concatenate((out[:-k], out[-k:]*np.sqrt(1-up)+x[:k]*np.sqrt(up), x[k:]))
    return out[:n]


def train(etmain):
    """Wheels and brakes, out of recordings: drawn tones rang false here too."""
    s = Stock(etmain)
    # Locked wheels: dry steel sliding on steel (a roller door and a gate, slowed) over the hiss of the brakes.
    n = 7.2
    door, gate = 'movers/misc/garage_door_loop_01', 'movers/misc/big_gate2'
    t = _t(n)
    shriek = _ring(_fill(s(door, .72), n), ((2330, 5), (4700, 3)))
    second = _ring(_fill(s(door, .95), n), ((3080, 4), (1450, 2)))
    judder = np.interp(t, np.arange(0, n+.2, .09), .55+.45*np.random.default_rng(8).random(len(np.arange(0, n+.2, .09))))
    take = (shriek*judder*(1-.35*t/n)+.6*second*np.minimum(1, t/1.5)*judder[::-1]+.55*_fill(s(gate, .6, 2500), n)
            + .3*_fill(s('vehicles/truck/truck_stop', .9)[:round(2.5*RATE)], n))
    # The four speakers begin this long after the first (layouts/trainyard_runaway.py, wheels).
    out = {}
    for name, at, long in (('brake_a', 0, 1.5), ('brake_b', .75, 1.7), ('brake_c', 1.6, 2.1), ('brake_d', 2.75, 3.4)):
        part = take[round(at*RATE):round((at+long)*RATE)]
        q = _t(len(part)/RATE)
        out[name] = _wav(part*np.minimum(1, q/.2)*np.minimum(1, (long-q)/(.5 if name != 'brake_d' else 1.4)), .9)
    # Wheels at speed: a seamless loop of 2.8 s with a pair of blows at every joint.
    k, lap = round(2.8*RATE), round(.5*RATE)
    x = s('vehicles/tank/tank_move', .6, 1400)[RATE:RATE+k+lap]
    up = np.linspace(0, 1, lap)
    loop = x[:k].copy()
    loop[:lap] = x[:lap]*np.sqrt(up)+x[k:]*np.sqrt(1-up)
    blow = s('movers/misc/big_gate1', .7, 2500)[:round(.4*RATE)]
    blow = blow*np.exp(-_t(len(blow)/RATE)*9)
    for i in range(8):
        for lag, loud in ((0, .55), (.07, .4)):
            j = (round((i*.35+lag)*RATE)+np.arange(len(blow))) % k
            np.add.at(loop, j, loud*blow)
    out['rumble'] = _wav(loop)
    return out


# `global`: no fading with distance; the engine does that only for streamed sounds.
SCRIPT = """trainyard_horn_far
{
	sound sound/trainyard/horn_far.wav
	auto
	streaming
	global
}
"""
# Battery's words about its generator, from pak0. The game reads Battery's own sound script on Battery only.
SCRIPT += ''.join(f'''
trainyard_{team}_generator_{what}
{{
	sound sound/vo/battery/{team}/hq_{file}.wav
	voice
	streaming
}}
''' for team, what, file in (('allies', 'destroy', 'gendyn'), ('allies', 'destroyed', 'gendest'),
                             ('axis', 'constructed', 'genconst'), ('axis', 'destroyed', 'gendest')))


def files(etmain):
    out = {f'sound/trainyard/{name}.wav': data for name, data in {**horns(), **train(etmain), **crashes(etmain)}.items()}
    out['sound/scripts/trainyard.sounds'] = SCRIPT.encode()
    out['models/trainyard/loco.md3'] = loco(etmain)
    out['models/trainyard/van.md3'] = van()
    out['models/trainyard/tank.md3'] = tank()
    out.update(images(etmain))
    return out
