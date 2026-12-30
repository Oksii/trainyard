"""Build Trainyard: generate the map, compile it with q3map2, check it and pack it.

    python3 tools/trainyard.py

The package lands in build/<name>/<name>.pk3, <name> being layouts/trainyard.py's
stage.name. Always full light and full vis.
"""
import json
import argparse
import re
import shutil
import sys
import subprocess
import zipfile
from ingame import generate_tracemap
from pathlib import Path
import build
from trainyard_cmap import render
from trainyard_paint import build_gate, defend_icon, departures, foliage, gibhub, icon_shader, panel_burnt, stencil, TRACKBEDS, trackbed, turf, verge
from trainyard_tug import railgun_tug
import trainyard_train
from claude_map import checks, commandmap, depthpass, detailvis, hidden, logic, merge, mines, softcurves
from claude_map.mapfile import FACE_NAMES, Box, write_map
from layouts import trainyard_canal, trainyard_ground, trainyard_runaway, trainyard_stage3_art, trainyard_windows
from layouts.trainyard import GREEN, Yard, objdata, script, stage


# Only these diffuse images travel with this map. Private paths avoid loading
# other maps' shaders or overriding textures in an existing installation. They come from the maps
# named here, and assets/borrowed keeps them, so that the build needs only the stock paks.
MATERIALS = {
    'etl_supply_v14': {'brick': 'ischbinz/awall9'},
    'etl_adlernest_v4': {'meter': 'props/controlpanel_c03', 'breaker': 'xlab_props/xpanel_c07'},
    'sos_secret_weapon': {'door': 'sos/sos_door_metal_002', 'shutter': 'sos/sos_door_garage2',
                          'bay3': 'sos/sos_door_garage3', 'bay5': 'sos/sos_door_garage5',
                          'pipes': 'sos/sos_multiplepipes', 'hatch': 'sos/sos_metal_hatch'},
}


