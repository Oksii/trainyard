# Pipeline: from layout to pk3

## Build

```sh
python3 tools/trainyard.py          # everything: about ten minutes
python3 tools/trainyard.py --pack   # only script, texts or images changed: under a minute
python3 tools/trainyard.py --redraw # only the drawing passes or landmine areas changed: a few minutes
```

Trainyard-bound. `--etl DIR` names the ET: Legacy install (default `~/Games/ETLegacy-dev`). `--pack` stops with an error if the geometry or an entity differs from the last compile. Nothing is installed: copy the release pk3 into that install's `etmain/` and enter `/devmap NAME`.

Needs Python 3.11 with NumPy and Pillow, `gcc`, `q3map2_nrc` or `q3map2` on the path, and an install with `pak0`-`pak2` and the client.

## What the build does, in order

`main()` and `compile_all()` in `tools/trainyard.py`:

1. The layout class builds brushes and entities (`Yard.build()`).
2. Images and shaders are written, then `claude_map/checks.py` checks every texture, sound and model against the stock paks and the script against the entities.
3. `block_views()` makes big opaque boxes structural and adds hints.
4. `tools/build.py` runs q3map2: `-meta`, `-vis`, then `-light -fast -samples 3 -bounce 2` with 1024 external light pages. A leak stops the build and names the `.lin` file. Logs are in `build/NAME/maps/*.log`.
5. `check_models()` compares each brush entity's compiled place with the layout.
6. The command map is drawn from the compiled BSP.
7. `light_pages()` halves the light pages of the terrain.
8. The BSP is reworked for speed: `detailvis`, `hidden`, `depthpass` ([performance.md](performance.md)); then `softcurves` ([collision.md](collision.md)).
9. The pk3 is packed, a headless client makes the tracemap, and the location names and readme go in.
10. The pk3 is copied to `NAME_VERSION.pk3`. Tools take `NAME.pk3`, because several read the map's name from the file name. Players get the versioned copy.

## Start a new map

No second map has been made with these tools yet, so expect to make parts generic on the way ([generic.md](generic.md)). Order that avoids the known traps:

1. Pick the BSP name first, without a version. Bot files, locations, script and configs all carry it. Check that ET: Legacy ships nothing under that name: `unzip -l` the `legacy_v*.pk3` and look for `maps/NAME_*` ([release.md](release.md) tells what that cost us).
2. Write a small layout: a sealed box, sky, both teams' spawns, one objective, `worldspawn` with the `mapcoords` keys. `tools/gentest.py` is the smallest complete example of map, script and pack.
3. Give it its own build script, taking over only the steps it needs. Leave step 8 out at first: `hidden` chooses its views from the bot waypoints in `omnibot/`, and those are made from a finished build.
4. Get it running in the client, then grow it. Add clip caps, waypoints and step 8 once the walkable ground is settled.

Building blocks to reuse as they are: `claude_map/mapfile.py` (`Box`, `Brush`, `wedge`, `column`, `extrude`, `loft`, `Entity`), `claude_map/logic.py` (script blocks, spawns, arena), `claude_map/commandmap.py`. `layouts/shapes.py` has the turned frames, curves, arches and roofs, but imports trainyard's materials and plan origin.

## Test rooms

For "is this possible in the engine?". Building an unproved mechanic straight into the map once cost three full builds.

A test room is one script: write the map, compile it, drive the headless client with console commands, read the log. Copy the nearest:

| Script | Proves | Run |
| --- | --- | --- |
| `tools/gentest.py` | damage to a constructible, scripted kills | `build`, then `nades`, `axis`, `satchel`, `dynamite`, `cycle`, `side` or `all` |
| `tools/cabtest.py` | health and ammo cabinets | `build`, then `heal` or `control` |
| `tools/mgtest.py` | a decorative gun | `build`, then `look` |
| `tools/fxtest.py` | lamps switched by script, flicker, smoke, stains | `build`, then `look` |
| `tools/wintest.py` | textures side by side | `build`, then `look` |
| `tools/cornertest.py` | players sliding along walls | `T=<empty folder> python3 tools/cornertest.py` |

If the mechanic fails in the room, use the plain version the user named.
