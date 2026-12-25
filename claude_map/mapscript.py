"""What a map's script does to its entities as the round starts.

Map scripts hide and show brush entities with setstate; the ones a spawn
event hides are not there when play begins, whatever the BSP says. Only the
spawn events are read: what later triggers change is a route's stage, which
the caller states.
"""

import re
import zipfile
from pathlib import Path

_COMMENTS = re.compile(r"//[^\n]*|/\*.*?\*/", re.S)
_TOKENS = re.compile(r"\{|\}|[^\n{}]+")


def spawn_lines(text):
    """The lines of every spawn event, the part of a script that runs as the round starts."""
    depth = 0
    in_spawn = False
    header = ""
    for tok in _TOKENS.findall(_COMMENTS.sub("", text)):
        if tok == "{":
            depth += 1
            if depth == 2:
                in_spawn = header.split()[:1] == ["spawn"]
        elif tok == "}":
            depth -= 1
            if depth < 2:
                in_spawn = False
        elif tok.strip():
            header = tok.strip()
            if in_spawn:
                yield header


def spawn_states(text):
    """Name to 'invisible', 'default' or 'underconstruction', as spawn events leave it."""
    states = {}
    for line in spawn_lines(text):
        words = line.split()
        if words[0].lower() == "setstate" and len(words) >= 3:
            states[words[1]] = words[2].lower()
    return states


def autospawns(text):
    """Team to the spawn description setautospawn gives it as the round starts."""
    out = {}
    for line in spawn_lines(text):
        m = re.match(r'setautospawn\s+"([^"]*)"\s+(\d)', line, re.I)
        if m:
            out[("axis", "allies")[int(m.group(2))]] = m.group(1)
    return out


def defending_team(text):
    """The stopwatch defenders from wm_set_defending_team, or None."""
    m = re.search(r"wm_set_defending_team\s+(\d)", _COMMENTS.sub("", text))
    return None if m is None else ("axis", "allies")[int(m.group(1))]


def find(path, map_name):
    """The map's script: beside a.bsp, inside its pk3, or in a sibling pk3.

    The game reads pk3s in name order and a later one wins, so siblings are
    searched last first (radar's script lives in pak0.pk3, not radar.pk3).
    """
    path = Path(path)
    member = f"maps/{map_name}.script"
    if path.suffix.lower() != ".pk3":
        loose = path.with_suffix(".script")
        return loose.read_text("latin-1") if loose.exists() else None
    for pk3 in [path] + sorted(path.parent.glob("*.pk3"), reverse=True):
        with zipfile.ZipFile(pk3) as z:
            names = {n.lower(): n for n in z.namelist()}
            if member.lower() in names:
                return z.read(names[member.lower()]).decode("latin-1")
    return None
