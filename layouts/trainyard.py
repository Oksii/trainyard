"""Trainyard: the track switch, then the blocker carriage west of the depot.

Plan coordinates are pixels of the supplied 851x1209 PNG, 30 ET units each.
North is up. Vertical coordinates are ET units, relative to the signal house
foundation. This is the whole map: the terrain mesh is in trainyard_ground.py
and the window looks are in trainyard_windows.py.
"""
import json
import re
from dataclasses import replace
from math import atan2, cos, sin, pi, tau, hypot, radians
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from claude_map import commandmap, logic, terrain
from claude_map.layout import Texts
from claude_map.mapfile import Box, Brush, Entity, FACE_NAMES, column, extrude, loft, origin, wedge
from layouts import trainyard_handclips as handclips
from layouts import trainyard_windows as win
from layouts.trainyard_ground import BASE, SCALE, ground_at, height, mesh, xy

BRICK = 'ty_switch/brick'
WALL = 'bunker_sd/int_wall01_white'
BEAM = 'bunker_sd/girder03'
PLATE = 'metal_misc/diamond_c_01b'
CONCRETE = 'miltary_wall/concrete_c02'
ROOF = 'miltary_wall/mroof_m01a'
RUST = 'metal_misc/metal_m06'
IRON = 'metal_misc/metal_m04dg'
WIRE = 'ty_switch/wire'          # the contact wires: nobody walks along them, one goes through
STEEL = 'metal_misc/ametal_m02'
WOOD = 'wood/wood_m06a'
DARK = 'metal_misc/diamond_m03'
GLASS = 'miltary_wall/window_m03'
BALLAST = 'ty_switch/ballast'
GOLD = 'metal_misc/metal_m03'
GREEN = 'ty_switch/green'
SKY = 'ty_switch/night'
DECK = 176
TUG = 345.9
TRAILER_LENGTH = 7.8


# Limbo menu cameras, by objective: where from, looking at. 0 is the overview, which
# is also the view of the end of the round.
CAMERAS = {0: ((1560,-230,540),(-600,0,180)), 1: ((80,-120,300),(392,150,240)),
           2: ((1800,-200,380),(1635,220,228)), 3: ((-3050,-280,380),(-3700,-30,250)),
           4: ((-3050,1400,270),(-3243,1206,190))}


def rect(a, b, c, d):
    return (*xy(a, d), *xy(c, b))



def solid(a, b, c, d, z, h, t, detail=True):
    x, y, X, Y = rect(a, b, c, d)
    assert x < X and y < Y and z < h
    return Box((x, y, z), (X, Y, h), dict.fromkeys(FACE_NAMES, t), detail=detail)



class Branch:
    """A bent, alpha-tested leaf spray with texture coordinates across its width."""
    textures = dict.fromkeys(FACE_NAMES, 'ty_switch/leaves')

    def __init__(self, centre, angle, size):
        self.centre, self.angle, self.size = centre, angle, size

    def lines(self, offset):
        yield '{\npatchDef2\n{\nty_switch/leaves\n( 3 3 0 0 0 )\n('
        x, y, z = self.centre
        for i in [-1, 0, 1]:
            row = []
            for j in [0, 1, 2]:
                along = self.size*(.15*j-.07*i*i)
                cross = self.size*.5*i
                X = x+cos(self.angle)*along-sin(self.angle)*cross
                Y = y+sin(self.angle)*along+cos(self.angle)*cross
                # The lowest tenth of the picture is a cut-off stem, which hung in the air under the crown.
                up = max(j/2, .1)
                Z = z+self.size*(up-.25)
                row.append(f'( {X:.1f} {Y:.1f} {Z:.1f} {(i+1)/2} {1-up} )')
            yield '( '+' '.join(row)+' )'
        yield ')\n}\n}'

TURF = 'temperate_sd/grass_path1'
BARK = 'ty_switch/bark'
LIMB = 'ty_switch/limb'
# Straight tracks east of u 133. West of it they bend a quarter turn left, to the south, and end at the barricade on
# the broken bridge; west_curve() lays the bend and layouts/trainyard_runaway.py what lies beyond.
TRACKS = [(133,253,v) for v in (1016,1021,1026)]
CURVE_U, CURVE_R, CURVE_TURN = 133, 36, pi/2
# Plan rectangles shared with the command map. West is left.
WALLS = [
    (230,960,246,970),
    (222,970,223,973),(222,980,223,983),(246,970,247,972),(246,979,247,981),
    (224.3,1012,233,1013),(236.5,1012,253,1013),
    (224.3,1029,253,1032),
    (261.25,1032,262,1033),
    (228,984,229,1005),
    (141,970,157,983)]
FLOOR = 231
# Plan offset of the wagon: its east end stands at u 204.7 (a touch further east; two units more).
CAR_SHIFT = 3.9
# Right approach, repair courtyard and the ground east of the right gate sit level with the Railworks floor and the
# tracks (review).
ROAD = 178
# West and east wall of the canal passage under the rail bridge.
PASSAGE = (327, 347)
# The low road outside the right gate.
LOW = 78
# The right approach climbs gently from the low road: the right gate, the courtyard and the lane beside the wash.
GATE_Z = 100
YARD = 140
# Redder brick for the Railworks, made from the project brick.
RED = 'ty_switch/redbrick'
# Railworks upper floor (lowered in, and again in; raised a little in), its lined ceiling, and the FTL eaves at twice
# the old height.
UP = 274
WORKS_CEIL = 440
FTL_TOP = 740
# The FTL building is laid out at its old place and moved this far along v.
FTL_SHIFT = -3
# Every window on the Railworks south face shares one shape and, per storey, one sill. The upper sill sits where a
# player on the trackside fence can crouch-jump in. Upper Railworks windows start lower, so they are taller.
SILL = 310
# The FTL's east wing is one storey, as tall as the MG annex.
WING_TOP = 440
# Rubber hose on the underpass floor: non-solid, so it never trips anyone.
HOSE = 'ty_switch/hose'
# The rails and sleepers are drawn by the world but stop nothing; what players
# walk on is the entity `track_solid`, which the map script can switch off.
TRACK_STEEL, TRACK_WOOD, TRACK_GOLD = 'ty_switch/track_steel', 'ty_switch/track_wood', 'ty_switch/track_gold'
SHADERS = '''
textures/ty_switch/track_steel_solid
{
    surfaceparm nodraw
    surfaceparm nomarks
    surfaceparm metalsteps
}

textures/ty_switch/wire
{
    qer_editorimage textures/metal_misc/metal_m04dg.jpg
    surfaceparm nonsolid
    surfaceparm metalsteps
    {
        map $lightmap
        rgbGen identity
    }
    {
        map textures/metal_misc/metal_m04dg.jpg
        blendFunc filter
    }
}

textures/ty_switch/track_gold_solid
{
    surfaceparm nodraw
    surfaceparm nomarks
    surfaceparm woodsteps
}

textures/ty_switch/track_gold
{
    qer_editorimage textures/metal_misc/metal_m03.tga
    surfaceparm nonsolid
    {
        map $lightmap
        rgbGen identity
    }
    {
        map textures/metal_misc/metal_m03.tga
        blendFunc filter
    }
}

textures/ty_switch/track_wood_solid
{
    surfaceparm nodraw
    surfaceparm nomarks
    surfaceparm woodsteps
}

textures/ty_switch/track_steel
{
    qer_editorimage textures/metal_misc/ametal_m02.jpg
    surfaceparm nonsolid
    {
        map $lightmap
        rgbGen identity
    }
    {
        map textures/metal_misc/ametal_m02.jpg
        blendFunc filter
    }
}

textures/ty_switch/track_wood
{
    qer_editorimage textures/wood/wood_m06a.jpg
    surfaceparm nonsolid
    {
        map $lightmap
        rgbGen identity
    }
    {
        map textures/wood/wood_m06a.jpg
        blendFunc filter
    }
}

textures/ty_switch/hose
{
    qer_editorimage textures/metal_misc/metal_m04dg.jpg
    surfaceparm nonsolid
    surfaceparm nomarks
    {
        map textures/metal_misc/metal_m04dg.jpg
        rgbGen const ( 0.62 0.7 0.2 )
    }
    {
        map $lightmap
        blendFunc filter
    }
}

// The generator's running lamp (bright, breathing) and the same lamp off
// (01:51 round): two func_statics the script swaps.
textures/ty_switch/lamp_green
{
    qer_editorimage models/mapobjects/radios_sd/beep_green.tga
    surfaceparm nomarks
    surfaceparm nolightmap
    {
        map models/mapobjects/radios_sd/beep_green.tga
        rgbGen identity
    }
    {
        map models/mapobjects/radios_sd/beep_green.tga
        blendFunc add
        rgbGen wave sin 0.55 0.45 0 0.4
    }
}

textures/ty_switch/lamp_off
{
    qer_editorimage models/mapobjects/radios_sd/beep_green.tga
    surfaceparm nomarks
    {
        map $lightmap
        rgbGen identity
    }
    {
        map models/mapobjects/radios_sd/beep_green.tga
        blendFunc filter
        rgbGen const ( 0.18 0.22 0.18 )
    }
}

// An underpass fitting whose tube flickers. Its light stays baked as the
// steady fittings' does.
textures/ty_switch/light_flicker
{
    qer_editorimage textures/lights/light_c01.tga
    q3map_lightimage textures/lights/light_c01.blend.tga
    q3map_surfacelight 2000
    surfaceparm nomarks
    {
        map $lightmap
        rgbGen identity
    }
    {
        map textures/lights/light_c01.tga
        blendFunc filter
        rgbGen identity
    }
    {
        map textures/lights/light_c01.blend.tga
        blendFunc add
        rgbGen wave noise 0.45 0.65 0 7
    }
}

// Faint motes for target_smoke's shader key: added light, so a puff that
// ends never pops.
ty_switch/dust
{
    cull none
    nopicmip
    {
        map gfx/misc/smokepuff.tga
        blendFunc GL_SRC_ALPHA GL_ONE
        rgbGen const ( 0.2 0.18 0.14 )
        alphaGen vertex
    }
}

// Floor stains: grime multiplies the floor darker; oil is a dark pool from
// the stock oil slick's shape, without its slip.
textures/ty_switch/grime
{
    qer_editorimage textures/ty_switch/grime.jpg
    surfaceparm nonsolid
    surfaceparm trans
    surfaceparm nomarks
    surfaceparm nolightmap
    polygonOffset
    {
        map textures/ty_switch/grime.jpg
        blendFunc filter
    }
}

textures/ty_switch/wallgrime
{
    qer_editorimage textures/ty_switch/wallgrime.jpg
    surfaceparm nonsolid
    surfaceparm trans
    surfaceparm nomarks
    surfaceparm nolightmap
    polygonOffset
    {
        map textures/ty_switch/wallgrime.jpg
        blendFunc filter
    }
}

textures/ty_switch/chalk
{
    qer_editorimage textures/ty_switch/chalk.jpg
    surfaceparm nonsolid
    surfaceparm trans
    surfaceparm nomarks
    polygonOffset
    {
        map textures/ty_switch/chalk.jpg
        blendFunc add
        // Lit by the scene, so it does not glow at night.
        rgbGen vertex
    }
}

textures/ty_switch/chalk_cat
{
    qer_editorimage textures/ty_switch/chalk_cat.jpg
    surfaceparm nonsolid
    surfaceparm trans
    surfaceparm nomarks
    polygonOffset
    {
        map textures/ty_switch/chalk_cat.jpg
        blendFunc add
        rgbGen vertex
    }
}

// The signal gantries' tubes: the stock fitting with a third of its light.
// The stock one burned out the ground below.
textures/ty_switch/light_gantry
{
    qer_editorimage textures/lights/light_c01.tga
    q3map_lightimage textures/lights/light_c01.blend.tga
    q3map_surfacelight 650
    surfaceparm nomarks
    {
        map $lightmap
        rgbGen identity
    }
    {
        map textures/lights/light_c01.tga
        blendFunc filter
        rgbGen identity
    }
    {
        map textures/lights/light_c01.blend.tga
        blendFunc add
    }
}

textures/ty_switch/oil
{
    qer_editorimage textures/decals/oil_slick.tga
    surfaceparm nonsolid
    surfaceparm trans
    surfaceparm nomarks
    surfaceparm nolightmap
    polygonOffset
    {
        map textures/decals/oil_slick.tga
        blendFunc blend
        rgbGen const ( 0.07 0.065 0.06 )
    }
}
'''


def hochspannung():
    """A yellow warning plate: the black lightning triangle over
    HOCHSPANNUNG and LEBENSGEFAHR."""
    from io import BytesIO
    from PIL import Image, ImageDraw
    from trainyard_paint import lettering
    sheet = Image.new('RGB',(256,256),'#e2b52a')
    pen = ImageDraw.Draw(sheet)
    ink = '#1d1c18'
    pen.rectangle((4,4,251,251),outline=ink,width=7)
    pen.polygon([(128,22),(206,150),(50,150)],outline=ink,width=10)
    pen.polygon([(136,52),(108,108),(130,108),(114,140),(150,94),(128,94),(142,52)],fill=ink)
    for y,text,size in ((186,'HOCHSPANNUNG',30),(222,'LEBENSGEFAHR',24)):
        while pen.textlength(text,font=lettering(size)) > 228:
            size -= 1
        pen.text((128,y),text,font=lettering(size),anchor='mm',fill=ink)
    data = BytesIO()
    sheet.save(data,'JPEG',quality=95)
    return data.getvalue()



def rauchen():
    """A chipped enamel sign: RAUCHEN VERBOTEN in red on cream, a red
    border, rust where the enamel has flaked."""
    from io import BytesIO
    import random
    from PIL import Image, ImageDraw, ImageFilter
    from trainyard_paint import lettering
    rng = random.Random(11)
    sheet = Image.new('RGB',(256,192),'#e9e1cb')
    pen = ImageDraw.Draw(sheet)
    red = '#a3231b'
    pen.rectangle((5,5,250,186),outline=red,width=9)
    for y,text,size in ((70,'RAUCHEN',54),(132,'VERBOTEN',46)):
        while pen.textlength(text,font=lettering(size)) > 222:
            size -= 1
        pen.text((128,y),text,font=lettering(size),anchor='mm',fill=red if y == 70 else '#1d1c18')
    # Flakes, mostly at the edges and round the four screw holes.
    for x,y in ((16,16),(239,16),(16,175),(239,175)):
        pen.ellipse((x-4,y-4,x+4,y+4),fill='#2a2723')
    for _ in range(26):
        edge = rng.random() < .75
        x = rng.choice((rng.uniform(0,28),rng.uniform(228,256))) if edge else rng.uniform(30,226)
        y = rng.uniform(0,192)
        r = rng.uniform(2,7 if edge else 4)
        pen.ellipse((x-r,y-r*.7,x+r,y+r*.7),fill=rng.choice(('#5b3a22','#3d2a1c','#7a4b28')))
    sheet = sheet.filter(ImageFilter.GaussianBlur(.6))
    data = BytesIO()
    sheet.save(data,'JPEG',quality=94)
    return data.getvalue()



def wallgrime():
    """Dirt on a wall, for a filter blend: dark and blotchy at the bottom,
    thinning upwards, with a few runs."""
    from io import BytesIO
    import random
    from PIL import Image, ImageDraw, ImageFilter
    rng = random.Random(5)
    sheet = Image.new('L',(256,256),255)
    pen = ImageDraw.Draw(sheet)
    for _ in range(90):
        y = 256-abs(rng.gauss(0,70))
        x = rng.uniform(10,246)
        r = rng.uniform(6,22)
        pen.ellipse((x-r,y-r*.6,x+r,y+r*.6),fill=rng.randint(110,185))
    for _ in range(9):
        x = rng.uniform(30,226)
        top = rng.uniform(20,140)
        pen.line((x,top,x+rng.uniform(-3,3),256),fill=rng.randint(150,200),width=rng.randint(3,7))
    sheet = sheet.filter(ImageFilter.GaussianBlur(5))
    # Fade to white at the sides and the top so no edge shows.
    mask = Image.new('L',(256,256),0)
    ImageDraw.Draw(mask).rectangle((26,30,230,256),fill=255)
    sheet = Image.composite(sheet,Image.new('L',(256,256),255),mask.filter(ImageFilter.GaussianBlur(20)))
    data = BytesIO()
    sheet.convert('RGB').save(data,'JPEG',quality=92)
    return data.getvalue()



def chalk():
    """Chalk on black, for an additive blend: a child's engine with
    smoke, a tally of days and an arrow."""
    from io import BytesIO
    import random
    from PIL import Image, ImageDraw, ImageFilter
    rng = random.Random(3)
    sheet = Image.new('L',(512,256),0)
    pen = ImageDraw.Draw(sheet)
    def line(points, width=5):
        # Wobble each stroke a little, as a hand would.
        pts = [(x+rng.uniform(-1.5,1.5),y+rng.uniform(-1.5,1.5)) for x,y in points]
        pen.line(pts,fill=rng.randint(170,215),width=width,joint='curve')
    # The engine: boiler, cab, chimney, wheels, a coupling to one wagon.
    line([(60,170),(190,170),(190,120),(60,120),(60,170)])
    line([(190,170),(250,170),(250,90),(190,90),(190,120)])
    line([(200,100),(240,100),(240,125),(200,125),(200,100)],4)
    line([(85,120),(85,85),(110,85),(110,120)])
    for cx in (90,145,220):
        pen.ellipse((cx-20,160,cx+20,200),outline=190,width=5)
    line([(250,165),(280,165)])
    line([(280,130),(380,130),(380,175),(280,175),(280,130)])
    for cx in (305,355):
        pen.ellipse((cx-16,168,cx+16,200),outline=185,width=5)
    for cx,cy,r in ((100,62,14),(122,40,18),(152,24,22)):
        pen.ellipse((cx-r,cy-r,cx+r,cy+r),outline=175,width=4)
    # A tally in fives, top right, and an arrow pointing west.
    for g in range(3):
        for i in range(4):
            x = 330+g*55+i*10
            line([(x,30),(x+2,78)],4)
        line([(324+g*55,70),(372+g*55,38)],4)
    line([(500,225),(410,225)],5)
    line([(410,225),(428,212)],5)
    line([(410,225),(428,238)],5)
    # Chalk is grainy: break the strokes up and soften them.
    grain = Image.effect_noise((512,256),60).point(lambda p: 255 if p > 110 else 120)
    sheet = Image.composite(sheet,Image.new('L',(512,256),0),grain)
    sheet = sheet.filter(ImageFilter.GaussianBlur(.8)).point(lambda p: int(p*.55))
    data = BytesIO()
    sheet.convert('RGB').save(data,'JPEG',quality=92)
    return data.getvalue()



def chalk_cat():
    from trainyard_paint import chalk_cat as paint
    return paint()


def semaphore():
    """A signal arm: red with a white band near its end."""
    from io import BytesIO
    from PIL import Image, ImageDraw
    sheet = Image.new('RGB',(256,64),'#a8241c')
    pen = ImageDraw.Draw(sheet)
    pen.rectangle((176,0,204,63),fill='#ece6d6')
    pen.rectangle((0,0,255,63),outline='#1d1c18',width=3)
    data = BytesIO()
    sheet.save(data,'JPEG',quality=95)
    return data.getvalue()



def grime():
    """Soft dark blotches on white, for a filter-blended floor stain."""
    from io import BytesIO
    import random
    from PIL import Image, ImageDraw, ImageFilter
    rng = random.Random(7)
    sheet = Image.new('L',(256,256),255)
    pen = ImageDraw.Draw(sheet)
    for _ in range(60):
        x,y = rng.uniform(40,216),rng.uniform(40,216)
        r = rng.uniform(8,30)
        pen.ellipse((x-r,y-r,x+r,y+r),fill=rng.randint(70,150))
    sheet = sheet.filter(ImageFilter.GaussianBlur(8))
    # Fade to white at the edge so no square shows.
    mask = Image.new('L',(256,256),0)
    ImageDraw.Draw(mask).ellipse((18,18,238,238),fill=255)
    sheet = Image.composite(sheet,Image.new('L',(256,256),255),mask.filter(ImageFilter.GaussianBlur(22)))
    data = BytesIO()
    sheet.convert('RGB').save(data,'JPEG',quality=92)
    return data.getvalue()



def supplies():
    """An enamel sign for the underpass supply room: a red cross, then
    SANITÄT over MUNITION."""
    from io import BytesIO
    from PIL import Image, ImageDraw
    from trainyard_paint import lettering
    sheet = Image.new('RGB',(512,256),'#e6dec6')
    pen = ImageDraw.Draw(sheet)
    ink, red = '#24261f', '#b1231b'
    pen.rectangle((5,5,506,250),outline=ink,width=8)
    pen.ellipse((24,34,212,222),fill='#f7f3e7',outline=ink,width=5)
    pen.rectangle((96,58,140,198),fill=red)
    pen.rectangle((48,106,188,150),fill=red)
    for y,text,colour in ((90,'SANITÄT',red),(170,'MUNITION',ink)):
        size = 70
        while pen.textlength(text,font=lettering(size)) > 266:
            size -= 2
        pen.text((367,y),text,font=lettering(size),anchor='mm',fill=colour)
    pen.line((240,130,494,130),fill=ink,width=4)
    data = BytesIO()
    sheet.save(data,'JPEG',quality=95)
    return data.getvalue()



def ramp_plate(r, z_low, z_high, rises, thick, top, sides):
    """A thin sloped plate over plan rect r, open underneath (unlike wedge)."""
    x0, y0, x1, y1 = rect(*r)
    axis = 0 if rises[1] == 'x' else 1
    lo, hi = ((x0, x1) if axis == 0 else (y0, y1))[::1 if rises[0] == '+' else -1]
    a0, a1 = (y0, y1) if axis == 0 else (x0, x1)
    def pt(along, across, z):
        return (along, across, z) if axis == 0 else (across, along, z)
    planes = [(pt(lo, a0, z_low), pt(hi, a0, z_high), pt(lo, a1, z_low), top),
              (pt(lo, a0, z_low-thick), pt(hi, a0, z_high-thick), pt(lo, a1, z_low-thick), sides),
              (pt(lo, a0, 0), pt(lo, a1, 0), pt(lo, a0, 1), sides),
              (pt(hi, a0, 0), pt(hi, a1, 0), pt(hi, a0, 1), sides),
              (pt(lo, a0, 0), pt(hi, a0, 0), pt(lo, a0, 1), sides),
              (pt(lo, a1, 0), pt(hi, a1, 0), pt(lo, a1, 1), sides)]
    inside = pt((lo+hi)/2, (a0+a1)/2, (z_low+z_high)/2-thick/2)
    return Brush(planes, inside, detail=True)

attack = 'Dynamite the track switch and then the blocker carriage. Follow the runaway train to the wreck and build the radio beacon on the helipad.'
defend = 'Defend the track switch and the blocker carriage. If the train breaks through, stop the Allies from building the radio beacon on the helipad.'
# The map's own name never changes, so `/callvote map trainyard` and players' configs go on working. The version is
# only in the package's name: of several packages the game takes the alphabetically last. So a1 < b1 < b9 < final, but
# b10 would come before b9, and a bare trainyard.pk3 before them all.
VERSION = 'b5'
stage = SimpleNamespace(name='trainyard', version=VERSION, title='^7Trainyard',
    bounds=(-7500,-6300,3300,4200), timelimit=12, axis_respawn=30, allied_respawn=20,
    texts=Texts(briefing=attack, allied_win='The Allies have broken through the rail yard.',
                axis_win='The railway is secure.', allied_desc=attack, axis_desc=defend))
objdata = f'''wm_mapdescription allied "{attack}"
wm_mapdescription axis "{defend}"
wm_mapdescription neutral "{attack}"
wm_objective_allied_desc 1 "Primary Objective:**Dynamite the track switch against the north girder. Use the west gun room, the canal or the east signal box."
wm_objective_axis_desc 1 "Primary Objective:**Hold the track switch against the north girder until time expires."
wm_objective_allied_desc 2 "Secondary Objective:**Use pliers at the generator on the west post to build the East Gate."
wm_objective_axis_desc 2 "Secondary Objective:**Keep the east road open. A satchel, dynamite or enough grenades at the generator destroy the East Gate."
wm_objective_allied_desc 3 "Primary Objective:**Dynamite the carriage west of the depot after the switch falls."
wm_objective_axis_desc 3 "Primary Objective:**Protect the carriage. Watch the train wash and Rail Works."
wm_objective_allied_desc 4 "Secondary Objective:**Satchel the generator in the Rail Works courtyard to drop the Side Gate."
wm_objective_axis_desc 4 "Secondary Objective:**Repair the generator in the Rail Works courtyard to raise the Side Gate."
'''
# The fifth objective belongs to the last stage; without it only four are shown.
objdata += '''wm_objective_allied_desc 5 "Primary Objective:**Follow the wreck south and build the radio beacon on the helipad."
wm_objective_axis_desc 5 "Primary Objective:**Keep the Allies from building the radio beacon on the helipad until time expires."
'''



# The freight line's deck, high over every roof.
VIADUCT = 700
LINE = 148.45        # the middle of the freight bridge: that of the steel trestles that carry it


