"""Set off the runaway train by script and watch it.

    python3 tools/traintest.py yard=3000-13000/400 canal=7400-13000/200

Takes the packaged map, adds a trigger 6 s into the round to a copy of its script, and shoots
the named view from the first to the second time (ms after the blast) at the given
spacing. Views: VIEWS below, or x,y,z,pitch,yaw. Shots go to build/traintest/<n>/, with a
sheet per view, and the script's log shows how far each command ran from its time."""
import re
import shutil
import sys
import zipfile
from pathlib import Path

import ingame
from check_trainyard import etl, name, package
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
FRAME = 25          # what one `wait` comes to at fixedtime 50
LAG = 3400          # how far into the round the shot list starts
VIEWS = {
    'east': (1500, -260, 300, 4, 25), 'switch': (-200, -200, 330, 4, 172), 'wash': (-1200, 160, 300, 4, 190),
    'carriage': (-3000, -260, 320, 8, 160), 'west': (-4300, 160, 330, 4, 188),
    'yard': (-6200, -520, 250, 3, 236), 'fence': (-6150, -1190, 250, 10, 250), 'spawn': (-5800, -200, 300, 5, 222),
    'canal': (-5700, -2050, 60, 10, 200), 'hill': (-7350, -2100, 20, 2, 20), 'far': (-6000, -2550, 60, 8, 150),
    'inside': (-5950, -3150, -60, 8, 165), 'top': (-6600, -1900, 700, 89, 270),
}


def run(shots, folder, first=6000, size='640x360', extra='', join=''):
    home = ROOT/'build/traintest'/folder
    if home.exists():
        shutil.rmtree(home)
    home.mkdir(parents=True)
    pk3 = home/f'{name}.pk3'
    with zipfile.ZipFile(package) as old, zipfile.ZipFile(pk3, 'w', zipfile.ZIP_DEFLATED) as new:
        for item in old.namelist():
            data = old.read(item)
            if item == f'maps/{name}.script':
                text = data.decode()
                assert text.count('charge\n{\n') == 1
                data = text.replace('charge\n{\n', 'charge\n{\n\tspawn\n\t{\n\t\twait %d\n\t\ttrigger game_manager destroyed\n'
                                    '\t\twait 25\n\t\talertentity coupler\n\t}\n' % (first-50)).encode()
            new.writestr(item, data)
    ingame.write_cfgs(home, name, [])
    lines = ['set ingame_go ""', 'set cg_draw2d 0', 'set g_scriptDebug 1', 'set g_doWarmup 0', 'set g_warmup 1',
             'set r_picmip 1', *([join, 'set com_maxfps 60', 'wait 400'] if join else []),
             'set com_maxfps 0', 'wait 60', 'map_restart 0', 'wait 30', extra, 'set fixedtime 50']
    now, last = 0, None
    for t, view, label in sorted(shots):
        at = round((first+t-LAG)/FRAME)
        x, y, z, pitch, yaw = view
        if view != last:
            lines += [f'wait {max((at-now)//2, 1)}', f'setviewpos {x} {y} {z} {pitch} {yaw} 0 1']
            now += max((at-now)//2, 1)
            last = view
        lines += [f'wait {max(at-now, 1)}', f'screenshotJPEG {label}']
        now = max(at, now+1)
    lines += ['wait 80', 'quit']
    (home/'legacy/ingame/shots.cfg').write_text('\n'.join(lines)+'\n')
    ingame.offscreen(name, etl, home, pk3, size, 550)
    log = re.sub(r'\x1b\[[0-9;]*m', '', (home/'client.log').read_text(errors='replace'))
    (home/'plain.log').write_text(log)
    return home, log


if __name__ == '__main__':
    shots, groups = [], {}
    for arg in sys.argv[1:]:
        key, _, span = arg.partition('=')
        a, b, step = map(int, re.match(r'(\d+)-(\d+)/(\d+)', span).groups())
        view = VIEWS.get(key) or tuple(map(float, key.split(',')))
        tag = re.sub(r'\W', '_', key)
        for t in range(a, b+1, step):
            shots.append((t, view, f'{tag}_{t:05d}'))
            groups.setdefault(tag, []).append(f'{tag}_{t:05d}')
    home, log = run(shots, '_'.join(groups)[:40])
    found = {p.stem: p for p in home.rglob('screenshots/*.jpg')}
    for tag, names in groups.items():
        images = [(n, Image.open(found[n]).convert('RGB')) for n in names if n in found]
        if not images:
            continue
        w, h = 480, 270
        sheet = Image.new('RGB', (w*4, h*-(-len(images)//4)))
        pen = ImageDraw.Draw(sheet)
        for i, (n, im) in enumerate(images):
            sheet.paste(im.resize((w, h)), (i % 4*w, i//4*h))
            pen.text((i % 4*w+6, i//4*h+4), n, fill='yellow')
        sheet.save(home/f'{tag}.jpg')
        print(home/f'{tag}.jpg', len(images))
    blast = max(int(m) for m in re.findall(r'(\d+) : \(runaway\) GScript Event: trigger start', log))
    drift = [int(t)-blast-int(label) for t, label in re.findall(r'(\d+) Wrote screenshots/\w+?_(\d{5})\.jpg', log)]
    print('shots off their label by', min(drift), 'to', max(drift), 'ms')
    for line in log.splitlines():
        if re.search(r'ERROR|WARNING.*(md3|sound|shader)|path_corner|couldn|can.t find|Maximum', line, re.I):
            print(line[:200])
