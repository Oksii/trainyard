"""Entities and mapscript pieces the layout builds its objectives from, and the
arena file. Team numbers in script actions are 0 for Axis and 1 for Allies.
"""

import re
from math import cos, radians, sin

from .mapfile import Entity, origin

DYNAMITE_ICON = "gfx/limbo/cm_dynamite"
# What each team sees on what every explosive destroys: the engine's own sign for class 1, smaller (tools/trainyard.py).
GRENADE_ICONS = {"axis": "gfx/limbo/ty_axisgren", "allies": "gfx/limbo/ty_alliedgren"}
# What the Axis see on what only the Allies can blow up or build: the thing itself.
DEFEND_ICONS = {what: f"gfx/limbo/ty_defend_{what}" for what in ("switch", "carriage", "beacon", "generator")}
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


# How an event reads, as in etl_base, etl_supply, etl_adlernest and etl_sp_delivery: what it remembers, models,
# objectives, settings, what it sets off, the spawns with both `setautospawn` together, what it announces with the
# voices right after, the winner. Each group has a blank line before it.
GROUPS = (("", r"(global)?accum \d+ set "), ("", None), ("// Objectives", "wm_(objective_status|set_main_objective|number_of_objectives) "),
          ("// Spawns", None), ("", "setstate "), ("", "(setchargetimefactor|sethqstatus|setdamagable|constructible_[a-z]+) "),
          ("", "(trigger|alertentity) "), ("", "wm_(announce|teamvoiceannounce|addteamvoiceannounce|removeteamvoiceannounce) "), ("", "wm_setwinner "))
READ_AS = (0, 4, 2, 5, 6, 3, 7, 8)
SAID = "wm_announce", "wm_removeteamvoiceannounce", "wm_teamvoiceannounce", "wm_addteamvoiceannounce"
SPAWNS = re.compile(r"setautospawn |globalaccum 5 trigger_if_equal 1 allies_south auto_post|(alertentity|setstate|trigger) (axis|allies)_(points|next|last|west|south|base|post|forward)\b")
VOICES = ("// *----------------------------------- vo ------------------------------------------*",
          "// *---------------------------------------------------------------------------------*")


def _group(line):
    if SPAWNS.match(line):
        return 3
    return next((i for i, (_, words) in enumerate(GROUPS) if words and re.match(words, line)), None)


def tidy(name, body):
    """The event's lines in groups. Only lines of one moment change places: a wait, a condition, a move, a sound or
    anything else not in GROUPS stays where it is, and nothing passes it. An event with comments is laid out by hand."""
    if any(line.startswith("//") for line in body):
        while body and not body[-1]:
            body = body[:-1]
        return body
    runs, depth = [[]], 0
    for line in body:
        group = None if depth or line == f"trigger {name}" or line.startswith(f"trigger {name} ") else _group(line)
        depth += line.count("{") - line.count("}")
        if group is None:
            if runs[-1] and runs[-1][-1][0] is not None:
                runs.append([])
            runs[-1].append((None, line))
        else:
            if runs[-1] and runs[-1][-1][0] is None:
                runs.append([])
            runs[-1].append((group, line))
    out = []
    long = len(body) > 7
    for run in filter(None, runs):
        if run[0][0] is None:
            # A condition or a wait stands off from what came before, and leads what follows.
            out += [""] * bool(out and long) + [line for _, line in run]
            continue
        first = True
        for group in READ_AS:
            lines = [line for g, line in run if g == group]
            if not lines:
                continue
            if group == 3:
                # Places and flags first, then what each team gets by default.
                lines.sort(key=lambda line: 2 if line.startswith("globalaccum") else line.startswith("setautospawn"))
            elif group == 7:
                kind = lambda line: SAID.index(line.split()[0])
                lines.sort(key=kind)
                if long:
                    lines = [part for i, line in enumerate(lines) for part in ([""] if i and kind(line) != kind(lines[i-1]) else []) + [line]]
            gap = out and long and not (first and out[-1].startswith("wait "))
            out += [""] * bool(gap)
            title = GROUPS[group][0]
            if long and group == 7 and any("teamvoice" in line for line in lines):
                lines = [VOICES[0], *lines, VOICES[1]]
            elif long and title:
                lines = [title, *lines]
            out += lines
            first = False
    return out


