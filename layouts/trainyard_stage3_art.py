"""Painted images of the last stage: freight containers, arched windows, lift doors, the
radio set and roofing. The stock cargo pictures did not fit the boxes they were on
."""
from io import BytesIO

import numpy as np


def _noise(h, w, cells, seed):
    """Soft blotches that repeat at the edges, 0..1."""
    rng = np.random.default_rng(seed)
    out, total = np.zeros((h, w)), 0
    for k, n in enumerate(cells):
        g = rng.random((n, n))
        y, x = np.arange(h)*n/h, np.arange(w)*n/w
        i, j = y.astype(int), x.astype(int)
        f, q = (y-i)[:, None], (x-j)[None]
        f, q = f*f*(3-2*f), q*q*(3-2*q)
        p = lambda a, b: g[np.ix_((i+a) % n, (j+b) % n)]
        out += ((p(0, 0)*(1-f)+p(1, 0)*f)*(1-q)+(p(0, 1)*(1-f)+p(1, 1)*f)*q)/2**k
        total += .5**k
    return out/total


def _jpeg(a):
    from PIL import Image
    out = BytesIO()
    Image.fromarray(np.clip(a, 0, 255).astype('uint8')).save(out, 'JPEG', quality=93)
    return out.getvalue()


def _tint(shade, colour):
    return shade[..., None]*np.array(colour, float)


PAINTS = {'red': (112, 44, 34), 'blue': (44, 66, 88), 'green': (58, 76, 52), 'grey': (104, 104, 98)}
NAMES = {'red': 'NORDFRACHT', 'blue': 'HAFEN AG', 'green': 'OSTLINIE', 'grey': 'GUT 47'}


def _weather(a, seed, strength=1.0):
    """Rust from the edges and runs under it, dirt at the foot."""
    h, w = a.shape[:2]
    n = _noise(h, w, (6, 12, 24, 48), seed)
    y = np.linspace(0, 1, h)[:, None]
    edge = np.maximum(np.exp(-y*14), np.exp(-(1-y)*9))
    rust = np.clip((n+edge*.32*strength-.68)*7, 0, 1)
    runs = _noise(h, w, (3, 5), seed+1)*np.repeat(np.random.default_rng(seed+2).random((1, w)), h, 0)**5
    rust = np.clip(rust+runs*.55*strength*(1-y), 0, 1)[..., None]
    grit = _noise(h, w, (32, 64), seed+3)[..., None]
    a = a*(1-rust)+rust*np.array((92, 54, 32))*(.65+.6*grit)
    return a*(1-.38*np.clip((y-.8)*5, 0, 1)[..., None])*(.9+.2*grit)


def _ribs(h, w, n):
    """Upright corrugation: flat, slope, flat, slope."""
    x = (np.arange(w)*n/w) % 1
    s = np.select([x < .32, x < .5, x < .82], [1.0, .62, .82], 1.24)
    s = np.convolve(np.r_[s[-3:], s, s[:3]], np.ones(3)/3, 'same')[3:-3]
    return np.repeat(s[None], h, 0)


def container(paint, part):
    from PIL import Image, ImageDraw
    from trainyard_paint import lettering
    seed = sorted(PAINTS).index(paint)*10+len(part)
    w, h = (512 if part == 'side' else 256), 256
    if part == 'doors':
        x = np.arange(w)
        s = np.ones((h, w))
        for a in (0, 128):
            for y in range(12, 240, 58):
                s[y+4:y+48, a+10:a+118] = .84
                s[y+4:y+8, a+10:a+118], s[y+46:y+49, a+10:a+118] = .55, 1.25
        s[:, 126:130] = .2
        for a in (34, 92, 162, 220):
            s[4:252, a-3:a+3] = np.array((.6, 1.1, 1.5, 1.3, .9, .5))
            for y in (18, 126, 230):
                s[y:y+10, a-7:a+7] = .5
        for a in (34, 162):
            s[140:146, a:a+44], s[146:149, a:a+44] = 1.4, .4
    else:
        s = _ribs(h, w, 16 if part == 'side' else 8)
        s[:8], s[-9:] = 1.05, .8
    a = _tint(s, PAINTS[paint])
    if part == 'side':
        sheet = Image.new('L', (w, h))
        pen = ImageDraw.Draw(sheet)
        pen.text((w/2, 104), NAMES[paint], font=lettering(62), anchor='mm', fill=200)
        pen.text((w-20, 30), f'{seed+13}04 718', font=lettering(18), anchor='rm', fill=170)
        m = np.asarray(sheet, float)/255*(_noise(h, w, (16, 32, 64), seed+5) > .36)
        a = a*(1-m[..., None])+m[..., None]*_tint(s, (196, 188, 168))
    return _jpeg(_weather(a, seed+20))


