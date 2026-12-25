#!/usr/bin/env python3
"""Screenshots of a map in the game itself, with the game's default settings.

    python3 tools/ingame.py trainyard --offscreen --pk3 build/trainyard/trainyard.pk3
    python3 tools/ingame.py trainyard --etl ~/Games/ETLegacy-dev
    python3 tools/ingame.py trainyard --pk3 build/trainyard/trainyard.pk3 --only south_canal,gas_works
    python3 tools/ingame.py supply bremen_b3 radar --etl ~/Games/ETLegacy-dev

Software renders colour surfaces by material; only the
game shows the textures, the sky, the water and the lightmaps as a player sees
them. This runs the ET: Legacy client of an install headless in Docker (Xvfb
with Mesa's llvmpipe, tools/ingame/Dockerfile, built on first use), so no
window ever opens and no GPU is needed.

The client gets a fresh homepath and a basepath holding only the retail paks,
the map's pk3 and the mod: none of the install's own cfgs, so the settings are
the game's defaults plus the recommended preset a fresh install runs
(preset_high.cfg), with the HUD and crosshair hidden and cg_fov 90. The map
loads with devmap; the client stays a spectator and setviewpos moves it to
each view, so there is no limbo menu or spawn to wait for.

Views are read from views/<map>.json:

    {"views": [{"name": "flag", "x": 0, "y": 0, "z": 120, "yaw": 90, "pitch": 10}]}

x y z is the eye, yaw 0 looks east and 90 north, pitch is degrees down (the
game's sign). /viewpos in game prints where you stand, and the client's log
holds the viewpos of every shot. Shots go to build/ingame/<map>/<view>.jpg
with a contact sheet, sheet.jpg, beside them; the client's log is kept there
too. A missing shot fails the run. A map takes about 20 s.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
DOCKER_DIR = ROOT / "tools" / "ingame"
VIEWS_DIR = ROOT / "views"
OUT_DIR = ROOT / "build" / "ingame"
NAME = re.compile(r"^[A-Za-z0-9_-]+$")

# Frames, not seconds: wait counts client frames, which take as long as
# llvmpipe needs. The first covers the map's first snapshots after cgame
# starts; the second lets a teleport reach the view before it is shot.
SETTLE_FRAMES = 150
VIEW_FRAMES = 20

# Printed into the log, so a run shows the settings it was shot with.
REPORTED_CVARS = ("r_fastsky", "r_gamma", "r_intensity", "r_mapoverbrightbits", "r_overbrightbits",
                  "r_picmip", "r_ext_multisample", "cg_fov", "cg_draw2d")


def image_tag():
    digest = hashlib.sha256()
    for name in ("Dockerfile", "shoot.sh"):
        digest.update((DOCKER_DIR / name).read_bytes())
    return f"trainyard-ingame:{digest.hexdigest()[:12]}"


def ensure_image(tag):
    found = subprocess.run(["docker", "image", "inspect", tag], capture_output=True)
    if found.returncode == 0:
        return
    print(f"building {tag}", flush=True)
    subprocess.run(["docker", "build", "-t", tag, str(DOCKER_DIR)], check=True)


def find_pk3(etmain, map_name):
    """The pk3 in etmain holding maps/<map>.bsp, <map>.pk3 first."""
    member = f"maps/{map_name}.bsp"
    named = etmain / f"{map_name}.pk3"
    candidates = [named] if named.exists() else []
    candidates += sorted(p for p in etmain.glob("*.pk3") if p != named)
    for pk3 in candidates:
        with zipfile.ZipFile(pk3) as z:
            if any(n.lower() == member for n in z.namelist()):
                return pk3
    sys.exit(f"no pk3 in {etmain} holds {member}")


def load_views(path):
    views = json.loads(path.read_text())["views"]
    for v in views:
        if not NAME.match(v["name"]):
            sys.exit(f"{path}: view name {v['name']!r} is not a plain name")
    names = [v["name"] for v in views]
    if len(set(names)) != len(names):
        sys.exit(f"{path}: view names repeat")
    return views


def write_cfgs(home, map_name, views):
    cfg = home / "legacy" / "ingame"
    cfg.mkdir(parents=True)
    # cgame runs autoexec_devmap_<map>.cfg as it starts on a devmap. The
    # shots run once, should cgame start again.
    (cfg / "settings.cfg").write_text(
        "set cg_draw2d 0\n"
        "set cg_drawCrosshair -1\n"
        "set cg_fov 90\n"
        "set con_notifytime 0\n"
        'set ingame_go "exec ingame/shots.cfg"\n'
    )
    (home / "legacy" / f"autoexec_devmap_{map_name}.cfg").write_text("vstr ingame_go\n")
    lines = ['set ingame_go ""', f"wait {SETTLE_FRAMES}", *REPORTED_CVARS]
    for v in views:
        lines += [
            f"setviewpos {v['x']} {v['y']} {v['z']} {v.get('pitch', 0)} {v['yaw']} 0 1",
            f"wait {VIEW_FRAMES}",
            "viewpos",
            f"screenshotJPEG {v['name']}",
        ]
    lines += ["wait 5", "quit"]
    (cfg / "shots.cfg").write_text("\n".join(lines) + "\n")


def contact_sheet(shots, out, columns=3, width=640):
    thumbs = []
    for name, path in shots:
        im = Image.open(path).convert("RGB")
        thumbs.append((name, im.resize((width, round(im.height * width / im.width)))))
    th = thumbs[0][1].height
    label = 34
    rows = -(-len(thumbs) // columns)
    sheet = Image.new("RGB", (columns * width, rows * (th + label)), (24, 24, 24))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=22)
    for i, (name, im) in enumerate(thumbs):
        x, y = (i % columns) * width, (i // columns) * (th + label)
        sheet.paste(im, (x, y))
        draw.text((x + 8, y + th + 5), name, fill=(235, 235, 235), font=font)
    sheet.save(out, quality=88)


def game_command(etl, base, home, pk3):
    """Populate an empty base with just this map, the retail assets and Legacy."""
    client = etl / "etl.x86_64"
    paks = [etl / "etmain" / f"pak{i}.pk3" for i in range(3)]
    legacy = etl / "legacy"
    for path in [client, pk3, *paks]:
        if not path.is_file():
            raise SystemExit(f"Missing {path}")
    if not any(legacy.glob("*.pk3")):
        raise SystemExit(f"Missing Legacy mod in {legacy}")
    (base / "etmain").mkdir()
    (base / "legacy").mkdir()
    # The offscreen client keeps its own copy even if the generator rebuilds.
    shutil.copyfile(pk3, base / "etmain" / pk3.name)
    for path in paks:
        (base / "etmain" / path.name).symlink_to(path)
    for path in [*legacy.glob("*.pk3"), *legacy.glob("*.so")]:
        (base / "legacy" / path.name).symlink_to(path)
    home.mkdir(exist_ok=True, parents=True)
    return [str(client), "+set", "fs_basepath", str(base), "+set", "fs_homepath", str(home),
            "+set", "fs_game", "legacy", "+set", "com_introPlayed", "1",
            "+set", "net_ip", "127.0.0.1", "+set", "sv_maxclients", "12"]


def offscreen(map_name, etl, home, pk3, size, timeout):
    """Software OpenGL in SDL's offscreen driver, without a display server."""
    width, height = size.split("x")
    with tempfile.TemporaryDirectory(dir=home) as directory:
        base = Path(directory)
        env = dict(os.environ, HOME=directory, SDL_VIDEODRIVER="offscreen", SDL_VIDEO_DRIVER="offscreen",
                   SDL_AUDIODRIVER="dummy", LIBGL_ALWAYS_SOFTWARE="1", EGL_PLATFORM="surfaceless")
        for key in ("DISPLAY", "WAYLAND_DISPLAY"):
            env.pop(key, None)
        command = game_command(etl, base, home, pk3)
        # Relative mouse mode is unsupported by the offscreen driver.
        for key, value in [("in_mouse", "0"), ("com_recommendedSet", "1"), ("com_ignorecrash", "1"),
                           ("r_mode", "-1"), ("r_customwidth", width), ("r_customheight", height),
                           ("r_fullscreen", "0"), ("r_ignorehwgamma", "1")]:
            command.extend(["+set", key, value])
        command.extend(["+exec", "preset_high.cfg", "+exec", "ingame/settings.cfg", "+vid_restart",
                        "+devmap", map_name])
        with (home / "client.log").open("w") as log:
            return subprocess.run(command, cwd=base, env=env, timeout=timeout,
                                  stdout=log, stderr=subprocess.STDOUT)


