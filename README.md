# Trainyard

A stopwatch map for Wolfenstein: Enemy Territory, played on ET: Legacy. Allies
dynamite the track switch, then the blocker carriage west of the depot, then
follow the runaway train and build a radio beacon on the helipad. Axis hold until
time runs out. The last stage and the rails' collision are options in the map script. The map is always called `trainyard`; the current package is the fifth beta, `trainyard_b5.pk3`.

The map is generated from Python, not drawn in an editor
([why](docs/adr/0001-generator-is-source-of-truth.md)). The words used here are
defined in [CONTEXT.md](CONTEXT.md).

## Build

```sh
git config core.hooksPath hooks       # once per clone
python3 tools/trainyard.py
```

This generates the map, checks its textures and script, compiles it with full
light and full vis, draws the command map and writes
`build/trainyard/trainyard_b5.pk3` (and the same file as `trainyard.pk3` for the tools). It takes about ten minutes (`--pack` repacks in
under a minute when only the script, texts or images changed) and does not
install anything. To play, copy `trainyard_b5.pk3` into
`~/Games/ETLegacy-dev/etmain/` and enter `/devmap trainyard`.

You need Python 3.11 or newer with NumPy and Pillow, `gcc`, `q3map2` with ET support
([NetRadiant-custom](https://garux.github.io/NRC/)), and an ET: Legacy install
whose `etmain` holds `pak0.pk3` to `pak2.pk3`. The tools look for it in
`~/Games/ETLegacy-dev`; the build also takes `--etl DIR`. The checks run its client too. No other map is needed, to build or
to play: nine images come from etl_supply_v14, etl_adlernest_v4 and
sos_secret_weapon, kept in `assets/borrowed` and shipped in the package.

## Check

```sh
python3 tools/check_trainyard.py reach     # then gate, side, slide, round, ...
python3 tools/check_overlap.py build/trainyard/trainyard.pk3 views/trainyard.json
```

`check_trainyard.py` lists its modes at the top of the file. `python3 tools/check_seen.py build/trainyard/trainyard.pk3` finds surfaces the engine would
leave out by mistake; the build runs it at its end. The overlap check
finds faces that share a plane and would flicker, seen from the cameras in
`views/trainyard.json`.

When walkable ground changes, run
`python3 tools/trainyard_clipcaps.py build/trainyard/trainyard.pk3` and
rebuild if the caps changed.

## Where things are

| Path | What |
| --- | --- |
| `layouts/trainyard.py` | The whole map: geometry, entities, script, objective text |
| `layouts/trainyard_runaway.py`, `trainyard_stage3.py` | The runaway train and its crash site; the last stage |
| `layouts/trainyard_canal.py`, `trainyard_stage3_art.py` | The last stage's ground as a height field; its painted images |
| `layouts/shapes.py` | Turned frames, curved surfaces, arches, roofs and fitted boxes |
| `layouts/trainyard_ground.py`, `trainyard_windows.py` | Terrain heights; window looks per building |
| `layouts/trainyard_*` | Clip caps, fireteam locations, level shot and the readme packed with the map |
| `guide/` | The players' guide, its pictures and what draws them |
| `claude_map/` | Map file writer, BSP reader, walk grid, asset and script checks |
| `tools/trainyard*.py` | Build, command map, clip caps, locations, painted images, train models |
| `tools/ingame.py` | Screenshots from a headless client |
| `tools/demo_views.py`, `tools/probe/` | Turn a review demo into cameras; find what a camera looks at |
| `tools/*test.py` | Small test rooms that proved single mechanics |
| `tools/perf/` | Static visibility and triangle counts; timedemos on the PC and the laptop; server load |
| `omnibot/`, `tools/omnibot_*.py`, `tools/trainyard_waypoints.py` | Bot waypoints and goals, and a local bot server |
| `.claude/skills/et-mapping/` | How to make, check and release a map with these tools |
| `docs/` | Why the map is generated, and outside mapping resources |

## Releases

Read the [b5 release notes](releases/b5.md) for gameplay changes and installation instructions.
The version appears in the package name. The map command stays `/callvote map trainyard`.
If multiple packages are installed, ET picks the alphabetically last one. For example, b9 wins over both a1 and b10.

For a new version, update `VERSION` in `layouts/trainyard.py` and the version in
`layouts/trainyard_readme.txt`. Write the release notes in `releases/<version>.md`.
The release tool uses that file directly and does not collect commit messages.
Once the working tree is clean and the package matches the one tested in ET,
run `python3 tools/release.py` to preview the release. Add `--go` to publish it.

## Licence

- **Code**: [MIT](LICENSE).
- **The map**, its packages and the bot files in `omnibot/`: [CC BY 4.0](LICENSE-map.txt). Credit "Trainyard by Oksii".
- **Neither covers what others made**: the images in `assets/borrowed/` and the train horn in `assets/sounds/`, which belong to the
  authors named in [the map's readme](layouts/trainyard_readme.txt); textures, models and sounds from Wolfenstein: Enemy Territory,
  edited or not, which belong to their owners; and the gibhub name and logo (`assets/gibhub_*.png`).
