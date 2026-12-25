"""Frame times of a map on this machine or the laptop, from timedemos.

    python3 tools/perf/bench.py spots <map> <server log>... # where bots stood -> views/perf/<map>.json
    python3 tools/perf/bench.py record <map> <pk3> [--nav DIR] # one demo per scene -> build/perf/<map>_<bots>.dm_84
    python3 tools/perf/bench.py play <map> <pk3> [--host LAPTOP --etl DIR] [--runs 3]
    python3 tools/perf/bench.py tris <map> <pk3> # triangles drawn per view
    python3 tools/perf/bench.py report

The camera is a spectator that looks four ways from each of SPOTS places where
bots stood, so two maps are measured the same way: at player height, where the
play is. Each scene is that tour with so many bots in all. The demo holds the
server's snapshots, so every machine and renderer draws the same frames.

Playback is on the real GPU in a private headless gamescope (SDL's offscreen
driver has no Vulkan), 1920x1080, preset_high, no vsync; frametimes.c times
each frame. A frame's time is its median over the runs, so one hiccup of the
machine is not a result.
"""
import argparse
import json
import math
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT/'build'/'perf'
ETL = Path.home()/'Games/ETLegacy-dev'
SPOTS, YAWS = 32, (0, 90, 180, 270)
HOLD = 100           # client frames per view
PORT = 27975
SCENES = (0, 12, 24, 48)
RENDERERS = ('vulkan', 'opengl1')
MAPS = ('trainyard', 'decay_sw', 'sw_goldrush_te')
GAMESCOPE = ('--backend', 'headless', '-W', '1920', '-H', '1080', '-w', '1920', '-h', '1080', '-r', '60')
SETTINGS = {'in_mouse': 0, 'com_recommendedSet': 1, 'com_ignorecrash': 1, 'com_introPlayed': 1,
            'r_mode': -1, 'r_customwidth': 1920, 'r_customheight': 1080, 'r_fullscreen': 0,
            'r_ignorehwgamma': 1, 'r_swapinterval': 0, 'cg_drawFPS': 1, 'fs_game': 'legacy'}

AFTER_PRESET = []    # more +set arguments, for trying one setting
# What the 6on6 config (legacy6_svfps50) makes every client use, as far as it changes the
# picture. It allows cg_shadows 0 or 1 (players' shadows); 0 is what players run.
COMPETITION = [word for name, value in (
    ('r_detailtextures', '0'), ('r_wolffog', '0'), ('r_drawfoliage', '1'), ('r_ambientScale', '1.5'),
    ('r_colorMipLevels', '0'), ('r_zfar', '0'), ('r_depthbits', '24'), ('cg_visualEffects', '0'),
    ('cg_shadows', '0')) for word in ('+set', name, value)]


