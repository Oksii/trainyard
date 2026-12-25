"""Frame times standing still at given views, with a player's own config, on the real GPU.

    python3 tools/perf/stand.py <pk3> <views.json> [--set r_scale 1.5] [--drop SHADER...] [--etl DIR]

views.json is a list of [x, y, z, pitch, yaw], as /viewpos prints them. --drop draws nothing
for a shader of the map, to see what it costs. Prints the median frame time and what
r_speeds counts at every view.
"""
import argparse
import json
import os
import re
import shutil
import tempfile
import struct
import sys
import zipfile
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[2])]
import bench
import check_seen
from claude_map import hidden

# The engine takes two waits a frame. Frames held at a view, and those not counted at its start.
HOLD, SETTLE = 220, 60


def without(pk3, out, drop):
    with zipfile.ZipFile(pk3) as a, zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as b:
        for n in a.namelist():
            data = a.read(n)
            if n.endswith('.shader') and drop:
                text = data.decode()
                for name in drop:
                    text, k = re.subn(rf'^{re.escape(name)}\n\{{.*?^\}}', f'{name}\n{{\n    surfaceparm nodraw\n}}', text, flags=re.S | re.M)
                    assert k, name
                data = text.encode()
            b.writestr(n, data)


def measure(pk3, views, sets=(), drop=(), etl=Path.home()/'Games/ETLegacy', config=True, log=None, renderer='vulkan', play=False, first=(), hold=HOLD, settle=SETTLE):
    # The package carries a version, the map does not: devmap of a wrong name waits in the menu for good.
    with zipfile.ZipFile(pk3) as z:
        mapname, = [Path(n).stem for n in z.namelist() if n.startswith('maps/') and n.endswith('.bsp')]
    with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as d:
        home = Path(d)
        env = bench.env_for(home, home/'frames.txt')
        so = env.pop('LD_PRELOAD')
        env.pop('FRAMETIMES')
        env |= {'SDL_VIDEODRIVER': 'x11', 'DISABLE_GAMESCOPE_WSI': '1', 'ENABLE_GAMESCOPE_WSI': '0'}
        (home/'p').mkdir()
        mine = home/'p'/f'{mapname}.pk3'
        without(pk3, mine, drop)
        mod = max((etl/'legacy').glob('legacy_v*.pk3'), key=lambda f: f.stat().st_mtime)
        base = bench.install(home, etl, mine, mod)
        for f in (etl/'legacy').glob('*.so'):
            (base/'legacy'/f.name).symlink_to(f)
        text = (etl/'legacy'/'autoexec.cfg').read_text(errors='replace') if config else ''
        text = '\n'.join(l for l in text.splitlines() if 'r_sdlDriver' not in l and 'com_maxfps' not in l)
        extra = {'com_maxfps': 500, 'r_swapinterval': 0, **({} if play else {'cg_drawGun': 0}), **dict(sets)}
        if play:
            # The player's own HUD, with the minimap in it.
            mine_ = max((etl/'.etlegacy/legacy/profiles').glob('*/hud.dat'), key=lambda f: f.stat().st_mtime)
            for d_ in ('', 'profiles/bench/'):
                (home/'legacy'/d_).mkdir(parents=True, exist_ok=True)
                shutil.copy(mine_, home/'legacy'/d_/'hud.dat')
        text += '\n'+'\n'.join(f'set {k} "{v}"' for k, v in extra.items())+'\n'
        (home/'legacy'/'mine.cfg').write_text(text)
        tour = ['set go ""', 'wait 300', *(['team r 2 0 0', 'wait 1200'] if play else ['team s', 'wait 100']), *first,
                'set timedemo 1', 'wait 20', *(['screenshotJPEG stand', 'wait 20'] if play else [])]
        for x, y, z, p, w in views:
            tour += [f'setviewpos {x} {y} {z} {p} {w} 0 1', f'wait {2*hold}', *(['r_speeds 1', 'wait 4', 'r_speeds 0'] if hold == HOLD else ['wait 4']), 'wait 16']
        (home/'legacy'/'tour.cfg').write_text('\n'.join([*tour, 'quit'])+'\n')
        for f in ('autoexec', 'autoexec_devmap'):
            (home/'legacy'/f'{f}_{mapname}.cfg').write_text('vstr go\n')
        size = ('-W', '2560', '-H', '1440', '-w', '2560', '-h', '1440')
        scope = ('gamescope', '--backend', 'headless', *size, '-r', '60')
        cmd = [*scope, '--', 'env', f'LD_PRELOAD={so}', f'FRAMETIMES={home}/frames.txt', str(etl/'etl.x86_64'),
               '+set', 'fs_basepath', str(base), '+set', 'fs_homepath', str(home), '+set', 'fs_game', 'legacy',
               '+set', 'com_introPlayed', '1', '+set', 'com_recommendedSet', '1',
               '+set', 'cl_renderer', renderer, '+set', 'cl_profile', 'bench', '+set', 'com_ignorecrash', '1', '+set', 'in_mouse', '0',
               '+set', 'r_fullscreen', '0', '+set', 'net_ip', '127.0.0.1', '+set', 'net_port', '27988', '+set', 'go', 'exec tour.cfg',
               '+exec', 'mine.cfg', '+vid_restart', '+devmap', mapname]
        import subprocess
        log = Path(log or bench.OUT/'stand.log')
        with open(log, 'w') as f:
            subprocess.run(cmd, cwd=base, env=env, timeout=300, stdout=f, stderr=subprocess.STDOUT)
        us = np.loadtxt(home/'frames.txt')/1000
        for f in home.rglob('stand.jpg'):
            shutil.copy(f, log.with_suffix('.jpg'))
    if os.environ.get('FRAMES'):
        np.save(os.environ['FRAMES'], us)
    step = hold+10
    print(len(us), 'frames')
    us = us[-step*len(views):]
    return [np.median(us[i*step+settle:i*step+hold-5]) for i in range(len(views))], log.read_text(errors='replace')


