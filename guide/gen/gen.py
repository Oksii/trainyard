#!/usr/bin/env python3
"""
Draws the trainyard guide's images into../images.

The map is gibhub's own model of it (gen/bake.py, into../model), drawn by gibhub's own
timelapse and callout scenes on a page in headless Chromium (gen/scene). The defence
positions are recorded play (gen/routes.json, by gen/extract.py). The routes are drawn
lines: smoothed from recorded runs, and with nothing of their pace. The
objectives and spawns are read from the map's entities.

    python3 -I gen/gen.py # every image
    python3 -I gen/gen.py allies-1 # one, by name
    python3 -I gen/gen.py --still axis-3 # its last frame alone, into a temporary file
    python3 -I gen/gen.py check # the routes against the model's walls and floors

Chromium draws on the processor. CORES says how many it may use.
"""

import gzip
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "images"
MODEL = HERE.parent / "model"
REPO = HERE.parent.parent
GIBHUB = Path(os.environ.get("GIBHUB", REPO.parent / "gibhub"))
PK3 = Path(os.environ.get("PK3", REPO / "build/trainyard/trainyard.pk3"))
CHROMIUM = shutil.which("chromium") or "chromium"
CORES = os.environ.get("CORES", "0-3")
FONT = "/usr/share/fonts/noto/NotoSans-Regular.ttf"
FONT_BOLD = "/usr/share/fonts/noto/NotoSans-Bold.ttf"

W, H = 960, 600
SS = 2
FPS = 20
PLAY = 6.0  # seconds every route takes to be drawn, long or short: they show the ways, not times
STEPS = 3  # points of a route's line a frame
SMOOTH = [110, 80, 55, 35, 20, 10]  # units a line is rounded over: the most that keeps it out of the walls
VIEW = (0, 84, 690, 446)  # where the 3D picture goes: x, y, width, height

# The site's palette (web/src/index.css), as in the other guides.
BG = (27, 25, 24)
GRID_MAJOR = (52, 47, 44)
INK = (197, 190, 184)
INK_2 = (150, 138, 129)
INK_3 = (108, 97, 89)
AMBER = (251, 191, 36)
# The timelapse's shades of the two teams (scene-data.ts).
SHADES = {
    "allies": [0x60A5FA, 0x22D3EE, 0x818CF8, 0x93C5FD, 0x3B82F6],
    "axis": [0xF87171, 0xFB923C, 0xFDA4AF, 0xEF4444, 0xE11D48],
}
SIDE = {"allies": "alpha", "axis": "beta"}

# What stands of the map in each stage: pieces are left out or drawn see-through.
WRECK = ["wreck_roof", "wreck_north", "wreck_south", "wreck_core", "wreck_base"]
GATES = ["switchbox", "works_entry", "wash_entry", "side_gate", "generator"]
CRASHED = ["runaway_block_a", "runaway_block_b", "runaway_barricade", "runaway_plank", "runaway_sign",
           "runaway_wall", "runaway_wall2", "carriage", "coupler", "generator_wreck",
           "rail_gate_east", "rail_gate_west", "wash_gate_west"]
STAGES = {
    1: dict(hidden=WRECK + ["wreck_ramp", "generator_wreck", "beacon"], see=["barricade"],
            cut=345, turn=0, slant=62),
    2: dict(hidden=WRECK + ["wreck_ramp", "beacon"] + GATES, see=["barricade"],
            cut=345, turn=0, slant=62),
    3: dict(hidden=WRECK + GATES + CRASHED, see=["beacon"], cut=215, turn=0, slant=62),
}

DATA = json.loads((HERE / "routes.json").read_text())


def css(color):
    return f"#{color:06x}"


def rgb(color):
    return (color >> 16 & 255, color >> 8 & 255, color & 255)


# ---------------------------------------------------------------- the map


