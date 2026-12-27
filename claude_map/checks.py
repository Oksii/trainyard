"""Checks on a generated map: assets against the stock pk3s, the mapscript
against the entities, and a triangle estimate from the compiled BSP's vis."""

from itertools import combinations
import re
import struct
import zipfile
from pathlib import Path

import numpy as np

from .mapfile import Box

STOCK_PAKS = ("pak0.pk3", "pak1.pk3", "pak2.pk3")
IMAGE_EXTS = (".tga", ".jpg")

# Every action ET: Legacy's mapscript parser accepts (src/game/g_script.c).
ACTIONS = set(
    """
    gotomarker playsound playanim wait trigger alertentity togglespeaker disablespeaker enablespeaker
    accum globalaccum print faceangles resetscript attachtotag halt stopsound entityscriptname
    wm_axis_respawntime wm_allied_respawntime wm_number_of_objectives wm_setwinner wm_set_defending_team
    wm_announce wm_teamvoiceannounce wm_addteamvoiceannounce wm_removeteamvoiceannounce wm_announce_icon
    wm_endround wm_set_round_timelimit wm_voiceannounce wm_objective_status wm_set_main_objective remove
    setstate followspline followpath abortmove setspeed setrotation stoprotation startanimation
    attatchtotrain freezeanimation unfreezeanimation remapshader remapshaderflush changemodel
    setchargetimefactor setdamagable repairmg42 sethqstatus printaccum printglobalaccum cvar abortifwarmup
    abortifnotsingleplayer mu_start mu_play mu_stop mu_queue mu_fade setdebuglevel setposition
    setautospawn setmodelfrombrushmodel fadeallsounds construct spawnrubble setglobalfog allowtankexit
    allowtankenter settankammo addtankammo kill disablemessage set create delete constructible_class
    constructible_chargebarreq constructible_constructxpbonus constructible_destructxpbonus
    constructible_health constructible_weaponclass constructible_duration
    """.split()
)
BLOCK_ACTIONS = {"set", "create", "delete"}
EVENTS = {"spawn", "trigger", "pain", "death", "activate", "stopcam", "playerstart", "built", "buildstart", "decayed", "destroyed", "rebirth", "failed", "dynamited", "defused", "mg42", "message", "exploded"}
TRIGGER_KEYWORDS = {"self", "global", "player", "activator"}


class StockAssets:
    """The files and shader names in the stock pk3s, case-insensitively."""

    def __init__(self, etmain):
        self.files = set()
        self.shaders = set()
        for pak in STOCK_PAKS:
            with zipfile.ZipFile(Path(etmain) / pak) as z:
                for name in z.namelist():
                    self.files.add(name.lower())
                    if name.lower().startswith("scripts/") and name.lower().endswith(".shader"):
                        self.shaders |= shader_names(z.read(name).decode("latin-1"))

    def has_texture(self, name):
        """A map texture: a shader, or an image under textures/."""
        path = f"textures/{name}".lower()
        return path in self.shaders or any(path + ext in self.files for ext in IMAGE_EXTS)

    def has_image(self, path):
        path = path.lower()
        stem = path.rsplit(".", 1)[0] if path.endswith(IMAGE_EXTS) else path
        return stem in self.shaders or any(stem + ext in self.files for ext in IMAGE_EXTS)

    def has_file(self, path):
        return path.lower() in self.files


def shader_names(text):
    """The names a.shader file defines: the tokens outside any braces."""
    text = re.sub(r"//[^\n]*", "", text)
    names, depth = set(), 0
    for token in re.findall(r"[{}]|[^\s{}]+", text):
        if token == "{":
            depth += 1
        elif token == "}":
            depth -= 1
        elif depth == 0:
            names.add(token.lower())
    return names


def _textures(entities):
    for ent in entities:
        for brush in ent.brushes:
            if hasattr(brush, "textures"):
                yield from brush.textures.values()
                if len(brush.textures) < 6:
                    yield "common/caulk"
            else:
                yield from (plane[3] for plane in brush.planes)


