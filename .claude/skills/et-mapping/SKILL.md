---
name: et-mapping
description: Make, change, test or release a map for Wolfenstein Enemy Territory (ET Legacy) with this repo's Python generator and tools. Use to start a new map or project, build a pk3, turn a review demo into fixes, chase frame times or flicker, fix players snagging on geometry, write map scripts and spawns, make bot waypoints, draw the command map, or package a version.
---

# ET mapping

The map is Python. A layout emits a `.map`, q3map2 compiles it, our tools rework and check the BSP, and a pk3 comes out. The generator is the only source of truth ([ADR 0001](../../../docs/adr/0001-generator-is-source-of-truth.md)): change the layout, then rebuild.

Run every command from the repo root. In the references, `NAME` is the map's BSP name, `PK3` is `build/NAME/NAME.pk3`, and **trainyard-bound** marks a tool that only works for `trainyard` until it is changed as [generic.md](references/generic.md) lists.

## The loop

1. **Settle the brief.** Theme, objectives per stage, clock, spawns and reference material come from the user. Done when each is written down in the user's words. Read [design.md](references/design.md).
2. **Prove what is uncertain.** A mechanic nobody here has seen work in the engine gets a one-room test map before it enters the layout. Done when the client's log shows it working. See "Test rooms" in [pipeline.md](references/pipeline.md).
3. **Change the layout and build.** Done when the build prints the release pk3's path. Read [pipeline.md](references/pipeline.md).
4. **Check.** Done when every check the change can touch has passed on *this* build, each with its result noted. The table is in [release.md](references/release.md).
5. **Hand over.** The user walks the build in the game and records a review demo. Report per note or per item: what changed, what did not and why.
6. **Turn the demo into work.** Done when every note has an outcome. Read [review-demos.md](references/review-demos.md), then go to 2.

## References

| Read | When |
| --- | --- |
| [pipeline.md](references/pipeline.md) | building, starting a new map, what each build step does, test rooms |
| [design.md](references/design.md) | planning a layout, copying a real place or another game's map, judging whether a map plays well |
| [collision.md](references/collision.md) | players snag, float, climb where they should not, or walk into nothing; walls at an angle, curves, clips |
| [performance.md](references/performance.md) | any frame-rate question, or a change that adds geometry, trees, see-through surfaces or open views |
| [materials.md](references/materials.md) | choosing or painting textures, shaders, sky, light, flicker |
| [review-demos.md](references/review-demos.md) | the user names a `.dm_84` |
| [radiant.md](references/radiant.md) | someone wants to look at or edit the map in NetRadiant Custom |
| [server.md](references/server.md) | a local server, with or without bots |
| [bots.md](references/bots.md) | Omni-bot waypoints and goals; walkable ground or an objective changed |
| [command-map.md](references/command-map.md) | the command map, minimap, loading picture, limbo cameras, location names |
| [script-and-spawns.md](references/script-and-spawns.md) | map script, objectives, constructibles, stages, spawns, the clock |
| [release.md](references/release.md) | checks before a hand-over, versions, packing, credits |
| [generic.md](references/generic.md) | using these tools for a map other than `trainyard` |
| [et-mapping-resources.md](../../../docs/et-mapping-resources.md) | outside guides, texture and model packs, prefabs, and the mapping SDK |

Words such as "review demo", "clip caps" and "plan coordinates" are defined in [CONTEXT.md](../../../CONTEXT.md).
