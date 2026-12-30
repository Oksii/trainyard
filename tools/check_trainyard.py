"""Run one objective check against the packaged map in its own game home.

    python3 tools/check_trainyard.py reach

Modes: reach, padlights, catwalk, stairrails, padedge, padstand, padcrouch, padprone, gate, side, slide, round, defuse, spawns, early, axis, timeout,
repeat, beaconfirst, carfirst, forced, satchel, nades, east, eastsatchel, boxes, icon, south,
nades400, east400, nolast, tracks, flat, climb, post, postaxis, postearly, postlost, starts1 to starts3, kept, keptnolast, crash1 to crash3, hunk. Up to three game checks can run side by side; repeat
starts a server on a fixed port, so run it alone.
"""
from math import cos, hypot, radians, sin
from pathlib import Path
import re
import shutil
import sys
import ingame

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from layouts.trainyard import ALLIED_NAMES, ALLIED_STARTS, stage

name = stage.name
root = ROOT/'build'/name
package = root/(name+'.pk3')
etl = Path.home()/'Games/ETLegacy-dev'

SETUP = """set ingame_go ""
set cg_draw2d 1
set g_scriptDebug 1
set g_warmup 1
set com_maxfps 60
set timescale 2
set g_doWarmup 0
wait 120
team b 2 0 0
wait 120
wait 260
map_restart 0
wait 160
god
"""

# Use the same engineer, pliers and positions in one round.
GATE = """set timescale 2
set fixedtime 32
setviewpos 2085 246 255 3 0 0 1
wait 50
+forward
+moveup
wait 18
viewpos
-moveup
wait 72
-forward
wait 40
viewpos
screenshotJPEG drums
wait 45
setviewpos 2085 237 255 3 142 0 1
wait 45
setviewpos 2085 237 255 3 142 0 1
wait 60
viewpos
weaponbank 5
wait 60
+attack
wait 180
screenshotJPEG opposite
-attack
wait 25
setviewpos 1592 222 255 3 50 0 1
wait 60
viewpos
weaponbank 5
wait 40
+attack
wait 510
screenshotJPEG generator
-attack
wait 35
viewpos
setviewpos 1850 50 266 0 90 0 1
wait 25
screenshotJPEG barrier
quit
"""


def check_gate(log):
    """The East Gate builds from its generator, not from the opposite post.
    Players can climb the drums and the crate beside them (note
    4) and no higher: the crate's top is the highest landing."""
    log = re.sub(r'\x1b\[[0-9;]*m', '', log)
    first, shot, second = log.partition('Wrote screenshots/opposite.jpg')
    start = '(east_control) GScript Event: buildstart final'
    jump = re.findall(r'\((-?\d+) (-?\d+) (-?\d+)\) :', first.partition('Wrote screenshots/drums.jpg')[0])
    # Eye heights: drum tops 232+64, the crate's top 252+64.
    if len(jump) != 2 or int(jump[1][2]) not in (296, 316) or int(jump[1][0]) < 2120:
        raise SystemExit(f'Expected the jump to land on the drums or the crate, and no higher. Saw {jump}')
    print('East Gate barrel jump', jump)
    if not shot or '(2085 237 242)' not in first or start in first:
        raise SystemExit('Expected the opposite gate post to reject construction')
    approach, command, built = second.partition(start)
    if not command or '(1592 222 242)' not in approach or 'East gate built!' not in built:
        raise SystemExit('Could not build East Gate from the generator')
    print('East Gate rejected the opposite post and built from the generator')


def plant(x,y,label,z=252):
    return f"""set timescale 1
set fixedtime 32
setviewpos {x} {y} {z} 89 90 0 1
wait 40
viewpos
weaponbank 6
wait 55
+attack
wait 24
-attack
wait 45
setviewpos {x+16} {y-21} {z} 70 90 0 1
wait 15
weaponbank 5
wait 45
+attack
wait 176
-attack
viewpos
screenshotJPEG {label}
set fixedtime 200
wait 398
set fixedtime 32
wait 20
"""

SWITCH = plant(435,220,'switch')
# The runaway train plays for 13 s after the carriage's blast and the round ends 1.5 s later.
CRASH = 'set fixedtime 200\nwait 120\nset fixedtime 32\nwait 20\n'
# The East Gate built by an Allied engineer, who then joins the Axis as `cls`.
def east(cls):
    return f'''set timescale 1
set fixedtime 32
setviewpos 1592 222 255 3 50 0 1
wait 60
weaponbank 5
wait 40
+attack
wait 510
-attack
screenshotJPEG built
team s
wait 20
team r {cls} 0 0
set fixedtime 200
wait 300
set fixedtime 32
god
'''
CAR = plant(-3633,-40,'carriage',297)


def start_number(description):
    """The number of a start for `setspawnpt`: the markers count in the map's order."""
    from zipfile import ZipFile
    from claude_map import bsp
    with ZipFile(package) as pk3:
        entities = bsp.Bsp(pk3.read(f'maps/{name}.bsp'), name).entities
    marks = [e.get('description') for e in entities if e.get('classname') == 'team_WOLF_objective']
    return marks.index(description)+1


# What the modes starts1, starts2 and starts3 type at their stage, for the Axis and for the Allies: the number
# of the start, of the place in it, and whose places it must give. 0 is what most players leave it at.
PICKS = [
    ([(0,3,'axis_points'),(1,11,'axis_next'),(2,26,'axis_last'),(5,32,'axis_points')],[(0,17,'allies_points'),(3,32,'allies_points'),(4,12,'allies_points')]),
    ([(0,32,'axis_next'),(1,5,'axis_next'),(2,19,'axis_last')],[(0,28,'allies_next'),(4,10,'allies_next'),(3,32,'allies_next')]),
    ([(0,1,'axis_last'),(1,17,'axis_last'),(2,32,'axis_last')],[(0,16,'allies_last'),(3,32,'allies_last'),(4,2,'allies_last'),(1,24,'allies_last')])]
