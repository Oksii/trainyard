"""Entities and mapscript pieces the layout builds its objectives from, and the
arena file. Team numbers in script actions are 0 for Axis and 1 for Allies.
"""

from .mapfile import Entity, origin

DYNAMITE_ICON = "gfx/limbo/cm_dynamite"
GATE_SOUND = "sound/movers/misc/garage_door_start_01.wav"


def _spawn_points(group, targetname, active):
    """Points on a 64-unit grid inside the group's rect, spread over it."""
    classname = "team_CTF_redspawn" if group.team == "axis" else "team_CTF_bluespawn"
    x0, y0, x1, y1 = group.rect
    cols, rows = max(1, (x1 - x0) // 64), max(1, (y1 - y0) // 64)
    cells = [(i, j) for j in range(rows) for i in range(cols)]
    if len(cells) < group.count:
        raise ValueError(f"spawn rect {group.rect} holds {len(cells)} points, not {group.count}")
    step = len(cells) / group.count
    points = []
    for k in range(group.count):
        i, j = cells[int(k * step)]
        x = x0 + (x1 - x0) * (i + 0.5) / cols
        y = y0 + (y1 - y0) * (j + 0.5) / rows
        keys = {"origin": origin(round(x), round(y), group.floor + 32), "angle": str(group.facing), "targetname": targetname}
        # 1: invulnerable on spawn; 2: live from round start.
        keys["spawnflags"] = "3" if active else "1"
        points.append(Entity(classname, keys))
    return points


def _wobj(spawn, name, team, script=False):
    # spawnflags 1: Axis own it at round start; 2: Allies do.
    keys = {"origin": origin(*spawn.marker_pos()), "description": spawn.name, "targetname": name, "spawnflags": "1" if team == "axis" else "2"}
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
