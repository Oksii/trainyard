"""The two generators cut out of Trainyard into a small map of their own: the real brushes, entities and script, compiled in
well under a minute, so a change to them can be played without building the whole map.

    python3 tools/cutout.py build
    python3 tools/cutout.py look|satchel|dynamite|nades|quick|rider|icons|icons_axis|early|hint_car|hint_gen|hint_east|names|mg0|mg1|mg2|puddles|supplies|generator|class1      one or more, side by side

`class1` plays the gate with the engine's own class for "any explosive", to show why the map does not use it."""
import re
import shutil
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import build
import ingame
from check_trainyard import SETUP
from claude_map.mapfile import Box, Entity, FACE_NAMES, origin, write_map
from layouts import trainyard as stage
from claude_map import commandmap, logic
from trainyard_paint import defend_icon, icon_shader, panel_burnt
from trainyard_train import SCRIPT as SOUNDS

NAME = 'ty_cutout'
REAL = build.ROOT/'build/trainyard'
OUT = build.ROOT/'build'/NAME
PK3 = OUT/f'{NAME}.pk3'
ETL = Path.home()/'Games/ETLegacy-dev'
# Plan boxes: u, v, u, v and the heights.
ROOMS = ((362, 998, 394, 1031, -32, 520), (203, 966, 227, 991, -96, 520), (183, 1005, 190, 1018, -80, 70),
         (320, 1003, 358, 1104, -200, 420), (152, 1086, 262, 1206, -260, 960),
         (187, 1013, 211, 1029, 170, 440),
         (268, 1022, 298, 1048, 100, 460), (196, 1048, 238, 1067, 60, 460))
PARTS = {'east_build', 'east_control', 'east_hull', 'east_gate', 'east_wreck', 'generator_zone', 'generator', 'generator_hull',
         'generator_wreck', 'side_gate', 'plant', 'switchbox', 'charge', 'coupler', 'beacon_mark', 'beacon_mark_allies', 'car_mark', 'generator_mark', 'allies_south'}
TARGETS = {'beacon_mark', 'beacon_mark_allies', 'car_mark', 'generator_mark', 'east_push', 'underpass_mark', 'underpass_health', 'underpass_supply', 'generator_hum', 'carriage', 'generator', 'east_control'}
TARGETS |= {gun+end for gun in logic.GUNS for end in ('', '_model', '_smoke', '_charge', '_set')}
MANAGER = """game_manager
{
	spawn
	{
		wm_axis_respawntime 5
		wm_allied_respawntime 5
		wm_number_of_objectives 4
		wm_set_round_timelimit 30
		wm_setwinner 0
		globalaccum 2 set 0
		globalaccum 3 set 0
		globalaccum 4 set 0
		setstate car_mark invisible
		setstate beacon_mark_allies invisible
	}
	trigger second
	{
		trigger allies_south second
		wait 6000
		trigger allies_south third
	}
}
"""


def bounds(brush):
    if hasattr(brush, 'mins'):
        return brush.mins, brush.maxs
    points = [p for plane in getattr(brush, 'planes', ()) for p in plane[:3]]
    return ([f(p[i] for p in points) for i in range(3)] for f in (min, max)) if points else (None, None)


def meets(brush, lo, hi):
    a, b = bounds(brush)
    return a is not None and all(a[i] < hi[i] and b[i] > lo[i] for i in range(3))


def script():
    text = stage.script()
    at = re.search(r'^game_manager\n\{', text, re.M)
    depth, i = 1, at.end()
    while depth:
        depth += {'{': 1, '}': -1}.get(text[i], 0)
        i += 1
    return text[:at.start()]+MANAGER+text[i:]