def spots(mapname, logs):
    """SPOTS places far apart among those where living bots stood."""
    pat = re.compile(r'TRK \S+ .+ [12] \d (-?[\d.e-]+) (-?[\d.e-]+) (-?[\d.e-]+)')
    seen = {}
    for log in logs:
        for line in re.sub(r'\x1b\[[\d;]*m|\^.', '', Path(log).read_text(errors='replace')).splitlines():
            m = pat.search(line)
            if m:
                p = tuple(map(float, m.groups()))
                cell = tuple(int(c//160) for c in p)
                n, at = seen.get(cell, (0, p))
                seen[cell] = (n+1, at)
    # Only where bots were often; then each next spot is the one furthest from those chosen.
    busy = sorted(seen.values(), reverse=True)[:max(SPOTS*4, len(seen)//2)]
    chosen = [busy[0][1]]
    while len(chosen) < SPOTS:
        chosen.append(max((p for _, p in busy), key=lambda p: min(math.dist(p, q) for q in chosen)))
    path = ROOT/'views'/'perf'/f'{mapname}.json'
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps({'spots': [[round(c, 1) for c in p] for p in chosen]})+'\n')
    print(path, len(seen), 'cells seen')


def env_for(home, frames=None):
    env = dict(os.environ, HOME=str(home), SDL_VIDEODRIVER='offscreen', SDL_VIDEO_DRIVER='offscreen',
               SDL_AUDIODRIVER='dummy')
    for k in ('DISPLAY', 'WAYLAND_DISPLAY'):
        env.pop(k, None)
    if frames:
        so = home/'frametimes.so'
        subprocess.run(['gcc', '-O2', '-shared', '-fPIC', '-o', so, HERE/'frametimes.c', '-ldl'], check=True)
        env |= {'LD_PRELOAD': str(so), 'FRAMETIMES': str(frames)}
    return env


def install(home, etl, pk3, mod):
    """An install of only the retail paks, one mod pk3 and the map."""
    base = home/'base'
    (base/'etmain').mkdir(parents=True)
    (base/'legacy').mkdir()
    (home/'legacy'/'demos').mkdir(parents=True)
    for f in (etl/'etmain').glob('pak?.pk3'):
        (base/'etmain'/f.name).symlink_to(f)
    shutil.copy(pk3, base/'etmain'/Path(pk3).name)
    shutil.copy(mod, base/'legacy'/Path(mod).name)
    return base


def client(home, base, etl, sets, *commands, env, timeout, log, before=()):
    cmd = [*before, str(etl/'etl.x86_64'), '+set', 'fs_basepath', str(base), '+set', 'fs_homepath', str(home)]
    for k, v in (SETTINGS | sets).items():
        cmd += ['+set', k, str(v)]
    cmd += ['+exec', 'preset_high.cfg', '+set', 'r_swapinterval', '0', *AFTER_PRESET, '+vid_restart', *commands]
    with open(log, 'w') as f:
        return subprocess.run(cmd, cwd=base, env=env, timeout=timeout, stdout=f, stderr=subprocess.STDOUT)


def mod_pk3():
    return max((ETL/'legacy').glob('legacy_v*.pk3'), key=lambda f: f.stat().st_mtime)


def record(mapname, pk3, nav, scene):
    sys.path.insert(0, str(ROOT/'tools'))
    import omnibot_server as srv
    places = json.loads((ROOT/'views'/'perf'/f'{mapname}.json').read_text())['spots']
    name, port = f'typerf_{mapname}_{scene}', PORT+SCENES.index(scene)+len(SCENES)*MAPS.index(mapname)
    srv.start(name, pk3, nav if scene else None, port, etl=ETL, cheats=True)
    if scene:
        srv.say(name, f'bot maxbots {scene+1}', f'bot minbots {scene}')
    # Past the warmup's restart at 30 s; bots also need time to meet.
    time.sleep(75 if scene else 34)
    with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as d:
        home = Path(d)
        base = install(home, ETL, pk3, mod_pk3())
        tour = ['set bench_go ""', 'wait 200', 'team s', 'wait 50', f'record s{scene}', 'wait 50']
        for x, y, z in places:
            for yaw in YAWS:
                tour += [f'setviewpos {x} {y} {z+40} 5 {yaw} 0 1', f'wait {HOLD}']
        tour += ['stoprecord', 'wait 20', 'quit']
        (home/'legacy'/'tour.cfg').write_text('\n'.join(tour)+'\n')
        for f in ('autoexec', 'autoexec_devmap'):
            (home/'legacy'/f'{f}_{mapname}.cfg').write_text('vstr bench_go\n')
        OUT.mkdir(parents=True, exist_ok=True)
        log = OUT/f'{mapname}_{scene}_record.log'
        try:
            client(home, base, ETL, {'com_maxfps': 125, 'bench_go': 'exec tour.cfg', 'name': 'camera', 'cg_autoAction': 0},
                   '+connect', f'127.0.0.1:{port}', env=env_for(home), timeout=150, log=log)
        except subprocess.TimeoutExpired:
            print(scene, 'recording timed out')
        found = list((home/'legacy'/'demos').rglob('*.dm_*'))
        for f in found:
            shutil.copy(f, OUT/f'{mapname}_{scene}{f.suffix}')
        print(scene, [(f.name, f.stat().st_size) for f in found])
    srv.stop(name)


def play_here(mapname, pk3, mod, etl, runs, out, gamescope):
    """Every scene and renderer, runs times over, on this machine; also run on the laptop by play."""
    out, etl = Path(out), Path(etl)
    with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as d:
        env = env_for(Path(d), Path(d)/'none')
        so = env.pop('LD_PRELOAD')
        env |= {'PATH': f'{HERE}:{os.environ["PATH"]}', 'SDL_VIDEODRIVER': 'x11', 'DISABLE_GAMESCOPE_WSI': '1', 'ENABLE_GAMESCOPE_WSI': '0'}
        # Round by round, so a slow spell of the machine does not fall on one scene.
        for i, renderer, scene in [(i, r, s) for i in range(runs) for r in RENDERERS for s in SCENES]:
            demo = out.parent/f'{mapname}_{scene}.dm_84'
            stem = f'{mapname}_{scene}_{renderer}_{i}'
            home = Path(d)/stem
            home.mkdir()
            base = install(home, etl, pk3, mod)
            shutil.copy(demo, home/'legacy'/'demos'/f't{demo.suffix}')
            (home/'legacy'/'go.cfg').write_text('wait 100\nset timedemo 1\nset nextdemo quit\ndemo t\n')
            try:
                client(home, base, etl, {'com_maxfps': 500, 'net_enabled': 0, 'cl_renderer': renderer}, '+exec', 'go.cfg',
                       env=env | {'HOME': str(home)}, timeout=120, log=out/f'{stem}.log',
                       before=(gamescope, *GAMESCOPE, '--', 'env', f'LD_PRELOAD={so}', f'FRAMETIMES={out/stem}.txt'))
            except subprocess.TimeoutExpired:
                print(stem, 'timed out', flush=True)
            shutil.rmtree(home, ignore_errors=True)


def play(mapname, pk3, host, etl, runs):
    if not host:
        out = OUT/'pc'
        out.mkdir(parents=True, exist_ok=True)
        play_here(mapname, pk3, mod_pk3(), etl, runs, out, 'gamescope')
        return
    out = OUT/'laptop'
    out.mkdir(parents=True, exist_ok=True)
    far = '.cache/ty-bench'
    subprocess.run(['ssh', host, f'mkdir -p {far}/out'], check=True)
    # The laptop has no gamescope installed; the PC's runs there as it is.
    subprocess.run(['scp', '-q', *(str(OUT/f'{mapname}_{s}.dm_84') for s in SCENES), str(pk3), str(mod_pk3()),
                    str(HERE/'bench.py'), str(HERE/'frametimes.c'), shutil.which('gamescope'), shutil.which('gamescopereaper'),
                    f'{host}:{far}/'], check=True)
    args = [f'{far}/bench.py', 'here', mapname, f'{far}/{Path(pk3).name}', f'{far}/{mod_pk3().name}',
            '--etl', str(etl), '--runs', str(runs)]
    subprocess.run(['ssh', host, 'python3 '+' '.join(map(shlex.quote, args))], check=True)
    subprocess.run(['scp', '-q', f'{host}:{far}/out/{mapname}_*', str(out)], check=True)


def camera(demo):
    """The camera's (x, y, z, yaw) at every snapshot of a demo."""
    with tempfile.TemporaryDirectory() as d:
        subprocess.run([os.environ.get('UDT_TRACKS') or shutil.which('UDT_tracks') or str(Path(__file__).resolve().parents[3]/'udt-work/build/UDT_tracks'),
                        '-q', '-r=1', f'-o={d}', str(demo)], check=True, capture_output=True)
        tracks = json.loads(next(Path(d).glob('*.json')).read_text())
    return [(*s[1:4], s[8]) for s in tracks['client_v1']['samples']]


def report():
    import numpy as np
    print('| map | triangles drawn: average, 90th, most | draw batches: average, most |\n|---|---|---|')
    for mapname in MAPS:
        log = OUT/f'{mapname}_tris.log'
        if log.exists():
            v = np.array([tuple(map(int, m)) for m in re.findall(r'(\d+)/\d+ shaders/surfs \d+ leafs \d+ verts (\d+)/',
                                                                 log.read_text(errors='replace'))])
            print(f'| {mapname} | {v[:, 1].mean():.0f}, {np.percentile(v[:, 1], 90):.0f}, {v[:, 1].max()} '
                  f'| {v[:, 0].mean():.0f}, {v[:, 0].max()} |')
    cams = {(m, s): camera(OUT/f'{m}_{s}.dm_84') for m in MAPS for s in SCENES}
    slowest, apart = [], []
    for out in sorted(p for p in OUT.iterdir() if p.is_dir()):
        print(f'\n{out.name}: average fps / 1% low fps / worst frame ms\n\n| map | bots | '+' | '.join(RENDERERS)
              + ' | opengl1 against vulkan |\n|---|---|'+'---|'*(len(RENDERERS)+1))
        for mapname in MAPS:
            for scene in SCENES:
                cells, average = [], {}
                for renderer in RENDERERS:
                    runs = [np.loadtxt(f)/1000 for f in sorted(out.glob(f'{mapname}_{scene}_{renderer}_[0-9].txt'))]
                    runs = [r for r in runs if len(r) > 900]
                    if not runs:
                        cells.append('-')
                        continue
                    # A timedemo draws one frame per snapshot. Aligned at the end:
                    # how many menu frames come before the demo varies.
                    at = cams[mapname, scene]
                    n = min(len(at), *map(len, runs))
                    at, ms = at[-n:], np.median([r[-n:] for r in runs], axis=0)
                    # Not the first 5 s, when things are drawn for the first time, nor the first two frames after each jump of the camera: no player teleports.
                    still = [i for i in range(100, n) if at[i] == at[i-1] == at[i-2]]
                    tour = ms[still]
                    low = np.sort(tour)[-max(1, len(tour)//100):].mean()
                    means = [r[-n:][still].mean() for r in runs]
                    apart.append((max(means)/min(means)-1, len(runs), len(tour), out.name, mapname, scene, renderer))
                    average[renderer] = tour.mean()
                    cells.append(f'{1000/tour.mean():.0f} / {1000/low:.0f} / {tour.max():.1f}')
                    view = {}
                    for i in still:
                        view.setdefault(at[i], []).append(ms[i])
                    slow = sorted(((np.median(v), k) for k, v in view.items()), reverse=True)[:5]
                    slowest.append(f'- {out.name}, {mapname}, {scene} bots, {renderer}: '+'; '.join(
                        (f'u{320+x/30:.0f} v{1020-y/30:.0f} z{z:.0f}' if mapname.startswith('train') else f'{x:.0f} {y:.0f} {z:.0f}')
                        + f' facing {("east", "north", "west", "south")[round(yaw/90) % 4]} {t:.1f} ms' for t, (x, y, z, yaw) in slow))
                gap = f'{average["vulkan"]/average["opengl1"]-1:+.0%}' if len(average) == 2 else '-'
                print(f'| {mapname} | {scene} | '+' | '.join(cells)+f' | {gap} |')
    apart.sort(reverse=True)
    print(f'\nRuns per cell: {min(a[1] for a in apart)} to {max(a[1] for a in apart)}, frames counted per run: '
          f'{min(a[2] for a in apart)} to {max(a[2] for a in apart)}. Averages of the runs differ by '
          f'{np.median([a[0] for a in apart]):.1%} typically, {apart[0][0]:.1%} at most ({", ".join(map(str, apart[0][3:]))}).')
    print('\nSlowest views:\n\n'+'\n'.join(slowest))


def tris(mapname, pk3):
    """Triangles the renderer draws at every view of the tour, empty map (r_speeds 1)."""
    places = json.loads((ROOT/'views'/'perf'/f'{mapname}.json').read_text())['spots']
    with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as d:
        home = Path(d)
        base = install(home, ETL, pk3, mod_pk3())
        tour = ['set bench_go ""', 'wait 200', 'team s', 'wait 50']
        for x, y, z in places:
            for yaw in YAWS:
                tour += [f'setviewpos {x} {y} {z+40} 5 {yaw} 0 1', 'wait 25', 'r_speeds 1',
                         'wait 2', 'r_speeds 0', 'wait 2']
        (home/'legacy'/'tour.cfg').write_text('\n'.join([*tour, 'quit'])+'\n')
        (home/'legacy'/f'autoexec_devmap_{mapname}.cfg').write_text('vstr bench_go\n')
        for so in (ETL/'legacy').glob('*.so'):
            (base/'legacy'/so.name).symlink_to(so)
        log = OUT/f'{mapname}_tris.log'
        client(home, base, ETL, {'com_maxfps': 125, 'bench_go': 'exec tour.cfg', 'net_ip': '127.0.0.1'},
               '+devmap', mapname, env=env_for(home), timeout=110, log=log)
    print(log)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('do', choices=['spots', 'record', 'play', 'here', 'report', 'tris'])
    p.add_argument('rest', nargs='*')
    p.add_argument('--nav')
    p.add_argument('--host')
    p.add_argument('--etl', type=Path, default=ETL)
    p.add_argument('--runs', type=int, default=3)
    p.add_argument('--scene', type=int, choices=SCENES)
    a = p.parse_args()
    if a.do == 'spots':
        spots(a.rest[0], a.rest[1:])
    elif a.do == 'record':
        for scene in [a.scene] if a.scene is not None else SCENES:
            record(a.rest[0], a.rest[1], a.nav, scene)
    elif a.do == 'play':
        play(a.rest[0], a.rest[1], a.host, a.etl, a.runs)
    elif a.do == 'tris':
        tris(*a.rest)
    elif a.do == 'here':
        play_here(a.rest[0], *map(os.path.abspath, a.rest[1:]), a.etl, a.runs, HERE/'out', str(HERE/'gamescope'))
    else:
        report()


if __name__ == '__main__':
    main()
