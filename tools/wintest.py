"""A test yard for the window redesign: the current stitched window (glass,
sill, head, mullions, transom) beside painted candidates from
tools/winpaint.py, all on the trainyard's brick, under a night ambient.

    python3 tools/wintest.py build     # build/ty_wintest/ty_wintest.pk3
    python3 tools/wintest.py look      # in-game shots, build/ingame/ty_wintest/
"""
import json
import subprocess
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build
import winpaint
from trainyard import materials
from claude_map.mapfile import Entity, origin, write_map
from layouts import trainyard as base
from layouts.trainyard_ground import xy
from layouts.trainyard import solid

NAME = 'ty_wintest'
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'build'/NAME
PK3 = OUT/f'{NAME}.pk3'
ETL = Path.home()/'Games/ETLegacy-dev'
WALL_V = 1030     # the wall's face, facing north (+y)
SILL = 100        # window bottoms

# name: (painter, lit)
BOARDS = {
    'factory6x4': (lambda: winpaint.factory(), False),
    'factory6x4_lit': (lambda: winpaint.factory(lit=True, blackout=3), True),
    'factory3x5': (lambda: winpaint.factory(cols=3, rows=5, size=(192, 256), seed=9), False),
    'factory4x3': (lambda: winpaint.factory(cols=4, rows=3, seed=7, broken=1), False),
    'blackout': (lambda: winpaint.factory(blackout=24, broken=0), False),
    'boarded': (lambda: winpaint.boarded(), False),
    'sash_green': (lambda: winpaint.sash(), False),
    'sash_lit': (lambda: winpaint.sash(lit=True), True),
    'sash_grey': (lambda: winpaint.sash(paint=(110, 104, 92), seed=8), False),
}
GLOWS = {'factory6x4_lit': lambda: winpaint.factory_glow(blackout=3),
         'sash_lit': lambda: winpaint.sash_glow()}


def shaders():
    out = []
    for name, (_, lit) in BOARDS.items():
        if not lit:
            continue
        out.append(f"""textures/ty_win/{name}
{{
    qer_editorimage textures/ty_win/{name}.jpg
    q3map_surfacelight 120
    surfaceparm nomarks
    {{
        map $lightmap
        rgbGen identity
    }}
    {{
        map textures/ty_win/{name}.jpg
        blendFunc GL_DST_COLOR GL_ZERO
        rgbGen identity
    }}
    {{
        map textures/ty_win/{name}_glow.jpg
        blendFunc GL_ONE GL_ONE
    }}
}}
""")
    return '\n'.join(out)


class Wall(base.Yard):
    """Only the helpers of the trainyard layout, for the stitched window."""
    def __init__(self):
        self.brushes, self.entities = [], []


def samples():
    """(label, u, width, tall, kind) along the wall, west to east."""
    return [('current', 284, 3.8, 62, 'panes'), ('current lit', 290, 3.8, 62, 'panes_lit'),
            ('factory 6x4', 296, 3.8, 62, 'factory6x4'), ('factory 6x4 lit', 302, 3.8, 62, 'factory6x4_lit'),
            ('factory 3x5 tall', 308, 2.6, 100, 'factory3x5'), ('factory 4x3', 313, 3.2, 62, 'factory4x3'),
            ('blackout', 319, 3.8, 62, 'blackout'), ('boarded', 325, 3.8, 62, 'boarded'),
            ('sash green', 331, 2.4, 90, 'sash_green'), ('sash lit', 336, 2.4, 90, 'sash_lit'),
            ('sash grey', 341, 2.4, 90, 'sash_grey'), ('bricked up', 346, 3.2, 70, 'bricked')]


def painted(wall, u, width, tall, kind):
    """One window: the painted face 3 units proud of the brick, a concrete
    sill and a steel lintel. Three brushes, one opaque face."""
    v = WALL_V
    if kind == 'bricked':
        face = solid(u, v-.04, u+width, v, SILL, SILL+tall, 'ty_switch/redbrick')
        wall.brushes.append(face)
    else:
        tall_image = kind.startswith(('sash', 'factory3x5'))
        wall.panel(u, v-.1, u+width, v, SILL, SILL+tall, '+y', f'ty_win/{kind}',
                   (192, 256) if tall_image else (256, 192), base.IRON)
    wall.box(u-.15, v-.36, u+width+.15, v, SILL-6, SILL, base.CONCRETE)
    wall.box(u-.2, v-.16, u+width+.2, v, SILL+tall, SILL+tall+7, base.STEEL)


