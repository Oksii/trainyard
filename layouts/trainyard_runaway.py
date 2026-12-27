"""The runaway train that ends Stage 2.

When the blocker carriage blows up, every rail gate of Stage 1 and the train
wash's shutters swing open and a train comes through on the middle track, from
the east gate to the west yard. It smashes the carriage's wreck, brakes too
late for the bend, goes through the barricade on the broken bridge and down
the hill, ploughs the dry canal and breaks the White Building's wall. That is where
the last stage starts (layouts/trainyard_stage3.py).

Everything the train does is worked out here: a path along the rails, a fall,
and a slide to a chosen place, baked into a keyframe every 100 ms. The mapscript
only plays them, so each round runs the same. Movers are drawn, never solid;
the track kills whoever stands on it (hurt()).

The last stage hangs on `trigger game_manager landed`.
"""
from math import atan2, cos, degrees, exp, pi, radians, sin, tau

import numpy as np

from claude_map import logic
from claude_map.mapfile import Entity, column, extrude, origin
from layouts import trainyard as ty
from layouts import trainyard_canal as canal
from layouts.trainyard import (BEAM, BRICK, CAR_SHIFT, CONCRETE, CURVE_R, CURVE_U, GOLD, IRON, STEEL, WOOD,
                               solid, xy)

TICK = 50           # ms, a server frame at sv_fps 20
STEP = 100          # ms between keyframes
G = 800.0
RAIL = 211          # height of a vehicle's origin on the rails

# ---- the ground at the end of the line ----------------------------------
# h is the distance south of the boundary wall's outer face (v 1062), in game
# units; n is the distance east of the middle track after the bend.
TRACK_U = CURVE_U-CURVE_R
WALL_V = 1062
EDGE = 200          # where the bridge breaks off
# Heights and distances are the original's (layouts/trainyard_stage3.py): the dry canal lies 270 under the rails, and
# a long slope anyone can run down leads there.
FACTORY = 1710      # its near wall's face
FAR = 2085          # and the inner face of the far one
FLOOR = -89
DEEP = ty.BASE
WEST, EAST = 62, 118


def ground(x, y):
    u, h = 320+x/30, (1020-WALL_V)*30-y
    if h < 0:
        return 178
    if h < FACTORY:
        return canal.height(u, h/30+WALL_V)
    return FLOOR if h < FAR else FLOOR-6


# ---- the way there ------------------------------------------------------
Y0 = xy(0, 1021)[1]
CURVE_X = xy(CURVE_U, 0)[0]
RADIUS = CURVE_R*30
START = 2700.0      # in the dark tunnel, already at full speed
LINE = START-CURVE_X
ARC = RADIUS*pi/2
# From the end of the bend (y = Y0-RADIUS) straight on to the bridge's end.
EDGE_S = LINE+ARC+(Y0-RADIUS)-((1020-WALL_V)*30-EDGE)


def rail(s):
    """The point s along the middle track, and the heading."""
    if s < LINE:
        return START-s, Y0, 180
    if s < LINE+ARC:
        a = (s-LINE)/RADIUS
        return CURVE_X-RADIUS*sin(a), Y0-RADIUS+RADIUS*cos(a), 180+degrees(a)
    return CURVE_X-RADIUS, Y0-RADIUS-(s-LINE-ARC), 270


# Full speed to the wash, brakes from there, still too fast for the bend.
FAST, BEND, LAST = 2700.0, 1150.0, 680.0
BRAKE_S = START+1500
A1 = (FAST**2-BEND**2)/2/(LINE-BRAKE_S)
A2 = (BEND**2-LAST**2)/2/(EDGE_S-LINE)
T1 = BRAKE_S/FAST
T2 = T1+(FAST-BEND)/A1
T3 = T2+(BEND-LAST)/A2      # the locomotive's middle is at the broken end


def lead(t):
    """How far the locomotive has come after t seconds on the rails."""
    if t < T1:
        return FAST*t
    if t < T2:
        return BRAKE_S+FAST*(t-T1)-A1*(t-T1)**2/2
    if t < T3:
        return LINE+BEND*(t-T2)-A2*(t-T2)**2/2
    return EDGE_S+LAST*(t-T3)


def lead_time(s):
    lo, hi = 0, 60
    for _ in range(60):
        mid = (lo+hi)/2
        lo, hi = (mid, hi) if lead(mid) < s else (lo, mid)
    return lo


def axes(p, y, r):
    """Forward, left and up of the game's angles in degrees."""
    p, y, r = map(radians, (p, y, r))
    sp, cp, sy, cy, sr, cr = sin(p), cos(p), sin(y), cos(y), sin(r), cos(r)
    return np.array([[cp*cy, cp*sy, -sp],
                     [sr*sp*cy-cr*sy, sr*sp*sy+cr*cy, sr*cp],
                     [cr*sp*cy+sr*sy, cr*sp*sy-sr*cy, cr*cp]])


def ease(t):
    t = min(max(t, 0), 1)
    return t*t*(3-2*t)


def tank_points():
    """Where the tank wagon can touch the ground (tools/trainyard_train.py's model): a barrel, no box."""
    out = [(x, 57*cos(k*tau/14), 74+57*sin(k*tau/14)) for x in (-200, -145, -5, 5, 145, 200) for k in range(14)]
    out += [(x, y, z) for x in (-216, 0, 216) for y in (-56, 56) for z in (14, 20)]
    out += [(x, y, z) for x in (-228, 228) for y in (-42, 42) for z in (0, 16)]
    out += [(x, y, z) for x in (-22, 22) for y in (-20, 20) for z in (124, 144)]
    out += [(c+x, y, -24) for c in (-150, 150) for x in (-40, 40) for y in (-46, 46)]
    return np.array(out, float)


