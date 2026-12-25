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