NAMES = {'axis_points':'Gas Works','axis_next':'Freight','axis_last':'Warehouse',
         **dict(zip(('allies_points','allies_next','allies_last'),ALLIED_NAMES))}


def places():
    from zipfile import ZipFile
    from claude_map import bsp
    with ZipFile(package) as pk3:
        entities = bsp.Bsp(pk3.read(f'maps/{name}.bsp'), name).entities
    return {(e['targetname'],int(e['id'])): tuple(map(float,e['origin'].split()[:2])) for e in entities
            if e.get('classname') in ('team_CTF_redspawn','team_CTF_bluespawn')}


def at_start(eye,targetname):
    # The player stands on one of the map's own places for that start.
    return min(hypot(eye[0]-a,eye[1]-b) for k,(a,b) in places().items() if k[0]==targetname) < 45


MAP = """+mapexpand
wait 60
screenshotJPEG command
-mapexpand
wait 30
"""
# An Allied engineer on the south-east side of the radio set builds it and wins.
BEACON = '''setviewpos -4406 -4174 37 10 135 0 1
wait 60
weaponbank 5
wait 40
screenshotJPEG pad
+attack
wait 1500
-attack
screenshotJPEG beacon
wait 60
'''
# The map script's options, switched as a server would: by a copy of the script
# in mapscripts/ with one line commented in or out.
HULL = '// Damage it takes to destroy the {0} Gate\'s generator.'
LINES = {'nades400': (HULL.format('Side'),'health'), 'east400': (HULL.format('East'),'health'),
         'nolast': ('globalaccum 1 set 1\t','// globalaccum 1 set 1\t'),
         'forced': ('// globalaccum 6 set 1\t','globalaccum 6 set 1\t'),
         'keptnolast': ('globalaccum 1 set 1\t','// globalaccum 1 set 1\t'),
         'carfirst': ('globalaccum 1 set 1\t','// globalaccum 1 set 1\t'),
         'flat': ('// setstate track_solid invisible','setstate track_solid invisible')}


def option(mode,home):
    from zipfile import ZipFile
    with ZipFile(package) as pk3:
        script = pk3.read(f'maps/{name}.script').decode()
    old,new = LINES[mode]
    assert script.count(old) == 1
    if new=='health':
        # Both numbers of that generator's setting, 1000 in the release.
        at = script.index(old)
        head,part = script[:at],script[at:]
        end = part.index('}')
        assert part[:end].count(' 1000\n') == 2
        old = script
        new = head+part[:end].replace(' 1000\n',' 400\n')+part[end:]
    (home/'legacy/mapscripts').mkdir()
    (home/f'legacy/mapscripts/{name}.script').write_text(script.replace(old,new))


# Most players have the engine's default hunk of 128 MB, which a local game shares between server and client. The
# Vulkan renderer needs 15 to 25 MB more than OpenGL, which runs here, so the map must load in 96 with every setting
# that costs memory at its most.
HUNK = {'com_hunkMegs':'96','sv_maxclients':'64','r_subdivisions':'1','r_lodCurveError':'10000','r_picmip':'0','r_lodbias':'-2'}


def run(mode,actions):
    home = root/mode
    if home.exists():
        shutil.rmtree(home)            # the last run's, of the same mode
    home.mkdir(exist_ok=True,parents=True)
    ingame.write_cfgs(home,name,[])
    with (home/'legacy/ingame/settings.cfg').open('a') as f:
        f.write('set r_ext_multisample 0\nset r_picmip 1\n')
    if mode in LINES:
        option(mode,home)
    setup = SETUP.replace("wait 120\nwait 260","wait 180").replace("set timescale 2","set fixedtime 70\nset timescale 1")
    if mode=='axis':
        setup = setup.replace('team b','team r')
    if mode=='satchel':
        setup = setup.replace('team b 2 0 0','team b 4 0 0')
    if mode!='gate':
        setup += 'viewpos\n'
    (home/'legacy/ingame/shots.cfg').write_text(setup+actions+'\nquit\n')
    if mode=='hunk':
        plain = ingame.game_command
        ingame.game_command = lambda *a: [*plain(*a),*(w for k,v in HUNK.items() for w in ('+set',k,v))]
    ingame.offscreen(name,etl,home,package,'640x360',450).check_returncode()
    log = re.sub(r'\x1b\[[0-9;]*m','',(home/'client.log').read_text(errors='replace'))
    (home/'plain.log').write_text(log)
    verify(mode,log)
    return log


def pad_positions(mode):
    # The outer edge at 30-degree intervals, including where the props meet it.
    if mode=='padprone':
        # Lie parallel to the rim so the drum does not force the player upright.
        return [(-4470,-4110,0,True), (-4544,-4179,-45,True),
                (-4510,-4236,45,True), (-4375,-4110,90,False)]
    ring = [(round(-4470+97*cos(radians(a))),round(-4110+97*sin(radians(a))),a+180,True)
            for a in range(0,360,30)]
    return [(-4641,-4200,21,False), (-4581,-4207,45,False),
            (-4544,-4179,-45,True), (-4510,-4236,45,True), *ring]


def pad_walk(mode):
    # The server sends a skill event per successful tick, even when work has
    # already begun. Use short bursts so the beacon never finishes in this test.
    actions = ['set developer 1', 'set cl_showServerCommands 1', 'set g_debugSkills 1',
               'set cg_bobup 0', 'set fixedtime 40', 'weaponbank 5', 'wait 50']
    prone = ['+prone', 'wait 6', '-prone', 'wait 55']
    for x,y,yaw,allowed in pad_positions(mode):
        # Drop onto each prop, but start at ground level beside the drum.
        z = 110 if allowed else 39
        actions += [f'setviewpos {x} {y} {z} 5 {yaw} 0 1', 'wait 42']
        if mode=='padprone':
            actions += prone
        if mode=='padcrouch':
            actions += ['+movedown','wait 25']
        actions += ['viewpos','wait 6','+attack','wait 12','-attack','wait 24']
        if mode=='padprone':
            actions += prone
        if mode=='padcrouch':
            actions += ['-movedown','wait 15']
    return '\n'.join(actions)+'\n'


