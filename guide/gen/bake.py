#!/usr/bin/env python3
"""
Bakes trainyard's 3D model for gibhub into../model.

    python3 -I gen/bake.py # from the map's latest build
    python3 -I gen/bake.py path/to/trainyard.pk3 # from another one

It runs gibhub's own bake (api/internal/mapmesh, through cmd/bake-map-file), so the
model is the one the timelapse and the spam maps stand on: trainyard.mesh and
trainyard.jpg are what cmd/bake-map would store in the maps table. trainyard.json
lists its parts and says which pk3 it came from.
"""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "model"
REPO = HERE.parent.parent
PK3 = REPO / "build/trainyard/trainyard.pk3"
API = Path(os.environ.get("GIBHUB", REPO.parent / "gibhub")) / "api"
ETMAIN = Path.home() / "Games/ETLegacy/etmain"
MAP = "trainyard"


def main():
    pk3 = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else PK3
    OUT.mkdir(exist_ok=True)
    subprocess.run(
        ["nice", "go", "run", "./cmd/bake-map-file", "-etmain", ETMAIN,
         "-configs", HERE / "configs", "-pk3", pk3, "-out", OUT, MAP],
        cwd=API, check=True,
    )
    for f in OUT.iterdir():
        f.chmod(0o644)
    about = OUT / f"{MAP}.json"
    data = json.loads(about.read_text())
    data = {"pk3": hashlib.sha256(pk3.read_bytes()).hexdigest(), **data}
    about.write_text(json.dumps(data, indent=2) + "\n")


if __name__ == "__main__":
    main()
