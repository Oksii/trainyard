# Frame times

## The floor

**2.0 ms (500 fps) is the most any view may take**, on foot or in the air, as a player with the user's own heavy config: 2560x1440, `r_scale 1.25`, 8x antialiasing in effect, Vulkan. Judge by the worst view, never by the average. A slow view counts even where nobody can stand.

`decay_sw` is the reference map, because it runs badly for many players: measure it at the same settings when a number needs a scale. The user's PC is faster than most, so a run on a weak laptop stands for the ordinary player.

## Measure

`tools/perf/stand.py` stands at views on the real GPU in a hidden gamescope, with the config of `~/Games/ETLegacy`. It takes any map. Views are a JSON list of `[x, y, z, pitch, yaw]`, as `/viewpos` prints them.

```sh
# as a player with weapon, HUD and minimap: the measure for the floor
python3 tools/perf/stand.py PK3 views.json --play --first "noclip; cg_drawspawnpoints 0"
# the same views prone, crouched, standing, jumping and at twice a jump: the worst one counts
python3 tools/perf/stand.py PK3 views.json --play --first "noclip; cg_drawspawnpoints 0" --stances
# hundreds of views, short stops; writes [ms, x, y, z, pitch, yaw] rows
python3 tools/perf/stand.py PK3 views.json --play --first "noclip; cg_drawspawnpoints 0" --sweep out.json
# what one shader costs; what one setting costs
python3 tools/perf/stand.py PK3 views.json --drop textures/SHADER
python3 tools/perf/stand.py PK3 views.json --set r_scale 1.5
```

The player's config has `cg_drawSpawnPoints 1`. The client draws those markers in warmup and with cheats on, as here, never in a match, and with 32 places a start they cost up to .6 ms. Leave them off or every start looks slow.

- **Sweep hundreds of views.** 38 hand-picked spectator views missed what the user then found. The last sweep was 1,080 on foot, 455 from the air and 528 with the command map open (`--first noclip +mapexpand`).
- A run is cut off after 300 s; split a long list. No tool in the repo writes the sweep lists. `views()` in `claude_map/hidden.py` shows how to scatter views round the waypoints.
- `--first noclip` keeps the camera from falling.
- 1.0 ms is the engine's shortest frame: such a view is at the ceiling.
- Runs differ by up to about 10%, more while a browser or recorder uses the card. Compare builds in turn, two runs each. Ask before a heavy run while the user is playing or measuring.
- `views/perf/heavy.json` holds trainyard's eight old worst views.

## Compare maps with the same scene

`tools/perf/bench.py` plays timedemos of one spectator tour, 32 spots by 4 directions, with 0, 12, 24 and 48 bots. It is for a map-against-map table. The user wants one quick run rather than the whole matrix unless they ask.

```sh
python3 tools/perf/bench.py spots NAME <server log of a tracked bot round>    # writes views/perf/NAME.json
python3 tools/perf/bench.py record NAME PK3 --nav omnibot --scene 24          # leave --scene out for all four
python3 tools/perf/bench.py play NAME PK3 --runs 3                            # --host H --etl DIR for the laptop
python3 tools/perf/bench.py tris NAME PK3
python3 tools/perf/bench.py report
```

`tools/perf/fight.py` replays one recorded fight on several versions of a map in turn. Look at both before keeping a change to the drawing passes: standing views show the graphics card's side, the fight the processor's. While a browser is open take the best of several rounds.

`play` and `report` expect all four scenes. The map must be in the list `MAPS` in that file. Setting `AFTER_PRESET` to `COMPETITION` there gives the settings of the 6on6 config. Record demos again when the number of moving parts changes.

Without a GPU:

```sh
python3 tools/perf/overdraw.py NAME maps/NAME.bsp --views   # layers painted per view; needs views/perf/NAME.json
python3 tools/perf/visstats.py a.bsp b.bsp                  # triangles vis lets each cluster see
python3 tools/perf/surfstats.py a.bsp                       # triangles by shader
python3 tools/perf/serverload.py PK3 --nav omnibot --bots 24 --seconds 90   # server CPU
```

The first three take the compiled `build/NAME/maps/NAME.bsp`, the last the pk3.

## What costs time

Pixels painted over each other, not triangles. Culling half the triangles saved nothing. In order of what helped:

1. **Depth first.** `claude_map/depthpass.py` draws copies of opaque surfaces depth-only before anything else. `hidden.py` picks which by drawing 24,000 views in software. It keeps copies that save a lot over all views, and those that save a lot in a few: by the sum alone, views behind one big wall became .8 ms slower. Rooms under a roof need this most.
2. **Draw only what is seen.** `claude_map/detailvis.py` measures which leaf sees which surfaces, since vis leaves in an open yard are huge.
3. **Let big walls block vis.** Nearly everything was detail, so vis saw through buildings. `block_views()` makes opaque boxes at least 15 thick and 60 wide structural. Hints did almost nothing without that; with it, one above the low roofs and one under the fence tops helped.
4. **Big walls early in the sort order.** Brick at `sort 1.5`.
5. **Few layers of leaves.** Alpha-tested cards over each other were the worst views. Fewer trees, half the cards, an opaque core.
6. **Few surfaces.** With bots in sight the processor is short. `merge.py` joins the small surfaces of one group and material. The engine throws a flat surface away by the plane through its first corner, so every joined one is checked for its direction.
7. **Models hide too.** The depth pass leaves `models/` out, except those in `SOLID_MODELS`: closed, opaque and large, like the parked locomotive.
8. **Few light pages.** 3 instead of 104 with `-lightmapsize 1024 -external`.

Tried without gain: smaller vis blocks, more hints, halved ground textures, other materials drawn first, single-sided leaf cards, copies chosen by size.

Any of this can leave a hole in the picture. Run `tools/check_seen.py` after a change; one build went out with walls and floors missing because only frame times had been checked.

For a slow view, find its cause by dropping one shader at a time with `--drop`, then fix that cause and measure the same views again, old build and new in turn.
