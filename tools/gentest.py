"""A one-room test map that proves the generator before it goes into
Trainyard: satchel or dynamite destroys it outright, and 600 points of Allied
explosive damage (grenades, airstrikes, artillery...) destroy it too.

The generator is a satchel-class func_constructible. Around it stands an
unseen solid hull: a resurrectable, explosive-only, Axis script_mover with 600
health that counts the damage and shows it as the Generator's health bar.
When the hull dies the script kills the generator; a repair revives the hull.

The hull blocks the line from an explosion to the generator's centre, which
the engine needs before it applies splash damage. So the generator carries a
small brush buried in the floor in front of it: that moves the centre of its
bounds out in front of the hull, where satchels and dynamite can see it. A satchel beside the generator,
behind its front face, cannot: it only counts toward the 600.

Grenades leave the hand a moment after the button is released, so the tests
wait a second before stepping away from a throw.

    python3 tools/gentest.py build
    python3 tools/gentest.py nades|axis|satchel|dynamite|cycle|side
    python3 tools/gentest.py all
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

NAME = 'ty_gentest'
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'build'/NAME
PK3 = OUT/f'{NAME}.pk3'
ETL = Path.home()/'Games/ETLegacy-dev'

WALL = 'miltary_wall/concrete_c02'
METAL = 'metal_misc/metal_m04dg'
PANEL = 'props/controlpanel_c02'
TRIGGER = 'common/trigger'
CAULK = 'common/caulk'
FACES = ('+x', '-x', '+y', '-y', '+z', '-z')


def box(x0, y0, z0, x1, y1, z1, texture=WALL):
    return Box((x0, y0, z0), (x1, y1, z1), {n: texture for n in FACES})


def entities():
    world = [box(-800, -800, -256, 800, 800, 0),             # floor, deep enough for the sunk gate
             box(-800, -800, 512, 800, 800, 544),            # ceiling
             box(-800, -800, -256, -768, 800, 512), box(768, -800, -256, 800, 800, 512),
             box(-800, -800, 0, 800, -704, 512), box(-800, 768, 0, 800, 800, 512),
             box(-50, -704, 0, 50, -640, 2, METAL)]          # generator plinth
    # The generator: 96 wide, 58 deep, 57 tall, its back to the south wall,
    # facing north into the room. Same proportions as Trainyard's.
    unit = [box(-48, -702, 2, 48, -652, 46, METAL),
            Box((-44, -652, 6), (44, -648, 42), {n: (PANEL if n == '+y' else METAL) for n in FACES}),
            box(-48, -656, 2, -44, -644, 52, METAL), box(44, -656, 2, 48, -644, 52, METAL),
            box(-48, -702, 52, 48, -644, 57, METAL),
            # Buried in the floor in front: only moves the centre of the
            # model's bounds out past the hull (to y -611, z 24).
            box(-48, -524, -12, 48, -520, -8, CAULK)]
    hull = [box(-49, -703, 2, 49, -643, 58, CAULK)]
    gate = [box(320, -40, 0, 336, 40, 150, METAL)]
    ents = [Entity('worldspawn', {'_ambient': '90', 'message': 'Generator test'}, world)]
    for x, y in ((-400, -300), (400, -300), (-400, 400), (400, 400), (0, -560)):
        ents.append(Entity('light', {'origin': origin(x, y, 440), 'light': '900'}))
    ents += [
        Entity('script_multiplayer', {'scriptname': 'game_manager', 'origin': origin(0, 0, 200)}),
        Entity('info_player_intermission', {'origin': origin(0, 600, 200), 'angle': '270'}),
        Entity('trigger_objective_info', {'scriptname': 'generator_zone', 'targetname': 'repair_zone',
               'target': 'generator', 'track': 'the Generator', 'shortname': 'Generator',
               'spawnflags': '1'}, [box(-80, -640, 0, 80, -520, 109, TRIGGER)]),
        Entity('func_constructible', {'scriptname': 'generator', 'targetname': 'generator',
               'spawnflags': '5'}, unit),
        # 2 solid, 4 explosive damage only, 8 resurrectable, 64 Axis.
        Entity('script_mover', {'scriptname': 'generator_hull', 'targetname': 'generator_hull',
               'spawnflags': '78', 'health': '600', 'description': 'Generator'}, hull),
        Entity('script_mover', {'scriptname': 'side_gate', 'targetname': 'side_gate', 'spawnflags': '2',
               'origin': origin(328, 0, 0)}, gate),
        Entity('path_corner', {'targetname': 'side_gate_down', 'origin': origin(328, 0, -160)}),
        Entity('path_corner', {'targetname': 'side_gate_up', 'origin': origin(328, 0, 0)}),
    ]
    for team, cls, flag, y in (('allies', 'team_CTF_bluespawn', '2', 600), ('axis', 'team_CTF_redspawn', '1', 300)):
        for i in range(6):
            ents.append(Entity(cls, {'origin': origin(-320 + 128*i, y, 40), 'angle': '270',
                                     'spawnflags': '3', 'targetname': f'{team}_points'}))
        ents.append(Entity('team_WOLF_objective', {'origin': origin(0, y, 40), 'description': team.title(),
                                                   'spawnflags': flag}))
    return ents


def script():
    return '\n\n'.join([
        _block('game_manager', [('spawn', ['wm_axis_respawntime 2', 'wm_allied_respawntime 2',
                                           'wm_number_of_objectives 1', 'wm_set_round_timelimit 30',
                                           'wm_setwinner 0'])]),
        _block('generator_zone', [('spawn', [])]),
        _block('side_gate', [('spawn', []),
                             ('trigger down', ['gotomarker side_gate_down 80 wait']),
                             ('trigger up', ['gotomarker side_gate_up 80 wait'])]),
        _block('generator', [
            ('spawn', ['wait 200', 'constructible_class 2']),
            ('death', ['trigger generator blown']),
            ('trigger blown', ['trigger side_gate down', 'trigger generator_hull down',
                               'wm_announce "Generator destroyed! The Side Gate is down!"']),
            ('built final', ['trigger side_gate up', 'trigger generator_hull up',
                             'wm_announce "Generator repaired! The Side Gate is up!"'])]),
        # A scripted kill raises no death event on the generator, hence the
        # blown trigger. The pain thresholds only log progress for the tests.
        _block('generator_hull', [
            ('spawn', ['accum 0 set 1']),
            *[(f'pain {h}', [f'wm_announce "hull below {h}"']) for h in (500, 400, 300, 200, 100)],
            ('death', ['accum 0 abort_if_not_equal 1', 'accum 0 set 0', 'kill generator',
                       'trigger generator blown']),
            ('trigger down', ['accum 0 set 0', 'setdamagable generator_hull 0']),
            ('trigger up', ['setdamagable generator_hull 1', 'accum 0 set 1', 'alertentity generator_hull'])]),
    ]) + '\n'


def build_map():
    for folder in (OUT/'maps', OUT/'scripts', OUT/build.Q3MAP2_HOME/'etmain'):
        folder.mkdir(parents=True, exist_ok=True)
    path = OUT/'maps'/f'{NAME}.map'
    write_map(path, entities())
    build.compile_map(build.find_q3map2(None), ETL, path)
    (OUT/'maps'/f'{NAME}.script').write_text(script())
    (OUT/'scripts'/f'{NAME}.arena').write_text(
        '{\n\tmap\t\t"%s"\n\tlongname\t"Generator test"\n\ttype\t\t"wolfmp wolfsw"\n}\n' % NAME)
    with zipfile.ZipFile(PK3, 'w', zipfile.ZIP_DEFLATED) as z:
        for name in (f'maps/{NAME}.bsp', f'maps/{NAME}.script', f'scripts/{NAME}.arena'):
            z.write(OUT/name, name)
    print(PK3)


def throw(x, y, label, z=200, away=(0, 500, 60)):
    """Drop a grenade straight down onto (x, y), then step well clear."""
    return f'''setviewpos {x} {y} {z} 89 90 0 1
wait 20
weaponbank 4
wait 55
+attack
wait 10
-attack
wait 60
setviewpos {away[0]} {away[1]} {away[2]} 0 -90 0 1
wait 280
screenshotJPEG {label}
'''


def satchel(x, y, label):
    return f'''setviewpos {x} {y} 60 89 90 0 1
wait 40
weaponbank 6
wait 80
+attack
wait 30
-attack
wait 40
setviewpos 0 -100 60 10 -90 0 1
wait 60
+attack
wait 40
-attack
wait 160
screenshotJPEG {label}
'''


def dynamite(x, y, label):
    return f'''setviewpos {x} {y} 60 89 90 0 1
wait 40
weaponbank 6
wait 55
+attack
wait 24
-attack
wait 45
setviewpos {x+16} {y-21} 60 70 90 0 1
wait 15
weaponbank 5
wait 45
+attack
wait 176
-attack
setviewpos 0 500 60 0 -90 0 1
set fixedtime 200
wait 398
set fixedtime 32
wait 20
screenshotJPEG {label}
'''


REPAIR = '''team s
wait 20
team r 2 0 0
set fixedtime 200
wait 120
set fixedtime 32
setviewpos 0 -560 60 20 -90 0 1
wait 70
weaponbank 5
wait 55
+attack
wait 1740
-attack
screenshotJPEG rebuilt
team s
wait 20
team b 2 0 0
set fixedtime 200
wait 120
set fixedtime 32
'''

LOOK = '''setviewpos 0 -420 60 10 -90 0 1
wait 30
screenshotJPEG bar
'''

TESTS = {
    # Allied grenades: the first two leave it standing, the hull dies by the fourth.
    'nades': ('team b 2 0 0', throw(0, -600, 'n1') + LOOK + ''.join(throw(0, -600, f'n{i}') for i in (2, 3, 4))),
    # Axis grenades do nothing to their own generator.
    'axis': ('team r 2 0 0', ''.join(throw(0, -600, f'n{i}') for i in (1, 2, 3, 4))),
    # One satchel in front destroys it; one grenade first does not.
    'satchel': ('team b 4 0 0', throw(0, -600, 'n1') + satchel(0, -580, 'blown')),
    # Dynamite in the zone is announced and destroys it.
    'dynamite': ('team b 2 0 0', dynamite(0, -590, 'blown')),
    # Grenades destroy it, an engineer repairs it, grenades destroy it again.
    'cycle': ('team b 2 0 0', ''.join(throw(0, -600, f'a{i}') for i in (1, 2, 3, 4)) + REPAIR
              + ''.join(throw(0, -600, f'b{i}') for i in (1, 2, 3, 4))),
    # A satchel beside the generator, behind its front: only the hull sees it ('hull below 500', generator stands).
    # Not asserted.
    'side': ('team b 4 0 0', satchel(-80, -672, 'blown')),
}


def run(mode):
    team, actions = TESTS[mode]
    home = OUT/'runs'/mode
    if home.exists():
        import shutil
        shutil.rmtree(home)
    home.mkdir(parents=True)
    ingame.write_cfgs(home, NAME, [])
    with (home/'legacy/ingame/settings.cfg').open('a') as f:
        f.write('set r_ext_multisample 0\nset r_picmip 1\n')
    setup = SETUP.replace('team b 2 0 0', team).replace('wait 120\nwait 260', 'wait 180') \
                 .replace('set timescale 2', 'set fixedtime 70\nset timescale 1')
    (home/'legacy/ingame/shots.cfg').write_text(setup + 'set g_debugDamage 1\nset timescale 1\nset fixedtime 32\n' + actions + '\nquit\n')
    ingame.offscreen(NAME, ETL, home, PK3, '640x360', 600).check_returncode()
    log = re.sub(r'\x1b\[[0-9;]*m', '', (home/'client.log').read_text(errors='replace'))
    (home/'plain.log').write_text(log)
    return log


def events(log):
    """The announcements and shots in order, as one line each."""
    out = []
    for line in log.splitlines():
        m = re.search(r'Wrote screenshots/(\w+)\.jpg', line)
        if m:
            out.append('[' + m.group(1) + ']')
        elif re.search(r'GScript Action: wm_announce|Planted at|ERROR', line):
            out.append(re.sub(r'.*(wm_announce |ERROR)', r'\1', line).replace('wm_announce ', '').strip())
    return out


def verify(mode, ev):
    destroyed = [i for i, e in enumerate(ev) if 'Generator destroyed' in e]
    shot = {e.strip('[]'): i for i, e in enumerate(ev) if e.startswith('[')}
    if mode == 'nades':
        assert destroyed and shot['n2'] < destroyed[0] < shot['n4'] and len(destroyed) == 1, ev
        assert any('hull below 500' in e for e in ev[:shot['n1']]) or any('hull below' in e for e in ev[:shot['n2']]), ev
    if mode == 'axis':
        assert not destroyed and not any('hull' in e for e in ev), ev
    if mode == 'satchel':
        assert len(destroyed) == 1 and shot['n1'] < destroyed[0] < shot['blown'], ev
    if mode == 'dynamite':
        assert any('Planted at the Generator' in e for e in ev) and len(destroyed) == 1, ev
    if mode == 'cycle':
        rebuilt = [i for i, e in enumerate(ev) if 'Generator repaired' in e]
        assert len(destroyed) == 2 and len(rebuilt) == 1, ev
        assert destroyed[0] < shot['a4'] < rebuilt[0] < shot['rebuilt'] < destroyed[1] < shot['b4'], ev


if __name__ == '__main__':
    args = sys.argv[1:]
    if args == ['build']:
        build_map()
        sys.exit()
    modes = list(TESTS) if args == ['all'] else args
    failed = []
    for mode in modes:
        ev = events(run(mode))
        print(f'== {mode}:', ' | '.join(ev))
        try:
            verify(mode, ev)
            print(f'ok   {mode}')
        except AssertionError:
            print(f'FAIL {mode}')
            failed.append(mode)
    sys.exit(1 if failed else 0)
