# Command map, pictures and location names

## Command map and minimap

One image serves both. Three things must agree, and `claude_map/commandmap.py` makes all three from the layout's bounds:

- `levelshots/NAME_cc.tga`, 1024 square.
- `mapcoordsmins` (top left) and `mapcoordsmaxs` (bottom right) on `worldspawn`. The area must be square or the picture is stretched.
- Shaders `levelshots/NAME_cc_automap` and `levelshots/NAME_cc_trans`.

The game draws players, spawns and objective icons over it, so keep icons out of the image.

Every build draws the image from the compiled BSP with `tools/trainyard_cmap.py`, so it always matches. To draw it alone:

```sh
python3 tools/trainyard_cmap.py PK3 out.png
```

Trainyard-bound. The method carries over: rasterise the upward faces from above, lift off anything more than a head above walkable floor so that rooms show, and black out what nobody can reach. Draw at 2048 and scale down. Use few flat colours with dark outlines, and look at it in the game at both zoom levels. A change to light or ground shaders can change its colours: grey grass came from repacking the light.

**A hidden objective keeps its icon.** `setstate X invisible` is not enough; delete the trigger ([script-and-spawns.md](script-and-spawns.md)).

## Tracemap

`maps/NAME_tracemap.tga` tells the game where the sky is, for airstrikes and artillery. The build makes it with `generate_tracemap()` in `tools/ingame.py`, which runs `generatetracemap` in a headless client on the finished pk3. It takes any map.

## Loading picture and limbo cameras

- `levelshots/NAME.tga`: a 4:3 view stored as 512 square. The build makes it from `layouts/NAME_levelshot.jpg`.
- The limbo menu looks through `info_limbo_camera` entities, one per objective number, 0 for the overview, each aimed at an `info_notnull`. The game looks from 32 under the camera. `CAMERAS` and `Yard.game()` in `layouts/trainyard.py`.

## Location names

The fireteam list shows the nearest location point in view.

```sh
python3 tools/trainyard_locations.py PK3     # writes layouts/NAME_loc.dat
```

Trainyard-bound: areas and their names are a table in the file. It prints nodes outside every area, so new ground gets a name. At most 1024 points. Short names players would call out, as chosen by the user.

ET: Legacy reads `NAME_loc_local.dat`, then `_loc_override`, then `_loc`. Ship both the first and the last ([release.md](release.md)).
