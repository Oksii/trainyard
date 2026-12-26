"""Entities and mapscript pieces the layout builds its objectives from, and the
arena file. Team numbers in script actions are 0 for Axis and 1 for Allies.
"""

from math import cos, radians, sin

from .mapfile import Entity, origin

DYNAMITE_ICON = "gfx/limbo/cm_dynamite"
GATE_SOUND = "sound/movers/misc/garage_door_start_01.wav"


def start_block(team, targetname, centre, ahead, facing, across, deep, aside, back, height, active=False):
    """A start's places as one block without gaps: `across` a row, `deep` rows, `aside` and `back` units apart.
    `ahead` is the yaw the rows lie square to, `facing` where a player looks. Numbered from 1 for `setspawnpt 2 7`:
    the front row first, each from left to right (0 means none to the engine). `height` gives a place's origin height."""
    classname = "team_CTF_redspawn" if team == "axis" else "team_CTF_bluespawn"
    c, s = cos(radians(ahead)), sin(radians(ahead))
    points = []
    for row in range(deep):
        for k in range(across):
            f, left = ((deep-1)/2-row)*back, ((across-1)/2-k)*aside
            x, y = round(centre[0]+f*c-left*s), round(centre[1]+f*s+left*c)
            # 1: invulnerable on spawn; 2: live from round start.
            points.append(Entity(classname, {"origin": origin(x, y, round(height(x, y))), "angle": str(facing), "targetname": targetname,
                                             "spawnflags": "3" if active else "1", "id": str(row*across+k+1)}))
    return points


def start_marker(description, at, name, team, script=False):
    """A start as limbo lists it. The engine puts a player on the open place nearest to it, and draws its flag there."""
    # spawnflags 1: Axis own it at round start; 2: Allies do.
    keys = {"origin": origin(*map(round, at)), "description": description, "targetname": name, "spawnflags": "1" if team == "axis" else "2"}
    if script:
        keys["scriptname"] = name
    return Entity("team_WOLF_objective", keys)


def _block(name, events):
    lines = [name, "{"]
    for header, body in events:
        lines.append(f"\t{header}")
        lines.append("\t{")
        lines += [f"\t\t{line}" if line else "" for line in body]
        lines.append("\t}")
        lines.append("")
    if lines[-1] == "":
        lines.pop()
    lines.append("}")
    return "\n".join(lines)


def _status(objective, allies, axis):
    """Objective state per team: 0 open, 1 done, 2 failed."""
    return [f"wm_objective_status {objective} 1 {allies}", f"wm_objective_status {objective} 0 {axis}"]


def _main_objective(objective):
    return [f"wm_set_main_objective {objective} 0", f"wm_set_main_objective {objective} 1"]


def arena(layout):
    t = layout.texts
    return (
        "{\n"
        f'\tmap\t\t"{layout.name}"\n'
        f'\tlongname\t"{layout.title}"\n'
        '\ttype\t\t"wolfmp wolfsw"\n'
        f"\ttimelimit\t{layout.timelimit}\n"
        f"\taxisRespawnTime\t{layout.axis_respawn}\n"
        f"\talliedRespawnTime\t{layout.allied_respawn}\n"
        f'\tbriefing\t"{t.briefing}"\n'
        f'\taxiswintext\t"{t.axis_win}"\n'
        f'\talliedwintext\t"{t.allied_win}"\n'
        "}\n"
    )
