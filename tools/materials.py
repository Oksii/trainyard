"""Inventory surfaces actually drawn by ET BSPs and preview their source images."""
import argparse
import csv
import html
import io
from pathlib import Path
import re
import struct
from collections import Counter
from zipfile import ZipFile

from PIL import Image

DEFAULT = ['pak0', 'missile_b3_sp', 'etl_adlernest_v4', 'sos_secret_weapon', 'etl_supply_v14']
STOCK = ['pak0', 'pak1', 'pak2']


def surfaces(data):
    def lump(number, stride):
        start, length = struct.unpack_from('<ii', data, 8+8*number)
        assert length % stride == 0
        return range(start, start+length, stride)
    if data[:4] != b'IBSP':
        raise ValueError('Expected an ET BSP')
    names = [data[i:i+64].split(b'\0')[0].decode('latin1') for i in lump(1, 72)]
    return Counter(names[struct.unpack_from('<i', data, i)[0]] for i in lump(13, 104))


def index(pak, images, shaders):
    for path in pak.namelist():
        key = path.lower()
        if key.endswith(('.tga', '.jpg', '.png')):
            images[key.rsplit('.', 1)[0]] = pak, path
        elif key.startswith('scripts/') and key.endswith('.shader'):
            source = re.sub(r'//[^\n]*|/\*.*?\*/', '', pak.read(path).decode('latin1'), flags=re.S)
            for name, body in re.findall(r'([^\s{}]+)\s*\{((?:[^{}]|\{[^{}]*\})*)\}', source):
                refs = re.findall(r'(?im)^\s*(?:qer_editorimage|map|clampmap)\s+([^\s{}$]+)', body)
                shaders[name.lower()] = [re.sub(r'\.(jpg|tga|png)$', '', r.lower()) for r in refs]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--etmain', type=Path, default=Path.home()/'Games/ETLegacy-dev/etmain')
    parser.add_argument('--out', type=Path, default=Path('build/materials'))
    parser.add_argument('paks', nargs='*', default=DEFAULT)
    args = parser.parse_args()
    out = args.out
    (out/'images').mkdir(parents=True, exist_ok=True)
    stock, definitions, thumbs = {}, {}, {}
    for stem in STOCK:
        index(ZipFile(args.etmain/f'{stem}.pk3'), stock, definitions)
    rows = []
    for stem in args.paks:
        images, shaders = stock.copy(), definitions.copy()
        with ZipFile(args.etmain/f'{stem}.pk3') as pak:
            if stem not in STOCK:
                index(pak, images, shaders)
            for path in pak.namelist():
                if not path.lower().endswith('.bsp'):
                    continue
                name = Path(path).stem
                for material, count in surfaces(pak.read(path)).most_common():
                    key = material.lower()
                    candidates = shaders.get(key, []) + [key]
                    ref = next((images[k] for k in candidates if k in images), None)
                    source = texture = size = thumb = ''
                    if ref:
                        archive, texture = ref
                        source = Path(archive.filename).stem
                        if ref not in thumbs:
                            with Image.open(io.BytesIO(archive.read(texture))) as im:
                                size = '%dx%d' % im.size
                                im.thumbnail((180, 118))
                                thumb = f'images/{len(thumbs)}.jpg'
                                im.convert('RGB').save(out/thumb, quality=88)
                                thumbs[ref] = size, thumb
                        size, thumb = thumbs[ref]
                    rows.append((name, material, count, source, texture, size, thumb))
    with (out/'materials.tsv').open('w') as f:
        writer = csv.writer(f, delimiter='\t')
        writer.writerow(['map', 'shader', 'surfaces', 'source', 'image', 'size', 'preview'])
        writer.writerows(rows)
    with (out/'index.html').open('w') as f:
        print("""<!doctype html><meta charset=utf-8><title>ET material library</title>
<style>body{background:#182022;color:#e3e7dd;font:14px system-ui;margin:2em}
header{position:sticky;top:0;background:#182022;padding:1em 0}input{width:50%;padding:.7em}
main{display:grid;grid-template-columns:repeat(auto-fill,minmax(218px,1fr));gap:10px}
article{background:#293437;padding:12px;overflow-wrap:anywhere}img{width:100%;height:118px;object-fit:contain}
small{color:#afc6be}b{color:#edc681}</style>
<header>ET materials &nbsp; <input type=search placeholder="Filter by map, shader, archive or filename" oninput="
let words=this.value.toLowerCase().split(/ +/);
for(let a of document.querySelectorAll('article'))a.hidden=!words.every(w=>a.textContent.toLowerCase().includes(w))"></header><main>""", file=f)
        for row in rows:
            name, material, count, source, texture, size, thumb = map(lambda s: html.escape(str(s)), row)
            if thumb:
                print(f'<article><img loading=lazy src="{thumb}"><br><b>{name}</b> · {count} surfaces<br>'
                      f'{material}<br><small>{source} · {size}<br>{texture}</small></article>', file=f)
        print('</main>', file=f)
    print(f'{len(rows)} map/material pairs, {len(thumbs)} previews in {out}')


if __name__ == '__main__':
    main()
