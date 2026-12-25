"""Players and the runaway train: python3 tools/trainplayers.py [case...]

Runs the packaged map with the blast set off by script (tools/traintest.py) and a real
player: on the middle track it dies, beside it it lives; the east gates stop it until they
open; the barricade stops it before the crash and the clip behind it afterwards. Each case is
its own run, so up to three can run side by side."""
import re
import sys

import traintest

LAG = 1800          # how far into the round the commands start, with a player joined
# (ms after the blast, console command)
CASES = {
    'on': [(500, 'setviewpos -1000 -30 260 0 0 0 1'), (6000, 'viewpos')],
    'beside': [(500, 'setviewpos -1000 -135 260 0 0 0 1'), (6000, 'viewpos')],
    'gate': [(-2900, 'setviewpos 1950 -190 260 0 0 0 1'), (-2700, '+forward'), (-1000, '-forward'), (-900, 'viewpos'),
             (1500, 'setviewpos 1850 -190 260 0 0 0 1'), (1700, '+forward'), (4500, '-forward'), (4600, 'viewpos')],
    'barricade': [(-2500, 'setviewpos -6690 -1050 260 0 270 0 1'), (-2300, '+forward'), (-1000, '-forward'),
                  (-900, 'viewpos'), (300, 'setviewpos -5800 -200 260 0 270 0 1'),
                  (12600, 'setviewpos -6690 -1050 260 0 270 0 1'), (12700, '+forward'), (13500, '-forward'),
                  (13600, 'viewpos')],
}


def run(case):
    lines, now = [], 0
    for t, command in CASES[case]:
        at = round((6000+t-LAG)/traintest.FRAME)
        lines += [f'wait {max(at-now, 1)}', command]
        now = max(at, now+1)
    _, log = traintest.run([], 'players_'+case, join='set g_debugDamage 1\nwait 120\nteam b 2 0 0', extra='\n'.join(['set fixedtime 50', *lines]))
    eyes = [tuple(map(int, m)) for m in re.findall(r'\((-?\d+) (-?\d+) (-?\d+)\) :', log)]
    dead = [l for l in log.splitlines() if re.search(r'MOD_TRIGGER_HURT|mortally wounded', l)]
    print(case, eyes, dead)
    if case == 'on':
        assert dead, 'the train passed through a player'
    if case == 'beside':
        assert not dead and abs(eyes[0][1]+135) < 40, 'the train killed a player beside the track'
    if case == 'gate':
        assert eyes[0][0] < 2250 and eyes[1][0] > 2300, 'the gate is open before the blast or shut after it'
    if case == 'barricade':
        assert not dead and all(-1230 < y < -1090 for _, y, _ in eyes), 'a player passed the barricade'


if __name__ == '__main__':
    for case in sys.argv[1:] or CASES:
        run(case)