def main():
    p = argparse.ArgumentParser()
    p.add_argument('pk3', type=Path)
    p.add_argument('views', type=Path)
    p.add_argument('--set', nargs=2, action='append', default=[])
    p.add_argument('--drop', nargs='*', default=[])
    p.add_argument('--etl', type=Path, default=Path.home()/'Games/ETLegacy')
    p.add_argument('--stock', action='store_true', help="not the player's autoexec")
    p.add_argument('--renderer', default='vulkan')
    p.add_argument('--play', action='store_true', help='as a player, with the weapon and the own HUD, not as a spectator')
    p.add_argument('--first', nargs='*', default=[], help='console commands before the views, e.g. +mapexpand')
    p.add_argument('--log', type=Path)
    p.add_argument('--stances', action='store_true', help='each view prone, crouched, standing, jumping and at twice a jump, where a camera fits; the views are origins of a standing player. Use with --play --first noclip')
    p.add_argument('--sweep', type=Path, help='for hundreds of views: short stops, the times written here as [ms, x, y, z, pitch, yaw]')
    a = p.parse_args()
    views = json.loads(a.views.read_text())
    if a.stances:
        given, views, names = views, [], []
        with zipfile.ZipFile(a.pk3) as z:
            data = z.read(next(n for n in z.namelist() if n.endswith('.bsp')))
        check_seen.SOLID, check_seen.LOW, check_seen.HIGH = check_seen.room([data[o:o+n] for o, n in (struct.unpack_from('<ii', data, 8+8*i) for i in range(17))])
        for i, (x, y, z, *turn) in enumerate(given):
            for name, up in hidden.STANCES.items():
                if check_seen.fits(np.array([x, y, z+up], float)):
                    views.append([x, y, z+up-hidden.EYE, *turn])
                    names.append((i, name))
    ms, log = measure(a.pk3, views, a.set, a.drop, a.etl, not a.stock, a.log, a.renderer, a.play, a.first, *((110, 75) if a.sweep or a.stances else (HOLD, SETTLE)))
    if a.sweep:
        a.sweep.write_text(json.dumps([[round(float(m), 3), *v] for m, v in zip(ms, views)]))
    if a.stances:
        for i, v in enumerate(given):
            print(*v[:3], ' '.join(f'{n} {m:.2f}' for (k, n), m in zip(names, ms) if k == i))
        print(f'worst {max(ms):.2f} ms of {len(ms)}')
    if a.stances or a.sweep:
        return
    print('ms  ', *(f'{m:6.2f}' for m in ms))
    print('fps ', *(f'{1000/m:6.0f}' for m in ms))
    print(*[l for l in log.splitlines() if 'shaders/surfs' in l], sep='\n')


if __name__ == '__main__':
    main()