class Yard:
    stage = stage
    def __init__(self):
        self.brushes = []
        self.entities = []
        self.trees = []

    def box(self, a, b, c, d, z, h, t=BRICK, struct=False):
        self.brushes.append(solid(a, b, c, d, z, h, t, not struct))

    def poly(self, points, z, h, t):
        self.brushes.append(column([xy(*p) for p in points], z, h, t, t, t, detail=True))

    def lamp(self, u, v, z, power=350, colour='1 .85 .65'):
        self.entities.append(Entity('light', dict(origin=origin(*xy(u, v), z), light=str(power), _color=colour)))

    def panel(self, a, b, c, d, z, h, face, image, size=(128,128), casing=IRON):
        part = solid(a,b,c,d,z,h,casing)
        part.textures[face] = image
        part.fit[face] = size
        self.brushes.append(part)
        return part

    def crate(self, u, v, z, span=2.2, tarp=False):
        side, lid, size = ('box_t_m01','box_t_m01a',256) if tarp else ('box_m04a_sd','box_m05a',128)
        part = solid(u,v,u+span,v+span,z,z+round(span*SCALE),'props/'+side)
        part.textures['+z'] = 'props/'+lid
        part.fit = dict.fromkeys(FACE_NAMES, (size,size))
        self.brushes.append(part)

    def fixture(self, x, v, ceiling, power=275):
        self.box(x-.95,v-.45,x+.95,v+.45,ceiling-4,ceiling,BEAM)
        self.panel(x-.82,v-.4,x+.82,v+.4,ceiling-9,ceiling-4,
                   '-z','lights/light_c01_2k',(128,64))
        self.lamp(x,v,ceiling-28,power,'1 .79 .53')

    def gantry_lamp(self, x, v, z, top, power=430):
        """A fitting hung under a signal gantry on a stem, dimmer than fixture()."""
        self.box(x-.13,v-.14,x+.13,v+.14,z,top,IRON)
        self.box(x-.95,v-.45,x+.95,v+.45,z-4,z,BEAM)
        self.panel(x-.82,v-.4,x+.82,v+.4,z-9,z-4,'-z','ty_switch/light_gantry',(128,64))
        self.lamp(x,v,z-28,power,'1 .79 .53')

    def wire_hanger(self, x, v, wire, top):
        """A contact wire's rod and insulator, from the wire up to a girder."""
        # A little wider than the wire, so no side lies in its plane.
        self.box(x-.08,v-.08,x+.08,v+.08,wire-1,top,IRON)
        for z in (wire+4,wire+10):
            self.box(x-.2,v-.2,x+.2,v+.2,z,z+4,CONCRETE)

    def decal(self, r, z0, z1, face, name, size):
        """One painted face on a thin plan rectangle against a wall or floor."""
        part = solid(*r,z0,z1,'common/nodraw')
        part.textures[face] = 'ty_switch/'+name
        part.fit[face] = size
        self.brushes.append(part)

    def run(self, axis, at, a0, a1, z, r, t=IRON):
        """One pipe along plan axis 'u' or 'v', its centre at plan `at`, height z."""
        c = xy(at,0)[0] if axis == 'v' else xy(0,at)[1]
        ring = [(c+r*cos(i*tau/8),z+r*sin(i*tau/8)) for i in range(8)]
        k = 1 if axis == 'v' else 0
        ends = sorted((xy(a0,a0)[k],xy(a1,a1)[k]))
        self.brushes.append(extrude(ring,'y' if axis == 'v' else 'x',*ends,t,detail=True))

    def machine(self, x, v, z, facing):
        """A belt housing, finned motor and instrument rack on a shared skid."""
        def part(a,b,c,d,lo,hi,t,sz=None):
            if facing == '+y':
                b,d = -d,-b
            r = x+a,v+b,x+c,v+d,z+lo,z+hi
            if sz:
                self.panel(*r,facing,t,sz)
            else:
                self.box(*r,t)
        part(0,0,8,2,0,9,BEAM)
        part(.16,.05,7.84,1.9,9,19,STEEL)
        part(.22,.15,2.4,1.8,19,99,'metal_misc/ametal_m04a')
        part(.4,1.8,2.22,1.9,30,87,'ty_switch/meter',(128,128))
        part(2.4,.28,5.67,1.62,19,82,'metal_misc/metal_m04r2')
        part(2.56,1.62,5.5,1.73,29,71,'xlab_props/xgrid_c01',(256,128))
        part(5.67,.05,7.84,1.85,19,93,IRON)
        part(5.84,1.85,7.68,1.93,24,84,'ty_switch/breaker',(256,256))
        for a in (2.65,5.12):
            part(a,.36,a+.32,1.58,82,89,STEEL)
        for a in (3.15,4.35):
            self.pipe(x+a,v+(.87 if facing == '-y' else -.87),z+82,z+119,7)
        for a in (.6,1.4):
            part(a,1.8,a+.46,1.91,89,95,GREEN,(32,32))

    def pipe(self,u,v,z,h,r):
        for lo,hi,radius,t in [(z,h,r,'swf/spipe_04'),(z+4,z+8,r+2,BEAM),(h-8,h-4,r+2,BEAM)]:
            self.poly([(u+radius*cos(i*tau/10)/SCALE,v+radius*sin(i*tau/10)/SCALE)
                       for i in range(10)],lo,hi,t)

    def stairs(self, a, b, c, d, direction, base, top=DECK, rails=(0,1), rise=16):
        count, remainder = divmod(top-base, rise)
        assert not remainder
        along_x = direction in ('+x', '-x')
        if direction == '-x':
            a,c = c,a
        for i in range(count):
            if along_x:
                x,X = a+(c-a)*i/count, a+(c-a)*(i+1)/count
                r = min(x,X), b, max(x,X), d
            else:
                r = a, d-(d-b)*(i+1)/count, c, d-(d-b)*i/count
            self.box(*r, base, base+(i+1)*rise, PLATE)
        if not rails:
            return
        for side in rails:
            start = (a,b+side*(d-b-.15)) if along_x else (a+side*(c-a-.15),d)
            end = (c,start[1]) if along_x else (start[0],b)
            for i in range(count+1):
                u,v = (p+(q-p)*i/count for p,q in zip(start,end))
                # Feet of the uprights sit inside each tread, clear of the riser.
                if (direction == '+x' and i < count) or (direction == '-x' and i == count):
                    u += .08
                # Inset both sides from the tread edge and from the handrail.
                self.box(u,v+.04,u+.15,v+.11,base+rise*i,base+rise*i+44,IRON)
            axis = 0 if along_x else 1
            x,X = xy(*start)[axis],xy(*end)[axis]
            offset = xy(*start)[1-axis]
            if along_x:
                offset -= 5
            rail = [(x,base+42),(X,top+42),(X,top+47),(x,base+47)]
            self.brushes.append(extrude(rail,'y' if along_x else 'x',offset,offset+5,IRON,detail=True))

    # The stairs' side panels match the building.
    stair_skirt = BRICK

    # The canal warehouse's low windows sit between the wall's posts at v 1062, 1072, 1082 and 1092, not behind them,
    # clear of the lamp and of the loading bay door.
    loading_bays = (1066.9,1072.8,1078.0)

    def signal_rail(self):
        """One smooth collision face per flight, outside every exposed riser."""
        # In ET coordinates the two flights rise east, then north. Keep
        # individual posts inset from the clip so sliding cannot catch a foot.
        for axis,edge,start,end,low,high in [('y',-966,1770,1920,0,96),
                                             ('x',1926,-966,-780,96,176)]:
            sign = 1 if axis=='y' else -1
            def strip(points, depth, width, material):
                a,b = sorted((edge+sign*depth,edge+sign*(depth+width)))
                self.brushes.append(extrude(points,axis,a,b,material,detail=True))
            strip([(start,4),(end,4),(end,high+54),(start,low+54)],0,7,'common/clip')
            strip([(start,4),(end,4),(end,high+17),(start,low+17)],0,6,self.stair_skirt)
            for h,w,mat in [(17,4,STEEL),(34,3,IRON),(51,3,GOLD)]:
                strip([(start,low+h),(end,high+h),(end,high+h+w),(start,low+h+w)],
                      0 if h != 34 else 2, 6 if h != 34 else 2, mat)
            # The upper run owns the shared corner post.
            for i in range(3 if axis == 'y' else 4):
                t = round(start+3+(end-start-6)*i/3)
                z = round(low+(high-low)*(t-start)/(end-start))
                strip([(t-2,z+16),(t+2,z+16),(t+2,z+52),(t-2,z+52)],1,4,IRON)

    def freight_office(self):
        """A narrow desk against the lodge wall, outside the two door lines."""
        B = self.box
        # The desk has two banks of drawers and a recessed footwell.
        B(283.5,1100.15,284.85,1105.85,211,216,'wood/wood_m02')
        for v in (1100.3,1104.55):
            B(283.5,v,284.62,v+1.15,176,211,WOOD)
            for z in (179,190,201):
                B(284.62,v+.06,284.69,v+1.09,z,z+9,'wood/wood_m01_usat')
                B(284.69,v+.42,284.77,v+.73,z+4,z+6,GOLD)
        B(283.56,1101.45,283.72,1104.55,190,211,WOOD)
        # Recessed clock board, ticket trays and a small telegraph receiver.
        B(283.5,1100.5,283.65,1105.5,246,316,BEAM)
        self.panel(283.65,1100.6,283.72,1105.4,249,313,'+x',
                   'ty_switch/departures',(512,256),GOLD)
        for z in (216,224,232):
            B(283.51,1100.68,284.21,1102.36,z,z+2,WOOD)
        for v in (1100.68,1101.48,1102.28):
            for z in (218,226):
                B(283.51,v,284.15,v+.08,z,z+6,WOOD)
        for v,z,h in [(1100.8,218,221),(1101.6,218,223),(1101.6,226,229)]:
            B(283.55,v,284.14,v+.63,z,h,WALL)
        self.panel(283.66,1104,284.55,1105.39,216,239,'+x','ty_switch/meter')
        B(284.07,1104.22,284.25,1105.17,239,241,IRON)
        for j in range(2):
            B(284.13+j*.08,1102.48,284.7+j*.08,1103.32,216+j*2,218+j*2,WALL)
        B(283.5,1102,284.25,1104,320,325,BEAM)
        self.panel(283.76,1102.15,284.2,1103.85,315,320,'-z','lights/light_c01_2k',(128,64))
        self.lamp(284.84,1103,284,245,'1 .77 .49')

    def truss(self, a, c, v, z, height, n):
        # The two diagonal webs occupy separate planes between the flanges.
        for h in (z, z+height):
            self.box(a, v, c, v+.75, h, h+12, BEAM)
        for i in range(n):
            x = xy(a+(c-a)*i/n, v)[0]
            X = xy(a+(c-a)*(i+1)/n, v)[0]
            y = xy(a, v)[1]
            for j,(low,high) in enumerate(((z+12,z+height-10),(z+height-10,z+12))):
                back = y-2-j*10
                self.brushes.append(extrude([(x,low),(x,low+10),(X,high+10),(X,high)],
                                            'y',back-8,back,BEAM,detail=True))

    def boat(self, x, v, style, length=8):
        hull, cabin, roof = [
            ('metal_misc/metal_m04r2','wood/wood_m02','metal_misc/metal_m04g2'),
            ('metal_misc/ametal_m04a','miltary_wall/guardh_I03','wood/wood_m01_usat'),
            ('wood/wood_m05a_usat','metal_misc/metal_m04g2','metal_misc/metal_m04r2'),
        ][style]
        z = height(x, v)
        outline = [(x-2.6,v-length),(x+2.6,v-length),(x+2.6,v+length-4),
                   (x,v+length),(x-2.6,v+length-4)]
        self.poly(outline,z-52,z+32,hull)
        self.poly(outline,z+32,z+40,'wood/wood_m02')
        if style == 1:
            self.crate(x-2,v-5,z+40,2.4,True)
            self.crate(x+.4,v-5,z+40,1.9)
            self.crate(x-.9,v-2.6,z+40,2.1)
        else:
            self.box(x-2,v-5,x+2,v+1,z+40,z+84,cabin)
            for u in (x-1.83,x+.15):
                self.panel(u,v+1,u+1.68,v+1.1,z+57,z+79,'-y',*win.image('blackout_a'))
            for face,u in [('-x',x-2.1),('+x',x+2)]:
                for w in (v-4.7,v-2.9,v-1.1):
                    self.panel(u,w,u+.1,w+1.6,z+57,z+79,face,*win.image('blackout_a'))
            self.box(x-2.2,v-5.2,x+2.2,v+1.2,z+84,z+89,roof)
            self.pipe(x+1.35,v-4,z+89,z+117,6)
        for u in (x-2.35,x+2.1):
            self.box(u,v-length,u+.25,v+length-4,z+40,z+50,hull)
        self.panel(x-.85,v+1.5,x+.85,v+3.2,z+40,z+45,'+z','ty_switch/hatch',(256,256))

    def pools(self):
        # Only where the bed holds water: the rims of the ovals that lay here stood up to 16 units in the air.
        from layouts.shapes import puddle
        for u,v,w,l in [(332,1088,9,9),(343.5,1016,6,9),(328,1071,9,9)]:
            z,rim = puddle(ground_at,u,v,w,l)
            # A fan permits a ragged outline without non-convex brushes. Its bottom lies in the ground.
            mid = xy(sum(p[0] for p in rim)/len(rim),sum(p[1] for p in rim)/len(rim))
            edge = [xy(*p) for p in rim]
            for a,b in zip(edge,edge[1:]+edge[:1]):
                self.brushes.append(column([mid,a,b],z-40,z,'ty_switch/pool',
                                           'common/nodrawwater','common/nodrawwater',detail=True))

    def shell(self):
        B = self.box
        # Sky reaches far enough west for the curved cutting beyond the clip line.
        left = 8
        B(left, 916, 426, 1198, -288, BASE, 'common/caulk', True)
        B(left, 916, 426, 1198, 920, 984, SKY, True)
        for r in [(left, 916, left+4, 1198), (422, 916, 426, 1198), (left+4, 916, 422, 920), (left+4, 1194, 422, 1198)]:
            B(*r, BASE, 920, SKY, True)
        # Recessed west yard, angled marina walls and a narrower northern exit.
        for a, b, c, d, h in [(210, 920, 422, 934, 464), (210, 934, 230, 970, 510),
                           (230, 1065, 245, 1194, 520),
                           (245, 1072, 253, 1194, 340), (253, 1093, 274, 1194, 590),
                           (274, 1184, 422, 1194, 460), (406, 934, 422, 1184, 530),
                           (398, 934, 406, 1008, 392)]:
            B(a, b, c, d, BASE, h, BRICK, True)
            B(a, b, c, d, h, h+18, CONCRETE)
            B(a, b, c, d, h+18, 920, 'common/clip')
        for p in [[(406,1080),(406,1184),(357,1184),(397,1094)],
                  [(274,1150),(312,1184),(274,1184)], [(253,1072),(274,1093),(253,1093)]]:
            self.poly(p, BASE, 460, BRICK)
            self.poly(p, 460, 920, 'common/clip')
        # Spawn bridge. Its west pier splits the climb from the canal bed.
        for x in [274, 311, 363, 398]:
            B(x, 1099, x+5, 1107, BASE, 406)
            B(x-.5, 1098.5, x+5.5, 1107.5, 378, 406, CONCRETE)
        B(274, 1099, 398, 1107, 406, 430, IRON)
        for v in [1099, 1106]:
            self.truss(274, 398, v, 430, 98, 22)
        for x,v,style in [(323,1084,0),(343,1044,1),(339,971,2),(342,1121,2),
                          (288,1152,1),(296,1154,2),(304,1156,0)]:
            self.boat(x,v,style)
        self.boat(358,1146,0,11)
        self.pools()
        # The mass behind the backyard boundary steps back to the viaduct; game() drops the inherited full-depth
        # block.
        B(262,1065,279,1093,BASE,343,BRICK,True)
        # The plain block north of the right approach reads as a building.
        for u in (210,215,220,225,229.5):
            B(u,969.5,u+.5,970,390,510,BRICK)
        for u in (211.25,216.25,221.25,226.25):
            self.panes(u,970,420,2.5,72,'-y')
        for v in (937,944,951,958,965):
            self.panes(230,v,420,3,72,'+x')
            self.panes(230,v,300,3,72,'+x')
        self.pitched(210,934,230,970,528,90)
        # The south wall opens for the tracks and beside them. Boards low enough to see the
        # hill over stand there until the train comes (trainyard_stage3.edge).
        for r in [(80,960,85,1000),(85,960,210,970),(119,1054,171,1061)]:
            B(*r,BASE,422,BRICK,True)
            B(*r,422,433,CONCRETE)
            B(*r,433,920,'common/clip')
        # No clip stands across the rails: who has to fall back over the boards can.
        B(106.6,1060.5,119,1062,BASE,176,BRICK,True)
        for r in WALLS:
            a,b,c,d = r
            material,h = BRICK,310
            if a in (253,244) and b>=1033:
                material,h = WOOD,323
            elif a == 246:
                material,h = BRICK,287
            elif a == 228 and b == 984:
                # The east face of the works in the same red brick.
                material,h = RED,476
            elif a == 222:
                h = 279
            elif a>=235 and b in (981,982,1008):
                material,h = WOOD,332
            elif 1009<=b<=1029:
                material,h = WALL,414
            elif 983<=b<=1004:
                h = 476
            elif b==1032 and a==228:
                material,h = WOOD,308
            elif b>=1032 and a>=157:
                h = 472 if a<208 and b<=1050 else 375 if a<208 else 335
            elif a==230 or b==970 and a<=182:
                material,h = WOOD,296
            B(*r,BASE,h,material,True)
            B(*r,h,h+8,IRON if material!=BRICK else CONCRETE)
            B(*r,h+8,920,'common/clip')
        # Ground. The Railworks floor and the tracks are at 178. The courtyard and the arch passage sit a little
        # lower, and the approach from the right gate climbs gently up the lane to the tracks. Ground surfaces stop at
        # wall faces, so no ground face shares a plane with a wall. Grass runs on through the lane (46-47).
        B(85,970,183,983,BASE,178,TURF,True)
        B(85,1000,157,1032,BASE,178,TURF,True)
        B(141,983,157,1000,BASE,178,CONCRETE,True)
        # The wing corridor keeps its own floor at YARD: no step where this slab used to rise through it.
        B(158,984,192.3,1004,BASE,178,CONCRETE,True)
        B(192.3,996,198,1004,BASE,178,CONCRETE,True)
        B(198,984,200.5,1004,BASE,178,CONCRETE,True)
        B(157,1005,183,1032,BASE,178,TURF,True)
        B(207.5,984,228,1004,BASE,178,CONCRETE,True)
        B(183,1005,229,1009,BASE,178,TURF,True)
        B(183,1009,230,1032,BASE,178,TURF,True)
        B(199,970,228,983,BASE,YARD,TURF,True)
        self.ground(201.5,983,206.5,1005,(YARD,YARD,178,178))
        slope = lambda u: YARD-(u-228)*(YARD-GATE_Z)/18
        self.ground(228,970,246,983,(YARD,GATE_Z,GATE_Z,YARD))
        self.ground(229,983,235,990,(slope(229),slope(235),152,152))
        self.ground(229,990,235,1002,(152,152,178,178))
        B(229,1002,235,1009,BASE,178,TURF,True)
        B(236,982,255.5,1009,BASE,178,BALLAST,True)
        # Grass, not dirt, behind the verge.
        B(85,1032,171,1062,BASE,178,TURF,True)
        self.scenery_north()
        self.works()
        self.wash()
        self.courtyard()
        self.freight()
        self.wagon()
        self.west_curve()

    def rails(self):
        B = self.box
        # Central clear span and separate west/east abutments. Between u 294 and 366 the deck starts inside the north
        # web, as it does inside the south one; the abutments keep a brick foot under the web.
        for a,c,bottom,t in [(230,294,BASE,BRICK),(294,324,BASE,BRICK),(324,356,138,IRON),
                             (356,366,BASE,BRICK),(366,406,BASE,BRICK)]:
            north = 1009.9 if 294 <= a < 366 else 1009
            B(a,north,c,1028.6,bottom,176,t,True)
            if north > 1009 and bottom == BASE:
                B(a,1009,c,north,BASE,133,t,True)
        B(230,1009,290,1028.6,176,178,TURF)
        for a,c,north in [(290,294,1009),(294,366,1009.9),(366,406,1009)]:
            B(a,north,c,1028.6,176,178,TURF)
        # Behind the white wall (to u 253) its face lies inside that wall: in one plane they flickered.
        for a,c,south in [(230,253,1031.9),(253,295,1032),(376,406,1032)]:
            B(a,1028.6,c,south,BASE,176,BRICK,True)
        for a,c in [(230,295),(376,406)]:
            B(a,1028.6,c,1032,176,178,BALLAST)
        # Recess the deck edge by 6 units and drop the plate 5 units
        # below its soffit so neither face coincides with the web.
        # Preserve the surveyed inner faces. Move the entire section toward
        # the rails, including flanges and bracing. No old backing slab.
        for a,c,v,outer,top in [(295,376,1028.23,1028.8,307),(294,366,1009.63,1008.88,319)]:
            B(a,v,c,v+.57,133,top,RUST)
            self.truss(a,c,outer,141,top-153,14)
            B(a,min(v,outer),c,max(v+.57,outer+.75),top,456,'common/clip')
            for i in range(15):
                x = a+(c-a)*i/14
                rib = v+.57 if v > 1020 else v-.085
                B(x-.09,rib,x+.09,rib+.085,149,top-8,BEAM)
        B(255.5,981,256,1008,BASE,283,WOOD)
        for v in range(982,1009,4):
            B(255.4,v,256.2,v+.3,BASE,291,IRON)
        B(253,1008,258,1009,BASE,307,WOOD)
        # Brick with a concrete cap, like the walls it joins.
        for a,c in [(366,376),(388,396)]:
            B(a,1008,c,1009,BASE,307,BRICK)
            B(a,1008,c,1009,307,315,CONCRETE)
        # Close the sightline between the offset steel web and the gate fence.
        B(366,1009,366.6,1010.2,BASE,307,BEAM)
        B(366,1008,376,1010.2,307,480,'common/clip')
        # Recessed track ends directly beyond the transformer and east gate.
        for a,c in [(396,406)]:
            B(a,1008,c,1032,176,452,BRICK,True)
            B(a,1008,c,1032,452,920,'common/clip')
        for v in (1016,1021,1026):
            # None under the shutters: the last one lay in their plane and flickered.
            for x in range(255,395,2):
                B(x,v-2.25,x+.56,v+2.25,178,181,TRACK_WOOD)
            for n in (-1.52,1.52):
                B(253,v+n-.12,396,v+n+.12,181,187,TRACK_STEEL)
            for x,face in [(253,'+x'),(395,'-x')]:
                bay = {1016:'shutter',1021:'bay3',1026:'bay5'}[v]
                self.panel(x,v-2.38,x+1,v+2.38,178,365,face,'ty_switch/'+bay,(512,512))
                B(x-.2,v-2.38,x+1.2,v+2.38,365,380,BEAM)
        for x in (253,395):
            for y in (1013.35,1018.35,1023.35,1028.35):
                B(x-.35,y,x+1.35,y+.3,178,388,CONCRETE)
                B(x-.42,y-.08,x+1.42,y+.38,193,201,GOLD)
        for v in (1016,1021,1026):
            B(253,v,396,v+.1,396,398,WIRE)
        for x in (280,303,354,371):
            for v in (1009.64,1028.32 if 295 < x < 376 else 1030):
                start = 319 if v < 1010 and x in (303,354) else 307 if v==1028.32 else 227
                B(x,v,x+.5,v+.5,start,420,BEAM)
                if start == 227:
                    B(x-.3,v-.31,x+.8,v+.81,178,227,CONCRETE)
                    B(x-.3,v-.31,x+.8,v+.81,227,435,'common/clip')
            B(x,1009,x+.5,1032,420,435,STEEL)
            B(x,1017,x+.9,1023,367,396,IRON)
            for hanger in (1017.4,1022.6):
                B(x+.1,hanger-.1,x+.4,hanger+.1,396,420,STEEL)
            B(x+.1,1019.8,x+.4,1020.2,396,420,BEAM)
            for v in (1018,1020,1022):
                self.panel(x-.1,v-.4,x,v+.4,374,389,'-x',GREEN,(32,32))
                self.panel(x+.9,v-.4,x+1,v+.4,374,389,'+x',GREEN,(32,32))
        # Lamps on either side of each signal bridge, with a service cabinet
        # and a pair of cable ducts against the northern web.
        for x in (280,303,354,371):
            # Dimmer, and the south one off the contact wire.
            for v in (1014,1027.6):
                self.gantry_lamp(x+.25,v,393,420)
            # Each contact wire hangs from the girder on an insulator.
            for v in (1016,1021,1026):
                self.wire_hanger(x+.25,v+.05,398,420)
        B(305,1010.2,309,1011.5,178,255,STEEL)
        self.panel(305.2,1011.5,307.4,1011.63,190,245,'-y','ty_switch/breaker',(256,256))
        self.panel(307.6,1011.5,308.8,1011.63,195,239,'-y','props/panel_tram2',(128,256))
        B(305,1010.2,309,1011.63,178,455,'common/clip')
        for z in (200,221):
            B(309,1010.2,315,1010.49,z,z+7,'swf/spipe_04')
        for u in (309.3,312,314.7):
            B(u,1010.2,u+.14,1010.56,195,233,BEAM)
        B(309,1010.2,315,1010.56,178,455,'common/clip')
        # Two coupled flats behind the shunter. Keep their south edge off the girder.
        rear = TUG-2*TRAILER_LENGTH+.2
        B(rear,1023.75,TUG,1028.2,187,241,'common/caulk')
        B(TUG,1023.75,TUG+9.4,1028.2,187,305,'common/caulk')
        B(TUG+1,1023.7,TUG+5,1028.2,305,356,'common/caulk')
        B(rear,1023.75,TUG+9.4,1028.2,241,480,'common/clip')
        for j in range(3):
            u = 313.1+2.5*j
            self.crate(u,1025.36,187,2.5,tarp=j==2)
            if j < 2:
                self.crate(u,1025.36,262,2.5,tarp=j==0)
        B(313.1,1025.36,320.6,1027.86,262,480,'common/clip')
        # Safety rail on the exposed side of the shunter.
        B(TUG+.25,1023.5,TUG+8,1023.65,253,257,GOLD)
        for x in (TUG+.25,TUG+2,TUG+5,TUG+7.9):
            B(x,1023.5,x+.11,1023.65,225,253,GOLD)
        for x,v,w in [(284,1018.5,2),(378,1023,6),(273,1030,2)]:
            B(x,v,x+w,v+1.35,178,263,CONCRETE)
            B(x-.1,v-.1,x+w+.1,v+1.45,263,268,STEEL)
        # Transformer yard separates the two west entrances.
        B(264,986,285,1009,BASE,176,CONCRETE)
        B(264,1007,285,1009,176,278)
        # Keep the whole apron flush from the sign up to the eaves.
        B(264,1007,285,1009.3,178,525,'common/clip')
        B(264,986,285,1007,176,525,'common/clip')
        for x in (265,271.25,277.5):
            B(x,986.22,x+6.25,986.37,176,392,'alpha/mesh_c02')
            B(x,986,x+.34,986.62,176,392,BEAM)
        for z in (176,276,383):
            B(265,986.1,284,986.21,z,z+9,STEEL)
        for x in (264,270.8,277,283.5):
            B(x,1009,x+.6,1009.3,178,288,BEAM)
            B(x,1007,x+.5,1007.6,278,392,STEEL)
        for x,X in [(264.5,270.8),(271.3,277),(277.5,283.5)]:
            B(x,1007.14,X,1007.25,278,350,'alpha/mesh_c02')
        self.panel(277.8,1009,279.6,1009.14,207,249,'-y','props/sign_m2dm',(128,64))
        B(274.3,1005,276.8,1005.5,264,298,IRON)
        self.panel(274.3,1005.5,276.8,1005.68,264,298,'-y','lights/light_m11_red_2500',(64,64))
        self.lamp(275.6,1006.3,290,310,'1 .2 .08')
        for x in (265,271,277):
            self.truss(x,x+6,1006.25,350,30,1)
        for x in (264,284):
            B(x,986,x+1,1007,176,273)
            B(x,1006.35,x+1,1007,273,392,IRON)
            for v in (986,996):
                B(x,v,x+1,v+1,273,392,IRON)
            B(x,986,x+1,1008,392,401,STEEL)
            rail = x+.41
            for b,d in [(987,996),(997,1006.35)]:
                B(rail,b,rail+.14,d,273,392,'alpha/mesh_c02')
                for z in (273,382):
                    B(rail-.09,b,rail+.24,d,z,z+10,BEAM)
        for v in (986,996,1007):
            B(265,v,284,v+1,392,401,STEEL)
        for x in (266,273,280):
            B(x,989,x+4,1005,176,329,DARK)
            for i in range(5):
                B(x+.8*i,1005,x+.8*i+.36,1005.5,240,336,STEEL)
            for v in (991,996,1001):
                B(x+1,v,x+2,v+1,303,339,RUST)
        # Barred enclosure with a projecting cap and ceramic terminals.
        B(263.6,985.6,285.4,1008.4,401,409,ROOF)
        for u in (268,275,282):
            for v in (991,996,1001):
                self.pipe(u+.5,v+.5,339,377,7)
        # Broad steps start flush against the broken MG corner.
        self.stairs(282,1032,294.48,1036,'+y',80,rails=False)
        B(294.48,1028.23,295,1036,BASE,284,'wood/wood_m02')
        B(295,1028.6,324,1029.2,BASE,133,BRICK)
        # The gate office replaces the blunt end of the brick return.
        self.gate_office()
        # Recess the turnout by one unit on each face where it merges
        # with the main rails. Both halves share the same 5:33 slope.
        for n in (-1.52,1.52):
            self.poly([(273,1026+n-.12),(339,1016+n-.12),
                       (339,1016+n+.12),(273,1026+n+.12)],182,186,STEEL)
        # Shift the holder north to widen the lane by the girder.
        for radius,z,h,t in [(16,BASE,113,CONCRETE),(15,113,787,RUST),(14.6,796,801,STEEL),
                             (15.65,787,796,BEAM),(14,801,820,ROOF)]:
            self.poly([(305+radius*cos(i*tau/24),984+radius*sin(i*tau/24)) for i in range(24)],z,h,t)
        for z in (144,335,545,743):
            self.poly([(305+15.48*cos(i*tau/24),984+15.48*sin(i*tau/24)) for i in range(24)],z,z+13,IRON)
        for i in range(16):
            u,v = 305+15*cos(i*tau/16),984+15*sin(i*tau/16)
            B(u-.35,v-.35,u+.35,v+.35,113,787,BEAM)
        for u in (296,314):
            B(u-.38,994.5,u+.38,995.3,801,823,STEEL)
            self.panel(u-.33,995.3,u+.33,995.45,806,824,'-y','lights/light_m11_red_2500',(64,64))
            self.lamp(u,996,817,100,'1 .14 .06')

    def pitched(self, a, b, c, d, z, rise, wall=BRICK):
        """Gabled end walls and a seamed roof, ridge along the x axis."""
        left, south, right, north = rect(a,b,c,d)
        mid = (south+north)//2
        ridge = z+rise
        def run(points, lo, hi, tex):
            self.brushes.append(extrude(points,'x',lo,hi,tex,detail=True))
        run([(south,z),(north,z),(mid,ridge)],left,right,wall)
        for end in (south,north):
            edge = end+(-10 if end == south else 10)
            bottom = z-round(10*rise/abs(end-mid))
            run([(edge,bottom),(mid,ridge),(mid,ridge+8),(edge,bottom+8)],left-10,right+10,ROOF)
            for x in range(left+25,right-10,120):
                run([(edge,bottom+8),(mid,ridge+8),(mid,ridge+11),(edge,bottom+11)],x,x+4,IRON)
        self.box(a-.43,(b+d)/2-.15,c+.43,(b+d)/2+.15,ridge+8,ridge+14,STEEL)
        self.__dict__.setdefault('roofs',[]).append(('pitched',a,b,c,d,z,rise,1))

    # The look of each building's windows (layouts/trainyard_windows.py).
    buildings = win.BUILDINGS

    def window_name(self, u, v, width, tall, lit):
        """The painted variant for a window this wide and tall at u, v: the
        building's look, its variants taking turns so neighbours differ."""
        looks = next((k for (a,b,c,d),k in self.buildings if a <= u <= c and b <= v <= d), win.FACTORY)
        portrait = width*SCALE/tall < 1.15
        names = looks[(2 if lit else 0)+(1 if portrait else 0)]
        turns = self.__dict__.setdefault('window_turns', {})
        turn = turns.get(id(names), 0)
        turns[id(names)] = turn+1
        return names[turn % len(names)]

    def window_face(self, a, b, c, d, lo, hi, face, lit):
        """Only the painted face, for an opening with its own sill and head."""
        across = c-a if face in ('+y','-y') else d-b
        self.panel(a,b,c,d,lo,hi,face,*win.image(self.window_name((a+c)/2,(b+d)/2,across,hi-lo,lit)))

    def fit_window(self, slab, lit):
        """Paint the outer face of an angled slab from column(): its edge 2
        (poly[2] to poly[3]), the image fitted to the face's projection."""
        (ax,ay,z0),(bx,by,_) = slab.planes[4][0],slab.planes[4][1]
        z1 = slab.planes[0][0][2]
        cx,cy = slab.inside[:2]
        nx,ny = by-ay,ax-bx
        if nx*((ax+bx)/2-cx)+ny*((ay+by)/2-cy) < 0:
            nx,ny = -nx,-ny
        axis = 'x' if abs(nx) > abs(ny) else 'y'
        face = ('+' if (nx if axis == 'x' else ny) > 0 else '-')+axis
        span = sorted((ay,by)) if axis == 'x' else sorted((ax,bx))
        u,v = 320+(ax+bx)/2/SCALE,1020-(ay+by)/2/SCALE
        texture,(w,h) = win.image(self.window_name(u,v,hypot(bx-ax,by-ay)/SCALE,z1-z0,lit))
        a,b,c,_ = slab.planes[4]
        slab.planes[4] = (a,b,c,texture)
        slab.fit = {4: (face,*span,z0,z1,w,h)}

    def panes(self, u, v, z, width, tall, face, lit=False):
        """A painted window (in place of stitched glass): the face,
        a concrete sill and a steel lintel. Origin at the low plan corner."""
        def part(a, c, depth, lo, hi, tex=None, back=0):
            if face == '-y':
                r = u+a,v+back,u+c,v+depth
            elif face == '+y':
                r = u+a,v-depth,u+c,v-back
            elif face == '-x':
                r = u-depth,v+a,u-back,v+c
            else:
                r = u+back,v+a,u+depth,v+c
            if tex:
                self.box(*r,z+lo,z+hi,tex)
            else:
                self.window_face(*r,z+lo,z+hi,face,lit)
        part(0,width,.1,0,tall)
        part(-.12,width+.12,.3,-6,0,CONCRETE)
        part(-.15,width+.15,.16,tall,tall+6,STEEL)
        # The stitched window's mullions stood on the sill, so nobody could
        # perch there; a steep clip over the sill keeps it that way.
        a,b,c,d = {'-y': (u-.12,v,u+width+.12,v+.3), '+y': (u-.12,v-.3,u+width+.12,v),
                   '-x': (u-.3,v-.12,u,v+width+.12), '+x': (u,v-.12,u+.3,v+width+.12)}[face]
        rises = {'-y': '+y', '+y': '-y', '-x': '+x', '+x': '-x'}[face]
        self.brushes.append(wedge(rect(a,b,c,d),z,z,z+24,rises,'common/clip','common/clip','common/clip'))

    def gate_office(self):
        B = self.box
        # The lower storey continues the retaining wall beneath the glazed cabin.
        B(388,997,398,1008,BASE,213,BRICK)
        B(388,997,398,1008,213,222,CONCRETE)
        B(388,997,398,1008,222,330,WOOD)
        for j in range(3):
            self.panes(388,997.6+3.45*j,243,2.95,62,'-x',j==1)
        for u in (388.6,393.1):
            self.panes(u,1008,243,3.8,62,'-y')
        for v in (997.1,1007.55):
            B(387.75,v,388,v+.35,169,330,BEAM)
        B(387.77,1000,388,1005,315,324,IRON)
        self.pitched(388,997,398,1008,330,59,WOOD)
        B(387.6,997,398,1008,220,520,'common/clip')
        self.lamp(386.7,1002,264,298,'1 .71 .39')

    def outbuildings(self):
        B = self.box
        # Trackside pump annex. Two intake ducts rise above the low roof.
        B(390,982,398,997,BASE,254,BRICK)
        B(389.65,981.7,398,997,254,266,CONCRETE)
        self.panel(389.8,983,390,987,78,215,'-x','ty_switch/door',(256,512))
        B(387,982.8,390,987.2,68,78,CONCRETE)
        B(387,982.8,387.24,987.2,78,80,STEEL)
        self.panes(390,988.15,161,3.25,69,'-x',True)
        self.panes(390,992.1,161,3.25,69,'-x')
        for v in (989,992):
            self.pipe(394,v,266,349,21)
            B(393.15,v-.85,394.85,v+.85,349,358,STEEL)
        self.panel(389.73,984.6,390,985.4,219,243,'-x','lights/light_c04')
        self.lamp(388.3,985,211,362)
        # Extend the repair shop through the dead gap to the north wall.
        B(241,934,261,943,BASE,312,WOOD)
        B(241,934,261,943,312,323,ROOF)
        for v in (934,942.45):
            B(261,v,261.3,v+.55,BASE,317,BEAM)
        self.panes(261,936.1,194,4.35,85,'+x',True)
        # Freight depot and repair shop face the roads from opposite yards.
        for a,b,c,d,z,wall in [(375,950,398,963,283,BRICK),(241,943,261,960,312,WOOD)]:
            B(a,b,c,d,BASE,z,wall)
            self.pitched(a,b,c,d,z,71,wall)
            east = a == 375
            u = a+3 if east else c-9
            floor = 53 if east else 86
            if east:
                B(u-.8,d,u+6.4,d+3,42,floor,CONCRETE)
                B(u-.8,d+2.8,u+6.4,d+3,floor,floor+2,STEEL)
            self.panel(u,d,u+5.6,d+.16,floor,floor+152,'-y',
                       'ty_switch/bay5' if east else 'ty_switch/shutter',(512,512))
            B(u-.6,d,u+6.2,d+1.55,floor+158,floor+166,STEEL)
            for x in (u-.4,u+5.7):
                B(x,d,x+.28,d+.42,BASE,floor+158,BEAM)
            self.fixture(u+2.8,d+.8,floor+158,475)
            for j in range(2):
                x = (a+10 if east else a+1)+4.8*j
                self.panes(x,d,z-110,4,79,'-y',j==0)
            side, face = (a,'-x') if east else (c,'+x')
            for j in range(2 if east else 3):
                self.panes(side,b+2+5*j,z-125,4,85,face,j==1)
            self.lamp(side+(-1.6 if east else 1.6),b+9,z-87,315)
            # A capped brick chimney breaks up the west skyline.
            if not east:
                for lo,hi,r,t in [(346,480,1,BRICK),(480,493,1.15,CONCRETE),(493,506,1,IRON)]:
                    B(a+4-r,b+7-r,a+4+r,b+7+r,lo,hi,t)

    def gables(self, a, b, c, d, z, rise, count):
        """End-on ridges break the long roofline visible from the rails."""
        left,south,right,north = rect(a,b,c,d)
        for i in range(count):
            start = left+round(i*(right-left)/count)
            end = left+round((i+1)*(right-left)/count)
            mid = (start+end)//2
            ridge = z+rise
            self.brushes.append(extrude([(start,z),(mid,ridge),(end,z)],'y',
                                        south,north,BRICK,detail=True))
            for x in (start,end):
                shape = [(x,z),(mid,ridge),(mid,ridge+10),(x,z+10)]
                self.brushes.append(extrude(shape,'y',south-9,north+9,ROOF,detail=True))
                self.brushes.append(extrude(shape,'y',north+9,north+14,STEEL,detail=True))
            # Recessed ventilation grille in each gable.
            u = 320+mid/SCALE
            self.box(u-1.22,b-.15,u+1.22,b,z+13,z+48,DARK)
            for h in range(18,47,8):
                self.box(u-1.14,b-.23,u+1.14,b-.15,z+h,z+h+3,STEEL)
        self.__dict__.setdefault('roofs',[]).append(('gables',a,b,c,d,z,rise,count))

    def monitor_roofs(self):
        """The switch yard's roof bays, the west gable widened over the strip that
        closes the bay on the lane, so the roof covers the whole building
."""
        for a,b,c,d,h,rise in [(266,1032,282,1060,513,99),(282,1043,300,1060,482,75),
                                (300,1043,310,1087.5,481,55)]:
            self.box(a,b,c,d,369,h,BRICK)
            self.gables(262 if a == 266 else a,b,c,d,h,rise,1)
            for j,x in enumerate(range(a+1,c-3,4)):
                # Every bay's windows on one row and one shape, the tall bay's too.
                self.panes(x,b,379,3.45,79,'+y',j%5==1)
            if a != 282:
                # Only clear of the next bay, which starts at v 1043.
                for j in range(2 if a == 266 else 7):
                    self.panes(c,b+1+j*6,379,3.45,79,'+x',j%4==0)
        self.panes(300.95,1087.5,379,3.45,79,'-y',True)
        self.panes(305.55,1087.5,379,3.45,79,'-y')
        for v in range(1061,1086,5):
            self.panel(299.86,v,300,v+3.8,387,446,'-x','miltary_wall/miltary_m04',(64,64))

    def wharf(self):
        B = self.box
        # Flush planking at the high bank, exposed piles on the canal side.
        for v in (1100,1103.75):
            for x in (346.5,349.1):
                B(x,v,x+.45,v+.44,BASE,56,WOOD)
        B(346.35,1099.82,354.9,1104.35,56,70,IRON)
        for i in range(9):
            B(346.25,1099.75+i*.52,355,1100.23+i*.52,70,76,'wood/wood_m02')
        for v in (1100.7,1103.3):
            B(346.51,v-.48,347.47,v+.48,76,81,STEEL)
            for r,lo,hi,t in [(.29,81,103,IRON),(.31,103,108,GOLD),(.42,108,115,IRON)]:
                self.poly([(346.99+r*cos(i*tau/10),v+r*sin(i*tau/10)) for i in range(10)],lo,hi,t)
        self.lamp(347.2,1102,163,185)

    def track_fittings(self):
        B = self.box
        # Paint stays flat against the webs, out of the running lanes.
        for x,v,face,name in [(348,1010.2,'-y','north'),(362,1028.23,'+y','south')]:
            a,b = sorted((v,v+(.04 if face=='-y' else -.04)))
            self.panel(x-2.25,a,x+2.25,b,211,277,face,'ty_switch/'+name,
                       (512,256),'common/nodrawnonsolid')
        # Anchor the contact wires at the shutters. Fill the unlit east turnout.
        for a,c in ((253,254.5),(394.5,395)):
            B(a,1014,c,1028,388,404,BEAM)
        for x in (254.1,393.9):
            for v in (1016,1021,1026):
                self.fixture(x,v,365,520)
                a,c = (253,254.7) if x < 300 else (393.3,395)
                B(a,v-.21,c,v+.21,364,372,IRON)
        self.lamp(383,1019,320,390,'.85 .87 1')
        # Small maintenance cache against the closed fence by bay two.
        # Leave a clear standing position on the east side of the gate post.
        self.crate(393.1,1009.4,178,2.48,True)
        self.drums(391.34,1012.65,178)
        B(388,1008,396,1009,307,920,'common/clip')
        # Cover the outer iron rim as well as the drum body.
        B(390.57,1009,396,1013.4,178,480,'common/clip')
        self.panel(392.1,1009,392.9,1009.26,278,302,'-y','lights/light_c04')
        self.lamp(392.5,1011.95,266,340)

    def drums(self, x, v, floor):
        for dx,dv,skin in [(0,0,'props/barrel_m01'),(1.47,0,'props/barrel_m02'),
                           (.69,-1.34,'props/barrel_m01')]:
            for z,h,r,t in [(0,53,.65,skin),(2,5,.7,IRON),(24,27,.7,IRON),(50,54,.7,IRON)]:
                self.poly([(x+dx+r*cos(i*tau/12),v+dv+r*sin(i*tau/12)) for i in range(12)],
                          floor+z,floor+h,t)
            self.poly([(x+dx+.36+.14*cos(i*tau/8),v+dv+.14*sin(i*tau/8)) for i in range(8)],
                      floor+54,floor+58,STEEL)

    def workshop(self):
        B = self.box
        # The upper storey is lined with the same boards on every interior face.
        B(266,1046,266.15,1059,176,310,WALL)
        B(266.15,1058.85,279,1059,176,310,WALL)
        # Approach from the higher east bank. Two jumps of about 52 units.
        self.crate(284.47,1060.25,61,2.9)
        # Dispatch desk under the wall chart. Leave the gun and doorway axes clear.
        for u in (268,272.6):
            B(u,1057.1,u+.3,1058.8,176,210,IRON)
        B(267.75,1057,273.15,1058.85,210,215,WOOD)
        self.panel(268,1058.65,273,1058.85,222,297,'+y','props/board_cl02m',(512,256),WOOD)
        self.panel(268.1,1057.3,269.4,1058.55,215,240,'+y','ty_switch/meter')
        self.panel(269.4,1057.3,270.75,1058.55,215,240,'+y','ty_switch/breaker',(256,256))
        for u in (269,271.75):
            B(u,1055.75,u+.25,1056.45,176,196,IRON)
        B(268.75,1055.65,272.25,1056.55,196,199,WOOD)
        self.fixture(270.5,1056,310,430)
        self.fixture(295.8,1056,310,370)
        # Lockers on the west return and a cable run into the switchgear.
        for v in (1046.4,1049.7):
            self.panel(266.15,v,267.26,v+3.3,176,275,'+x','props/lockers_c02',(256,256))
        for x in (272.42,272.97):
            self.pipe(x,1058.35,215,310,6)
        for x,v,z,tarp in [(275,1056.7,176,True),(277.2,1056.7,176,False),
                           (275,1056.7,242,False),(278.8,1054.5,176,False),
                           (279.4,1056.7,176,True),
                           (294.6,1056.7,176,False),(296.8,1056.7,176,True),
                           (296.8,1056.7,242,False),(296.7,1044,176,False),
                           (294.5,1044,176,True)]:
            self.crate(x,v,z,tarp=tarp)
        self.drums(273.89,1039.96,176)
        self.panel(292,1044,294.32,1044.2,214,278,'-y','ty_switch/breaker',(256,256))
        self.panel(273,1041,273.85,1044.7,176,283,'+x','props/lockers_c01',(256,256))
        self.fixture(275,1042,310,260)

    def canal_arch(self, u, v, front):
        """A barred culvert cut into the retaining wall at each end of the bed."""
        B = self.box
        # A dark recess behind the grate. Separate keystones follow the arch.
        def span(minimum, maximum):
            return sorted(xy(0,v+front*d)[1] for d in (minimum,maximum))
        def point(i, r):
            a = tau*i/32
            return round(xy(u,v)[0]+r*cos(a)), round(195+.78*r*sin(a))
        self.brushes.append(extrude([point(i,275) for i in range(17)]+
                                  [(xy(u,v)[0]-275,0),(xy(u,v)[0]+275,0)],
                                  'y',*span(0,.14),'ty_switch/culvert',detail=True))
        for i in range(16):
            corners = [point(i,275),point(i+1,275),point(i+1,310),point(i,310)]
            self.brushes.append(extrude(corners,'y',*span(.14,1.38),CONCRETE if i%2 else 'miltary_wall/concrete_c07bcmp',detail=True))
        def bar(a,c,b,d,z,h,t):
            y,Y = sorted([v+front*b,v+front*d])
            B(u+a,y,u+c,Y,z,h,t)
        for a in (-310,275):
            bar(a/30,(a+35)/30,.14,1.38,0,195,CONCRETE)
        for i in range(-10,11):
            a = i*.86
            bar(a-.085,a+.085,.23,.49,0,round(195+.78*(275**2-(30*a)**2)**.5),IRON)
        for z,r in [(121,9.17),(212,9.13),(311,7.53)]:
            bar(-r,r,.49,.79,z,z+10,BEAM)
        # Flush with the stones and far above them: they were a way up and out of the map. Added with the roof clips,
        # for those are not lowered.
        y,Y = sorted([v+front*.01,v+front*1.42])
        self.arch_clips.append((u-10.4,y,u+10.4,Y,0,560,'common/clip'))

    def warehouses(self):
        B = self.box
        # Two connected goods halls behind bay 3. Keep the existing sill,
        # loading canopy and wall light at the original door height.
        # Leave the low section under the two signal-house windows open.
        B(379,1071,406,1099,260,413,BRICK)
        for start,end in ((1071,1084.5),(1085.25,1098.75)):
            self.pitched(379,start,405.5,end,413,82)
            for i in range(3):
                self.panes(379,start+1.1+4.15*i,294,3.15,87,'-x',
                           lit=i==(1 if start==1071 else 0))
            mid = (start+end)/2
            self.panel(378.84,mid-1.6,379,mid+1.6,426,464,'-x',
                       'miltary_wall/miltary_m04',(64,64))
            B(378.55,start,379,end,399,409,BEAM)
            self.lamp(375.8,mid,336,270,'1 .76 .51')
        for i in range(4):
            self.panes(380.25+i*6.4,1071,302,4.7,83,'+y',lit=i==0)
        # Brick boiler flues above the roofline.
        for v,h in ((1076,679),(1080,621)):
            for lo,hi,r,t in [(440,h-36,1.3,BRICK),(h-36,h-13,1.3,CONCRETE),
                              (h-13,h,1.49,IRON)]:
                self.poly([(389+r*cos(i*tau/12),v+r*sin(i*tau/12))
                           for i in range(12)],lo,hi,t)
        # Low loading bays under the upper row of windows.
        for i,v in enumerate(self.loading_bays):
            self.panes(379,v,135,3.8,76,'-x',lit=i==1)
        # North boundary. Set the roof inside the sky shell and project
        # only the sills and pilasters into the yard.
        B(263,922,299,934,482,513,BRICK)
        self.gables(263,922,299,934,513,74,3)
        for i in range(6):
            u = 263.3+6*i
            B(u,934,u+.45,934.46,65,461,BEAM)
            for z in (211,354):
                self.panes(u+1,934,z,4.15,78,'-y',lit=(i+z//100)%4==0)
        B(263,934,299,934.66,451,463,STEEL)
        for u in (268,286):
            self.lamp(u,937,269,405,'1 .78 .54')
        # Facing the basin, roof vents on the upper west storey.
        B(256,1109,274,1149,608,626,BRICK)
        self.pitched(256,1109,274,1149,626,78)
        # Over the windows of the facade below (banks()), at their width.
        bay = (1150-1108.2)/4
        for i in range(4):
            self.panes(274,1108.2+bay*(i+.22),485,bay*.59,73,'+x',lit=i==2)
        self.lamp(277,1136,363,430,'1 .77 .51')
        self.lamp(299,1166,311,490,'1 .78 .59')

    def skyline(self):
        B = self.box
        self.warehouses()
        # Few trees, and none whose crown stands in another's: see-through leaves in layers are the dearest thing in
        # the map.
        for x,v,h in [(296.8,941,445),(361.2,942.9,453),(313,1169,420),(347,1168,434),(361,1162.7,300)]:
            self.tree(x,v,h)
        # Two distant industrial frontages above the canal ends. Leave the
        # spawn rectangles clear and keep the roofline below the sky seal.
        for u,v,front in [(347,934,1),(326,1184,-1)]:
            self.canal_arch(u,v,front)
        for x,v,n,front in [(300,934,5,1),(361,934,5,1),(339,1184,3,-1)]:
            face = '-y' if front > 0 else '+y'
            def wall(a,b,depth,lo,hi,t):
                w = v+front*depth
                B(a,min(v,w),b,max(v,w),lo,hi,t)
            # The canal end's bays are narrower, so its last window clears the corner of the building at u 357.
            pitch, end = (5.6,357) if v == 1184 else (6.6,x+n*6.6)
            for i in range(n):
                u = x+i*pitch
                wall(u,u+.48,.6,55,452,BRICK)
                for z in (199,325):
                    w = v+front*.15
                    self.window_face(u+1,min(v,w),u+pitch-.6,max(v,w),z,z+84,face,(i+z)%4 == 0)
                    wall(u+1,u+pitch-.6,.38,z-8,z,CONCRETE)
            wall(x,end,.85,442,460,STEEL)
            for a in (x+1,x+n*6.6-9):
                w = v-front*8
                B(a,w-2,a+8,w+2,460,533,STEEL)
                B(a-.3,w-2.3,a+8.3,w+2.3,533,541,ROOF)
            for dx,h in ((5,792),(13,704)):
                for z,Z,r,t in [(464,h-52,1.35,BRICK),(h-52,h-16,1.35,CONCRETE),
                                (h-16,h,1.54,IRON)]:
                    self.poly([(x+dx+r*cos(i*tau/12),v-front*3+r*sin(i*tau/12))
                               for i in range(12)],z,Z,t)

    def rooms(self):
        B = self.box
        B(245,1060,279,1093,BASE,343,BRICK,True)
        # Square return at the gun room. The upper opening still covers the landing.
        rooms = [(266,1032,282,1060),(282,1043,300,1060),
                 (300,1043,310,1087.5),(291,1098.3,306.55,1108.15)]
        for r in rooms:
            B(*r,BASE,172,BRICK,True)
            B(*r,172,176,'egypt_floor_sd/wood_c13')
            B(*r,310,328,'miltary_wall/concrete_c07bcmp')
            B(*r,328,369,BRICK)
            B(*r,369,920,'common/clip')
        doors = [(268,1032,272,1033),(281,1047,282,1053),(299,1047,300,1052),
                 (301.8,1086.5,304.5,1087.5),(301.8,1098.3,304.5,1099.45),
                 (291,1100.4,291.75,1103.05)]
        for r in [(266,1032,268,1033),(272,1032,276,1033),(272,1033,273,1046),(266,1033,268,1046),
                  (281,1038,282,1039),(281,1044,282,1047),(281,1053,282,1059),
                  (282,1043,285.9,1044),
                  # Out to the corner: it stopped a unit short (review).
                  (290.9,1043,310,1044),
                  (266,1059,283,1060),(287.5,1059,300,1060),(299,1044,300,1047),(299,1052,300,1053),
                  (299,1058,300,1060),(300,1060,301,1087.5),
                  (309,1044,310,1045),(309,1050,310,1053),(309,1058,310,1062),
                  (309,1067,310,1076),(309,1081,310,1087.5),
                  (301,1086.5,301.8,1087.5),(304.5,1086.5,309,1087.5),
                  (291,1098.3,295,1099.45),(297.65,1098.3,301.8,1099.45),
                  (304.5,1098.3,305.4,1099.45),(305.4,1098.3,306.55,1108.15),
                  (291,1099.45,291.75,1100.4),(291,1103.05,291.75,1107),
                  (291,1107,305.4,1108.15)]:
            B(*r,176,310,WALL)
        for r in doors:
            B(*r,278,310,WALL)
        for r in [(276,1032,282,1033),(281,1033,282,1038),
                  (281,1039,282,1044),(299,1053,300,1058),(285.9,1043,290.9,1044),
                  (283,1059,287.5,1060),(295,1098.3,297.65,1099.45),
                  (309,1076,310,1081),
                  (309,1045,310,1050),(309,1053,310,1058),(309,1062,310,1067)]:
            sill = {(281,1033):190, (283,1059):198}.get(r[:2], 210)
            B(*r,176,sill-5,WALL)
            B(*r,sill-5,sill,BEAM)
            B(*r,288,310,WALL)
        for x,v in [(281,1039),(299,1053)]:
            for off in (2,3.6):
                B(x+.4,v+off,x+.55,v+off+.15,210,288,IRON)
            for i,length in enumerate([.9,.45,.16,.3,.2,.6,1]):
                z = 210+11*i
                B(x,v,x+1,v+length,z,z+11)
                B(x,v+5-length,x+1,v+5,z,z+11)
        for i,length in enumerate([1.3,.7,.3,.6,.25,.6,1.15]):
            z = 210+11*i
            B(276,1032,276+length,1033,z,z+11)
            B(281,1038-length,282,1038,z,z+11)
        B(281,1037,282,1038,190,210)
        B(278,1033,281,1036,176,181,STEEL)
        # Broken pivot and dropped barrel. Compile the tilted gun into
        # world geometry so there is no usable or repairable emplacement.
        for dx,dy in [(-14,-12),(16,-8),(-4,16)]:
            foot = [(-1200+dx+i,-420+dy+j,181) for i,j in [(-2,-2),(2,-2),(2,2),(-2,2)]]
            top = [(x-dx,y-dy,206) for x,y,_ in foot]
            self.brushes.append(loft(foot,top,IRON,detail=True))
        B(279.8,1033.8,280.2,1034.2,204,211,RUST)
        self.entities.append(Entity('misc_model', dict(model='models/mapobjects/tanks_sd/mg42.md3',
                            origin=origin(*xy(280,1034),212), angles='38 15 49', modelscale='1.25')))
        for x,v in [(270,1040),(278,1043),(289,1049),(304,1049),(305,1065),(298,1102),(305,1080)]:
            self.fixture(x,v,310)
        for x,w,v,edge,sill in [(283,4.5,1060,1060.22,198),(295,2.65,1098.3,1098.08,210)]:
            b,d = sorted((v,edge))
            B(x-.2,b,x+w+.2,d,sill-6,sill,CONCRETE)
            B(x-.2,b,x+w+.2,d,288,297,BEAM)
        self.panel(290,1058.87,294,1059,217,277,'+y','props/board_cl02m',(512,256),WOOD)
        self.panel(282,1054,282.18,1057.8,177,279,'+x','props/lockers_c01',(256,256))
        for v in (1045,1053,1062,1076):
            B(308.93,v-.13,309,v+.07,205,290,BEAM)
            B(308.93,v+4.93,309,v+5.13,205,290,BEAM)
        for x in (301,302,307):
            B(x,1044,x+.57,1086.5,294,303,IRON)
        B(301,1060,302,1071,176,280,IRON)
        for v in (1060.3,1063.8,1067.3):
            self.panel(302,v,302.15,v+3.3,182,273,'+x','props/lockers_c02',(256,256))
        B(285.75,1042.8,291.05,1043,204,210,CONCRETE)
        self.workshop()
        for v in (1060.25,1065,1070.45):
            B(301.47,v,301.76,v+.25,280,297,BEAM)
        B(302,1044,308,1045,176,226,STEEL)
        self.panel(302.2,1045,307.8,1045.1,181,222,'-y','props/train_m06',(256,64))
        for x in (303,306):
            B(x,1044,x+.8,1045,226,310,IRON)
        # West hut. The original stair (#1498) runs west to a flat
        # return (#1499), then north to the door in the middle of the wall.
        B(274,1093,283.5,1108.15,BASE,406)
        B(283.5,1098.3,291,1108.15,BASE,171)
        B(283.5,1098.3,291,1108.15,171,176,STEEL)
        B(306.55,1099,311,1107,BASE,406)
        B(279,1060,279.45,1093,BASE,82,CONCRETE)
        B(283.5,1098.3,291,1098.9,176,205,BRICK)
        B(283.5,1098.3,291,1098.9,205,210,CONCRETE)
        for v in (1099,1102,1105):
            B(283.5,v,291,v+.6,360,406,RUST)
            B(283.5,v-.15,291,v+.75,355,360,IRON)
        B(290.7,1100.1,291,1103.35,278,288,IRON)
        B(283.5,1108.15,288,1111.7,BASE,176,PLATE)
        self.panel(282.1,1108.15,282.9,1108.38,251,275,'-y','lights/light_c04')
        self.lamp(282.6,1109,246,320)
        self.stairs(288,1108.15,293.8,1111.7,'-x',32,rails=(1,),rise=12)
        for x,y,X,Y in [(283.5,1108.15,283.65,1111.7),(283.65,1111.55,288,1111.7)]:
            B(x,y,X,Y,213,218,IRON)
            B(x,y,x+.15,y+.15,176,213,IRON)
        self.freight_office()
        self.machine(293.55,1107,176,'+y')
        self.panel(301.75,1106.68,304.8,1107,185,294,'+y','ty_switch/pipes',(128,256))
        self.panel(292.75,1106.76,293.5,1107,215,257,'+y','props/panel_tram2',(128,256))
        self.fixture(287.4,1102.4,355,380)
        self.fixture(297,1104,310,210)
        # Collision 1505–1512. The bridge connects the facing doors
        # directly. The short yard flight joins its west side partway up.
        B(300.85,1087.5,305.4,1098.3,164,176,PLATE)
        B(298.6,1087.5,300.85,1093.45,BASE,164,CONCRETE)
        B(298.6,1087.5,300.85,1093.45,164,176,PLATE)
        self.stairs(294,1087.5,298.6,1093.45,'+x',64,rails=(1,))
        for x,v,V in [(300.85,1093.45,1098.3),(305.25,1087.5,1098.3)]:
            B(x,v,x+.15,V,213,218,IRON)
            for i in range(1+int((V-v)/2)):
                B(x,v+2*i,x+.15,v+2*i+.15,176,213,IRON)
        B(298.75,1093.3,300.85,1093.45,213,218,IRON)
        B(300.85,1093.3,301,1093.45,176,218,IRON)
        # Outside the signal house the towpath runs east, then turns
        # north through the opening at 381. The gallery exits at 391.
        # Carry the last half of the road flush to the retaining wall.
        # Terrain vertices at 368..384 meet the foundation at row 1040.
        B(368,1040,389,1058,BASE,4,WOOD)
        B(389,1040,406,1058,BASE,355,BRICK,True)
        B(383,1032,406,1040,BASE,176,BRICK,True)
        B(384,1033,394,1040,176,180,PLATE)
        B(384,1040,389,1041,176,180,PLATE)
        B(383,1032,388,1033,176,355)
        B(394,1032,406,1040,176,355)
        B(388,1032,394,1033,280,355)
        # The sill climbs from the tracks to the floor.
        self.brushes.append(replace(wedge(rect(388,1032,394,1033),176,178,180,'-y',STEEL,STEEL),detail=True))
        B(387.7,1031.7,394.3,1032,280,290,IRON)
        for x in (387.7,394):
            B(x,1031.7,x+.3,1032,178,280,STEEL)
        B(383,1033,384,1040,176,355)
        for r in [(368,1040,384,1041),(368,1041,369,1044),(368,1050,369,1058),
                  (369,1057,373,1058),(379,1057,383,1058),(388,1057,389,1058)]:
            B(*r,4,355,BRICK,True)
        B(384,1040,389,1041,0,176)
        B(368,1044,369,1050,118,355)
        B(373,1057,379,1058,118,264)
        B(373,1057,373.5,1058,264,355)
        B(378.5,1057,379,1058,264,355)
        # South clerestory clears the neighbouring 260-unit roof.
        B(383,1057,388,1058,4,264)
        for x in (373.5,383):
            B(x,1057,x+5,1058,264,270,CONCRETE)
            B(x,1057,x+5,1058,333,355)
            for dx in (0,2.43,4.86):
                B(x+dx,1057.36,x+dx+.14,1057.64,270,333,IRON)
            B(x+.04,1057.31,x+4.96,1057.69,312,316,IRON)
            B(x,1057,x+5,1058,270,333,'common/clip')
        B(384,1041,389,1046,4,163)
        B(384,1041,389,1046,163,180,PLATE)
        # Recess the rails six units into the flights to leave the aisle open.
        B(384.2,1046,389,1052.2,4,96,STEEL)
        B(384,1052.2,389,1057,4,96,STEEL)
        self.stairs(384.2,1046,389,1052.2,'+y',96,rails=False)
        self.stairs(379,1052.2,384,1057,'+x',0,96,rails=False)
        self.signal_rail()
        self.machine(372,1041,4,'-y')
        self.crate(381.7,1041.4,4,2.3,True)
        self.crate(381.7,1043.7,4,2.3)
        self.crate(381.7,1041.4,73,2.3)
        self.panel(373,1041,379,1041.18,144,234,'-y','xlab_props/panel_m01',(512,256))
        for u in (370.5,380.55):
            self.pipe(u,1041.6,4,355,12)
        B(372,1041,379.7,1043.35,240,251,BEAM)
        self.fixture(376,1042.65,240,460)
        self.panel(371.37,1041,372.17,1041.25,166,190,'-y','lights/light_m11_red_2500',(64,64))
        self.lamp(371.8,1042,177,75,'1 .25 .09')
        # Keep the climbing line clear where the dirt bank wraps the corner.
        for v in (1052,1054):
            B(367.7,v,368,v+.65,0,355,CONCRETE)
        B(367.65,1040,368,1058,230,243,STEEL)
        B(368,1040,406,1058,355,369,ROOF)
        B(383,1032,406,1040,355,369,ROOF)
        for v,V,z,Z in [(1039,1049,369,435),(1049,1059,435,369)]:
            y,Y = xy(0,v)[1], xy(0,V)[1]
            self.brushes.append(extrude([(y,367),(Y,367),(Y,Z),(y,z)],'x',xy(367,0)[0],xy(406,0)[0],ROOF,detail=True))
        B(368,1040,406,1058,369,920,'common/clip')
        B(383,1032,406,1040,369,920,'common/clip')
        for x,v in [(373,1053),(386,1053),(390,1036),(385,1044)]:
            self.fixture(x,v,355,610)
        for x in (372,382,392,402):
            B(x,1058,x+.53,1058.35,3,354,BEAM)
        for x,v in [(376,1058),(391,1032),(270,1032)]:
            front = 1 if v == 1058 else -1
            top = 149 if v == 1058 else 305
            self.panel(x-.42,min(v,v+front*.25),x+.42,max(v,v+front*.25),top-24,top,
                       '-y' if front == 1 else '+y','lights/light_c04',(128,128))
            self.lamp(x,v+front*.77,top-23,200)
        # Close off the alley and the pocket behind the eastern viaduct pier.
        B(379,1058,406,1099,BASE,247,BRICK,True)
        B(379,1058,406,1099,247,260,CONCRETE)
        B(379,1058,406,1099,260,920,'common/clip')
        B(368,1099,406,1107,BASE,406,BRICK,True)
        B(368,1099,406,1107,430,920,'common/clip')
        # Signal house. The former blank window bands carry the exhaust
        # and main feeder. Lit door heads distinguish both playable exits.
        for u in (369.5,370.7):
            self.pipe(u,1058.6,0,350,12)
        self.gables(383,1032,406,1040,369,64,2)
        for u in (395,400):
            self.window_face(u,1031.85,u+3.6,1032,226,296,'+y',False)
            B(u-.13,1031.65,u+3.73,1032,221,226,CONCRETE)
        for u in (369.2,376.4,377.6):
            self.pipe(u,1039.42,height(u,1036)-34,353,12)
        self.panel(371,1039.72,374.8,1040,237,295,'+y','props/train_m06',(256,64))
        self.panel(379.4,1039.78,382,1040,218,257,'+y','props/sign_m2dm',(128,64))
        for v in (1052.8,1054.8):
            self.pipe(367.45,v,-5,330,11)
        B(367,1043.25,368,1050.75,157,166,BEAM)
        self.panel(367.76,1046.6,368,1047.4,125,149,'-x','lights/light_c04',(128,128))
        self.lamp(367,1047,121,250)
        B(368,1058,379,1058.2,332,349,BEAM)
        B(368,1039.78,383,1040,332,349,BEAM)
        for u in (372.77,379):
            B(u,1058,u+.23,1058.42,0,117,BEAM)
        B(371.8,1058,379,1059.7,164,175,ROOF)
        B(372,1059.5,379,1059.75,150,164,BEAM)
        # Sealed service shed. The canal shutter and recessed yard panel
        # are visible from opposite sides of the fence.
        B(348,1077,358.5,1085,BASE,216)
        B(347.7,1076.7,358.8,1085.3,216,226,ROOF)
        self.panel(347.7,1079,348,1083,74,196,'-x','ty_switch/shutter',(512,512))
        for x in (350.5,352.5):
            door = self.panel(x,1085,x+2,1085.24,74,181,'-y','ty_switch/door',(256,512))
            if x == 352.5:
                door.fit['-y'] = (-256,512)
        B(350.3,1085,354.7,1085.38,181,189,BEAM)
        self.panel(352.1,1085,352.9,1085.23,189,213,'-y','lights/light_c04',(128,128))
        self.lamp(352.5,1086,181,225)
        # Flush steel personnel door with frame and no ledge across the brick.
        self.panel(350,1076.82,353,1077,78,191,'+y','ty_switch/door',(256,512))
        for x in (349.82,353):
            B(x,1076.7,x+.18,1077,78,191,BEAM)
        B(349.82,1076.55,353.18,1077,191,199,STEEL)
        B(349.82,1076,353.18,1077,70,78,CONCRETE)
        B(347.4,1078.8,348,1083.2,196,204,STEEL)
        # Inclined boards below the shutter in Canal_Attacker.
        for u in (344,345,346,347):
            ramp = wedge(rect(u,1080,u+1,1083),-48,-32+(u-344)*27,-5+(u-344)*27,
                         '+x',WOOD,WOOD,WOOD)
            ramp.detail = True
            self.brushes.append(ramp)
        self.panel(350,1078,354,1082,226,230,'+z','ty_switch/hatch',(256,256))
        B(347,1050,348,1077,BASE,181,WOOD)
        for v in range(1050,1078,4):
            B(346.7,v-.07,348.2,v+.3,BASE,189,IRON)
        B(348,1050,353,1051,BASE,175,WOOD)
        self.map_doors = doors+[(388,1032,394,1033),(368,1044,369,1050),
                              (373,1057,379,1058)]

    def details(self):
        B = self.box
        for a,b,c,d in [(266,1032,282,1060),(282,1043,300,1060),
                        (300,1043,310,1087.5),(291,1098.3,306.55,1108.15)]:
            for depth,z,h,t in [(.3,338,350,IRON),(.5,350,355,STEEL)]:
                left = a if a in (282,300) else a-depth
                if c in (282,300):
                    B(left,b-depth,c,d+depth,z,h,t)
                    if c == 282:
                        B(c,b-depth,c+depth,1043-depth,z,h,t)
                else:
                    B(left,b-depth,c+depth,d+depth,z,h,t)
                    if a == 300:
                        B(a-depth,1060+depth,a,d+depth,z,h,t)
        for v in (1045,1053,1062,1076):
            B(310,v,310.3,v+5,288,301,IRON)
            B(310,v-.15,310.55,v+5.15,203,210,CONCRETE)
        # The passage under the bridge is a brick one with pillars at its mouths; it was 870 units wide between
        # concrete walls.
        W, E = PASSAGE
        for a, c in ((324, W), (E, 356)):
            B(a, 1009, c, 1028.51, BASE, 138, BRICK)
        for a, c in ((W-2.2, W+.35), (E-.35, E+2.2)):
            for b, d in ((1007.9, 1009), (1028.5, 1029.9)):
                B(a, b, c, d, BASE, 122, BRICK)
                B(a-.15, b-(.15 if b < 1010 else 0), c+.15, d+(.15 if b > 1010 else 0), 122, 133, CONCRETE)
        for v in (1010.5, 1014, 1017.5, 1021, 1024.5, 1027.6):
            B(W, v, E, v+.55, 120, 138, STEEL)
        self.panel(W,1015.5,W+.05,1025.5,2,119,'+x','ty_switch/dive',(512,256),'common/nodrawnonsolid')
        self.panel(E-.05,1011,E,1020,2,119,'-x','ty_switch/shoal',(512,256),'common/nodrawnonsolid')
        # Braced loading bay at the closed end of the former alley.
        self.panel(378.8,1083,379,1089,65,231,'-x','ty_switch/bay3',(512,512))
        # A continuous lintel supported by two steel brackets on the jambs.
        B(376.85,1082.6,379,1089.4,232,242,ROOF)
        for v in (1082.72,1089):
            B(378.57,v-.05,379,v+.30,182,232,BEAM)
            self.brushes.append(extrude([(1707,232),(1720,232),(1759,200),(1759,190)],
                                        'y',xy(0,v+.25)[1],xy(0,v)[1],IRON,detail=True))
        self.fixture(377.98,1086,232,380)
        self.panel(378.73,1065.8,379,1066.6,170,194,'-x','lights/light_c04')
        self.lamp(377.9,1066.2,172,270)
        self.outbuildings()
        # Long brick retaining walls have a darker plinth and concrete cap.
        for x, y, Y in [(245, 1065, 1072), (230, 942, 969), (398, 964, 981)]:
            B(x-.55, y, x+.55, Y, 0, 58, CONCRETE)
            B(x-.7, y, x+.7, Y, 58, 67, STEEL)
            for v in range(y, Y-1, 14):
                B(x-.65, v, x+.65, v+1, 67, 411, BRICK)

    def tree(self, u, v, h, floor=None):
        self.trees.append((u,v,h))
        if floor is None:
            floor = height(u, v)
        x, y = xy(u, v)
        # Trunk and limbs grow thinner outward: square beams stuck out of the crown.
        stem = lambda r, z: [(x+r*cos(i*tau/8), y+r*sin(i*tau/8), z) for i in range(8)]
        self.brushes.append(loft(stem(15, floor-28), stem(6, floor+h*.7), BARK, detail=True))
        # A solid, leafy heart hides the cards and the yard behind it; the cards round it make the outline. Eighteen
        # cards and no heart cost a fifth of the frame from inside a crown (stand.py).
        ring = lambda r, z: [(x+h*r*cos(k*tau/7+u), y+h*r*sin(k*tau/7+u), floor+h*z) for k in range(7)]
        for low, high in (((.13,.44),(.25,.60)), ((.25,.60),(.23,.76)), ((.23,.76),(.10,.90))):
            self.brushes.append(loft(ring(*low), ring(*high), 'ty_switch/leaves_heart', detail=True))
        for i in range(9):
            t = i*2.4+u
            # Narrower to the top: all of one width, the crown was a square block.
            dome = 1-.3*(i/8)**2
            r = h*(.19+.03*(i%3))*(1-.55*(i/8)**2)
            centre = (x+r*cos(t), y+r*sin(t), floor+h*(.48+i*.043))
            # Lean the limbs away from the trunk, with the leaves on the tips.
            start = [(x+dx, y+dy, floor+h*(.28+i*.035)) for dx, dy in [(-5, -5), (5, -5), (5, 5), (-5, 5)]]
            mx, my, mz = (sum(q[k] for q in start)/4 for k in range(3))
            end = [(mx+(X-mx)*.35+r*cos(t), my+(Y-my)*.35+r*sin(t), Z+.2*h) for X, Y, Z in start]
            self.brushes.append(loft(start, end, LIMB, detail=True))      # walked through: one got from limb to roof
            self.brushes.append(Branch(centre, t+1.57*(i%2), .59*h*dome))

    def banks(self):
        B = self.box
        self.skyline()
        # No leaf or limb inside a wall: tools/probe/trees.py finds them (14 trees were).
        for x, v, h in [(308, 1119, 368), (285.1, 1078.6, 334), (355, 1058, 342), (316, 1082, 267),
                        (366, 1089, 335), (372.6, 1076.6, 269), (370, 1118, 364), (328.5, 984.5, 382),
                        (281, 1115.5, 370), (362, 973, 418), (374.5, 967.5, 353), (251, 965, 411),
                        (365, 987, 303)]:
            self.tree(x, v, h)
        # Industrial facades follow the angled quays rather than leaving
        # the long sides of the spawn basin as blank brick.
        for u, v, U, V, sign in [(274, 1108.2, 274, 1150, 1),
                                 (274, 1150, 312, 1184, 1),
                                 (390.6, 1108.4, 357, 1184, -1)]:
            # Leave a clear masonry return where the viaduct joins the facade.
            n = round(hypot(U-u, V-v)/10)
            dx, dy = (U-u)/n, (V-v)/n
            for i in range(n):
                x, y = u+i*dx, v+i*dy
                def panel(f, g, depth, z, h, t):
                    # From the start each time, so neighbours share corners
                    # exactly (a sliver of the steel band overlapped).
                    p, q = u+dx*(i+f), v+dy*(i+f)
                    r, s = u+dx*(i+g), v+dy*(i+g)
                    self.poly([(p, q), (r, s), (r+depth*sign, s), (p+depth*sign, q)], z, h, t)
                panel(0, 1, .48, -60, 107, CONCRETE)
                panel(0, .09, .75, 107, 436, BRICK)
                for z in [154, 316]:
                    panel(.22, .81, .21, z, z+92, IRON)
                    self.fit_window(self.brushes[-1], (i+z//10)%5 == 0)
                    panel(.2, .83, .44, z-8, z, CONCRETE)
                    # A steep clip over the sill, where the mullions stood.
                    at = lambda f, depth: xy(u+dx*(i+f)+depth*sign, v+dy*(i+f))
                    out, back = at(.2, .44), at(.83, .21)
                    top = ((*out, z), (*at(.83, .44), z), (*back, z+24))
                    self.brushes.append(column([at(.2, .21), back, at(.83, .44), out], z, top,
                                               'common/clip', 'common/clip', 'common/clip', detail=True))
                panel(0, 1, .61, 436, 452, STEEL)
        for v in (1062,1072,1082,1092):
            B(378.6,v,379,v+.56,0,247,BEAM)
        for x in (383,387.6,394.1,399):
            B(x,1031.65,x+.34,1032,295,352,BEAM)
        # Paired mooring bitts on a short timber wharf. Keep the west towpath clear.
        self.wharf()
        # Retaining curb, plinth and shutter beside the canal corridor.
        B(310,1044,310.5,1087.5,BASE,42,CONCRETE)
        B(310,1044,310.7,1087.5,42,50,STEEL)
        for v in (1044,1051,1059,1069,1085):
            B(310,v,310.45,v+.55,50,338,BRICK)
        B(353,1094,353.5,1099.55,BASE,163,WOOD)
        B(353,1104.65,353.5,1107,BASE,163,WOOD)
        B(353.5,1094,358,1094.5,BASE,163,WOOD)
        for x in (353.53,355.4,357.7):
            B(x,1094.5,x+.3,1094.72,BASE,169,BEAM)
        for v in (1094,1099.23,1104.65,1106):
            B(352.7,v,353,v+.32,BASE,171,BEAM)
        B(349,958,350,970,BASE,173,WOOD)
        self.monitor_roofs()
        B(301.5,1087.5,304.8,1087.8,278,294,IRON)
        B(301.5,1098,304.8,1098.3,278,294,IRON)
        for x in (294.8,297.65):
            B(x,1098.1,x+.2,1098.3,210,288,STEEL)
        # Light the stair mouths and the two ends of the canal from the walls.
        self.panel(294.24,1033.5,294.48,1034.3,247,271,'-x','lights/light_c04')
        self.lamp(293.38,1033.9,236,335)
        for u,v,sign in [(347,934,1),(326,1184,-1)]:
            for x in (u-11,u+11):
                a,b=sorted((v,v+.27*sign))
                self.panel(x-.4,a,x+.4,b,238,262,'-y' if sign==1 else '+y','lights/light_c04')
                self.lamp(x,v+sign*1.35,230,485)
        # Guide the two lodge climbs and pick out the switch face.
        self.panel(293.75,1108.15,294.55,1108.39,211,235,'-y','lights/light_c04')
        self.lamp(294.15,1109.6,196,390)
        self.panel(300.45,1087.5,301.25,1087.75,261,285,'-y','lights/light_c04')
        self.lamp(300.8,1088.9,237,325)
        self.lamp(333,1012.8,266,145,'.78 .91 1')
        # Avoid a black underpass on clients with default gamma.
        for x, v, z in [(336, 1013, 88), (344.5, 1025, 88), (280, 1085, 272), (307, 1101, 259),
                      (363, 1102, 250), (374, 1059, 142)]:
            self.lamp(x, v, z, 325, '.89 .91 1')

    def game(self):
        e = self.entities
        eye, aim = CAMERAS[0]
        # Free spectators start here and bump into clips: clear of the roof clip under it (tools/probe/starts.py).
        view = origin(*eye[:2],eye[2]+60)
        e.append(Entity('script_multiplayer', dict(scriptname='game_manager', origin=view)))
        for flag in '012':
            e.append(Entity('info_player_intermission', dict(origin=view, target='limbo_0', spawnflags=flag)))
        # What the limbo menu shows beside each objective. The game asks for number 0
        # for the overview, and looks from 32 under the camera (g_mover.c).
        for n,((x,y,z),aim) in CAMERAS.items():
            e.append(Entity('info_limbo_camera', dict(origin=origin(x,y,z+32), target=f'limbo_{n}', objective=str(n))))
            e.append(Entity('info_notnull', dict(origin=origin(*aim), targetname=f'limbo_{n}')))
        # 32 places in every start, in one block round where the twelve stood.
        ground = lambda x, y: height(320+x/SCALE, 1020-y/SCALE)+42
        e += logic.start_block('allies', 'allies_points', ALLIED_STARTS[0], 90, 71, 8, 4, 72, 75, ground, True)
        e += logic.start_block('axis', 'axis_points', (-261, 2233), 270, 268, 8, 4, 68, 68, ground, True)
        e.append(logic.start_marker('Gas Works', (-261, 2233, 137), 'axis_base', 'axis'))
        # The switch has two solid cheek walls, open toward the north
        # track. They screen a crouched engineer from both ends of the bridge.
        # Player clips protect the top of the recess even after detonation.
        cabinet = [solid(329.25,1010.2,336.85,1011.2,178,297,IRON)]
        for x in (328,336.85):
            self.box(x,1010.2,x+1.25,1011.85,178,313,BEAM)
            for lo,hi,t in [(178,194,CONCRETE),(194,201,GOLD),(201,269,CONCRETE)]:
                self.box(x+.2,1011.85,x+1.05,1014.3,lo,hi,t)
            self.box(x+.15,1011.85,x+1.1,1014.3,269,275,STEEL)
            self.box(x,1010.2,x+1.25,1014.3,178,480,'common/clip')
            for dx in (.25,.94):
                self.box(x+dx,1011.85,x+dx+.08,1011.92,277,306,GOLD)
        self.box(329.25,1010.2,336.85,1011.35,297,305,BEAM)
        # One vertical player plane, flush with the forwardmost gauge, from
        # floor to above the signal head. No crouch pocket or ledge on either smaller panel.
        self.box(329.25,1010.2,336.85,1011.9,178,480,'common/clip')
        cabinet.append(solid(331.7,1011.2,334.4,1011.75,181,255,GOLD))
        for x,X,z,h,t,sz in [(331.9,334.2,207,242,'props/controlpanel_c02',(128,64)),
                             (332.27,333.83,244,251,GREEN,(32,32)),
                             (332.2,333.9,186,202,'props/train_m06',(256,64)),
                             (329.68,331.34,195,247,'ty_switch/breaker',(256,256)),
                             (334.76,336.42,195,247,'ty_switch/meter',(128,128))]:
            v = 1011.75 if x>=331.7 and X<=334.4 else 1011.2
            panel = solid(x,v,X,v+.14,z,h,STEEL)
            panel.textures['-y'] = t
            panel.fit['-y'] = sz
            cabinet.append(panel)
        self.box(329.25,1011.2,336.85,1013.65,178,181,PLATE)
        for x in (329.25,336.55):
            self.box(x,1011.2,x+.3,1013.65,181,182,GOLD)
        self.box(329.55,1013.45,336.55,1013.65,181,182,GOLD)
        for x in (329,331,333,335,337):
            self.box(x,1014.8,x+.7,1017.2,181,184,GOLD)
        # Rest the threshold on the sleepers, clear of their end faces.
        self.box(329,1018.2,338,1018.8,181,184,STEEL)
        e.append(Entity('func_explosive', dict(scriptname='switchbox', targetname='switchbox', type='metal', mass='450'), cabinet))
        self.track_fittings()
        # Fixed side panels and recessed yellow threshold mark the open gate.
        # Engineers stand to the side of the moving parts with pliers.
        for x in (376,386):
            self.box(x-.1,1007.8,x+2.1,1010.2,176,480,"common/clip")
            self.box(x,1008,x+2,1010,176,327,IRON)
            self.box(x-.1,1007.75,x+2.1,1010.25,299,308,GOLD)
            for z in range(188,292,15):
                for v in (1007.85,1010):
                    self.box(x+.2,v,x+1.8,v+.15,z,z+7,STEEL)
        self.box(378,1009,386,1009.4,178,178.25,GOLD)
        self.box(373,1009,376,1011.5,178,480,'common/clip')
        # The gate's control, as the Side Gate's generator: whole while the gate is up, burnt out otherwise. Both stay
        # inside the clip above, so players meet the same shape.
        n = len(self.brushes)
        self.box(373,1009,376,1011.4,178,271,IRON)
        for z in (187,262):
            self.box(373,1011.4,376,1011.5,z,z+6,GOLD)
        self.panel(373.25,1011.4,375.75,1011.5,196,243,'-y','props/controlpanel_c02',(128,64))
        self.panel(373.7,1011.4,375.3,1011.5,248,257,'-y',GREEN,(32,32))
        control = self.brushes[n:]
        del self.brushes[n:]
        self.box(373,1009,376,1010.3,178,271,DARK)
        for x in (373,375.75):
            self.box(x,1010.3,x+.25,1011.4,178,271,IRON)
        self.box(373.25,1010.3,375.75,1011.4,178,196,IRON)
        self.box(373.25,1010.9,375.75,1011.4,257,271,IRON)
        self.box(373,1011.4,376,1011.5,187,193,GOLD)
        self.box(373.7,1011.4,375.3,1011.5,260,267,DARK)
        self.panel(373.25,1010.3,375.75,1010.4,196,257,'-y','ty_switch/panel_burnt',(256,128))
        # Its front plate, fallen in, and what dropped out of it.
        y = lambda v: xy(0,v)[1]
        self.brushes.append(extrude([(y(1011.35),196),(y(1010.55),229),(y(1010.45),227),(y(1011.2),196)],'x',
                                    xy(374.1,0)[0],xy(375.6,0)[0],IRON,detail=True))
        self.box(373.4,1010.6,373.85,1011.1,196,203,DARK)
        wreck = self.brushes[n:]
        del self.brushes[n:]
        # The board is attached to the control cabinet, clear of the engineer's feet.
        self.box(373,1009,376,1011.4,271,316,IRON)
        self.box(371.5,1009,373,1009.4,178,307,BRICK)
        self.box(371.5,1009.4,373,1009.55,289,301,BEAM)
        self.panel(373.1,1011.4,375.9,1011.5,272,315,'-y','ty_switch/build_gate',(512,256))
        self.fixture(374.5,1011.83,327,165)
        for u in (373.78,375.02):
            self.box(u,1010.76,u+.2,1011.4,316,323,BEAM)
        # Both generators fall to every explosive, but the engine's class for that (1) gives them no marker once they
        # are built and lets no dynamite be set on them. They stay class 2 and only show class 1's icon, the grenade.
        e.append(Entity('trigger_objective_info',dict(scriptname='east_build',target='east_control',
                        track='the East Gate',shortname='East Gate',spawnflags='2',customaxisimage=logic.GRENADE_ICONS['axis']),
                        [solid(372.8,1011.5,376.2,1013.85,178,278,'common/trigger')]))
        gate = [solid(378,1009,386,1010,176,304,STEEL)]
        gate.extend(solid(378,1008.9,386,1010.1,z,z+7,IRON) for z in range(182,304,28))
        x,y = xy(382,1009.5)
        # Whoever stands on the gate as it comes up is pushed off on the Axis side, before he can look over the walls.
        e.append(Entity('trigger_multiple',dict(target='east_push',wait='0.3'),[solid(378,1008.9,386,1010.1,300,420,'common/trigger')]))
        e.append(Entity('target_push',dict(targetname='east_push',speed='260',angle='90',origin=origin(x,y,340))))
        # It sinks into the deck, which is solid far below. Compiled where it stands shut, for its light.
        e.append(Entity('script_mover',dict(scriptname='east_gate',targetname='east_gate',spawnflags='2',origin=origin(x,y,176)),gate))
        for word,z in (('up',176),('down',40)):
            e.append(Entity('path_corner',dict(targetname=f'east_gate_{word}',origin=origin(x,y,z))))
        # Its generator falls to Axis explosives as the Side Gate's does to Allied ones: a hull round the cabinet
        # counts 1000 points, and a caulk brush buried under the deck moves the middle of the control's bounds, which
        # a blast must see, out in front of the cabinet, so a satchel or dynamite there destroys it at once.
        control.append(solid(374.4,1016,374.6,1016.2,160,164,'common/caulk'))
        # 2 solid, 4 explosive damage only, 8 resurrectable, 32 Allied.
        e.append(Entity('script_mover',dict(scriptname='east_hull',targetname='east_hull',
                        spawnflags='46',health='1000',description='East Gate'),
                        [solid(372.97,1009.45,376,1011.53,178,316,'common/caulk')]))
        e.append(logic.hint_through('east_control',solid(372.94,1009.4,376.03,1011.56,178,272,'common/trigger')))
        e.append(Entity('func_constructible',dict(scriptname='east_control',targetname='east_control',
                        spawnflags='8'),control))
        e.append(Entity('func_static',dict(scriptname='east_wreck',targetname='east_wreck'),wreck))
        icon = logic.DYNAMITE_ICON
        e.append(Entity('trigger_objective_info', dict(scriptname='plant', target='switchbox', track='the Track Switch',
                        shortname='Switch', spawnflags='17', customalliesimage=icon, customaxisimage=logic.DEFEND_ICONS['switch']),
                        [solid(329.25, 1011.2, 336.85, 1013.6, 176, 305, 'common/trigger')]))
        # A solid mass behind the backyard goes.
        self.drop(lambda u0,v0,u1,v1,z0,z1,n: n(u0,245) and n(v0,1060) and n(u1,279) and n(v1,1093))
        # The canal behind the viaduct gates takes the place of the switch yard walls there.
        self.drop(lambda u0,v0,u1,v1,z0,z1,n: n(u0,230) and n(v0,1065) and n(u1,245) and n(v1,1194))
        self.drop(lambda u0,v0,u1,v1,z0,z1,n: n(u0,245) and n(v0,1072) and n(u1,253) and n(v1,1194))
        self.drop(lambda u0,v0,u1,v1,z0,z1,n: u0>244.2 and u1<245.8 and n(v0,1065) and n(v1,1072))
        # The the switch yard block beyond the canal stays: it carries the warehouse facing the basin (it was dropped
        # in). The timber beside the thick wash wall comes forward to the slimmer wall.
        self.drop(lambda u0,v0,u1,v1,z0,z1,n: n(u0,255.5) and n(v0,981) and n(u1,256) and n(v1,1008))
        self.drop(lambda u0,v0,u1,v1,z0,z1,n: n(u0,253) and n(v0,1008) and n(u1,258) and n(v1,1009))
        # The switch yard's basin facades: panes and glazing bars shared their top and bottom planes.
        for b in self.brushes:
            if hasattr(b,'planes') and {t for *_,t in b.planes} <= {GLASS,'tobruk_windows_sd/tobruk_windows_bright'}:
                flat = [i for i,(a,c,d,t) in enumerate(b.planes) if a[2] == c[2] == d[2]]
                ys = [q[1] for i,pl in enumerate(b.planes) if i not in flat for q in pl[:3]]
                zs = sorted(b.planes[i][0][2] for i in flat)
                if len(flat) == 2 and zs[1]-zs[0] == 92 and ys and 1020-max(ys)/30 > 1100:
                    for i in flat:
                        a,c,d,t = b.planes[i]
                        z = a[2]+1 if a[2] == zs[0] else a[2]-1
                        b.planes[i] = ((a[0],a[1],z),(c[0],c[1],z),(d[0],d[1],z),t)
            # Spawn bridge piers end inside their caps instead of level with them.
            elif (hasattr(b,'mins') and b.maxs[2] == 406 and b.mins[2] == BASE
                  and any(abs(b.mins[0]-xy(x,0)[0]) < .5 and abs(b.maxs[0]-xy(x+5,0)[0]) < .5 for x in (274,311,363,398))
                  and abs(b.maxs[1]-xy(0,1099)[1]) < .5):
                b.maxs = (*b.maxs[:2],400)
        self.brushes = [b for b in self.brushes if not hasattr(b,'mins') or b.mins[0] < b.maxs[0]]
        self.side_gate()
        for ent in self.entities:
            if ent.keys.get('scriptname') == 'plant':
                ent.keys['targetname'] = 'switch_zone'
                # Plantable out to the yellow sleepers and the threshold.
                ent.brushes = [solid(329.25,1011.2,336.85,1018.8,176,305,'common/trigger')]
        level = lambda x, y: 219
        self.entities += logic.start_block('allies','allies_next',ALLIED_STARTS[1],180,180,8,4,56,75,level)
        self.entities += logic.start_block('axis','axis_next',(-5526,-591),90,70,8,4,64,72,level)
        self.entities.append(logic.start_marker('Freight',(-5526,-591,227),'axis_west','axis'))
        icon = logic.DYNAMITE_ICON
        # Every objective is on from the start, and on the map. A server that forces every stage switches the
        # carriage's zone off until the second, and its sign with it: `car_mark` stands in. The generator's stays
        # while it runs, in the very place of the engine's own, which only the Allies see.
        for name,(u,v,z),long,short,flags,pics in (
                ('car_mark',(189.81+CAR_SHIFT,1021,273),'the Blocker Carriage','Carriage',19,
                 dict(customalliesimage=icon,customaxisimage=logic.DEFEND_ICONS['carriage'])),
                ('generator_mark',(211.9,979.8,YARD+24),'the Generator','Generator',3,
                 dict(customalliesimage=logic.GRENADE_ICONS['allies'],customaxisimage=logic.DEFEND_ICONS['generator']))):
            x,y = map(round,xy(u,v))
            self.entities.extend([
                Entity('misc_commandmap_marker',dict(targetname=name,scriptname=name,origin=origin(x,y,z))),
                # Its zone hangs in the sky: nobody touches it.
                Entity('trigger_objective_info',dict(targetname=name+'_toi',target=name,track=long,shortname=short,spawnflags=str(flags),**pics),
                       [Box((x-8,y-8,700),(x+8,y+8,716),dict.fromkeys(FACE_NAMES,'common/trigger'),detail=True)])])
        self.entities.extend([
            Entity('func_explosive',dict(scriptname='coupler',targetname='coupler',type='metal',mass='650'),
                   [solid(189.74+CAR_SHIFT,1019.6,189.88+CAR_SHIFT,1022.4,233,314,STEEL)]),
            Entity('trigger_objective_info',dict(scriptname='charge',targetname='car_zone',target='coupler',
                   track='the Blocker Carriage',shortname='Carriage',spawnflags='17',
                   customalliesimage=icon,customaxisimage=logic.DEFEND_ICONS['carriage']),
                   [solid(189.9+CAR_SHIFT,1019,200.2+CAR_SHIFT,1023,230,340,'common/trigger')])])
        # The dynamite sign wherever one can plant inside: over the floor and both ends.
        for q in ((189.9,1018.6,200.2,1023.4,FLOOR,FLOOR+2),(190.09,1019,190.15,1023,FLOOR+2,340),(199.95,1019,200.01,1023,FLOOR+2,340)):
            sign = logic.hint_through('coupler',solid(q[0]+CAR_SHIFT,q[1],q[2]+CAR_SHIFT,*q[3:],'common/trigger'))
            sign.keys['targetname'] = 'car_hint'
            self.entities.append(sign)
        self.rework()
        self.underpass()
        self.hall_lofts()
        self.lane_fixes()
        self.yard_fixes()
        self.canal_stair()
        self.dressing()
        self.east_end()
        self.review_1122()
        self.review_1211()
        self.canal_fences()
        self.ambience()
        # Every MG is a broken decoration: the switch yard's tank MG on its broken pivot gives way to the same broken
        # MG.
        self.entities = [e for e in self.entities
                         if not (e.classname == 'misc_model' and 'mg42' in e.keys.get('model',''))]
        self.broken_mg('mg_house',280,1034,200,15)
        self.chimneys()

    # Clip tops lowered to what players can reach, per stage; {} builds
    # them uncapped (tools/trainyard_clipcaps.py).
    clip_caps = None

    def cap_clips(self):
        """Free spectators collide with player clip, and clip columns ran up to
        the sky over every roof (21 notes). Each clip now stops
        16 units above the highest a player can get near it, with a strafe
        jump and a teammate boost; one nobody can reach goes. The caps come
        from tools/trainyard_clipcaps.py, one file per stage, and the reach
        checks hold each build to the same reachable ground."""
        if self.clip_caps is None:
            path = Path(__file__).with_name(self.stage.name+'_clipcaps.json')
            self.clip_caps = json.loads(path.read_text())['caps'] if path.exists() else {}
        key = lambda b: ','.join(f'{v:.1f}' for v in (*b.mins, *b.maxs))
        def capped(brushes):
            keep = []
            for b in brushes:
                if hasattr(b,'mins') and set(b.textures.values()) == {'common/clip'} and key(b) in self.clip_caps:
                    top = self.clip_caps[key(b)]
                    if top is None:
                        continue
                    b = replace(b,maxs=(*b.maxs[:2],top))
                keep.append(b)
            return keep
        self.brushes = capped(self.brushes)
        # The flank gates' clips ride with their leaves.
        for e in self.entities:
            if e.brushes:
                e.brushes = capped(e.brushes)

    # The layout's own shaders and painted boards, added by tools/trainyard.py.
    extra_shaders = SHADERS

    arch_clips = ()

    # A dimmer, paler moon in place of the low bright sun.
    sun = 'q3map_sun 0.55 0.66 1 60 163 36'

    extra_boards = [('supplies', supplies), ('hochspannung', hochspannung), ('semaphore', semaphore),
                    ('grime', grime), ('rauchen', rauchen), ('wallgrime', wallgrime),
                    ('chalk', chalk), ('chalk_cat', chalk_cat)]

    # Rooms below ground that the command map shades (tools/trainyard_cmap.py).
    underground = [(182,970,227,1048)]

    def drop(self, test):
        """Remove inherited brushes whose plan bounds (u0,v0,u1,v1,z0,z1) pass test."""
        def bounds(b):
            (x0,y0,z0),(x1,y1,z1) = b.mins,b.maxs
            return 320+x0/30,1020-y1/30,320+x1/30,1020-y0/30,z0,z1
        near = lambda a,b: abs(a-b) < .02
        keep = []
        for b in self.brushes:
            if hasattr(b,'mins') and test(*bounds(b), near):
                continue
            keep.append(b)
        self.brushes = keep

    def vault(self, u, v, end, radius, spring, top, rise, t=BRICK):
        """Segmental masonry head, spanning the full depth of a passage."""
        x,y = xy(u,v)
        Y = xy(u,end)[1]
        curve = [(x+round(radius*cos(pi*i/12)),spring+round(rise*sin(pi*i/12)))
                 for i in range(13)]
        for (a,b),(c,d) in zip(curve,curve[1:]):
            self.brushes.append(extrude([(a,b),(c,d),(c,top),(a,top)],
                                        'y',Y,y,t,detail=True))

    def ground(self, a, b, c, d, heights, t=TURF):
        """Ground over a plan rect with corner heights at (a,b), (c,b), (c,d),
        (a,d). A warped quad splits into two triangles."""
        corners = [(*xy(u,v),z) for (u,v),z in zip(((a,b),(c,b),(c,d),(a,d)),heights)]
        z0,z1,z2,z3 = heights
        parts = [corners] if abs(z0+z2-z1-z3) < 1e-6 else [corners[:3],[corners[0],*corners[2:]]]
        for part in parts:
            self.brushes.append(column([(x,y) for x,y,_ in part],BASE,tuple(part[:3]),t,t))

    def truss_v(self, b, d, u, z, height, n):
        """The switch yard truss turned to run along v: flanges and two diagonal webs."""
        for h in (z, z+height):
            self.box(u, b, u+.75, d, h, h+12, BEAM)
        for i in range(n):
            y = xy(u, b+(d-b)*i/n)[1]
            Y = xy(u, b+(d-b)*(i+1)/n)[1]
            x = xy(u, b)[0]
            for j,(low,high) in enumerate(((z+12,z+height-10),(z+height-10,z+12))):
                left = x+2+j*10
                self.brushes.append(extrude([(y,low),(y,low+10),(Y,high+10),(Y,high)],
                                            'x',left,left+8,BEAM,detail=True))

    def wall_u(self, v0, v1, u0, u1, z0, z1, holes, t=BRICK):
        """Wall running along u, holes (a, c, lo, hi, rise): arched when rise."""
        B = self.box
        x = u0
        for a,c,lo,hi,rise in sorted(holes):
            if a > x:
                B(x,v0,a,v1,z0,z1,t)
            if lo > z0:
                B(a,v0,c,v1,z0,lo,t)
            top = hi+rise
            if rise:
                self.vault((a+c)/2,v0,v1,(c-a)*15,hi,top,rise,t)
            if top < z1:
                B(a,v0,c,v1,top,z1,t)
            x = c
        if x < u1:
            B(x,v0,u1,v1,z0,z1,t)

    def wall_v(self, u0, u1, v0, v1, z0, z1, holes, t=BRICK):
        """Wall running along v, holes (a, c, lo, hi) with flat heads."""
        B = self.box
        y = v0
        for a,c,lo,hi in sorted(holes):
            if a > y:
                B(u0,y,u1,a,z0,z1,t)
            if lo > z0:
                B(u0,a,u1,c,z0,lo,t)
            if hi < z1:
                B(u0,a,u1,c,hi,z1,t)
            y = c
        if y < v1:
            B(u0,y,u1,v1,z0,z1,t)

    def bars(self, a, b, c, d, z, h, step=1.0):
        """Iron window bars across an opening, close enough to stop a player."""
        along_u = c-a > d-b
        n = round(((c-a) if along_u else (d-b))/step)
        for i in range(1,n):
            if along_u:
                u = a+(c-a)*i/n
                self.box(u-.06,b,u+.06,d,z,h,IRON)
            else:
                v = b+(d-b)*i/n
                self.box(a,v-.06,c,v+.06,z,h,IRON)

    def fence(self, a, b, c, d, z=178, h=290):
        """Iron palings, so the scenery behind stays visible."""
        along_u = c-a > d-b
        n = round(((c-a) if along_u else (d-b))/.5)
        for i in range(n):
            if along_u:
                u = min(a+.2+i*.5,c-.3)
                self.box(u,b,u+.1,d,z,h,IRON)
            else:
                v = min(b+.2+i*.5,d-.3)
                self.box(a,v,c,v+.1,z,h,IRON)
        # Rails stand a few units proud of the palings: closer offsets snap
        # onto the paling faces when the map is written.
        for lo in (z+10,h-14):
            if along_u:
                self.box(a,b-.1,c,d+.1,lo,lo+5,BEAM)
            else:
                self.box(a-.1,b,c+.1,d,lo,lo+5,BEAM)

    def works(self):
        """FTL Delivery Building, its MG annex and the backyard.

        One tall brick building faces the tracks. The two middle bays are open
        arches into a hall that rises to the rafters. A catwalk runs behind the
        front wall, past boarded arched windows, from the west door and the
        outside stair, and a straight stair climbs to it from the back wall. A
        door beside that stair leads up into the MG room in the low annex
        behind. The MG window looks east down the alley. The hallway left of
        the window climbs and turns right into the storage loft, whose door
        opens onto the alley.
        """
        # The building is drawn where it stood and then moved three units north, so its front is flush with the wash
        # wall and the dead strip between them is gone.
        marks = len(self.brushes),len(self.entities)
        self.ftl_shell()
        self.ftl_hall()
        self.ftl_mg()
        self.ftl_stair()
        self.shift_v(*marks,FTL_SHIFT)
        self.ftl_ground()
        self.ftl_backyard()

    def shift_v(self, nb, ne, dv):
        """Move everything added since the marks by dv plan units along v."""
        dy = -dv*30
        move = lambda p: (p[0],p[1]+dy,*p[2:])
        for b in self.brushes[nb:]+[b for e in self.entities[ne:] for b in e.brushes]:
            if hasattr(b,'mins'):
                b.mins,b.maxs = move(b.mins),move(b.maxs)
            elif hasattr(b,'planes'):
                b.planes = [(move(a),move(c),move(d),t) for a,c,d,t in b.planes]
                b.inside = move(b.inside)
            else:
                b.centre = move(b.centre)
        for e in self.entities[ne:]:
            if 'origin' in e.keys:
                x,y,z = e.keys['origin'].split()
                e.keys['origin'] = origin(float(x),float(y)+dy,float(z))

    def boards(self, a, b, c, d, lo, hi):
        """Planks nailed across an opening, with narrow gaps between them."""
        n = max(3, round((hi-lo)/18))
        for i in range(n):
            z0 = round(lo+(hi-lo)*i/n)+1
            z1 = round(lo+(hi-lo)*(i+1)/n)-1
            if c-a > d-b:
                self.box(a-.1,b,c+.1,d,z0,z1,WOOD)
            else:
                self.box(a,b-.1,c,d+.1,z0,z1,WOOD)

    def facade(self, v0, v1, u0, u1, z0, z1, holes, t=BRICK):
        """A wall along u with openings stacked in columns: (a, c, lo, hi, rise)."""
        B = self.box
        columns = {}
        for a,c,lo,hi,rise in holes:
            columns.setdefault((a,c),[]).append((lo,hi,rise))
        x = u0
        for (a,c),openings in sorted(columns.items()):
            if a > x:
                B(x,v0,a,v1,z0,z1,t)
            z = z0
            for lo,hi,rise in sorted(openings):
                if lo > z:
                    B(a,v0,c,v1,z,lo,t)
                if rise:
                    self.vault((a+c)/2,v0,v1,(c-a)*15,hi,hi+rise,rise,t)
                z = hi+rise
            if z < z1:
                B(a,v0,c,v1,z,z1,t)
            x = c
        if x < u1:
            B(x,v0,u1,v1,z0,z1,t)

    def ftl_ground(self):
        """Ground round the moved building: the verge and the stair yard."""
        B = self.box
        # The stair yard ends at the south wall, which now runs on flush to the annex.
        B(171,1032,180,1054,BASE,178,TURF,True)
        # The wash wall runs on to the lane, closing the pocket beside it. It stops short of the moved building's
        # corner pilaster. On to the fence and the brick beside it: a slit of 12 units was left.
        B(253,1029.15,255.5,1032.2,BASE,414,WALL,True)

    def ftl_shell(self):
        B = self.box
        # Floors: the hall two steps below the verge, everything else level. The hallway is a unit deeper, to the back
        # facade.
        B(181,1036,213.5,1050,BASE,146,WOOD,True)
        # The hallway is a unit wider again and the house ends at its east wall at u 247.5.
        B(214.5,1036,246.5,1043,BASE,178,WOOD,True)
        B(214.5,1043,219.5,1050,BASE,178,WOOD,True)
        B(181,1051,226.5,1064,BASE,178,WOOD,True)
        # Twice the old height. The two middle bays are open arches and the outer ones are barred and boarded. Above
        # them, arched windows are boarded at catwalk level, with a high row along the whole front. Every opening in a
        # bay shares its width, so the masonry between stacked openings never overlaps.
        holes = []
        for c in (184.5,193.5,202.5,211.5,220.5,229.5,238.5,247.5):
            w = 3 if c in (193.5,202.5) else 2
            if c in (193.5,202.5):
                holes.append((c-w,c+w,178,290,30))
            elif c < 216:
                holes.append((c-w,c+w,205,290,25))
            if c < 216:
                holes.append((c-w,c+w,372,440,24))
            holes.append((c-w,c+w,560,628,22))
        # Only the hall keeps its height: east of it the wing is one storey, as tall as the MG annex.
        holes = [h for h in holes if h[1] <= 227.5]
        self.facade(1035,1036,180,227.5,BASE,FTL_TOP,holes)
        self.facade(1035,1036,227.5,247.5,BASE,WING_TOP,[])
        for a,c,lo,hi,rise in holes:
            if lo > 178:
                # Sills sit outside the wall face only, clear of the jambs.
                B(a-.2,1034.6,c+.2,1035,lo-6,lo,CONCRETE)
                self.bars(a,1035.3,c,1035.45,lo,hi+rise-2)
                self.boards(a,1035.6,c,1035.8,lo,hi+rise)
        piers = [(max(180,u-.5),u+.5) for u in range(180,245,9)]+[(246.5,247.5)]
        for a,c in piers:
            B(a,1034.6,c,1035,BASE,FTL_TOP if c < 227.5 else WING_TOP,BRICK)
        # String courses between the pilasters, flush with their faces and against the wall. The wing's stop at its
        # eaves, and the hall's run on to its corner.
        hall = ((350,360),(530,540),(FTL_TOP-14,FTL_TOP))
        wing = ((350,360),(WING_TOP-12,WING_TOP))
        for (_,a),(c,_) in zip(piers,piers[1:]):
            for x0,x1,courses in ((a,min(c,227.5),hall),(max(a,227.5),c,wing)):
                if x1 > x0:
                    for lo,hi in courses:
                        B(x0,1034.6,x1,1035,lo,hi,CONCRETE)
        # West wall with the catwalk door, the east wall on the lane, and the back wall with doors to the MG room and
        # the MG hallway. East of the annex the building is only as deep as the hallway, right to the lane, so the
        # alley opens up behind it. The alley door is in its end.
        self.wall_v(180,181,1036,1050,BASE,FTL_TOP,[(1036.3,1039.3,344,450)])
        B(246.5,1036,247.5,1043,BASE,WING_TOP,BRICK)
        self.facade(1050,1051,180,227.5,BASE,FTL_TOP,
                    [(196.6,202.6,178,290,30),(215,219,BASE,300,0)])
        # The annex door is an arch the size of the track arches, with the same step down into the hall.
        B(196.6,1049,202.6,1050,146,162,WOOD)
        B(215,1050,219,1051,BASE,178,WOOD)
        B(219.5,1043,227.5,1050,BASE,FTL_TOP,BRICK,True)
        # The wing's back facade, with the alley door, one storey high.
        self.facade(1043,1044,227.5,247.5,BASE,WING_TOP,[(239.9,243.9,BASE,290,0)])
        B(239.9,1043,243.9,1044,BASE,178,WOOD)
        # One row of windows a side, centred in the bays, at hallway height.
        for c in (230.5,238.5):
            self.panes(c-1.5,1035,232,3,95,'+y',c == 238.5)
        for c in (230.5,235.2):
            self.panes(c-1.5,1044,232,3,95,'-y',c == 230.5)
        self.ftl_roof(FTL_TOP,120)
        # A little roof of its own over the wing, and a chimney.
        self.pitched(227.5,1035,247.5,1044,WING_TOP,58)
        self.chimney(243.5,1041.4,WING_TOP,WING_TOP+82)

    def ftl_roof(self, top, rise):
        """One pitched roof over the hall, which sees its lining. The east
        wing is one storey under a little roof of its own."""
        left, south, right, north = rect(180,1035,255.5,1051)
        mid = (south+north)/2
        ridge = top+rise
        def run(points, lo, hi, tex):
            self.brushes.append(extrude(points,'x',lo,hi,tex,detail=True))
        hall = xy(181,0)[0], xy(213.5,0)[0]
        wing = xy(227.5,0)[0]
        # The roof covers the hall alone and overhangs its east gable as far as its west one.
        for end in (south,north):
            edge = end+(-10 if end == south else 10)
            bottom = top-round(10*rise/abs(end-mid))
            spans = [(left-10,wing+10,mid,ridge)]
            for lo,hi,stop,z in spans:
                run([(edge,bottom),(stop,z),(stop,z+8),(edge,bottom+8)],lo,hi,ROOF)
                for x in range(round(lo)+35,round(hi)-10,120):
                    run([(edge,bottom+8),(stop,z+8),(stop,z+11),(edge,bottom+11)],x,x+4,IRON)
            run([(end,top),(mid,ridge-10),(mid,ridge)],*hall,WOOD)
        for u in (180,213.5):
            x = xy(u,0)[0]
            run([(south,top),(north,top),(mid,ridge)],x,x+30,BRICK)
        x = xy(226.5,0)[0]
        run([(south,top),(north,top),(mid,ridge)],x,x+30,BRICK)
        # The ridge cap ends where the ridge does.
        self.box(179.57,1042.85,227.93,1043.15,ridge+8,ridge+14,STEEL)
        # A chimney on the back slope over the hallway.
        self.chimney(220,1047.5,top,ridge+18)

    def chimney(self, u, v, z, h):
        """A brick stack with a concrete cap and two iron pots."""
        B = self.box
        B(u-1,v-1,u+1,v+1,z,h,BRICK)
        B(u-1.15,v-1.15,u+1.15,v+1.15,h,h+8,CONCRETE)
        for du in (-.45,.45):
            self.poly([(u+du+.28*cos(i*tau/10),v+.28*sin(i*tau/10)) for i in range(10)],h+8,h+30,IRON)

    def ftl_hall(self):
        B = self.box
        CAT = 344
        # Steps down from both arches, in the floor's own timber. Only down.
        for c in (193.5,202.5):
            B(c-3,1036,c+3,1037,146,162,WOOD)
        # The east wall and the stair moved west to make room for the hallway.
        B(213.5,1036,214.5,1050,BASE,FTL_TOP,BRICK)
        # The door to the MG annex is in the middle of the back wall, a step up from the hall. Catwalk behind the
        # front wall. A thin open stair climbs to it along the east wall. Nothing overhead until the rafters.
        B(181,1036,213.5,1039.5,CAT-12,CAT,WOOD)
        self.open_flight(210.5,1039.5,213.5,1048.5,'-v',146,CAT,11)
        for u in range(182,210,3):
            B(u,1039.37,u+.12,1039.47,CAT,CAT+38,IRON)
        for z in (CAT+18,CAT+38):
            # Project one unit beyond the uprights on both sides so players slide past.
            B(181,1039.34,210.5,1039.5,z,z+4,IRON)
        for u in (189,198,207):
            B(u-.2,1039,u+.2,1039.4,146,CAT-12,BEAM)
        # Trusses well above head height, each with a lamp.
        for u in (189,198,207):
            B(u-.25,1036,u+.25,1050,640,652,BEAM)
            B(u-.2,1042.8,u+.2,1043.2,652,850,BEAM)
            x = xy(u,0)[0]
            for v0,v1 in ((1038,1042.8),(1048,1043.2)):
                y0,y1 = xy(0,v0)[1],xy(0,v1)[1]
                self.brushes.append(extrude([(y0,652),(y0,664),(y1,766),(y1,754)],'x',x-5,x+5,BEAM,detail=True))
            self.fixture(u,1043,640,520)
        # Softer light among the rafters, so the trusses cast no hard shadows across the lining.
        for u in (184,193.5,202.5,211):
            self.lamp(u,1043,700,260,'.85 .89 1')
        for u in (186,196,209):
            self.lamp(u,1038,CAT-30,180,'.85 .89 1')
        self.lamp(198,1046,300,300)
        # Freight at the west end, clear of the underpass stair that now comes up there; the rest is in two mesh store
        # rooms against the walls. Leave 42 units beside the west stair rail for a 36-unit player.
        self.crate(181.05,1044.4,146,1.15)
        self.crate(181.1,1044.4,146+34,1.05)
        # The mesh room by the foot of the catwalk stair is gone, so the stair can be reached; the fenced rooms are up
        # on the back wall instead (hall_lofts). Its crates stay.
        self.store(181,1036,185.6,1039.2,146,'d','c')
        self.crate(203.6,1047.6,146,2.2)
        self.crate(206.0,1048.0,146,1.7)
        self.crate(203.7,1047.7,146+66,1.5,tarp=True)
        self.crate(181.2,1036.2,146,2.25)
        self.crate(181.3,1036.3,146+68,1.6,tarp=True)
        self.drums(184.6,1037.4,146)
        self.crate(207.8,1036.3,146,2.2)
        self.crate(208.0,1036.5,146+66,1.6,tarp=True)
        self.crate(205.9,1037.3,146,1.4)
        # One pallet: the underpass stairwell now opens where the second stood.
        for v in (1040.2,):
            B(181.2,v,188,v+1.2,146,151,WOOD)
            for u in (181.5,184.4,187.3):
                B(u,v+.1,u+.4,v+1.1,151,155,BEAM)
            B(181.2,v,188,v+1.2,155,158,WOOD)
        self.pipe(194.8,1049.5,146,640,6)

    def ftl_mg(self):
        B = self.box
        TOP = 440
        CEIL = 340
        # Low annex behind the hall: one storeroom from the hall door to the MG at its east end, under one ceiling
        # high enough to clear the lamps. Its south wall moved south.
        B(180,1051,181,1065,BASE,TOP,BRICK)
        B(181,1064,226.5,1065,BASE,TOP,BRICK)
        B(181,1051,196.5,1064,178,TOP,BRICK,True)
        B(196.5,1051,226.5,1064,CEIL,TOP,WOOD,True)
        # The MG fires through a hole blown in the east wall, small enough to read as a hole and clean enough inside
        # to jump through from either side.
        HOLE = (1054.2,1060.6,190,296)
        self.wall_v(226.5,227.5,1051,1065,BASE,TOP,[HOLE])
        B(179.8,1051,227.7,1065.2,TOP,TOP+10,CONCRETE)
        self.blast_hole(226.5,227.5,*HOLE)
        # A broken MG on a post looks out of the hole: decoration only.
        self.broken_mg('mg_room',226.0,1057.4,182,0,178)
        for u,v in ((200,1055),(200,1061),(208,1058),(216,1055),(216,1061),(223,1058)):
            self.fixture(u,v,CEIL,240)
        # Stores fill the room but leave a clear run from the hall door to
        # the hallway door and to the MG.
        self.crate(196.6,1061.7,178,2.2)
        self.crate(196.6,1061.7,178+66,2.2,tarp=True)
        self.crate(199,1062.4,178,1.5)
        self.crate(196.6,1059.3,178,1.6)
        for v in (1063.2,):
            for u in (203,208.5):
                for z in (178,214,250,286):
                    B(u,v,u+4.6,v+.8,z,z+3,WOOD)
                for w in (u+.1,u+4.3):
                    B(w,v-.05,w+.2,v+.85,178,292,BEAM)
            for u,z in ((203.4,181),(206,181),(209,217),(211.3,181),(204.2,217),(209.6,253)):
                self.crate(u,v-.05,z,.9)
        # Stores in the south-east corner, clear of the MG.
        self.crate(224.3,1061.9,178,2.0)
        self.crate(224.5,1062.1,178+60,1.4,tarp=True)
        self.crate(222.6,1062.5,178,1.4)
        B(203.5,1051.2,208.5,1052.6,206,210,WOOD)
        for u in (203.7,208.1):
            for v in (1051.3,1052.3):
                B(u,v,u+.2,v+.2,178,206,BEAM)
        self.panel(204,1051.05,208,1051.2,226,262,'+y','props/controlpanel_c02',(128,64))
        self.panel(214,1063.05,216.95,1064,178,266,'+y','props/lockers_c02',(256,256))
        self.panel(217,1063.05,219.95,1064,178,266,'+y','props/lockers_c02',(256,256))
        self.pipe(221,1063.6,178,CEIL,6)
        # Hallway: north from the MG room door, then east behind the front wall to the alley door, a unit wider than
        # before.
        B(214.5,1036,227.5,1043,CEIL,FTL_TOP,BRICK,True)
        B(227.5,1036,246.5,1043,CEIL,WING_TOP,BRICK,True)
        B(214.5,1043,219.5,1050,CEIL,FTL_TOP,BRICK,True)
        self.crate(245.05,1036.1,178,1.4)
        self.crate(245.25,1036.3,178+42,1.0)
        self.barrel(245.6,1038.4,178)
        for u,v in ((217,1046),(217,1039.5),(225,1039.5),(233,1039.5),(240.5,1039.5)):
            self.fixture(u,v,CEIL,220)
        B(239.6,1044,244.2,1044.25,290,298,CONCRETE)
        self.lamp(241.9,1045.6,300,220,'.85 .89 1')
        # Broken brick and splintered boards along both walls of the hallway, low and tight to the walls.
        for u,v,r,h in ((228.6,1036.45,.45,7),(229.5,1036.35,.3,4),(233.8,1036.4,.4,6),(236.9,1036.5,.55,9),
                        (237.8,1036.35,.3,4),(244.1,1036.45,.45,6),(229.2,1042.55,.5,8),(232.6,1042.6,.35,5),
                        (236.3,1042.5,.55,9),(237.3,1042.65,.3,4),(245.4,1042.55,.45,7)):
            pts = [(u+r*cos(a),v+r*.8*sin(a)) for a in (.3,1.6,2.7,3.9,5.2)]
            self.poly(pts,178,178+h,BRICK if h > 5 else CONCRETE)
        for a,b,c,d in ((231,1036.1,233.2,1036.45),(234.4,1042.6,236.9,1042.9),(243.2,1042.55,245,1042.85)):
            B(a,b,c,d,178,180.5,WOOD)
        # More clutter here, clear of the debris and the way through: a cable drum, a crate and a pair of tyres.
        self.spool(230.1,1041.9,178)
        self.crate(231.3,1040.95,178,1.3)
        self.tire(235,1037.2,178)
        self.tire(235.05,1037.25,185,.66,.4,6)
        # Conduits along the hallway ceiling on straps.
        self.conduits('u',1036.75,214.5,246.5,CEIL-10,3,.25)
        for u in range(217,246,5):
            B(u,1036.3,u+.1,1037.2,CEIL-17,CEIL,IRON)

    def blast_hole(self, u0, u1, v0, v1, lo, hi):
        """Broken brick round a rectangular hole. The teeth stay in a margin
        and clip makes the clear middle a clean box, so players can jump
        through without snagging on the brick."""
        x0,x1 = xy(u0,0)[0],xy(u1,0)[0]
        def tooth(points, inset=0):
            ys = [(xy(0,v)[1],z) for v,z in points]
            self.brushes.append(extrude(ys,'x',x0+inset,x1-inset,BRICK,detail=True))
        SIDE, TOP, FOOT = 1.0, 12, 14
        w = v1-v0
        at = lambda f: v0+w*f
        teeth = [
            [(v0,hi),(at(.18),hi),(v0,hi-TOP)],
            [(at(.15),hi),(at(.34),hi),(at(.24),hi-9)],
            [(at(.42),hi),(at(.55),hi),(at(.49),hi-6)],
            [(at(.6),hi),(at(.83),hi),(at(.71),hi-TOP)],
            [(at(.8),hi),(v1,hi),(v1,hi-TOP),(at(.92),hi-5)],
            [(v0,lo),(at(.26),lo),(v0,lo+FOOT)],
            [(at(.3),lo),(at(.44),lo),(at(.36),lo+8)],
            [(at(.68),lo),(v1,lo),(v1,lo+FOOT),(at(.88),lo+7)],
            [(v0,lo+30),(v0,lo+62),(v0+SIDE,lo+46)],
            [(v1,lo+36),(v1,lo+70),(v1-SIDE,lo+52)],
        ]
        for i,t in enumerate(teeth):
            tooth(t,(i%3)*1.5)
        clip = 'common/clip'
        B = self.box
        B(u0,v0,u1,v0+SIDE,lo,hi,clip)
        B(u0,v1-SIDE,u1,v1,lo,hi,clip)
        B(u0,v0+SIDE,u1,v1-SIDE,lo,lo+FOOT,clip)
        B(u0,v0+SIDE,u1,v1-SIDE,hi-TOP,hi,clip)
        # Rubble below the hole, inside and out, kept low and to the sides.
        for u,v,r,h in ((225.6,v0+.4,.55,7),(225.9,v1-.5,.5,6),(228.3,v0+.9,.7,9),
                        (229.1,at(.45),.6,6),(228.2,v1-.9,.8,10),(230.2,v1-.3,.45,5)):
            z = 178 if u < u0 else self.alley_z(u,v)-2
            pts = [(u+r*cos(a),v+r*.8*sin(a)) for a in (.3,1.6,2.7,3.9,5.2)]
            self.poly(pts,z,z+h,BRICK if h > 6 else CONCRETE)

    @staticmethod
    def alley_z(u, v):
        """Ground height in the alley and lane: level by the building, then
        falling unevenly toward the viaduct."""
        if v <= 1047:
            return 178
        t = min(1,(v-1047)/19)
        t = t*t*(3-2*t)
        bump = 2.6*sin(.9*u+.4)*sin(1.3*(v-1047))*min(1,(v-1047)/4)
        return round(178-14*t+bump,1)

    def board_fence(self, a, c, v, z):
        """Vertical boards from u a to c in front of a wall whose face is at
        plan v (they face +v), on two rails; tops uneven round half the old
        screen's height, some broken off at a slant, two missing."""
        import random
        rng = random.Random(13)
        y0,y1 = sorted((xy(0,v+.15)[1],xy(0,v+.45)[1]))
        for h in (z+40,z+104):
            self.box(a,v,c,v+.15,h,h+6,BEAM)
        n = round((c-a)/.78)
        pitch = (c-a)/n
        broken, missing = {1,15,16,22,26}, {18,24}
        for k in range(n):
            if k in missing:
                continue
            x0,x1 = xy(a+k*pitch+.03,0)[0],xy(a+(k+1)*pitch-.03,0)[0]
            if k in broken:
                lo = z+rng.randint(34,92)
                h0,h1 = (lo,lo+rng.randint(10,22)) if rng.random() < .5 else (lo+rng.randint(10,22),lo)
            else:
                h0 = h1 = z+128+rng.randint(-9,9)
                h1 += rng.choice((0,0,-3,3))
            self.brushes.append(extrude([(x0,z),(x1,z),(x1,h1),(x0,h0)],'y',y0,y1,WOOD,detail=True))
        # Chalk on the intact boards: a little engine, its smoke and a tally.
        part = solid(a+4.1,v+.45,a+10.1,v+.5,z+30,z+120,'common/nodraw')
        part.textures['-y'] = 'ty_switch/chalk'
        part.fit['-y'] = (512,256)
        self.brushes.append(part)

    def pallet(self, u, wall, z):
        """A pallet stood on its short edge and leaned back against a
        '+y' wall at plan v `wall`: three runners and five boards, 32 units
        wide and 48 tall, its foot 14 units out. A steep clip over it keeps
        anyone from perching on the boards."""
        x0 = xy(u,0)[0]
        y = xy(0,wall)[1]
        top = z+48
        face = lambda h: y+14-12*(h-z)/48     # the runners' front at height h
        for dx in (0,14,29):
            self.brushes.append(extrude([(y+10,z),(y+14,z),(y+2,top),(y,top-2)],'x',x0+dx,x0+dx+3,
                                        'wood/wood_m02',detail=True))
        for i in range(5):
            lo = z+2+i*9.5
            hi = lo+6
            self.brushes.append(extrude([(face(lo),lo),(face(lo)+2,lo),(face(hi)+2,hi),(face(hi),hi)],
                                        'x',x0-.5,x0+32.5,'wood/wood_m01_usat',detail=True))
        self.brushes.append(extrude([(y,z),(y+18,z),(y,top+12)],'x',x0-1,x0+33.5,'common/clip',detail=True))

    def barrel(self, u, v, z, skin='props/barrel_m01'):
        """One oil drum with its hoops and bung, as in drums()."""
        for lo,hi,r,t in [(0,53,.65,skin),(2,5,.7,IRON),(24,27,.7,IRON),(50,54,.7,IRON)]:
            self.poly([(u+r*cos(i*tau/12),v+r*sin(i*tau/12)) for i in range(12)],z+lo,z+hi,t)
        self.poly([(u+.36+.14*cos(i*tau/8),v+.14*sin(i*tau/8)) for i in range(8)],z+54,z+58,STEEL)

    def store(self, a, b, c, d, z, front, sides, high=150, step=2.4):
        """A store room fenced with mesh on a steel frame: the front on the
        v edge named by `front` ('b' or 'd'), and the u edges in `sides`.
        Clip keeps players out of it."""
        B = self.box
        out = -1 if front == 'b' else 1
        runs = [] if front is None else [('v',b if front == 'b' else d,a,c,out)]
        runs += [('u',a,b,d,-1) if e == 'a' else ('u',c,b,d,1) for e in sides]
        for kind,at,lo,hi,sign in runs:
            def rect(p0,p1,q0,q1):
                return (p0,q0,p1,q1) if kind == 'v' else (q0,p0,q1,p1)
            near,far = sorted((at,at+sign*.36))
            B(*rect(lo,hi,at-.06,at+.06),z,z+high,'alpha/mesh_c02')
            B(*rect(lo,hi,min(near,at-.06),max(far,at+.06)),z,z+high,'common/clip')
            B(*rect(lo,hi,*sorted((at+sign*.06,at+sign*.36))),z+high,z+high+6,BEAM)
            n = max(1,round((hi-lo)/step))
            for i in range(n+1):
                p = lo+.15+(hi-lo-.3)*i/n
                B(*rect(p-.15,p+.15,*sorted((at+sign*.06,at+sign*.36))),z,z+high,BEAM)

    def open_flight(self, a, b, c, d, rises, low, high, steps):
        """A stair of slatted plate treads with gaps between, on two steel
        stringers, over a thin clip ramp. It rises toward -v, +v, -u or +u;
        the last tread is level with the landing at `high`."""
        along_u = rises[1] == 'u'
        n = rises[0] == '-'
        lo_end, hi_end = (a,c) if along_u else (b,d)
        foot,head = (hi_end,lo_end) if n else (lo_end,hi_end)
        # Plan u runs with world x; plan v runs against world y.
        world = ('-x' if n else '+x') if along_u else ('+y' if n else '-y')
        # A thin clip ramp, open underneath, so players can duck under the flight.
        self.brushes.append(ramp_plate((a,b,c,d),low,high,world,12,'common/clip','common/clip'))
        rise = (high-low)/steps
        assert rise <= 18, f'a player cannot climb treads {rise:.1f} apart'     # stuck on 19
        run = (head-foot)/steps
        # The top tread is level with the landing, so the flight meets it.
        for i in range(steps):
            z = round(low+rise*(i+1))
            w0,w1 = sorted((foot+run*i,foot+run*(i+1)))
            # The top one meets the landing: a slit of two units showed as a lip.
            top = i == steps-1
            w0,w1 = w0+.06*(not (top and n)),w1-.06*(not (top and not n))
            if along_u:
                self.box(w0,b+.22,w1,d-.22,z-4,z,PLATE)
            else:
                self.box(a+.22,w0,c-.22,w1,z-4,z,PLATE)
        if along_u:
            x0,x1 = xy(foot,0)[0],xy(head,0)[0]
            for v in (b,d-.2):
                y = xy(0,v)[1]
                self.brushes.append(extrude([(x0,low),(x1,high-14),(x1,high),(x0,low+14)],
                                            'y',y-6,y,STEEL,detail=True))
        else:
            y0,y1 = xy(0,foot)[1],xy(0,head)[1]
            for u in (a,c-.2):
                x = xy(u,0)[0]
                self.brushes.append(extrude([(y0,low),(y1,high-14),(y1,high),(y0,low+14)],
                                            'x',x,x+6,STEEL,detail=True))

    def ftl_stair(self):
        B = self.box
        CAT = 344
        # Outside the west door: down to the south, turn, and down to the verge facing the tracks, its foot pulled out
        # to the verge. Open slatted treads as on the ramps.
        B(176.5,1036,180,1040,CAT-12,CAT,PLATE)
        for v in (1036,1039.7):
            B(176.5,v,176.8,v+.3,178,CAT-12,IRON)
        # Open underneath: players can crouch in below the upper flight and the platform.
        self.open_flight(176.5,1040,180,1045,'-v',260,CAT,6)
        B(173,1045,180,1049,248,260,PLATE)
        for u,v in ((173,1048.7),(179.7,1048.7),(173,1045),(179.7,1045)):
            B(u,v,u+.3,v+.3,178,248,IRON)
        self.open_flight(173,1036,176.5,1045,'+v',178,260,6)
        for a,b,c,d in ((176.5,1036,176.62,1040),(176.62,1036,180,1036.12)):
            B(a,b,c,d,CAT+40,CAT+44,IRON)
            for t in range(4):
                if c-a > d-b:
                    u = a+(c-a-.12)*t/3
                    B(u,b,u+.12,d,CAT,CAT+40,IRON)
                else:
                    v = b+(d-b-.12)*t/3
                    B(a,v,c,v+.12,CAT,CAT+40,IRON)
        # Timber fence screening the stair from the west, a little higher.
        B(172.4,1036,172.9,1049.8,178,350,WOOD)
        B(172.9,1049.3,180,1049.8,178,350,WOOD)
        for v in (1036,1040.5,1045,1049.3):
            B(172.2,v,172.4,v+.5,178,350,BEAM)
        B(172.2,1036,173,1049.8,350,356,BEAM)
        self.lamp(178.5,1038,CAT-20,180,'.72 .81 1')

    def ftl_backyard(self):
        B = self.box
        Z = self.alley_z
        # Grass, not gravel, and uneven ground falling toward the viaduct.
        B(255.5,1032,262,1042,BASE,178,TURF,True)
        # The alley starts at the moved back facade, a unit further back now the hallway is wider.
        F = 1044+FTL_SHIFT
        us = [227.5,231,234.5,238,241.5,245,248.5,252,255.5,258.5,262]
        for a,c in zip(us,us[1:]):
            vs = [1042 if a >= 255.5 else F,1045,1048,1051,1054,1057,1060,1063,1066]
            for b,d in zip(vs,vs[1:]):
                self.ground(a,b,c,d,(Z(a,b),Z(c,b),Z(c,d),Z(a,d)))
            self.ground(a,1066,c,1068,(Z(a,1066),Z(c,1066),Z(c,1066),Z(a,1066)))
        B(255.5,1032,257.75,1033,178,341,BRICK)
        B(255.5,1031.8,257.95,1033.2,341,348,CONCRETE)
        # East of the lane: one building, one height, one cornice.
        B(262,1032,266,1065,BASE,513,BRICK,True)
        B(266,1060,282,1065,BASE,513,BRICK,True)
        B(261.7,1031.7,265.7,1065.3,338,350,'metal_misc/metal_m04dg')
        B(261.5,1031.5,265.5,1065.5,350,355,'metal_misc/ametal_m02')
        B(261.6,1031.6,282.4,1065.4,513,521,CONCRETE)
        B(262,1032,282,1065,521,920,'common/clip')
        for v in (1038.5,1045.5,1052.5,1059.5):
            B(261.6,v,262,v+.6,BASE,513,BRICK)
        # The monitor building's own windows match its bays: the same factory panes, the upper row level with theirs.
        # One in the middle of every bay between the pilasters; none on the north face.
        for i,(a,c) in enumerate(((1032,1038.5),(1039.1,1045.5),(1046.1,1052.5),(1053.1,1059.5),(1060.1,1065))):
            self.panes(262,(a+c)/2-1.725,222,3.45,79,'-x',i in (1,3))
            self.panes(262,(a+c)/2-1.725,379,3.45,79,'-x',i == 2)
        # A timber fence in line with the building's east wall closes the alley off from the lane: one bay broken
        # right through, one with only its lower boards left. The old cover fence is gone. The house now ends at u
        # 247.5 and the fence runs on to its front, in place of its east wall, with a second break near the viaduct.
        U = 254.85
        B(247.5,1032,255.5,F,BASE,178,TURF,True)
        bays = [(1032,1036.5,'whole'),(1036.5,F,'whole'),(F,1045.5,'whole'),(1045.5,1049,'whole'),
                (1049,1053.5,'gap'),(1053.5,1057,'whole'),(1057,1060.5,'low'),(1060.5,1063.2,'whole'),
                (1063.2,1066.85,'gap')]
        for b,d,kind in bays:
            g = min(Z(U,b),Z(U,d))
            B(U-.15,b,U+.15,b+.35,g-6,g+118,BEAM)
            if kind == 'gap':
                # Splintered stubs either side and a board on the ground.
                B(U,b+.35,U+.3,b+.9,g-6,g+64,WOOD)
                B(U,d-.6,U+.3,d,g-6,g+88,WOOD)
                self.poly([(U+.6,b+1.3),(U+1.2,b+1.1),(U+1.6,d-1.4),(U+1,d-1.2)],Z(U+1,(b+d)/2)-1,Z(U+1,(b+d)/2)+1,WOOD)
                continue
            top = g+36 if kind == 'low' else g+110
            B(U,b+.35,U+.3,d,g-6,top,WOOD)
            if kind == 'whole':
                B(U-.05,b+.4,U+.35,d-.05,g+96,g+102,BEAM)
            else:
                self.poly([(U,b+.35),(U+.3,b+.35),(U+.3,b+1.4),(U,b+1.0)],top,top+10,WOOD)
        # Viaduct, a few units further south, its arches open behind iron gates onto a canal and trees. The last two
        # piers and the fence's pier are gone: one wide arch spans the east end.
        B(227.5,1065.8,262,1068,402,417,CONCRETE)
        for x,X in ((227.5,234.5),(234.5,241.5),(241.5,262)):
            B(x,1066,x+.8,1068,BASE,402,BRICK)
            a,c = x+.8,X
            if X == 262:
                self.vault((a+c)/2,1066,1068,(c-a)*15,330,402,58)
            else:
                self.vault(x+3.9,1066,1068,93,308,402,65)
            g = max(Z(a,1066),Z(c,1066))
            self.bars(a,1066.9,c,1067.1,g-4,300,.6)
            for z in (g+20,g+80,292):
                B(a,1066.88,c,1067.12,z,z+4,IRON)
        for x in range(228,262,3):
            B(x,1066,x+.14,1066.14,417,462,IRON)
        for z in (438,461):
            B(227.5,1065.85,262,1066,z,z+4,IRON)
        B(227.5,1066.8,262,1067.2,BASE,462,'common/clip')
        B(227.5,1066,262,1068,462,920,'common/clip')
        # Behind the gates: grass, a sunken canal, trees and a far wall.
        B(227.5,1068,262,1071.6,BASE,163,TURF,True)
        B(227.5,1071.6,262,1072,BASE,163,BRICK)
        B(227.5,1077,262,1077.4,BASE,165,BRICK)
        B(227.5,1072,262,1077,BASE,120,'ty_switch/ballast',True)
        self.brushes.append(column([xy(227.5,1072),xy(262,1072),xy(262,1077),xy(227.5,1077)],
                                   120,146,'ty_switch/pool','common/nodrawwater','common/nodrawwater',detail=True))
        B(227.5,1077.4,262,1083,BASE,165,TURF,True)
        # The canal yard is walled on three sides at one height; the blocks round it are gone. Behind the far wall is
        # open ground up to the warehouse that faces the basin.
        for r in ((227.5,1083,262,1084),(226.5,1066,227.5,1194)):
            B(*r,BASE,330,BRICK,True)
            B(*r,330,338,CONCRETE)
        B(227.5,1084,253,1194,BASE,165,TURF,True)
        B(253,1084,262,1093,BASE,165,TURF,True)
        # The the switch yard warehouse that faces the basin stands again on its own walls; its back gets windows, so
        # from the canal it reads as a building.
        for u in (256.5,265.5):
            for z in (390,480):
                self.panes(u,1093,z,3,80,'+y',(u,z) == (265.5,480))
        for v in (1100,1112,1124,1136):
            for z in (390,480):
                self.panes(253,v,z,3,80,'-x',(v,z) == (1112,390))
        # The alley's west side closes at the annex's corner.
        B(226.5,1062,227.5,1066,BASE,440,BRICK)
        B(226.4,1062.2,227.6,1066,440,450,CONCRETE)
        for u,v,h,z in ((231.9,1070.7,330,163),(256.6,1080.8,340,165)):
            self.tree(u,v,h,z)
        self.lamp(244,1074.5,240,260,'.72 .81 1')
        # Clutter in the corner behind the hallway, against the moved back facade.
        self.crate(227.6,1041.5,178,2.2)
        self.crate(227.7,1041.6,178+66,1.5,tarp=True)
        self.crate(229.9,1041.5,178,1.4)
        self.drums(228.4,1045.4,178)
        for i in range(3):
            B(231.6,1041.2,234.4,1043.6,178+i*4,182+i*4,WOOD)
        # The corner left where the house's east end stood: stacked crates against the fence, drums and pallets by the
        # wall.
        self.crate(252.3,1032.2,178,2.3)
        self.crate(252.5,1032.4,178+70,1.6,tarp=True)
        self.crate(252.6,1034.7,178,1.6)
        self.drums(249.9,1033.1,178)
        for i in range(4):
            B(247.7,1036.6,250.5,1039.4,178+i*4,182+i*4,WOOD)
        self.barrel(253.6,1037.8,178,'props/barrel_m02')
        # The bleak corner by the annex and the viaduct gets yard clutter, and a tree stands in the open alley.
        z = Z(229,1063.5)
        self.crate(228,1062.8,z,2.2)
        self.crate(228,1062.8,z+66,2.2,tarp=True)
        self.crate(230.4,1063.7,Z(231,1064),1.5)
        self.drums(233.4,1064.6,Z(234,1064))
        for i in range(4):
            B(235.6,1061.6,238.4,1064.4,Z(237,1063)-2+i*5,Z(237,1063)+2+i*5,WOOD)
        B(228,1059.8,230.6,1061.4,Z(229,1060.6)-2,Z(229,1060.6)+40,RUST)
        self.pipe(227.9,1063.9,Z(228,1064),420,6)
        self.tree(245.5,1047.5,340,Z(245.5,1047.5))
        for u,v in ((259,1037),(259,1046),(250,1064.4),(236,1064.4)):
            self.lamp(u,v,294,260,'.85 .89 1')

    def wash(self):
        B = self.box
        # The three bays are open to the sky between transverse service bridges.
        for x in range(228,252,4):
            for v in (1013.18,1028.73):
                # Nothing hangs in the north doorway.
                if v < 1020 and 232.9 <= x <= 236.5:
                    continue
                B(x,v,x+.1,v+.08,223,389,BEAM)
        # Shutters numbered as in the switch yard (2, 3 and 5 by track), on both
        # faces, and the switch yard shutters seen from inside the wash.
        BAYS = {1016:'shutter',1021:'bay3',1026:'bay5'}
        # The end walls are gone: the shutters themselves close both ends, numbered on both faces. The west shutters
        # and their portal stand further back, so the carriage waits in front of them.
        W = 224.6
        for v in (1016,1021):
            part = self.panel(W-.5,v-2.37,W-.26,v+2.37,178,409,'+x','ty_switch/'+BAYS[v],(512,512))
            part.textures['-x'] = 'ty_switch/'+BAYS[v]
            part.fit['-x'] = (512,512)
        B(W-.5,1013,W+.35,1013.15,178,398,STEEL)
        B(W-.6,1013,W+.4,1023.7,409,920,'common/clip')
        B(252,1013,253,1013.4,178,380,WALL)
        B(252,1028.6,253,1029,178,380,WALL)
        B(252,1013,253,1029,380,422,WALL)
        B(252,1013,254,1029,436,920,'common/clip')
        for v,bay in BAYS.items():
            self.panel(252.82,v-2.38,253,v+2.38,178,365,'-x','ty_switch/'+bay,(512,512))
        for x in (W,251):
            B(x-.42,1011.9,x+.42,1030,420,520,'common/clip')
            B(x-.4,1011.9,x+.4,1030,398,414,BEAM)
            B(x-.42,1011.9,x+.42,1030,414,420,GOLD)
            for v in (1013.4,1018.4,1023.4,1028.4):
                B(x-.35,v-.3,x+.35,v+.3,178,398,IRON)
                self.poly([(x+.59*cos(i*pi/6),v+.59*sin(i*pi/6))
                           for i in range(12)],188,369,GOLD)
                B(x-.38,v-.35,x+.38,v+.35,369,382,STEEL)
                # Half a unit up, so its bottom clears the bottom of the
                # beam through the east pillars (view doors).
                self.panel(x-.55,v-.22,x-.38,v+.22,388.5,416,'-x',
                           GREEN if v==1028.4 and x<230 else 'lights/light_m11_red_2500',(32,32))
            for v in (1016,1021,1026):
                self.lamp(x,v,315,198)
        for v in (1013.4,1018.4,1023.4,1028.4):
            B(W-.3,v-.2,252,v+.2,398,498,'common/clip')
            B(W-.3,v-.2,252,v+.2,388,398,STEEL)
            B(W-.3,v-.13,252,v+.13,383,388,GOLD)
        # The side walls start at the yellow pillars. The north door is narrower and further east. One cap runs the
        # length of the north wall, over the door as well.
        B(225.2,1011.8,252,1013.2,422,430,STEEL)
        B(233,1012,236.5,1013,414,422,'metal_misc/metal_m04dg')
        for a,c in ((225.2,232.9),(236.6,252)):
            B(a,1013,c,1013.15,178,223,IRON)
            # Smooth collision over the skirting and hanging beams.
            B(a,1013,min(c,250.4),1013.3,178,389,'common/clip')
        for x in range(226,253,4):
            B(x,1028.73,x+.15,1028.85,181,360,STEEL)
        B(225.2,1028.85,252,1029,178,223,IRON)
        B(225.2,1028.7,250.4,1029,178,389,'common/clip')
        B(233,1012,236.5,1013,350,414,WALL)
        # A switch cabinet and drums against the north wall.
        B(225.4,1011.05,228,1012,178,262,STEEL)
        B(225.3,1010.95,228.1,1012,262,268,IRON)
        self.panel(225.7,1010.97,227.7,1011.05,196,250,'+y','props/controlpanel_c02',(128,64))
        self.panel(226.3,1010.97,227.1,1011.05,252,258,'+y',GREEN,(32,32))
        self.drums(229.4,1011.25,178)
        self.pipe(226.7,1011.5,268,414,5)
        # Light inside the wash.
        for u in (231,238,245):
            for v in (1015.5,1026.5):
                self.lamp(u,v,360,300,'.85 .89 1')
        B(252,1013,253,1029,422,436,STEEL)
        # Portal feet, signal lenses and lintel caps frame the three fixed bays.
        for v in (1013.5,1018.5,1023.5,1028.5):
            B(254.35,v-.39,255.05,v+.39,178,414,STEEL)
            B(254.23,v-.56,255.45,v+.56,178,225,CONCRETE)
            B(254.21,v-.61,255.5,v+.61,225,232,GOLD)
            B(254.16,v-.6,255.4,v+.6,376,434,BEAM)
            self.panel(255.4,v-.34,255.48,v+.34,386,425,'+x','lights/light_m11_red_2500',(32,32))
        for v in (1016,1021,1026):
            B(253,v-2.1,255,v+2.1,380,388,STEEL)
        for v in (1000,1002):
            B(229,v,229.12,v+1.94,160,295,STEEL)

    def courtyard(self):
        B = self.box
        self.railworks_approach()
        self.railworks_interior()
        self.railworks_front()
        self.substation()
        # Fence pickets and warning lights on both gate posts. The Side Gate
        # sits centred between equal posts.
        for a,c in ((222,223),(246,247)):
            z = YARD if a==222 else GATE_Z
            for b,d in (((970,973),(980,983)) if a==222 else ((970,972),(979,981))):
                for i in range(round((d-b)*2)):
                    v=b+.14+i*.5
                    B(a+.43,v,a+.54,v+.09,z+109,z+184,BEAM)
                B(a+.39,b,a+.58,d,z+169,z+173,IRON)
        for x in (223,247):
            z = YARD if x==223 else GATE_Z
            for v in ((972.7,979.92) if x==223 else (971.7,978.96)):
                B(x-1.08,v,x+.1,v+.34,z,z+133,BEAM)
                self.panel(x+.1,v,x+.2,v+.34,z+90,z+118,'+x','lights/light_m11_red_2500',(64,64))
            # Softer and whiter: the warm lamp lit the low grass outside the right gate bright yellow.
            self.lamp(x+1.4,976.5 if x==223 else 975.5,z+131,393 if x==223 else 210,
                      '1 .85 .65' if x==223 else '.88 .9 1')

    def railworks_approach(self):
        B = self.box
        # Courtyard between the Railworks wing and the Side Gate. The timber screen on its north side is a fence at
        # half the height, its boards uneven, some broken off and two gone, with a chalk doodle. Clip keeps the old
        # screen's volume, so nobody perches on a board top.
        self.board_fence(199,222,970,YARD)
        B(199,970,222,970.6,190,403,'common/clip')
        # The wing's east face and its door are closer to the gate. Its threshold is concrete, not brick.
        self.wall_v(198,199,971,983,BASE,476,[(971.5,975,BASE,YARD+112)],RED)
        B(198,971.5,199,975,BASE,YARD,CONCRETE,True)
        # The wing is only the stairwell and, beside it, a caged generator room seen through the mesh from the stair.
        # The solid mass west of it is gone.
        B(182,970,199,971,BASE,476,RED,True)
        B(182,971,183,983,BASE,476,RED,True)
        B(183,971,192.3,983,BASE,YARD,CONCRETE,True)
        B(192.3,971,198,996,BASE,YARD,CONCRETE,True)
        B(181.8,969.8,199.3,983,476,486,CONCRETE)
        for v in (971.2,975):
            B(199,v,199.3,v+.3,YARD,YARD+112,BEAM)
        B(199,971.2,199.3,975.3,YARD+112,YARD+120,CONCRETE)
        self.lamp(200.4,973.25,YARD+135,250)
        self.lamp(196.5,973.2,YARD+70,160,'.85 .89 1')
        # The cage: mesh on a steel frame along the stair, the generator set and a switch cabinet behind it. The
        # underpass comes up inside the cage, and the bay beside the top of its stair is open onto the stairwell.
        for a,c in ((971,974.9),(979.1,983)):
            B(192.3,a,192.42,c,YARD,YARD+160,'alpha/mesh_c02')
            B(192.3,a,192.8,c,YARD,WORKS_CEIL,'common/clip')
        for v in (971,974.9,978.8,982.7):
            B(192.42,v,192.72,v+.3,YARD,YARD+160,BEAM)
        B(192.42,971,192.72,983,YARD+160,YARD+166,BEAM)
        B(192.3,974.9,192.8,979.1,YARD+160,WORKS_CEIL,'common/clip')
        # The mesh runs on up to the ceiling, between its joists, with the posts carried up to meet it.
        B(192.3,971,192.42,983,YARD+166,WORKS_CEIL-10,'alpha/mesh_c02')
        for a,c in ((971,973),(973.4,977),(977.4,981),(981.4,983)):
            B(192.3,a,192.42,c,WORKS_CEIL-10,WORKS_CEIL,'alpha/mesh_c02')
        for v in (971,974.9,978.8,982.7):
            B(192.42,v,192.72,v+.3,YARD+166,WORKS_CEIL,BEAM)
        self.machine(183.6,971.4,YARD,'-y')
        B(183.2,976.4,186.4,979.8,YARD,YARD+8,BEAM)
        B(183.4,976.6,186.2,979.6,YARD+8,YARD+96,STEEL)
        self.panel(186.2,977,186.3,979.2,YARD+30,YARD+80,'+x','props/controlpanel_c02',(128,64))
        self.panel(186.2,977.7,186.28,978.5,YARD+84,YARD+90,'+x',GREEN,(32,32))
        self.pipe(184.8,978.1,YARD+96,WORKS_CEIL,6)
        self.drums(186.0,981.9,YARD)
        self.lamp(187.5,976,YARD+140,260)
        # Smooth collision over door posts, sills, pilasters and pipes on the wing and the works' north face.
        B(199,970.6,199.4,971.5,YARD,476,'common/clip')
        B(206.5,982.35,228,983,YARD,476,'common/clip')
        # A short open stair like the FTL's.
        self.open_flight(192.3,988.4,198,996,'+v',YARD,UP,8)
        # One timber ceiling over the stairwell, the cage, the landing and the corridor, on joists that span wall to
        # wall, with the lamps between them, against the lining.
        B(192.3,971,198,1004,WORKS_CEIL,476,WOOD)
        B(183,971,192.3,983,WORKS_CEIL,476,WOOD)
        for v in range(973,983,4):
            B(183,v,198,v+.4,WORKS_CEIL-10,WORKS_CEIL,BEAM)
        for v in (985,989,993):
            B(192.3,v,198,v+.4,WORKS_CEIL-10,WORKS_CEIL,BEAM)
        B(192.3,995.6,198,996,WORKS_CEIL-10,WORKS_CEIL,BEAM)
        for v in (975.2,983.2,991.2):
            self.fixture(195.15,v,WORKS_CEIL,360)
        self.lamp(195.15,973.5,YARD+150,330)
        self.lamp(195.15,990,400,300)
        for v in (977.5,):
            self.panes(199,v,YARD+70,3,95,'+x')
        for v in (972,977.5):
            self.panes(199,v,344,3,95,'+x')
        # North face of the works: the arch through to the tracks.
        self.wall_u(983,984,157,229,BASE,476,[(192.3,198,BASE,476,0),(201.5,206.5,BASE,476,0)],RED)
        for u in (200.5,206.5):
            B(u,984,u+1,1004,BASE,476,RED)
        self.vault(204,983,1005,75,325,405,63,RED)
        B(201.5,983,206.5,1005,405,476,RED)
        for v in (987,1000):
            self.fixture(204,v,386,410)
        # Solid works east of the arch. Every window on a face matches.
        B(207.5,984,228,1004,178,476,RED,True)
        self.panes(209.5,983,YARD+70,3,95,'+y')
        for c in (211,218,225):
            self.panes(c-1.5,983,344,3,95,'+y')
        # No pilaster at the corner. Up to the eaves, past the clerestory.
        for u in (200.5,207.5,214.5,221.5):
            B(u,982.52,u+.48,983,BASE,633,RED)
        # Decor: drums and downpipes. No ivy and no crate by the door.
        self.drums(219.6,972.8,YARD)
        for u in (208.4,227.2):
            self.pipe(u,982.6,YARD,633,6)

    def railworks_interior(self):
        B = self.box
        FLOOR = UP-12
        # South face: five upper windows of one shape at one height. The barred ones are glazed with unbreakable
        # glass. The open one is too low to stand in, so it takes a crouch jump.
        windows = [(c-2,c+2,SILL,SILL+72,10) for c in (160.5,167.5,174.5,188.5)]
        opening = (179.5,183.5,SILL,SILL+72,10)
        # The works east of the arch shows the same arched windows, boarded.
        blind = [(c-2,c+2,z,z+(72 if z == SILL else 60),10) for c in (211,218,225) for z in (ROAD+42,SILL)]
        # facade() cuts both rows of a column; wall_u() filled each with the other, so the lower windows were never
        # cut and only their sills showed.
        self.facade(1004,1005,157,229,BASE,476,[(201.5,206.5,BASE,476,0),*windows,opening,*blind],RED)
        # East of the arch the same arched windows are glazed, some lit, with iron glazing bars and a lamp; no string
        # course or downpipe. Clip keeps players off the sills.
        for i,(a,c,lo,hi,rise) in enumerate(blind):
            B(a-.2,1005,c+.2,1005.3,lo-6,lo,CONCRETE)
            # Painted, like every other window: the face alone, inside the arched opening with its own sill.
            self.window_face(a,1004.4,c,1004.5,lo,hi+rise,'-y',i in (1,2,5))
        self.lamp(221.5,1007,300,220,'.85 .89 1')
        B(206.5,1005,229,1005.3,178,476,'common/clip')          # no deeper than the sills
        for a,c,lo,hi,rise in windows+[opening]:
            B(a-.2,1005,c+.2,1005.3,lo-6,lo,CONCRETE)
        for a,c,lo,hi,rise in windows:
            self.bars(a,1004.4,c,1004.6,lo,hi+rise-2)
            B(a,1004.7,c,1004.8,lo,hi+rise,'ty_switch/glass')
        # The stair from the wing climbs between solid walls to a landing.
        B(185,984,192.3,996,178,476,RED,True)
        B(184.6,996,185,1004,178,FLOOR,RED)
        B(198,984,200.5,1004,178,476,RED,True)
        B(185,996,198,1004,178,FLOOR,RED,True)
        # Upper floor: landing, the corridor west along the windows, a blind bend north and the head of the stair,
        # which goes down westward into a wing beyond the old west wall.
        B(185,996,198,1004,FLOOR,UP,WOOD)
        B(158,999,185,1004,FLOOR,UP,WOOD)
        B(158,990,164,999,FLOOR,UP,WOOD)
        B(157,984,164,990,FLOOR,UP,WOOD)
        B(164,984,185,990,FLOOR,476,RED)
        B(164,990,185,999,FLOOR,476,RED)
        B(157,990,158,1004,BASE,476,RED)
        B(157,984,158,990,BASE,FLOOR,RED)
        # The sealed space under the lowered floor is solid.
        B(158,984,185,996,178,FLOOR,RED,True)
        B(158,996,184.6,1004,178,FLOOR,RED,True)
        # The stair down into the west wing is an open flight like the FTL's.
        self.open_flight(150.4,984,157,990,'+u',178,UP,6)
        # One timber ceiling on joists over the whole upper floor and the west wing. Each joist spans from wall to
        # wall, and the lamps sit against the lining between them.
        for r in ((185,996,192.3,1004),(158,999,185,1004),(158,990,164,999),
                  (157,984,164,990),(142,984,157,999)):
            B(*r,WORKS_CEIL,476,WOOD)
        for u in range(168,185,4):
            B(u,999,u+.4,1004,WORKS_CEIL-10,WORKS_CEIL,BEAM)
        for u in (187.4,190.2,194,196.6):
            B(u,996,u+.4,1004,WORKS_CEIL-10,WORKS_CEIL,BEAM)
        B(142,986,164,986.4,WORKS_CEIL-10,WORKS_CEIL,BEAM)
        B(142,994,157,994.4,WORKS_CEIL-10,WORKS_CEIL,BEAM)
        B(158,994,164,994.4,WORKS_CEIL-10,WORKS_CEIL,BEAM)
        # Lamps in one line down the corridor.
        for u in (166,174,182,192.1):
            self.fixture(u,1001.5,WORKS_CEIL,300)
        self.fixture(161,991.5,WORKS_CEIL,260)
        self.fixture(160.5,988.2,WORKS_CEIL,300)
        # The bay between the two east girders over the stair head had no lamp of its own: the girder and the joist at
        # v 996 shaded it from the lamps either side, a dark wedge seen from the stairwell corridor. Stores in the
        # corner of the landing, off the path.
        self.crate(185.15,996.1,UP,1.9)
        self.crate(185.3,996.25,UP+57,1.4,tarp=True)
        self.crate(187.15,996.1,UP,1.2)
        # West wing: the stair lands beside the exit door to the open ground west of the works (no passage to the
        # trackside).
        B(141,983,157,984,BASE,476,RED)
        B(141,984,142,999,BASE,476,RED)
        self.wall_u(999,1000,141,157,BASE,476,[(142.5,146.5,178,290,0)],RED)
        B(140.8,983,157,1000.2,476,486,CONCRETE)
        B(142.2,1000,146.8,1000.25,290,298,CONCRETE)
        self.fixture(146,990.2,WORKS_CEIL,300)
        self.fixture(146,997,WORKS_CEIL,260)
        self.lamp(144.5,1001.6,286,260)
        self.lamp(144.5,991,300,240)
        self.machine(148.6,998.8,178,'+y')
        self.crate(154.7,990.2,178,2.1)
        self.crate(154.7,990.2,178+63,2.1,tarp=True)
        # Drums against the east wall, not in the middle.
        self.drums(154.75,994.5,178)

    def railworks_front(self):
        B = self.box
        # A continuous clerestory ties the passage and stair tower together.
        B(157,983,229,1005,476,633,RED,True)
        B(156.8,982.8,229.2,1005.2,633,645,CONCRETE)
        self.pitched(157,983,229,1005,645,79,RED)
        # Two chimneys break the long roof.
        self.chimney(166,989.5,645,770)
        self.chimney(219,998.5,645,770)
        piers = (157,164,171,178,185,192,200.5,207.5,214.5,221.5,229)
        for i,(a,c) in enumerate(zip(piers,piers[1:])):
            m = (a+c)/2
            self.panes(m-1.75,1005,520,3.5,60,'-y',lit=i%3==0)
            if a>=185:
                self.panes(m-1.75,983,509,3.5,96,'+y')
        for u in piers[1:-1]:
            B(u,1005,u+.48,1005.54,178,633,RED)
            B(u-.06,1005,u+.54,1005.6,310,320,CONCRETE)
        # East face on the lane: lit windows and lamps, with the pilasters between the windows.
        for v in (986,992,998):
            self.panes(229,v,339,3,85,'+x',True)
            self.panes(229,v,509,3,85,'+x')
        for v in (990.26,996.26):
            B(229,v,229.48,v+.48,140,633,RED)
        for v in (989,1001):
            self.lamp(230.6,v,318,330)
        # A softer fill higher up the wall evens out the shadow.
        self.lamp(232.5,995,430,300,'.85 .89 1')
        # Trackside fence in timber panels between brick posts, with a half panel and crates to climb onto it (s2a
        # reference).
        posts = (157.5,163.5,169.5,175.5,181.5,187.5,193.5)
        for x in posts:
            B(x-.25,1009.85,x+.25,1010.45,178,300,BRICK)
            B(x-.32,1009.78,x+.32,1010.52,300,306,CONCRETE)
        for x,X in zip(posts,posts[1:]):
            B(x+.25,1010,X-.25,1010.3,178,232 if x == 175.5 else 290,WOOD)
        self.crate(182.2,1010.55,178,2.4)
        self.crate(184.7,1011.5,178,1.4)
        self.crate(180.75,1011.5,178,1.4)
        for u in range(158,192,6):
            self.lamp(u+3,1008.8,237,230,'.72 .81 1')
        # Clutter along the south wall, kept away from the open window so it gives no easier way up.
        self.crate(161.9,1005.15,178,2.0)
        self.crate(164.6,1005.4,178,1.3)
        # On the swells of the grass, not sunk into them: boards on two bearers.
        lift = lambda *q: [178+self.swell(u,v) for u,v in q]
        self.drums(168.4,1007.4,min(lift((168.4,1007.4),(169.9,1007.4),(169.1,1006))))
        top = max(lift(*((u,v) for u in (171.6,173,174.4) for v in (1005.2,1006.4,1007.6))))
        for u in (172,173.7):
            B(u,1005.3,u+.3,1007.5,178,top+6,BEAM)
        for i in range(4):
            B(171.6+.1*(i%2),1005.2+i*.61,174.3+.1*(i%2),1005.76+i*.61,top+6,top+10,WOOD)
        self.crate(189.2,1005.15,178,1.8)
        self.barrel(191.75,1006.25,178,'props/barrel_m02')
        self.barrel(196.6,1005.8,178)
        # Tight in the corner by the west wing.
        self.crate(154.95,1000.05,178,2.0)
        self.crate(155.25,1000.35,178+60,1.4,tarp=True)
        self.drums(152.2,1002.1,178)

    def substation(self):
        """The timber yard north of the wash becomes a fenced transformer bank
        (the s2a reference)."""
        B = self.box
        B(235,981,255.5,982,BASE,190,CONCRETE)
        B(235,982,236,1006.5,BASE,190,CONCRETE)
        self.fence(235,981.35,255.5,981.45,190,302)
        self.fence(235.45,982,235.55,1006.5,190,302)
        B(235,981,255.5,982,302,920,'common/clip')
        B(235,982,236,1006.5,302,920,'common/clip')
        # The south-west corner is cut on the diagonal, so the path from the wash door bends a little into the lane
        # instead of running straight. The wash wall is now slim and flush with its west part, so the diagonal runs on
        # to it, and its clip meets the wall's corner exactly, leaving no notch to stick in.
        B(235,1006.5,236,1009,BASE,178,TURF,True)
        corner = [(235,1006.5),(236,1006.5),(238.15,1011.9),(237.15,1011.9)]
        self.poly(corner,178,190,CONCRETE)
        self.poly([(234.75,1006.5),(236,1006.5),(238.2,1012),(236.5,1012)],178,920,'common/clip')
        B(234.75,982,236,1006.5,178,302,'common/clip')
        for i in range(9):
            t = (i+.5)/9
            u,v = 235.5+2.1*t,1006.5+5.25*t
            self.poly([(u-.05,v-.05),(u+.05,v-.05),(u+.05,v+.05),(u-.05,v+.05)],190,296,IRON)
        for z in (200,286):
            self.poly([(235.45,1006.5),(235.55,1006.5),(237.65,1011.9),(237.55,1011.9)],z,z+5,BEAM)
        B(237.35,1011.5,237.75,1011.9,190,310,BRICK)
        # The timber fence and its end panel by the lane come forward to the
        # slimmer wall (the switch yard has them at v 1008-1009).
        B(255.5,981,256,1012,BASE,283,WOOD)
        B(255.4,1010,256.2,1010.3,BASE,291,IRON)
        B(253,1012,258,1012.9,BASE,307,WOOD)
        # Nobody stands on the fence or its end panel.
        B(255.4,981,256.2,1012,291,920,'common/clip')
        B(255.5,981,256,1010,283,291,'common/clip')
        B(255.5,1010.3,256,1012,283,291,'common/clip')
        B(253,1012,258,1012.9,307,920,'common/clip')
        # Switchgear and drums fill the strip between the transformers and the wall.
        for u in (238.2,243.6,249):
            B(u,1010.2,u+3.2,1011.95,178,262,STEEL)
            B(u-.1,1010.1,u+3.3,1011.95,262,268,IRON)
            self.panel(u+.4,1010.12,u+2.8,1010.2,196,250,'+y','props/controlpanel_c02',(128,64))
            self.panel(u+1.2,1010.12,u+2,1010.2,252,258,'+y',GREEN,(32,32))
        self.drums(252.95,1010.9,178)
        self.barrel(254.6,1007.6,178)
        for x in (235,240,245,250,255):
            B(x+.15,981.2,x+.4,981.6,190,310,BRICK)
        for v in (986,991,996,1001,1006):
            B(235.3,v+.15,235.7,v+.4,190,310,BRICK)
        for u in (239,245.5,252):
            B(u-2.4,984,u+2.4,1006,178,186,CONCRETE)
            for v in (990,1000.5):
                B(u-1.8,v-3.2,u+1.8,v+3.2,186,330,STEEL)
                B(u-1.9,v-3.3,u+1.9,v+3.3,330,336,IRON)
                for i in range(6):
                    w = v-2.9+i*1.12
                    for a,c in ((u-2.25,u-1.8),(u+1.8,u+2.25)):
                        B(a,w,c,w+.2,196,318,BEAM)
                for w in (v-1.8,v,v+1.8):
                    B(u-.22,w-.22,u+.22,w+.22,336,392,IRON)
                    for z in (346,360,374):
                        B(u-.45,w-.45,u+.45,w+.45,z,z+4,CONCRETE)
                self.panel(u-.9,v-3.3,u+.9,v-3.2,270,300,'+y','ty_switch/meter',(128,128))
        for v in (995.2,):
            for u in (236.4,254.2):
                B(u,v,u+.4,v+.4,178,404,BEAM)
            B(236.6,v,254.6,v+.4,404,410,BEAM)
        self.lamp(245.5,995,430,320,'.8 .85 1')
        self.lamp(245.5,983.5,300,220,'.8 .85 1')

    def curve_at(self, s, n):
        """Plan point at distance s along the bend from u 133, offset n across
        it: positive to the left of a train heading west, inside the bend."""
        R, T, U = CURVE_R, CURVE_TURN, CURVE_U
        if s <= R*T:
            phi = s/R
            return U-(R-n)*sin(phi), 1021+R-(R-n)*cos(phi)
        t = s-R*T
        return (U-(R-n)*sin(T)-t*cos(T), 1021+R-(R-n)*cos(T)+t*sin(T))

    def west_curve(self):
        """Rails and sleepers round the bend and out along the bridge."""
        R, T = CURVE_R, CURVE_TURN
        # The rails stop at the bridge's broken end, each at its own length.
        END = R*T+(1068.2-1021-R)
        def quad(s0, s1, n0, n1, z, h, t):
            points = [self.curve_at(s0,n0),self.curve_at(s1,n0),self.curve_at(s1,n1),self.curve_at(s0,n1)]
            area = sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(points,points[1:]+points[:1]))
            self.poly(points if area > 0 else points[::-1],z,h,t)
        stations = [R*T*i/14 for i in range(15)]
        for track in (-5,0,5):
            for i,side in enumerate((-1.52,1.52)):
                ends = stations+[END+(.9,-.4,.3)[(track//5+i)%3]]
                for s0,s1 in zip(ends,ends[1:]):
                    quad(s0,s1,track+side-.12,track+side+.12,181,187,TRACK_STEEL)
            # Sleepers keep the straight track's spacing along each track.
            r = R-track
            n = round(r*T/2)
            for k in range(1,n+1):
                s = R*T*(k-.18)/n
                half = .26*R/r
                quad(s-half,s+half,track-2.25,track+2.25,178,181,TRACK_WOOD)
            for k in range(6):
                s = R*T+.9+1.8*k
                quad(s-.26,s+.26,track-2.25,track+2.25,178,181,TRACK_WOOD)
        for s,n in ((26,-7),(44,7)):
            u,v = self.curve_at(s,n)
            self.lamp(u,v,330,380,'.72 .81 1')

    def scenery_north(self):
        """A goods shed, a water tower and trees behind the timber boundary
        west of the works. Out of bounds."""
        B = self.box
        B(85,999.5,141,1000,BASE,296,WOOD,True)
        B(85,999.4,141,1000.1,296,304,IRON)
        B(85,999,141,1000,304,920,'common/clip')
        for u in range(88,141,6):
            B(u,1000,u+.3,1000.25,178,300,BEAM)
        B(85,983,141,999.5,BASE,178,TURF,True)
        B(91,972,125,990,178,410,BRICK,True)
        self.pitched(91,972,125,990,410,75)
        # Its front shows over the fence: windows, a hoist door under its beam, a lamp.
        for u in (92.8,97.4,102,112.6,117.2,121.8):
            self.panes(u,990,306,2.8,70,'-y',u in (97.4,112.6))
        for u in (91,95.75,100.35,104.8,110.6,115.55,120.15,124.2):
            B(u,990,u+.8,990.36,290,392,BRICK)
        B(90.9,990,125.1,990.45,392,402,CONCRETE)
        B(106.3,990,109.9,990.18,296,384,WOOD)
        for u in (106,109.9):
            B(u,990,u+.3,990.3,290,384,BEAM)
        B(106,990,110.2,990.34,378,386,BEAM)
        B(107.95,990,108.25,992.6,402,410,STEEL)
        B(108.06,992.2,108.14,992.28,352,402,IRON)
        B(107.8,991.9,108.4,992.5,338,352,STEEL)
        self.lamp(108,992.6,372,260)
        B(118,974.5,120.5,977,410,575,BRICK)
        B(117.8,974.3,120.7,977.2,575,583,CONCRETE)
        for du,dv in ((-2.2,-2.2),(2.2,-2.2),(2.2,2.2),(-2.2,2.2)):
            B(133+du-.2,987+dv-.2,133+du+.2,987+dv+.2,178,440,IRON)
        for z in (260,350):
            # Ends inside the legs, not flush with their faces (view d19).
            B(130.7,984.7,135.3,985.1,z,z+4,BEAM)
            B(130.7,988.9,135.3,989.3,z,z+4,BEAM)
        ring = lambda r: [(133+r*cos(i*tau/12),987+r*sin(i*tau/12)) for i in range(12)]
        self.poly(ring(3.3),440,446,STEEL)
        self.poly(ring(3.2),446,536,RUST)
        self.poly(ring(3.45),536,542,STEEL)
        self.poly(ring(2.2),542,552,RUST)
        self.poly(ring(1.1),552,566,RUST)
        self.tree(98.5,995.5,330,178)
        self.tree(130,978,300,178)

    def freight(self):
        B = self.box
        # Rail bridge over the tracks, built like the switch yard spawn bridge: brick piers with concrete caps, an
        # iron deck and side trusses. Clearance is twice the old viaduct's (63-65).
        DECK = VIADUCT
        # Moved east over the tracks. Two piers, not three: the third stood right beside the second.
        for b in (975,1034):
            B(LINE-4,b,LINE+4,b+5,BASE,DECK)
            B(LINE-4.5,b-.5,LINE+4.5,b+5.5,DECK-28,DECK,CONCRETE)
        # The line continues off both ends of the map onto embankments. To the south it runs on over the last stage
        # (trainyard_stage3.viaduct).
        for b,d in ((917,930),):
            B(LINE-10,b,LINE+10,d,BASE,DECK,BRICK)
            B(LINE-10.5,b,LINE+10.5,d,DECK,DECK+6,CONCRETE)
        B(LINE-6,930,LINE+6,1192.9,DECK,DECK+24,IRON)
        for u in (LINE-6,LINE+5.25):
            self.truss_v(930,1067,u,DECK+24,98,20)
            self.truss_v(1067,1192.9,u,DECK+24,98,18)
        for v in range(932,1186,4):
            # None where a pier cap already carries the deck (no shared faces).
            if not any(b-.5 <= v <= b+5.5 for b in (975,1034)):
                B(LINE-6,v,LINE+6,v+.42,DECK-16,DECK,BEAM)
        # The first lamp hung beside the works' south face and threw the pilasters' shadows across it.
        for v in (1009,1018,1030,1044):
            self.fixture(LINE,v,DECK-16,680)
        # A fenced service route from the outside stair beside the viaduct.
        B(LINE+3.9,1032,156,1032.4,178,370,BRICK)
        for x in (156,160,164):
            B(x,1031.85,x+.23,1032,178,372,BEAM)
        for x in (151,177,211):
            for v in (1011,1030):
                B(x,v,x+.42,v+.5,178,413,BEAM)
                B(x-.18,v-.2,x+.6,v+.7,178,216,CONCRETE)
            B(x,1011,x+.42,1030,413,426,STEEL)
            # No standing on the gantries, wires or carriage roof.
            B(x-.1,1011,x+.52,1030,426,526,'common/clip')
            for v in (1016,1021,1026):
                self.wire_hanger(x+.21,v+.04,398,413)
            # The signal box and lamps of the switch yard's gantries.
            B(x-.1,1017.6,x+.52,1022.4,367,396,IRON)
            for v in (1018.2,1019.6,1022):
                B(x+.06,v-.1,x+.36,v+.1,396,413,STEEL)
            for v in (1018.4,1020,1021.6):
                self.panel(x-.2,v-.4,x-.1,v+.4,374,389,'-x',GREEN,(32,32))
                self.panel(x+.52,v-.4,x+.62,v+.4,374,389,'+x',GREEN,(32,32))
            for v in (1013.4,1028.6):
                self.gantry_lamp(x+.21,v,393,413)
        for a,c,v in TRACKS:
            for x in range(a,c,2):
                B(x+.09,v-2.25,x+.61,v+2.25,178,181,TRACK_WOOD)
            for n in (-1.52,1.52):
                B(a,v+n-.12,c,v+n+.12,181,187,TRACK_STEEL)
            # The wire starts at the west gantry's insulators.
            B(151.2,v,253,v+.08,396,398,WIRE)
        # Switch rails converge into the underpass.
        for side in (-1,1):
            for n in (-1.52,1.52):
                for i in range(6):
                    a=145+6*i
                    b=1021+n+side*5*(i/6)**2
                    d=1021+n+side*5*((i+1)/6)**2
                    self.poly([(a,b-.11),(a+6,d-.11),(a+6,d+.11),(a,b+.11)],181,188 if side==1 else 189,STEEL)
        B(156,1032,165,1032.4,178,272,BRICK)
        B(156,1032,165,1032.4,272,370,'alpha/mesh_c02')
        for x,v in ((117.2,1037.8),(142,1047),(128,1006)):
            self.tree(x,v,370,178)
        for x,v in [(94,1043),(106,1021),(147,1027),(172,1016),(190,1026),
                    (228,992),(213,974),(200,1010),(232,1007)]:
            self.lamp(x,v,320,460,'.72 .81 1')

    def wagon(self):
        B = self.box
        S = CAR_SHIFT
        B(187.2+S,1019,202.8+S,1023,187,219,'common/clip')
        # Two bogies under the body: frames, bolsters and wheels on the rail.
        B(187.6+S,1019.9,202.4+S,1022.1,207,219,RUST)
        for c in (191+S,199+S):
            B(c-2.7,1019.25,c+2.7,1022.75,197,207,IRON)
            B(c-.7,1019.25,c+.7,1022.75,207,219,BEAM)
            for x in (c-1.7,c+1.7):
                B(x-.12,1019.2,x+.12,1022.8,193,197,STEEL)
                for v in (1019.33,1022.37):
                    B(x-.6,v,x+.6,v+.3,187,207,DARK)
        B(187+S,1018.5,203+S,1023.5,219,226,IRON)
        for a,c,t in [(187,189,PLATE),(189,201,DARK),(201,203,PLATE)]:
            B(a+S,1018.5,c+S,1023.5,226,FLOOR,t)
        B(186.85+S,1018.36,203.15+S,1023.64,379,391,ROOF)
        B(186.85+S,1018.36,203.15+S,1023.64,391,491,'common/clip')
        for x in (187+S,202.65+S):
            B(x,1018.5,x+.35,1023.5,FLOOR,379,RUST)
            for v in (1019,1022.7):
                B(x-.09,v,x+.44,v+.3,FLOOR,379,BEAM)
        for north in (True,False):
            v = 1018.5 if north else 1023.5
            b,d = (v,v+.26) if north else (v-.26,v)
            a,c = (194+S,198.5+S) if north else (191.5+S,196+S)
            for x,X in [(187.35+S,a),(c,202.65+S)]:
                B(x,b,X,d,FLOOR,379,RUST)
                for u in (x,X-.18,(x+X)/2):
                    B(u,b-.05,u+.18,d+.05,FLOOR,379,BEAM)
            B(a,b,c,d,362,379,BEAM)
            B(186.95+S,b-.1,203.05+S,d+.1,221,229,GOLD)
            B(186.95+S,b-.08,203.05+S,d+.08,371,377,STEEL)
            # Slatted plate ramps on steel stringers over a smooth clip, as in s2a (s2a).
            V = v-3.35 if north else v+3.35
            self.brushes.append(wedge(rect(a,min(v,V),c,max(v,V)),177,188,FLOOR,
                                      '-y' if north else '+y','common/clip','common/clip','common/clip'))
            y,Y = xy(0,V)[1],xy(0,v)[1]
            for edge in (a+.04,c-.22):
                x = xy(edge,0)[0]
                # The foot rests on the sleepers' tops (their faces met at
                # u 195.6 below 181).
                self.brushes.append(extrude([(y,181),(Y,223),(Y,231),(y,188)],'x',x,x+5,IRON,detail=True))
            for i in range(9):
                w = V+(v-V)*(i+.5)/10
                h = round(188+43*(i+.5)/10)
                B(a+.22,w-.13,c-.22,w+.13,h-4,h,PLATE)
            x = 188.25+S if north else 197.35+S
            y,Y = (v-.16,v-.06) if north else (v+.06,v+.16)
            for u in (x,x+4.2):
                B(u,y,u+.15,Y,262,366,STEEL)
            self.lamp(x+2,v+(-1.7 if north else 1.7),338,260)
        # Caged power units leave a clear cross-car path between ramps.
        for x in (187.8+S,200.3+S):
            B(x,1019,x+1.8,1023,FLOOR,316,IRON)
            for u,face in ((x-.08,'-x'),(x+1.8,'+x')):
                self.panel(u,1019.35,u+.08,1022.65,250,302,face,'props/controlpanel_c02',(128,64))
            for v in (1019,1022.84):
                B(x-.14,v,x+1.93,v+.16,FLOOR,332,GOLD)
            B(x,1019,x+1.8,1023,316,323,STEEL)
            B(x+.88,1019,x+.98,1023,323,370,'alpha/mesh_c02')
        for u,face in ((189.9+S,'+x'),(200.06+S,'-x')):
            self.panel(u,1020,u+.13,1022,255,301,face,'ty_switch/meter',(256,256))
            for v in (1019.43,1022.29):
                B(u-.04,v,u+.17,v+.28,241,321,GOLD)
            self.panel(u,1020.42,u+.13,1021.58,307,314,face,GREEN,(32,32))
        for x in (190+S,195+S,200+S):
            self.fixture(x,1021,379,320)
        for x in (191+S,199+S):
            self.lamp(x,1021,287,156,'.75 .87 1')
        for x in (190+S,199.65+S):
            B(x,1018.85,x+.35,1023.15,FLOOR,232,GOLD)
        # Clip skins over the posts, trims and floor strips along both side walls, so players slide along them instead
        # of catching.
        for b,d,a,c in ((1018.5,1018.98,194+S,198.5+S),(1023.02,1023.5,191.5+S,196+S)):
            for x,X in ((187.35+S,a),(c,202.65+S)):
                B(x,b,X,d,FLOOR,379,'common/clip')
        for v in (1018.84,1023.04):
            B(189+S,v,201+S,v+.12,FLOOR,233,GOLD)

    def flank(self,name,r,z,face):
        a,b,c,d = r
        # Thin sliding iron leaves let players read the route before the blast.
        def bar(lo,hi,bottom,top):
            bounds = (a+lo,b+.43,a+hi,b+.57) if face=='+y' else (a+.43,b+lo,a+.57,b+hi)
            return solid(*bounds,z+bottom,z+top,BEAM)
        span = c-a if face=='+y' else d-b
        parts=[bar(i*.43+.02,i*.43+.09,0,131) for i in range(round(span/.43)+1)]
        parts.extend(bar(0,span,h,h+4) for h in (6,69,117))
        # The clip over the leaves slides away with them, so the open gateway has no invisible ceiling.
        parts.append(solid(a,b,c,d,z+131,920,'common/clip'))
        x,y=xy((a+c)/2,(b+d)/2)
        slide = round(span*30)+6
        dx,dy=(-slide,0) if face=='+y' else (0,-slide)
        self.entities.extend([
            Entity('script_mover',dict(scriptname=name,targetname=name,spawnflags='2',
                origin=origin(x,y,z)),parts),
            Entity('path_corner',dict(targetname=name+'_open',origin=origin(x+dx,y+dy,z)))])

    def side_gate(self):
        B = self.box
        self.flank('works_entry',(257.75,1032,261.25,1033),178,'+y')
        # Right gate as wide as the Side Gate.
        self.flank('wash_entry',(246,972,247,979),GATE_Z-6,'+x')
        # The generator is the objective: satchel or dynamite destroys it and the powered Side Gate drops into the
        # ground; engineers repair it and the gate rises again. It stands inside the courtyard, clear of the pilaster
        # and the downpipe.
        Z = YARD-178
        G = -4.6
        B(214+G,979.3,219+G,982.9,YARD,YARD+2,GOLD)
        n = len(self.brushes)
        B(215+G,981.15,218+G,982.8,YARD+2,YARD+46,IRON)
        self.panel(215.2+G,981,217.8+G,981.15,YARD+6,YARD+42,'+y','props/controlpanel_c02',(128,64))
        for x in (214.88,217.97):
            B(x+G,980.95,x+G+.15,982.9,YARD+2,YARD+52,GOLD)
        B(214.88+G,980.95,218.12+G,982.9,YARD+52,YARD+57,GOLD)
        unit = self.brushes[n:]
        del self.brushes[n:]
        # Allied grenades, airstrikes and artillery wear it down too, as proved in tools/gentest.py: an unseen hull
        # around it counts 1000 points of explosive damage and kills the generator. The hull hides the generator's
        # centre from blasts, so a caulk brush buried in the floor in front moves the centre of its bounds out past
        # the hull, where satchels and dynamite still reach it.
        unit.append(solid(214.88+G,976.7,218.12+G,976.83,YARD-14,YARD-10,'common/caulk'))
        hull = [solid(214.847+G,980.917,218.153+G,982.933,YARD+2,YARD+58,'common/caulk')]
        # What is left when it blows: a scorched, split housing.
        wreck = [solid(215.2+G,981.4,216.4+G,982.7,YARD+2,YARD+19,DARK),
                 solid(216.6+G,981.6,217.8+G,982.6,YARD+2,YARD+13,DARK),
                 solid(215.6+G,980.2,217.4+G,980.7,YARD+2,YARD+5,IRON)]
        self.lamp(216.5+G,980.5,300+Z,360)
        self.lamp(221,976.5,300+Z,310)
        gate = [solid(222.0,973,223,980,YARD,YARD+153,STEEL)]
        for z in (180,207,234,261,288,315):
            # They end at the posts: past them both fronts shared a plane and flickered.
            gate.append(solid(221.92,973.04,223.08,979.92,z+Z,z+Z+7,BEAM))
        x,y = xy(222.5,976.5)
        self.entities.extend([
            Entity('trigger_objective_info',dict(scriptname='generator_zone',targetname='repair_zone',
                   target='generator',track='the Generator',shortname='Generator',spawnflags='1',
                   customalliesimage=logic.GRENADE_ICONS['allies']),
                   # Back to the wall and over the top, so dynamite set on or behind the unit counts.
                   [solid(208.4,976.6,215.4,983,YARD,YARD+130,'common/trigger')]),
            Entity('func_constructible',dict(scriptname='generator',targetname='generator',spawnflags='5'),unit),
            Entity('func_static',dict(scriptname='generator_wreck',targetname='generator_wreck'),wreck),
            # 2 solid, 4 explosive damage only, 8 resurrectable, 64 Axis.
            logic.hint_through('generator',solid(214.81+G,980.88,218.19+G,982.97,YARD+2,YARD+59,'common/trigger')),
            Entity('script_mover',dict(scriptname='generator_hull',targetname='generator_hull',
                   spawnflags='78',health='1000',description='Generator'),hull),
            Entity('script_mover',dict(scriptname='side_gate',targetname='side_gate',spawnflags='2',
                   origin=origin(x,y,YARD)),gate),
            Entity('path_corner',dict(targetname='side_gate_down',origin=origin(x,y,YARD-160))),
            Entity('path_corner',dict(targetname='side_gate_up',origin=origin(x,y,YARD)))])
        # Stores in the corner by the gate post, one crate high.
        self.crate(219.4,980.5,YARD,2.0)
        self.drums(216.0,981.75,YARD)

    def chimneys(self):
        """A chimney on every roof that had none: on
        the back slope of a pitched roof, and on the first bay of a row of
        gables. The Railworks and the FTL wing already have theirs."""
        done = {(157,983,229,1005),(227.5,1035,247.5,1044)}
        for kind,a,b,c,d,z,rise,count in self.roofs:
            if (a,b,c,d) in done:
                continue
            done.add((a,b,c,d))
            if kind == 'pitched':
                u,v = a+.72*(c-a),(b+d)/2+.22*(d-b)
            else:
                u,v = a+.3*(c-a)/count,b+.7*(d-b)
            self.chimney(round(u,2),round(v,2),z,z+rise+24)

    def carve(self, a, b, c, d, z0, z1):
        """Cut a box out of every axis-aligned world brush it meets."""
        x0,y0,x1,y1 = rect(a,b,c,d)
        lo,hi = (x0,y0,z0),(x1,y1,z1)
        keep = []
        for br in self.brushes:
            if not hasattr(br,'mins') or any(br.maxs[i] <= lo[i] or br.mins[i] >= hi[i] for i in range(3)):
                keep.append(br)
                continue
            m,M = list(br.mins),list(br.maxs)
            for i in range(3):
                if m[i] < lo[i]:
                    keep.append(replace(br,mins=tuple(m),maxs=tuple(M[:i]+[lo[i]]+M[i+1:]),textures=dict(br.textures)))
                    m[i] = lo[i]
                if M[i] > hi[i]:
                    keep.append(replace(br,mins=tuple(m[:i]+[hi[i]]+m[i+1:]),maxs=tuple(M),textures=dict(br.textures)))
                    M[i] = hi[i]
        self.brushes = keep

    def conduits(self, axis, at, a0, a1, z, n, gap=.3, r=3):
        """A bundle of n thin conduits side by side along `axis` ('u' or 'v'),
        centred on plan line `at`, from a0 to a1, their centres at height z."""
        for k in range(n):
            c = at+(k-(n-1)/2)*gap
            x = xy(c,0)[0] if axis == 'v' else xy(0,c)[1]
            ring = [(x+r*cos(i*tau/6),z+r*sin(i*tau/6)) for i in range(6)]
            if axis == 'v':
                lo,hi = sorted((xy(0,a0)[1],xy(0,a1)[1]))
                self.brushes.append(extrude(ring,'y',lo,hi,IRON,detail=True))
            else:
                lo,hi = sorted((xy(a0,0)[0],xy(a1,0)[0]))
                self.brushes.append(extrude(ring,'x',lo,hi,IRON,detail=True))

    def hose(self, points, z, width=.2, h=5):
        """A rubber hose lying on the floor along a plan polyline: mitred
        quads that meet edge to edge. Non-solid, so it never trips anyone."""
        def unit(p,q):
            du,dv = q[0]-p[0],q[1]-p[1]
            n = (du*du+dv*dv)**.5
            return du/n,dv/n
        w = width/2
        sides = []
        for i,p in enumerate(points):
            ds = [unit(points[j],points[j+1]) for j in (i-1,i) if 0 <= j < len(points)-1]
            nu,nv = sum(-d[1] for d in ds),sum(d[0] for d in ds)
            k = (nu*nu+nv*nv)**.5
            nu,nv = nu/k,nv/k
            # Mitre: stretch the offset so the strip keeps its width round bends.
            s = w/max(.5,abs(nu*-ds[0][1]+nv*ds[0][0]))
            sides.append(((p[0]+nu*s,p[1]+nv*s),(p[0]-nu*s,p[1]-nv*s)))
        for (l0,r0),(l1,r1) in zip(sides,sides[1:]):
            self.poly([l0,l1,r1,r0],z,z+h,HOSE)

    def genset(self, u0, v0, u1, v1, z):
        """A diesel generator on a skid, its panel facing -u."""
        B = self.box
        B(u0+.1,v0+.15,u1-.1,v1-.15,z,z+5,BEAM)
        B(u0+.2,v0+.3,u1-.15,v0+2,z+5,z+50,'metal_misc/ametal_m04a')
        self.panel(u0+.12,v0+.5,u0+.2,v0+1.7,z+20,z+44,'-x','ty_switch/meter',(128,128))
        cu = (u0+u1)/2
        x,c = xy(cu,0)[0],z+5+16
        ring = [(x+16*cos(i*tau/8),c+16*sin(i*tau/8)) for i in range(8)]
        lo,hi = sorted((xy(0,v0+2)[1],xy(0,v1-.4)[1]))
        self.brushes.append(extrude(ring,'y',lo,hi,'metal_misc/metal_m04r2',detail=True))
        B(cu-.12,v1-.4,cu+.12,v1-.3,z+5,z+40,IRON)
        B(u1-.45,v0+.9,u1-.25,v0+1.1,z+50,z+92,IRON)

    def spool(self, u, v, z, r=.9, width=1.0):
        """A cable drum standing on its rims, its axle along u."""
        x0,x1 = xy(u,0)[0],xy(u+width,0)[0]
        y,c = xy(0,v)[1],z+r*30
        def disc(lo,hi,rad,t):
            ring = [(y+rad*30*cos(i*tau/10),c+rad*30*sin(i*tau/10)) for i in range(10)]
            self.brushes.append(extrude(ring,'x',lo,hi,t,detail=True))
        disc(x0,x0+4,r,WOOD)
        disc(x1-4,x1,r,WOOD)
        disc(x0+4,x1-4,r*.62,'ty_switch/culvert')
        disc(x0-2,x0,.12,IRON)
        disc(x1,x1+2,.12,IRON)

    def spool_flat(self, u, v, z, r=.95, height=34):
        """A cable drum lying on its side, centred at u, v."""
        ring = lambda k: [(u+k*cos(i*tau/12),v+k*sin(i*tau/12)) for i in range(12)]
        self.poly(ring(r),z,z+4,WOOD)
        self.poly(ring(r*.62),z+4,z+height-4,'ty_switch/culvert')
        self.poly(ring(r),z+height-4,z+height,WOOD)
        self.poly(ring(.12),z+height,z+height+1,IRON)

    def junction(self, r, z0, z1):
        """A steel box where pipes or conduits end."""
        self.box(*r,z0,z1,IRON)

    def tire(self, u, v, z, r=.7, inner=.38, h=7):
        """A tyre lying flat: eight segments of a ring."""
        pts = lambda rad,k: (u+rad*cos(k*tau/8),v+rad*sin(k*tau/8))
        for k in range(8):
            self.poly([pts(r,k),pts(r,k+1),pts(inner,k+1),pts(inner,k)],z,z+h,'ty_switch/culvert')

    def broken_mg(self, name, u, v, z, yaw, floor=None):
        """A broken, smoking MG 42 that never works, like Radar's after it is
        shot up: no misc_mg42, so nobody can mount, repair or
        get a hint on it. The gun model held on its broken frame (the client
        shows frame start+1) 24 above where a misc_mg42 origin would be, and
        a thin white smoke; proved against a real broken one in
        tools/mgtest.py. With a floor, a post and plate carry it. A server's
        script may put a real one in its place (logic.GUNS)."""
        x,y = xy(u,v)
        self.entities.append(Entity('misc_gamemodel',dict(targetname=name+'_model',model='models/multiplayer/mg42/mg42.md3',
            origin=origin(x,y,z+24),angles=f'0 {yaw} 0',spawnflags='2',frames='1',start='1',fps='1')))
        # White puffs drift sideways by up to their start size each second and rise at `wait`; small puffs read as a
        # still column, so these are closer to Radar's EF_SMOKING puffs.
        self.entities.append(Entity('target_smoke',dict(targetname=name+'_smoke',origin=origin(x,y,z+30),spawnflags='6',delay='90',
            time='1900',duration='800',start_size='16',end_size='38',wait='26')))
        X,Y = round(x),round(y)
        self.entities.extend(logic.gun_entities(name,x,y,z,yaw,
            Box((X-2,Y-2,z+52),(X+2,Y+2,z+56),dict.fromkeys(FACE_NAMES,'common/nodraw'))))
        if floor is not None:
            self.box(u-.1,v-.1,u+.1,v+.1,floor,z+4,IRON)
            self.box(u-.3,v-.3,u+.3,v+.3,z+4,z+6,STEEL)
            self.box(u-.05,v-.05,u+.05,v+.05,z+6,z+16,IRON)

        # No clip: the gun is decoration and players pass through it.

    def dressing(self):
        """Set dressing, each piece proved in
        tools/fxtest.py first."""
        B = self.box
        # The generator's green status lamp, its conduits to the gate post and their junction box came out again. The
        # HOCHSPANNUNG plate went to the switchboard room beside the panel, and the wall above the drums has a smoking
        # ban, a pallet leaned between drums and crates, and grime.
        self.panel(368.4,1041,369.6,1041.07,196,232,'-y','ty_switch/hochspannung',(256,256))
        self.panel(216,982.93,217.7,983,YARD+92,YARD+130,'+y','ty_switch/rauchen',(256,192))
        self.pallet(218.25,983,YARD)
        for a,c,lo,hi in ((214.97,221.5,YARD,YARD+70),(216.8,219.2,YARD+144,YARD+198)):
            part = solid(a,982.95,c,983,lo,hi,'common/nodraw')
            part.textures['+y'] = 'ty_switch/wallgrime'
            part.fit['+y'] = (256,256)
            self.brushes.append(part)

        # Track yard: two semaphore signals on the verges, a ground lever
        # frame by the switches, spare sleepers and rails (only where the
        # verge is clear of doors and paths).
        def signal(u,v,z):
            B(u-.35,v-.35,u+.35,v+.35,z,z+6,CONCRETE)
            B(u-.18,v-.18,u+.18,v+.18,z+6,z+236,IRON)
            B(u-.24,v-.24,u+.24,v+.24,z+236,z+240,IRON)
            arm = solid(u-.06,v+.18,u+.06,v+2.3,z+214,z+225,IRON)
            arm.textures['+x'] = arm.textures['-x'] = 'ty_switch/semaphore'
            arm.fit['+x'] = arm.fit['-x'] = (256,64)
            self.brushes.append(arm)
            B(u-.16,v+.18,u+.16,v+.6,z+192,z+206,IRON)
        signal(147,1011.2,178)
        # Between the verge and the sleepers, out of the path.
        signal(267.35,1012.85,178)
        B(164.9,1010.7,167.7,1011.5,178,190,IRON)
        for i in range(5):
            u = 165.2+.55*i
            B(u,1011.02,u+.12,1011.16,190,212-4*(i%2),IRON)
            grip = solid(u-.02,1011.0,u+.14,1011.18,212-4*(i%2),216-4*(i%2),IRON)
            grip.textures = dict.fromkeys(grip.textures,'ty_switch/semaphore')
            grip.fit = dict.fromkeys(grip.textures,(256,64))
            self.brushes.append(grip)
        def sleepers(u,v,layers,rows,z=178):
            for k in range(layers):
                for r in range(rows):
                    b = v+r*.62
                    B(u+.1*(k%2),b,u+4.5+.1*(k%2),b+.56,z+k*6,z+k*6+6,WOOD)
        sleepers(127,1029.3,4,4)
        for v in (1029.4,1031.0):
            B(132.6,v,145.4,v+.5,178,182,WOOD)
        for v in (1029.9,1030.35,1030.8):
            B(132.8,v,145.2,v+.16,182,187,STEEL)

        # The underpass: two of its fittings flicker and the floor wears dark where people walk. The dust by the
        # supply room spawned its puffs where players stand and flickered through their view: gone.
        for u,v in ((192.05,1023.5),(207,1037.6)):
            for b in self.brushes:
                if (hasattr(b,'mins') and b.textures.get('-z') == 'lights/light_c01_2k'
                        and abs(320+(b.mins[0]+b.maxs[0])/60-u) < .1 and abs(1020-(b.mins[1]+b.maxs[1])/60-v) < .1):
                    b.textures['-z'] = 'ty_switch/light_flicker'
        def stain(a,b,c,d,z,t='ty_switch/grime'):
            part = solid(a,b,c,d,z,z+.25,'common/nodraw')
            part.textures['+z'] = t
            part.fit['+z'] = (256,256)
            self.brushes.append(part)
        # The long passage and supply room floor is at -56, the drop
        # passage at -16 (underpass()'s own LOW and FL, not the module's).
        for r,z in (((189.6,1003.2,193.6,1007.2),-56),((190.4,1014.6,194.4,1018.6),-56),((189,1026.6,193,1030.6),-56),
                    ((198.5,1035.4,202.5,1038.6),-16),((186.6,1009.4,189.4,1013.2),-56)):
            stain(*r,z)
        # Wear on the grass round the generator and at the Railworks yard door. The oil spills came out.
        stain(207.8,977.4,215.2,983,YARD)
        stain(257.4,1030.5,261.6,1032,178)

        # The canal bed: mud and gravel instead of grass round its pools. The reeds are gone.
        from layouts.trainyard_ground import ground_at
        cols = len(range(228,409,4))
        body = bytearray(self.index[18:])
        for k in range(len(body)):
            u,v = 228+4*(k%cols),924+4*(k//cols)
            if 314 <= u <= 352 and 1030 <= v <= 1116:
                z = ground_at(u,v)
                if z < -40:
                    body[k] = int(4*256/5+256/10)
                elif z < 0:
                    body[k] = int((3 if (u*7+v*3)%5 < 2 else 4)*256/5+256/10)
        self.index = self.index[:18]+bytes(body)

    def review_1122(self):
        """Jambs, sills and edges put right."""
        B = self.box
        # The signal room door's jambs stood on the brick beside the
        # opening as a lip; they now line the opening itself.
        self.drop(lambda u0,v0,u1,v1,z0,z1,n: n(v0,1058) and n(v1,1058.42) and n(z0,0) and n(z1,117)
                  and (n(u0,372.77) or n(u0,379)))
        for u in (373,378.77):
            B(u,1058,u+.23,1058.42,0,117,BEAM)
        # The gate office's corner posts stood on air at 169; they
        # now run into the ground.
        self.drop(lambda u0,v0,u1,v1,z0,z1,n: n(u0,387.75) and n(u1,388) and n(z0,169) and n(z1,330))
        for v in (997.1,1007.55):
            B(387.75,v,388,v+.35,100,330,BEAM)
        # The gate office's south windows sat inside the boundary
        # wall, only their lintels showing as two loose bars.
        self.drop(lambda u0,v0,u1,v1,z0,z1,n: u0 > 388.4 and u1 < 397.1 and n(v0,1008) and v1 < 1008.31
                  and z0 >= 237 and z1 <= 311)
        x0,x1 = xy(388.4,0)[0],xy(397.1,0)[0]
        y = xy(0,1008.15)[1]
        def guard(b):
            if not (isinstance(b,Brush) and {t for *_,t in b.planes} == {'common/clip'}):
                return False
            pts = [p for pl in b.planes for p in pl[:3]]
            return all(x0-1 <= p[0] <= x1+1 for p in pts if abs(p[1]-y) < 10 and 230 <= p[2] <= 270) and \
                abs(b.inside[1]-y) < 6 and x0 < b.inside[0] < x1 and 230 < b.inside[2] < 260
        self.brushes = [b for b in self.brushes if not guard(b)]

    def review_1211(self):
        """New dressing and the track bed."""
        B = self.box
        self.track_bed()

        # Pallets on the monitor building's north wall in place of
        # its windows, and a drum. Note 6: a cable drum by the switch.
        self.pallet(262.9,1032,ROAD)
        self.pallet(264.3,1032,ROAD)
        self.barrel(266.3,1031.2,ROAD,'props/barrel_m02')
        self.spool_flat(321.6,1011.35,ROAD,1.1,38)

        # The corner between the courtyard gate's pillar and the
        # brown block, clear of the gate itself.
        self.crate(223.15,970.15,YARD,1.7)
        self.crate(224.95,970.15,YARD,1.2)
        self.barrel(227.0,970.95,YARD)
        self.pipe(228.4,970.35,YARD,510,6)
        self.panel(225.2,970,226.4,970.12,YARD+68,YARD+118,'-y','ty_switch/breaker',(256,256))
        B(225.75,970,225.85,970.1,YARD+118,YARD+190,IRON)
        for k in range(3):
            self.run('u',970.12,223.3,227.8,YARD+190+8*k,3)
        # They run between two boxes, one with a drop to the ground and one on the downpipe's bracket.
        self.junction((223.1,970,223.9,970.4),YARD+180,YARD+216)
        self.junction((227.3,970,228.4,970.4),YARD+180,YARD+216)
        B(223.45,970,223.6,970.14,YARD,YARD+180,IRON)
        # Players can jump on the crates and the drum, but not on the pipework above them, nor from there over the
        # gate: thin clips on the wall and the pipe, one drum-shaped clip over hoops and bung, and one over the shut
        # gate.
        B(223,970,227.9,970.15,YARD+36,510,'common/clip')
        B(227.75,970,228.9,970.8,YARD,510,'common/clip')
        self.poly([(227.0+.7*cos(i*tau/12),970.95+.7*sin(i*tau/12)) for i in range(12)],YARD,YARD+58,'common/clip')
        B(222,973,223,980,YARD+172,510,'common/clip')
        self.decal((223,970,228.3,970.05),YARD,YARD+80,'-y','wallgrime',(256,256))

        # The arched passage. Everything that stands proud of the
        # walls hangs over head height, so the walls stay smooth to run along.
        floor = lambda v: YARD+(ROAD-YARD)*(v-983)/22
        self.run('v',201.8,984.1,1003.9,292,8,'swf/spipe_04')
        self.run('v',201.72,984.1,1003.9,314,5,'swf/spipe_04')
        for v in (986,991,996,1001):
            B(201.5,v,201.95,v+.15,281,322,IRON)
        for k in range(3):
            self.run('v',206.36,984.1,1003.9,300+8*k,3)
        for v in (985.5,990.5,995.5,1000.5):
            B(206.24,v,206.5,v+.1,295,321,IRON)
        # Every run ends in a box on the wall: at the north end with a drop to the ground, at the south end over the
        # arch's corner.
        for v,V in ((984.05,985.1),(1002.9,1003.95)):
            self.junction((201.5,v,202.3,V),274,328)
            self.junction((206.0,v,206.5,V),288,326)
        for u,U in ((201.5,201.66),(206.34,206.5)):
            for v in (984.45,1003.3):
                B(u,v,U,v+.2,round(floor(v))-4,290,IRON)
        for v,name,tall,wide,size in ((988,'breaker',46,1.5,(256,256)),(993.2,'meter',36,1.2,(128,128))):
            z = round(floor(v+wide))+80
            self.panel(206.3,v,206.5,v+wide,z,z+tall,'-x','ty_switch/'+name,size)
            B(206.38,v+wide/2-.05,206.5,v+wide/2+.05,z+tall,297,IRON)
        self.panel(206.42,997,206.5,998.3,262,293,'-x','ty_switch/hochspannung',(256,256))
        B(201.5,994,201.8,995,250,284,IRON)
        self.panel(201.8,994.2,201.86,994.8,262,274,'+x','ty_switch/semaphore',(256,64))
        for v in (984.2,990.7,997.2):
            z = round(floor(v))
            self.decal((201.5,v,201.55,v+6.3),z,z+84,'+x','wallgrime',(256,256))
            self.decal((206.45,v,206.5,v+6.3),z,z+84,'-x','wallgrime',(256,256))

        # The dead corner between the hut and the timber screen. One tree: the other's trunk stood in the hut's pier.
        self.tree(163.8,1047.6,370,ROAD)
        for k in range(4):
            for r in range(4-k):
                B(159.0+.1*(k%2),1051.4+r*.62+.31*k,163.6+.1*(k%2),1051.96+r*.62+.31*k,ROAD+6*k,ROAD+6*k+6,WOOD)
        self.spool_flat(166.6,1050.0,ROAD)
        self.tire(161.3,1049.4,ROAD)
        self.tire(161.36,1049.46,ROAD+7,.66,.4,6)

        # The timber screen's west face.
        self.crate(170.2,1037.9,ROAD,1.9)
        self.crate(170.7,1040.0,ROAD,1.4)
        self.barrel(171.4,1044.0,ROAD)
        self.barrel(171.35,1045.6,ROAD,'props/barrel_m02')
        self.panel(172.24,1034.2,172.4,1035.7,ROAD+48,ROAD+98,'-x','ty_switch/breaker',(256,256))
        B(172.3,1034.9,172.4,1035,ROAD+98,324,IRON)
        self.panel(172.33,1036,172.4,1037.1,ROAD+58,ROAD+92,'-x','ty_switch/hochspannung',(256,256))
        for k in range(3):
            self.run('v',172.08,1033.4,1046.4,324+8*k,3)
        self.lamp(168.4,1040.5,ROAD+150,230,'.85 .89 1')
        for v in (1033.05,1045.9):
            self.junction((171.85,v,172.2,v+.75),314,350)
        # No foothold on the boxes and conduits.
        B(171.85,1033,172.4,1046.8,ROAD+59,356,'common/clip')
        # A tyre hung on a peg.
        y,z = xy(0,1043.4+.35)[1],ROAD+118
        x0,x1 = xy(172.16,0)[0],xy(172.4,0)[0]
        for k in range(8):
            at = lambda r,j: (y+r*cos(j*tau/8),z+r*sin(j*tau/8))
            self.brushes.append(extrude([at(20,k),at(20,k+1),at(11,k+1),at(11,k)],'x',x0,x1,
                                        'ty_switch/culvert',detail=True))
        B(172.0,1043.68,172.4,1043.82,ROAD+126,ROAD+129,IRON)

        # Walkways, vents and a hatch on the carriage's roof, clear
        # of the contact wire over its middle.
        S = CAR_SHIFT
        for v in (1019.0,1022.3):
            for k in range(2):
                B(187.6+S,v+.38*k,202.4+S,v+.34+.38*k,394,397,WOOD)
            for i in range(7):
                u = 188+S+2.33*i
                B(u,v-.05,u+.12,v+.77,391,394,BEAM)
        for u,v in ((190.5,1020.35),(194,1021.75),(200.6,1020.35)):
            for lo,hi,r,t in ((391,398,.24,IRON),(398,403,.36,RUST)):
                self.poly([(u+S+r*cos(i*tau/8),v+r*sin(i*tau/8)) for i in range(8)],lo,hi,t)
        B(196.4+S,1019.95,197.9+S,1020.75,391,395,IRON)
        B(196.5+S,1020.0,197.8+S,1020.7,395,397,RUST)

        # The wall across the canal. A chalk cat, the address
        # and a yard's worth of leftovers. The ground there is at 165.
        W, G = 1083, 165
        self.decal((250.6,W-.05,254.6,W),G+40,G+160,'+y','chalk_cat',(256,256))
        self.decal((228.6,W-.05,239.0,W),G+48,G+126,'+y','gibhub',(1024,256))
        for u in (241.2,242.6,248.9):
            self.pallet(u,W,G)
        self.crate(244.3,W-2.1,G,2.0)
        self.crate(244.5,W-1.9,G+60,1.4,tarp=True)
        self.crate(246.5,W-1.6,G,1.5)
        self.drums(255.6,W-.85,G)
        self.crate(258.6,W-1.9,G,1.8)
        self.spool_flat(260.9,W-1.05,G)
        self.panel(246.7,W-.14,248.1,W,G+70,G+118,'+y','ty_switch/breaker',(256,256))
        B(247.35,W-.1,247.45,W,G+118,G+134,IRON)
        for k in range(3):
            self.run('u',W-.12,240.2,250.2,G+134+8*k,3)
        self.junction((250.0,W-.35,250.6,W),G+124,G+160)
        for u in (241,244.5,249.2):
            B(u,W-.24,u+.1,W,G+129,G+156,IRON)
        self.pipe(240.0,W-.35,G,G+165,5)
        self.decal((240.4,W-.05,250.4,W),G,G+70,'+y','wallgrime',(256,256))
        # Light enough to read the paint through the gates.
        for u in (234,245,253):
            self.lamp(u,W-3.2,G+125,270,'1 .85 .65')

        # The hall's front beside the wash, clear of the doors.
        F = 1032
        self.pallet(217.0,F,ROAD)
        self.pallet(218.3,F,ROAD)
        self.crate(219.8,F-1.35,ROAD,1.3)
        self.barrel(221.9,F-.75,ROAD)
        self.barrel(223.3,F-.75,ROAD,'props/barrel_m02')
        self.panel(220.6,F-.14,222.1,F,ROAD+62,ROAD+112,'+y','ty_switch/breaker',(256,256))
        self.panel(218.9,F-.07,220,F,ROAD+66,ROAD+100,'+y','ty_switch/rauchen',(256,192))
        B(221.3,F-.1,221.4,F,ROAD+112,ROAD+132,IRON)
        for k in range(3):
            self.run('u',F-.12,216.5,224.3,ROAD+132+8*k,3)
        B(216.5,F-.24,224.3,F,ROAD+61,350,'common/clip')
        for u in (217.4,220.2,223.2):
            B(u,F-.24,u+.1,F,ROAD+127,ROAD+155,IRON)
        self.decal((216.5,F-.05,224.2,F),ROAD,ROAD+66,'+y','wallgrime',(256,256))

    def canal_fences(self):
        """Tall timber fences on the east side of the canal, south of the rail
        bridge: cover for attackers on their way to the passage."""
        import random
        rng = random.Random(23)
        E = PASSAGE[1]
        # One fence from the bridge's pillar on, in two straight runs that meet, clear of the boat (u 340-346);
        # attackers come round its south end.
        for (u,v),(U,V) in (((E+.2,1029.9),(E+1.6,1036.6)),((E+1.6,1036.6),(E+1.0,1041.6)),
                            # And one down the west bank, a step for every piece of the slope.
                            ((318.6,1065.8),(318.6,1061.2)),((318.6,1061.2),(318.6,1056.6)),((318.6,1056.6),(318.6,1051.9))):
            du,dv = U-u,V-v
            n = round(hypot(du,dv)/.85)
            nu,nv = dv/hypot(du,dv),-du/hypot(du,dv)     # towards the bank
            foot = min(ground_at(u+du*k/n,v+dv*k/n) for k in range(n+1))-24
            crest = max(ground_at(u+du*k/n,v+dv*k/n) for k in range(n+1))+128
            at = lambda f,w: (u+du*f+nu*w,v+dv*f+nv*w)
            for k in range(n):
                f,g = (k+.03)/n,(k+.97)/n
                self.poly([at(f,0),at(g,0),at(g,.16),at(f,.16)],foot,crest+rng.randint(-8,4),WOOD)
            for f in (0,.5,1):
                a,b = max(f-.02,0),min(f+.03,1)
                self.poly([at(a,.16),at(b,.16),at(b,.42),at(a,.42)],foot,crest+6,BEAM)
            for z in (crest-104,crest-28):
                self.poly([at(0,.16),at(1,.16),at(1,.28),at(0,.28)],z,z+7,BEAM)
            # Smooth to walk along, and no higher than the boards: a wall nobody saw stood over them.
            self.poly([at(0,0),at(1,0),at(1,.42),at(0,.42)],foot,crest-8,'common/clip')

    def curved_bed(self):
        """West of u 133 the bed follows the rails round the bend to the
        barricade. The flat slab there drops 8 and is tiled at the old height, in
        sectors about the bend's centre."""
        BED = 9
        CV = 1021+CURVE_R
        L,S,R,top = rect(85,1000,133,1062)
        keep = []
        for b in self.brushes:
            if (hasattr(b,'mins') and b.maxs[2] == ROAD and b.textures.get('+z') == 'ty_switch/turf'
                    and b.mins[0] == L and b.maxs[1] <= top and b.mins[1] >= S):
                keep.append(replace(b,maxs=(R,b.maxs[1],ROAD-8),textures={}))
                keep.append(replace(b,mins=(R,*b.mins[1:]),textures=dict(b.textures)))
                continue
            keep.append(b)
        assert len(keep) == len(self.brushes)+2
        self.brushes = keep
        corner = atan2(CURVE_U-85,CV-1000)
        turns = sorted({*(CURVE_TURN*i/14 for i in range(15)),corner})
        at = lambda a,r: (CURVE_U-r*sin(a),CV-r*cos(a))
        edge = lambda a: min((CURVE_U-85)/max(sin(a),1e-6),(CV-1000)/max(cos(a),1e-6))
        def tile(points, name):
            pts = [q for i,q in enumerate(points) if hypot(q[0]-points[i-1][0],q[1]-points[i-1][1]) > .02]
            if len(pts) > 2:
                area = sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(pts,pts[1:]+pts[:1]))
                pts = pts if area < 0 else pts[::-1]
                self.brushes.append(column([xy(*q) for q in pts][::-1],ROAD-8,ROAD,'ty_switch/'+name,detail=True))
        def sector(a, b, near, far, n):
            """Between two spokes from one radius to another, in n rings: quads of (u, v, on the edge)."""
            spoke = lambda t: [(*at(t, near(t)+(far(t)-near(t))*k/n), k in (0, n) or t in (turns[0], turns[-1])) for k in range(n+1)]
            A, C = spoke(a), spoke(b)
            out = []
            for k in range(n):
                q = [A[k], A[k+1], C[k+1], C[k]]
                q = [p for m, p in enumerate(q) if hypot(p[0]-q[m-1][0], p[1]-q[m-1][1]) > .02]
                if len(q) > 2:
                    out.append(q)
            return out
        self.grass = []
        lo,hi = CURVE_R-BED,CURVE_R+BED
        for a,b in zip(turns,turns[1:]):
            self.grass += sector(a, b, lambda t: 0, lambda t: lo, 9)
            tile([at(a,lo),at(a,hi),at(b,hi),at(b,lo)],'trackbed')
            self.grass += sector(a, b, lambda t: hi, edge, 6)
        # Straight on to the opening in the wall.
        for u0,u1,name in ((85,CURVE_U-hi,'turf'),(CURVE_U-hi,CURVE_U-lo,'trackbed'),(CURVE_U-lo,CURVE_U,'turf')):
            if name == 'turf' and u1-u0 > 2:
                n,m = max(2,round((u1-u0)/4)),max(2,round((1062-CV)/4))
                node = lambda i,j: (u0+(u1-u0)*i/n,CV+(1062-CV)*j/m,i in (0,n) or j in (0,m))
                self.grass += [[node(i,j),node(i+1,j),node(i+1,j+1),node(i,j+1)] for i in range(n) for j in range(m)]
            else:
                tile([(u0,CV),(u1,CV),(u1,1062),(u0,1062)],name)
        # The grass edge follows: rectangles laid along each piece's chord.
        for r,inward,name in ((hi,-1,'verge_n'),(lo,1,'verge_s')):
            along = 0
            N = 16
            for i in range(N):
                a,b = xy(*at(CURVE_TURN*(i+1)/N,r)),xy(*at(CURVE_TURN*i/N,r))
                length = hypot(b[0]-a[0],b[1]-a[1])
                dx,dy = (b[0]-a[0])/length,(b[1]-a[1])/length
                off = lambda p,d: (p[0]+dy*d,p[1]-dx*d)
                w = 27
                near,far = (0,w) if inward < 0 else (-w,0)
                part = column([off(a,near),off(a,far),off(b,far),off(b,near)],ROAD,
                              # Neighbours overlap at the bend, so not in one plane.
                              ROAD+(.25 if i%2 else .45),'ty_switch/'+name,'common/nodraw','common/nodraw',detail=True)
                part.turned = (off(a,near),(dx,dy),.5,w/64,along)
                along -= length/.5
                self.brushes.append(part)

    def track_bed(self):
        """Gravel under the three tracks, their whole length, with the grass
        starting either side of them. The flat
        ground is cut along the bed's edges; its shape stays the same."""
        self.curved_bed()
        bed = [(133,1011.5,294,1030.5),(294,1009,406,1032)]
        keep = []
        for b in self.brushes:
            if not (hasattr(b,'mins') and b.maxs[2] == ROAD and b.textures.get('+z') == 'ty_switch/turf'):
                keep.append(b)
                continue
            rest = [(b.mins[0],b.mins[1],b.maxs[0],b.maxs[1])]
            for r in bed:
                L,S,R,N = rect(*r)
                left = []
                for x0,y0,x1,y1 in rest:
                    a,c,d,e = max(x0,L),max(y0,S),min(x1,R),min(y1,N)
                    if a >= d or c >= e:
                        left.append((x0,y0,x1,y1))
                        continue
                    part = replace(b,mins=(a,c,b.mins[2]),maxs=(d,e,b.maxs[2]))
                    part.textures = {**b.textures,'+z':'ty_switch/trackbed'}
                    keep.append(part)
                    left += [q for q in ((x0,y0,a,y1),(d,y0,x1,y1),(a,y0,d,c),(a,e,d,y1)) if q[0] < q[2] and q[1] < q[3]]
                rest = left
            keep += [replace(b,mins=(x0,y0,b.mins[2]),maxs=(x1,y1,b.maxs[2]),textures=dict(b.textures))
                     for x0,y0,x1,y1 in rest]
        self.brushes = keep
        # Grass creeps over the edges.
        for a,c in ((133,224),(253,294)):
            n = round((c-a)/17)
            for i in range(n):
                u,U = a+(c-a)*i/n,a+(c-a)*(i+1)/n
                self.decal((u,1011.5,U,1012.4),ROAD,ROAD+.25,'+z','verge_n',(1024,64))
                self.decal((u,1029.6,U,1030.5),ROAD,ROAD+.25,'+z','verge_s',(1024,64))
        # And where the banks meet the gravel at the east end.
        self.decal((376,1031.1,383,1032),ROAD,ROAD+.25,'+z','verge_s',(422,64))
        # And up its west side, where it stopped in a straight line.
        self.decal((376,1028.6,376.9,1031.1),ROAD,ROAD+.25,'+z','verge_w',(64,151))
        self.decal((376,1008,388,1008.9),ROAD,ROAD+.25,'+z','verge_n',(723,64))

    def east_end(self):
        """The signal house front and the yard corner by the barrels
."""
        # Its two windows stood half inside the shutter wall at u 396, and
        # The switch yard's girder strips and lamp over the door go too.
        self.drop(lambda u0,v0,u1,v1,z0,z1,n: v0 > 1031.6 and n(v1,1032) and z0 >= 221 and z1 <= 296
                  and u0 > 394.8 and u1 < 403.8)
        self.drop(lambda u0,v0,u1,v1,z0,z1,n: n(v0,1031.65) and n(v1,1032) and n(z0,295) and n(z1,352))
        self.drop(lambda u0,v0,u1,v1,z0,z1,n: n(u0,390.58) and n(u1,391.42) and n(z0,281) and n(z1,305))
        lamp = origin(*xy(391,1031.23),282)
        self.entities = [e for e in self.entities if not (e.classname == 'light' and e.keys.get('origin') == lamp)]
        # The cache's clip rose from the ground to 480, so nobody could stand on the drums. It covers their rims now
        # and stops at their tops (54, inside a jump); the crate beside them is solid.
        self.drop(lambda u0,v0,u1,v1,z0,z1,n: n(u0,390.57) and n(v0,1009) and n(u1,396) and n(v1,1013.4)
                  and n(z1,480))
        for u,v in ((391.34,1012.65),(392.81,1012.65),(392.03,1011.31)):
            self.poly([(u+.7*cos(i*tau/12),v+.7*sin(i*tau/12)) for i in range(12)],178,232,'common/clip')
        # The lamp box on the fence beside them is no ledge to stand on.
        self.box(391.9,1009,393.1,1009.6,302,390,'common/clip')
        # The switch yard's plinth and its steel cap along the retaining wall at u 398 show through the grass in
        # patches: the wall goes straight into the ground, and its piers with it.
        self.drop(lambda u0,v0,u1,v1,z0,z1,n: n(v0,964) and n(v1,981) and u0 > 397 and u1 < 399 and z1 <= 67)
        self.drop(lambda u0,v0,u1,v1,z0,z1,n: n(u0,397.35) and n(u1,398.65) and n(z0,67) and n(z1,411))
        for v in (964,978):
            self.box(397.35,v,398.65,v+1,0,411,BRICK)

    def canal_stair(self):
        """The switch yard's solid flight up from the canal to the freight office
        bridge, the landing beside the bridge and the concrete pier under
        it give way to an open flight like the depot's (notes
        1-2), straight up to the bridge's west edge so it stands out no
        further than it must. A new handrail follows it."""
        x = lambda u: xy(u,0)[0]
        y = lambda v: xy(0,v)[1]
        # The old treads, the pier, the landing and its handrail.
        self.drop(lambda u0,v0,u1,v1,z0,z1,n: u0 > 293.99 and u1 < 298.61 and n(v0,1087.5) and n(v1,1093.45)
                  and n(z0,64))
        self.drop(lambda u0,v0,u1,v1,z0,z1,n: n(u0,298.6) and n(u1,300.85) and n(v0,1087.5) and n(v1,1093.45))
        self.drop(lambda u0,v0,u1,v1,z0,z1,n: u0 > 293.99 and u1 < 298.8 and n(v0,1093.33) and n(v1,1093.4))
        self.drop(lambda u0,v0,u1,v1,z0,z1,n: n(u0,298.75) and n(u1,300.85) and n(v0,1093.3) and n(z0,213))
        self.brushes = [b for b in self.brushes if hasattr(b,'mins') or not hasattr(b,'inside') or not (
            x(294)-1 < b.inside[0] < x(298.6)+1 and abs(b.inside[1]-y(1093.4)) < 8 and 100 < b.inside[2] < 230)]
        a,c,v = 300.87-4.6,300.87,1093.45
        self.open_flight(a,1087.5,c,v,'+u',64,176,7)
        # Posts at each tread on the open side, standing on the stringer,
        # and a sloped rail.
        # The bridge's corner post is the last one.
        for i in range(7):
            u = a+(c-a)*i/7
            z = 64+16*i
            self.box(u+.04,v-.183,u+.17,v-.113,z+8,z+40,IRON)      # a unit behind the rail's face
        # It ends at the height of the landing's rail.
        rail = [(x(a),64+37),(x(c),176+37),(x(c),176+42),(x(a),64+42)]
        self.brushes.append(extrude(rail,'y',y(v-.08),y(v-.08)+5,IRON,detail=True))

    def ambience(self):
        """Looping sounds from ET's own set: machines and
        hum where the generators and switchgear are, a transformer in the
        substation, drips and steam below ground, the hall's draught,
        crickets by the trees and water in the canal. The side generator's
        hum stops when it is destroyed and comes back with the repair: the
        script toggles it with alertentity, since disablespeaker only drives
        speaker-script sounds. The underpass sounds
        stay below ground."""
        LOW,FL,CL = -56,-16,128
        for u,v,z,noise,vol,rad,name in [
                (196.6,1000.3,LOW+30,'machine_02',110,500,None),
                (196.6,1022.0,LOW+30,'machine_01',100,500,None),
                (196.9,1008.4,LOW+50,'hum',70,350,None),
                (192.0,1024.0,60,'steam_02',55,220,None),
                (190.5,1031.0,LOW+20,'dripping_01',55,200,None),
                (190.0,995.0,LOW+10,'dripping_02',50,300,None),
                (186.3,1011.3,CL-10,'lights',50,250,None),
                (211.9,981.0,YARD+30,'machine_01',120,600,'generator_hum'),
                (187.6,973.0,YARD+40,'machine_03',90,450,None),
                (246.0,995.0,200,'transformer',140,700,None),
                (198.0,1040.0,260,'wind_hall',40,700,None),
                (235.0,1050.0,200,'crickets_01',50,600,None),
                (110.0,1040.0,200,'crickets_02',50,700,None),
                (300.0,960.0,200,'crickets_01',50,700,None),
                (334.0,1090.0,20,'water_01',50,600,None),
                (395.0,1020.0,240,'wind_city',40,900,None),
                # Machines and hum.
                (152.0,994.0,200,'machine_03',70,420,None),
                (192.6,1021.0,276,'hum',40,180,None),
                (300.0,1000.0,220,'steam_01',55,600,None),
                (297.5,1105.5,230,'machine_01',85,380,None),
                (378.0,1049.0,30,'dripping_02',60,380,None),
                (372.0,1043.0,60,'fan_slow',45,320,None)]:
            keys = dict(origin=origin(*xy(u,v),z),noise=f'sound/world/{noise}.wav',spawnflags='1',
                        volume=str(vol),radius=str(rad))
            if name:
                keys['targetname'] = name
            self.entities.append(Entity('target_speaker',keys))

    def yard_fixes(self):
        """The track bed's edges and the annex step (7 and 9)."""
        grass = 'ty_switch/turf'
        # The banks climb to the tracks' own height (trainyard_ground.height): one crest, no lip and no add-on ramp.
        # These fill the strip between bank and bed.
        for r,t in (((255.5,1008,264,1009),grass),((285,1008,296,1009),grass),((294,1009,296,1010),grass),
                    ((376,1008,388,1009),'ty_switch/trackbed')):
            self.box(*r,170,178,t)
        # The depot floor is 2 lower than the ground outside. The grass eases down to it along the whole front.
        self.carve(262,1030.5,294,1032,170,178)
        self.brushes.append(replace(wedge(rect(266,1030.5,294,1032),170,176,178,'+y',grass,grass),detail=True))
        mark = len(self.brushes)
        self.ground(262,1030.5,266,1032,(178,178,176,178),grass)
        for b in self.brushes[mark:]:
            b.detail = True
        # The threshold of the annex arch is wood like the step before it.
        for b in self.brushes:
            if hasattr(b,'mins') and b.maxs[2] == 178 and b.mins[2] == BASE:
                p = (320+b.mins[0]/30,1020-b.maxs[1]/30,320+b.maxs[0]/30,1020-b.mins[1]/30)
                if all(abs(x-y) < .02 for x,y in zip(p,(196.6,1047,202.6,1048))):
                    b.textures = {**b.textures,'+z':'wood/wood_m06a','+y':'wood/wood_m06a'}

    def lane_fixes(self):
        """The alley and the lane."""
        B = self.box
        # The last pier of the switch yard's retaining wall stood alone by the viaduct.
        self.drop(lambda u0,v0,u1,v1,z0,z1,n: u0>244.2 and u1<245.8 and n(v0,1065) and n(v1,1066) and z0 == 67)
        # The building east of the lane reaches the viaduct, closing the slot
        # between its south wall and the deck. It stands on the block south
        # of it, which ends at u 279.
        B(262,1065,279,1065.8,343,513,BRICK)
        B(261.6,1065.4,279.4,1066.2,513,521,CONCRETE)
        B(262,1065,279,1065.8,521,920,'common/clip')
        # No standing on the pocket wall's top or the lamp girder beside it.
        B(253,1027.8,255.6,1031.6,414,920,'common/clip')
        # Nor on the sills, bands and cap of the lane building's west wall:
        # clip from the ground to the sky, south of the side gate.
        B(261.45,1033,262,1065.8,150,920,'common/clip')

    def hall_lofts(self):
        """A fenced loft along the whole of the hall's back wall, recessed
        into it at catwalk height and full of stores and machines (review), twice as tall as first built (note
        1), and a store room hung from the roof truss above it.
        World plan coordinates (after the FTL shift)."""
        B = self.box
        # Into the back wall and the annex roof behind it, from 2 above the
        # annex ceiling. Above the annex roof slab its brick shell stands
        # out against the hall wall, under a concrete roof.
        F,T = 344,530
        self.carve(180.6,1047,213.9,1050.9,342,T+10)
        B(181,1047,213.3,1050.5,342,F,WOOD)
        B(181,1047,213.3,1050.5,T,T+10,CONCRETE)
        B(180.6,1050.5,213.9,1050.9,342,T+10,BRICK)
        B(180.6,1047,181,1050.5,342,T+10,BRICK)
        B(213.3,1047,213.9,1050.5,342,T+10,BRICK)
        # Mesh full height on half as many posts, clear of the downpipe at
        # u 194.8.
        self.store(181,1047,213.3,1050.5,F,'b','',T-F-6,5.4)
        self.crate(181.4,1047.5,F,2.0)
        self.crate(181.6,1047.7,F+60,1.2,tarp=True)
        self.crate(181.55,1049.55,F,.9)
        self.drums(184.4,1049.6,F)
        self.genset(187.3,1047.4,188.7,1050.4,F)
        for u,h in ((189.4,96),(191.1,62)):
            self.panel(u,1049.9,u+1.5,1050.5,F+12,F+h,'+y','props/controlpanel_c02',(128,64))
        self.spool(193.2,1048.4,F)
        self.tire(195.5,1049.6,F)
        self.tire(195.55,1049.65,F+7,.66,.4,6)
        self.tire(195.5,1049.6,F+13,.7,.38,7)
        self.crate(197.0,1047.6,F,1.7)
        self.crate(197.2,1047.8,F+51,1.2,tarp=True)
        self.crate(198.9,1048.5,F,1.6)
        self.crate(199.1,1048.7,F+48,1.2)
        self.crate(199.2,1048.8,F+84,1.0,tarp=True)
        self.barrel(201.5,1049.6,F)
        self.barrel(201.7,1048.2,F,'props/barrel_m02')
        self.barrel(201.5,1049.6,F+54,'props/barrel_m02')
        self.crate(203.3,1048.6,F,1.7)
        self.crate(205.2,1049.0,F,1.3)
        self.crate(203.4,1048.5,F+51,1.2,tarp=True)
        self.genset(207.4,1047.4,208.8,1050.4,F)
        self.crate(209.6,1047.7,F,2.0)
        self.crate(209.8,1047.9,F+60,1.5)
        self.crate(209.9,1048.0,F+105,1.0,tarp=True)
        self.barrel(212.5,1048.0,F)
        self.crate(211.9,1049.1,F,1.2)
        # Conduits on straps along the back wall, under the roof.
        self.conduits('u',1050.1,181,213.3,T-12,3,.25)
        for u in range(183,213,5):
            B(u,1049.7,u+.1,1050.5,T-18,T,IRON)
        # Ceiling fittings you can see, one per bay or so. The hung store room over it is gone.
        for u in (184,191,198,205,211.5):
            self.fixture(u,1048.6,T,230)

    def underpass(self):
        """The underpass (-s, images 14-22). A short drop
        through a hole in the FTL hallway floor lands in a brick passage.
        Straight on and left, a dogleg stair climbs into the FTL hall by
        its west wall. Across from that stair, a few steps lead down into
        a long, wide passage under the tracks: mesh store rooms and a
        supply room on one side, recesses with generators, barrels and
        switchgear on the other, big pipes on brackets above them and
        conduits along the ceiling. A stair at its north end comes up in
        the Railworks generator cage."""
        FL,CL = -16,128
        # The long passage is much wider, with a lower floor, and under the tracks a higher ceiling as well.
        LOW,HIGH = -56,164
        E = 195.8
        RES,M = 20,10
        U0,V0,U1,V1 = 182,976,228,1049
        H,W = (V1-V0)*RES,(U1-U0)*RES
        def mask(*rects):
            out = np.zeros((H,W),bool)
            for a,b,c,d in rects:
                out[round((b-V0)*RES):round((d-V0)*RES),round((a-U0)*RES):round((c-U0)*RES)] = True
            return out
        def grow(m):
            out = m.copy()
            for k in range(1,M+1):
                out[k:] |= m[:-k]; out[:-k] |= m[k:]
            g = out.copy()
            for k in range(1,M+1):
                g[:,k:] |= out[:,:-k]; g[:,:-k] |= out[:,k:]
            return g
        def rects(m):
            done,live = [],{}
            for y in range(H+1):
                runs = set()
                if y < H:
                    d = np.diff(np.concatenate(([0],m[y].astype(np.int8),[0])))
                    runs = set(zip(np.flatnonzero(d == 1),np.flatnonzero(d == -1)))
                for k in [k for k in live if k not in runs]:
                    done.append((k[0],live.pop(k),k[1],y))
                for k in runs:
                    live.setdefault(k,y)
            return [(U0+c0/RES,V0+r0/RES,U0+c1/RES,V0+r1/RES) for c0,r0,c1,r1 in done]
        # The store rooms between v 1004 and 1020 give way to one wide supply room, as deep as the passage used to be
        # wide.
        alcoves = [(185.8,996.8,188.3,1003.2),(185.8,1020.8,188.3,1027.2)]
        supply = (184.3,1007,188.3,1015.6)
        # Recesses in the east wall.
        recesses = [(E,v0,197.3,v1) for v0,v1 in ((997.4,1003.2),(1006.2,1010.6),(1012.2,1016.6),(1020.4,1026.8))]
        # Open spaces: plan rect, floor, ceiling. The stair to the cage is half a unit narrower, so the Railworks wall
        # closes the side of its mouth toward the stairwell corridor.
        spaces = [((184,1035.6,225.5,1039.6),FL,CL),
                  ((184,1039.6,188.1,1043.5),FL,CL),((184,1043.5,192.3,1046.8),FL,CL),
                  ((188.5,1040.25,192.3,1043.5),FL,CL),
                  ((188.3,979.2,191.8,990.4),LOW,CL),
                  ((188.3,990.4,E,996),LOW,CL),((188.3,996,E,1032),LOW,HIGH),((188.3,1032,E,1035.6),LOW,CL),
                  *[(r,LOW,CL) for r in alcoves],(supply,LOW,CL),
                  *[(r,LOW,LOW+100) for r in recesses]]
        # Holes up through the floors: the cage, the hall and the hallway. The hall hole reaches north over the first
        # flight, so nobody runs into its rim coming down; the hallway hole is thinner, leaving a wider strip to walk
        # past it.
        holes = [([(188.3,979.2,191.8,986.5)],YARD,CONCRETE),
                 ([(184,1039.6,188.1,1040.25),(184,1040.25,192.3,1046.8)],146,CONCRETE),
                 ([(221.5,1036.8,225.5,1039.6)],178,WOOD)]
        nan = np.nan
        f,c = np.full((H,W),nan),np.full((H,W),nan)
        lo,hi = np.full((H,W),np.inf),np.full((H,W),-np.inf)
        cap = np.zeros((H,W),np.int8)
        caps = [None]
        for r,fl,cl in spaces:
            m = mask(r)
            f[m],c[m] = fl,cl
            g = grow(m)
            lo[g] = np.minimum(lo[g],fl-16)
            hi[g] = np.maximum(hi[g],cl+8)
        open_ = ~np.isnan(f)
        for rs,top,t in holes:
            m = mask(*rs)
            g = grow(m)
            hi[g] = np.maximum(hi[g],top)
            caps.append(t)
            cap[g] = len(caps)-1
            c[m & open_] = top
        cut = np.isfinite(lo)
        for key in {(a,b) for a,b in zip(lo[cut],hi[cut])}:
            for r in rects(cut & (lo == key[0]) & (hi == key[1])):
                self.carve(*r,*key)
        # The stair passes under the Railworks' north wall: a low mouth in the
        # wall's foot, running back under its floor, leaves room for the
        # step-up over the treads beneath it.
        self.carve(188.3,983,191.8,986.5,YARD,YARD+30)
        # Lining: a floor slab under the open floor, a ceiling over it (brick
        # with a cap where it rims a hole), and brick wherever it is not open.
        F,C = np.where(open_,f,0),np.where(open_,c,0)
        keys = np.stack([open_.astype(float),F,C,np.where(cut,lo,0),np.where(cut,hi,0),cap.astype(float)],-1)
        for key in np.unique(keys[cut],axis=0):
            is_open,fl,cl,a,b,k = key
            where = cut & np.all(keys == key,-1)
            t = caps[int(k)]
            parts = []
            if is_open:
                if a < fl:
                    parts.append((a,fl,CONCRETE,None))
                if t and b > cl+8:
                    parts.append((cl,b,BRICK,t))
                elif b > cl:
                    # A concrete soffit, and brick above it where the
                    # neighbouring ceiling is higher.
                    parts.append((cl,min(b,cl+8),CONCRETE,None))
                    if b > cl+8:
                        parts.append((cl+8,b,BRICK,None))
            else:
                parts.append((a,b,BRICK,t))
            for r in rects(where):
                for z0,z1,side,top in parts:
                    box = solid(*r,z0,z1,side,False)
                    if top:
                        box.textures['+z'] = top
                    self.brushes.append(box)
        B = self.box
        # The shaft keeps that height all the way down the stair, so a sprint down it no longer meets the rim of the
        # hole halfway: brick walls and a brick ceiling at YARD+30, and a lintel over the foot of the stair whose
        # underside is the passage's concrete ceiling.
        self.carve(188.1,983,192.0,990.6,CL,YARD+34)
        for a,c in ((188.1,188.3),(191.8,192.0)):
            B(a,983,c,990.4,CL,YARD+30,BRICK)
        B(188.1,983,192.0,990.4,YARD+30,YARD+34,BRICK)
        lintel = solid(188.1,990.4,192.0,990.6,CL,YARD+34,BRICK,False)
        lintel.textures['-z'] = CONCRETE
        self.brushes.append(lintel)
        # A sprint off the landing at YARD still met that ceiling at the shaft's mouth. At 520 ups a player's head is
        # near YARD+62 where the mouth begins and clears YARD+30 only after v 986, so the first 3.5 units rise to
        # YARD+72, the mouth in the red facade with them; the brick ceiling steps down beyond.
        self.carve(188.1,983,192.0,986.5,YARD+30,YARD+76)
        for a,c in ((188.1,188.3),(191.8,192.0)):
            side = solid(a,983,c,986.5,YARD+30,YARD+72,BRICK,False)
            side.textures['+y'] = RED
            self.brushes.append(side)
        soffit = solid(188.1,983,192.0,986.5,YARD+72,YARD+76,BRICK,False)
        soffit.textures['+y'] = RED
        self.brushes.append(soffit)
        step = xy(0,986.5)[1]
        for b in self.brushes:
            if (hasattr(b,'mins') and abs(b.maxs[1]-step) < .01 and b.mins[0] >= xy(188.09,0)[0]
                    and b.maxs[0] <= xy(192.01,0)[0] and b.mins[2] < YARD+76 and b.maxs[2] > YARD+30):
                b.textures['+y'] = BRICK
        # The passage's end wall stood 32 above the stairwell floor under the Railworks stair. It stops at the floor
        # now, and a beam under the slab carries the stairwell's back wall flush down to the floor.
        self.drop(lambda u0,v0,u1,v1,z0,z1,n: n(u0,188.3) and n(u1,195.8) and n(v0,995.5) and n(v1,996)
                  and n(z0,136) and n(z1,172))
        self.drop(lambda u0,v0,u1,v1,z0,z1,n: n(u0,195.8) and n(u1,196.3) and n(v0,995.5) and n(v1,997.4)
                  and n(z1,172))
        # Its end closes the stairwell's west side for the last half unit.
        end = solid(188.3,995.5,192.3,996,136,172,BRICK,False)
        end.textures['+x'] = RED
        self.brushes.append(end)
        for a,c,z0 in ((192.3,195.8,136),(195.8,196.3,-72)):
            floor = solid(a,995.5,c,996,z0,140,BRICK,False)
            floor.textures['+z'] = CONCRETE
            self.brushes.append(floor)
        # Their faces on the stairwell are its red brick, like the wall above.
        post = solid(195.8,996,196.3,997.4,-72,172,BRICK,False)
        post.textures['+y'] = RED
        self.brushes.append(post)
        beam = solid(188.3,996,195.8,997.4,136,164,BRICK,False)
        beam.textures['-z'] = CONCRETE
        beam.textures['+y'] = RED
        self.brushes.append(beam)
        for b in self.brushes:
            if hasattr(b,'mins') and abs(b.mins[2]-164) < .1 and abs(b.maxs[2]-172) < .1 \
                    and abs(b.maxs[1]-xy(0,996)[1]) < .5 and abs(b.mins[0]-xy(188.3,0)[0]) < .5:
                b.textures['+y'] = RED
        # Stair up into the Railworks cage: fifteen risers, the last the floor.
        for i in range(1,15):
            B(188.3,979.2+.8*(14-i),191.8,979.2+.8*(15-i),LOW,LOW+round(196*i/15),CONCRETE)
        # Three steps down from the drop passage into the long passage.
        for i,z in ((1,-29),(2,-43)):
            B(188.3,1035.6-.8*i,E,1035.6-.8*(i-1),LOW,z,CONCRETE)
        # Dogleg into the FTL hall: six up to the landing, five more and the floor.
        for i in range(1,7):
            B(184,1039.6+.65*(i-1),188.1,1039.6+.65*i,FL,FL+round(13.5*i),CONCRETE)
        B(184,1043.5,192.3,1046.8,FL,65,CONCRETE)
        for j in range(1,6):
            B(188.5,1043.5-.65*j,192.3,1043.5-.65*(j-1),FL,65+round(13.5*j),CONCRETE)
        # Railings round both stairwells. Between the flights the brick ends at the hall floor, and an iron railing
        # stands on it.
        def rail(a,b,c,d,z,posts):
            # Continuous outer faces on both sides, including the corner posts.
            # Recess the uprights so a player pushing into the rail slides past.
            for h in (z+20,z+40):
                B(a,b,c,d,h-3,h,IRON)
            for u,v in posts:
                B(u+.05,v+.05,u+.20,v+.20,z,z+37,IRON)
        rail(187.95,979.2,188.2,983,YARD,[(187.95,979.2),(187.95,981.05),(187.95,982.75)])
        rail(183.6,1039.15,188.425,1039.4,146,[(183.6,1039.15),(185.9,1039.15),(188.175,1039.15)])
        rail(183.6,1039.4,183.85,1046.8,146,[(183.6,1042),(183.6,1044.3),(183.6,1046.55)])
        rail(188.175,1039.4,188.425,1043.5,146,[(188.175,1041.4),(188.175,1043.25)])
        # Pilasters on both walls, the ceiling steps over the first and last
        # pairs and concrete beams spanning the high ceiling between them
        # (image 22).
        for s in (996,1004.6,1018.2,1029,1032):
            top = CL if s in (996,1032) else HIGH
            B(188.3,s-.5,188.8,s+.5,LOW,top,BRICK)
            B(E-.5,s-.5,E,s+.5,LOW,top,BRICK)
            if top == HIGH:
                B(188.8,s-.5,E-.5,s+.5,HIGH-24,HIGH,CONCRETE)
        # The store rooms behind mesh, each with a little freight.
        for a,b,c,d in alcoves:
            self.store(a,b,c,d,LOW,None,'c',160)
            self.crate(a+.15,b+.3,LOW,1.9)
            self.crate(a+.2,d-2.1,LOW,1.6)
            if b == 1020.8:
                self.crate(a+.2,b+.35,LOW+57,1.4,tarp=True)
            else:
                self.barrel(186.6,(b+d)/2-.8,LOW)
                self.barrel(186.7,(b+d)/2+.7,LOW,'props/barrel_m02')
        # The supply room: a health and an ammunition cabinet side by side in the middle of its back wall, wired as on
        # Oasis (proved in tools/cabtest.py), under an enamel sign. The cabinets are 38 wide.
        for kind,v in (('health',1010.66),('supply',1011.94)):
            name = f'underpass_{kind}'
            trig = [solid(184.5,v-.63,186.4,v+.63,LOW+2,LOW+84,'common/trigger')]
            if kind == 'health':
                self.entities.append(Entity('trigger_heal',dict(target=name,healtotal='400'),trig))
            else:
                self.entities.append(Entity('trigger_ammo',dict(target=name,ammototal='20',ammorate='1'),trig))
            self.entities.append(Entity('misc_cabinet_'+kind,dict(targetname=name,angle='0',
                                        origin=origin(*xy(185,v),LOW))))
        # Their sign on the command map, as the stock maps have it: 35 is both teams and the cabinets' filter.
        self.entities += [
            Entity('misc_commandmap_marker',dict(targetname='underpass_mark',origin=origin(*xy(185.5,1011.3),LOW+56))),
            Entity('trigger_objective_info',dict(target='underpass_mark',track='the Health and Ammo Cabinets',
                   shortname='Health and Ammo Cabinets',spawnflags='35',customimage='gfx/limbo/cm_healthammo'),
                   [solid(184.5,1009.5,187.5,1013.1,LOW+2,LOW+98,'common/trigger')])]
        self.panel(184.3,1009.6,184.42,1013,LOW+96,LOW+147,'+x','ty_switch/supplies',(512,256))
        self.fixture(186.3,1011.3,CL,200)
        # Kept to the walls, so the room stays open for fighting: two pipes along the ceiling on hangers, fed by
        # risers in the back corners; a conduit bundle above the sign between two junction boxes; a breaker panel
        # behind a mesh guard on the north wall, a meter panel with its conduit on the south wall.
        for u,r0,r1 in ((184.75,1007.3,None),(185.35,None,1015.3)):
            x = xy(u,0)[0]
            ring = [(x+5*cos(k*tau/10),112+5*sin(k*tau/10)) for k in range(10)]
            self.brushes.append(extrude(ring,'y',xy(0,1015.6)[1],xy(0,1007)[1],'swf/spipe_04',detail=True))
            self.pipe(u,r0 or r1,LOW,112,5)
        for v in (1008.4,1011.3,1014.2):
            B(184.5,v,185.6,v+.1,104,106,IRON)
            B(185.0,v,185.1,v+.1,106,CL,IRON)
        self.conduits('v',184.6,1008.1,1014.5,96,3,.17)
        for v0 in (1007.6,1014.5):
            B(184.3,v0,184.9,v0+.5,86,106,IRON)
        for v in (1009.2,1013.4):
            B(184.3,v,184.85,v+.1,91,101,IRON)
        self.panel(185.0,1007,186.6,1007.12,LOW+30,LOW+90,'-y','ty_switch/breaker',(256,256))
        # Its front face alone: the back one lay in the panel's plane.
        guard = solid(184.9,1007.12,186.7,1007.36,LOW+26,LOW+94,'common/nodraw')
        guard.textures['-y'] = 'alpha/mesh_c02'
        self.brushes.append(guard)
        B(185.75,1007,185.85,1007.1,LOW+94,CL,IRON)
        self.panel(185.0,1015.48,186.6,1015.6,LOW+30,LOW+80,'+y','ty_switch/meter',(128,128))
        B(185.75,1015.5,185.85,1015.6,LOW+80,CL,IRON)
        # Recesses: generators, switchgear and drums.
        (_,a0,_,a1),(_,b0,_,b1),(_,c0,_,c1),(_,d0,_,d1) = recesses
        self.genset(E,a0+.3,197.2,a1-.3,LOW)
        for v,h in ((b0+.3,85),(b0+2.2,62)):
            self.panel(196.75,v,197.3,v+1.6,LOW+24,LOW+h,'-x','props/controlpanel_c02',(128,64))
            B(196.95,v+.7,197.15,v+.9,LOW+h,LOW+100,IRON)
        for v,skin in ((c0+.8,'props/barrel_m01'),(c0+2.2,'props/barrel_m02'),(c0+3.6,'props/barrel_m01')):
            self.barrel(196.55,v,LOW,skin)
        self.genset(E,d0+.3,197.2,d0+4.1,LOW)
        self.panel(196.75,d1-1.9,197.3,d1-.3,LOW+20,LOW+80,'-x','props/controlpanel_c02',(128,64))
        # Two big pipes on brackets along the east wall, above the recesses,
        # from the north wall to a valve housing at the south end.
        x = xy(E,0)[0]-31
        for z in (70,100):
            ring = [(x+13*cos(k*tau/10),z+13*sin(k*tau/10)) for k in range(10)]
            self.brushes.append(extrude(ring,'y',xy(0,1032.9)[1],xy(0,990.4)[1],'swf/spipe_04',detail=True))
        B(194.25,1032.9,E,1033.9,54,116,IRON)
        for v in (993,1000,1008,1013.5,1022,1026,1031):
            B(E-.25,v,E,v+.15,50,116,IRON)
            for z in (54,84):
                B(194.3,v,E-.25,v+.15,z,z+3,IRON)
        # Conduits: two bundles along the ceiling of the long passage, hung
        # from the high ceiling, to a cable trough at its south end, and one
        # bundle on along the drop passage (image 22).
        for at in (190.3,193.8):
            if at > 192:
                self.conduits('v',at,990.4,1034.6,121,4)
            else:
                # Over the doorway there is no wall to run into: they turn into the west one. The two runs meet on the
                # diagonal; one end laid over the other would share its faces.
                for k in range(4):
                    d = (k-1.5)*.3
                    X,Y = xy(at+d,0)[0],xy(0,991.6-d)[1]
                    turn = [(3*cos(i*tau/6),121+3*sin(i*tau/6)) for i in range(6)]
                    corner = [(X+h,Y+h,z) for h,z in turn]
                    self.brushes.append(loft([(X+h,xy(0,1034.6)[1],z) for h,z in turn],corner,IRON,detail=True))
                    self.brushes.append(loft([(xy(188.3,0)[0],Y+h,z) for h,z in turn],corner,IRON,detail=True))
            for v in (992,999,1010,1014.5,1023,1026.5,1033.5):
                B(at-.6,v,at+.6,v+.1,113,118,IRON)
                if 996 < v < 1032:
                    B(at-.05,v,at+.05,v+.1,118,HIGH,IRON)
        B(189.8,1034.6,194.4,1037.2,110,CL,IRON)
        self.conduits('u',1036.75,194.4,221,121,3,.25)
        B(220.2,1036.2,221,1037.3,112,CL,IRON)               # what they run into
        for u in (199,204,209,214,219):
            B(u,1036.3,u+.1,1037.2,115,CL,IRON)
        # Hoses on the floor (images 19-22).
        self.hose([(195.5,999.6),(194.3,1000.9),(192.6,1002.1),(191.3,1004.4),
                   (191.7,1007.4),(193.4,1009.7),(194.5,1012.9)],LOW)
        self.hose([(189.0,1018.5),(190.3,1019.9),(192.8,1020.9),(193.6,1023.4),
                   (192.3,1025.9),(190.1,1027.2),(189.5,1030.4)],LOW)
        # Pipes along the drop passage, above head height.
        for y,z,r in ((xy(0,1035.6)[1]-11,CL-22,9),):
            ring = [(y+r*cos(k*tau/8),z+r*sin(k*tau/8)) for k in range(8)]
            self.brushes.append(extrude(ring,'x',xy(E,0)[0],xy(221.5,0)[0],IRON,detail=True))
            # And up through the ceiling at its open end.
            X = xy(221.5,0)[0]
            up = lambda z: [(X+(r+1)*cos(k*tau/8),y+(r+1)*sin(k*tau/8),z) for k in range(8)]
            self.brushes.append(loft(up(z-r-2),up(CL),IRON,detail=True))
        for v,top in ((993,CL),(1000.5,HIGH),(1011,HIGH),(1023.5,HIGH),(1033.8,CL)):
            self.fixture(192.05,v,top,240)
        for u in (187,197,207,216):
            self.fixture(u,1037.6,CL,230)

    def rework(self):
        """Fixes to inherited and earlier geometry."""
        plan = lambda b: (320+b.mins[0]/30,1020-b.maxs[1]/30,320+b.maxs[0]/30,1020-b.mins[1]/30)
        near = lambda p,q: all(abs(x-y) < .02 for x,y in zip(p,q))
        keep = []
        for b in self.brushes:
            if hasattr(b,'planes') and len(b.planes) == 5:
                # The switch yard's brick triangle into the canal yard (image 10).
                u,v = 320+b.inside[0]/30,1020-b.inside[1]/30
                if abs(u-260) < .05 and abs(v-1086) < .05:
                    continue
            if hasattr(b,'mins'):
                p = plan(b)
                # One south wall, flush with the MG annex (image 12).
                if near(p,(119,1054,171,1061)):
                    b.maxs = (xy(180,0)[0],*b.maxs[1:])
                    b.mins = (b.mins[0],xy(0,1062)[1],b.mins[2])
                # The switch yard's pier cap buried in the west hut, level with its top.
                if near(p,(273.5,1098.5,279.5,1107.5)) and b.maxs[2] == 406:
                    continue
                # Its grass overlapped the cage wall.
                if near(p,(85,970,183,983)):
                    b.maxs = (xy(182,0)[0],*b.maxs[1:])
                # The stairwell corridor's sides below the floor are brick.
                if b.maxs[2] <= 178 and b.mins[2] == BASE:
                    if near((p[2],),(192.3,)) and p[1] < 996 and p[3] > 983:
                        b.textures['+x'] = RED
                    if near((p[0],),(198,)) and p[1] < 996 and p[3] > 983:
                        b.textures['-x'] = RED
                    if near((p[1],),(996,)) and p[0] < 198 and p[2] > 192.3:
                        b.textures['+y'] = RED
                # Ballast off the tracks becomes the yard's ground, and so does the track bed itself, its whole
                # length.
                if any(near(p,q) for q in ((236,982,255.5,1009),(230,1028.6,295,1032),
                                           (376,1028.6,406,1032))):
                    b.textures = {k:(TURF if t == BALLAST else t) for k,t in b.textures.items()}
            keep.append(b)
        self.brushes = keep
        # One ground everywhere off the paved paths: the terrain's patchy grass over dirt. Flat ground takes the same
        # two textures baked into one image, and the terrain's dirt paths go.
        grass = lambda t: 'ty_switch/turf' if t == TURF else t
        for b in self.brushes+[b for e in self.entities for b in e.brushes]:
            if hasattr(b,'mins'):
                b.textures = {k:grass(t) for k,t in b.textures.items()}
            elif hasattr(b,'planes'):
                b.planes = [(a,c,d,grass(t)) for a,c,d,t in b.planes]
        cols = len(range(228,409,4))
        body = bytearray(self.index[18:])
        for k,val in enumerate(body):
            if val == int(4.5*256/5):
                u,v = 228+4*(k%cols),924+4*(k//cols)
                body[k] = int((0 if (u*29+v*13)%17 < 5 else 2)*256/5+256/10)
        self.index = self.index[:18]+bytes(body)

    @staticmethod
    def top_of(b):
        from claude_map.checks import _brush_bounds
        return _brush_bounds(b)[1][2]

    def track_solid(self):
        """What the drawn rails and sleepers stop: the same shapes undrawn, as
        entities the map script can switch off, so the tracks then walk like
        the flat bed under them. In stretches, so a trace meets few brushes."""
        # The turnouts, the switch points and the painted sleepers belong to the
        # tracks too: every low steel or yellow piece lying on them.
        for b in self.brushes:
            points = [b.mins,b.maxs] if hasattr(b,'mins') else [q for p in b.planes for q in p[:3]] if hasattr(b,'planes') else None
            if not points:
                continue
            low,high = min(q[2] for q in points),max(q[2] for q in points)
            u,v = 320+b.inside[0]/30 if not hasattr(b,'mins') else 320+(b.mins[0]+b.maxs[0])/60, \
                  1020-b.inside[1]/30 if not hasattr(b,'mins') else 1020-(b.mins[1]+b.maxs[1])/60
            t = b.textures.get('+z') if hasattr(b,'mins') else b.planes[0][3]
            new = {STEEL: TRACK_STEEL, GOLD: TRACK_GOLD}.get(t)
            if not new or not 140 < u < 396 or not 1013.7 < v < 1029:
                continue
            if hasattr(b,'mins'):
                if 181 <= low and high <= 189:
                    b.textures = {k: new if q == t else q for k,q in b.textures.items()}
            elif 180.9 <= low and self.top_of(b) <= 189.1:
                b.planes = [(p,q,r,new if m == t else m) for p,q,r,m in b.planes]
        runs = {}
        for b in self.brushes:
            box = hasattr(b,'mins')
            t = b.textures.get('+z') if box else b.planes[0][3] if hasattr(b,'planes') else None
            if t not in (TRACK_STEEL,TRACK_WOOD,TRACK_GOLD):
                continue
            t += '_solid'
            if box:
                x = (b.mins[0]+b.maxs[0])/2
                if b.maxs[0]-b.mins[0] > 1200:
                    # A long rail counts in every stretch it crosses.
                    edges = list(range(int(b.mins[0]//1200)*1200,int(b.maxs[0])+1200,1200))
                    for e in edges:
                        lo,hi = max(e,b.mins[0]),min(e+1200,b.maxs[0])
                        if lo < hi:
                            runs.setdefault((e//1200,0),[]).append(replace(b,mins=(lo,*b.mins[1:]),maxs=(hi,*b.maxs[1:]),
                                                                   textures=dict.fromkeys(FACE_NAMES,t)))
                    continue
                y,part = (b.mins[1]+b.maxs[1])/2,replace(b,textures=dict.fromkeys(FACE_NAMES,t))
            else:
                x,y = b.inside[:2]
                part = Brush([(p,q,r,t) for p,q,r,_ in b.planes],b.inside,detail=b.detail)
            row = 0 if y > -500 else int(y//1200)
            runs.setdefault((int(x//1200),row),[]).append(part)
        assert runs
        for parts in runs.values():
            self.entities.append(Entity('func_static',dict(targetname='track_solid'),parts))

    grass = ()

    def swell(self, u, v):
        """How far the grass rises at a place: nothing by the rails and where the Axis start."""
        if u < 134:
            from layouts import trainyard_runaway as run
            if not hasattr(self, 'rail_points'):
                main = [run.rail(s)[:2] for s in range(3000, 9000, 50)]
                turn, R0 = .2602, 130
                side = [(127-R0*sin(a), 1016+R0-R0*cos(a)) for a in np.arange(0, turn, .01)]
                side += [(127-2*R0*sin(turn)+R0*sin(b), 1016+2*R0*(1-cos(turn))-R0+R0*cos(b)) for b in np.arange(turn, -.12, -.01)]
                self.rail_points = np.array([(320+x/30, 1020-y/30, 9.2) for x, y in main]+[(*q, 3.6) for q in side])
            q = self.rail_points
            away = float((np.hypot(q[:, 0]-u, q[:, 1]-v)-q[:, 2]).min())
        else:
            away = abs(v-1021)-9.7
        start = max(127.4-u, u-143.4, 1035.4-v, v-1045.9)       # West Freight
        ease = min(max(away/4, 0), 1)*min(max(start/4, 0), 1)
        # Level where the bend's own mesh meets the straight one, or a step is left.
        ease *= min(max((133-u)/4, 0), 1) if u < 134 else 1
        # Level before the door of the passage, where a swell stood in the way.
        ease *= min(max((hypot(u-206.5, v-1006.5)-6)/5, 0), 1)
        # And beside the bend, where one rose straight out of the gravel.
        ease *= min(max((hypot(u-87, v-1050)-5)/8, 0), 1)
        wave = 7*sin(u*.41+v*.23)+5*sin(u*.19-v*.47+1.3)+3*sin(u*.83+v*.71)
        return round(max(wave+5, 0)*ease*.9)

    def uneven(self):
        """No grass is flat: every level piece of turf becomes a mesh of low swells and dips. It only
        rises, so nothing that stands on it floats, and lies level at its edges, by the tracks and at the starts."""
        levels, keep = {}, []
        for b in self.brushes:
            if hasattr(b, 'mins') and b.textures.get('+z') == 'ty_switch/turf' and b.maxs[2]-b.mins[2] > 60:
                levels.setdefault(b.maxs[2], []).append(b)
            else:
                keep.append(b)
        self.brushes, made = keep, []
        for top, boxes in levels.items():
            lines = []
            for k in (0, 1):
                cuts = sorted({round(c) for b in boxes for c in (b.mins[k], b.maxs[k])})
                line = []
                for a, c in zip(cuts, cuts[1:]):
                    n = max(1, round((c-a)/125))
                    line += [round(a+(c-a)*i/n) for i in range(n)]
                lines.append(line+cuts[-1:])
            xs, ys = lines
            on = {(i, j) for i in range(len(xs)-1) for j in range(len(ys)-1)
                  if any(b.mins[0] <= (xs[i]+xs[i+1])/2 <= b.maxs[0] and b.mins[1] <= (ys[j]+ys[j+1])/2 <= b.maxs[1] for b in boxes)}
            def node(i, j):
                if not {(i, j), (i-1, j), (i, j-1), (i-1, j-1)} <= on:
                    return top
                u, v = 320+xs[i]/30, 1020-ys[j]/30
                return top+self.swell(u, v)
            for i, j in sorted(on):
                (x0, x1), (y0, y1) = xs[i:i+2], ys[j:j+2]
                q = [(x0, y0, node(i, j)), (x1, y0, node(i+1, j)), (x1, y1, node(i+1, j+1)), (x0, y1, node(i, j+1))]
                low = min(b.mins[2] for b in boxes)
                if len({p[2] for p in q}) == 1:
                    made.append(terrain._column(tuple(q[:3]), low, None, 'ty_switch/turf'))
                    made.append(terrain._column((q[0], q[2], q[3]), low, None, 'ty_switch/turf'))
                    continue
                way = abs(q[0][2]-q[2][2]) <= abs(q[1][2]-q[3][2])
                for tri in ((0, 1, 2), (0, 2, 3)) if way else ((0, 1, 3), (1, 2, 3)):
                    made.append(terrain._column(tuple(q[k] for k in tri), low, None, 'ty_switch/turf'))
        # The bend's sectors, cut in curved_bed.
        for ring in self.grass:
            q = [(*xy(u, v), ROAD+(0 if edge else self.swell(u, v))) for u, v, edge in ring]
            way = len(q) == 4 and abs(q[0][2]-q[2][2]) > abs(q[1][2]-q[3][2])
            for tri in ((0, 1, 2),) if len(q) == 3 else ((0, 1, 3), (1, 2, 3)) if way else ((0, 1, 2), (0, 2, 3)):
                made.append(terrain._column(tuple(q[k] for k in tri), ROAD-8, None, 'ty_switch/turf'))
        print('uneven grass:', len(made), 'triangles on', len(levels), 'levels')
        self.entities.append(Entity('func_group', dict(_shadeangle='70'), made))

    def cut_clips(self, cut):
        """The older clips that stood up to the sky over the roofs, cut down to what a boost needs, or gone where nobody gets
. `cut` has each one's box, rounded, and its new top."""
        cut, used, rest = {tuple(map(float,k.split(','))): v for k,v in cut.items()}, set(), []
        for b in self.brushes:
            faces = [f for f in b.lines() if f.startswith('(')] if isinstance(b,(Box,Brush)) else []
            if faces and all(' common/clip ' in f for f in faces):
                e = box_of(b)
                key = next((k for k in cut if max(abs(v-w) for v,w in zip(k,e)) < 1.1),None) if e else None
                if key:
                    used.add(key)
                    if cut[key] is None: continue
                    b = replace(b,maxs=(*b.maxs[:2],cut[key])) if isinstance(b,Box) else lowered(b,cut[key])
            rest.append(b)
        self.brushes = rest
        if len(used) < len(cut): print(f'cut_clips: {len(cut)-len(used)} of {len(cut)} clips not found, first {sorted(set(cut)-used)[:3]}')

    def roof_clips(self):
        """Slopes on the ledges and low lips on the roofs, for players only, where a jump or a boost
        led out of the map or past a stage. They come from
        tools/roofclips.py, which looks for every such way in a build."""
        path = Path(__file__).with_name(self.stage.name+'_roofclips.json')
        found = json.loads(path.read_text()) if path.exists() else dict(pieces=[],cut={})
        self.cut_clips(found['cut'])
        for q in found['pieces']:
            if handclips.cleared(q,[xy(u,v) for u,v,_ in self.trees]): continue
            self.brushes.append(Brush([(*map(tuple,f),'common/clip') for f in q['faces']],
                                      tuple(q['inside']),detail=True))
        for q in self.arch_clips:
            self.box(*q)
        for c,z,Z in handclips.turned():
            self.brushes.append(column(c,z,Z,'common/clip','common/clip','common/clip'))
        for x,y,z,X,Y,Z in [*OVER_GATES,*handclips.CLIPS,*found.get('boxes',())]:
            self.brushes.append(Box((x,y,z),(X,Y,Z),{f:'common/clip' for f in FACE_NAMES},detail=True))

    def lift_clips(self):
        """The high player clips become entities. A free spectator bumps into the world's clips and not into an
        entity's, so they fly over and through every roof while players stay off it.
        One entity for each square of 2560 units, so a client only has the near ones."""
        cells, rest = {}, []
        for b in self.brushes:
            faces = [f for f in b.lines() if f.startswith('(')] if isinstance(b,(Box,Brush)) else []
            points = [tuple(map(float,q)) for f in faces for q in re.findall(r'\( (\S+) (\S+) (\S+) \)',f)]
            clip = faces and all(' common/clip ' in f for f in faces)
            if clip and (e := box_of(b)) and handclips.old(e):
                continue
            if clip and max(q[2] for q in points) > 330:
                x,y = np.mean(points,0)[:2]
                cells.setdefault((int(x//2560),int(y//2560)),[]).append(b)
            else:
                rest.append(b)
        self.brushes = rest
        self.entities += [Entity('func_static',{},bs) for _,bs in sorted(cells.items())]

    def build(self):
        stage = self.stage
        ground, self.index = mesh(stage.name)
        self.entities.append(ground)
        self.arch_clips = []
        self.shell()
        self.rails()
        self.rooms()
        self.details()
        self.banks()
        self.game()
        self.cap_clips()
        # Last, once the parts it moves are final.
        from layouts import trainyard_runaway as runaway
        from layouts import trainyard_stage3 as last
        runaway.scenery(self)
        last.build(self)
        runaway.Event(self).build()
        self.track_solid()
        self.uneven()
        self.roof_clips()
        self.lift_clips()
        keys = dict(message=stage.title, ambient='16', _mingridlight='28', gridsize='128 128 128', **commandmap.mapcoords(stage))
        number_spawns(self.entities)
        return [Entity('worldspawn', keys, self.brushes), *self.entities]


# Low walls beside a shut gate that a boosted player got over, into the next stage: x, y, z twice.
def planes_of(b):
    """Each face of a brush: outward normal, distance, its line in the map file."""
    out = []
    for f in b.lines():
        if not f.startswith('('): continue
        p = np.array([list(map(float,q)) for q in re.findall(r'\( (\S+) (\S+) (\S+) \)',f)[:3]])
        n = np.cross(p[2]-p[0],p[1]-p[0]); n = n/np.linalg.norm(n)
        out.append((n,float(n@p[0])))
    return out


def box_of(b):
    if isinstance(b,Box): return (*b.mins,*b.maxs)
    P = planes_of(b); N = np.array([n for n,_ in P]); D = np.array([d for _,d in P]); c = []
    for i in range(len(P)):
        for j in range(i):
            for k in range(j):
                m = N[[i,j,k]]
                if abs(np.linalg.det(m)) > 1e-4:
                    x = np.linalg.solve(m,D[[i,j,k]])
                    if (N@x <= D+.1).all(): c.append(x)
    return (*np.min(c,0),*np.max(c,0)) if len(c) > 3 else None


def lowered(b, top):
    """A brush cut off at `top`: another plane, and its inside point below it."""
    lo = box_of(b)[2]; x,y,z = b.inside
    q = ((x,y,top),(x+64,y,top),(x,y+64,top))
    return replace(b,planes=[*b.planes,(*q,'common/clip')],inside=(x,y,min(z,(lo+top)/2)))


OVER_GATES = ((-1935,-390,348,-1868,-360,500), (-2220,1170,344,-2190,1230,500))

# What `setspawnpt` calls 1, 2, 3... The engine counts both teams' starts in one row, in the map's order. So each
# number here is what the player types, what `listspawnpt` and the menu show, and what the fireteam list shows. First
# those somebody would choose over 0: the Axis' middle and back start as 1 and 2, the Allies' own start and the
# command post as 3 and 4. Gas Works, which 0 gives, comes last. The Allies' starts of the three stages share one
# marker: only one of them is open at a time, and most maps stay within five numbers.
STARTS = ('axis_west', 'axis_south', 'allies_south', 'allies_post', 'axis_base')
# The middle of the Allies' own start in each stage. Their one marker, and with it the flag on the map, goes from one
# to the next: it stood at the last one all round.
ALLIED_STARTS = ((-606, -3450, 120), (-1509, -37, 227), (-7088, -2517, -35))
# And what it is called there: the place's name as players see it on the map.
ALLIED_NAMES = ('South Basin', 'Rail Bridge', 'Crash Site')


def number_spawns(entities):
    """Put the starts in the order of STARTS. Their places have their numbers from logic.start_block."""
    marks = [e for e in entities if e.classname == 'team_WOLF_objective']
    at = [i for i, e in enumerate(entities) if e.classname == 'team_WOLF_objective']
    assert sorted(e.keys['targetname'] for e in marks) == sorted(STARTS)
    for i, mark in zip(at, sorted(marks, key=lambda e: STARTS.index(e.keys['targetname']))):
        entities[i] = mark


# The options stand together in game_manager's spawn event, one line each, to be commented in or out as in etl_base.
OPTIONS = [
    'globalaccum 1 set 0',
    f'globalaccum {logic.FORCED} set 0',
    '',
    '//====OPTIONAL SETTINGS===============================================',
    '// Put // before a line to switch it off, take it away to switch it on.',
    '//',
    'globalaccum 1 set 1\t\t\t// Last stage. Default on. Off: the round ends when the carriage is destroyed, with no runaway train',
    f'// globalaccum {logic.FORCED} set 1\t\t\t// Every stage has to be completed, in order. Default off: all objectives are open from the start, and the last one ends the round',
    '// setstate track_solid invisible\t// Flat tracks: rails and sleepers no longer stop or lift players. Default off',
    '//',
    '// Machine guns. 0 = broken decoration (default), 1 = broken, an engineer of either team can repair it, 2 = works from the start',
    *(f'globalaccum {n} set 0\t\t\t// {where}' for n, where in logic.GUNS.values()),
    '//',
    '// Further down, each marked OPTIONAL SETTING:',
    '//   beacon           how much of an engineer\'s charge the radio beacon takes. Default 1.5 bars',
    '//   generator_hull   damage to destroy the Side Gate\'s generator. Default 1000',
    '//   east_hull        damage to destroy the East Gate\'s generator. Default 1000',
    '//',
    '//====================================================================',
    '',
]


def hull_health(what, whose):
    """What a generator stands, for a server to change. The same number is in the map's
    entities; `count` is what the engine gives it back when it is repaired."""
    return ['', '//====OPTIONAL SETTING================================================',
            f'// Damage it takes to destroy {what}. Default 1000, about five grenades',
            '// Put the same number in both lines: health is what it starts with, count what it has after a repair',
            f'// One satchel or dynamite of the {whose} still destroys it at once',
            '//', 'set', '{', '\thealth 1000', '\tcount 1000', '}',
            '//====================================================================', '']


def transition(start):
    # The Axis have all three starts from the beginning. This has to run before a restart puts everyone down, 300 ms
    # in: later, who picked Freight or Warehouse in warmup began at Gas Works all the same.
    start += ['alertentity axis_next']
    start += OPTIONS
    start += ['// The Axis have Warehouse only with the last stage', 'globalaccum 1 trigger_if_equal 1 beacon_zone start']
    # What the switch's end changes. Every objective is on from the first minute: the gates keep the order. Who flies
    # to the carriage in practice and destroys it first passes the switch's stage with it. No waits in here: the event
    # that calls it goes on at once.
    passed = ['accum 0 set 1',*logic._status(1,1,2),'trigger works_entry open','trigger wash_entry open',
              'setstate switch_zone invisible','setstate car_zone default','setstate car_hint default','setstate car_mark invisible',*logic._main_objective(3)]
    # Each team loses a start with its stage.
    passed += ['alertentity axis_points','setstate axis_base invisible','alertentity allies_points','alertentity allies_next','trigger allies_south second']
    passed += ['setautospawn "Freight" 0', f'setautospawn "{ALLIED_NAMES[1]}" 1', logic.KEEP_POST]
    advance = ['accum 0 abort_if_not_equal 0','trigger game_manager passed',
                'wm_announce "Switch destroyed! Flank gates open. Plant inside the carriage!"',
                *logic.voices('allies_hq_objective_destroyed', 'axis_hq_objective_destroyed'),
                # Hidden is not enough: the command map keeps the dynamite icon until the trigger it belongs to is
                # gone.
                'wait 200','delete','{','\ttargetname switch_zone','}']
    # The runaway train plays, then `landed` opens the last stage. The clock is one for the whole map, 12 minutes, and
    # no stage changes it.
    finish = ['accum 0 abort_if_equal 2','accum 0 trigger_if_equal 0 game_manager skipped','accum 0 abort_if_not_equal 1','accum 0 set 2',*logic._status(3,1,2),
              'globalaccum 1 trigger_if_equal 0 last_stage skip',
              'globalaccum 1 trigger_if_equal 1 last_stage start',
              'setstate car_zone invisible','setstate car_hint invisible','wait 200','delete','{','\ttargetname car_zone','}']
    landed = ['trigger last_stage open']
    return [('spawn',start),('trigger passed',passed),('trigger skipped',[f'globalaccum {logic.FORCED} abort_if_equal 1','trigger game_manager passed']),('trigger destroyed',advance),('trigger cleared',finish),('trigger landed',landed)]


def switch_script():
    """The switch round, its events handed to transition() for the carriage."""
    start = ['// Game rules', 'wm_axis_respawntime 30', 'wm_allied_respawntime 20', 'wm_number_of_objectives 4',
             'wm_set_round_timelimit 12', '',
             '// Objectives',
             '// 1: Track Switch',
             '// 2: East Gate',
             '// 3: Blocker Carriage',
             '// 4: Generator (Side Gate)',
             '// 5: Radio Beacon (added by last_stage)',
             *(line for n in range(1, 5) for line in logic._status(n, 0, 0)), '',
             '// Current main objective for each team (0=Axis, 1=Allies)', *logic._main_objective(1), '',
             '// Stopwatch mode defending team (0=Axis, 1=Allies)', 'wm_set_defending_team 0', '',
             '// Winner on expiration of round timer (0=Axis, 1=Allies)', 'wm_setwinner 0', '',
             '// Stage: 0 Track Switch, 1 Blocker Carriage, 2 Radio Beacon', 'accum 0 set 0', '',
             '// Before the players are put down, which is 300 ms after a restart', 'wait 200', '// Spawns', 'setautospawn "Gas Works" 0', f'setautospawn "{ALLIED_NAMES[0]}" 1']
    manager = transition(start)
    return '\n\n'.join([logic._block('game_manager', manager),
                       logic._block('switchbox', [('spawn', ['wait 200', 'constructible_class 3']),
                                                 ('death', ['trigger game_manager destroyed'])]),
                       logic._block('east_build', [('spawn', [])]),
                       # The gate rises when the control is built and sinks when it is destroyed. A round begins with it down.
                       logic._block('east_gate', [
                           ('spawn', ['wait 200', 'setposition east_gate_down']),
                           ('trigger up', [f'playsound {logic.GATE_SOUND}', 'gotomarker east_gate_up 80 wait']),
                           ('trigger down', [f'playsound {logic.GATE_SOUND}', 'gotomarker east_gate_down 80 wait'])]),
                       logic._block('east_wreck', [('spawn', [])]),
                       logic._block('east_control', [
                           ('spawn', ['wait 200', 'constructible_class 2']),
                           ('buildstart final', ['setstate east_wreck invisible']),
                           ('decayed final', ['setstate east_wreck default']),
                           ('built final', [*logic._status(2, 1, 2), 'setstate east_wreck invisible', 'trigger east_gate up',
                                            'trigger east_hull up', 'wm_announce "East gate built!"',
                                            *logic.voices('allies_hq_const_completed', 'axis_hq_const_completed')]),
                           ('death', ['trigger east_control blown']),
                           ('trigger blown', [*logic._status(2, 0, 0), 'setstate east_wreck default', 'trigger east_gate down',
                                              'trigger east_hull down', 'wm_announce "East gate destroyed!"',
                                              *logic.voices('allies_hq_const_destroyed', 'axis_hq_const_destroyed')])]),
                       # 1000 points of Axis explosives on the cabinet destroy
                       # the gate, as the Side Gate's generator (gentest.py).
                       logic._block('east_hull', [
                           ('spawn', ['accum 0 set 0', *hull_health('the East Gate\'s generator', 'Axis'), 'wait 200', 'setdamagable east_hull 0']),
                           ('death', ['accum 0 abort_if_not_equal 1', 'accum 0 set 0', 'kill east_control',
                                      'trigger east_control blown']),
                           ('trigger down', ['accum 0 set 0', 'setdamagable east_hull 0']),
                           ('trigger up', ['setdamagable east_hull 1', 'accum 0 set 1', 'alertentity east_hull'])]),
                       # The engine itself says where dynamite is planted and defused, with its picture.
                       logic._block('plant', [('spawn', [])])])+'\n'


def runaway_script():
    """The train's blocks, baked with its entities."""
    from layouts import trainyard_runaway as runaway
    if runaway.last_blocks is None:
        Yard().build()
    return runaway.last_blocks


# The script's head: what the numbers mean, for whoever edits it.
HEAD = f'''// ====================================================================
// Trainyard
// ====================================================================
//
// Global accums
// 1: last stage                          0 = off, 1 = on
// 2: MG in the MG House                  0 = decoration, 1 = broken, 2 = works
// 3: MG in the MG Room                   0 = decoration, 1 = broken, 2 = works
// 4: MG in the MG Building               0 = decoration, 1 = broken, 2 = works
// 5: who holds the Command Post          0 = nobody, 1 = Allies, 2 = Axis
// {logic.FORCED}: every stage has to be completed     0 = no, 1 = yes
//
// Spawns
// Axis:   Gas Works, Freight, Warehouse
// Allies: {', '.join(ALLIED_NAMES)}, Command Post

'''
SECTIONS = (('GAME MANAGER: rules, settings and the stages', ('game_manager', 'last_stage', 'allies_south')),
            ('STAGE 1: Track Switch', ('switchbox', 'works_entry', 'wash_entry')),
            ('STAGE 1: East Gate', ('east_control', 'east_hull', 'east_gate')),
            ('STAGE 2: Blocker Carriage', ('coupler',)),
            ('STAGE 2: Side Gate and its generator', ('generator', 'generator_hull', 'generator_wreck', 'side_gate')),
            ('STAGE 3: Radio Beacon', ('beacon', 'beacon_zone')),
            ('COMMAND POST', ('neutral_compost_toi', 'allied_compost_built', 'allied_compost_built_model', 'axis_compost_built', 'axis_compost_built_model')),
            ('MACHINE GUNS', tuple(f'{gun}_set' for gun in logic.GUNS)))


def script():
    from layouts import trainyard_stage3 as last
    train = runaway_script()
    moving = [name for name, events in train if any(body for _, body in events)]
    text = '\n\n'.join([switch_script(), last.script(), *logic.gun_script(),
        *(logic._block(name,[('spawn',[]),('trigger open',[
            f'playsound {logic.GATE_SOUND}',f'gotomarker {name}_open 155 wait',
            f'setstate {name} invisible'])]) for name in ('works_entry','wash_entry')),
        logic._block('generator_zone',[('spawn',[])]),
        logic._block('generator_wreck',[('spawn',['wait 50','setstate generator_wreck invisible'])]),
        logic._block('side_gate',[('spawn',[]),
            ('trigger down',[f'playsound {logic.GATE_SOUND}','gotomarker side_gate_down 80 wait']),
            ('trigger up',[f'playsound {logic.GATE_SOUND}','gotomarker side_gate_up 80 wait'])]),
        logic._block('generator',[
            # Class 2 is the satchel class: satchels (and, by the engine's rules, dynamite) destroy it; grenades,
            # airstrikes and bullets do not. One HP: any satchel or dynamite blast that reaches it destroys it, not
            # only one close enough for 100 points.
            ('spawn',['wait 200','constructible_class 2','constructible_health 1']),
            # A scripted kill by the hull raises no death event, hence the
            # blown trigger (tools/gentest.py).
            ('death',['trigger generator blown']),
            ('trigger blown',[*logic._status(4,1,2),'setstate generator_mark invisible','setstate generator_wreck default','trigger side_gate down',
                      'trigger generator_hull down','alertentity generator_hum',
                      'wm_announce "Generator destroyed! The Side Gate is down!"',
                      *logic.voices('trainyard_allies_generator_destroyed', 'trainyard_axis_generator_destroyed')]),
            ('built final',[*logic._status(4,0,0),'setstate generator_wreck invisible','setstate generator_mark default','trigger side_gate up',
                            'trigger generator_hull up','alertentity generator_hum',
                            'wm_announce "Generator repaired! The Side Gate is up!"',
                            # As on Battery: the Allies are told what to do about it.
                            *logic.voices('trainyard_allies_generator_destroy', 'trainyard_axis_generator_constructed')])]),
        # 1000 points of Allied explosives on the hull destroy the generator.
        logic._block('generator_hull',[
            ('spawn',['accum 0 set 1',*hull_health('the Side Gate\'s generator','Allies')]),
            ('death',['accum 0 abort_if_not_equal 1','accum 0 set 0','kill generator',
                      'trigger generator blown']),
            ('trigger down',['accum 0 set 0','setdamagable generator_hull 0']),
            ('trigger up',['setdamagable generator_hull 1','accum 0 set 1','alertentity generator_hull'])]),
        logic._block('coupler',[('spawn',['wait 200','constructible_class 3']),
                                ('death',['trigger game_manager cleared'])]),
        logic._block('charge',[('spawn',[])]),
        *(logic._block(name,events,timed=True) for name,events in train)])
    return HEAD+logic.arrange(text, [*SECTIONS, ('RUNAWAY TRAIN: a timeline, every line in its moment', ('wreck_ramp', *moving))])
