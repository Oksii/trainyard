"""Draw the Trainyard signs and chipped paint stencils."""
from io import BytesIO

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from PIL import ImageFilter


def stencil(name):
    canvas = Image.new('RGBA', (512, 256))
    draw = ImageDraw.Draw(canvas)
    chalk, blue, ember, ink = '#c2b497', '#43858b', '#c66132', '#192b35'
    brass = '#dbad55'
    clear = (0, 0, 0, 0)
    poly = draw.polygon

    def fish(x,y,s,paint):
        def points(p):
            return [(x+u*s,y+v*s) for u,v in p]
        poly(points([(-49,-19),(-24,-4),(0,-16),(21,-12),(41,0),
                     (10,12),(-8,10),(-24,4),(-47,17),(-42,0)]),paint)
        draw.ellipse(points([(17,-6),(23,0)]),ink)

    if name in ('north','south'):
        text = 'N  04' if name == 'north' else 'S  06'
        draw.text((256,130),text,font=lettering(105),anchor='mm',fill=chalk)
        for x in (20,415):
            for i in range(3):
                x0 = x+i*24
                poly([(x0,159),(x0+22,97),(x0+36,97),(x0+14,159)],brass)
    elif name == 'dive':
        draw.ellipse((214,19,385,190),ember)
        # Folded wing, white throat, eye stripe and the long bill.
        poly([(78,22),(182,48),(250,82),(170,14),(241,38),(302,98),
              (359,115),(380,148),(478,209),(363,168),(311,157),
              (283,179),(221,161),(107,92),(48,41),(150,82)],ink)
        poly([(94,33),(200,63),(262,101),(166,73)],blue)
        poly([(91,67),(223,116),(300,148),(222,149)],blue)
        poly([(187,25),(237,45),(289,98)],chalk)
        poly([(256,85),(350,118),(371,140),(322,137)],blue)
        poly([(281,126),(329,153),(288,166),(247,154),(288,155)],chalk)
        poly([(119,113),(189,151),(104,135),(74,120),(145,134)],ink)
        draw.ellipse((342,137,352,147),chalk)
        fish(325,209,.94,chalk)
    else:
        draw.ellipse((152,20,363,231),blue)
        for x,y,s,col in [(125,145,1.35,ink),(225,75,1.13,chalk),(365,114,2.4,ink),
                          (256,152,1.18,ember),(389,173,.67,chalk),(89,92,.64,ember)]:
            fish(x,y,s,col)
    for x,y,l in [(35,199,220),(118,221,310),(208,237,126),(382,214,76)]:
        poly([(x,y),(x+l*.42,y-5),(x+l,y),(x+l*.25,y+3)],chalk)
    # Pinholes, larger bare patches and runs down the wall.
    rng = np.random.default_rng(42)
    for _ in range(110):
        x,y = int(rng.integers(512)),int(rng.integers(229))
        draw.line((x,y,x,y+int(rng.integers(5,25))),canvas.getpixel((x,y)))
    for _ in range(790):
        x,y = int(rng.integers(512)),int(rng.integers(256))
        draw.ellipse((x,y,x+int(rng.integers(1,6)),y+2),clear)
    pixels = np.array(canvas)
    pixels[rng.random((256,512)) < .105,3] = 0
    data = BytesIO()
    Image.fromarray(pixels).save(data,'TGA')
    return data.getvalue()


def lettering(size):
    try:
        return ImageFont.truetype('DejaVuSansCondensed-Bold.ttf',size)
    except OSError:
        return ImageFont.load_default(size=size)


