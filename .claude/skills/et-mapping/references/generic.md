# Using the tools for another map

State in December 2026. "Works" was read from the code: only `trainyard`, the test rooms and the reference maps in the performance tables have been run.

## Works for any map

`claude_map/`: `mapfile`, `logic`, `layout`, `commandmap`, `checks`, `mapscript`, `bsp`, `navgrid`, `routes`, `movement`, `softcurves`, `detailvis`, `terrain`.
`tools/`: `build.py`, `check_overlap.py`, `demo_views.py`, `ingame.py`, `materials.py`, `omnibot_server.py`, `perf/stand.py`, `perf/overdraw.py`, `perf/serverload.py`, `perf/visstats.py`, `perf/surfstats.py`.

## Needs a change

| Tool | What ties it to trainyard |
| --- | --- |
| `tools/trainyard.py` | imports its layout, painters, train and windows; inline shaders under `ty_switch/`; `MATERIALS`; `SEAMS`; `block_views()` finds the sky by `ty_switch/night` and has its own `HINT_Z` and `OPAQUE`; `light_pages()` fails on a map without terrain; `softcurves` picks patches by a trainyard line; `hidden` reads `omnibot/trainyard.way.csv`. Wants a build function that takes a stage with its shaders, images, seams, hints and view places. |
| `claude_map/depthpass.py`, `bsp.py` | the depth shader's name, `textures/ty_switch/depth`, in both. Works as it is if the new map ships that shader; two maps then share a name. |
| `claude_map/hidden.py` | no names, but views in the air are at fixed heights of 300 to 700 |
| `layouts/shapes.py` | trainyard's material constants and windows; plan origin (320, 1020) and scale 30 in `P()` |
| `tools/trainyard_clipcaps.py` | `clips()` builds `Yard`; the rest is general |
| `tools/check_trainyard.py` | positions, entity names and texts of every mode. The driver (`SETUP`, `run`, log reading) is general, and four test rooms, `cornertest.py` and the train tests import from it. Wants the driver in a module of its own, with modes per map. |
| `tools/trainyard_waypoints.py` | gate sets, `STAGES`, `STARTS`, `POSTS`; goals only for names beginning with `trainyard`. Wants these as data per map. |
| `omnibot/*.gm` | announcements, gates and goals |
| `tools/omnibot_rounds.py` | reads `omnibot/trainyard.way.csv`; prints plan coordinates |
| `tools/trainyard_cmap.py` | `EXTRA_DOORS`, `STANDING`, material names, the gate names in `reachable()`; needs `yard.trees`, `yard.map_doors` and `yard.underground` |
| `tools/trainyard_locations.py` | `AREAS`, frames, gate names, output path |
| `tools/perf/bench.py` | `MAPS` must hold the name, or `record` and `report` fail or leave it out; plan coordinates for names beginning with `train` |
| `tools/probe/near.py` | builds `Yard` |
| `tools/probe/aim.py`, `tie.py` | print plan coordinates only |
| `tools/cornertest.py` | needs `T` set |
| `tools/fxtest.py`, `wintest.py` | trainyard's shaders and painters |
| `tools/trainyard_train.py`, `trainyard_tug.py`, `traintest.py`, `trainplayers.py` | the runaway train. The md3 writer and mover baking are worth copying. |

One change helps most of these: a stage object that carries name, plan origin and scale, gate names per stage, start names, objective places and view places, passed in instead of imported. Agree on that before starting a second map, and keep `trainyard`'s build output identical while doing it.