def check_assets(entities, script_text, stock, extra_shaders=()):
    """Every texture, icon, model, skin and sound the map uses must ship with the game."""
    problems = []
    for texture in sorted(set(_textures(entities))):
        if not stock.has_texture(texture) and f"textures/{texture}".lower() not in extra_shaders:
            problems.append(f"texture {texture}: no stock shader or image")
    for ent in entities:
        for key in ("customimage", "customalliesimage", "customaxisimage"):
            if key in ent.keys and not stock.has_image(ent.keys[key]):
                problems.append(f"{ent.classname} {key} {ent.keys[key]}: no stock image")
        for key in ("model", "skin"):
            path = ent.keys.get(key, "")
            if path.endswith((".md3", ".skin")) and not stock.has_file(path):
                problems.append(f"{ent.classname} {key} {path}: not in the stock pk3s")
    for sound in re.findall(r"^\s*playsound\s+(\S+)", script_text, re.M):
        if not stock.has_file(sound):
            problems.append(f"script plays {sound}: not in the stock pk3s")
    return problems


def parse_script(text):
    """{block name: [(event header, [action lines as token lists])]}."""
    text = re.sub(r"//[^\n]*", "", text)
    tokens = re.findall(r'"[^"]*"|[{}]|[^\s{}"]+|\n', text)
    blocks, i = {}, 0

    def skip_newlines():
        nonlocal i
        while i < len(tokens) and tokens[i] == "\n":
            i += 1

    while True:
        skip_newlines()
        if i >= len(tokens):
            break
        name = tokens[i].lower()
        i += 1
        skip_newlines()
        if tokens[i] != "{":
            raise ValueError(f"script: expected {{ after {name}")
        i += 1
        events = []
        while True:
            skip_newlines()
            if tokens[i] == "}":
                i += 1
                break
            header = []
            while tokens[i] not in ("{", "\n"):
                header.append(tokens[i].lower())
                i += 1
            skip_newlines()
            if tokens[i] != "{":
                raise ValueError(f"script: expected {{ after {name} {' '.join(header)}")
            i += 1
            actions, line = [], []
            while tokens[i] != "}":
                if tokens[i] == "\n":
                    if line:
                        actions.append(line)
                    line = []
                elif tokens[i] == "{" and not line and actions and actions[-1][0].lower() in BLOCK_ACTIONS:
                    # The keys of set, create and delete stand in a block of their own.
                    end = tokens.index("}", i)
                    actions[-1].append([t for t in tokens[i+1:end] if t != "\n"])
                    i = end
                else:
                    line.append(tokens[i])
                i += 1
            if line:
                actions.append(line)
            i += 1
            events.append((header, actions))
        if name in blocks:
            raise ValueError(f"script: {name} defined twice")
        blocks[name] = events
    return blocks


def check_script(entities, text):
    """The mapscript and the entities must name each other consistently."""
    problems = []
    try:
        blocks = parse_script(text)
    except (ValueError, IndexError) as e:
        return [str(e) if str(e) else "script: unbalanced braces"]

    scriptnames = {e.keys["scriptname"].lower() for e in entities if "scriptname" in e.keys}
    targetnames = {e.keys["targetname"].lower() for e in entities if "targetname" in e.keys}
    descriptions = {e.keys["description"] for e in entities if e.classname == "team_WOLF_objective"}
    descriptions |= set(re.findall(r'^\s*message "([^"]+)"', text, re.M))         # a start's name can change with the stage
    for name in sorted(set(blocks) - scriptnames):
        problems.append(f"script block {name} has no entity with that scriptname")
    for name in sorted(scriptnames - set(blocks)):
        problems.append(f"entity scriptname {name} has no script block")

    for ent in entities:
        target = ent.keys.get("target")
        if target and target.lower() not in targetnames:
            problems.append(f"{ent.classname} targets {target}, which nothing is named")

    triggers = {name: {" ".join(h[1:]) for h, _ in events if h and h[0] == "trigger"} for name, events in blocks.items()}
    for name, events in blocks.items():
        for header, actions in events:
            where = f"{name} {' '.join(header)}"
            if not header or header[0] not in EVENTS:
                problems.append(f"{where}: unknown event")
            for action in actions:
                problems += _check_action(where, name, action, blocks, triggers, targetnames, descriptions)
    return problems