def build_gate(side=False):
    # A pliers silhouette with yellow handles, readable before entering the trigger.
    sheet = Image.new('RGB',(512,256),'#182726')
    pen = ImageDraw.Draw(sheet)
    yellow, white = '#ffc740', '#fff0d3'
    pen.rectangle((5,5,506,250),outline=yellow,width=9)
    for x in (25,487):
        for y in (25,231):
            pen.ellipse((x-5,y-5,x+5,y+5),fill='#b5b39a')
    for s in (-1,1):
        pen.line([(104+s*48,205),(104+s*32,155),(104,110)],fill=yellow,width=24,joint='curve')
        pen.polygon([(104,125),(104-s*42,89),(104-s*30,42),
                     (104-s*10,82),(104+s*13,103)],fill=white)
    pen.ellipse((80,87,128,135),fill=white)
    pen.ellipse((95,102,113,120),fill='#373731')
    for title,y,size,ink in [('REPAIR' if side else 'BUILD',80,70 if side else 84,yellow),('SIDE GATE' if side else 'EAST GATE',154,50,white)]:
        pen.text((320,y),title,font=lettering(size),anchor='mm',fill=ink)
    pen.polygon([(197,195),(445,195),(445,208),(350,208),(322,231),(294,208),(197,208)],fill=yellow)
    data = BytesIO()
    sheet.save(data,'JPEG',quality=95)
    return data.getvalue()


def panel_burnt():
    """The East Gate's control after a blast: soot, empty gauges, torn cables."""
    rng = np.random.default_rng(26)
    sheet = Image.new('RGB',(256,128),'#2a2521')
    pen = ImageDraw.Draw(sheet)
    pen.rectangle((6,6,249,121),fill='#38302a',outline='#15110f',width=3)
    for x,y,r in ((150,34,17),(192,34,17),(171,70,12)):
        pen.ellipse((x-r,y-r,x+r,y+r),fill='#0a0908',outline='#6b5c4c',width=3)
        a = rng.uniform(0,6)
        pen.polygon([(x,y),(x+r*.8*np.cos(a),y+r*.8*np.sin(a)),(x+r*.8*np.cos(a+.7),y+r*.8*np.sin(a+.7))],fill='#8d8a80')
    for k in range(9):
        for y in (24,46):
            pen.rectangle((20+k*11,y,26+k*11,y+11),fill='#0d0b0a' if rng.random() < .6 else '#5b4c3d')
    pen.polygon([(24,70),(74,64),(118,78),(104,112),(60,106),(30,114)],fill='#070606',outline='#5e4f41')
    for colour in ('#7c2f22','#3f4c4d','#8a6b32','#2e2a28','#7c2f22'):
        x,y = rng.uniform(40,100),rng.uniform(74,90)
        line = [(x,y)]
        for _ in range(4):
            x,y = x+rng.uniform(-13,16),y+rng.uniform(4,12)
            line.append((x,y))
        pen.line(line,fill=colour,width=3,joint='curve')
    y,x = np.mgrid[:128,:256]
    soot = np.exp(-((x-90)/70)**2-((y-80)/46)**2)
    pixels = np.asarray(sheet,float)*(1-.72*soot)[...,None]*rng.normal(1,.09,(128,256,1))
    data = BytesIO()
    Image.fromarray(pixels.clip(0,255).astype('uint8')).save(data,'JPEG',quality=93)
    return data.getvalue()