def compile_room():
    yard = stage.Yard()
    entities = yard.build()
    world, kept = [], []
    for u, v, U, V, z, Z in ROOMS:
        (x, Y), (X, y) = stage.xy(u, v), stage.xy(U, V)
        lo, hi = (x, y, z), (X, Y, Z)
        world += [b for b in entities[0].brushes if meets(b, lo, hi)]
        for i in range(3):
            for side in (0, 1):
                a, b = [c-16 for c in lo], [c+16 for c in hi]
                a[i], b[i] = (lo[i]-16, lo[i]) if side == 0 else (hi[i], hi[i]+16)
                world.append(Box(tuple(a), tuple(b), dict.fromkeys(FACE_NAMES, 'ty_switch/night')))
        kept += [e for e in entities if e.classname == 'light' and all(p < c < q for p, c, q in zip(lo, map(float, e.keys['origin'].split()), hi))]
    kept += [e for e in entities[1:] if e.keys.get('scriptname') in PARTS or e.classname == 'path_corner' and '_gate_' in e.keys['targetname']]
    kept += [e for e in entities[1:] if e not in kept and {e.keys.get('target'), e.keys.get('targetname')} & TARGETS]
    for e in kept:              # a cell of its own for a sign that stands outside the rooms
        if e.classname in ('misc_commandmap_marker', 'team_WOLF_objective') and e.keys['targetname'] not in ('underpass_mark', 'generator_mark', 'car_mark'):
            c = list(map(float, e.keys['origin'].split()))
            for i in range(3):
                for side in (-1, 1):
                    a, b = [q-48 for q in c], [q+48 for q in c]
                    a[i], b[i] = sorted((c[i]+side*32, c[i]+side*48))
                    world.append(Box(tuple(a), tuple(b), dict.fromkeys(FACE_NAMES, 'common/caulk')))
    kept += [Entity('script_multiplayer', dict(scriptname='game_manager', origin=origin(1500, -60, 300))),
             Entity('info_player_intermission', dict(origin=origin(1500, -200, 300), angle='90'))]
    for team, kind, mark, y in (('allies', 'team_CTF_bluespawn', '2', -120), ('axis', 'team_CTF_redspawn', '1', -220)):
        kept += [Entity(kind, dict(origin=origin(1380+70*i, y, 230), angle='90', spawnflags='3', targetname=f'{team}_points')) for i in range(6)]
        kept.append(Entity('team_WOLF_objective', dict(origin=origin(1500, y, 230), description=team.title(), spawnflags=mark)))
    shutil.rmtree(OUT, ignore_errors=True)
    for folder in (OUT/'maps', OUT/'scripts'):
        folder.mkdir(parents=True)
    shutil.copytree(REAL/build.Q3MAP2_HOME, OUT/build.Q3MAP2_HOME)
    (OUT/build.Q3MAP2_HOME/'etmain/textures/ty_switch/panel_burnt.jpg').write_bytes(panel_burnt())
    path = OUT/'maps'/f'{NAME}.map'
    write_map(path, [Entity('worldspawn', dict(entities[0].keys), world), *kept])
    build.compile_map(build.find_q3map2(None), ETL, path)
    (OUT/'maps'/f'{NAME}.script').write_text(script())
    with zipfile.ZipFile(PK3, 'w', zipfile.ZIP_DEFLATED) as z, zipfile.ZipFile(REAL/'trainyard.pk3') as real:
        for name in real.namelist():
            if name.startswith('textures/') or name == 'scripts/trainyard.shader':
                z.writestr(name, real.read(name))
            elif name == 'levelshots/trainyard_cc.tga':
                z.writestr(f'levelshots/{NAME}_cc.tga', real.read(name))
        z.writestr('textures/ty_switch/panel_burnt.jpg', panel_burnt())
        icons = logic.DEFEND_ICONS.items()
        for what, icon in icons:
            z.writestr(icon+'.tga', defend_icon(what))
        z.writestr(f'scripts/{NAME}.shader', commandmap.shader(NAME)+''.join(icon_shader(icon) for _, icon in icons))
        z.writestr(f'scripts/{NAME}.arena', '{\n\tmap "%s"\n\tlongname "Cut-out"\n\ttype "wolfmp wolfsw"\n}\n' % NAME)
        z.writestr(f'sound/scripts/{NAME}.sounds', SOUNDS)
        for name in (f'maps/{NAME}.bsp', f'maps/{NAME}.script'):
            z.write(OUT/name, name)
    print(PK3)


def shot(name, at='1565 60 262 6 62'):
    return f'setviewpos {at} 0 1\nwait 12\nscreenshotJPEG {name}\n'


def chart(name):
    return f'+mapexpand\nwait 60\nscreenshotJPEG {name}\n-mapexpand\nwait 30\n'


# A player's eye 36 behind each gun, and one looking at it from the side.
GUN_EYES = {'house': ('-1235 -429 245', 15, '-1230 -350 260 20 -65'), 'room': ('-2856 -1032 242', 0, '-2860 -970 250 20 -57'),
            'building': ('-3374 -2952 84', 225, '-3330 -2990 100 20 170')}


def guns(repair):
    out = ''
    for name, (eye, yaw, side) in GUN_EYES.items():
        out += f'setviewpos {side} 0 1\nwait 30\nscreenshotJPEG {name}_1\nsetviewpos {eye} 5 {yaw} 0 1\nwait 30\n'
        if repair:
            out += 'weaponbank 5\nwait 40\n+attack\nwait 420\n-attack\nwait 60\n'
        out += f'+activate\nwait 5\n-activate\nwait 20\n+attack\nwait 25\nscreenshotJPEG {name}_2\n-attack\nwait 5\n+activate\nwait 5\n-activate\nwait 20\n'
    return out