def box_roof():
    s = _ribs(256, 256, 8)*.9
    return _jpeg(_weather(_tint(s, (84, 80, 74)), 77, 1.3))


def roof():
    """Corrugated iron, laid in overlapping sheets."""
    x = np.arange(256)*2*np.pi*16/256
    s = np.repeat((.95+.3*np.sin(x))[None], 256, 0)
    for y in (0, 128):
        s[y:y+4] *= .5
        s[y+4:y+7] *= 1.2
    a = _tint(s, (92, 88, 84))
    rust = np.clip((_noise(256, 256, (5, 10, 20, 40), 31)-.46)*5, 0, 1)[..., None]
    a = a*(1-rust*.8)+rust*.8*_tint(s, (104, 60, 36))
    return _jpeg(a*(.88+.24*_noise(256, 256, (64,), 5)[..., None]))


def slate():
    rng = np.random.default_rng(12)
    a = np.zeros((256, 256))
    for r in range(16):
        off = 16*(r % 2)
        for k in range(8):
            c = .8+.35*rng.random()
            xs = (np.arange(32)+k*32+off) % 256
            a[r*16:r*16+16, xs] = c
            a[r*16:r*16+16, xs[:1]] = .35
        a[r*16:r*16+2] *= .45
        a[r*16+13:r*16+16] *= 1.12
    return _jpeg(_tint(a, (66, 70, 80))*(.8+.4*_noise(256, 256, (8, 32, 64), 3)[..., None]))


def arch_window(seed, lit=False):
    """A tall iron casement for a round-headed opening, 256 by 384."""
    from PIL import Image, ImageDraw
    rng = np.random.default_rng(seed)
    w, h = 256, 384
    glass = Image.new('RGB', (w, h), '#10151b')
    pen = ImageDraw.Draw(glass)
    cols, rows = 4, 7
    for i in range(cols):
        for j in range(rows):
            x, y = i*w/cols, j*h/rows
            if lit:
                g = 190+int(rng.integers(-24, 24))
                c = (min(255, g+36), int(g*.87), int(g*.5)) if rng.random() > .12 else (70, 54, 34)
            else:
                g = int(rng.integers(26, 48))
                c = (g, int(g*1.12), int(g*1.38))
                if rng.random() < .13:
                    c = (7, 8, 10)
                elif rng.random() < .1:
                    c = (72, 62, 46)
            pen.rectangle((x, y, x+w/cols, y+h/rows), fill=c)
            if not lit and rng.random() < .55:
                k = rng.uniform(.2, .8)*w/cols
                pen.polygon([(x, y+h/rows), (x+k, y), (x+k+14, y), (x+14, y+h/rows)], fill=tuple(int(q*1.3) for q in c))
    a = np.asarray(glass, float)*(.82+.36*_noise(h, w, (6, 24, 64), seed)[..., None])
    frame = Image.new('L', (w, h))
    pen = ImageDraw.Draw(frame)
    for i in range(1, cols):
        pen.line((i*w/cols, 0, i*w/cols, h), fill=255, width=9 if i == 2 else 6)
    for j in range(1, rows):
        pen.line((0, j*h/rows, w, j*h/rows), fill=255, width=11 if j == 2 else 6)
    pen.rectangle((0, 0, w-1, h-1), outline=255, width=11)
    # The head's own rim: a half round, like the opening.
    pen.arc((5, 5, w-6, w-6), 180, 360, fill=255, width=11)
    m = np.asarray(frame, float)[..., None]/255
    iron = np.array((44, 46, 44))*(.8+.5*_noise(h, w, (32, 64), seed+9)[..., None])
    return _jpeg(a*(1-m)+iron*m)