def defend_icon(what):
    """What the Axis see on the command map where the Allies see dynamite or a building site: the thing itself, in the muted
    colours and with the soft shadow of the stock icons, and no larger than it has to be."""
    S = 4
    sheet = Image.new('RGBA',(128*S,128*S))
    pen = ImageDraw.Draw(sheet)
    ink = '#0d0c0a'
    def box(a,b,c,d,fill,edge=2):
        pen.rectangle((a*S,b*S,c*S,d*S),fill=fill,outline=ink,width=edge*S)
    def disc(x,y,r,fill,edge=2):
        pen.ellipse(((x-r)*S,(y-r)*S,(x+r)*S,(y+r)*S),fill=fill,outline=ink,width=edge*S)
    if what == 'carriage':                                # a goods wagon from the side: roof, sliding door, two axles
        box(26,78,102,85,'#2c2a27')
        for x in (43,85):
            disc(x,88,10,'#4b4a47',3)
            disc(x,88,3,'#8b8982',1)
        box(28,42,100,79,'#6f4a34',3)
        for x in range(36,100,8):
            pen.line((x*S,45*S,x*S,76*S),fill='#4d3223',width=S)
        box(51,42,77,79,'#8a6146',3)
        pen.line((53*S,76*S,75*S,45*S),fill='#4d3223',width=2*S)
        pen.polygon([(24*S,43*S),(32*S,34*S),(96*S,34*S),(104*S,43*S)],fill='#8d8a82',outline=ink,width=2*S)
    elif what == 'switch':                                # the lever frame: three levers on a plinth
        for x,lean,knob in ((46,-10,'#9b2f22'),(64,3,'#8f8b80'),(82,12,'#8f8b80')):
            pen.line((x*S,80*S,(x+lean)*S,38*S),fill=ink,width=9*S)
            pen.line((x*S,80*S,(x+lean)*S,38*S),fill='#a39f94',width=5*S)
            disc(x+lean,36,7,knob)
        box(32,74,96,92,'#5b5a54',3)
        box(28,90,100,98,'#3a3934',3)
    elif what == 'generator':                             # an engine block with its flywheel and exhaust
        box(76,32,84,54,'#4a4843')
        box(48,50,98,84,'#6b6a4d',3)
        for x in range(58,96,8):
            pen.line((x*S,56*S,x*S,76*S),fill='#3b3a2a',width=3*S)
        disc(44,68,19,'#55534c',3)
        disc(44,68,7,'#98958a')
        box(30,86,102,94,'#33322d',3)
    else:                                                 # a field radio with its aerial
        pen.line((82*S,54*S,92*S,24*S),fill=ink,width=6*S)
        pen.line((82*S,54*S,92*S,24*S),fill='#a8a69c',width=3*S)
        box(32,52,96,96,'#59604c',3)
        disc(50,74,13,'#2b2d26',3)
        for r in (4,8):
            pen.ellipse(((50-r)*S,(74-r)*S,(50+r)*S,(74+r)*S),outline='#6d7162',width=S)
        box(68,60,90,71,'#c9b983')
        for x in (73,85):
            disc(x,83,5,'#a8a69c')
    shade = Image.new('RGBA',sheet.size)
    shade.putalpha(sheet.getchannel('A').point(lambda v: v*7//10))
    out = Image.new('RGBA',sheet.size)
    out.alpha_composite(shade.filter(ImageFilter.GaussianBlur(4*S)),(3*S,4*S))
    out.alpha_composite(sheet)
    data = BytesIO()
    out.resize((128,128),Image.LANCZOS).save(data,'TGA')
    return data.getvalue()


def icon_shader(name,image=None,size=1):
    """As the engine's own limbo icons. `size` shrinks the picture about its middle."""
    k = 1/size
    shrink = f'tcMod transform {k:.3f} 0 0 {k:.3f} {(1-k)/2:.3f} {(1-k)/2:.3f}' if size != 1 else ''
    return f"""
{name}
{{
    nopicmip
    nocompress
    nomipmaps
    {{
        {'clampmap' if size != 1 else 'map'} {image or name}.tga
        {shrink}
        depthFunc equal
        blendfunc blend
        rgbGen vertex
        alphaGen vertex
    }}
}}
"""


def departures():
    """Night freight timetable with an enamel face and brass clock bezel."""
    from math import cos, sin, tau
    sheet = Image.new('RGB', (512,256), '#203031')
    pen = ImageDraw.Draw(sheet)
    ivory, brass = '#eee2bd', '#c19b54'
    def label(x,y,s,size,colour=ivory):
        pen.text((x,y),s,font=lettering(size),fill=colour,anchor='lm')
    pen.rectangle((3,3,508,252),outline=brass,width=4)
    pen.rectangle((10,10,501,245),outline=brass)
    label(26,38,'A B F A H R T',39)
    pen.line((22,66,356,66),fill=brass,width=3)
    for i,(time,city,bay) in enumerate([('21.15','BREMEN','3'),('22.40','HAMBURG','2'),
                                        ('23.20','KASSEL','5'),('00.35','BERLIN','1')]):
        y=90+41*i
        pen.rectangle((22,y-18,354,y+17),fill='#142123' if i%2 else '#314043')
        label(31,y,time,27,ivory)
        label(143,y,city,25)
        label(324,y,bay,27,brass)
    cx,cy=430,116
    for r,col in ((63,brass),(58,'#151c1c'),(53,ivory)):
        pen.ellipse((cx-r,cy-r,cx+r,cy+r),fill=col)
    def hand(i,r):
        return cx+r*sin(i*tau/60), cy-r*cos(i*tau/60)
    for i in range(60):
        pen.line([hand(i,39 if i%5==0 else 47),hand(i,51)],fill='#181c1d',width=4 if i%5==0 else 1)
    for i,r,w in [(56,28,7),(15,42,4)]:
        pen.line([(cx,cy),hand(i,r)],fill='#181c1d',width=w)
    label(385,209,'NACHT',24,brass)
    grit = np.random.default_rng(23).normal(0,7,(256,512,1))
    out = BytesIO()
    Image.fromarray(np.clip(np.asarray(sheet)+grit,0,255).astype('uint8')).save(out,'JPEG',quality=94)
    return out.getvalue()


def carriage():
    sheet = Image.new('RGB', (512,256), '#232727')
    pen = ImageDraw.Draw(sheet)
    pen.rectangle((6,6,505,249),outline='#ffca50',width=9)
    pen.text((256,65),'CARRIAGE',font=lettering(77),anchor='mm',fill='#fff0c8')
    pen.text((256,143),'PLANT INSIDE',font=lettering(54),anchor='mm',fill='#ffca50')
    pen.polygon([(174,183),(338,183),(256,230)],fill='#ffca50')
    out = BytesIO()
    sheet.save(out,'JPEG',quality=95)
    return out.getvalue()


def turf(dirt, grass, size=2048, seed=7):
    """The terrain's patchy grass over dirt as one seamless image for plain
    brushes: the same two textures at the terrain's scale, mixed by a soft,
    tiling noise mask with blotches about as large as the terrain's."""
    from PIL import Image
    rng = np.random.default_rng(seed)
    def tiled(data):
        image = np.asarray(Image.open(BytesIO(data)).convert('RGB'),dtype=np.float32)
        n = size//image.shape[0]
        return np.tile(image,(n,n,1))
    low, high = tiled(dirt), tiled(grass)
    # Periodic noise from a band of whole-number frequencies.
    k = np.fft.fftfreq(size)*size
    r = np.hypot(*np.meshgrid(k,k))
    spectrum = (rng.normal(size=(size,size))+1j*rng.normal(size=(size,size)))*((r >= 3) & (r <= 11))/np.maximum(r,1)
    noise = np.fft.ifft2(spectrum).real
    noise = (noise-noise.mean())/noise.std()
    fine = np.fft.ifft2((rng.normal(size=(size,size))+1j*rng.normal(size=(size,size)))*((r >= 20) & (r <= 60))).real
    noise += .35*fine/fine.std()
    cut = np.quantile(noise,.64)
    mask = np.clip((noise-cut)/.45,0,1)[...,None]
    mask = mask*mask*(3-2*mask)
    image = high*(1-mask)+low*mask
    out = BytesIO()
    Image.fromarray(np.clip(image,0,255).astype(np.uint8)).save(out,'JPEG',quality=88)
    return out.getvalue()


# What the main tracks can lie in: the stock texture that fills most of it, the one that shows through in patches, and
# the brightness each is brought to, so none glares beside the grass.
TRACKBEDS = {
    'gravel': ('desert_sd/road_dirty_gravel', 'temperate_sd/dirt3', 47, 30),
    'grey': ('temperate_sd/dirt_m03icmp_brown', 'desert_sd/road_dirty_gravel', 40, 44),
    'dirt': ('temperate_sd/dirt3', 'desert_sd/road_dirty_gravel', 38, 42),
    'mud': ('temperate_sd/dirt3', 'temperate_sd/dirt_m03icmp_brown', 27, 20),
}


def trackbed(read, kind='gravel'):
    """The track bed as one seamless image; read(name) gives a stock image."""
    main, patches, bright, dim = TRACKBEDS[kind]
    def toned(name, mean):
        image = np.asarray(Image.open(BytesIO(read(name))).convert('RGB').resize((512,512)),dtype=np.float32)
        data = BytesIO()
        Image.fromarray(np.clip(image*mean/image.mean(),0,255).astype(np.uint8)).save(data,'PNG')
        return data.getvalue()
    return turf(toned(patches,dim), toned(main,bright), seed=12)


def verge(turf_image, side='n'):
    """Grass creeping over the edge of the track bed: whole along the top of
    the strip, ragged tufts and gaps toward the bottom, or the other way up for
    the south edge. Tiles sideways."""
    rng = np.random.default_rng(9)
    w,h = 1024,64
    image = np.asarray(Image.open(BytesIO(turf_image)).convert('RGB'))[:h,:w]
    x = np.arange(w)
    reach = sum(a*np.sin(tau_k*x*2*np.pi/w+rng.uniform(0,6.28)) for tau_k,a in
                [(2,6),(5,6),(11,5),(23,4),(61,4),(127,3)])+30
    blades = rng.integers(-5,6,size=w)
    y = np.arange(h)[:,None]
    alpha = np.where(y < np.clip(reach+blades,6,h-3)[None,:],255,0).astype(np.uint8)
    data = BytesIO()
    strip = np.dstack([image,alpha])
    # 'w' is whole along its left side.
    strip = {'n': strip, 's': strip[::-1], 'w': strip.transpose(1,0,2)}[side].copy()
    Image.fromarray(strip).save(data,'TGA')
    return data.getvalue()


def gibhub(assets):
    """The gibhub.gg logo and address as worn paint on brick."""
    rng = np.random.default_rng(21)
    canvas = Image.new('RGBA',(1024,256))
    icon = Image.open(assets/'gibhub_icon.png').convert('RGBA').resize((236,236),Image.LANCZOS)
    canvas.alpha_composite(icon,(8,10))
    word = Image.open(assets/'gibhub_wordmark.png').convert('RGBA')
    word = word.crop(word.getbbox())
    # ".gg" in the wordmark's own letters: its g again, in white.
    cell = np.asarray(word)
    columns = np.flatnonzero(cell[...,3].max(axis=0) > 0)
    first = columns[:np.flatnonzero(np.diff(columns) > 1)[0]+1]
    g = word.crop((int(first[0]),0,int(first[-1])+1,word.height))
    white = np.asarray(g).copy()
    white[...,:3] = 255
    g = Image.fromarray(white)
    dot = max(8,word.height//7)
    gap = word.height//12
    full = Image.new('RGBA',(word.width+gap*4+dot+2*g.width,word.height))
    full.alpha_composite(word,(0,0))
    baseline = np.flatnonzero(cell[:,-g.width//2:,3].max(axis=1) > 0)[-1]+1
    x = word.width+gap
    ImageDraw.Draw(full).rectangle((x,baseline-dot,x+dot-1,baseline-1),fill='#ffffff')
    x += dot+gap
    full.alpha_composite(g,(x,0))
    full.alpha_composite(g,(x+g.width+gap,0))
    scale = min(750/full.width,200/full.height)
    full = full.resize((int(full.width*scale),int(full.height*scale)),Image.NEAREST)
    canvas.alpha_composite(full,(258,(256-full.height)//2+8))
    pixels = np.array(canvas)
    # Weathered: duller than fresh paint, pinholes and a few bare runs.
    pixels[...,:3] = (pixels[...,:3]*.72).astype(np.uint8)
    pixels[rng.random((256,1024)) < .05,3] = 0
    for _ in range(260):
        x,y = int(rng.integers(1020)),int(rng.integers(250))
        pixels[y:y+int(rng.integers(1,4)),x:x+int(rng.integers(1,6)),3] = 0
    pixels[...,3] = np.where(pixels[...,3] > 127,255,0)
    data = BytesIO()
    Image.fromarray(pixels).save(data,'TGA')
    return data.getvalue()


def chalk_cat():
    """Chalk on black, for an additive blend: a cat in an engine driver's
    cap waving from a tiny engine, a heart and a fish."""
    import random
    from PIL import ImageFilter
    rng = random.Random(8)
    sheet = Image.new('L',(256,256),0)
    pen = ImageDraw.Draw(sheet)
    def line(points, width=4):
        pts = [(x+rng.uniform(-1,1),y+rng.uniform(-1,1)) for x,y in points]
        pen.line(pts,fill=rng.randint(180,225),width=width,joint='curve')
    def arc(cx,cy,rx,ry,a,b,width=4):
        line([(cx+rx*np.cos(np.radians(a+(b-a)*i/18)),cy+ry*np.sin(np.radians(a+(b-a)*i/18))) for i in range(19)],width)
    # Head, ears, face.
    arc(112,96,40,33,0,360)
    for s in (-1,1):
        line([(112+s*37,82),(112+s*35,48),(112+s*14,65)])
        pen.ellipse((112+s*15-4,88,112+s*15+4,99),fill=225)
        for dy in (-3,4,11):
            line([(112+s*22,106+dy*.5),(112+s*56,103+dy*1.4)],2)
    pen.polygon([(107,103),(117,103),(112,109)],fill=215)
    arc(105,109,7,6,0,170,3)
    arc(119,109,7,6,10,180,3)
    # The driver's cap between the ears.
    line([(88,65),(92,44),(132,44),(136,65)])
    line([(82,66),(142,66)],6)
    # Body, a waving paw and the tail.
    line([(88,124),(82,168)])
    line([(136,124),(141,168)])
    line([(138,134),(166,112),(172,92)])
    pen.ellipse((164,74,184,94),outline=215,width=4)
    line([(83,160),(58,156),(44,136),(50,116),(62,118)])
    # The engine it rides in: cab, boiler, chimney, wheels, smoke.
    line([(62,168),(160,168),(160,212),(62,212),(62,168)])
    line([(160,182),(222,182),(222,212),(160,212)])
    line([(200,182),(200,158),(214,158),(214,182)])
    for x in (86,132,190):
        pen.ellipse((x-15,205,x+15,235),outline=210,width=4)
        pen.ellipse((x-3,217,x+3,223),fill=210)
    for x,y,r in ((210,142,8),(222,122,11),(234,98,13)):
        pen.ellipse((x-r,y-r,x+r,y+r),outline=195,width=3)
    line([(30,238),(246,238)],3)
    # A heart and a fish.
    line([(30,52),(18,38),(22,27),(30,34),(38,27),(42,38),(30,52)],3)
    arc(212,40,20,9,0,360,3)
    line([(192,40),(180,30),(180,50),(192,40)],3)
    pen.ellipse((221,36,225,40),fill=215)
    grain = Image.effect_noise((256,256),60).point(lambda p: 255 if p > 108 else 130)
    sheet = Image.composite(sheet,Image.new('L',(256,256),0),grain)
    sheet = sheet.filter(ImageFilter.GaussianBlur(.6)).point(lambda p: int(p*.6))
    data = BytesIO()
    sheet.convert('RGB').save(data,'JPEG',quality=92)
    return data.getvalue()


def foliage(tga):
    """A seamless, opaque mass of leaves from the leaf cards' own image: the heart of a
    tree's crown. Layers of it over each other, the lower ones darker."""
    from io import BytesIO
    import numpy as np
    from PIL import Image
    leaf = Image.open(BytesIO(tga)).convert('RGBA')
    size = leaf.width
    out = np.zeros((size, size, 3))
    rng = np.random.default_rng(23)
    for shade in (.42, .42, .5, .5, .58, .66, .74, .82, .9):
        a = np.asarray(leaf.rotate(rng.uniform(0, 360), Image.BICUBIC)).astype(float)
        a = np.roll(a, rng.integers(0, size, 2), (0, 1))
        cover = a[..., 3:] >= 128
        out = np.where(cover, a[..., :3]*shade, out)
    # What still shows through is the dark inside.
    out = np.maximum(out, (9, 12, 8))
    image = BytesIO()
    Image.fromarray(out.astype('uint8')).save(image, 'JPEG', quality=90)
    return image.getvalue()