def verify(mode,log):
    # Our own fireteam locations, not those ET:Legacy ships for an older map of this name.
    names = [l for l in (ROOT/'layouts'/f'{name}_loc.dat').read_text().splitlines() if l and not l.startswith('//')]
    loaded = {int(n) for n in re.findall(r'(\d+) locations loaded',log)}
    assert loaded == {len(names)}, f'{loaded} locations loaded, not {len(names)}'
    eyes = [tuple(map(int,m)) for m in re.findall(r'\((-?\d+) (-?\d+) (-?\d+)\) :',log)]
    if mode in ('padstand','padcrouch','padprone'):
        positions = pad_positions(mode)
        spans = re.split(r'\(-?\d+ -?\d+ -?\d+\) : ',log)[2:]
        assert len(spans) == len(positions) == len(eyes)-1, eyes
        for (x,y,_,expected), eye, span in zip(positions, eyes[1:], spans):
            assert hypot(eye[0]-x,eye[1]-y) < 5, eye
            assert ('reason: constructing.' in span) == expected, (eye,expected)
        if mode=='padprone':
            for (_,_,z), target in zip(eyes[1:], (31,25,25,-11)):
                assert abs(z-target) <= 2, eyes
        else:
            # Confirm the stance both behind the props and on their lids.
            ground = 37 if mode=='padstand' else 13
            for (_,_,z), height in zip(eyes[1:5], (0,0,36,36)):
                assert abs(z-ground-height) <= 2, eyes
        print(mode,len(positions),'positions verified')
    if mode=='padlights':
        # Cross all four former posts and end on the pad, clear of the feet.
        assert len(eyes) == 5, eyes
        ends = [(-4081,-4221), (-4393,-4470), (-4815,-4018), (-4555,-3755)]
        for (x,y,z), (px,py) in zip(eyes[1:], ends):
            assert hypot(x-px,y-py) < 12 and abs(z-37) <= 3, eyes
    if mode=='stairrails':
        east, south, north, across = eyes[-4:]
        assert east[1] < -680 and south[1] < -730 and north[1] > -620 and across[0] < -4050, eyes
        assert all(208 <= z <= 224 for x,y,z in eyes[-4:]), eyes
    if mode=='catwalk':
        # The player must get from the west door to the stair and back,
        # pressing into the rail throughout both runs.
        east, west = eyes[-2:]
        assert east[0] > -3320 and west[0] < -4090, eyes
        assert all(abs(y+472) <= 2 and z == 408 for _,y,z in (east, west)), eyes
    if mode in ('beaconfirst','round','early','forced','padedge'):
        assert log.index('(beacon) GScript Action: constructible_class 3') < log.index(
            '(beacon) GScript Action: constructible_chargebarreq 1.5')
    if mode=='padedge':
        # Start work only after leaving the crates for the top of the drum.
        assert len(eyes) >= 3 and eyes[-2][0] < -4590 and eyes[-1][2] >= 78, eyes
        start = log.index('(beacon) GScript Event: buildstart final')
        assert start > log.rindex(') : '), eyes
    if mode=='gate':
        check_gate(log)
        assert 260 < eyes[-1][1] < 300
    if mode=='hunk':
        used = re.findall(r'\(\s*([\d.]+) MB\) (total hunk|total hunk in use)\n',log)
        assert [k for _,k in used] == ['total hunk','total hunk in use'] and float(used[0][0]) == 96, used
        assert 'Hunk_Alloc' not in log
        print('Loads in 96 MB,',used[1][0],'MB in use')
    if mode=='slide':
        frames = [log.index(f'screenshots/{name}.jpg') for name in ('closed','sliding','open')]
        assert frames[0] < log.index('gotomarker wash_entry_open') < frames[1]
        assert frames[1] < log.index('setstate wash_entry invisible') < frames[2]
    if mode=='satchel':
        # A grenade at the generator does nothing; a satchel some 210 units
        # from it, past where a 100 HP generator only takes splash, destroys it.
        mark = log.index('screenshots/grenade.jpg')
        assert 'Generator destroyed!' not in log[:mark]
        assert 'Generator destroyed!' in log[mark:]
        assert 'gotomarker side_gate_down' not in log[:mark]
        assert 'gotomarker side_gate_down' in log[mark:]
    if mode in ('east','eastsatchel'):
        # Axis explosives at its generator destroy the East Gate: five grenades, 1000 points, or one satchel at once.
        built, gone = log.index('East gate built!'), 'wm_announce "East gate destroyed!'
        assert log.count(gone) == 1
        early, late = ('n4','n6') if mode=='east' else ('thrown','satchel')
        assert built < log.index(f'screenshots/{early}.jpg') < log.index(gone) < log.index(f'screenshots/{late}.jpg')
    if mode=='icon':
        # No marker of the switch is left once it is gone: the entity list names its trigger and its indicator before
        # the blast, neither after.
        before, after = log.split('Switch destroyed!')[0], log.split('screenshots/after.jpg')[1]
        assert 'explosive_indicator' in before and 'switch_zone' in before
        assert 'switch_zone' not in after and after.count('explosive_indicator') < before.count('explosive_indicator')
    if mode=='boxes':
        # Eye 64 over the feet: the small crate, the big one and the drum.
        assert [z for x,y,z in eyes[-3:]] == [176+64, 191+64, 198+64], eyes
    if mode=='nades400':
        # The setting in the map script: with 400 instead of 1000 the second grenade does it.
        marks = [log.index(f'screenshots/n{i}.jpg') for i in (1,2)]
        assert marks[0] < log.index('Generator destroyed!') < marks[1]+1
    if mode=='east400':
        marks = [log.index(f'screenshots/n{i}.jpg') for i in (1,2)]
        assert log.index('East gate built!') < marks[0] < log.index('wm_announce "East gate destroyed!') < marks[1]+1
    if mode=='nades':
        # Allied grenades wear the generator down: 1000 health, some 207 a grenade, so four leave it standing and the
        # fifth destroys it and drops the Side Gate.
        marks = [log.index(f'screenshots/n{i}.jpg') for i in (1,2,3,4,5,6)]
        assert 'Generator destroyed!' not in log[:marks[3]]
        assert 'Generator destroyed!' in log[marks[3]:marks[5]]
        assert log.count('wm_announce "Generator destroyed!') == 1
        assert 'gotomarker side_gate_down' in log[marks[3]:]
    if mode=='side':
        # Dynamite at the generator drops the Side Gate; the repair raises it.
        assert 'Planted at the Generator.' in log and 'Generator destroyed!' in log
        assert 'Generator repaired!' in log and eyes[5][0]<-3000 and eyes[-1][0]>-2910
    if mode=='axis':
        assert len(eyes)==2 and all(2070<y<2310 for x,y,z in eyes)
    if mode=='spawns':
        assert eyes[0][1] < -3250 and -5700 < eyes[4][0] < -5300 and eyes[4][1] < -500
        assert at_start(eyes[6],'allies_next') and eyes[7][1] < -3250, eyes
        assert 2070 < eyes[-1][1] < 2310
        # The restart puts both teams back at their first starts.
        again = log.rsplit('Setting Allied autospawn to Rail Bridge',1)[1]
        assert 'Setting Allied autospawn to South Basin' in again and 'Setting Axis autospawn to Gas Works' in again
    if mode=='timeout':
        assert 'Timelimit hit.' in log and 'wm_setwinner 1' not in log
    if mode=='defuse':
        assert log.count('Planted at the Blocker Carriage.') == 2
        assert log.index('screenshots/defused.jpg') < log.index('wm_announce "Carriage destroyed!')
    if mode in ('early','round','forced'):
        events = ['Planted at the Track Switch.', 'Switch destroyed!',
                  'Planted at the Blocker Carriage.', 'trigger runaway start', 'trigger game_manager landed',
                  'The way to the canal is open!', 'Radio beacon built!', 'GScript Action: wm_setwinner 1',
                  'GScript Action: wm_endround']
        if mode=='early':
            events = events[2:]
            assert 'Switch destroyed!' not in log and 'setautospawn Freight 0' in log and f'to {ALLIED_NAMES[2]}' in log
        offsets = [log.index(event) for event in events]
        assert offsets == sorted(offsets)
        assert log.count('GScript Action: wm_setwinner 1') == 1
        # The beacon takes one charge and a half: not done when the first is gone. Class 3 needs more plier ticks. A
        # solo engineer must also wait for charge.
        begun, done = (int(re.search(rf'(\d+) : \(beacon\) GScript Event: {e} final',log)[1]) for e in ('buildstart','built'))
        print('beacon built in',done-begun,'ms')
        assert 10000 < done-begun < 25000
        # One clock for the whole map: no stage changes it.
        assert set(re.findall(r'wm_set_round_timelimit (\d+)',log)) == {'12'}
    if mode.startswith('crash'):
        blown,landed = (log.index(e) for e in ('trigger runaway start','trigger game_manager landed'))
        assert blown < log.index('alertentity allies_last',blown) < landed
        seen = [(m.start(),tuple(map(int,m.groups()))) for m in re.finditer(r'\((-?\d+) (-?\d+) (-?\d+)\) :',log)]
        on = [at for at,(x,y,z) in seen if -7336 < x < -6840 and -2658 < y < -2376]
        print(mode,'on the new start:',sum(at<blown for at in on),'before the blast,',sum(blown<at<landed for at in on),
              'while the train runs,',sum(at>landed for at in on),'after')
        assert on and on[-1] == seen[-1][0]
        if mode=='crash1':
            assert on[0] < landed and 'crush' not in log[blown:].lower() and all(at in on for at,_ in seen if at>on[0])
    if mode=='south':
        # The clip across the rails has gone with the train; the Axis respawn at the back of their warehouse.
        assert eyes[-3][1] < -1330, eyes
        assert at_start(eyes[-2],'axis_last'), eyes
        # And the Allies west of the wreck.
        assert at_start(eyes[-1],'allies_last'), eyes
    if mode in ('beaconfirst','carfirst'):
        # The last stage's objective wins the round in the first; with that stage off, the carriage does.
        events = ['Radio beacon built!' if mode=='beaconfirst' else 'Carriage destroyed!','GScript Action: wm_setwinner 1','GScript Action: wm_endround']
        offsets = [log.index(event) for event in events]
        assert offsets == sorted(offsets) and 'Switch destroyed!' not in log and 'trigger runaway start' not in log
    if mode=='postaxis':
        assert 'Axis Command Post constructed' in log
    if mode=='postearly':
        # An Allied one gives them its start at once, and still does after the switch.
        assert 'Allied Command Post constructed' in log
        assert at_start(eyes[-1],'allies_forward'), eyes
        assert [e for e in eyes if at_start(e,'allies_forward')] != eyes[-1:], eyes
        assert re.findall(r'Setting Allied autospawn to (.*)',log)[-1] == 'Command Post'
    if mode=='postlost':
        # Blown up in the first stage, it leaves the Allies that stage's start.
        assert 'Axis team has destroyed the Allied Command Post!' in log
        after = log[log.index('(allied_compost_built) GScript Action: globalaccum 5 set 0'):]
        assert f'Setting Allied autospawn to {ALLIED_NAMES[0]}' in after
    if mode=='post':
        # Built by an Allied engineer; who then dies comes back in the passage before it, without choosing it.
        assert start_number('Command Post') == 4
        assert 'Allied Command Post constructed' in log
        assert at_start(eyes[-2],'allies_forward'), eyes
        # 3 is the stage's own start, for who would rather not come from the post.
        assert min(hypot(eyes[-1][0]-a,eyes[-1][1]-b) for k,(a,b) in places().items() if k[0]=='allies_last') < 45, eyes
    if mode.startswith('starts'):
        # A place on a slope can let its player slide a little: the nearest place counts.
        spots, wrong, count = places(), [], 0
        for n in [int(mode[-1])-1]:
            for team,picks in zip(('axis','allies'),PICKS[n]):
                for major,minor,want in picks:
                    tag = f'PICK{n+1}{team}{major}'
                    got = tuple(map(int,re.search(tag+r'\D[\s\S]*?\((-?\d+) (-?\d+) -?\d+\) :',log).groups()))
                    near = min((hypot(got[0]-x,got[1]-y),k) for k,(x,y) in spots.items() if k[0].startswith(team))
                    # The start the game says it is, which the fireteam list shows too.
                    said = re.findall(r"Spawning at '([^']*)'",log[:log.index(f'"{tag}"')])[-1]
                    print(f'stage {n+1} {team} setspawnpt {major} {minor}: {near[1]}, {near[0]:.0f} off, called {said}')
                    count += 1
                    if near[1] != (want,minor) or near[0] > 45 or said != NAMES[want]:
                        wrong.append((tag,want,minor,near,said))
        assert not wrong, wrong
        print(count,'picks right')
        # The flag on the command map stands where the client was last told.
        flag = tuple(map(int,re.findall(r'\d+: \\s\\'+ALLIED_NAMES[int(mode[-1])-1]+r'\\x\\(-?\d+)\\y\\(-?\d+)',log)[-1]))
        print('the Allied flag at',flag)
        assert flag == ALLIED_STARTS[int(mode[-1])-1][:2], flag
    if mode in ('kept','keptnolast'):
        # A start picked in warmup holds as the round begins: a restart puts everyone down at once.
        got = [min((hypot(x-a,y-b),k[0]) for k,(a,b) in places().items() if k[0].startswith('axis')) for x,y,_ in eyes[1:]]
        print('picked 1, 1 restarted, 2, 2 restarted, 0 restarted:',got)
        # Without the last stage there is no Warehouse: 2 gives whichever of the other two is nearer.
        last = 'axis_last' if mode=='kept' else got[2][1]
        assert mode=='kept' or last in ('axis_points','axis_next'), got
        assert [k for _,k in got] == ['axis_next','axis_next',last,last,'axis_points'] and max(got)[0] < 45, got
    if mode=='nolast':
        assert log.rsplit('GScript Action: wm_setwinner 0',1)[1].count('GScript Action: alertentity axis_last') == 0
        assert 'trigger runaway start' not in log and 'trigger game_manager landed' not in log
        ends = [log.index(e) for e in ('Carriage destroyed!','GScript Action: wm_setwinner 1','GScript Action: wm_endround')]
        assert ends == sorted(ends)
        # Without the last stage nobody builds a command post, and the Axis cannot start at the back.
        assert log.index('Wrote screenshots/post.jpg') < log.index('Wrote screenshots/switch.jpg')
        assert 'compost_built_model underconstruction' not in log and 'Command Post constructed' not in log
        said, x, y = re.search(r"Spawning at '([^']*)', near the selected 'Warehouse'[\s\S]*?\((-?\d+) (-?\d+) -?\d+\) :",log).groups()
        x,y = int(x),int(y)
        near = min((hypot(x-a,y-b),k[0]) for k,(a,b) in places().items() if k[0].startswith('axis'))
        print('Axis setspawnpt 2 without the last stage:',near)
        # Any start the Axis have in the first stage will do.
        assert near[1] in ('axis_points','axis_next') and near[0] < 45 and said == NAMES[near[1]], (near,said)
    if mode=='climb':
        feet = [z-64 for x,y,z in eyes[-19:]]
        print(feet)
        assert abs(feet[0]+95) < 6 and max(feet[:17]) >= 30, feet
        assert all(b >= a-3 for a,b in zip(feet[:17],feet[1:17])), feet
        assert abs(feet[17]-33) < 6 and abs(feet[18]-(-27)) < 4, feet
    if mode in ('tracks','flat'):
        # On a rail, then walking across all three tracks: 9 up on the rails, or level with the bed.
        heights = [z-64 for x,y,z in eyes[-9:]]
        assert heights[0] == (187 if mode=='tracks' else 178), heights
        assert mode=='tracks' or set(heights) == {178}, heights
        assert eyes[-1][1]-eyes[-9][1] > 150, eyes
    for line in log.splitlines():
        if re.search(r'\) : |GScript Action: (wm_announce|wm_setwinner|setautospawn|wm_endround|wm_set_round_timelimit)|Exit:|Timelimit hit|ERROR',line):
            print(line)

