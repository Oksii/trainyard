"""A dark test room for the 01:51-round dressing in Trainyard, before any of it
goes into the stage: the generator lamp swapping from its breathing green to
off by script (setstate on two func_statics), an underpass fitting whose tube
flickers while its light stays baked, the faint dust motes (a target_smoke
with its own shader), grime and oil floor stains, the HOCHSPANNUNG plate and
the semaphore arm.

    python3 tools/fxtest.py build
    python3 tools/fxtest.py look
"""
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build
import ingame
from check_trainyard import SETUP
from claude_map.logic import _block
from claude_map.mapfile import Box, Entity, origin, write_map
from layouts import trainyard as yard_layout

NAME = 'ty_fxtest'
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'build'/NAME
PK3 = OUT/f'{NAME}.pk3'
ETL = Path.home()/'Games/ETLegacy-dev'

WALL = 'miltary_wall/concrete_c02'
FLOOR = 'miltary_wall/concrete_c02'
FACES = ('+x', '-x', '+y', '-y', '+z', '-z')


def box(x0, y0, z0, x1, y1, z1, texture=WALL, **faces):
    tex = {n: texture for n in FACES}
    tex.update({k.replace('p', '+').replace('m', '-'): v for k, v in faces.items()})
    return Box((x0, y0, z0), (x1, y1, z1), tex)


def entities():
    world = [box(-400, -400, -64, 400, 400, 0, FLOOR),
             box(-400, -400, 256, 400, 400, 288),
             box(-400, -400, -64, -368, 400, 256), box(368, -400, -64, 400, 400, 256),
             box(-400, -400, 0, 400, -368, 256), box(-400, 368, 0, 400, 400, 256)]
    # The flickering fitting on the ceiling, a steady one beside it.
    world.append(box(-140, 100, 250, -100, 112, 256, 'metal_misc/metal_m04dg', mz='ty_switch/light_flicker'))
    world.append(box(100, 100, 250, 140, 112, 256, 'metal_misc/metal_m04dg', mz='lights/light_c01_2k'))
    # Grime and oil just above the floor.
    world.append(box(-200, -60, 0, -100, 40, 0.25, 'common/nodraw', pz='ty_switch/grime'))
    world.append(box(-60, -40, 0, 20, 40, 0.25, 'common/nodraw', pz='ty_switch/oil'))
    # The warning plate and the semaphore arm on the north wall.
    world.append(box(140, 364, 60, 188, 368, 108, 'metal_misc/metal_m04dg', my='ty_switch/hochspannung'))
    world.append(box(220, 364, 150, 300, 368, 162, 'metal_misc/metal_m04dg', my='ty_switch/semaphore'))
    ents = [Entity('worldspawn', {'_ambient': '60', 'message': 'FX test'}, world),
            Entity('func_static', {'targetname': 'lamp_on', 'scriptname': 'lamp_on'},
                   [box(40, 360, 80, 52, 364, 92, 'metal_misc/metal_m04dg', my='ty_switch/lamp_green')]),
            Entity('func_static', {'targetname': 'lamp_off', 'scriptname': 'lamp_off'},
                   [box(40, 360.1, 80, 52, 364, 92, 'metal_misc/metal_m04dg', my='ty_switch/lamp_off')]),
            Entity('target_smoke', {'origin': origin(-120, 200, 40), 'spawnflags': '6', 'shader': 'ty_switch/dust',
                                    'delay': '400', 'speed': '6000', 'duration': '3000', 'start_size': '30',
                                    'end_size': '60', 'wait': '4'}),
            Entity('script_multiplayer', {'scriptname': 'game_manager', 'origin': origin(0, 0, 200)}),
            Entity('info_player_intermission', {'origin': origin(0, -300, 100), 'angle': '90'})]
    for x, y in ((-250, -250), (250, -250)):
        ents.append(Entity('light', {'origin': origin(x, y, 200), 'light': '300'}))
    for team, cls, flag, y in (('allies', 'team_CTF_bluespawn', '2', -300), ('axis', 'team_CTF_redspawn', '1', -250)):
        for i in range(4):
            ents.append(Entity(cls, {'origin': origin(-200 + 128*i, y, 40), 'angle': '90',
                                     'spawnflags': '3', 'targetname': f'{team}_points'}))
        ents.append(Entity('team_WOLF_objective', {'origin': origin(0, y, 40), 'description': team.title(),
                                                   'spawnflags': flag}))
    return ents