def entities():
    with zipfile.ZipFile(PK3) as z:
        bsp = z.read("maps/trainyard.bsp")
    offset, length = struct.unpack_from("<2i", bsp, 8)
    text = bsp[offset : offset + length].split(b"\0")[0].decode("latin1")
    ents = [dict(re.findall(r'"([^"]*)"\s+"([^"]*)"', e)) for e in re.findall(r"\{(.*?)\}", text, re.S)]
    offset, _ = struct.unpack_from("<2i", bsp, 8 + 7 * 8)
    for e in ents:
        at = vec(e.get("origin", "0 0 0"))
        if e.get("model", "").startswith("*"):
            box = struct.unpack_from("<6f", bsp, offset + 40 * int(e["model"][1:]))
            at = [at[i] + (box[i] + box[i + 3]) / 2 for i in range(3)]
        e["at"] = at
    return ents


def vec(s):
    return [float(v) for v in s.split()]


_ents = None


def place(key, value):
    """The middle of the entities a key names so."""
    global _ents
    _ents = _ents or entities()
    found = [e["at"] for e in _ents if e.get(key) == value]
    if not found:
        sys.exit(f"no entity with {key} {value}")
    return [sum(p[i] for p in found) / len(found) for i in range(3)]


def objectives(stage):
    return {
        1: [("Track Switch", place("scriptname", "switchbox")), ("East Gate", place("scriptname", "barricade"))],
        2: [("Blocker Carriage", place("scriptname", "coupler")), ("Generator", place("scriptname", "generator"))],
        3: [("Radio Beacon", place("scriptname", "beacon")),
            ("Command Post", place("scriptname", "allied_compost_built"))],
    }[stage]


# These have to be done to win; the others help.
PRIMARY = {"Track Switch", "Blocker Carriage", "Radio Beacon"}


# Spawn groups by their targetname.
SPAWNS = {
    ("allies", 1): [("Allied Spawn", "allies_points")],
    ("allies", 2): [("Allied Spawn", "allies_next")],
    ("allies", 3): [("Allied Spawn", "allies_last"), ("Command Post", "allies_forward")],
    ("axis", 1): [("Axis Spawn", "axis_points")],
    ("axis", 2): [("Axis Spawn", "axis_next")],
    ("axis", 3): [("Axis Spawn", "axis_last")],
}


def spawn_points(target):
    place("targetname", target)
    return [e["at"] for e in _ents if e.get("targetname") == target and "spawn" in e["classname"]]


def model_triangles(stage, solid_only=False):
    """The model's triangles as a stage has them: (n, 3, 3)."""
    data = gzip.decompress((MODEL / "trainyard.mesh").read_bytes())
    size = struct.unpack_from("<I", data)[0]
    parts, at, out = json.loads(data[4 : 4 + size])["parts"], 4 + size, []
    pad = lambda n: (n + 3) & ~3
    for p in parts:
        xyz = np.frombuffer(data, "<i2", p["nv"] * 3, at).reshape(-1, 3)
        at += pad(p["nv"] * 6) + 2 * pad(p["nv"] * 4)
        index = np.frombuffer(data, "<u4", p["ni"], at).reshape(-1, 3)
        at += p["ni"] * 4 + pad(p["ne"] * 6)
        s = STAGES[stage]
        if p.get("name") in s["hidden"] or (solid_only and p.get("name") in s["see"]):
            continue
        out.append(xyz[index].astype(float))
    return np.concatenate(out)


def first_hit(tris, a, b):
    """How far along a to b the model is first met, 0 to 1, or None."""
    a, b = np.array(a, float), np.array(b, float)
    lo, hi = np.minimum(a, b) - 1, np.maximum(a, b) + 1
    near = tris[((tris.min(1) <= hi) & (tris.max(1) >= lo)).all(1)]
    if not len(near):
        return None
    d = b - a
    e1, e2 = near[:, 1] - near[:, 0], near[:, 2] - near[:, 0]
    p = np.cross(d, e2)
    det = (e1 * p).sum(1)
    ok = abs(det) > 1e-9
    inv = np.where(ok, 1 / np.where(ok, det, 1), 0)
    s = a - near[:, 0]
    u = (s * p).sum(1) * inv
    q = np.cross(s, e1)
    v = (d * q).sum(1) * inv
    t = (e2 * q).sum(1) * inv
    hit = t[ok & (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6) & (t > 1e-6) & (t <= 1)]
    return float(hit.min()) if len(hit) else None