if __name__ == '__main__':
    mode = sys.argv[1]
    if mode=='reach':
        # The clips are capped at what players can reach: the build must reach exactly the ground the caps were
        # computed from.
        import json
        import trainyard_clipcaps as caps
        want = json.loads(caps.out(name).read_text())['reach']
        got = caps.summary(caps.reachable(package))
        if got != want:
            raise SystemExit(f'Reachable ground changed: {got} against {want}')
        print('Reachable ground unchanged:', got['nodes'], 'nodes, max origin', got['max_z'])
    if mode=='gate':
        run(mode,GATE.replace('quit','''setviewpos 1860 90 256 0 90 0 1
wait 45
+forward
wait 90
-forward
wait 25
viewpos
'''))
    if mode=='slide':
        run(mode,SWITCH.split('wait 398')[0]+"""wait 283
set cg_draw2d 0
setviewpos -2010 1348 248 -5 180 0 1
wait 10
screenshotJPEG closed
set fixedtime 32
wait 34
screenshotJPEG sliding
wait 130
screenshotJPEG open
wait 30
""")
    if mode=='satchel':
        # The generator is open from the start of the round; the trigger
        # zone is not needed for satchels.
        run(mode,'''set timescale 1
set fixedtime 32
setviewpos -3045 1275 190 45 -148 0 1
wait 60
viewpos
weaponbank 4
wait 55
+attack
wait 10
-attack
wait 420
screenshotJPEG grenade
setviewpos -3045 1300 190 89 90 0 1
wait 40
weaponbank 6
wait 80
+attack
wait 30
-attack
wait 40
setviewpos -3250 1300 190 20 0 0 1
wait 60
screenshotJPEG thrown
+attack
wait 40
-attack
wait 160
screenshotJPEG satchel
''')
    if mode in ('nades','nades400'):
        # Grenades dropped in front of the generator, stepping well clear
        # of each throw, as in tools/gentest.py.
        # A class carries four grenades; give tops them up for the rest.
        throw = lambda i: f'''setviewpos -3243 1215 230 89 90 0 1
wait 20
give ammo
wait 5
weaponbank 4
wait 55
+attack
wait 10
-attack
wait 60
setviewpos -2760 1320 249 0 180 0 1
wait 280
screenshotJPEG n{i}
'''
        run(mode,'set g_debugDamage 1\nset timescale 1\nset fixedtime 32\n'+''.join(throw(i) for i in (1,2,3,4,5,6)))
    if mode in ('east','east400'):
        throw = lambda i: f'''setviewpos 1632 212 262 89 90 0 1
wait 20
give ammo
wait 5
weaponbank 4
wait 55
+attack
wait 10
-attack
wait 60
setviewpos 1500 -60 262 0 90 0 1
wait 280
screenshotJPEG n{i}
'''
        run(mode,east(2)+''.join(throw(i) for i in (1,2,3,4,5,6)))
    if mode=='eastsatchel':
        run(mode,east(4)+'''setviewpos 1632 205 262 89 90 0 1
wait 40
weaponbank 6
wait 80
+attack
wait 30
-attack
wait 40
setviewpos 1500 -60 262 20 90 0 1
wait 60
screenshotJPEG thrown
+attack
wait 40
-attack
wait 160
screenshotJPEG satchel
''')
    if mode=='icon':
        listing = 'entitylist\nwait 10\n'
        shot = '+mapexpand\nwait 60\nscreenshotJPEG {0}\n-mapexpand\nwait 30\n'
        run(mode,listing+shot.format('before')+SWITCH+shot.format('after')+listing)
    if mode=='boxes':
        # Dropped on each, a player stands on it.
        run(mode,'set timescale 1\nset fixedtime 32\n'+''.join(f'''setviewpos {x} {y} {z} 30 90 0 1
wait 70
viewpos
''' for x,y,z in ((-2835,1470,265),(-2880,1470,280),(-2790,1474,285))))
    if mode=='side':
        run(mode,SWITCH+plant(-3255,1212,'side',190)+'''setviewpos -2760 1320 249 0 180 0 1
wait 40
+forward
wait 100
-forward
wait 40
viewpos
screenshotJPEG breach
team s
wait 20
team r 2 0 0
set fixedtime 200
wait 300
set fixedtime 32
viewpos
setviewpos -3243 1254 190 26 90 0 1
wait 70
viewpos
weaponbank 5
wait 55
+attack
wait 1740
-attack
screenshotJPEG rebuilt
setviewpos -2640 1320 249 0 180 0 1
wait 70
screenshotJPEG restored
setviewpos -2760 1320 249 0 180 0 1
wait 40
+forward
wait 100
-forward
wait 40
viewpos
''')
    if mode=='round':
        run(mode,SWITCH+MAP+'''set cg_draw2d 0
setviewpos -1620 -58 250 -5 -137 0 1
wait 60
screenshotJPEG left_open
setviewpos -1930 1285 244 -4 169 0 1
wait 60
screenshotJPEG right_open
setviewpos -1760 -22 254 -4 180 0 1
wait 60
screenshotJPEG shut
set cg_draw2d 1
''' +CAR+CRASH+BEACON+'screenshotJPEG end\n')
    if mode=='early':
        # Every objective is on from the start: the carriage before the switch.
        run(mode,CAR+CRASH+BEACON)
    if mode=='forced':
        # A server that wants every stage: nothing can be done before its time, as up to b2.
        run(mode,CAR.replace('JPEG carriage','JPEG premature')+BEACON.replace('beacon\n','beacon_early\n')+SWITCH+CAR+CRASH+BEACON)
    if mode in ('padstand','padcrouch','padprone'):
        run(mode,pad_walk(mode))
    if mode=='padlights':
        # Walk straight at the four poles from the reported view positions.
        walks = [(-3910,-4024,65,-131,135), (-4431,-4650,37,77,100),
                 (-4974,-4065,37,14,86), (-4513,-3626,37,-111,76)]
        run(mode,'set timescale 1\nset fixedtime 16\nset cg_bobup 0\n'+''.join(f'''setviewpos {x} {y} {z} 0 {yaw} 0 1
wait 25
+forward
wait {frames}
viewpos
-forward
wait 20
''' for x,y,z,yaw,frames in walks))
    if mode=='stairrails':
        # Push into the east rail, both ways along the west rail, then across the pallet.
        walks = [(-3918,-556,-107), (-4112,-600,-70), (-4112,-754,69), (-3918,-548,-160)]
        run(mode,'set timescale 1\nset fixedtime 16\nset cg_bobup 0\n'+''.join(f'''setviewpos {x} {y} 210 19 {yaw} 0 1
wait 25
+forward
wait 84
viewpos
-forward
wait 20
''' for x,y,yaw in walks))
    if mode=='catwalk':
        run(mode,'set timescale 1\nset fixedtime 16\n'+''.join(f"""setviewpos {x} -447 408 19 {yaw} 0 1
wait 25
+forward
wait 390
-forward
wait 20
viewpos
wait 10
""" for x,yaw in ((-4130,-20),(-3300,-160))))
    if mode=='padedge':
        run(mode,"""set fixedtime 32
setviewpos -4641 -4200 37 9 21 0 1
wait 60
weaponbank 5
wait 40
viewpos
+attack
wait 60
-attack
wait 20
setviewpos -4470 -4110 84 60 0 0 1
wait 40
viewpos
+attack
wait 60
-attack
wait 20
""")
    if mode=='beaconfirst':
        run(mode,MAP+BEACON)
    if mode=='carfirst':
        run(mode,CAR+'wait 100\n')
    if mode in ('starts1','starts2','starts3'):
        # One stage a run: together they would outlast the round.
        # The wait after a kill has to outlast the Axis' 30 s wave: a frame here is 100 ms of the server's time.
        join = {'axis':'team s\nwait 20\nteam r 2 0 0\nset fixedtime 200\nwait 340\nset fixedtime 32\n',
                'allies':'team s\nwait 20\nteam b 2 0 0\nset fixedtime 200\nwait 340\nset fixedtime 32\ngod\n'}
        def picks(n):
            return ''.join(join[team]+''.join(f'setspawnpt {major} {minor}\nwait 20\nkill\nwait 10\nset fixedtime 200\nwait 340\n'
                f'set fixedtime 32\nwait 60\nset picked PICK{n+1}{team}{major}\npicked\nwait 4\nviewpos\nwait 4\n' for major,minor,_ in picks)
                +MAP.replace('command',f'flags_{team}')
                for team,picks in zip(('axis','allies'),PICKS[n]))+'god\nconfigstrings\nwait 20\n'
        # The map of each team, for the flags: each stands where its team starts in this stage.
        run(mode,(SWITCH if mode!='starts1' else '')+(CAR+CRASH if mode=='starts3' else '')+picks(int(mode[-1])-1))
    if mode in ('kept','keptnolast'):
        respawn = 'kill\nwait 10\nset fixedtime 200\nwait 340\nset fixedtime 32\nwait 60\nviewpos\n'
        again = 'map_restart 0\nwait 220\nviewpos\n'
        run(mode,'team s\nwait 20\nteam r 2 0 0\nwait 60\n'+''.join(f'setspawnpt {n}\nwait 20\n{respawn}{again}' for n in (1,2))+'setspawnpt 0\nwait 20\n'+again)
    if mode in ('postaxis','postearly','postlost'):
        # Either team builds the neutral post from the first minute.
        build = '''set fixedtime 32
setviewpos -3739 -1939 -31 22 45 0 1
wait 60
weaponbank 5
wait 40
+attack
wait 700
-attack
screenshotJPEG post_built
'''
        back = 'setspawnpt 0\nwait 20\nkill\nwait 10\nset fixedtime 200\nwait 330\nset fixedtime 32\nwait 60\nviewpos\n'
        axis = 'team s\nwait 20\nteam r 2 0 0\nset fixedtime 200\nwait 300\nset fixedtime 32\ngod\n'
        run(mode,{'postaxis': MAP+axis+MAP.replace('command','command_axis')+build+MAP.replace('command','command_built'),
                  'postearly': build+back+'god\n'+SWITCH+back,
                  'postlost': build+axis+plant(-3739,-1939,'post_mined',-31)+'wait 60\nscreenshotJPEG post_lost\n'}[mode])
    if mode=='post':
        run(mode,SWITCH+CAR+CRASH+f'''setviewpos -3739 -1939 -31 22 45 0 1
wait 60
weaponbank 5
wait 40
screenshotJPEG post_shut
+attack
wait 700
-attack
screenshotJPEG post_built
setspawnpt 0
wait 20
kill
wait 10
set fixedtime 200
wait 330
set fixedtime 32
wait 60
viewpos
screenshotJPEG post_start
setspawnpt 3
wait 20
kill
wait 10
set fixedtime 200
wait 330
set fixedtime 32
wait 60
viewpos
''')
    if mode in ('crash1','crash2','crash3'):
        # Both starts move with the blast. 1 stands on the Allied start nearest to the wreck while it comes down;
        # 2 and 3 join ten seconds apart, so that one of them respawns before the train is through (a wave is 20 s).
        blast = CAR.split('set fixedtime 200')[0]+'set fixedtime 100\n'     # a frame is 50 ms, the fuse 30 s
        look = 'wait 20\nviewpos\n'
        run(mode,SWITCH+('set fixedtime 100\nwait 200\n' if mode=='crash3' else '')+blast+(
            'setviewpos -6864 -2478 -30 0 0 0 1\n'+look*48+'screenshotJPEG stood\n' if mode=='crash1' else
            'wait 610\nteam s\nwait 5\nteam b 2 0 0\n'+look*36+'screenshotJPEG joined\n'))
    if mode=='south':
        run(mode,SWITCH+CAR+CRASH+'''setviewpos -6600 -1130 242 0 270 0 1
wait 40
+forward
wait 70
-forward
wait 60
viewpos
screenshotJPEG hill
team s
wait 20
team r 2 0 0
set fixedtime 200
wait 300
set fixedtime 32
wait 20
viewpos
screenshotJPEG warehouse
team s
wait 20
team b 2 0 0
set fixedtime 200
wait 300
set fixedtime 32
wait 20
viewpos
screenshotJPEG allies
''')
    if mode=='hunk':
        run(mode,'meminfo\nwait 20\n')
    if mode=='nolast':
        # Waves come at a random moment: one just before the choice put the player down at the old start, and a kill
        # so soon after it does nothing. The second one does, and is ignored by who waits for a wave.
        wave = 'set fixedtime 200\nwait 285\nset fixedtime 32\n'
        run(mode,'''setviewpos -3739 -1939 -31 22 45 0 1
wait 60
weaponbank 5
wait 40
+attack
wait 700
-attack
screenshotJPEG post
team s
wait 20
team r 2 0 0
wait 180
setspawnpt 2
wait 20
kill
wait 150
kill
wait 10
'''+wave+'''wait 60
viewpos
team s
wait 20
team b 2 0 0
wait 180
'''+wave+'god\nwait 20\n'+SWITCH+CAR+CRASH)
    if mode in ('tracks','flat'):
        run(mode,'set cg_bobup 0\nset timescale 1\nset fixedtime 32\nsetviewpos -1239 -226 260 0 90 0 1\nwait 60\nviewpos\n'
            +'+forward\nwait 5\n-forward\nwait 20\nviewpos\n'*8)
    if mode=='climb':
        # Up the planks and the leaning crates by the warehouse's corner, then off the container on to the pad.
        run(mode,'set cg_bobup 0\nset timescale 1\nset fixedtime 32\nsetviewpos -4652 -3077 -28 0 315 0 1\nwait 60\nviewpos\n'
            +'+forward\nwait 5\n-forward\nwait 20\nviewpos\n'*16
            +'setviewpos -4302 -3321 100 10 276 0 1\nwait 60\nscreenshotJPEG container\nviewpos\n+forward\nwait 4\n+moveup\nwait 4\n-moveup\nwait 40\n-forward\nwait 120\nviewpos\nscreenshotJPEG pad\n')
    if mode=='spawns':
        change = 'team s\nwait 20\nteam r 2 0 0\nwait 180\nviewpos\n'
        back = 'team s\nwait 20\nteam b 2 0 0\nwait 180\nviewpos\ngod\n'
        wave = 'set fixedtime 200\nwait 285\nset fixedtime 32\nviewpos\n'
        run(mode,SWITCH+change+wave+back+wave+'map_restart 0\nwait 220\nviewpos\nwait 150\n'+change+wave)
    if mode=='axis':
        run(mode,'map_restart 0\nwait 210\nviewpos\n')
    if mode=='timeout':
        run(mode,'set fixedtime 200\nwait 7300\nscreenshotJPEG timeout\nwait 260\n')
    if mode=='repeat':
        # Use a loose override in a temporary game home, never in the release.
        import subprocess
        from tempfile import TemporaryDirectory
        from zipfile import ZipFile
        import shutil
        with TemporaryDirectory(dir=root) as tmp:
            home = Path(tmp)
            maps = home/'etmain/maps'
            maps.mkdir(parents=True)
            shutil.copy(package,maps.parent)
            with ZipFile(package) as pk3:
                script = pk3.read(f'maps/{name}.script').decode()
            test = """spawn
    {
        wait 4800
        construct east_control
        trigger game_manager cleared
        wait 200
        trigger game_manager destroyed
        wait 200
        trigger game_manager destroyed
        wait 200
        trigger game_manager cleared
        wait 15000
        construct beacon
    }
"""
            # On the generator's trigger: the carriage's own is deleted with the carriage.
            host = 'generator_zone\n{\n\tspawn\n\t{\n\t}\n'
            assert script.count(host) == 1
            (maps/f'{name}.script').write_text(script.replace(host,'generator_zone\n{\n'+test))
            # Line by line: the server is stopped, and what it still held back would be lost.
            args = ['stdbuf','-oL',str(etl/'etlded.x86_64')]
            for key,val in dict(fs_basepath=etl,fs_homepath=home,dedicated=1,net_ip='127.0.0.1',
                                net_port=27999,g_gametype=3,g_customConfig='',g_warmup=5,g_scriptDebug=1).items():
                args.extend(['+set',key,str(val)])
            try:
                raw = subprocess.run([*args,'+devmap',name],cwd=etl,stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT,timeout=60).stdout
            except subprocess.TimeoutExpired as e:
                raw = e.stdout
            log = re.sub(r'\x1b\[[0-9;]*m','',raw.decode(errors='replace'))
            (root/'repeat.log').write_text(log)
            first,end,_ = log.partition('Exit: Wolf EndRound.')
            # Warmup executes spawn scripts too. Count just the live round.
            first = first.rsplit('GScript Action: wm_setwinner 0',1)[-1]
            assert first.count('GScript Action: trigger game_manager destroyed') == 2
            assert end and 'East gate built!' in first
            # Each team's start moves on at the switch. Both move again when the carriage goes, before the train has landed.
            before,_,after = first.partition('GScript Action: trigger game_manager landed')
            assert [x.count('GScript Action: alertentity allies_next') for x in (before,after)] == [2,0]     # won, then lost with its stage
            assert [x.count('GScript Action: alertentity allies_last') for x in (before,after)] == [1,0]
            assert first.count('GScript Action: wm_setwinner 1') == 1
            assert [x.count('GScript Action: alertentity axis_points') for x in (before,after)] == [1,0]
            assert [x.count('GScript Action: alertentity axis_next') for x in (before,after)] == [2,0]
            assert first.count('GScript Action: alertentity axis_last') == 1     # off again only without the last stage
            # The win is the beacon's, after the train has landed.
            assert first.index('trigger game_manager landed') < first.index('wm_setwinner 1')
            print('Early finish ignored, gate built, two switch events gave one transition and one win')
    if mode=='defuse':
        first=CAR.split('set fixedtime 200')[0]
        run(mode,SWITCH+first+'''wait 50
weaponbank 5
wait 25
+attack
wait 410
-attack
screenshotJPEG defused
set fixedtime 200
wait 350
''' + CAR+CRASH)
