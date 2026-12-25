#!/usr/bin/env python3
"""
Reads the routes and defence positions out of the recordings into routes.json, which
every picture is drawn from: the recordings themselves are not needed again.

    python3 -I gen/extract.py <chat.json> <tracks.json> [<chat.json> <tracks.json>...]

Chat is UDT_json's (-a=m), tracks are UDT_tracks' (-r=1), in the order they were
recorded. "route start" and "route end" mark a route, "reset" throws the running one
away, "pos" or "here" marks a position, with the view it is held at. The names below go
with them in order, so a new recording needs its own.
"""

import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TICK = 50
# Standing about at a start or an end is left out: nearer than this to it.
STILL = 40

# team, stage, start, name, the way
ROUTES = [
    ("allies", 1, "Allied Spawn", "MG House", "Workshop, Canal Corridor, MG House, MG"),
    ("allies", 1, "Allied Spawn", "Canal", "South Canal, under the switch, Rail Bridge"),
    ("allies", 1, "Allied Spawn", "Signal House", "South Canal, Signal House, East Tracks"),
    ("allies", 2, "Allied Spawn", "Factory", "Backyard, Factory, MG Room"),
    ("allies", 2, "Allied Spawn", "Train Wash", "Low Road, Substation"),
    ("allies", 2, "Allied Spawn", "Side Gate", "Low Road, Courtyard, Alley, Arch"),
    ("allies", 3, "Allied Spawn", "White Building", "Broken Building, Balcony, Warehouse"),
    ("allies", 3, "Allied Spawn", "Canal Locks", "Canal Locks, Basin, Towpath"),
    ("allies", 3, "Command Post", "MG Courtyard", "MG Courtyard, Basin, Towpath"),
    ("allies", 3, "Command Post", "Bridge", "MG Building, Bridge Yard, Bridge"),
    ("allies", 3, "Command Post", "Dark Shops", "Dark Shops, Basin, Towpath"),
    ("axis", 1, "Axis Spawn", "MG House", "Gas Tower, Rail Bridge"),
    ("axis", 1, "Axis Spawn", "Canal", "Canal, below the switch"),
    ("axis", 1, "Axis Spawn", "Signal House", "East Gate, East Tracks"),
    ("axis", 2, "Axis Spawn", "Factory", "West Stairs, Factory, MG Room"),
    ("axis", 2, "Axis Spawn", "Train Wash", "West Tracks, Carriage, Train Wash"),
    ("axis", 2, "Axis Spawn", "Courtyard", "West Tracks, Arch, Alley, Courtyard"),
    ("axis", 3, "Axis Spawn", "Warehouse Stairs", "Tower Lobby, Helipad, Warehouse Stairs"),
    ("axis", 3, "Axis Spawn", "Under the Bridge", "Lower Canal, Under the Bridge, Basin"),
    ("axis", 3, "Axis Spawn", "Back Alley", "Back Alley, Bridge Yard, MG Building"),
    ("axis", 3, "Axis Spawn", "Tower Lobby", "Tower Lobby, Helipad, Bridge"),
    ("axis", 3, "Axis Spawn", "Lower Canal", "Canal Bank, Lower Canal, Bridge"),
]
# stage, name, what it watches
POSITIONS = [
    (1, "Signal House", "The ground beside the house"),
    (1, "East Tracks", "South Canal, past the Signal House"),
    (1, "East Gate", "Along East Tracks"),
    (1, "MG, west", "The way in from MG House"),
    (1, "MG, south-east", "Canal Corridor"),
    (1, "MG, north-east", "Across the South Canal"),
    (1, "Below the switch, east", "South Canal"),
    (1, "Below the switch, west", "South Canal"),
    (2, "Courtyard", "The Side Gate"),
    (2, "Railworks Stairwell", "The Courtyard and the Side Gate"),
    (2, "Arch", "Past the Train Wash to the Substation"),
    (2, "Train Wash", "The Substation and the Low Road"),
    (2, "MG Room", "The Backyard"),
    (3, "Bridge", "The Basin"),
    (3, "Lower Canal", "Over the Helipad to the Warehouse"),
    (3, "Warehouse Stairs", "The Warehouse, up to the Balcony"),
    (3, "Under the Bridge", "The Basin"),
    (3, "MG Building", "The Basin"),
]


def view(sample):
    """ms, x, y, z, pitch, yaw"""
    return [sample[0], *(round(v, 1) for v in sample[1:4]), round(sample[7], 1), round(sample[8], 1)]


def read(chat, tracks):
    samples = json.loads(Path(tracks).read_text())["client_v1"]["samples"]
    start, routes, positions = None, [], []
    for m in json.loads(Path(chat).read_text())["chat"]:
        text, at = m["cleanMessage"].strip().lower(), m["serverTime"]
        if text == "route start":
            start = at
        elif text == "reset":
            print(f"left out: the route reset after {(at - start) / 1000:.1f} s")
            start = None
        elif text == "route end" and start is not None:
            routes.append(trimmed([view(s) for s in samples if start <= s[0] <= at]))
            start = None
        elif text in ("pos", "here"):
            positions.append(view(min(samples, key=lambda s: abs(s[0] - at)))[1:])
    return routes, positions


def trimmed(path):
    first = next(i for i, p in enumerate(path) if math.dist(p[1:4], path[0][1:4]) > STILL)
    last = max(i for i, p in enumerate(path) if math.dist(p[1:4], path[-1][1:4]) > STILL)
    path = path[max(0, first - 4) : last + 5]
    t0 = path[0][0]
    return [[p[0] - t0, *p[1:]] for p in path if (p[0] - t0) % TICK == 0]


def main():
    routes, positions = [], []
    for chat, tracks in zip(sys.argv[1::2], sys.argv[2::2]):
        r, p = read(chat, tracks)
        routes += r
        positions += p
    if (len(routes), len(positions)) != (len(ROUTES), len(POSITIONS)):
        sys.exit(f"{len(routes)} routes and {len(positions)} positions, named {len(ROUTES)} and {len(POSITIONS)}")
    out = {
        "routes": [
            dict(team=t, stage=s, start=a, name=n, via=v, ms=p[-1][0], path=p)
            for (t, s, a, n, v), p in zip(ROUTES, routes)
        ],
        "positions": [
            dict(team="axis", stage=s, name=n, watches=w, at=p[:3], pitch=p[3], yaw=p[4])
            for (s, n, w), p in zip(POSITIONS, positions)
        ],
    }
    (HERE / "routes.json").write_text(json.dumps(out, separators=(",", ":")).replace('{"team"', '\n{"team"') + "\n")
    for r in out["routes"]:
        d = sum(math.dist(a[1:4], b[1:4]) for a, b in zip(r["path"], r["path"][1:]))
        print(f"{r['team']:6} {r['stage']} {r['name']:18} {r['ms'] / 1000:5.1f} s {d:6.0f} units")


if __name__ == "__main__":
    main()
