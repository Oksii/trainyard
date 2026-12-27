# Collision: corners, curves, clips

## Rules that hold on any ET map

**Overlap walls at angled corners.** Where two brushes only touch at an angle, a player pushing into the wall stops dead. Run each wall's end on into its neighbour, with caulk on the hidden faces, or make the corner one brush. `tools/cornertest.py` showed 2 dead stops in 20 runs along butted walls and none in 40 along overlapped or single ones. `block()` in `layouts/shapes.py` does the overlap.

**Curves block past their look.** The engine puts planes round every facet of a patch, and round a thin slanted one (a handrail) they reach far out. `claude_map/softcurves.py` strips collision from the patches you select in the compiled BSP; put a plain brush or clip behind each for the body. Do it for every new curve players can touch.

**A clip wedge needs clip on every face.** One caulk face makes it solid to bullets too.

**Stairs.** Lay a thin clip ramp over open or detailed flights, level with the landing at the top. Where players walk under, keep the clip thin.

**Terrain ends.** Bring ground up to the level of the floor it meets. Small lips stop players and get noted.

**Moving parts.** A clip meant to go with a gate must be part of the gate's entity, or it stays as an invisible wall.

**Free spectators collide with player clip.** Clips that run to the sky wall the camera in. Cap them.

## Clip caps

Trainyard-bound. After any change to walkable ground:

```sh
python3 tools/trainyard_clipcaps.py PK3     # floods from both spawns, writes layouts/NAME_clipcaps.json
python3 tools/check_trainyard.py reach      # fails if reachable ground differs from the caps' own
```

If the caps changed, build again and repeat until they are stable. Each cap is 16 units above the highest a player can get there with a strafe jump and a boost. `reach` failing on a build that should not have moved ground means something opened or closed a way: find it before accepting new caps.

## Finding a snag

1. Get the place from the note ([review-demos.md](review-demos.md)) and list the brushes round it with `tools/probe/near.py` (trainyard-bound).
2. Look for butted angled walls, a curve, a small lip, or a clip with a notch.
3. Walk it in the client: `setviewpos`, `+forward`, `viewpos`, as the modes in `tools/check_trainyard.py` do. Use a fixed `fixedtime`: walks on real time cover more ground when the machine is busy.

The engine is the judge. A simulated player that did not reproduce the butted corner was given up.

`claude_map/navgrid.py` is the walk grid behind the caps, waypoints, locations and command map. It takes a compiled BSP of any map.

## Ways up and out

`python3 tools/climbs.py PK3` floods every place a player can jump to, alone and with one boost (gcc needed, 20 s): whoever was boosted up stands there alone, so nobody boosts them again. `python3 tools/roofclips.py PK3` closes what leads onto a roof or out of the map and writes `layouts/NAME_roofclips.json` (30 s a turn, about 20 turns); build again after it, then run it once more on the new build to see that nothing is open. After the first result, `--go-on FILE --was OLD_JSON` runs it again without its tall pieces; OLD_JSON is the clip file the build was made with.

- Close the step, not the roof (the user, 26 Dec 2026): a sill, lintel, lamp or pipe collar at a wall gets a slope of 53 degrees, about as high as the ledge is deep. A roof gets a lip only where one boost reaches it. Where a lip would be over 96 high, the foothold is closed instead.
- A slope only works against a wall. A player's box rests flat on the tip of a ridge that stands clear, and in a window whose glass stands back: the slope runs 16 into the wall.
- Contact wires are walked through (`ty_switch/wire`, nonsolid): along them one got to every roof.
- `KEEP` is never touched: the lamp and the broken window at -5512 -3455 and -5240 -3570, an intended jump. `FREE` stays climbable: the fallen wagons and the shed by the way to stage 2. `BARE`, the transformer yard, is closed at its walls and has nothing inside. `--built` adds to a finished build what it still lacks. Huts and sheds on their own (up to 480 long) stay free as well.
- The layout's older clips up to the sky are cut to what is needed, or dropped, by `cut` in the same file (`cut_clips`).
- `SHUT` names roofs no one may stand on. The search judges places, not stages: to see ways into the next stage, flood from a stage's start with its gates shut (`climbs(..., everything=[names of what is gone], starts=[...])`). Ask before closing one: a way a player walks or hops alone on the ground may be meant.

`python3 tools/climbview.py PK3` makes `NAME_review.pk3`, a copy to fly through with the finds painted in: green reached alone, orange with a boost, faint blue the clips. ET: Legacy itself cannot show clips. Never release it.

A free spectator bumps into the world's player clips, but not into an entity's (`trap_TraceCapsuleNoEnts`; seen in a test room: the same clip stopped the player both times, the spectator only in the world). So `lift_clips()` in the layout moves every high clip into `func_static` entities. Low ones stay in the world.