def script():
    return (_block('game_manager', [('spawn', ['wm_axis_respawntime 2', 'wm_allied_respawntime 2',
                                               'wm_number_of_objectives 1', 'wm_set_round_timelimit 30',
                                               'wm_setwinner 0', 'wait 200', 'setstate lamp_off invisible',
                                               'wait 9000', 'setstate lamp_on invisible',
                                               'setstate lamp_off default'])]) + '\n')


def build_map():
    home = OUT/build.Q3MAP2_HOME/'etmain'
    for folder in (OUT/'maps', OUT/'scripts', home/'scripts', home/'textures/ty_switch'):
        folder.mkdir(parents=True, exist_ok=True)
    files = {}
    for board, paint in yard_layout.Yard.extra_boards:
        files[f'textures/ty_switch/{board}.jpg'] = paint()
    for path, data in files.items():
        (home/path).write_bytes(data)
    shader = yard_layout.SHADERS
    (home/'scripts'/'shaderlist.txt').write_text(NAME+'\n')
    (home/'scripts'/f'{NAME}.shader').write_text(shader)
    (OUT/'scripts'/f'{NAME}.shader').write_text(shader)
    path = OUT/'maps'/f'{NAME}.map'
    write_map(path, entities())
    build.compile_map(build.find_q3map2(None), ETL, path)
    (OUT/'maps'/f'{NAME}.script').write_text(script())
    (OUT/'scripts'/f'{NAME}.arena').write_text(
        '{\n\tmap\t\t"%s"\n\tlongname\t"FX test"\n\ttype\t\t"wolfmp wolfsw"\n}\n' % NAME)
    with zipfile.ZipFile(PK3, 'w', zipfile.ZIP_DEFLATED) as z:
        for name in (f'maps/{NAME}.bsp', f'maps/{NAME}.script', f'scripts/{NAME}.arena', f'scripts/{NAME}.shader'):
            z.write(OUT/name, name)
        for path, data in files.items():
            z.writestr(path, data)
    print(PK3)


SHOT = 'setviewpos 0 -200 120 10 90 0 1\nwait 20\n'
TESTS = {'look': 'setviewpos 0 -100 100 -35 90 0 1\nwait 40\nscreenshotJPEG up1\nwait 7\nscreenshotJPEG up2\nwait 11\nscreenshotJPEG up3\nwait 5\nscreenshotJPEG up4\nwait 9\nscreenshotJPEG up5\nsetviewpos -120 60 60 -10 90 0 1\nwait 40\nscreenshotJPEG dust\n' + SHOT + 'wait 60\nscreenshotJPEG a\nwait 3\nscreenshotJPEG b\nwait 3\nscreenshotJPEG c\n'
                 'setviewpos 100 250 90 0 90 0 1\nwait 20\nscreenshotJPEG plate\n'
                 + SHOT + 'wait 300\nscreenshotJPEG later\n'}


def run(mode):
    home = OUT/'runs'/mode
    if home.exists():
        import shutil
        shutil.rmtree(home)
    home.mkdir(parents=True)
    ingame.write_cfgs(home, NAME, [])
    (home/'legacy/ingame/shots.cfg').write_text(SETUP + 'set timescale 1\nset fixedtime 32\nset cg_draw2D 0\n'
                                                + TESTS[mode] + '\nquit\n')
    ingame.offscreen(NAME, ETL, home, PK3, '1280x720', 300).check_returncode()
    log = re.sub(r'\x1b\[[0-9;]*m', '', (home/'client.log').read_text(errors='replace'))
    (home/'plain.log').write_text(log)
    return log


if __name__ == '__main__':
    args = sys.argv[1:]
    if args == ['build']:
        build_map()
        sys.exit()
    for mode in args:
        log = run(mode)
        print(mode, [l for l in log.splitlines() if re.search(r'WARNING|Could not|ERROR|Wrote', l)][:20])