def aim(position, tris, reach=1500):
    """Where a defender's eyes are and what the crosshair is on, at most `reach` off."""
    x, y, z = position["at"]
    eye = [x, y, z + 40]
    pitch, yaw = math.radians(position["pitch"]), math.radians(position["yaw"])
    d = [math.cos(yaw) * math.cos(pitch), math.sin(yaw) * math.cos(pitch), -math.sin(pitch)]
    far = [eye[i] + d[i] * reach for i in range(3)]
    hit = first_hit(tris, eye, far)
    return eye, [eye[i] + d[i] * reach * (hit or 1) for i in range(3)], reach * (hit or 1)


# ---------------------------------------------------------------- the 3D picture


class Stage3D:
    """The page, and the pictures it makes."""

    def __init__(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="trainyard-"))
        web = GIBHUB / "web"
        env = {**os.environ, "GIBHUB": str(GIBHUB), "SCENE_OUT": str(self.tmp / "page")}
        subprocess.run([web / "node_modules/.bin/vite", "build", "--config", HERE / "scene/vite.config.mjs"],
                       check=True, env=env, stdout=subprocess.DEVNULL)
        self.p = subprocess.Popen(
            ["taskset", "-c", CORES, "nice", "-n", "15", "node", HERE / "scene/drive.mjs",
             web, self.tmp / "page", MODEL, CHROMIUM],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        renderer = self.answer()["renderer"]
        if "SwiftShader" not in renderer and "llvmpipe" not in renderer:
            self.close()
            sys.exit(f"drawn by {renderer}, not by the processor")

    def answer(self):
        line = self.p.stdout.readline()
        if not line:
            sys.exit("the page stopped")
        return json.loads(line)

    def ask(self, req):
        self.p.stdin.write(json.dumps(req) + "\n")
        self.p.stdin.flush()
        return self.answer()

    def start(self, **setup):
        self.ask({"start": setup})

    def draw(self, **frame):
        out = self.tmp / "frame.png"
        pins = self.ask({"draw": {"ms": 0, "trailMs": 0, "routes": [], "cones": [], **frame},
                         "out": str(out)})["pins"]
        return Image.open(out).convert("RGB"), pins

    def close(self):
        self.p.stdin.close()
        self.p.wait(20)
        shutil.rmtree(self.tmp)


_page = None


def page():
    global _page
    _page = _page or Stage3D()
    return _page


# ---------------------------------------------------------------- drawing, as in the other guides


def font(size, bold=False):
    return ImageFont.truetype(FONT_BOLD if bold else FONT, size * SS)


class Canvas:
    def __init__(self, w=W, h=H):
        self.im = Image.new("RGB", (w * SS, h * SS), BG)
        self.d = ImageDraw.Draw(self.im, "RGBA")

    def circle(self, c, r, fill=None, outline=None, width=0):
        x, y = c[0] * SS, c[1] * SS
        self.d.ellipse([x - r * SS, y - r * SS, x + r * SS, y + r * SS], fill=fill, outline=outline,
                       width=int(width * SS) if width else 0)

    def line(self, a, b, color, width=2):
        self.d.line([a[0] * SS, a[1] * SS, b[0] * SS, b[1] * SS], fill=color, width=int(width * SS))

    def text(self, xy, s, size=15, color=INK, bold=False, anchor="la"):
        self.d.text((xy[0] * SS, xy[1] * SS), s, font=font(size, bold), fill=color, anchor=anchor)

    def text_w(self, s, size=15, bold=False):
        return self.d.textlength(s, font=font(size, bold)) / SS

    def chip(self, xy, s, color=INK, fill=(0, 0, 0, 170), size=12, within=None):
        w = self.text_w(s, size, True)
        x, y = xy[0] - w / 2 - 7, xy[1]
        if within:
            x = min(max(x, within[0] + 4), within[1] - w - 18)
        self.d.rounded_rectangle([x * SS, (y - 10) * SS, (x + w + 14) * SS, (y + 10) * SS],
                                 radius=5 * SS, fill=fill)
        self.text((x + 7, y), s, size, color, True, "lm")

    def pin(self, c, n, color, r=10):
        self.circle(c, r, fill=(14, 13, 12, 235), outline=color, width=2)
        self.text(c, str(n), 12 if r >= 10 else 10, color, True, "mm")

    def done(self):
        return self.im.resize((self.im.width // SS, self.im.height // SS), Image.LANCZOS)


def header(cv, title, subtitle):
    cv.d.rectangle([0, 0, cv.im.width, VIEW[1] * SS], fill=BG)
    cv.text((28, 18), title, 24, INK, True)
    cv.text((28, 54), subtitle, 15, INK_2)


def panel(cv, title, unit, rows):
    """The list beside the picture: number, colour, name, what is under it, value, lit."""
    x, y = 706, 98
    cv.text((x, y), title, 13, INK_2, True)
    cv.text((W - 16, y), unit, 12, INK_3, False, "ra")
    y += 30
    step = min(62, 400 / max(1, len(rows)))
    for n, color, name, under, value, lit in rows:
        cv.pin((x + 10, y + 9), n, color if lit else INK_3)
        cv.text((x + 28, y), name, 14, INK if lit else INK_3, True)
        if value:
            cv.text((W - 16, y), value, 13, INK if lit else INK_3, True, "ra")
        for k, part in enumerate(wrap(cv, under, W - 16 - x - 28, 11)):
            cv.text((x + 28, y + 19 + 14 * k), part, 11, INK_2 if lit else INK_3)
        y += step


def wrap(cv, s, width, size):
    lines = [""]
    for word in s.split():
        longer = f"{lines[-1]} {word}".strip()
        if cv.text_w(longer, size) > width:
            lines.append(word)
        else:
            lines[-1] = longer
    return [x for x in lines if x]


def on_view(p):
    return VIEW[0] + p[0], VIEW[1] + p[1]


def inside(p, margin=12):
    return margin < p[0] < VIEW[2] - margin and margin < p[1] < VIEW[3] - margin


def apart(points, gap=19):
    """Pins moved off each other, each as little as it takes."""
    points = [list(p) for p in points]
    for _ in range(30):
        moved = False
        for i, a in enumerate(points):
            for b in points[i + 1 :]:
                dx, dy = b[0] - a[0], b[1] - a[1]
                d = math.hypot(dx, dy)
                if d < gap:
                    if d < 0.01:
                        dx, dy, d = 1, 0, 1
                    push = (gap - d) / 2 + 0.1
                    a[0] -= dx / d * push
                    a[1] -= dy / d * push
                    b[0] += dx / d * push
                    b[1] += dy / d * push
                    moved = True
        if not moved:
            break
    return points


# ---------------------------------------------------------------- scenes


def lifted(p, dz):
    return [p[0], p[1], p[2] + dz]


FEET = -24


def even(points, n):
    """n points along a line, all equally far apart on it."""
    points = np.array(points, float)
    far = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))])
    at = np.linspace(0, far[-1], n)
    return np.stack([np.interp(at, far, points[:, k]) for k in range(3)], 1)