def arrange(text, sections):
    """The script's blocks under a banner for each part of the map. Blocks with nothing in them go last."""
    blocks = {}
    for block in re.split(r"\n\n+(?=\w+\n\{)", text.strip()):
        name = block.split("\n", 1)[0]
        assert name not in blocks, name
        blocks[name] = block
    empty = [n for n, b in blocks.items() if not re.search(r"^\t\t\S", b, re.M)]
    named = [n for _, names in sections for n in names]
    rest = [n for n in blocks if n not in named and n not in empty]
    assert not rest and set(named) <= set(blocks), (rest, set(named) - set(blocks))
    line = "// " + "=" * 68
    banner = lambda title: f"{line}\n// {title}\n{line}"
    out = [part for title, names in sections for part in (banner(title), *(blocks[n] for n in names))]
    return "\n\n".join([*out, banner("NOTHING TO DO: the game wants a block for each of these"), *(blocks[n] for n in empty)]) + "\n"


def _block(name, events, timed=False):
    """`timed` keeps every line where it is: the train's timeline."""
    lines = [name, "{"]
    for header, body in events:
        if not timed:
            body = tidy(name, body)
        lines.append(f"\t{header}")
        lines.append("\t{")
        lines += [f"\t\t{line}" if line else "" for line in body]
        lines.append("\t}")
        lines.append("")
    if lines[-1] == "":
        lines.pop()
    lines.append("}")
    return "\n".join(lines)


def hint_through(target, brush):
    """Lets the look at an objective reach it through the unseen hull that takes the grenades: without this the
    sign under the crosshair never showed there. Players, bullets and blasts pass. Flag 1 keeps the Use key from
    working the target, which would knock it out, and 4 keeps it silent."""
    return Entity("func_invisible_user", dict(target=target, spawnflags="5"), [brush])


def remind(action, team, line):
    """What headquarters tells whoever joins the team, from "add" until "remove"."""
    return f'wm_{action}teamvoiceannounce {team} "{line}"'


# The global accum that says a server wants every stage completed.
FORCED = 6
# After a stage has set the Allies' start: a command post they hold stays their default.
KEEP_POST = "globalaccum 5 trigger_if_equal 1 allies_south auto_post\t// or the Command Post, while they hold it"


# The decorative MGs a server may make real, by name: the global accum that holds the setting, and where it stands.
GUNS = {"mg_house": (2, "MG House, stage 1"), "mg_room": (3, "MG Room in the Factory, stage 2"),
        "mg_building": (4, "MG Building, stage 3")}


def gun_entities(name, x, y, z, yaw, tiny):
    """The real MG 42 at a decorative one's place, and the charge that breaks it. No tripod: like the decoration, players
    pass through it. The engine cannot start one broken, so it has 1 health and a charge that reaches no further than itself;
    a repair gives it the usual 350."""
    return [Entity("misc_mg42", dict(targetname=name, origin=origin(x, y, z), angles=f"0 {yaw} 0", spawnflags="2", health="1")),
            Entity("func_explosive", dict(targetname=name+"_charge", spawnflags="1", health="0", dmg="8", mass="1", type="metal",
                                          noise="nosound", fxdensity="1"), [tiny]),
            Entity("target_script_trigger", dict(targetname=name+"_set", scriptname=name+"_set", origin=origin(x, y, z+60)))]


def gun_script():
    """0 keeps the decoration and deletes the gun; 1 breaks the gun, 2 also repairs it."""
    out = []
    for name, (accum, _) in GUNS.items():
        # The charge comes unseen: the first call puts it there, the second sets it off.
        broken = [f"setstate {name}_model invisible", f"alertentity {name}_smoke", f"alertentity {name}_charge", "wait 50",
                  f"alertentity {name}_charge"]
        out.append(_block(name+"_set", [
            ("spawn", ["wait 700", f"globalaccum {accum} trigger_if_equal 1 {name}_set broken",
                       f"globalaccum {accum} trigger_if_equal 2 {name}_set working", f"globalaccum {accum} abort_if_not_equal 0",
                       "delete", "{", f"\ttargetname {name}", "}", "delete", "{", f"\ttargetname {name}_charge", "}"]),
            ("trigger broken", broken), ("trigger working", [*broken, "wait 300", f"repairmg42 {name}"])]))
    return out


def voices(allies, axis):
    """What each team's headquarters says, from the game's own recordings (names as in the sound scripts)."""
    return [f'wm_teamvoiceannounce 0 "{axis}"', f'wm_teamvoiceannounce 1 "{allies}"']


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