def lift():
    """A pair of steel lift doors, their edges worn."""
    s = np.ones((256, 128))
    s *= 1+.12*np.sin(np.arange(128)*np.pi*4/128)[None]
    s[:, 62:66] = .15
    for x in (4, 58, 66, 120):
        s[:, x:x+3] *= .6
    for y in (22, 150):
        for x in (12, 74):
            s[y:y+84, x:x+42] *= .86
            s[y:y+2, x:x+42] *= .5
            s[y+82:y+84, x:x+42] *= 1.4
    return _jpeg(_weather(_tint(s, (108, 112, 110)), 41, .7))


def ammo(part):
    """Fitted olive-drab ammunition chest, with worn stencils and steel fittings."""
    from PIL import Image, ImageDraw
    from trainyard_paint import lettering
    w, h = (256 if part == 'end' else 512), 256
    sheet = Image.new('RGB', (w, h), '#565538')
    pen = ImageDraw.Draw(sheet)
    edge, glint, metal = '#292a21', '#94906b', '#605e4c'
    pen.rectangle((0, 0, w-1, h-1), outline=edge, width=5)
    pen.rectangle((5, 5, w-6, h-6), outline=glint, width=3)
    if part == 'lid':
        pen.rectangle((17, 15, w-18, h-16), outline='#45452e', width=4)
        for text, y, size in (('U.S. AMMO', 110, 67), ('CAL .30   •   LOT 47', 169, 24)):
            pen.text((w/2, y), text, font=lettering(size), anchor='mm', fill='#c4b383')
    else:
        pen.rectangle((0, 44, w, 53), fill=edge)
        pen.line((0, 42, w, 42), fill=glint, width=3)
        for x in (11, w-30):
            pen.rectangle((x, 6, x+18, 249), fill=metal, outline=edge, width=2)
            for y in (17, 67, 234):
                pen.ellipse((x+5, y-4, x+13, y+4), fill=glint, outline=edge)
        if part == 'case':
            for x in (86, w-86):
                pen.rectangle((x-20, 19, x+20, 106), fill=metal, outline=edge, width=4)
                pen.rectangle((x-13, 61, x+13, 92), fill=edge, outline=glint, width=4)
                pen.rectangle((x-17, 37, x+17, 49), fill=glint, outline=edge, width=2)
            pen.text((w/2, 157), 'M1   •   LOT 47', font=lettering(26), anchor='mm', fill='#ad9e74')
        else:
            pen.rounded_rectangle((56, 88, 200, 156), radius=16, outline=edge, width=14)
            pen.rectangle((50, 80, 206, 110), fill=metal, outline=edge, width=4)
    wear = _noise(h, w, (7, 17, 43), 180)
    grain = np.random.default_rng(42).normal(0, 8, (h, w))
    colour = np.asarray(sheet, float)*(.66+.68*wear[..., None])+grain[..., None]
    return _jpeg(_weather(colour, 183, .6))