def through_walls(line, tris):
    lo, hi = line.min(0) - 50, line.max(0) + 50
    near = tris[((tris.min(1) <= hi) & (tris.max(1) >= lo)).all(1)]
    return [[round(v) for v in a] for a, b in zip(line, line[1:]) if first_hit(near, a, b) is not None]


def drawn_line(route, tris):
    """A route as a drawn line, and how much it is rounded.

    It has the recorded way and nothing of the run: its points are even along its length,
    so a line that grows by them takes as long as any other and never stops or hurries.
    """
    run = [p[1:4] for p in route["path"]]
    length = sum(math.dist(a, b) for a, b in zip(run, run[1:]))
    n = int(length / 5) + 1
    fine, step = even(run, n), length / (n - 1)
    count = int(PLAY * FPS) * STEPS + 1
    for over in SMOOTH:
        k = int(3 * over / step)
        weights = np.exp(-0.5 * (np.arange(-k, k + 1) * step / over) ** 2)
        weights /= weights.sum()
        # Mirrored through its ends, so that those stay where they are.
        padded = np.concatenate([2 * fine[0] - fine[k:0:-1], fine, 2 * fine[-1] - fine[-2 : -k - 2 : -1]])
        line = even(np.stack([np.convolve(padded[:, i], weights, "valid") for i in range(3)], 1), count)
        if not through_walls(line, tris):
            return line.tolist(), over
    return even(run, count).tolist(), 0


