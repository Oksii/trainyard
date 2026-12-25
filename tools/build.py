"""Compile a generated.map with q3map2 and pack it: the steps shared by
tools/trainyard.py and the test rooms."""

import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

Q3MAP2_NAMES = ("q3map2_nrc", "q3map2")
Q3MAP2_HOME = "q3home"  # under build/<name>/: files only the compiler reads, such as terrain index images


def find_q3map2(given):
    if given:
        return given
    for name in Q3MAP2_NAMES:
        path = shutil.which(name)
        if path:
            return path
    sys.exit("q3map2 not found: install NetRadiant-custom or pass --q3map2")


def q3map2_outputs(out, name):
    """What q3map2 writes beside the BSP for shaders with their own lightmap
    size (radar's terrain): the shaders it derives, naming its external lightmaps."""
    return [out / "scripts" / f"q3map2_{name}.shader", *sorted((out / "maps" / name).glob("lm_*.tga"))]


def compile_map(q3map2, etl, map_path, full_vis=True, light_args=()):
    # A build without terrain must not ship the last build's lightmaps.
    for stale in q3map2_outputs(map_path.parent.parent, map_path.stem):
        stale.unlink(missing_ok=True)
    home = map_path.parent.parent / Q3MAP2_HOME
    base = [q3map2, "-game", "et", "-fs_basepath", str(etl), "-fs_homepath", str(home)]
    vis = ["-vis", "-saveprt"] if full_vis else ["-vis", "-saveprt", "-fast"]
    light = ["-light", "-fast", "-samples", "3", "-bounce", "2", *light_args]
    for stage in (["-meta"], vis, light):
        print(f"== q3map2 {' '.join(stage)}", flush=True)
        result = subprocess.run([*base, *stage, str(map_path)], capture_output=True, text=True)
        log = result.stdout + result.stderr
        (map_path.parent / f"{stage[0].lstrip('-')}.log").write_text(log)
        if result.returncode != 0:
            print(log[-4000:])
            sys.exit(f"q3map2 {stage[0]} failed")
        if re.search(r"\*+ leaked \*+", log, re.I):
            sys.exit(f"map leaked: see {map_path.with_suffix('.lin')}")


def pack(layout, out):
    """The pk3: what ET loads for the map, under the paths it looks for them."""
    pk3 = out / f"{layout.name}.pk3"
    files = [
        f"maps/{layout.name}.bsp",
        f"maps/{layout.name}.script",
        f"maps/{layout.name}.objdata",
        f"scripts/{layout.name}.arena",
        f"scripts/{layout.name}.shader",
        f"levelshots/{layout.name}_cc.tga",
        *([f"levelshots/{layout.name}.tga"] if (out / f"levelshots/{layout.name}.tga").exists() else []),
        *[str(f.relative_to(out)) for f in q3map2_outputs(out, layout.name) if f.exists()],
    ]
    with zipfile.ZipFile(pk3, "w", zipfile.ZIP_DEFLATED) as z:
        for name in files:
            z.write(out / name, name)
    return pk3
