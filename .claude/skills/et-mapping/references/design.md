# Design rules and testing baselines

These come from the user's reviews of trainyard. How players rate the map is not measured yet: there is no player-tested baseline here for route times, spawn distances or stage length.

## Whose decision

The user decides spawns, objectives, the clock and the route layout. Propose a change to any of them and wait. Route-timing and walking-distance passes run only when the user asks for a balance pass, and then with targets for that map: the numbers in old code belong to another project.

## What the user accepts

- **Measured, not guessed.** Where the map follows a real place or another game's map, take positions, widths and heights from its files or a scaled plan first, compare plans, then build. The first last stage was drawn from sketches and rejected whole.
- **Curves and slopes.** Pipes, posts, vaults, hulls and arches as patches, ground that slopes, roofs with a pitch, a picture fitted to each face of a crate. "Its very blocky currently" was the verdict on boxes.
- **Every visible mass is architecture.** The user reviews from above too. Put the sky right behind the last row of houses, use thin walls at one height, and lay ground only where it can be seen. Before removing a mass, check what it carries or hides: one block's removal left a roof floating.
- **Variety.** One look per kind of building, with variants along a facade. Windows are painted, opaque and one face each.
- **Clear ways.** Room at the foot of stairs, headroom for a sprint down them, doors that line up with what they lead to, no props in paths.
- **Nothing odd in the detail.** Rows of windows in line and clear of corners, posts that reach the ground, no slits, no floating trims.

## Settings that worked as general ET practice

- 2 to 5 spawns to choose from. Seven were too many ([script-and-spawns.md](script-and-spawns.md)).
- One objective a stage, and one simple action for it.
- Options for servers as commented lines in the map script, together at the top.

## Baselines to hold a build to

| What | Baseline | From |
| --- | --- | --- |
| Frame time | 2.0 ms at most in every view, as a player on the user's own heavy config | [performance.md](performance.md) |
| Against other maps | no worse than `decay_sw` at the same settings | [performance.md](performance.md) |
| Memory | loads with `com_hunkMegs 96` in OpenGL; most players have 128 and Vulkan needs 15 to 25 MB more | `check_trainyard.py hunk` |
| Flicker | no tied samples at any saved camera | [materials.md](materials.md) |
| Reachable ground | exactly what the clip caps were made from | [collision.md](collision.md) |
| Objectives | each can be done, defended and undone; one win a round | [release.md](release.md) |

## Player numbers

`claude_map/movement.py` holds hull, step, jump and safe-drop heights with the engine symbol each comes from. Use it for sills, crates and drops.

## Trainyard only

Twelve minutes for the whole map with no extensions, three stages, the last won by one construction, the layout from Dirty Bomb, night, a runaway train.