def radio():
    """The front of the radio beacon: dials, a scope, switches and lamps."""
    from PIL import Image, ImageDraw
    from trainyard_paint import lettering
    sheet = Image.new('RGB', (512, 256), '#3a4238')
    pen = ImageDraw.Draw(sheet)
    for x0, x1 in ((6, 166), (174, 338), (346, 506)):
        pen.rectangle((x0, 6, x1, 250), fill='#454e41', outline='#1d211b', width=4)
        for x in (x0+10, x1-10):
            for y in (16, 240):
                pen.ellipse((x-4, y-4, x+4, y+4), fill='#8b8f80')
    for cx in (50, 122):
        for cy in (58, 128):
            pen.ellipse((cx-30, cy-30, cx+30, cy+30), fill='#d9cfa6', outline='#14160f', width=4)
            for k in range(9):
                t = np.pi*(1.15+k*.0875)
                pen.line((cx+22*np.cos(t), cy+22*np.sin(t), cx+27*np.cos(t), cy+27*np.sin(t)), fill='#20180c', width=2)
            t = np.pi*(1.3+.4*((cx+cy) % 7)/7)
            pen.line((cx, cy+6, cx+22*np.cos(t), cy+6+22*np.sin(t)), fill='#a02215', width=3)
    pen.ellipse((206, 26, 306, 126), fill='#0c1f14', outline='#14160f', width=6)
    pts = [(214+i, 76+22*np.sin(i*.21)*np.exp(-((i-42)/26)**2)) for i in range(84)]
    pen.line(pts, fill='#66ff9a', width=3)
    pen.rectangle((196, 144, 316, 178), fill='#191c16')
    pen.text((256, 161), 'FUNKFEUER', font=lettering(21), anchor='mm', fill='#e8d9a0')
    for i in range(5):
        x = 206+i*25
        pen.ellipse((x-7, 205, x+7, 219), fill=('#ff5030', '#ffc040', '#6bff70')[i % 3], outline='#101010', width=2)
    for i in range(4):
        for j in range(3):
            x, y = 372+i*36, 40+j*36
            pen.ellipse((x-12, y-12, x+12, y+12), fill='#22251e', outline='#0d0e0b', width=2)
            t = i*1.7+j
            pen.line((x, y, x+10*np.cos(t), y+10*np.sin(t)), fill='#d8d4c0', width=3)
    for y in range(158, 236, 11):
        pen.line((362, y, 490, y), fill='#161813', width=5)
    for i in range(4):
        x = 34+i*36
        pen.rectangle((x-5, 186, x+5, 214), fill='#15170f')
        pen.rectangle((x-4, 178+12*(i % 2), x+4, 194+12*(i % 2)), fill='#c9c4ae')
    a = np.asarray(sheet, float)
    return _jpeg(a*(.84+.3*_noise(256, 512, (8, 32, 64), 8)[..., None]))