def generate_tracemap(etl, pk3):
    """Ask the local client for the compiled map's sky and ground masks."""
    name = pk3.stem
    with tempfile.TemporaryDirectory(dir=pk3.parent) as directory:
        home = Path(directory)
        write_cfgs(home, name, [])
        (home / "legacy/ingame/shots.cfg").write_text(
            'set ingame_go ""\nwait 120\nset developer 1\nwait 30\ngeneratetracemap\nwait 60\nquit\n'
        )
        result = offscreen(name, etl, home, pk3, "800x600", 180)
        trace = home / "legacy/maps" / f"{name}_tracemap.tga"
        if result.returncode or not trace.is_file():
            log = pk3.parent / "tracemap.log"
            shutil.copyfile(home / "client.log", log)
            raise SystemExit(f"Tracemap generation failed, see {log}")
        return trace.read_bytes()


def shoot(map_name, args, tag):
    views_file = args.views or VIEWS_DIR / f"{map_name}.json"
    views = load_views(views_file)
    names = [v["name"] for v in views]
    if args.only:
        unknown = set(args.only) - set(names)
        if unknown:
            sys.exit(f"{views_file}: no view named {', '.join(sorted(unknown))}")
        views = [v for v in views if v["name"] in args.only]
    etl = args.etl.expanduser().resolve()
    pk3 = args.pk3.resolve() if args.pk3 else find_pk3(etl / "etmain", map_name)
    out = OUT_DIR / map_name
    home = out / "home"
    if home.exists():
        shutil.rmtree(home)
    home.mkdir(parents=True)
    # Shots of views no longer in the file would pass for current ones.
    for old in out.glob("*.jpg"):
        if old.stem not in names and old.name != "sheet.jpg":
            old.unlink()
    write_cfgs(home, map_name, views)

    print(f"{map_name}: {len(views)} views from {pk3}", flush=True)
    started = time.monotonic()
    if args.offscreen:
        run = offscreen(map_name, etl, home, pk3, args.size, args.timeout)
    else:
        run = subprocess.run([
            "docker", "run", "--rm", "--user", f"{os.getuid()}:{os.getgid()}",
            "-v", f"{etl}:/game:ro",
            "-v", f"{pk3}:/map/{pk3.name}:ro",
            "-v", f"{home}:/shots",
            tag, map_name, args.size, f"{args.timeout}s",
        ])
    took = time.monotonic() - started

    log = home / "client.log"
    if log.exists():
        shutil.copy(log, out / "client.log")
    missing = []
    for v in views:
        shot = home / "legacy" / "screenshots" / f"{v['name']}.jpg"
        if shot.exists():
            shutil.move(shot, out / f"{v['name']}.jpg")
        else:
            missing.append(v["name"])
    if missing:
        tail = log.read_text(errors="replace").splitlines()[-30:] if log.exists() else []
        print("\n".join(tail), file=sys.stderr)
        sys.exit(f"{map_name}: no shot of {', '.join(missing)} (client exit {run.returncode}); log in {out / 'client.log'}")
    shutil.rmtree(home)
    # The sheet holds every view shot so far, so a run with --only updates it.
    shots = [(n, out / f"{n}.jpg") for n in names if (out / f"{n}.jpg").exists()]
    contact_sheet(shots, out / "sheet.jpg")
    print(f"{map_name}: {len(views)} shots in {took:.0f} s, sheet {out / 'sheet.jpg'}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("maps", nargs="+", help="map names, as devmap takes them")
    parser.add_argument("--etl", type=Path, default=Path("~/Games/ETLegacy-dev"), help="the ET: Legacy install")
    parser.add_argument("--pk3", type=Path, help="the map's pk3, instead of looking in the install's etmain")
    parser.add_argument("--views", type=Path, help="the views file, instead of views/<map>.json")
    parser.add_argument("--only", type=lambda s: s.split(","), help="shoot only these views (comma separated)")
    parser.add_argument("--size", default="1920x1080")
    parser.add_argument("--timeout", type=int, default=900, help="seconds before the client is given up on")
    parser.add_argument("--offscreen", action="store_true", help="use local SDL offscreen and Mesa without Docker")
    args = parser.parse_args()
    if len(args.maps) > 1 and (args.pk3 or args.views):
        sys.exit("--pk3 and --views take one map")
    tag = image_tag()
    if not args.offscreen:
        ensure_image(tag)
    for map_name in args.maps:
        shoot(map_name, args, tag)


if __name__ == "__main__":
    main()