def scene_routes(team, stage, title, subtitle, still=False):
    routes = [r for r in DATA["routes"] if r["team"] == team and r["stage"] == stage]
    shades = SHADES[team]
    objs = objectives(stage)
    spawns = [(n, place("targetname", t)) for n, t in SPAWNS[team, stage]
              if any(r["start"] == n for r in routes)]
    s = STAGES[stage]
    tris = model_triangles(stage, solid_only=True)
    lines = [[lifted(p, FEET + 6) for p in drawn_line(r, tris)[0]] for r in routes]
    points = [p for line in lines for p in line[::9]] + [p for _, p in objs + spawns]
    # Room for the pins all the way.
    points += [lifted(p, 120) for line in lines for p in line[::9]]
    n = int(PLAY * FPS) + 1
    frames = []
    page().start(
        width=VIEW[2], height=VIEW[3], fit=points, turn=s["turn"], slant=s["slant"], fill=0.88, cut=s["cut"],
        hidden=s["hidden"], seeThrough=s["see"], figures=1, players=[],
        pins=[lifted(p, 60) for _, p in objs] + [p for _, p in spawns]
        + [lifted(p, 10) for line in lines for p in line[::STEPS]])
    for k in ([n - 1] if still else range(n)):
        drawn = []
        for i, line in enumerate(lines):
            style = dict(color=css(shades[i]), dashed=False, arrows="none")
            drawn.append(dict(style, width=2, opacity=0.3, points=line))
            if k:
                drawn.append(dict(style, width=4, opacity=0.95, points=line[: k * STEPS + 1]))
        im, pins = page().draw(routes=drawn)
        cv = Canvas(W, VIEW[1] + VIEW[3])
        cv.im.paste(im, (VIEW[0] * SS, VIEW[1] * SS))
        first = len(objs) + len(spawns)
        ends = [pins[first + i * n + n - 1] for i in range(len(lines))]
        for (name, _), p in zip(objs, pins):
            if inside(p):
                # Over the pins that end up on it.
                half = cv.text_w(name, 12, True) / 2 + 16
                on = [y for x, y in ends if abs(x - p[0]) < half and abs(y - p[1]) < 20]
                p = (p[0], min([p[1]] + [y - 22 for y in on]))
                cv.chip(on_view(p), name, AMBER if name in PRIMARY else INK, within=(0, VIEW[2]))
        for (name, _), p in zip(spawns, pins[len(objs):]):
            if inside(p):
                x, y = on_view(p)
                name = f"{name} (start)" if name == "Command Post" else name
                cv.chip((x, min(y + 22, VIEW[1] + VIEW[3] - 14)), name, rgb(shades[0]), within=(0, VIEW[2]))
        heads = [pins[first + i * n + k] for i in range(len(lines))]
        for i, p in enumerate(apart(heads)):
            cv.pin(on_view(p), i + 1, rgb(shades[i]), 9)
        header(cv, title, subtitle)
        panel(cv, "Route", "", [
            (i + 1, rgb(shades[i]), r["name"], r["via"], "", True)
            for i, r in enumerate(routes)])
        frames.append(cv.done())
    return frames