def plaster():
    """Old render in the houses' colour, cracked, darker in patches."""
    n = _noise(512, 512, (4, 8, 16, 64), 21)
    a = _tint(.7+.5*n, (74, 69, 59))         # grey-brown: the pale one glared under lamps
    bare = np.clip((_noise(512, 512, (5, 11, 32), 22)-.69)*14, 0, 1)[..., None]
    y = np.arange(512)[:, None]
    x = (np.arange(512)[None]+16*((y//8) % 2)) % 32
    brick = np.where((y % 8 < 1) | (x < 1), .62, 1.0)
    a = a*(1-bare)+bare*_tint(brick*(.75+.4*_noise(512, 512, (32, 64), 23)), (92, 58, 46))
    return _jpeg(a)


def burlap():
    """Sacking, for sandbags."""
    y, x = np.mgrid[0:128, 0:128]
    weave = .86+.16*((x//2+y//2) % 2)+.08*np.sin(x*np.pi/8)
    return _jpeg(_tint(weave*(.7+.55*_noise(128, 128, (4, 16, 32), 61)), (108, 94, 68)))


def tiles():
    """A worn chequered floor."""
    y, x = np.mgrid[0:256, 0:256]
    dark = (x//32+y//32) % 2
    a = np.where(dark[..., None] == 1, np.array((58, 60, 58.)), np.array((112, 108, 96.)))
    a = a*np.where((x % 32 < 1) | (y % 32 < 1), .5, 1.0)[..., None]
    return _jpeg(a*(.66+.6*_noise(256, 256, (4, 16, 48), 62)[..., None]))


def lockgate():
    """Oak planks long under water: grey, split, green from below, with rows of bolts."""
    rng = np.random.default_rng(71)
    a = np.zeros((256, 256))
    for k in range(6):
        x0, x1 = round(k*256/6), round((k+1)*256/6)
        grain = np.convolve(np.r_[rng.random(x1-x0+6)], np.ones(3)/3, 'same')[3:-3]
        a[:, x0:x1] = (.7+.4*rng.random())*(.72+.5*grain)
        a[:, x0:x0+2] = .22
        a[:, x1-1:x1] *= .7
    a *= .7+.6*_noise(256, 256, (3, 24, 64), 72)
    out = _tint(a, (112, 98, 76))
    moss = np.clip((_noise(256, 256, (4, 9, 30), 73)-.5)*5, 0, 1)[..., None]
    out = out*(1-.7*moss)+.7*moss*_tint(.5+.6*a, (62, 80, 44))
    for y in (28, 156):
        for k in range(6):
            cy, cx = np.mgrid[0:256, 0:256]
            d = np.hypot(cy-y, cx-(k+.5)*256/6)
            out[d < 5] = (44, 36, 30)
            run = (abs(cx-(k+.5)*256/6) < 3) & (cy > y) & (cy < y+46)
            out[run] = out[run]*.6+np.array((84, 48, 26))*.4
    return _jpeg(out)


def lockstone():
    """Big worn blocks, stained and mossy in the joints."""
    rng = np.random.default_rng(81)
    a, joint = np.zeros((512, 512)), np.zeros((512, 512))
    for r in range(8):
        for k in range(4):
            xs = (np.arange(128)+k*128+64*(r % 2)) % 512
            a[r*64:r*64+64, xs] = .78+.36*rng.random()
            joint[r*64:r*64+64, xs[:3]] = 1
        joint[r*64:r*64+3] = 1
    a *= .62+.7*_noise(512, 512, (6, 20, 60, 120), 82)
    out = _tint(a, (112, 106, 94))
    wet = np.clip((_noise(512, 512, (3, 7), 83)-.42)*3, 0, 1)[..., None]
    out *= 1-.45*wet
    moss = np.clip((_noise(512, 512, (5, 16, 50), 84)+.3*joint-.6)*6, 0, 1)[..., None]
    out = out*(1-.75*moss)+.75*moss*_tint(.4+.7*a, (60, 78, 42))
    return _jpeg(out*(1-.62*joint[..., None]*(1-.6*moss)))


def castwall():
    """Concrete cast against boards: their seams, tie holes, pour lines and long wet streaks."""
    rng = np.random.default_rng(91)
    a = np.zeros((512, 512))
    for k in range(16):
        a[k*32:k*32+32] = .82+.16*rng.random()+.05*np.sin(np.arange(512)[None]*2*np.pi*rng.integers(5, 12)/512+k)
        a[k*32:k*32+2] *= .72
    a *= .66+.62*_noise(512, 512, (5, 18, 60, 128), 92)
    out = _tint(a, (88, 87, 81))
    y, x = np.mgrid[0:512, 0:512]
    streak = np.clip((_noise(512, 512, (24, 48), 93)[:1]-.5)*5, 0, 1)*(1-y/620)
    out *= (1-.38*streak)[..., None]
    for X in (0, 256):
        out[:, X:X+3] *= .5
        for Y in (80, 336):
            for d in (56, 200):
                hole = np.hypot(y-Y, x-X-d) < 6
                out[hole] *= .35
                run = (abs(x-X-d) < 3) & (y > Y) & (y < Y+70)
                out[run] = out[run]*.72+np.array((70, 44, 28))*.28
    return _jpeg(out)


def hoarding():
    """Steel plates with the last of their blue-green paint: riveted seams, a paler band, rust that runs down from every edge."""
    y, x = np.mgrid[0:512, 0:512]
    n = _noise(512, 512, (6, 20, 60), 101)
    out = _tint(.7+.5*n, (46, 63, 60))
    band = (y > 60) & (y < 116)
    out[band] = _tint(.7+.5*n, (112, 106, 88))[band]
    edge = np.minimum(np.minimum(x % 256, 255-x % 256), np.minimum(y, 511-y))
    rust = np.clip((_noise(512, 512, (7, 24, 70), 102)+.4*np.exp(-edge/26)+.16*_noise(1, 512, (30, 90), 104)-.62)*6, 0, 1)[..., None]
    out = out*(1-rust)+rust*_tint(.6+.6*_noise(512, 512, (40, 90), 103), (96, 54, 32))
    out[(x % 256 < 3) | (y < 3)] *= .4
    for X in (14, 242):
        d = np.hypot((x % 256)-X, (y % 32)-16)
        out[d < 4] *= 1.35
        out[(d >= 4) & (d < 5.5)] *= .6
    return _jpeg(out)


def silo():
    """Galvanised rings, dull, with dirt in the grooves and rust at the seams."""
    y, x = np.mgrid[0:256, 0:256]
    a = (.74+.26*np.sin(y*2*np.pi/16))*(.7+.5*_noise(256, 256, (4, 14, 50), 111))
    out = _tint(a, (124, 130, 134))
    rust = np.clip((_noise(256, 256, (5, 18, 40), 112)+.2*(x % 128 < 5)-.66)*6, 0, 1)[..., None]
    out = out*(1-rust)+rust*_tint(a, (112, 66, 40))
    out[x % 128 < 2] *= .55
    return _jpeg(out)


def cladding():
    """Tarred corrugated sheet, nearly black-green, some sheets newer than others."""
    rng = np.random.default_rng(121)
    y, x = np.mgrid[0:512, 0:512]
    sheet = rng.random((2, 4))[y//256, x//128]
    a = (.7+.3*np.sin(x*2*np.pi/32))*(.72+.34*sheet)*(.66+.6*_noise(512, 512, (5, 20, 70), 122))
    out = _tint(a, (66, 74, 66))
    out[(y % 256 < 4)] *= .5
    pale = np.clip((_noise(512, 512, (6, 26), 123)-.66)*6, 0, 1)[..., None]
    out = out*(1-.6*pale)+.6*pale*_tint(a, (104, 82, 60))
    return _jpeg(out)


BOARDS = [
    *((f'ammo_{p}', lambda part=p: ammo(part)) for p in ('case', 'lid', 'end')),
    ('castwall', castwall), ('hoarding', hoarding), ('silo', silo), ('cladding', cladding),
    ('lockgate', lockgate), ('lockstone', lockstone),
    *((f'box_{p}{s}', lambda p=p, q=q: container(p, q)) for p in PAINTS for s, q in (('', 'side'), ('_doors', 'doors'), ('_end', 'end'))),
    ('box_roof', box_roof), ('roof', roof), ('slate', slate), ('lift', lift), ('radio', radio), ('render', plaster), ('burlap', burlap), ('tiles', tiles),
    *((f'archwin_{k}', lambda i=i: arch_window(50+i)) for i, k in enumerate('abc')), ('archwin_lit', lambda: arch_window(60, True)),
]
# Sheet metal sounds like it underfoot.
METAL = ''.join(f'''
textures/ty_switch/{name}
{{
    qer_editorimage textures/ty_switch/{name}.jpg
    surfaceparm metalsteps
    {{
        map $lightmap
        rgbGen identity
    }}
    {{
        map textures/ty_switch/{name}.jpg
        blendFunc filter
        rgbGen identity
    }}
}}
''' for name in ('roof', 'box_roof', 'hoarding', 'silo', 'cladding'))
SHADERS = METAL+'''
textures/ty_switch/lampglow
{
    qer_editorimage textures/lights/light_m16.tga
    surfaceparm nomarks
    surfaceparm nolightmap
    {
        map $whiteimage
        rgbGen const ( 1 0.8 0.5 )
    }
}
textures/ty_switch/archwin_lit
{
    qer_editorimage textures/ty_switch/archwin_lit.jpg
    surfaceparm nomarks
    surfaceparm nolightmap
    {
        map textures/ty_switch/archwin_lit.jpg
        rgbGen identity
    }
}
'''