def sweep(name, at, yaw, low, high, hold=34):
    return 'set cg_cursorHintsFade 1\n'+''.join(f'setviewpos {at} {p} {yaw} 0 1\nwait {hold}\nscreenshotJPEG {name}{p:02d}\n' for p in range(low, high, 5))


def team(side, cls):
    return f'team s\nwait 20\nteam {side} {cls} 0 0\nset fixedtime 200\nwait 60\nset fixedtime 32\ngod\n'


BUILD = 'setviewpos 1635 222 255 3 90 0 1\nwait 60\nweaponbank 5\nwait 40\n+attack\nwait 330\n-attack\n'
SATCHEL = '''setviewpos 1635 200 262 89 90 0 1
wait 40
weaponbank 6
wait 80
+attack
wait 30
-attack
wait 40
setviewpos 1500 -60 262 20 90 0 1
wait 60
+attack
wait 40
-attack
'''
DYNAMITE = '''setviewpos 1635 205 262 89 90 0 1
wait 40
weaponbank 6
wait 55
+attack
wait 24
-attack
wait 45
setviewpos 1651 184 262 70 90 0 1
wait 15
weaponbank 5
wait 45
+attack
wait 176
-attack
screenshotJPEG armed
setviewpos 1400 -220 262 0 60 0 1
set fixedtime 200
wait 398
set fixedtime 32
wait 20
screenshotJPEG blown
'''


def throw(i, at='1632 212', away='1500 -60 262'):
    return f'''setviewpos {at} 262 89 90 0 1
wait 20
give ammo
wait 5
weaponbank 4
wait 55
+attack
wait 10
-attack
wait 60
setviewpos {away} 0 90 0 1
wait 200
screenshotJPEG n{i}
'''


# Eyes at a player's height beside each, looking across it, and the user's own view.
PUDDLES = ['520 -2560 10 12 90', '300 -2350 -10 25 -50', '840 -260 -40 20 100', '700 150 -40 20 0', '380 -1880 -10 20 -60',
           '-4600 -2250 -95 20 -90', '-4000 -2900 -110 25 -140', '-3500 -3650 -110 25 130', '-3200 -4200 -110 25 100', '-2400 -4800 -110 25 -90', '-2300 -5000 -110 25 -60']

