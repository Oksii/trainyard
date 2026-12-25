"""A one-room test map that proves the health and ammo cabinets before they go
into the underpass: a misc_cabinet_health fed by a trigger_heal and a
misc_cabinet_supply fed by a trigger_ammo, wired as Oasis wires them.

The player falls twice from a ledge-high setviewpos (50 damage each). With
g_debugDamage the server prints the health before each hit. Standing in the
heal trigger between the falls must raise it back from 50.

    python3 tools/cabtest.py build
    python3 tools/cabtest.py heal|control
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

NAME = 'ty_cabtest'
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'build'/NAME
PK3 = OUT/f'{NAME}.pk3'
ETL = Path.home()/'Games/ETLegacy-dev'

WALL = 'miltary_wall/concrete_c02'
TRIGGER = 'common/trigger'
FACES = ('+x', '-x', '+y', '-y', '+z', '-z')


def box(x0, y0, z0, x1, y1, z1, texture=WALL):
    return Box((x0, y0, z0), (x1, y1, z1), {n: texture for n in FACES})


def cabinets(x, y, z, angle):
    """Health at x, ammo 110 units to its right, both facing angle (0 or 180 or 90 or 270).
    Mirrors Oasis: triggers 44 wide, 42 in front of the stand and 14 behind."""
    import math
    fx, fy = round(math.cos(math.radians(angle))), round(math.sin(math.radians(angle)))
    rx, ry = fy, -fx
    out = []
    for kind, k in (('health', 0), ('ammo', 1)):
        cx, cy = x + rx*110*k, y + ry*110*k
        xs = sorted([cx - 22*abs(ry) + 42*fx, cx + 22*abs(ry) - 14*fx]) if fx else [cx-22, cx+22]
        ys = sorted([cy - 22*abs(rx) + 42*fy, cy + 22*abs(rx) - 14*fy]) if fy else [cy-22, cy+22]
        trig = [box(xs[0], ys[0], z+2, xs[1], ys[1], z+84, TRIGGER)]
        name = f'cab_{kind}'
        if kind == 'health':
            out.append(Entity('trigger_heal', {'target': name, 'healtotal': '400'}, trig))
            out.append(Entity('misc_cabinet_health', {'targetname': name, 'origin': origin(cx, cy, z), 'angle': str(angle)}))
        else:
            out.append(Entity('trigger_ammo', {'target': name, 'ammototal': '20', 'ammorate': '1'}, trig))
            out.append(Entity('misc_cabinet_supply', {'targetname': name, 'origin': origin(cx, cy, z), 'angle': str(angle)}))
    return out


def entities():
    world = [box(-800, -800, -64, 800, 800, 0),
             box(-800, -800, 1024, 800, 800, 1056),
             box(-800, -800, -64, -768, 800, 1024), box(768, -800, -64, 800, 800, 1024),
             box(-800, -800, 0, 800, -768, 1024), box(-800, 768, 0, 800, 800, 1024)]
    ents = [Entity('worldspawn', {'_ambient': '90', 'message': 'Cabinet test'}, world)]
    for x, y in ((-400, -300), (400, -300), (-400, 400), (400, 400)):
        ents.append(Entity('light', {'origin': origin(x, y, 900), 'light': '1200'}))
    ents += [Entity('script_multiplayer', {'scriptname': 'game_manager', 'origin': origin(0, 0, 200)}),
             Entity('info_player_intermission', {'origin': origin(0, 600, 200), 'angle': '270'})]
    # Stands against the north wall, facing south.
    ents += cabinets(0, 740, 0, 270)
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
        '{\n\tmap\t\t"%s"\n\tlongname\t"Cabinet test"\n\ttype\t\t"wolfmp wolfsw"\n}\n' % NAME)
    with zipfile.ZipFile(PK3, 'w', zipfile.ZIP_DEFLATED) as z:
        for name in (f'maps/{NAME}.bsp', f'maps/{NAME}.script', f'scripts/{NAME}.arena'):
            z.write(OUT/name, name)
    print(PK3)


FALL = 'setviewpos {x} 0 470 0 90 0 1\nwait 120\nviewpos\n'
# Fall, stand in the heal trigger (or well away from it) for six seconds, fall again.
TESTS = {
    'heal': FALL.format(x=0) + 'setviewpos 0 710 40 0 90 0 1\nwait 190\n' + FALL.format(x=0),
    'control': FALL.format(x=0) + 'setviewpos -500 0 40 0 90 0 1\nwait 190\n' + FALL.format(x=0),
}


def run(mode):
    home = OUT/'runs'/mode
    if home.exists():
        import shutil
        shutil.rmtree(home)
    home.mkdir(parents=True)
    ingame.write_cfgs(home, NAME, [])
    setup = SETUP.replace('god\n', '').replace('set timescale 2', 'set fixedtime 70\nset timescale 1')
    (home/'legacy/ingame/shots.cfg').write_text(setup + 'set g_debugDamage 1\nset cg_debugEvents 1\nset timescale 1\nset fixedtime 32\n'
                                                + TESTS[mode] + '\nquit\n')
    ingame.offscreen(NAME, ETL, home, PK3, '640x360', 300).check_returncode()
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
        hits = re.findall(r'client:\s*\d+\s+health:\s*(-?\d+)\s+damage:\s*(\d+)', log)
        errs = [l for l in log.splitlines() if re.search(r'ERROR|WARNING.*cabinet|couldn\'t', l, re.I)]
        print(f'== {mode}: hits (health before, damage) {hits}', errs[:5])