def materials(etmain, home):
    files = {}
    for pack, images in MATERIALS.items():
        for name in images:
            target = f'textures/ty_switch/{name}.jpg'
            path = home/target
            path.parent.mkdir(parents=True, exist_ok=True)
            files[target] = (Path(__file__).resolve().parents[1]/'assets/borrowed'/pack/f'{name}.jpg').read_bytes()
            path.write_bytes(files[target])
    # A redder variant of the brick for the Railworks.
    from io import BytesIO
    from PIL import Image
    image = Image.open(BytesIO(files['textures/ty_switch/brick.jpg'])).convert('RGB')
    r, g, b = image.split()
    image = Image.merge('RGB', (r.point(lambda c: min(255, round(c*1.18+6))),
                                g.point(lambda c: round(c*.86)), b.point(lambda c: round(c*.74))))
    out = BytesIO()
    image.save(out, 'JPEG', quality=92)
    target = 'textures/ty_switch/redbrick.jpg'
    files[target] = out.getvalue()
    (home/target).write_bytes(files[target])
    # Floor boards with a calmer grain: seen flat and in motion the stock planks shimmer for players without mipmaps
    # (r_texturemode GL_LINEAR).
    from PIL import ImageFilter
    with zipfile.ZipFile(etmain/'pak0.pk3') as archive:
        name = next(n for n in archive.namelist() if n.startswith('textures/wood/wood_m06a.'))
        image = Image.open(BytesIO(archive.read(name))).convert('RGB')
    w, h = image.size
    tiled = Image.new('RGB', (3*w, 3*h))
    for i in range(9):
        tiled.paste(image, (i % 3*w, i//3*h))
    out = BytesIO()
    tiled.filter(ImageFilter.GaussianBlur(w/190)).crop((w, h, 2*w, 2*h)).save(out, 'JPEG', quality=93)
    target = 'textures/ty_switch/floorboards.jpg'
    files[target] = out.getvalue()
    (home/target).write_bytes(files[target])
    return files


# The brick is drawn before the sky and everything else (sort 1.5: the sky is 2, solid
# surfaces 3), so the graphics card skips what stands behind the walls: 10% on the
# laptop. The ground or more materials as well gave nothing on top.
BRICK_FIRST = ''.join(f'''
textures/ty_switch/{name}
{{
    qer_editorimage textures/ty_switch/{name}.jpg
    sort 1.5
    {{
        map $lightmap
        rgbGen identity
    }}
    {{
        map textures/ty_switch/{name}.jpg
        blendFunc filter
    }}
}}
''' for name in ('brick', 'redbrick'))

# Walls, roofs and floors of these, at least this thick and wide, hide what is behind
# them from vis; everything else stays detail. Measured with tools/perf/overdraw.py:
# thinner or smaller brushes make vis far slower for little.
OPAQUE = re.compile('brick|concrete|caulk|mroof|wood_|int_wall01_white|turf|trackbed|ballast'
                    '|metal_m0|ametal|diamond|bay[0-9]|shutter')
BLOCKER_THICK, BLOCKER_WIDE = 15, 60
# A hint just over the lower roofs: without it one leaf reaches from the ground to the
# sky, and sees over every building. The second is just under the top of the timber
# fences (283): a leaf that reaches over a fence sees all that is behind it.
HINT_Z = 440, 281


def block_views(world):
    """Let the big solid brushes block vis, and split the open air at each HINT_Z."""
    for b in world.brushes:
        if isinstance(b, Box) and b.detail:
            size = sorted(hi-lo for lo, hi in zip(b.mins, b.maxs))
            names = [b.textures.get(f, 'common/caulk') for f in FACE_NAMES]
            solid = all(OPAQUE.search(n) for n in names)
            if solid and size[0] >= BLOCKER_THICK and size[1] >= BLOCKER_WIDE:
                b.detail = False
    sky = [b for b in world.brushes if isinstance(b, Box) and 'ty_switch/night' in b.textures.values()]
    lo, hi = [min(b.mins[a] for b in sky) for a in (0, 1)], [max(b.maxs[a] for b in sky) for a in (0, 1)]
    faces = dict.fromkeys(FACE_NAMES, 'common/skip') | {'-z': 'common/hint'}
    world.brushes += [Box((*lo, z), (*hi, z+8), dict(faces)) for z in HINT_Z]
    # The helipad and its approaches shared a 1024-wide leaf with views over
    # the roofs. Keep the low courtyard separate from the bridge and streets.
    for axis, cuts in enumerate(((-4864, -4608, -4352, -3840), (-4864, -4608, -4352, -3840), (112, 192))):
        for cut in cuts:
            low, high = [-5120, -5120, -64], [-3584, -3584, 280]
            low[axis], high[axis] = cut, cut+8
            sides = dict.fromkeys(FACE_NAMES, 'common/skip')
            sides['-'+'xyz'[axis]] = 'common/hint'
            world.brushes.append(Box(tuple(low), tuple(high), sides))


# Where the terrain runs on into flat ground, in plan coordinates.
SEAMS = [((255.5, 1008), (264, 1008)), ((285, 1008), (294, 1008)), ((294, 1010), (296, 1010)),
         ((376, 1008), (388, 1008)), ((376, 1032), (383, 1032)), ((246, 968), (246, 984))]
SEAM_FADE = 10


def light_pages(bsp):
    """The engine brightens external light pages twice as much as Radar's terrain
    blend did: halve the pages the terrain is on. At the SEAMS they stay whole, as the
    flat ground is, or the grass changes shade in one line."""
    import struct
    import numpy as np
    from PIL import Image
    from layouts.trainyard_ground import SCALE
    data = bsp.read_bytes()
    lump = lambda n: data[slice(*(lambda o, l: (o, o+l))(*struct.unpack_from('<ii', data, 8+8*n)))]
    shaders = lump(1)
    verts = np.frombuffer(lump(10), '<f4').reshape(-1, 11)
    index = np.frombuffer(lump(11), '<i4')
    pages, terrain = {True: set(), False: set()}, {}
    for s in np.frombuffer(lump(13), '<i4').reshape(-1, 26):
        if s[7] >= 0:
            ground = b'lmterrain' in shaders[s[0]*72:s[0]*72+64]
            pages[ground].add(int(s[7]))
            if ground:
                terrain.setdefault(int(s[7]), []).append(verts[s[3]:s[3]+s[4]][index[s[5]:s[5]+s[6]]].reshape(-1, 3, 11))
    assert pages[True] and not pages[True] & pages[False], 'terrain shares a light page'
    for page, tris in terrain.items():
        path = bsp.with_suffix('')/f'lm_{page:04}.tga'
        image = np.asarray(Image.open(path).convert('RGB')).astype(float)
        h, w = image.shape[:2]
        gain = np.full((h, w), .5)
        inside = np.zeros((h, w), bool)
        # The light samples of each triangle first, then the margin round them.
        for margin in (.01, 2):
            for t in np.concatenate(tris):
                q = t[:, 5:7]*(w, h)
                e1, e2 = q[1]-q[0], q[2]-q[0]
                area = e1[0]*e2[1]-e1[1]*e2[0]
                if abs(area) < 1e-6:
                    continue
                x0, y0 = np.maximum(np.floor(q.min(0)-margin), 0).astype(int)
                x1, y1 = np.minimum(np.ceil(q.max(0)+margin), (w, h)).astype(int)
                y, x = np.mgrid[y0:y1, x0:x1]
                dx, dy = x+.5-q[0, 0], y+.5-q[0, 1]
                b1, b2 = (dx*e2[1]-dy*e2[0])/area, (dy*e1[0]-dx*e1[1])/area
                # Barycentric slack worth `margin` samples at each edge.
                slack = [margin*np.hypot(*e)/abs(area) for e in (e2-e1, e2, e1)]
                hit = (1-b1-b2 >= -slack[0]) & (b1 >= -slack[1]) & (b2 >= -slack[2]) & ~inside[y0:y1, x0:x1]
                if not hit.any():
                    continue
                at = t[0, :2]+b1[hit][:, None]*(t[1, :2]-t[0, :2])+b2[hit][:, None]*(t[2, :2]-t[0, :2])
                u, v = 320+at[:, 0]/SCALE, 1020-at[:, 1]/SCALE
                near = np.min([np.hypot(np.maximum(np.maximum(a-u, u-c), 0), np.maximum(np.maximum(b-v, v-d), 0))
                               for (a, b), (c, d) in SEAMS], 0)
                f = np.clip(1-near/SEAM_FADE, 0, 1)
                gain[y0:y1, x0:x1][hit] = .5+.5*f*f*(3-2*f)
                if margin < 1:
                    inside[y0:y1, x0:x1] |= hit
        Image.fromarray((image*gain[..., None]).astype('uint8')).save(path)


def shader_list(etl):
    """The paks' shader files by name, for q3map2, which reads only those a list names. An editor's setup leaves such a
    list in the game's folder; a plain install has none, and the ground then lost its material (on GitHub)."""
    if (etl/'etmain/scripts/shaderlist.txt').exists():
        return []
    names = set()
    for i in range(3):
        with zipfile.ZipFile(etl/f'etmain/pak{i}.pk3') as pak:
            names |= {n[8:-7].lower() for n in pak.namelist() if n.lower().startswith('scripts/') and n.endswith('.shader')}
    return sorted(names)


def compile_all(yard, entities, shader, files, etl, out, home, pack=False, redraw=False):
    """The map file, its compile, and all that is worked into the BSP afterwards."""
    name = stage.name
    source = out/'maps'/f'{name}.map'
    entities.extend(railgun_tug(etl/"etmain", home.parent))
    block_views(entities[0])
    scripts = [*stock_shaders(etl), shader]
    if pack or redraw:
        fresh = source.with_suffix('.fresh')
        write_map(fresh, entities)
        same = source.exists() and fresh.read_bytes() == source.read_bytes()
        fresh.unlink()
        if not same:
            raise SystemExit('the geometry or an entity changed since the last compile: build without --pack')
        if redraw:
            bsp = source.with_suffix('.bsp')
            shutil.copyfile(bsp.with_name(f'{name}_compiled.bsp'), bsp)
            rework(bsp, scripts)
        return
    write_map(source, entities)
    # Large light pages: 3 instead of 104, so walls of one material draw together.
    build.compile_map(build.find_q3map2(None), etl, source, light_args=('-lightmapsize', '1024', '-external'))
    bsp = source.with_suffix('.bsp')
    problems = checks.check_models(entities, bsp)
    if problems:
        raise SystemExit(problems)
    print("Peak triangles", max(checks.visible_triangles(bsp)))
    # The command map is drawn from the compiled map, so it always matches.
    render(bsp, stage, yard, files, etl/'etmain').save(out/'levelshots'/f'{name}_cc.tga')
    light_pages(bsp)
    shutil.copyfile(bsp, bsp.with_name(f'{name}_compiled.bsp'))      # for --redraw
    rework(bsp, scripts)


def stock_shaders(etl):
    return [z.read(n).decode('latin-1') for f in sorted((etl/'etmain').glob('pak[0-9].pk3'))
            for z in [zipfile.ZipFile(f)] for n in z.namelist() if n.endswith('.shader')]


# Blended ground, shared by the canals and the grass beside them.
GROUND = r'textures/radar/lmterrain2_\d(?:to\d)?'


def in_canal(x, y):
    """No mines in the canals: the bed and the foot of its banks by the switch, all between the walls in the last stage."""
    u, v = 320+x/30, 1020-y/30
    centre, width, *_ = trainyard_ground.section(v)
    return trainyard_canal.inside(trainyard_canal.CANAL, u, v) or (924 <= v <= 1188 and abs(u-centre) < width+5)


def hide_behind_sky(bsp):
    """The south sky wall of the White Building yard screens the distant viaduct pier.

    ET draws sky at infinity. Discard a detail group only when every ray from
    the viewer leaf to its bounds crosses the full-height sky wall at v=1158.
    Only renderer groups have cluster numbers beyond the stored PVS rows.
    """
    import struct
    import numpy as np

    data = bsp.read_bytes()
    where = [struct.unpack_from('<ii', data, 8+8*i) for i in range(17)]
    lumps = [data[o:o+n] for o,n in where]
    cells = np.frombuffer(lumps[detailvis.LEAFS], '<i4').reshape(-1, 12).copy()
    nodes = np.frombuffer(lumps[detailvis.NODES], '<i4').reshape(-1, 9).copy()
    vis = lumps[detailvis.VIS]
    count, width = struct.unpack_from('<ii', vis)
    rows = (len(vis)-8)//width
    bits = np.unpackbits(np.frombuffer(vis, 'u1', offset=8).reshape(rows, width), axis=1, bitorder='little')

    # Separate the train breach from the landing. Both inherit all the original
    # brushes and visibility, including which other clusters see players here.
    pit, = np.flatnonzero(np.all(cells[:, 2:8] == [-6915,-3345,0,-6474,-3072,281], axis=1))
    original = cells[pit, 0]
    cells[cells[:, 0] >= rows, 0] += 2
    for axis, cut in ((0, -6544), (1, -3330)):
        old = cells[pit].copy()
        plane = len(lumps[detailvis.PLANES])//16
        direction = np.eye(3)[axis]
        lumps[detailvis.PLANES] += struct.pack('<8f', *direction, cut, *-direction, -cut)
        children = nodes[:, 1:3]
        children[children == -1-pit] = len(nodes)
        nodes = np.vstack([nodes, [plane, -1-len(cells), -1-pit, *old[2:8]]])
        old[0], old[2+axis], cells[pit, 5+axis] = rows+axis, cut, cut
        cells = np.vstack([cells, old])
    order = np.r_[np.arange(rows), original, original, np.arange(rows, count)]
    count, rows = count+2, rows+2
    width = (count+63)//64*8
    masks = np.zeros((rows, width*8), 'u1')
    masks[:, :count] = bits[order[:rows]][:, order]
    wall = -4125
    groups = cells[(cells[:, 0] >= rows) & (cells[:, 6] < wall)]
    valid = (cells[:, 3] <= cells[:, 6])  # skip the compiler’s empty sentinel leaf
    for cell in cells[valid & (cells[:, 0] >= 0) & (cells[:, 0] < rows) & (cells[:, 3] > wall)]:
        # Project the four extreme x coordinates at both ends of each y interval.
        inside = np.ones(len(groups), bool)
        for y in cell[[3, 6]]:
            for target in groups[:, [3, 6]].T:
                t = (y-wall)/(y-target)
                inside &= cell[2] + t*(groups[:, 2]-cell[2]) > -7029
                inside &= cell[5] + t*(groups[:, 5]-cell[5]) < -5769
        masks[cell[0], groups[inside, 0]] = 0
    lumps[detailvis.VIS] = struct.pack('<ii', count, width) + np.packbits(masks, axis=1, bitorder='little').tobytes()
    lumps[detailvis.LEAFS] = cells.astype('<i4').tobytes()
    lumps[detailvis.NODES] = nodes.astype('<i4').tobytes()
    detailvis._write(bsp, data, where, lumps)


def rework(bsp, scripts):
    """What is worked into the compiled BSP: how it is drawn, and which curves collide."""
    clear = depthpass.see_through(scripts)
    # Nor on gravel: the track bed and the bridge over the last canal.
    mines.clear(bsp, GROUND, in_canal, 'textures/ty_switch/bed_', ['textures/ty_switch/trackbed'])
    places = [tuple(float(x) for x in line.split('\t')[1].split(','))
              for line in (build.ROOT/'omnibot/trainyard.way.csv').read_text().splitlines()]
    detailvis.add(bsp, scripts, clear, eyes=[(x, y, z+up) for x, y, z in places for up in hidden.STANCES.values()])
    spots = json.loads((build.ROOT/'views/slow_spots.json').read_text())
    first = hidden.worth_drawing_first(bsp, clear, scripts, places, spots)
    print('depth pass:', *depthpass.add(bsp, scripts, first)[1:], 'surfaces of the world and of moving parts')
    merge.add(bsp, 12)
    merge.settle(bsp, {depthpass.SHADER})
    merge.loosen(bsp)
    # The last stage's curves all have plain bodies behind them.
    print('curves without collision:', softcurves.add(bsp, lambda x, y, z: y < (1020-1061)*30))
    hide_behind_sky(bsp)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--etl', type=Path, default=Path.home()/'Games/ETLegacy-dev')
    parser.add_argument('--pack', action='store_true',
                        help='reuse the last compiled map: only the script, texts and images changed')
    parser.add_argument('--redraw', action='store_true',
                        help='like --pack, but do the drawing passes again on the last compiled map')
    parser.add_argument('--trackbed', choices=TRACKBEDS, default='gravel', help='what the main tracks lie in')
    args = parser.parse_args()
    etl = args.etl.resolve()
    name = stage.name
    out = build.ROOT/'build'/name
    home = out/build.Q3MAP2_HOME/'etmain'/'scripts'
    for folder in [home, out/'maps', out/'scripts', out/'levelshots']:
        folder.mkdir(parents=True, exist_ok=True)
    yard = Yard()
    entities = yard.build()
    indices = home.parent/"maps"
    indices.mkdir(exist_ok=True)
    (indices/f"{name}_ground.tga").write_bytes(yard.index)
    (indices/f"{name}_canal.tga").write_bytes(yard.canal_index)
    shader = commandmap.shader(name) + """
textures/ty_switch/night
{
    qer_editorimage textures/skies_sd/goldrush_clouds.tga
    q3map_lightRGB 0.46 0.60 1
    q3map_skylight 55 3
    """+yard.sun+"""
    surfaceparm sky
    surfaceparm noimpact
    surfaceparm nolightmap
    surfaceparm nodlight
    skyparms textures/skies_sd/wurzburg_env/sky 512 -
    sunshader textures/skies_sd/full_moon2
    {
        fog off
        map textures/skies_sd/goldrush_clouds.tga
        tcMod scale 4 4
        tcMod scroll 0.0015 -0.003
        rgbGen const ( 0.55 0.69 0.94 )
    }
    {
        fog off
        map textures/skies/nightsky1.jpg
        tcMod scale 8 8
        blendFunc add
        rgbGen const ( 0.66 0.79 1 )
    }
    {
        fog off
        clampmap textures/skies_sd/goldrush_mask.tga
        blendFunc blend
        tcMod scale 0.956 0.956
        tcMod transform 1 0 0 1 -1 -1
        rgbGen const ( 0.28 0.36 0.55 )
    }
}
textures/ty_switch/leaves
{
    qer_editorimage models/mapobjects/tree_temperate_sd/leaves_temperate1.tga
    surfaceparm nonsolid
    surfaceparm alphashadow
    surfaceparm trans
    surfaceparm nomarks
    cull none
    {
        map models/mapobjects/tree_temperate_sd/leaves_temperate1.tga
        alphaFunc GE128
        depthWrite
        rgbGen const ( 0.27 0.31 0.26 )
    }
}
textures/ty_switch/bark
{
    qer_editorimage models/mapobjects/tree_temperate_sd/trunk_temperate.tga
    surfaceparm woodsteps
    {
        map $lightmap
        rgbGen identity
    }
    {
        map models/mapobjects/tree_temperate_sd/trunk_temperate.tga
        tcMod transform 0 1 1 0 0 0
        blendFunc filter
        rgbGen identity
    }
}
textures/ty_switch/limb
{
    qer_editorimage models/mapobjects/tree_temperate_sd/trunk_temperate.tga
    surfaceparm nonsolid
    surfaceparm nomarks
    {
        map $lightmap
        rgbGen identity
    }
    {
        map models/mapobjects/tree_temperate_sd/trunk_temperate.tga
        tcMod transform 0 1 1 0 0 0
        blendFunc filter
        rgbGen identity
    }
}
textures/ty_switch/leaves_heart
{
    qer_editorimage textures/ty_switch/leaves_heart.jpg
    sort 2
    surfaceparm nonsolid
    surfaceparm nomarks
    surfaceparm nolightmap
    {
        map textures/ty_switch/leaves_heart.jpg
        rgbGen const ( 0.27 0.31 0.26 )
    }
}
"""
    shader += f"""
textures/{GREEN}
{{
    qer_editorimage textures/lights/light_m16.tga
    {{
        map textures/lights/light_m16.tga
        rgbGen const ( 0.21 1 0.63 )
    }}
}}
textures/ty_switch/pool
{{
    qer_editorimage textures/liquids_sd/siwa_water.tga
    surfaceparm trans
    surfaceparm nonsolid
    surfaceparm nomarks
    surfaceparm water
    cull none
    {{
        map textures/liquids_sd/siwa_water.tga
        blendFunc blend
        rgbGen const ( 0.49 0.66 0.76 )
        alphaGen const 0.77
        tcMod scroll 0.008 -0.003
    }}
    {{
        map textures/effects/envmap_radar.tga
        tcGen environment
        blendFunc add
        rgbGen const ( 0.29 0.34 0.37 )
        tcMod turb 0 0.013 0 0.1
    }}
}}
"""
    shader += '''
textures/ty_switch/glass
{
    qer_editorimage textures/effects/envmap_radar.tga
    qer_trans 0.4
    surfaceparm trans
    surfaceparm glass
    surfaceparm nomarks
    cull none
    // Grimy and tinted, so it reads as a pane that stops bullets:
    // darken what is behind, then a clear sheen.
    {
        map $whiteimage
        blendFunc GL_DST_COLOR GL_ZERO
        rgbGen const ( 0.42 0.47 0.5 )
    }
    // A fixed sheen, not an environment map: that one swam as the
    // camera moved and read as flicker.
    {
        map textures/effects/envmap_radar.tga
        tcMod scale 0.25 0.25
        blendFunc add
        rgbGen const ( 0.16 0.18 0.2 )
    }
}
textures/ty_switch/culvert
{
    qer_editorimage textures/metal_misc/diamond_m03.tga
    surfaceparm nolightmap
    {
        map textures/metal_misc/diamond_m03.tga
        rgbGen const ( 0.065 0.065 0.075 )
    }
}
textures/ty_switch/ballast
{
    qer_editorimage textures/temperate_sd/dirt3.tga
    q3map_tcGen ivector ( 512 0 0 ) ( 0 512 0 )
    q3map_tcMod scale 2 2
    q3map_tcMod rotate 37
    surfaceparm gravelsteps
    {
        map textures/temperate_sd/dirt3.tga
        rgbGen identity
    }
    {
        map $lightmap
        blendFunc filter
    }
}
'''
    files = materials(etl/'etmain', home.parent)
    boards = [('departures', departures), ('build_gate', build_gate), ('panel_burnt', panel_burnt)]
    # Painted windows.
    shader += trainyard_windows.shaders()
    boards += trainyard_windows.boards()
    # The layout's own shaders and painted boards.
    shader += (yard.extra_shaders + trainyard_runaway.SHADERS + trainyard_stage3_art.SHADERS + trainyard_train.shaders() + BRICK_FIRST
               + depthpass.SCRIPT)
    boards += yard.extra_boards + trainyard_runaway.BOARDS + trainyard_stage3_art.BOARDS
    # The runaway train's models and sounds.
    files.update(trainyard_train.files(etl/'etmain'))
    # The flat ground wears the terrain's patchy grass over dirt too, baked into one seamless image.
    with zipfile.ZipFile(etl/'etmain'/'pak0.pk3') as archive:
        heart = foliage(archive.read('models/mapobjects/tree_temperate_sd/leaves_temperate1.tga'))
        dirt, grass = (archive.read(f'textures/temperate_sd/{n}.tga') for n in ('master_grass_dirt3','grass_dense1'))
    files['textures/ty_switch/turf.jpg'] = turf(dirt, grass)
    files['textures/ty_switch/leaves_heart.jpg'] = heart
    for path in ('turf.jpg','leaves_heart.jpg'):
        (home.parent/'textures/ty_switch'/path).write_bytes(files['textures/ty_switch/'+path])
    shader += '''
textures/ty_switch/turf
{
    qer_editorimage textures/temperate_sd/grass_dense1.tga
    q3map_tcGen ivector ( 2048 0 0 ) ( 0 2048 0 )
    q3map_tcMod scale 2 2
    q3map_tcMod rotate 37
    surfaceparm grasssteps
    surfaceparm landmine
    {
        map textures/ty_switch/turf.jpg
        rgbGen identity
    }
    {
        map $lightmap
        blendFunc filter
    }
}
'''
    # The main tracks lie in gravel, with the grass creeping over its edge. --trackbed picks another surface.
    with zipfile.ZipFile(etl/'etmain'/'pak0.pk3') as archive:
        def stock_image(name):
            return archive.read(next(n for n in archive.namelist() if n.rsplit('.',1)[0] == 'textures/'+name))
        files['textures/ty_switch/trackbed.jpg'] = trackbed(stock_image, args.trackbed)
    for side in 'nsw':
        files[f'textures/ty_switch/verge_{side}.tga'] = verge(files['textures/ty_switch/turf.jpg'], side)
    files['textures/ty_switch/gibhub.tga'] = gibhub(Path(__file__).resolve().parents[1]/'assets')
    for path in ('trackbed.jpg','verge_n.tga','verge_s.tga','verge_w.tga','gibhub.tga'):
        (home.parent/'textures/ty_switch'/path).write_bytes(files['textures/ty_switch/'+path])
    shader += '''
textures/ty_switch/trackbed
{
    qer_editorimage textures/ty_switch/trackbed.jpg
    q3map_tcGen ivector ( 2048 0 0 ) ( 0 2048 0 )
    q3map_tcMod scale 2 2
    q3map_tcMod rotate 37
    surfaceparm gravelsteps
    {
        map textures/ty_switch/trackbed.jpg
        rgbGen identity
    }
    {
        map $lightmap
        blendFunc filter
    }
}
'''
    for path in ('verge_n','verge_s','verge_w','gibhub'):
        shader += f'''
textures/ty_switch/{path}
{{
    qer_editorimage textures/ty_switch/{path}.tga
    surfaceparm nonsolid
    surfaceparm trans
    surfaceparm nomarks
    polygonOffset
    {{
        map textures/ty_switch/{path}.tga
        alphaFunc GE128
        depthWrite
        rgbGen identity
    }}
    {{
        map $lightmap
        depthFunc equal
        blendFunc filter
    }}
}}
'''
    for nameplate, paint in boards:
        board = f'textures/ty_switch/{nameplate}.jpg'
        files[board] = paint()
        (home.parent/board).write_bytes(files[board])
    for what, icon in logic.DEFEND_ICONS.items():
        files[icon+'.tga'] = defend_icon(what)
        shader += icon_shader(icon)
    for icon in logic.GRENADE_ICONS.values():              # the stock grenades fill their frame
        shader += icon_shader(icon,icon.replace('ty_','cm_'),.7)
    for design in ('dive','shoal','north','south'):
        path = f'textures/ty_switch/{design}'
        files[path+'.tga'] = stencil(design)
        (home.parent/(path+'.tga')).write_bytes(files[path+'.tga'])
        shader += f'''
{path}
{{
    qer_editorimage {path}.tga
    surfaceparm nonsolid
    surfaceparm trans
    surfaceparm nomarks
    {{
        map {path}.tga
        alphaFunc GE128
        depthWrite
    }}
    {{
        map $lightmap
        depthFunc equal
        blendFunc filter
    }}
}}
'''
    shader += mines.twins(stock_shaders(etl), GROUND, 'textures/ty_switch/bed_')
    stock = checks.StockAssets(etl/'etmain')
    stock.files.update(files)
    stock.shaders |= checks.shader_names(shader)            # the map's own icons
    problems = checks.check_assets(entities, script(), stock, checks.shader_names(shader))
    problems += checks.check_script(entities, script())
    if problems:
        raise SystemExit(problems)
    (home/'shaderlist.txt').write_text(''.join(f'{n}\n' for n in [*shader_list(etl), name]))
    for folder in [home, out/'scripts']:
        (folder/f'{name}.shader').write_text(shader)
    (out/'scripts'/f'{name}.arena').write_text(logic.arena(stage))
    (out/'maps'/f'{name}.script').write_text(script())
    (out/'maps'/f'{name}.objdata').write_text(objdata)
    compile_all(yard, entities, shader, files, etl, out, home, args.pack, args.redraw)
    # Keep the paper frame and its transparent edges in the menu preview.
    from PIL import Image
    shot = Image.open(Path(__file__).resolve().parents[1]/'layouts'/f'{name}_levelshot.png')
    shot.convert('RGBA').resize((512, 512), Image.LANCZOS).save(out/'levelshots'/f'{name}.tga')
    package = build.pack(stage, out)
    with zipfile.ZipFile(package, 'a', zipfile.ZIP_DEFLATED) as archive:
        for path, data in files.items():
            archive.writestr(path, data)
    trace = generate_tracemap(etl, package)
    with zipfile.ZipFile(package, 'a', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(f'maps/{name}_tracemap.tga', trace)
        # Fireteam location names, if the stage has them
        # (tools/trainyard_locations.py writes them).
        loc = Path(__file__).resolve().parents[1]/'layouts'/f'{name}_loc.dat'
        if loc.exists():
            archive.writestr(f'maps/{name}_loc.dat', loc.read_text())
            # ET:Legacy itself ships trainyard_loc_override.dat, for a 2on2 map of 2006 with the same name, and
            # reads it before _loc.dat. Only _loc_local.dat comes before that (cg_locations.c, CG_LoadLocations).
            archive.writestr(f'maps/{name}_loc_local.dat', loc.read_text())
        # Credits for what comes from other maps, where players look for them. Notepad wants CRLF.
        readme = Path(__file__).resolve().parents[1]/'layouts'/f'{name}_readme.txt'
        archive.writestr(readme.name, readme.read_text().replace('\n', '\r\n'))
    # What players get. The tools want the package named after the map.
    if subprocess.run([sys.executable, Path(__file__).with_name('check_seen.py'), package]).returncode:
        raise SystemExit(f'{package} has holes in its picture: a drawing pass went wrong')
    release = package.with_name(f'{name}_{stage.version}.pk3')
    shutil.copyfile(package, release)
    print(release)


if __name__ == '__main__':
    main()
