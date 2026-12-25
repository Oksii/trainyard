"""What a bot server costs: python3 tools/perf/serverload.py <map.pk3> --nav DIR [--bots 24] [--seconds 90]

Runs tools/omnibot_server.py's container and reads the process's CPU time from
/proc/<pid>/schedstat every 50 ms, one server frame at sv_fps 20.
"""
import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'tools'))
import omnibot_server as srv


def clock(name):
    """Server time (ms) in the log, right after a console echo."""
    srv.say(name, 'echo tick', gap=.1)
    return int(srv.log(name, r'\d+ tick')[-1].split()[0]), time.monotonic()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('pk3', type=Path)
    p.add_argument('--nav')
    p.add_argument('--bots', type=int, default=24)
    p.add_argument('--seconds', type=int, default=90)
    a = p.parse_args()
    name = f'tyload_{a.pk3.stem}_{a.bots}'
    srv.start(name, a.pk3, a.nav if a.bots else None)
    if a.bots:
        srv.bots(name, a.bots)
    time.sleep(75 if a.bots else 34)
    pid = srv.sh('docker', 'inspect', '-f', '{{.State.Pid}}', name).strip()
    used = lambda: int(Path(f'/proc/{pid}/schedstat').read_text().split()[0])/1e6
    s0, w0 = clock(name)
    frames, last, due = [], used(), time.monotonic()
    first = last
    for _ in range(a.seconds*20):
        due += .05
        time.sleep(max(0, due-time.monotonic()))
        now = used()
        frames.append(now-last)
        last = now
    s1, w1 = clock(name)
    srv.stop(name)
    frames.sort()
    n = len(frames)
    print(f'{a.pk3.stem} {a.bots} bots: {(last-first)/(a.seconds*10):.1f}% of one core, per 50 ms frame: '
          f'mean {sum(frames)/n:.2f} ms, 99th {frames[int(n*.99)]:.2f} ms, worst {frames[-1]:.2f} ms; '
          f'server clock ran at {(s1-s0)/(w1-w0)/10:.1f}% of real time')


if __name__ == '__main__':
    main()
