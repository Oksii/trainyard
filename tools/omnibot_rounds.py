"""What the bots did in logged rounds: python3 tools/omnibot_rounds.py <server log>...

Reads logs of tools/omnibot_server.py start --track. Per log: the objective
events, how long bots stood in one place without a reason (a camp goal, a
build, a dead or waiting bot), and how much of the waypoint graph they saw.
"""
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STILL = {'CAMP', 'BUILD', 'PLANT', 'DEFUSE', 'DEFEND', 'ATTACK', 'null', 'SNIPE', 'MOBILEMG42', 'MOBILEMORTAR'}
TRK = re.compile(r'(\d+) TRK (\S+) (.+) ([12]) (\d) (-?[\d.e-]+) (-?[\d.e-]+) (-?[\d.e-]+) ?(.*)$')


def main():
    nodes = [tuple(map(float, l.split('\t')[1].split(',')))
             for l in (ROOT/'omnibot/trainyard.way.csv').read_text().splitlines()]
    cells = defaultdict(list)
    for i, (x, y, z) in enumerate(nodes):
        cells[int(x//200), int(y//200)].append(i)
    visited = set()
    for name in sys.argv[1:]:
        text = re.sub(r'\x1b\[[\d;]*m|\^.', '', Path(name).read_text(errors='replace'))
        print('==', name)
        run, stuck, goals = {}, [], Counter()
        for line in text.splitlines():
            m = TRK.search(line)
            if not m:
                if re.search(r'legacy announce|legacy popup|Dynamite_|Exit:|Timelimit|<EndGame>|InitGame|red:|callstack|\.gm\(', line):
                    print('  ', line.strip()[:150])
                continue
            t, bot, team, cls, x, y, z, goal = int(m[1]), m[3], m[4], m[5], *map(float, m.group(6, 7, 8)), m[9].strip()
            goals[(team, goal)] += 1
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for i in cells.get((int(x//200)+dx, int(y//200)+dy), ()):
                        n = nodes[i]
                        if (n[0]-x)**2+(n[1]-y)**2 < 120**2 and abs(n[2]-z) < 60:
                            visited.add(i)
            s = run.get(bot)
            if s and (s[1]-x)**2+(s[2]-y)**2 < 40**2 and goal == s[4]:
                s[5] = t
            else:
                if s and s[5]-s[0] >= 15000 and s[4] not in STILL:
                    stuck.append((s[5]-s[0], bot, s[1:5], s[0]))
                run[bot] = [t, x, y, z, goal, t]
        for d, bot, at, t in sorted(stuck, reverse=True)[:12]:
            print(f'   still {d/1000:.0f} s from {t/1000:.0f}: {bot} at u{320+at[0]/30:.1f} v{1020-at[1]/30:.1f} z{at[2]:.0f} {at[3]}')
        print('   goals:', ', '.join(f'{"axis" if k[0] == "1" else "allies"} {k[1] or "-"} {v}' for k, v in goals.most_common(12)))
    print(f'{len(visited)} of {len(nodes)} waypoints visited')
    miss = Counter((round((320+n[0]/30)/20)*20, round((1020-n[1]/30)/20)*20) for i, n in enumerate(nodes) if i not in visited)
    print('unvisited, by plan square:', miss.most_common(12))


if __name__ == '__main__':
    main()