def _check_action(where, block, action, blocks, triggers, targetnames, descriptions):
    word = action[0].lower()
    if word not in ACTIONS:
        return [f"{where}: unknown action {word}"]
    if word in BLOCK_ACTIONS:
        # The engine wants the brace right after the word; set always means its own entity (g_script.c, G_Script_ScriptParse).
        if not isinstance(action[-1], list) or len(action[-1]) % 2 or len(action) != 2:
            return [f"{where}: {word} needs its keys in a {{ }} block on the lines below it"]
        keys = dict(zip(action[-1][::2], action[-1][1::2]))
        if word == "delete" and keys.get("targetname", "").strip('"').lower() not in targetnames:
            return [f"{where}: delete {keys}: no entity with that targetname"]
        return []
    args = [a.strip('"') for a in action[1:]]
    if word == "trigger":
        if len(args) < 2:
            return [f"{where}: trigger needs a name and an event"]
        target = block if args[0].lower() == "self" else args[0].lower()
        if args[0].lower() in TRIGGER_KEYWORDS - {"self"}:
            return []
        if target not in blocks:
            return [f"{where}: trigger {args[0]}: no such script block"]
        if args[1].lower() not in triggers[target]:
            return [f"{where}: trigger {args[0]} {args[1]}: {target} has no such trigger"]
    elif word in ("setstate", "alertentity", "gotomarker", "enablespeaker", "disablespeaker", "togglespeaker"):
        if not args or args[0].lower() not in targetnames:
            return [f"{where}: {word} {args[0] if args else ''}: no entity with that targetname"]
    elif word == "setautospawn":
        if not args or args[0] not in descriptions:
            return [f"{where}: setautospawn {args[0] if args else ''}: no spawn with that description"]
    elif word in ("accum", "globalaccum") and len(args) >= 4 and args[1] == "trigger_if_equal":
        target = block if args[3].lower() == "self" else args[3].lower()
        if target not in blocks or len(args) < 5 or args[4].lower() not in triggers[target]:
            return [f"{where}: {' '.join(action)}: no such trigger"]
    return []


# BSP lumps (IBSP version 47) that the triangle estimate reads.
LUMP_LEAFS, LUMP_LEAFSURFACES, LUMP_MODELS, LUMP_SURFACES, LUMP_VISIBILITY = 4, 5, 7, 13, 16


def _brush_bounds(brush):
    if isinstance(brush, Box):
        return brush.mins, brush.maxs
    if hasattr(brush, "rows"):
        # A curved surface: the compiler bounds it by its control points.
        points = [p[:3] for row in brush.rows for p in row]
        return tuple(min(p[i] for p in points) for i in range(3)), tuple(max(p[i] for p in points) for i in range(3))
    # The corners: where three planes meet, inside all the others. A plane's own three points
    # need not lie on the brush.
    inside = np.array(brush.inside, float)
    planes = []
    for p, q, r, _ in brush.planes:
        p, q, r = (np.array(v, float) for v in (p, q, r))
        n = np.cross(r-p, q-p)
        n /= np.linalg.norm(n)
        planes.append((n, n@p) if n@inside < n@p else (-n, -(n@p)))
    points = []
    for trio in combinations(planes, 3):
        m = np.array([n for n, _ in trio])
        if abs(np.linalg.det(m)) > 1e-6:
            corner = np.linalg.solve(m, [d for _, d in trio])
            if all(n@corner <= d+.1 for n, d in planes):
                points.append(corner)
    return tuple(min(p[i] for p in points) for i in range(3)), tuple(max(p[i] for p in points) for i in range(3))


