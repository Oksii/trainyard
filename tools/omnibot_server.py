"""A local Omni-bot server in the oksii/etlegacy image, for the waypoints and the bot runs.

    python3 tools/omnibot_server.py start <name> <map.pk3> [--nav omnibot] [--port 27970] [--track]
    python3 tools/omnibot_server.py say <name> "<console command>"...
    python3 tools/omnibot_server.py log <name> [pattern]
    python3 tools/omnibot_server.py import <name> <map> <out folder>
    python3 tools/omnibot_server.py bots <name> <how many in all>
    python3 tools/omnibot_server.py stop <name>

Without --port the container has no network at all. With it the server
shares this machine's network but listens on 127.0.0.1 only. dedicated 1 keeps it off the master list.
import loads et/user/<map>.way.csv through waypoint_import, saves it as the
binary.way and copies that out.
"""
import argparse
import os
import re
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Named pipes need a real local filesystem, which the project folder may not be.
RUN = Path(os.environ.get('OMNIBOT_RUN') or os.environ.get('XDG_RUNTIME_DIR', '/tmp'))/'trainyard-omnibot'
IMAGE = 'oksii/etlegacy:latest'
OMNI = '/legacy/server/legacy/omni-bot'


def sh(*args, **kw):
    return subprocess.run(args, check=True, capture_output=True, text=True, **kw).stdout


def say(name, *lines, gap=.3):
    with open(RUN/f'{name}.in', 'w') as f:
        for line in lines:
            f.write(line+'\n')
            f.flush()
            time.sleep(gap)


def log(name, pattern=''):
    text = (RUN/f'{name}.log').read_text(errors='replace')
    text = re.sub(r'\x1b\[[\d;]*m|\^.', '', text)
    return [l for l in text.splitlines() if re.search(pattern, l, re.I)]


def start(name, pk3, nav=None, port=None, slots=64, extra=(), track=False, etl=None, cheats=False):
    """etl: an install whose server and mod to run in the container instead of the image's own."""
    RUN.mkdir(parents=True, exist_ok=True)
    stop(name)
    pk3 = Path(pk3).resolve()
    fifo = RUN/f'{name}.in'
    fifo.unlink(missing_ok=True)
    os.mkfifo(fifo)
    # Opened for both ways, so the console never sees an end of file.
    fd = os.open(fifo, os.O_RDWR)
    cmd = ['docker', 'run', '--rm', '-i', '--name', name, '-v', f'{pk3}:/legacy/server/etmain/{pk3.name}:ro']
    cmd += ['--network', 'host' if port else 'none']
    if track:
        # Omni-bot reloads its scripts at every map restart; its autoexec runs each time.
        auto = RUN/'et_autoexec.gm'
        auto.write_text(sh('docker', 'run', '--rm', '--network', 'none', '--entrypoint', 'cat', IMAGE, f'{OMNI}/et/scripts/et_autoexec.gm')
                        + '\n'+(ROOT/'tools/omnibot_track.gm').read_text())
        cmd += ['-v', f'{auto}:{OMNI}/et/scripts/et_autoexec.gm:ro']
    if nav:
        for f in Path(nav).resolve().iterdir():
            if f.suffix in ('.way', '.gm'):
                cmd += ['-v', f'{f}:{OMNI}/et/nav/{f.name}:ro']
            elif f.name.endswith('.way.csv'):
                cmd += ['-v', f'{f}:{OMNI}/et/user/{f.name}:ro']
    sets = {'dedicated': 1, 'net_port': port or 27960, 'sv_maxclients': slots, 'fs_game': 'legacy',
            'fs_basepath': '/legacy/server', 'fs_homepath': '/legacy/homepath', 'com_hunkMegs': 256,
            'omnibot_enable': 1, 'omnibot_path': OMNI, 'sv_hostname': 'local', 'g_gametype': 2,
            'g_doWarmup': 0, 'g_warmup': 5, 'sv_pure': 0, 'g_log': '', 'sv_tracker': ''}
    base = '/legacy/server'
    if etl:
        # A client can only join, and record, on its own mod version.
        base, etl = '/legacy/dev', Path(etl).resolve()
        mod = max((etl/'legacy').glob('legacy_v*.pk3'), key=lambda f: f.stat().st_mtime)
        for f in [etl/'etlded.x86_64', mod, etl/'legacy/qagame.mp.x86_64.so', *(etl/'etmain').glob('pak?.pk3'), pk3]:
            cmd += ['-v', f'{f}:{base}/{f.parent.name if f.suffix != ".x86_64" and f != pk3 else "etmain" if f == pk3 else "."}/{f.name}:ro']
        sets['fs_basepath'] = base
    if port:
        sets |= {'net_enabled': 1, 'net_ip': '127.0.0.1'}
    cmd += ['--entrypoint', f'{base}/etlded.x86_64' if etl else f'{base}/etlded', IMAGE]
    for k, v in sets.items():
        cmd += ['+set', k, str(v)]
    cmd += [*extra, '+devmap' if cheats else '+map', pk3.stem]
    with open(RUN/f'{name}.log', 'w') as out:
        subprocess.Popen(cmd, stdin=fd, stdout=out, stderr=out, start_new_session=True)
    os.close(fd)
    for _ in range(60):
        time.sleep(.5)
        if log(name, 'goals loaded|no waypoint|navigation|omni-bot.*(success|initial)'):
            break
    time.sleep(1)


def stop(name):
    subprocess.run(['docker', 'rm', '-fv', name], capture_output=True)


def load_text(name, mapname, out):
    say(name, 'bot waypoint_import', 'bot waypoint_stats', 'bot waypoint_save', gap=1.5)
    # waypoint_save writes to et/nav; a mounted read-only file would refuse it.
    way = Path(out)/f'{mapname}.way'
    sh('docker', 'cp', f'{name}:{OMNI}/et/nav/{mapname}.way', str(way))
    way.chmod(0o644)


def bots(name, count):
    """Fill the teams to count bots in all."""
    say(name, f'bot maxbots {count}', f'bot minbots {count}')


def main():
    p = argparse.ArgumentParser()
    p.add_argument('do', choices=['start', 'say', 'log', 'import', 'bots', 'stop'])
    p.add_argument('name')
    p.add_argument('rest', nargs='*')
    p.add_argument('--nav')
    p.add_argument('--port', type=int)
    p.add_argument('--track', action='store_true', help="print every bot's place once a second")
    a = p.parse_args()
    if a.do == 'start':
        start(a.name, a.rest[0], a.nav, a.port, track=a.track)
        print('\n'.join(log(a.name)[-12:]))
    elif a.do == 'say':
        say(a.name, *a.rest)
    elif a.do == 'log':
        print('\n'.join(log(a.name, *a.rest)))
    elif a.do == 'import':
        load_text(a.name, *a.rest)
        print('\n'.join(log(a.name)[-10:]))
    elif a.do == 'bots':
        bots(a.name, int(a.rest[0]))
    else:
        stop(a.name)


if __name__ == '__main__':
    main()
