"""Painted window textures for the trainyard: steel factory windows on one
opaque face, in place of the stitched glass, sill, head and mullion brushes.

Each painter returns JPEG bytes. The window fills the image edge to edge (its
steel frame is the outer border); sills and lintels are brushes. Seeded, so a
build is reproducible.
"""
from io import BytesIO

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


def _jpeg(img):
    data = BytesIO()
    # Full chroma resolution: halved, it fringed the dark frames beside bright panes with colour, worst in the glow
    # images.
    img.convert('RGB').save(data, 'JPEG', quality=95, subsampling=0)
    return data.getvalue()


def _grid(w, h, cols, rows, frame, bar):
    """Pane rectangles inside a steel frame with bars between panes."""
    inner_w = w-2*frame-(cols-1)*bar
    inner_h = h-2*frame-(rows-1)*bar
    panes = []
    for r in range(rows):
        for c in range(cols):
            x0 = frame+c*(bar+inner_w/cols)
            y0 = frame+r*(bar+inner_h/rows)
            panes.append((r, c, round(x0), round(y0), round(x0+inner_w/cols), round(y0+inner_h/rows)))
    return panes


def _steel(img, w, h, frame, bar, panes, colour=(42, 44, 43)):
    """The frame and bars, lit from above: a light top edge and a dark lower one."""
    pen = ImageDraw.Draw(img)
    pen.rectangle((0, 0, w-1, h-1), fill=colour)
    hi = tuple(min(255, c+26) for c in colour)
    lo = tuple(max(0, c-18) for c in colour)
    for r, c, x0, y0, x1, y1 in panes:
        pen.line((x0-1, y1, x1, y1), fill=hi)      # sill edge of the bar below a pane catches light
        pen.line((x0-1, y0-1, x1, y0-1), fill=lo)
    pen.rectangle((0, 0, w-1, h-1), outline=lo, width=2)