TESTS = {
    'look': (2, shot('broken')+shot('broken_near', '1635 160 262 4 90')+chart('allies_map')+BUILD.replace('wait 330', 'wait 178')+shot('rising')+'wait 70\n'
             + shot('built')+shot('built_near', '1635 160 262 4 90')+team('r', 4)+chart('axis_map')),
    'satchel': (2, BUILD+'wait 80\n'+team('r', 4)+SATCHEL+'wait 20\n'+shot('sinking')+'wait 80\n'+shot('gone')),
    'dynamite': (2, BUILD+'wait 80\n'+team('r', 2)+DYNAMITE),
    'nades': (2, BUILD+'wait 80\n'+team('r', 2)+''.join(throw(i) for i in range(1, 7))),
    # Shut, open and shut again without a pause: the last word has to count.
    'quick': (2, 'wait 260\n'+shot('end')),
    'rider': (2, 'setviewpos 1860 315 250 0 -90 0 1\nwait 30\nviewpos\nwait 120\nviewpos\n'+'wait 30\nviewpos\n'*8+'screenshotJPEG top\n'),
    'generator': (2, 'setviewpos -3100 1230 200 5 100 0 1\nwait 20\n'+chart('allies_map')),
    'icons': (2, chart('allies_1')+'wait 260\n'+chart('allies_2')+team('r', 2)+chart('axis_2')),
    'icons_axis': (2, team('r', 2)+chart('axis_1')+'wait 400\n'+chart('axis_2')),
    # The generator blown up in the first stage: do the Axis get their sign to repair it in the second?
    'early': (2, team('r', 2)+chart('axis_1')+'wait 400\n'+chart('axis_2')),
    # Which spots of an objective show what destroys it: the carriage's console, the generator, the East Gate's control.
    'hint_car': (2, sweep('c', '-3755 -30 295', 180, 0, 65)),
    'hint_gen': (2, sweep('g', '-3243 1215 215', 270, 0, 65, 7)+'setviewpos -3243 1215 215 45 270 0 1\nwait 4\n+activate\nwait 5\n-activate\nwait 40\nscreenshotJPEG used\n'),
    'hint_east': (2, BUILD+'wait 80\n'+team('r', 2)+sweep('e', '1635 205 262', 90, 0, 65)),
    'names': (2, 'listspawnpt\nwait 250\nlistspawnpt\nwait 700\nlistspawnpt\n'),
    'mg0': (2, guns(False)),
    'mg1': (2, guns(True)),
    'mg2': (2, guns(False)),
    'puddles': (2, 'set cg_draw2d 0\n'+''.join(shot(f'p{i}', at) for i, at in enumerate(PUDDLES))),
    'supplies': (2, 'setviewpos -4000 260 10 5 180 0 1\nwait 30\nscreenshotJPEG room\n'+chart('room_map')),
    'class1': (2, BUILD+'wait 80\n'+team('r', 2)+chart('axis_map')+DYNAMITE),
}
SECOND = "wait 200\n\t\tconstructible_class 2\n\t\twait %d\n\t\ttrigger game_manager second"
# What the test's own copy of the script has in place of the map's.
OWN = {
    'class1': ('constructible_class 2', 'constructible_class 1'),
    'icons': ("wait 200\n\t\tconstructible_class 2", SECOND % 14000),
    'icons_axis': ("wait 200\n\t\tconstructible_class 2", SECOND % 15500),
    'early': ("wait 200\n\t\tconstructible_class 2", (SECOND % 5000).replace('trigger game', 'kill generator\n\t\ttrigger generator blown\n\t\twait 10500\n\t\ttrigger game')),
    'names': ("wait 200\n\t\tconstructible_class 2", SECOND % 9000),
    'hint_car': ("wait 200\n\t\tconstructible_class 2", SECOND % 1000),
    'hint_gen': ("wait 200\n\t\tconstructible_class 2", SECOND % 1000),
    'quick': ("wait 200\n\t\tconstructible_class 2", "wait 200\n\t\tconstructible_class 2\n\t\twait 9000\n\t\tconstruct east_control\n\t\twait 600\n"
              "\t\tkill east_control\n\t\ttrigger east_control blown"),
    'rider': ("wait 200\n\t\tconstructible_class 2", "wait 200\n\t\tconstructible_class 2\n\t\twait 9000\n\t\tconstruct east_control"),
}


def play(mode):
    cls, actions = TESTS[mode]
    home = OUT/'runs'/mode
    shutil.rmtree(home, ignore_errors=True)
    home.mkdir(parents=True)
    ingame.write_cfgs(home, NAME, [])
    with (home/'legacy/ingame/settings.cfg').open('a') as f:
        f.write('set r_ext_multisample 0\nset r_picmip 1\n')
    if mode in OWN:
        old, new = OWN[mode]
        text = script()
        at = text.index('\neast_control\n')
        assert old in text[at:]
        (home/'legacy/mapscripts').mkdir()
        (home/f'legacy/mapscripts/{NAME}.script').write_text(text[:at]+text[at:].replace(old, new, 1))
    if mode in ('mg1', 'mg2'):
        (home/'legacy/mapscripts').mkdir()
        (home/f'legacy/mapscripts/{NAME}.script').write_text(re.sub(r'(globalaccum [234] set) 0', r'\1 '+mode[-1], script()))
    setup = SETUP.replace('team b 2 0 0', f'team b {cls} 0 0').replace('wait 120\nwait 260', 'wait 180')
    (home/'legacy/ingame/shots.cfg').write_text(setup.replace('set timescale 2', 'set fixedtime 70\nset timescale 1')
                                                + 'set timescale 1\nset fixedtime 32\n'+actions+'\nquit\n')
    ingame.offscreen(NAME, ETL, home, PK3, '960x540', 300).check_returncode()
    log = re.sub(r'\x1b\[[0-9;]*m', '', (home/'client.log').read_text(errors='replace'))
    (home/'plain.log').write_text(log)
    keep = r'(wm_teamvoiceannounce .*)|Wrote screenshots/(\w+)|(wm_announce(?:_icon)? .*)|(gotomarker east_gate.*)|(setposition .*)|(setstate east_wreck.*)|(Planted at.*)|(Repair: \d+)|(repairmg42 .*)|(\(-?\d+ -?\d+ -?\d+\) :)|(.*(?:ERROR|got caught|buried).*)'
    return [next(g for g in m.groups() if g) for m in re.finditer(keep, log)]


if __name__ == '__main__':
    modes = sys.argv[1:]
    if 'build' in modes:
        compile_room()
        modes.remove('build')
    with ThreadPoolExecutor(3) as pool:
        for mode, events in zip(modes, pool.map(play, modes)):
            print(f'== {mode}:', ' | '.join(events), flush=True)