class Vehicle:
    """One vehicle: on the rails, over the edge, then sliding to a stop."""
    def __init__(self, name, model, behind, front, back, half, top, edge_speed=None, end=0, side=0, yaw=0, roll=0,
                 stop=None):
        self.name, self.model, self.behind = name, model, behind
        self.front, self.back = front, back
        self.corners = np.array([(x, y, z) for x in (front, back) for y in (-half, half) for z in (-24, top)], float)
        self.end, self.side, self.yaw, self.roll, self.stop = end, side, yaw, roll, stop
        # The couplings part when the locomotive goes over; the last ones brake.
        gap = behind
        target = edge_speed or LAST
        if stop is not None:
            distance = gap-(EDGE-stop)
            self.brake, self.over = LAST**2/2/distance, None
            self.halt = T3+LAST/self.brake
        else:
            self.brake = (LAST**2-target**2)/2/gap if gap else 0
            self.over = T3+(gap/LAST if not self.brake else (LAST-target)/self.brake)
            self.speed = target
            self.fly()
        # Tested as a box and never tilted to the hill, the tank hung up to 40 units in the air.
        self.points, self.trim = None, (0, 0)
        if model == 'tank':
            self.points = tank_points()
            self.settle()

        self.away = gap/FAST      # when its turn comes to leave the tunnel

    def along(self, t):
        s = lead(min(t, T3))-self.behind
        if t > T3:
            d = min(t, self.halt if self.stop is not None else t)-T3
            s += LAST*d-self.brake*d*d/2
        return s

    def on_rails(self, t):
        s = self.along(t)
        ax, ay, _ = rail(s+140)
        bx, by, _ = rail(s-130)
        x, y = (ax+bx)/2, (ay+by)/2
        yaw = degrees(atan2(ay-by, ax-bx)) % 360
        # It leans out of the bend, more as it goes round.
        a = (s-LINE)/ARC
        lean = 5*sin(pi*min(max(a, 0), 1))
        rock = .8*sin(t*17+self.behind)
        lift = abs(sin(radians(lean)))*36
        return (x, y, RAIL+lift), (0, yaw, lean+rock if lean > .5 else 0)

    def fly(self):
        """The tip over the edge and the fall, until something touches."""
        dt, k2 = .002, ((self.front-self.back)/3.46)**2+40**2
        h, z, p, vz, w = float(EDGE), float(RAIL), 0.0, 0.0, .12
        v, t = self.speed, 0.0
        self.path = [(0, h, z, p)]
        while t < 4:
            d = h-EDGE
            if d < -self.back:
                w += G*max(d, 12)/(k2+d*d)*cos(p)*dt
                new = RAIL-sin(p)*d
                vz = min((new-z)/dt, 0) if t else 0
                z = new
            else:
                vz -= G*dt
                z += vz*dt
            p += w*dt
            h += v*dt
            t += dt
            self.path.append((t, h, z, p))
            if self.clearance(self.place(h, 0), z, degrees(p), 270, 0) < 0 and h > EDGE+150:
                break
        self.land = t
        self.h1, self.z1, self.p1 = h, z, degrees(p)
        self.D = max(self.end-h, 60)
        self.slide = 2*self.D/v
        self.halt = self.over+self.land+self.slide

    def settle(self):
        """Roll and pitch it from where it stops until its middle lies no lower either way."""
        (x, y, _), (p, yaw, r) = self.pose(60)
        def low(p, r):
            return -self.clearance((x, y), 0, p, yaw, r, self.points)+(axes(p, yaw, r)[2]*60)[2]
        a, b = p, r
        for step in (1, .25):
            while True:
                best = min(((a+i*step, b+j*step) for i in (-1, 0, 1) for j in (-1, 0, 1)), key=lambda q: low(*q))
                if low(*best) >= low(a, b)-1e-6:
                    break
                a, b = best
        self.trim = a-p, b-r

    @staticmethod
    def place(h, n):
        return CURVE_X-RADIUS+n, (1020-WALL_V)*30-h

    def clearance(self, at, z, p, y, r, points=None):
        x0, y0 = at
        points = (self.corners if points is None else points)@axes(p, y, r)
        return min(z+dz-(RAIL-24 if (1020-WALL_V)*30-(y0+dy) < EDGE else ground(x0+dx, y0+dy))
                   for dx, dy, dz in points)

    def pose(self, t):
        """Position and angles t seconds after it sets off."""
        if self.stop is not None:
            at, angles = self.on_rails(t)
            # It ends teetering, its nose over the drop.
            q = ease((t-self.halt+.2)/.9)
            nod = 5*q+1.6*q*exp(-2*max(t-self.halt, 0))*sin(6*max(t-self.halt, 0))
            return (at[0], at[1], at[2]+70*sin(radians(nod))), (nod, angles[1], angles[2])
        if t < self.over:
            return self.on_rails(t)
        t -= self.over
        if t < self.land:
            _, h, z, p = self.path[min(round(t/.002), len(self.path)-1)]
            return (*self.place(h, 0), z), (degrees(p), 270, 0)
        t = min(t-self.land, self.slide)
        h = self.h1+self.speed*t-self.speed**2*t*t/4/self.D
        q = ease(t/self.slide/.85)
        at = self.place(h, self.side*q)
        yaw, roll = 270+self.yaw*q, (self.roll+self.trim[1])*ease(t/self.slide/.7)
        a, b = (self.front-60)*.8, (self.back+60)*.8
        fx, fy = cos(radians(yaw)), sin(radians(yaw))
        slope = degrees(atan2(ground(at[0]+fx*b, at[1]+fy*b)-ground(at[0]+fx*a, at[1]+fy*a), a-b))
        pitch = self.p1+(slope-self.p1)*ease(t/.55)+self.trim[0]*q
        lift = -self.clearance(at, 0, pitch, yaw, roll)
        if self.points is not None:
            lift += (-self.clearance(at, 0, pitch, yaw, roll, self.points)-7-lift)*q          # and dug in a little
        return (*at, lift+26*exp(-3*t)*abs(sin(7*t))), (pitch, yaw, roll)


