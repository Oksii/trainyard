"""A one-room test map for Trainyard's decorative MGs: they must look like
Radar's broken MG 42 (a misc_mg42 without tripod, broken: the gun model on
its broken frame, smoking) yet never work, so no misc_mg42 is used.

West: a real misc_mg42 (spawnflags 2, no tripod, as on Radar) on a post,
first shown working, then shot until it breaks. East: the decorative copy, a
misc_gamemodel of the same gun held on frame 2 with a white target_smoke.
The shot shows both from the front.

    python3 tools/mgtest.py build
    python3 tools/mgtest.py look
"""
import re
import sys
import zipfile
from pathlib import Path

import build
import ingame
from check_trainyard import SETUP
from claude_map.logic import _block
from claude_map.mapfile import Box, Entity, origin, write_map

NAME = 'ty_mgtest'
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'build'/NAME
PK3 = OUT/f'{NAME}.pk3'
ETL = Path.home()/'Games/ETLegacy-dev'

WALL = 'miltary_wall/concrete_c02'
TRIGGER = 'common/trigger'
FACES = ('+x', '-x', '+y', '-y', '+z', '-z')


def box(x0, y0, z0, x1, y1, z1, texture=WALL):
    return Box((x0, y0, z0), (x1, y1, z1), {n: texture for n in FACES})


METAL = 'metal_misc/metal_m04dg'


def broken_mg(x, y, z, angle):
    """The decorative MG: gun origin 24 above the misc_mg42 origin, frame 2
    (frames 1 from start 1: the client shows frame start+1), and smoke."""
    return [Entity('misc_gamemodel', {'model': 'models/multiplayer/mg42/mg42.md3', 'origin': origin(x, y, z+24),
                                      'angles': f'0 {angle} 0', 'spawnflags': '2', 'frames': '1', 'start': '1', 'fps': '1'}),
            Entity('target_smoke', {'origin': origin(x, y, z+34), 'spawnflags': '6', 'delay': '100',
                                    'time': '1500', 'duration': '900', 'start_size': '10', 'end_size': '22',
                                    'wait': '20'})]


def entities():
    world = [box(-800, -800, -64, 800, 800, 0),
             box(-800, -800, 1024, 800, 800, 1056),
             box(-800, -800, -64, -768, 800, 1024), box(768, -800, -64, 800, 800, 1024),
             box(-800, -800, 0, 800, -768, 1024), box(-800, 768, 0, 800, 800, 1024)]
    for x in (-120, 120):
        world.append(box(x-3, 397, 0, x+3, 403, 40, METAL))      # post under the gun
        world.append(box(x-10, 390, 40, x+10, 410, 44, METAL))   # plate
    ents = [Entity('worldspawn', {'_ambient': '90', 'message': 'MG test'}, world)]
    for x, y in ((-400, -300), (400, -300), (-400, 400), (400, 400), (0, 200)):
        ents.append(Entity('light', {'origin': origin(x, y, 600), 'light': '1200'}))
    ents += [Entity('script_multiplayer', {'scriptname': 'game_manager', 'origin': origin(0, 0, 200)}),
             Entity('info_player_intermission', {'origin': origin(0, 600, 200), 'angle': '270'}),
             Entity('misc_mg42', {'origin': origin(-120, 400, 44), 'angle': '270', 'spawnflags': '2',
                                  'harc': '50', 'varc': '50', 'targetname': 'mg_real', 'health': '1'})]
    ents += broken_mg(120, 400, 44, 180)
    for team, cls, flag, y in (('allies', 'team_CTF_bluespawn', '2', -600), ('axis', 'team_CTF_redspawn', '1', -300)):
        for i in range(6):
            ents.append(Entity(cls, {'origin': origin(-320 + 128*i, y, 40), 'angle': '90',
                                     'spawnflags': '3', 'targetname': f'{team}_points'}))
        ents.append(Entity('team_WOLF_objective', {'origin': origin(0, y, 40), 'description': team.title(),
                                                   'spawnflags': flag}))
    return ents


def script():
    return _block('game_manager', [('spawn', ['wm_axis_respawntime 2', 'wm_allied_respawntime 2',
                                              'wm_number_of_objectives 1', 'wm_set_round_timelimit 30',
                                              'wm_setwinner 0'])]) + '\n'
def build_map():
    for folder in (OUT/'maps', OUT/'scripts', OUT/build.Q3MAP2_HOME/'etmain'):
        folder.mkdir(parents=True, exist_ok=True)
    path = OUT/'maps'/f'{NAME}.map'
    write_map(path, entities())
    build.compile_map(build.find_q3map2(None), ETL, path)
    (OUT/'maps'/f'{NAME}.script').write_text(script())
    (OUT/'scripts'/f'{NAME}.arena').write_text(
        '{\n\tmap\t\t"%s"\n\tlongname\t"MG test"\n\ttype\t\t"wolfmp wolfsw"\n}\n' % NAME)
    with zipfile.ZipFile(PK3, 'w', zipfile.ZIP_DEFLATED) as z:
        for name in (f'maps/{NAME}.bsp', f'maps/{NAME}.script', f'scripts/{NAME}.arena'):
            z.write(OUT/name, name)
    print(PK3)


TESTS = {'look': 'setviewpos 0 230 40 0 90 0 1\nwait 100\nscreenshotJPEG working\n'
                  'setviewpos -120 360 200 89 90 0 1\nwait 20\nweaponbank 4\nwait 55\n+attack\nwait 10\n-attack\nwait 60\n'
                  'setviewpos 0 -500 40 0 90 0 1\nwait 280\n'
                  'setviewpos 0 230 40 0 90 0 1\nwait 120\nscreenshotJPEG front\n'
                  'setviewpos 0 300 70 0 90 0 1\nwait 40\nscreenshotJPEG near\n'}


def run(mode):
    home = OUT/'runs'/mode
    if home.exists():
        import shutil
        shutil.rmtree(home)
    home.mkdir(parents=True)
    ingame.write_cfgs(home, NAME, [])
    setup = SETUP.replace('set timescale 2', 'set fixedtime 70\nset timescale 1')
    (home/'legacy/ingame/shots.cfg').write_text(setup + 'set g_debugDamage 1\nset timescale 1\nset fixedtime 32\nset cg_draw2D 0\n'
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
        print(mode, [l for l in log.splitlines() if re.search(r'health:|Wrote screenshots', l)][:12])
