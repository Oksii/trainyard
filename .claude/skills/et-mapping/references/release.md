# Checks, versions, packing

## What to run

On the finished build. The build itself already checks assets, script, leaks and brush entities.

| Changed | Run |
| --- | --- |
| How surfaces are drawn (`detailvis`, `hidden`, `depthpass`, `merge`) | `python3 tools/check_seen.py PK3`: draws every noted camera and 600 random places in all five stances (below). About half a minute. The build runs it too, and stops on a hole. |
| Anything visible | `python3 tools/check_overlap.py PK3 views/NAME.json`, then every set in `views/notes/` ([materials.md](materials.md)) |
| Walkable ground, clips | `trainyard_clipcaps.py`, then `check_trainyard.py reach` ([collision.md](collision.md)); waypoints ([bots.md](bots.md)); location names ([command-map.md](command-map.md)) |
| Script, objectives, gates, spawns | the objective checks below |
| Geometry, trees, shaders | a sweep of frame times ([performance.md](performance.md)) |
| A spawn, a way through, an objective, a gate, a name, damage, a server setting, the clock | the players' guide: `guide/README.md`, "A new version of the map" |
| A start | `python3 tools/probe/starts.py PK3`, then the modes `spawns`, `starts1` to `starts3`, `post`, `south`, `crash1` to `crash3` |
| Trees | `python3 tools/probe/trees.py PK3` finds those standing in a wall |
| Memory: vis, light, textures | `check_trainyard.py hunk` |
| Before a new version | all of them |

**Every stance.** Players crouch, go prone, jump, and are thrown about by boosts and blasts. So a view counts as good only when it is good prone, crouched, standing, jumping, and at twice a jump's height (`hidden.STANCES`). This holds for holes (`check_seen.py`: none at all, in any stance), for things far behind the sky that show in it (the same tool: at most .3% of the picture, from where a player's eyes can be: at most a double jump over the bots' waypoints) and for frame times (`stand.py --stances`: the worst stance is the view's time). Every camera of every review demo stays in the set for good.

```sh
python3 tools/check_trainyard.py MODE
```

Trainyard-bound: a headless client plays each mode with console commands and the script's log is checked. The modes are listed at the top of the file. Three can run side by side; `repeat` uses a fixed port, so run it alone. Results are in `build/NAME/MODE/` with `plain.log`. Do not run them beside a build or a benchmark, since busy machines change the scripted walks.

A new map needs the same questions answered: each objective done, defused, done too early, done twice; the clock running out; who wins; where each team starts in each stage and after a restart; each gate shut and open; each server option.

A mode that fails is a finding, even if an older build fails it too. Report it with its output.

## Version and name

- The BSP and everything inside carry the plain name, so `/callvote map NAME` and configs outlive a version. Only the package's name carries the version.
- With several packages installed the game takes the alphabetically last: `a1 < b1 < b9`, but `b10` loses to `b9`.
- Once a package has been handed out, or may have been, any change gets a new version.
- Trainyard: `VERSION` in `layouts/trainyard.py` **and** the second line of `layouts/trainyard_readme.txt`, README and CONTEXT. Compare the two before a hand-over; nothing checks it.

**Another map may own the name.** A 2006 map is also called `trainyard`, and ET: Legacy ships location names for it that beat ours. We ship `NAME_loc_local.dat`, which is read first, and every game check asserts that our own number of names was loaded.

## In the package

`build.pack()` and the end of `main()` in `tools/trainyard.py`: BSP, script, objdata, arena, shader files, external light pages, command map, loading picture, own images, models and sounds, tracemap, location names, readme. Look once with `unzip -l`: everything should be under the map's own names, with no stock path among them. Bot files are not in it; they go on the server.

The readme credits every borrowed image, sound and model with map and author. Write it with CRLF line ends. Trainyard's borrowed files are cleared for release; check the terms of any new one.

## Commit and publish

The repo is meant to go public. `git config core.hooksPath hooks` turns on a pre-commit check for database addresses and deployment variables. It does not look for host names or e-mail addresses, so look for those yourself. Builds, pk3s, `references/` and `feedback/` stay out of git. Commit, install and publish only when the user asks.

`python3 tools/publish.py <empty folder>` writes the public copy: what git tracks, less what `.gitattributes` leaves out, with the review dates and note numbers taken out of the comments. It stops on private details. A release carries the versioned pk3 and the bot files, takes its text from `releases/VERSION.md`, and is a full release, never marked pre-release.

`python3 tools/release.py` does it all: it compares the version in the layout, the readme and the package, wants a clean tree and the very package that lies in the client the user walked it in, and says what it would do. `--go` exports, pushes, tags and uploads; `--replace` takes down the release of the same version first. Only when the user has said yes to that build.

A build on GitHub was tried on 26 December and dropped: an hour and a half, for a package nobody had walked.