# Where they come to rest: the locomotive on its side through the wall, to be climbed; the van along the canal, clear
# of the Allied start; the tank out west; and the last van down on the hill, no longer up on the bridge.
TRAIN = [
    Vehicle('runaway_loco', 'loco', 0, 287, -226, 58, 147, end=1800, side=100, yaw=2, roll=88),
    Vehicle('runaway_van', 'van', 470, 228, -228, 57, 145, edge_speed=610, end=1080, side=175, yaw=84, roll=91),
    Vehicle('runaway_tank', 'tank', 930, 228, -228, 57, 142, edge_speed=470, end=800, side=-420, yaw=-38, roll=-84),
    Vehicle('runaway_last', 'van', 1390, 228, -228, 57, 145, edge_speed=330, end=560, side=340, yaw=30, roll=90),
]
LOCO = TRAIN[0]

# The locomotive stands in the tunnel with its headlights on from LIT, while the gates swing.
LIT = 300
# When things happen, in ms after the carriage blows. The train
# reaches the east gate once that has swung clear.
DEPART = 1800
HORN, HORN2 = 3000, 6100
SWING = 1500


def ms(seconds):
    return DEPART+round(seconds*1000/TICK)*TICK


def front_at(x):
    """When the locomotive's buffers reach x on the straight."""
    return ms(lead_time(START-x-LOCO.front))


def rear_at(s):
    """When the last vehicle still on the rails has passed s (or never does)."""
    times = []
    for car in TRAIN:
        t = 0
        while car.along(t)+car.back < s and t < 20:
            t += .05
            if car.stop is not None and t > car.halt:
                break
        times.append(t)
    return ms(max(times))


CAR_EAST = xy(203.2+CAR_SHIFT, 0)[0]
SMASH = front_at(CAR_EAST)
BARRICADE = ms(lead_time(EDGE_S-EDGE-75-LOCO.front))


def loco_front_at(h):
    t = T3-1
    while True:
        (x, y, z), a = LOCO.pose(t)
        if (1020-WALL_V)*30-(y+LOCO.front*axes(*a)[0][1]) >= h or t > LOCO.halt:
            return ms(t)
        t += .01


BREACH = loco_front_at(FACTORY)
FAR_WALL = loco_front_at(FAR)
END = max(ms(car.halt) for car in TRAIN)+600


# ---- baking -------------------------------------------------------------
class Reel:
    """Markers and script commands for one mover."""
    def __init__(self, name):
        self.name, self.markers, self.commands = name, [], []

    def play(self, pose, start, end, step):
        """From start to end (ms on pose's own clock); step(t) sets the pace."""
        t = start
        at, angles = pose(t)
        angles = [round(a) for a in angles]
        at = np.array([round(v, 1) for v in at])
        while t < end:
            d = min(step(t), end-t)
            new, turned = pose(t+d)
            new = np.array([round(v, 1) for v in new])
            turned = [round(a) for a in turned]
            dist = float(np.linalg.norm(new-at))
            if dist < .3 and turned == angles:
                self.commands.append(f'wait {d-25}')
            else:
                if dist >= .3:
                    marker = f'{self.name}_{len(self.markers)}'
                    self.markers.append(Entity('path_corner_2', dict(targetname=marker, origin=origin(*map(float, new)))))
                    # A touch over the pace: the engine rounds a move up to whole frames.
                    self.commands.append(f'gotomarker {marker} {dist/d*1000*1.012:.2f}')
                    at = new
                self.commands.append(f'faceangles {turned[0]} {turned[1]} {turned[2]} {d}')
                angles = turned
            t += d
        assert len(self.commands) < 190, (self.name, len(self.commands))
        return self


def hidden(name):
    # The engine finishes a mover 100 ms after it spawns and links it again, which would
    # undo a hiding any earlier.
    return [('spawn', ['wait 200', f'setstate {name} invisible'])]


def tossed(at, pivot_low, velocity, spin, delay=0, angles=(0, 180, 0), floor=ground, rest=6):
    """A piece thrown from `at`: its pose over time until it comes down."""
    x, y, z = at
    vx, vy, vz = velocity
    land = 0
    while True:
        land += .05
        px, py = x+vx*land, y+vy*land
        if z+vz*land-G*land*land/2 <= floor(px, py)+rest and vz-G*land < 0 or land > 4:
            break
    down = floor(x+vx*land, y+vy*land)+rest
    def pose(t):
        s = min(max(t/1000-delay, 0), land)
        height = z+vz*s-G*s*s/2 if s < land else down
        return (x+vx*s, y+vy*s, max(height, floor(x+vx*s, y+vy*s)+rest)), [a+w*s/land for a, w in zip(angles, spin)]
    return pose, round((land+delay)*1000/TICK)*TICK


# The script blocks of the last Yard built, for layouts/trainyard.script().
last_blocks = None


# ---- the map ------------------------------------------------------------
def plan(b):
    return 320+b.mins[0]/30, 1020-b.maxs[1]/30, 320+b.maxs[0]/30, 1020-b.mins[1]/30