def _rust(img, rng, amount=0.12):
    a = np.asarray(img, dtype=float)
    h, w, _ = a.shape
    noise = rng.random((h//8+1, w//8+1))
    noise = np.kron(noise, np.ones((8, 8)))[:h, :w]
    noise = np.asarray(Image.fromarray((noise*255).astype('uint8')).filter(ImageFilter.GaussianBlur(6)), float)/255
    rust = np.array([88, 52, 30], float)
    m = np.clip((noise-0.55)*4, 0, 1)[..., None]*amount
    return Image.fromarray(np.clip(a*(1-m)+rust*m, 0, 255).astype('uint8'))


def factory(lit=False, cols=6, rows=4, size=(256, 192), seed=1, broken=2, blackout=0):
    """A steel lattice window (Sprossenfenster). Dark: night glass with a
    faint sky sheen, dirt and a couple of broken panes. Lit: warm panes with
    a few papered over for the blackout."""
    rng = np.random.default_rng(seed)
    w, h = size
    frame, bar = 9, 4
    img = Image.new('RGB', (w, h))
    panes = _grid(w, h, cols, rows, frame, bar)
    _steel(img, w, h, frame, bar, panes)
    a = np.asarray(img, dtype=float).copy()
    picks = rng.permutation(len(panes))
    broken_set = set(picks[:broken]) if not lit else set()
    dark_set = set(picks[broken:broken+blackout])
    yy, xx = np.mgrid[0:h, 0:w]
    for i, (r, c, x0, y0, x1, y1) in enumerate(panes):
        ph, pw = y1-y0, x1-x0
        t = (yy[y0:y1, x0:x1]-y0)/max(ph, 1)
        s = (xx[y0:y1, x0:x1]-x0)/max(pw, 1)
        if lit and i not in dark_set:
            k = 0.85+0.3*rng.random()
            top = np.array([236, 178, 92])*k
            bot = np.array([196, 120, 52])*k
            pane = top*(1-t[..., None])+bot*t[..., None]
            # A soft hot spot where the lamp inside hangs.
            glow = np.exp(-((s-0.5)**2*3+(t-0.35)**2*4))[..., None]
            pane = pane*(0.8+0.3*glow)
        elif i in dark_set:
            pane = np.zeros((ph, pw, 3))+np.array([30, 34, 44])*(0.9+0.2*rng.random())
        else:
            k = 0.8+0.45*rng.random()
            top = np.array([58, 68, 82])*k
            bot = np.array([26, 30, 36])*k
            pane = top*(1-t[..., None])+bot*t[..., None]
            # A diagonal sheen across the upper panes.
            sheen = np.clip(1-abs((s+t*0.6)-(0.9+0.3*rng.random()))*5, 0, 1)[..., None]
            pane = pane+sheen*np.array([22, 26, 30])*(1-r/rows)
        # Dirt in the lower corners and streaks down the glass.
        dirt = np.clip(t-0.55, 0, 1)*0.5+np.clip(0.12-np.minimum(s, 1-s), 0, 1)*2
        pane = pane*(1-0.35*dirt[..., None])+np.array([60, 52, 40])*0.35*dirt[..., None]
        a[y0:y1, x0:x1] = pane
        if i in broken_set:
            # A hole with shards left in the putty.
            hole = Image.new('L', (pw, ph), 0)
            pen = ImageDraw.Draw(hole)
            cx, cy = pw*(0.35+0.3*rng.random()), ph*(0.35+0.3*rng.random())
            pts = []
            for k in range(11):
                ang = k/11*2*np.pi+rng.random()*0.3
                rad = (0.25+0.35*rng.random())*min(pw, ph)*(1.1 if k % 2 else 0.6)
                pts.append((cx+rad*np.cos(ang), cy+rad*np.sin(ang)))
            pen.polygon(pts, fill=255)
            m = np.asarray(hole, float)[..., None]/255
            a[y0:y1, x0:x1] = a[y0:y1, x0:x1]*(1-m)+np.array([6, 7, 9])*m
    img = Image.fromarray(np.clip(a, 0, 255).astype('uint8'))
    return _jpeg(_rust(img, rng))


def factory_glow(**keys):
    """The lit window's additive stage: only the bright panes, the frame black."""
    raw = Image.open(BytesIO(factory(lit=True, **keys))).convert('RGB')
    a = np.asarray(raw, float)
    lum = a.mean(axis=2, keepdims=True)
    a = a*np.clip((lum-70)/120, 0, 1)*0.55
    return _jpeg(Image.fromarray(a.astype('uint8')))


def boarded(size=(256, 192), seed=3):
    """Planks nailed across a dark, broken window."""
    rng = np.random.default_rng(seed)
    w, h = size
    img = Image.open(BytesIO(factory(size=size, seed=seed, broken=5))).convert('RGB')
    pen = ImageDraw.Draw(img)
    for k in range(4):
        y = int(h*(0.12+0.22*k+0.04*rng.random()))
        tilt = int((rng.random()-0.5)*h*0.12)
        th = int(h*0.13)
        tone = 88+int(rng.random()*30)
        col = (tone, int(tone*0.78), int(tone*0.55))
        pen.polygon([(-4, y), (w+4, y+tilt), (w+4, y+tilt+th), (-4, y+th)], fill=col)
        pen.line([(-4, y+th), (w+4, y+tilt+th)], fill=(40, 30, 22), width=2)
        for x in (int(w*0.06), int(w*0.94)):
            yy = y+th//2+int(tilt*x/w)
            pen.ellipse((x-3, yy-3, x+3, yy+3), fill=(35, 33, 30))
    a = np.asarray(img, float)
    grain = rng.random((h, w, 1))*18-9
    return _jpeg(Image.fromarray(np.clip(a+grain, 0, 255).astype('uint8')))


def sash(lit=False, size=(192, 256), seed=5, paint=(64, 78, 62), curtain=True, rows=None):
    """A painted timber window for offices and houses: two casements of
    panes (three tall, two in a landscape window) over a transom, chipped
    paint, curtains behind."""
    rng = np.random.default_rng(seed)
    w, h = size
    img = Image.new('RGB', (w, h), paint)
    pen = ImageDraw.Draw(img)
    frame, bar = 12, 6
    transom = int(h*0.28)
    rects = [(frame, frame, w-frame, transom-bar//2)]
    half = (w-2*frame-bar)//2
    for c in range(2):
        x0 = frame+c*(half+bar)
        rows = rows or (3 if h >= w else 2)
        ph = (h-frame-(transom+bar//2)-(rows-1)*bar)/rows
        for r in range(rows):
            y0 = transom+bar//2+r*(ph+bar)
            rects.append((x0, round(y0), x0+half, round(y0+ph)))
    a = np.asarray(img, float).copy()
    yy, xx = np.mgrid[0:h, 0:w]
    for i, (x0, y0, x1, y1) in enumerate(rects):
        t = (yy[y0:y1, x0:x1]-y0)/max(y1-y0, 1)
        s = (xx[y0:y1, x0:x1]-x0)/max(x1-x0, 1)
        if lit:
            base = np.array([232, 186, 120])*(0.85+0.2*rng.random())
            pane = base*(1-0.25*t[..., None])
        else:
            base = np.array([48, 54, 62])*(0.85+0.3*rng.random())
            pane = base*(1.15-0.45*t[..., None])
            sheen = np.clip(1-abs((s+t*0.5)-0.8)*6, 0, 1)[..., None]
            pane = pane+sheen*np.array([20, 22, 26])
        if curtain and i > 0:
            # Drawn curtains at the outer edges of each casement.
            side = s if (i-1)//3 == 0 else 1-s
            fold = (np.sin(side*40)*0.5+0.5)*0.25+0.75
            cur = np.array([150, 120, 96] if lit else [52, 44, 40])[None, None, :]*fold[..., None]
            m = (side < 0.32)[..., None]
            pane = np.where(m, cur, pane)
        a[y0:y1, x0:x1] = pane
    img = Image.fromarray(np.clip(a, 0, 255).astype('uint8'))
    pen = ImageDraw.Draw(img)
    hi = tuple(min(255, c+40) for c in paint)
    for x0, y0, x1, y1 in rects:
        pen.line((x0-1, y1, x1, y1), fill=hi, width=2)
    # Chipped paint: grey timber showing through.
    for _ in range(60):
        x, y = rng.integers(0, w), rng.integers(0, h)
        if any(x0 <= x < x1 and y0 <= y < y1 for x0, y0, x1, y1 in rects):
            continue
        r = rng.integers(1, 4)
        pen.ellipse((x-r, y-r, x+r, y+r), fill=(96, 90, 80))
    pen.rectangle((0, 0, w-1, h-1), outline=tuple(max(0, c-25) for c in paint), width=3)
    return _jpeg(img)


def sash_glow(**keys):
    keys.pop('lit', None)
    raw = Image.open(BytesIO(sash(lit=True, **keys))).convert('RGB')
    a = np.asarray(raw, float)
    lum = a.mean(axis=2, keepdims=True)
    return _jpeg(Image.fromarray((a*np.clip((lum-90)/110, 0, 1)*0.5).astype('uint8')))