def entities():
    wall = Wall()
    B = wall.box
    B(278, 1003, 356, 1032, -16, 0, base.CONCRETE, True)      # yard floor
    B(278, WALL_V, 356, 1032, 0, 260, base.BRICK, True)       # the facade
    B(278, 1004, 279, 1030, 0, 260, base.BRICK, True)
    B(355, 1004, 356, 1030, 0, 260, base.BRICK, True)
    B(278, 1003, 356, 1004, 0, 260, base.BRICK, True)
    B(278, 1003, 356, 1032, 260, 276, base.CONCRETE, True)
    for label, u, width, tall, kind in samples():
        if kind.startswith('panes'):
            wall.panes(u, WALL_V, SILL, width, tall, '+y', kind == 'panes_lit')
        else:
            painted(wall, u, width, tall, kind)
    ents = [Entity('worldspawn', {'_ambient': '22', '_color': '0.55 0.62 0.9', 'message': 'Window test'},
                   wall.brushes)]
    # Moonlight from the north-west, and the yard's warm lamps.
    for u in range(284, 352, 12):
        ents.append(Entity('light', {'origin': origin(*xy(u, 1012), 240), 'light': '420', '_color': '0.6 0.68 1'}))
    for u in (293, 323, 338):
        ents.append(Entity('light', {'origin': origin(*xy(u, 1027), 200), 'light': '160', '_color': '1 .8 .55'}))
    ents += [Entity('info_player_intermission', {'origin': origin(*xy(317, 1010), 120), 'angle': '270'}),
             Entity('info_player_deathmatch', {'origin': origin(*xy(317, 1010), 40), 'angle': '270'})]
    return ents


def build_map():
    home = OUT/build.Q3MAP2_HOME/'etmain'
    for folder in (OUT/'maps', OUT/'scripts', home/'scripts', home/'textures/ty_win'):
        folder.mkdir(parents=True, exist_ok=True)
    files = materials(ETL/'etmain', home)
    for name, (paint, _) in BOARDS.items():
        files[f'textures/ty_win/{name}.jpg'] = paint()
    for name, paint in GLOWS.items():
        files[f'textures/ty_win/{name}_glow.jpg'] = paint()
    for path, data in files.items():
        (home/path).parent.mkdir(parents=True, exist_ok=True)
        (home/path).write_bytes(data)
    shader = shaders()
    (home/'scripts'/'shaderlist.txt').write_text(NAME+'\n')
    (home/'scripts'/f'{NAME}.shader').write_text(shader)
    (OUT/'scripts'/f'{NAME}.shader').write_text(shader)
    path = OUT/'maps'/f'{NAME}.map'
    write_map(path, entities())
    build.compile_map(build.find_q3map2(None), ETL, path)
    (OUT/'scripts'/f'{NAME}.arena').write_text(
        '{\n\tmap\t\t"%s"\n\tlongname\t"Window test"\n\ttype\t\t"wolfmp"\n}\n' % NAME)
    with zipfile.ZipFile(PK3, 'w', zipfile.ZIP_DEFLATED) as z:
        for name in (f'maps/{NAME}.bsp', f'scripts/{NAME}.arena', f'scripts/{NAME}.shader'):
            z.write(OUT/name, name)
        for path, data in files.items():
            z.writestr(path, data)
    print(PK3)


def views():
    def view(name, u, v, z, yaw, pitch):
        x, y = xy(u, v)
        return dict(name=name, x=round(x), y=round(y), z=z, yaw=yaw, pitch=pitch)
    out = [view('overview_w', 300, 1012, 150, -60, 8), view('overview_e', 334, 1012, 150, -120, 8)]
    for label, u, width, tall, kind in samples():
        out.append(view(kind, u+width/2, 1024.5, SILL+tall/2+10, -90, 4))
    path = OUT/'views.json'
    path.write_text(json.dumps({'views': out}))
    return path


if __name__ == '__main__':
    if sys.argv[1:] == ['build']:
        build_map()
    elif sys.argv[1:] == ['look']:
        subprocess.run([sys.executable, str(ROOT/'tools/ingame.py'), NAME, '--pk3', str(PK3),
                        '--views', str(views()), '--offscreen'], check=True)