class Event:
    """Builds the scenery and entities into a Yard and keeps its script."""
    def __init__(self, yard):
        self.yard = yard
        self.blocks = []        # script blocks
        self.cues = []          # (ms, command) for the director

    def cue(self, t, *commands):
        self.cues += [(t, c) for c in commands]

    def take(self, test):
        """Lift world brushes whose plan bounds pass test(u0, v0, u1, v1, z0, z1)."""
        out, keep = [], []
        for b in self.yard.brushes:
            (out if hasattr(b, 'mins') and test(*plan(b), b.mins[2], b.maxs[2]) else keep).append(b)
        self.yard.brushes = keep
        return out

    def add(self, classname, brushes=(), **keys):
        ent = Entity(classname, {k: str(v) for k, v in keys.items()}, list(brushes))
        self.yard.entities.append(ent)
        return ent

    def script(self, name, events):
        self.blocks.append((name, events))

    def speaker(self, name, at, sound):
        # The engine fades a recording to nothing 1330 units off. A name without `.wav` is one of the sound
        # script's (trainyard_train.SCRIPT), and those are heard everywhere.
        self.add('target_speaker', targetname=name, origin=origin(*at),
                 noise=sound if sound.startswith('trainyard_') else f'sound/trainyard/{sound}.wav',
                 spawnflags=4, volume=255)

    def effect(self, name, at, flags, kind='brick', mass=40):
        self.add('target_effect', targetname=name, origin=origin(*at), spawnflags=flags, type=kind, mass=mass)

    def build(self):
        self.gates()
        self.bore()
        self.obstacles()
        self.carriage()
        self.train()
        self.hurt()
        self.crash()
        self.director()
        global last_blocks
        last_blocks = self.blocks

    # -- Stage 1 ----------------------------------------------------------
    def gates(self):
        """The shutters that were fixed panels swing up about their heads. The
        moving leaf is only drawn; a caulk slab holds players and bullets back
        until it opens."""
        lines = [('rail_gate_east', 395, 396, 361, 'big_gate_start_01'), ('rail_gate_west', 252.82, 254, 361, None),
                 ('wash_gate_west', 224.1, 224.34, 409, None)]
        for name, u0, u1, top, _ in lines:
            leaves = self.take(lambda a, b, c, d, lo, hi: a > u0-.03 and c < u1+.03 and lo == 178
                               and hi in (365, 409) and 4 < d-b < 5 and b > 1013)
            assert len(leaves) == {'rail_gate_east': 3, 'rail_gate_west': 6, 'wash_gate_west': 2}[name], (name, len(leaves))
            x0 = min(b.mins[0] for b in leaves)
            hinge = (x0, xy(0, 1021)[1], top)
            stop = []
            for v in sorted({round(plan(b)[1], 2) for b in leaves}):
                stop.append(solid(u0+.02, v+.02, u1-.02, v+4.7, 178, leaves[0].maxs[2]-1, 'common/caulk'))
            self.add('func_static', stop, targetname=name+'_stop')
            self.add('script_mover', leaves, scriptname=name, targetname=name, origin=origin(*hinge))
            self.script(name, [('spawn', []), ('trigger open', [
                f'playsound {logic.GATE_SOUND}', f'setstate {name}_stop invisible',
                f'faceangles -90 0 0 {SWING} accel'])])
            self.cue(0, f'trigger {name} open')

    def bore(self):
        """A dark tunnel behind the east gates, where the train comes from."""
        yard, B = self.yard, self.yard.box
        a, c, n, s = 396, 421, 1013.7, 1028.3
        yard.carve(a, n, c, s, 178, 400)
        dark = 'ty_switch/culvert'
        B(a+.5, n, c, n+.1, 179, 399, dark)
        B(a+.5, s-.1, c, s, 179, 399, dark)
        B(c-.1, n+.1, c, s-.1, 179, 399, dark)
        B(a+.5, n, c, s, 399, 400, dark)
        B(a, n, c, s, 178, 179, dark)
        for v in (1016, 1021, 1026):
            for side in (-1.52, 1.52):
                B(a, v+side-.12, c-.1, v+side+.12, 179, 187, STEEL)

    def obstacles(self):
        """Two concrete blocks stand on the middle track; the train takes them."""
        for name, u in (('runaway_block_a', 284), ('runaway_block_b', 378)):
            part = self.take(lambda a, b, c, d, lo, hi: abs(a-u) < .2 and lo in (178, 263) and hi in (263, 268)
                             and b > 1018 and d < 1025)
            assert len(part) == 2, (name, len(part))
            # The cap overhangs: under it a jump stopped at 9 units and the player hung there. Clip fills the space
            # below.
            cap = max(part, key=lambda b: b.maxs[2])
            part.append(solid(*plan(cap), 178, cap.mins[2], 'common/clip'))
            self.add('func_explosive', part, targetname=name, type='rock', mass=250, health=0)
            self.cue(front_at(max(b.maxs[0] for b in part)), f'alertentity {name}')

    # -- Stage 2 ----------------------------------------------------------
    def carriage(self):
        """The carriage becomes one switchable model. The blast swaps it for
        its own wreck, five loose pieces, and the train scatters those."""
        S = CAR_SHIFT
        # The west console's gauges, lamp and posts are part of what the dynamite is for: before, only the black plate
        # behind them showed the dynamite sign.
        console = self.take(lambda a, b, c, d, z, h: 189.8+S < a and c < 190.1+S and b > 1019.4 and d < 1022.6 and 240 < z and h < 322)
        assert len(console) == 4, len(console)
        next(e for e in self.yard.entities if e.keys.get('scriptname') == 'coupler').brushes.extend(console)
        lo, hi = 186.7+S, 203.3+S
        parts = self.take(lambda a, b, c, d, z, h: a > lo and c < hi and b > 1015 and d < 1027 and z >= 177 and h <= 520
                          and not (z in (178, 181) and h in (181, 187)) and h > 187)
        others = []
        for b in self.yard.brushes:
            if hasattr(b, 'planes'):
                x, y, z = b.inside
                u, v = 320+x/30, 1020-y/30
                if lo < u < hi and 1015 < v < 1027 and 184 < z < 405:         # the roof's vents too
                    parts.append(b)
                    continue
            others.append(b)
        self.yard.brushes = others
        def middle(b):
            if hasattr(b, 'mins'):
                return [(p+q)/2 for p, q in zip(b.mins, b.maxs)]
            return list(b.inside)
        groups = dict(roof=[], north=[], south=[], core=[], base=[])
        for b in parts:
            names = set(b.textures.values()) if hasattr(b, 'mins') else {p[3] for p in b.planes}
            if any(n.startswith('common/') for n in names):
                continue
            x, y, z = middle(b)
            v = 1020-y/30
            key = ('roof' if z > 376 else 'base' if z < 231 and 1018.4 < v < 1023.6 else 'north' if v < 1018.9
                   else 'south' if v > 1023.1 else 'core')
            groups[key].append(b)
        self.add('func_static', parts, targetname='carriage', _cs=1)
        self.cue(0, 'setstate carriage invisible')
        cx, cy = xy((lo+hi)/2, 1021)
        # origin, pose after the blast, throw, spin
        pieces = {
            'roof': ((cx, cy, 385), (cx-20, cy+14, 330), (0, 14, 11), (900, 260, 620), (250, 60, 190)),
            'north': ((cx, cy+75, 231), (cx, cy+95, 219), (0, -4, -38), (520, 400, 330), (-20, 70, -142)),
            'south': ((cx, cy-75, 231), (cx, cy-95, 219), (0, 5, 41), (560, -330, 380), (30, -80, 139)),
            'core': ((cx, cy, 240), (cx+18, cy, 234), (7, 0, 0), (1250, -170, 460), (170, 40, 0)),
            'base': ((cx, cy, 210), (cx, cy, 206), (0, 2, 3), (1050, 330, 240), (0, 65, 177)),
        }
        for i, (key, (pivot, blown, lean, throw, spin)) in enumerate(pieces.items()):
            name = 'wreck_'+key
            self.add('script_mover', groups[key], scriptname=name, targetname=name, origin=origin(*pivot))
            settle = lambda t, p=pivot, q=blown, r=lean: (
                [a+(b-a)*ease(t/400)+(45 if k == 2 and key == 'roof' else 12 if k == 2 else 0)*sin(pi*min(t/400, 1))
                 for k, (a, b) in enumerate(zip(p, q))], [a*ease(t/400) for a in r])
            reel = Reel(name).play(settle, 0, 400, lambda t: 100)
            fly, land = tossed(blown, 0, (-throw[0], throw[1], throw[2]), spin, angles=lean, rest=26 if key == 'base' else 12)
            hit = Reel(name+'h').play(fly, 0, land, lambda t: STEP)
            self.yard.entities += reel.markers+hit.markers
            self.script(name, [*hidden(name), ('trigger blown', [f'setstate {name} default', *reel.commands]),
                               ('trigger hit', hit.commands)])
            self.cue(0, f'trigger {name} blown')
            self.cue(SMASH+50*(i // 2), f'trigger {name} hit')
        self.speaker('runaway_smash', (cx, cy, 260), 'smash')
        self.effect('runaway_smash_fx', (cx+120, cy, 250), 4 | 8 | 64, 'metal', 60)
        self.effect('runaway_smash_fx2', (cx-120, cy, 250), 8 | 64, 'wood', 40)
        self.cue(SMASH, 'alertentity runaway_smash', 'alertentity runaway_smash_fx', 'alertentity runaway_smash_fx2')

    # -- the train --------------------------------------------------------
    def train(self):
        for car in TRAIN:
            pose = lambda t, c=car: c.pose(t/1000)
            curve = T2-1+car.behind/BEND
            fall = round(curve*1000/STEP)*STEP
            end = round(car.halt*1000/STEP)*STEP+(900 if car.stop is not None else 100)
            go = round(car.away*1000/TICK)*TICK
            reel = Reel(car.name).play(pose, go, end, lambda t: min(400, fall-t) if t < fall else STEP)
            self.yard.entities += reel.markers
            at, _ = car.pose(go/1000)
            # Its brush is only the box the game culls it by.
            size = solid(320+(at[0]+car.back)/30, 1020-(at[1]+62)/30, 320+(at[0]+car.front)/30, 1020-(at[1]-62)/30,
                         at[2]-24, at[2]+146, 'common/caulk')
            self.add('script_mover', [size], scriptname=car.name, targetname=car.name,
                     model2=f'models/trainyard/{car.model}.md3', origin=origin(*at), angles='0 180 0')
            quiet = car.model == 'tank'
            # They wait their turn unseen, all in the same stretch of tunnel.
            self.script(car.name, [*hidden(car.name), ('trigger go', [
                f'wait {(LIT if car is LOCO else DEPART+go)-25}', f'setstate {car.name} default',
                *([] if quiet else ['playsound sound/trainyard/rumble.wav looping volume 255']),
                *([f'wait {DEPART+go-LIT-25}'] if car is LOCO else []), *reel.commands, *([] if quiet else [f'stopsound {car.name}'])])])
            self.cue(0, f'trigger {car.name} go')
        # A far horn all over the map, with the fade it was recorded with; then the locomotive's own as it comes to
        # the bend, which the engine fades. Not before the blast has died down, which is loud for three seconds, and
        # not one over the other.
        self.speaker('runaway_horn', (xy(394, 0)[0], Y0, 300), 'trainyard_horn_far')
        self.cue(HORN, 'alertentity runaway_horn')
        (x, y, _), _ = LOCO.pose((HORN2-DEPART)/1000+.3)
        self.speaker('runaway_horn2', (round(x), round(y), 320), 'horn')
        self.cue(HORN2, 'alertentity runaway_horn2')
        # The brakes, handed on from one speaker to the next as they scream past.
        # Each plays its own part of one long braking.
        for name, s, sound in (('runaway_brake1', BRAKE_S+900, 'brake_a'), ('runaway_brake2', BRAKE_S+2500, 'brake_b'),
                               ('runaway_brake3', LINE-250, 'brake_c'), ('runaway_brake4', LINE+ARC*.6, 'brake_d')):
            x, y, _ = rail(s)
            self.speaker(name, (x, y, 230), sound)
            self.cue(ms(lead_time(s))-250, f'alertentity {name}')
        # Sparks and grit off the wheels round the bend.
        for i, a in enumerate((.15, .45, .75)):
            x, y, _ = rail(LINE+ARC*a)
            self.effect(f'runaway_sparks{i}', (x, y, 196), 8, 'metal', 18)
            self.cue(ms(lead_time(LINE+ARC*a)), f'alertentity runaway_sparks{i}')

    def hurt(self):
        """Lethal boxes on the middle track, each on only while a vehicle is
        over it. Hidden until then: the engine keeps a switched-off one in the world, where it stopped the look
        that finds the dynamite in the carriage, and the arming bar was gone."""
        first, last = START-xy(396, 0)[0], EDGE_S-EDGE-75
        n = round((last-first)/330)
        for i in range(n):
            s0, s1 = first+(last-first)*i/n, first+(last-first)*(i+1)/n
            points = []
            for s, side in ((s0, -62), (s1, -62), (s1, 62), (s0, 62)):
                x, y, yaw = rail(s)
                points.append((x-side*sin(radians(yaw)), y+side*cos(radians(yaw))))
            box = column(points, 180, 335, *['common/trigger']*3, detail=True)
            name = f'runaway_hurt{i}'
            # 1 starts off, 4 silent.
            self.add('trigger_hurt', [box], targetname=name, scriptname=name, spawnflags=5, dmg=1000)
            self.script(name, [*hidden(name), ('trigger on', [f'setstate {name} default', f'alertentity {name}']),
                               ('trigger off', [f'alertentity {name}', f'setstate {name} invisible'])])
            self.cue(ms(lead_time(max(s0-LOCO.front, 0))), f'trigger {name} on')
            self.cue(rear_at(s1), f'trigger {name} off')

    # -- the end of the line ----------------------------------------------
    def crash(self):
        yard = self.yard
        V = WALL_V-2
        parts = barricade()+self.yard.edge_fence
        self.add('func_explosive', parts, targetname='runaway_barricade', type='metal', mass=500, health=0)
        self.cue(BARRICADE, 'alertentity runaway_barricade', 'alertentity runaway_bang', 'alertentity runaway_bang_fx')
        x, y = xy(TRACK_U, V)
        self.speaker('runaway_bang', (x, y, 240), 'barricade')
        self.effect('runaway_bang_fx', (x, y-40, 220), 8 | 64, 'wood', 60)
        # The striped plank and a sign fly ahead and end in the canal.
        plank = [solid(TRACK_U-7.5, V+.42, TRACK_U-.5, V+.55, 262, 278, 'ty_switch/stripes')]
        plank[0].fit = {'+y': (512, 32), '-y': (512, 32)}
        sign = [solid(TRACK_U+1.2, V-.72, TRACK_U+4.2, V-.62, 236, 284, 'ty_switch/absturz')]
        sign[0].fit = {'+y': (256, 128), '-y': (256, 128)}
        for name, part, at, hang, throw, spin in (
                ('runaway_plank', plank, (x-120, y-14, 270), 7, (60, -560, 330), (-7, 220, 450)),
                ('runaway_sign', sign, (x+81, y+20, 260), -5, (230, -470, 400), (5, 290, 450))):
            self.add('script_mover', part, scriptname=name, targetname=name, origin=origin(*at))
            fly, land = tossed(at, 0, throw, spin, angles=(hang, 0, 0))
            reel = Reel(name).play(fly, 0, land, lambda t: STEP)
            yard.entities += reel.markers
            # The plank hangs askew: one end has slipped.
            self.script(name, [('spawn', [f'faceangles {hang} 0 0 50']), ('trigger hit', reel.commands)])
            self.cue(BARRICADE, f'trigger {name} hit')
        # Where each vehicle comes down, and the last one's groan on the edge.
        for car, kind in zip(TRAIN, ('rock', 'rock', 'brick', 'rock')):
            t = car.over+car.land
            (px, py, pz), a = car.pose(t+.02)
            py += (car.front-40)*axes(*a)[0][1]
            at = (px, py, ground(px, py)+30)
            self.speaker(car.name+'_fall', at, 'fall')
            self.effect(car.name+'_dust', at, 4 | 8 | 64, kind, 50)
            self.cue(ms(t), f'alertentity {car.name}_fall', f'alertentity {car.name}_dust')
            for i, (dx, dy) in enumerate(((90, -110), (-90, -200), (40, -320))):
                self.effect(f'{car.name}_puff{i}', (at[0]+dx, at[1]+dy*(car is LOCO or .4), at[2]+10), 4, kind, 10)
                self.cue(ms(t)+200*(i+1), f'alertentity {car.name}_puff{i}')
        # The van's side that leads up on to the locomotive.
        self.cue(ms(LOCO.halt)-250, 'setstate wreck_ramp default')
        # The factory walls.
        for name, t, h in (('runaway_wall', BREACH, FACTORY), ('runaway_wall2', FAR_WALL, FAR)):
            v = WALL_V+h/30
            self.add('func_explosive', wall_fill(v), targetname=name, type='brick', mass=700, health=0)
            wx, wy = xy(TRACK_U, v)
            self.speaker(name+'_bang', (wx, wy+30, 10), 'breach')
            self.effect(name+'_dust', (wx, wy+(40 if h == FACTORY else 60), -20), 4 | 8 | 64, 'brick', 60)
            self.cue(t, f'alertentity {name}', f'alertentity {name}_bang', f'alertentity {name}_dust')
            # The dust keeps coming off both sides of the hole.
            for i, dx in enumerate((-170, 170, -60)):
                self.effect(f'{name}_puff{i}', (wx+dx, wy+50, -50+60*i), 4, 'brick', 10)
                self.cue(t+150*(i+1), f'alertentity {name}_puff{i}')

    def director(self):
        """One entity keeps the time. Waits end a frame late, hence the 25."""
        out, now = [], 0
        for t, command in sorted(self.cues, key=lambda c: c[0]):
            if t > now:
                out.append(f'wait {t-now-25}')
                now = t
            out.append(command)
        out += [f'wait {END-now-25}', 'trigger game_manager landed']
        # An event holds 196 commands; the long tail goes on in a second entity.
        cut = 150
        split = next(i for i in range(min(cut, len(out)-1), 0, -1) if out[i].startswith('wait'))
        first, second = out[:split], out[split:]
        before = sum(int(c.split()[1])+25 for c in first if c.startswith('wait'))
        assert len(first) < 190 and len(second) < 190
        self.script('runaway', [('spawn', []), ('trigger start', ['trigger runaway_late start', *first])])
        self.script('runaway_late', [('spawn', []), ('trigger start', [f'wait {before-25}', *second])])
        for i, name in enumerate(('runaway', 'runaway_late')):
            self.add('target_script_trigger', scriptname=name, targetname=name, origin=origin(0, 40*i, 700))


# ---- scenery ------------------------------------------------------------
RED_STEEL = 'ty_switch/redsteel'
HOLE = (90.6, 104, FLOOR, 176)       # u0, u1, z0, z1 through both walls


def barricade():
    """What stands across the rails: a red truss rail, boards and barriers."""
    out = []
    a, c, v = TRACK_U-8.6, TRACK_U+8.6, WALL_V-2
    B = lambda *r: out.append(solid(*r))
    for z in (222, 292):
        B(a, v, c, v+.3, z, z+10, RED_STEEL)
    x0, x1 = xy(a, 0)[0], xy(c, 0)[0]
    y = xy(0, v)[1]
    n = 6
    for i in range(n):
        p, q = x0+(x1-x0)*i/n, x0+(x1-x0)*(i+1)/n
        lo, hi = (232, 286) if i % 2 else (286, 232)
        out.append(extrude([(p, lo), (q, hi), (q, hi+6), (p, lo+6)], 'y', y-8, y-2, RED_STEEL, detail=True))
    for u in (a+.1, TRACK_U-3, TRACK_U+3, c-.4):
        B(u, v+.32, u+.3, v+.6, 178, 302, RED_STEEL)
    # Barrier blocks, white and red, over the rails.
    for u0, u1, tex in ((a+.2, a+5.6, 'ty_switch/redsteel'), (a+5.7, a+11.4, CONCRETE), (a+11.5, c-.2, 'ty_switch/redsteel')):
        B(u0, v-1.5, u1, v-.75, 187, 220, tex)
        B(u0+.1, v-1.3, u1-.1, v-.95, 220, 226, tex)
    # The line is closed: a board on legs, a sign on the rail.
    B(a+.6, v-2.1, a+5, v-1.95, 214, 258, 'ty_switch/gesperrt')
    out[-1].fit = {'+y': (256, 128)}
    for u in (a+1, a+4.4):
        B(u, v-1.93, u+.2, v-1.75, 187, 250, WOOD)
    B(c-5.4, v-.2, c-2.2, v-.1, 268, 316, 'ty_switch/absturz')
    out[-1].fit = {'+y': (256, 128)}
    B(TRACK_U-5.2, v-.1, TRACK_U-4.6, v+.3, 302, 310, IRON)
    B(TRACK_U-5.15, v-.12, TRACK_U-4.65, v+.28, 310, 324, 'ty_switch/amber')
    return out


def wall_fill(v):
    """The brick that the train breaks out of a factory wall."""
    u0, u1, z0, z1 = HOLE
    return [solid(u0+.01, v+.02, u1-.01, v+.98, z0+1, z1-1, BRICK)]


def ragged(yard, v):
    """Broken brick round the hole, set back from both faces so it stays
    out of sight inside the fill until that goes."""
    u0, u1, z0, z1 = HOLE
    x0, x1 = xy(u0, 0)[0], xy(u1, 0)[0]
    y1, y0 = xy(0, v+.12)[1], xy(0, v+.88)[1]
    W, H = x1-x0, z1-z0
    P = lambda f, g: (x0+W*f, z0+H*g)
    for pts in ([P(0, 1), P(.24, 1), P(.1, .9), P(0, .8)], [P(.22, 1), P(.45, 1), P(.35, .93)],
                [P(.5, 1), P(.78, 1), P(.62, .9)], [P(.75, 1), P(1, 1), P(1, .84), P(.9, .93)],
                [P(0, .8), P(.05, .7), P(0, .6)], [P(0, .56), P(.045, .47), P(0, .36)],
                [P(1, .8), P(1, .62), P(.95, .7)], [P(1, .55), P(1, .33), P(.94, .45)],
                [P(0, .28), P(.07, .12), P(.13, 0), P(0, 0)], [P(1, .22), P(1, 0), P(.86, 0), P(.93, .1)]):
        yard.brushes.append(extrude(pts, 'y', y0, y1, BRICK, detail=True))


def scenery(yard):
    """The broken bridge, the hill, the dry canal and the factory. Players see them over the
    barricade and the low wall beside it, and go there in the
    last stage (trainyard_stage3.py)."""
    B = yard.box
    V, U = WALL_V, TRACK_U
    # A wall down the west side, stepping with the hill.
    for v0, v1, top in ((V-2, 1070, 300), (1070, 1080, 230), (1080, 1086, 188)):
        B(WEST, v0, WEST+2, v1, DEEP, top, BRICK, True)
        B(WEST-.2, v0, WEST+2.2, v1, top, top+12, CONCRETE)
        B(WEST-.2, v0, WEST+2.2, v1, top+12, 920, 'common/clip')      # one jumped out over it
    # The bridge: an iron deck on posts that stops in mid air.
    for u0, u1, end in ((U-9.5, U-3.2, 1068.1), (U-3.2, U+3.1, 1068.6), (U+3.1, U+9.5, 1067.7)):
        B(u0, V, u1, end, 162, 178, RED_STEEL)
        for u in (u0+.5, u1-1.1):
            B(u, V, u+.6, end+.3, 138, 162, RED_STEEL)
    for u in (U-9.9, U+9.5):
        B(u, V-.5, u+.4, 1067.9, 134, 214, RED_STEEL)
        B(u-.1, V-.5, u+.5, 1068, 214, 220, IRON)
    for u in (U-9.2, U-.2, U+8.8):
        for v in (1064.8, 1067.1):
            B(u, v, u+.45, v+.45, DEEP, 138, BEAM)
    for v in (1065, 1067.3):
        y = xy(0, v)[1]
        for u0, u1 in ((U-9, U), (U, U+9)):
            x0, x1 = xy(u0, 0)[0], xy(u1, 0)[0]
            base = min(canal.height(u, v) for u in range(88, 108, 4))-10
            for k, (lo, hi) in enumerate(((base, 128), (128, base))):
                yard.brushes.append(extrude([(x0, lo), (x1, hi), (x1, hi+9), (x0, lo+9)], 'y', y-2-4*k, y+1-4*k,
                                            IRON, detail=True))
    # The portal over the barricade, with wire frames and no wire.
    for u in (U-9.1, U+8.7):
        B(u, V-1.9, u+.4, V-1.5, 178, 424, STEEL)
        B(u-.15, V-2.05, u+.55, V-1.35, 178, 200, CONCRETE)
    B(U-9.1, V-1.95, U+9.1, V-1.45, 424, 436, STEEL)
    for u in (U-5, U, U+5):
        B(u-.9, V-1.75, u+.9, V-1.65, 394, 397, IRON)
        for x in (u-.9, u+.84):
            B(x, V-1.75, x+.06, V-1.65, 354, 424, IRON)
        B(u-.9, V-1.75, u+.9, V-1.65, 354, 357, IRON)
        B(u+.25, V-1.85, u+.6, V-1.55, 352, 359, GOLD)
    # Light: the lamp on the barricade, the moon on the hill and the mud.
    for u, v, z, power, colour in ((U-4.9, V-3, 330, 190, '1 .55 .16'), (U, V+12, 240, 420, '.72 .81 1'),
                                   (74, 1103, 80, 760, '.72 .81 1'), (108, 1092, 90, 560, '.72 .81 1'),
                                   (88, 1108, 80, 700, '.72 .81 1'), (76, 1076, 230, 520, '.72 .81 1'),
                                   (108, 1109, 70, 640, '.72 .81 1')):
        yard.lamp(u, v, z, power, colour)


# ---- painted boards -----------------------------------------------------
def _jpeg(sheet):
    from io import BytesIO
    out = BytesIO()
    sheet.convert('RGB').save(out, 'JPEG', quality=93)
    return out.getvalue()


def _worn(sheet, seed, flakes=60, dark='#4a3022'):
    import random
    from PIL import ImageDraw, ImageFilter
    rng = random.Random(seed)
    pen = ImageDraw.Draw(sheet)
    w, h = sheet.size
    for _ in range(flakes):
        x, y, r = rng.uniform(0, w), rng.uniform(0, h), rng.uniform(1, 5)
        pen.ellipse((x-r, y-r*.6, x+r, y+r*.6), fill=dark)
    return sheet.filter(ImageFilter.GaussianBlur(.6))


def stripes():
    from PIL import Image, ImageDraw
    sheet = Image.new('RGB', (512, 32), '#d8d2c4')
    pen = ImageDraw.Draw(sheet)
    for x in range(-32, 512, 64):
        pen.polygon([(x, 32), (x+32, 32), (x+64, 0), (x+32, 0)], fill='#a5241c')
    return _jpeg(_worn(sheet, 4, 40))


def redsteel():
    import random
    from PIL import Image, ImageDraw, ImageFilter
    rng = random.Random(9)
    sheet = Image.new('RGB', (256, 256), '#7c2c22')
    pen = ImageDraw.Draw(sheet)
    for _ in range(420):
        x, y, r = rng.uniform(0, 256), rng.uniform(0, 256), rng.uniform(2, 16)
        pen.ellipse((x-r, y-r, x+r, y+r), fill=rng.choice(('#7f2f24', '#742920', '#86362a', '#6b2b20', '#5f3424')))
    sheet = sheet.filter(ImageFilter.GaussianBlur(3))
    return _jpeg(_worn(sheet, 10, 90, '#3f2a20'))


def _sign(lines, ground_, ink, seed):
    from PIL import Image, ImageDraw
    from trainyard_paint import lettering
    sheet = Image.new('RGB', (256, 128), ground_)
    pen = ImageDraw.Draw(sheet)
    pen.rectangle((4, 4, 251, 123), outline=ink, width=5)
    for y, text, size in lines:
        while pen.textlength(text, font=lettering(size)) > 226:
            size -= 1
        pen.text((128, y), text, font=lettering(size), anchor='mm', fill=ink)
    return _jpeg(_worn(sheet, seed, 34))


def absturz():
    return _sign([(42, 'ABSTURZ-', 44), (88, 'GEFAHR', 44)], '#a3231b', '#efe7d4', 5)


def gesperrt():
    return _sign([(40, 'BRÜCKE', 42), (86, 'GESPERRT', 42)], '#d9a92c', '#1f1c15', 6)


BOARDS = [('stripes', stripes), ('redsteel', redsteel), ('absturz', absturz), ('gesperrt', gesperrt)]
SHADERS = '''
textures/ty_switch/amber
{
    qer_editorimage textures/lights/light_m16.tga
    {
        map textures/lights/light_m16.tga
        rgbGen const ( 1 0.5 0.1 )
    }
}
'''