def scene_positions(stage, title, subtitle, still=False):
    positions = [p for p in DATA["positions"] if p["stage"] == stage]
    color = SHADES["axis"][0]
    s = STAGES[stage]
    tris = model_triangles(stage, solid_only=True)
    aims = [aim(p, tris) for p in positions]
    objs = objectives(stage)
    points = [p["at"] for p in positions] + [b for _, b, _ in aims] + [p for _, p in objs]
    points += [lifted(p["at"], 220) for p in positions]
    each, sweep = 26, 11  # frames a position is on, and frames its aim takes to reach out
    n = each * len(positions) + 6
    frames = []
    page().start(
        width=VIEW[2], height=VIEW[3], fit=points, turn=s["turn"], slant=s["slant"], fill=0.86, cut=s["cut"],
        hidden=s["hidden"], seeThrough=s["see"], figures=1.9,
        players=[dict(color=color, team="beta", path=[p["at"] + [p["yaw"]]] * 2) for p in positions],
        pins=[lifted(p, 60) for _, p in objs] + [p["at"] for p in positions])
    for k in ([n - 1] if still else range(n)):
        now = min(k // each, len(positions) - 1) if k < each * len(positions) else None
        lines, cones = [], []
        for i, (eye, end, _) in enumerate(aims):
            if now is not None and i > now:
                continue
            reach = 1 if i != now else min(1, (k - i * each + 1) / sweep)
            reach = 1 - (1 - reach) ** 2
            tip = [eye[j] + (end[j] - eye[j]) * reach for j in range(3)]
            hot = now is None or i == now
            lines.append(dict(color=css(0xFBBF24 if i == now else color), width=3 if hot else 2,
                              opacity=0.95 if hot else 0.5, dashed=False, arrows="end" if hot and reach > 0.2 else "none",
                              points=[lifted(eye, -10), lifted(tip, -10)]))
            cones.append(dict(at=lifted(positions[i]["at"], FEET), yaw=positions[i]["yaw"],
                              color=css(0xFBBF24 if i == now else color), opacity=0.5))
        im, pins = page().draw(routes=lines, cones=cones)
        cv = Canvas()
        cv.im.paste(im, (VIEW[0] * SS, VIEW[1] * SS))
        for (name, _), p in zip(objs, pins):
            if inside(p):
                cv.chip(on_view(p), name, INK if name in PRIMARY else INK_3, within=(0, VIEW[2]))
        heads = [(x, y - 40) for x, y in pins[len(objs):]]
        for i, p in enumerate(apart(heads)):
            cv.pin(on_view(p), i + 1, AMBER if i == now else rgb(color), 9)
        header(cv, title, subtitle)
        cv.d.rectangle([0, (VIEW[1] + VIEW[3]) * SS, cv.im.width, cv.im.height], fill=BG)
        panel(cv, "Position", "and what it watches", [
            (i + 1, AMBER if i == now else rgb(color), p["name"], p["watches"], "", now is None or i <= now)
            for i, p in enumerate(positions)])
        cv.text((28, H - 48), "The line runs from the defender's eyes to what the crosshair is on.", 13, INK_3)
        frames.append(cv.done())
    return frames


def map_view(width, height, fit, stage=1, players=(), pins=(), **camera):
    """One picture of the map, and where its pins are on it."""
    s = STAGES[stage]
    page().start(**{**dict(width=width, height=height, fit=fit, turn=0, slant=62, fill=0.9, cut=345,
                           hidden=s["hidden"], seeThrough=s["see"], figures=1.45, players=list(players),
                           pins=list(pins)), **camera})


def still_overview():
    """The whole map with every objective and every spawn."""
    height = H - VIEW[1]
    marks = []
    for (team, stage), spawns in SPAWNS.items():
        for name, target in spawns:
            marks.append((name, stage, team, place("targetname", target)))
    objs = [(n, stage, p) for stage in STAGES for n, p in objectives(stage)]
    pins = [m[3] for m in marks] + [o[2] for o in objs]
    map_view(W, height, pins + [[-7300, -5500, 0], [2300, 2300, 0]], pins=pins, slant=66, fill=0.97)
    im, at = page().draw()
    cv = Canvas()
    cv.im.paste(im, (0, VIEW[1] * SS))
    for (name, stage, team, _), p in zip(marks, at):
        x, y = min(max(p[0], 88), W - 88), VIEW[1] + p[1]
        color = rgb(SHADES[team][0])
        cv.circle((x, y), 5, fill=color)
        cv.chip((x, y + 17), "Command Post spawn" if name == "Command Post" else f"{name}, {next(n for n, _ in objectives(stage) if n in PRIMARY)}", color, size=11)
    for (name, stage, _), p in zip(objs, at[len(marks):]):
        x, y = p[0], VIEW[1] + p[1]
        first = name in PRIMARY
        cv.chip((x, y - 19), name, AMBER if first else INK, size=13 if first else 11)
    # Dots last, so no label hides one.
    for (name, stage, _), p in zip(objs, at[len(marks):]):
        x, y = p[0], VIEW[1] + p[1]
        first = name in PRIMARY
        cv.circle((x, y), 6 if first else 5, fill=AMBER if first else (14, 13, 12, 235), outline=AMBER if first else INK, width=2)
    header(cv, "Trainyard", "Every objective and every spawn.")
    x = W - 28
    for s, color, full in (("Axis spawn", rgb(SHADES["axis"][0]), True), ("Allied spawn", rgb(SHADES["allies"][0]), True),
                           ("Secondary objective", INK, False), ("Primary objective", AMBER, True)):
        x -= cv.text_w(s, 13)
        cv.text((x, 36), s, 13, color, anchor="lm")
        cv.circle((x - 12, 36), 5, fill=color if full else (14, 13, 12, 235), outline=color, width=2)
        x -= 36
    save_png("overview", cv.done())


def still_thumbnail():
    """Both teams' ways to the helipad, kept to the right for the card's fade."""
    w, h = W, 480
    routes = [r for r in DATA["routes"] if r["stage"] == 3]
    shades = {t: iter(SHADES[t]) for t in SHADES}
    lines, players = [], []
    for r in routes:
        color = next(shades[r["team"]])
        path = [p[1:4] + [p[5]] for p in r["path"]]
        players.append(dict(color=color, team=SIDE[r["team"]], path=[path[-1]] * 2))
        lines.append(dict(color=css(color), width=5, opacity=0.95, dashed=False, arrows="none",
                          points=[lifted(p, FEET + 6) for p in path[::2]]))
    points = [p for line in lines for p in line["points"][::4]]
    # Room on the left, under the title.
    x0, x1 = min(p[0] for p in points), max(p[0] for p in points)
    points.append([x0 - (x1 - x0) * 0.3, points[0][1], 0])
    map_view(w, h, points, stage=3, players=players, cut=215, slant=56, fill=1.0, figures=1.9)
    im, _ = page().draw(routes=lines)
    save_png("thumbnail", im.resize((w, h), Image.LANCZOS))


def save_png(name, im):
    im.save(OUT / f"{name}.png", optimize=True)
    print(f"{name}.png: {(OUT / f'{name}.png').stat().st_size / 1e6:.2f} MB")


def check():
    """Every route starts on its spawn, and none goes through the model."""
    bad = 0
    tris = {s: model_triangles(s, solid_only=True) for s in STAGES}
    for r in DATA["routes"]:
        target = next(t for n, t in SPAWNS[r["team"], r["stage"]] if n == r["start"])
        near = min(math.dist(r["path"][0][1:3], p[:2]) for p in spawn_points(target))
        t, walls = tris[r["stage"]], []
        path = [p[1:4] for p in r["path"]]
        box = t[((t.min(1) <= np.max(path, 0) + 50) & (t.max(1) >= np.min(path, 0) - 50)).all(1)]
        for a, b in zip(path, path[1:]):
            if math.dist(a, b) > 0.5 and first_hit(box, a, b) is not None:
                walls.append([round(v) for v in a])
        air = sum(first_hit(box, p, lifted(p, -200)) is None for p in path[::5])
        line, over = drawn_line(r, t)
        bad += near > 80 or bool(walls) or not over
        print(f"{r['team']:6} {r['stage']} {r['name']:17} starts {near:3.0f} from a spawn point, "
              f"{len(walls)} walls {walls[:3]}, {air} places without a floor, "
              f"drawn rounded over {over}")
    for p in DATA["positions"]:
        _, end, far = aim(p, tris[p["stage"]])
        print(f"position {p['stage']} {p['name']:28} aims {far:5.0f} units, at {[round(v) for v in end]}")
    print("something to look at" if bad else "all well")


def write_gif(name, frames, hold_last=2.5):
    with tempfile.TemporaryDirectory(prefix="trainyard-") as tmp:
        tmp = Path(tmp)
        frames = frames + [frames[-1]] * int(hold_last * FPS)
        for i, f in enumerate(frames):
            f.save(tmp / f"{i:05d}.png", compress_level=1)
        out = OUT / f"{name}.gif"
        subprocess.run(
            ["nice", "ffmpeg", "-loglevel", "error", "-y", "-framerate", str(FPS), "-i", str(tmp / "%05d.png"),
             "-filter_complex",
             "[0:v]split[a][b];[a]palettegen=max_colors=192:stats_mode=full[p];"
             "[b][p]paletteuse=dither=none:diff_mode=rectangle",
             "-loop", "0", str(out)], check=True)
        print(f"{out.name}: {out.stat().st_size / 1e6:.2f} MB, {len(frames) / FPS:.1f} s", flush=True)


SCENES = {
    "allies-1": lambda st: scene_routes("allies", 1, "Allies: Track Switch",
                                        "From the Allied Spawn.", st),
    "allies-2": lambda st: scene_routes("allies", 2, "Allies: Blocker Carriage",
                                        "From the Allied Spawn on the Rail Bridge, once the flank gates are open.", st),
    "allies-3": lambda st: scene_routes("allies", 3, "Allies: Radio Beacon",
                                        "From the Allied Spawn at the crash site, and from the Command Post once built.", st),
    "axis-1": lambda st: scene_routes("axis", 1, "Axis: Track Switch",
                                      "From the Axis Spawn.", st),
    "axis-2": lambda st: scene_routes("axis", 2, "Axis: Blocker Carriage",
                                      "From the Axis Spawn.", st),
    "axis-3": lambda st: scene_routes("axis", 3, "Axis: Radio Beacon",
                                      "From the Axis Spawn.", st),
    "defence-1": lambda st: scene_positions(1, "Axis defence: Track Switch",
                                            "Possible positions, and where each one aims.", st),
    "defence-2": lambda st: scene_positions(2, "Axis defence: Blocker Carriage",
                                            "Possible positions, and where each one aims.", st),
    "defence-3": lambda st: scene_positions(3, "Axis defence: Radio Beacon",
                                            "Possible positions, and where each one aims.", st),
}


STILLS = {"overview": still_overview, "thumbnail": still_thumbnail}


def main():
    args = sys.argv[1:]
    still = "--still" in args
    names = [a for a in args if a != "--still"] or [*STILLS, *SCENES]
    if names == ["check"]:
        return check()
    OUT.mkdir(exist_ok=True)
    try:
        for name in names:
            if name in STILLS:
                STILLS[name]()
                continue
            frames = SCENES[name](still)
            if still:
                to = Path(tempfile.gettempdir()) / f"trainyard-{name}.png"
                frames[-1].save(to)
                print(to)
            else:
                write_gif(name, frames)
    finally:
        if _page:
            _page.close()


if __name__ == "__main__":
    main()