def check_models(entities, bsp_path):
    """Every brush entity's compiled model, placed at its origin, must cover the
    world bounds its brushes were given: a model offset from its origin is drawn
    and collides somewhere else entirely."""
    data = Path(bsp_path).read_bytes()
    offset, length = struct.unpack_from("<ii", data, 8)
    compiled = [dict(re.findall(r'"([^"]*)" "([^"]*)"', block)) for block in re.findall(r"\{[^{}]*\}", data[offset:offset + length].decode("latin1"))]
    compiled = [e for e in compiled if e.get("model", "").startswith("*")]
    offset, length = struct.unpack_from("<ii", data, 8 + 8 * 7)
    models = [struct.unpack_from("<6f", data, offset + i * 40) for i in range(length // 40)]
    # q3map2 folds func_groups into the world.
    wanted = [e for e in entities if e.brushes and e.classname not in ("worldspawn", "func_group")]
    if len(wanted) != len(compiled):
        return [f"{len(wanted)} brush entities generated, {len(compiled)} compiled"]
    problems = []
    for ent, out in zip(wanted, compiled):
        bounds = [_brush_bounds(b) for b in ent.brushes]
        want = [min(b[0][i] for b in bounds) for i in range(3)] + [max(b[1][i] for b in bounds) for i in range(3)]
        at = [float(v) for v in out.get("origin", "0 0 0").split()]
        got = [v + at[i % 3] for i, v in enumerate(models[int(out["model"][1:])])]
        if out["classname"] != ent.classname or any(abs(g - w) > 1 for g, w in zip(got, want)):
            name = ent.keys.get("targetname") or ent.keys.get("scriptname") or ent.classname
            problems.append(f"{name} compiles to {[round(v) for v in got]}, not {[round(v) for v in want]}")
    return problems


def visible_triangles(bsp_path):
    """Triangles in view from each cluster, counting every world surface its
    PVS reaches (no frustum culling): an upper bound on r_speeds' tris.

    Returns the list of per-cluster counts.
    """
    data = Path(bsp_path).read_bytes()
    if data[:4] != b"IBSP":
        raise ValueError(f"{bsp_path}: not an IBSP file")

    def lump(n):
        offset, length = struct.unpack_from("<ii", data, 8 + 8 * n)
        return data[offset : offset + length]

    surfaces = lump(LUMP_SURFACES)
    tris = [struct.unpack_from("<i", surfaces, i * 104 + 24)[0] // 3 for i in range(len(surfaces) // 104)]
    # Leaves name world surfaces only (model 0); brush entities are drawn on top, so add them everywhere.
    models = lump(LUMP_MODELS)
    world_first, world_count = struct.unpack_from("<ii", models, 24)
    entity_tris = sum(tris) - sum(tris[world_first : world_first + world_count])

    leafsurfaces = lump(LUMP_LEAFSURFACES)
    leafsurf = struct.unpack(f"<{len(leafsurfaces) // 4}i", leafsurfaces)
    leafs = lump(LUMP_LEAFS)
    clusters = {}
    for i in range(len(leafs) // 48):
        cluster, _area = struct.unpack_from("<ii", leafs, i * 48)
        first, count = struct.unpack_from("<ii", leafs, i * 48 + 32)
        if cluster >= 0:
            clusters.setdefault(cluster, set()).update(leafsurf[first : first + count])

    vis = lump(LUMP_VISIBILITY)
    if not vis:
        everything = set().union(*clusters.values())
        return [sum(tris[s] for s in everything) + entity_tris]
    num_clusters, row_bytes = struct.unpack_from("<ii", vis, 0)
    counts = []
    for c in range(num_clusters):
        row = vis[8 + c * row_bytes : 8 + (c + 1) * row_bytes]
        seen = set()
        for other in range(num_clusters):
            if row[other >> 3] & (1 << (other & 7)):
                seen |= clusters.get(other, set())
        counts.append(sum(tris[s] for s in seen) + entity_tris)
    return counts
