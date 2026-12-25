# The ET mapping SDK and the ETJump resource list

What `references/et-mapping-sdk` and <https://etjump.com/resources/mapping/> hold for
us. Surveyed 24 December 2026. The SDK was compared file by file with pak0 to pak2, and
`goldrush.map` was measured with a script. "Read" below means the page was opened;
"not opened" means the rating rests on its name or description only. Nothing here has
been tried in a build yet.

## Use in trainyard now, best first

1. **Let curves cast shadows: add `-patchshadows` to the light stage.** q3map2 leaves patch
   shadows off for ET, and our `light.log` says `patch shadows: disabled`. The a3 BSP has
   1,038 patch surfaces that cast none. 279 of them are leaf cards whose shader
   (`ty_switch/leaves`) asks for `alphashadow` and so gets nothing from it; others are
   barrels, pipes, concrete and arches. Where: `light` in `tools/build.py`, `compile_map`.
   Cost: more light time and darker ground under the trees. Judge it in one test build.
   `q3map_patchShadows` in a shader is no substitute: q3map2 reads it and ignores it.
2. **Test the light stage with `-fastbounce` in place of `-fast`.** `-fast` drops small light
   contributions from every light, including our 452 area lights (the lamp fixtures).
   Only bounced light would stay fast. Where: the same line. Expect brighter
   fixtures, so `q3map_surfacelight 2000` and `650` in `layouts/trainyard.py` may need to come
   down, and a longer light stage than today's 426 s. Sources disagree:
   [Unvanquished's tests](https://forums.unvanquished.net/viewtopic.php?f=9&t=2181) and the
   [Trello card](https://trello.com/c/PI9yvvj0) say avoid `-fast`; the
   [q3map2 wikibook](https://en.wikibooks.org/wiki/Q3Map2/Light) calls it fine for final
   compiles but says it darkens these lights. Change 1 and 2 in separate builds.
3. **Stock props whose skins are already in the paks.** Compiled in as `misc_model`, they need
   nothing extra in our package. Each still needs a hand-made clip.

   | model | triangles | size | place |
   |---|---|---|---|
   | `light/cagelight`, `cagelightr` (red) | 84 | 8 x 8 x 13 | bulkhead lamps in the Underpass, warning lamps by the Flank gates |
   | `light/pendant10k` | 48 | 31 x 33 x 12 | hanging lamps in the hall and Railworks |
   | `props_sd/fuel_can` | 77 | 28 x 11 x 39 | beside the generator and the helipad |
   | `spool_sd/spool_s` | 120 | 32 x 98 x 96 | could replace the brush drums from `Yard.spool` |
   | `electronics/phone` | 256 | 18 x 14 x 11 | the signal house and dispatch desks |
   | `toolshed/tools1`, `shovel_flat`, `weldtankxl` (extra assets) | 122, 81, 156 | small | benches in the Railworks |
   | `electronics/loudspeaker2` (extra assets) | 24 | 34 x 22 x 11 | on yard poles |

   Extra assets are from [Aciz/ET-extra-assets](https://github.com/Aciz/ET-extra-assets). The
   models were measured, not looked at. Models are lit per vertex unless `forcemeta` is set.
4. **Clips with a surface sound.** Our map has 437 `common/clip` brushes and no other kind.
   Goldrush puts `clipweap_metal` or `clipweap_wood` round its models, so they stop
   bullets and sound right. Use these for every prop in item 3 that should stop a shot.
5. **Compare our material list with Pack3r.** [Pack3r](https://github.com/ovska/Pack3r)
   `--dryrun -rd` lists every file a map needs and why. It reads only brush-primitive maps and
   ours is in the older format, so it needs `q3map2 -convert -format map_bp` first. A
   second opinion on `checks.py`, not a replacement.

## Worth having for future maps

- **[et-map-source-rebuilds](https://github.com/Aciz/et-map-source-rebuilds)** (CC0, README read):
  sources of all six stock maps with editable terrain blends, plus Caen 2, Braundorf B4,
  Frostbite, Venice, Warbell, Karsiah, tc_base and others. The best material for measuring how good maps are
  built. Railgun and Fueldump are nearest to this map. The CC0 label is the rebuilder's; the
  original maps belong to their authors, so measure them and do not copy geometry.
- **`goldrush.map`** from the SDK, for the same use; numbers below.
- **[NetRadiant-custom](https://github.com/Garux/netradiant-custom)**: the editor and our q3map2.
  Even with a generator, the editor is useful for looking at a `.map`.
- **[Terrain-Generator](https://github.com/vallzy/Terrain-Generator)** (MIT, not opened) and
  [EasyGen](https://www.surfacegroup.org/tutorials/easygen/): only for a map drawn by hand.
- **[Blender BSP importer](https://github.com/SomaZ/Blender_BSP_Importer)** (GPL-2.0, not opened):
  imports BSP and MD3; the way to make our own models.
- **Industrial textures with clear terms:** [evillair](https://www.evillair.net/v4/gametextures/)
  (CC BY), [Hourences](https://www.hourences.com/legacy/textures.htm) (free with credit and a
  link), [ambientCG](https://ambientcg.com) and Poly Haven (CC0, not opened).
- **[Dersaidin's sources](https://dersaidin.net/maps/)** (Adlernest, Bremen; readme read): to study
  only. The licence is CC BY-NC-ND and asks for an email before derivative work.

## Skip

| what | why |
|---|---|
| ETJump assets and entities, overbounce tools, portal and no-save shaders | Trickjump mod features. Legacy does not have them |
| Copying the SDK's shaders into the package | They are the stock ones; overriding them can break other maps |
| `astro-skies.pk3` | Ten small star images, no shaders. We have a sky |
| skies_MASTER | 7.7 GB of skyboxes, no stated terms |
| textures.com, SketchUp Texture Club, texture.ninja | Accounts, daily limits or no terms found; the second forbids building a library |
| Stevelois and Scott Coxhead UT3 textures, Obsidian Conflict | Modern look; terms unclear, not read, or non-commercial by default |
| SimonOC textures | CC BY-NC-SA. Good, but it would bind our package to the same licence |
| Sketchfab, poly.pizza | Not opened. Licence differs per model |
| etjump/mapping-setup | Installs an editor and ETJump; we have our own build |
| Videos, Devil's right hand pages, Sunny pack | Not opened; the Sunny page refused the request |

## What the SDK contains

| part | result |
|---|---|
| 105 `.shader` files | Every file differs from pak0 in bytes, but the contents match: of 1,930 shaders, 1,925 have the same body. **New:** `common/hullcaulk`, `subtlehint`, `hintskip`. **Changed:** editor image only, in `caulkterrain` and `nodrawwater`. The paks hold 40 more |
| 203 model files | 197 are not in the paks: mostly map props that were compiled into the stock BSPs, with some skins and editor images. 6 are byte for byte the paks' own |
| `common.pk3` | 39 editor pictures for clip, hint, trigger and so on. Never ship |
| `lights.pk3` | 20 images identical to the paks, 28 new, 1 renamed duplicate. A new one would have to be shipped |
| `astro-skies.pk3` | 10 star images, all new |
| `et_entities.def` | 76 entities with every key and flag explained. The best quick reference for entity keys |
| `default_project.proj` | GtkRadiant's compile menu. Its final preset is `-meta -mv 1024 -mi 6144`, `-vis -saveprt`, `-light -fast -samples 2 -filter -bounce 8 -external -lightmapsize 256`. Current q3map2 already sets 1024 and 6144 for ET |
| `goldrush.map`, `goldrush.pcx` | The official source and its terrain index image |

Two traps. `hintskip` and the other two new shaders exist only in the SDK: fine at compile
time, since nothing draws them. Some model skins are missing from the paks (`coat`'s hanger,
`plants/bush`), so check each model's shader names before using it.

## What goldrush.map teaches

2,720 entities, 16,610 brushes, 573 patches. World brushes, compared with trainyard a3:

| | Goldrush | trainyard a3 |
|---|---|---|
| brushes in all | 16,610 | 22,908 |
| detail | 10,105 plus 2,005 terrain | 21,801 |
| structural | 2,767, of which 964 are pure caulk | about 1,100, triggers and clips included |
| patches | 573 | 1,036 |
| hint brushes | 15 | 2 |
| areaportals | 0 | 0 |
| `common/clip` | 578 | 437 |
| `clipweap`, `clipmissile` | 97, 86 | 0 |
| `clipweap_metal`, `clipweap_wood` | 212, 118 | 0 |
| vis clusters in the BSP | 2,715 | 8,570, most added by `detailvis.py` |
| draw surfaces | 26,150 | 60,005 |

- **Hull and detail.** A third of the structural brushes are plain caulk: a sealed hull with the
  visible detail hung on it. Median structural brush 32 x 64 x 160, detail 12 x 32 x 80.
- **Caulk.** 56% of all faces are caulk. Most textured brushes show one or two faces.
- **Hints.** Nine of the 15 are one hint face with skip on the rest. They are big, 800 or more
  units, and run from floor to sky: a few cuts across streets and one or two level sheets above
  the roofs, not one per doorway.
- **Terrain.** 2,005 five-sided detail brushes on a 128 grid in one `func_group`, blended from a
  PCX index image with four layers. Ours works the same way.
- **Clips.** Median `common/clip` brush 28 x 80 x 177, the largest tenth over 1,300 long: small
  ones smooth walls, big ones close the sky. The metal ones are tiny, 7 x 10 x 18, and
  follow props.
- **Grid.** Corners sit on the 4 and 8 grid or coarser most often; none are off the whole-unit
  grid. Textures are nearly all at scale 0.5.
- **Light.** 921 lights, most of them small (476 of strength 20), in cool (0.79 0.87 1.0) and warm
  (1.0 0.67 0.33) pairs, plus 143 coronas. Floors for dark places: `_minlight 15`,
  `_minvertexlight 20`, `_mingridlight 48`. We set only `_mingridlight 28`.
- **Curves.** 475 of 573 patches are 3 x 3, the cheapest kind.
- **Gameplay pattern.** Each barrier is four parts: `trigger_objective_info`, the
  `func_constructible`, a `misc_constructiblemarker` with its own clip, and a `trigger_hurt` for
  the wire. A vehicle is a `script_mover`, a repair construction and a timer that
  stops it when nobody escorts.
- **The view across the map** uses `misc_vis_dummy`: six of them let players see one tower and its light
  from places vis would hide it.

## Knowledge by topic

### Visibility and frame rate

- Structural brushes cut vis, detail does not. Small or odd shapes are detail; the sealed hull is
  structural. [Caulk hull](https://www.surfacegroup.org/tutorials/caulk_hulling/),
  [detail and structural](http://www.pythononline.co.uk/et/tutorial18.htm) (both read).
- A hint brush has `hint` on the cutting face and `skip` on the rest. Place it where one cut hides
  much. [Hint tutorial](https://www.surfacegroup.org/tutorials/hint_brushes/) (read in part).
- Never judge vis changes with `-vis -fast`. In an open map, more detail and a large
  `_blocksize` matter more than hints. One mapper's test gave about the same rate from 768 to 4096 and
  less at 256 or none. [Card](https://trello.com/c/r724EX0v),
  [blocksize test](https://trello.com/c/16ievZ1L) (read).
- `-altsplit` and `-deep` in the BSP stage "should give more fps" by q3map2's own
  [help text](https://github.com/Garux/netradiant-custom/blob/master/tools/quake3/q3map2/help.cpp).
  Untested here. `detailvis.py` and `hidden.py` depend on the tree, so measure with `tools/perf/stand.py`.
- `r_speeds 1` shows triangles and surfaces, `r_showtris` 1 and 2 what is drawn.
  [Render speeds](https://www.surfacegroup.org/tutorials/wet/render_speeds/) (read); its 24 fps target is
  from 2003. Ours is 500.

### Light

- `-samples 2` or `3` smooths shadow edges and is preferred to `-filter`. `-dirty` darkens corners.
  [Light options](https://en.wikibooks.org/wiki/Q3Map2/Light) (read).
- `q3map_lightmapSampleSize N` sets shadow sharpness per shader: small for a floor with a clear shadow,
  large for walls nobody studies. `q3map_noFast` spares one lamp shader from `-fast`.
  [Directives](https://garux.github.io/shaderManual/q3map-global-directives.html) (read in part).
- Models take vertex light. `_cs 1` on an entity makes it cast shadows; chruker lists it as
  untested for `misc_gamemodel`. [Notes](http://games.chruker.dk/enemy_territory/notes.php) (read).
- Since version 20251023, q3map2 can light rooms under different skies in one map.
  [Card](https://trello.com/c/cy5FnDaK) (read).

### Terrain and curves

- `q3map_tcGen ivector` projects terrain textures from the world, so seams between brushes vanish.
  [Terrain blending](https://www.simonoc.com/pages/articles/terrain2_1.html) (page 1 of 6 read).
- Smooth shading hides low triangle counts on natural shapes and needs a detailed texture.
  [Phong shading](https://www.simonoc.com/pages/articles/phongshading1.html) (page 1 read).
- Two ways to blend: an index image (`goldrush.pcx`, ours) or `q3map_alphaMod` volumes. The second
  survives cutting the terrain up; the direction of the blend matters.

### Sizes and limits

- Player 36 x 36 x 72. Least clearance 37 wide; 73 standing, 49 crouched, 41 prone. Step up 18.
  Jump 48, or 66 with the step. Run 256, sprint 352, swim 160 units a second.
  [General information](https://etjump.com/tutorials/general-mapping-information) (read).
- Comfortable door 96 x 56. Spectators need 96 x 40. Dynamite radius 400.
  [Sizes](http://games.chruker.dk/enemy_territory/measurements.php) (read).
- 1,024 entities including 64 players; 256 inline models; about 255 sounds; 1,024 static
  coronas, 32 drawn at once; 1,024 vertices a surface in a model loaded at run time.
  [Limits](http://games.chruker.dk/enemy_territory/limits.php). The a3 BSP holds 665 entities, lights included, and 88 models.
- `*** Leaked ***` through a solid-looking brush: its shader has `surfaceparm trans`.

### Scripts and entities

- [Chruker's scripting reference](http://games.chruker.dk/enemy_territory/scripting_reference.php) is the
  best list of commands and events (first part read). Unknowns are marked there, so check against
  the ET: Legacy source.
- ETJump's [mapscripting page](https://etjump.readthedocs.io/en/latest/mapping/mapscripting.html)
  mixes in commands of its own mod (downloaded, not read).
- A skin on a `misc_gamemodel` works only with a targetname, scriptname or spawnflag.
  [Bugs](http://games.chruker.dk/enemy_territory/bugs.php) (read).
- Static `misc_model`s are baked in and need no model file in the package; `misc_gamemodel`s do.

### Command map, tracemap and package

- `/developer 1`, `/generatetracemap`; needs square `mapcoordsmins` and `maxs`. It drives
  weather. We already do this in `tools/ingame.py`.
  [Tracemap](http://www.pythononline.co.uk/et/tutorial34.htm),
  [command map](https://www.surfacegroup.org/tutorials/wet/command_map/) (both read).
- The command map needs two shaders, `_cc_automap` (`depthFunc equal`) and `_cc_trans`
  (`alphaGen vertex`). `commandmap.py` writes the map shader.
- `q3map2 -minimap` can draw a base image, `-pk3` and `-repack` collect files; both claim full support for
  Quake 3 only.

### Bots

The list has no bot guide. The old AAS pages are for RTCW. Omni-Bot is covered by our own
`omnibot/README.md` and tools.

## Licences and credit

| source | terms | if we ship something |
|---|---|---|
| SDK shaders, models, `goldrush.map` | None in the folder. Splash Damage and id content | Baking stock props into a BSP is what the SDK is for. Ship no SDK files, copy no Goldrush geometry |
| ET-extra-assets | MIT, by Aciz | Credit Aciz. MIT covers Aciz's work; the models came from id and Splash Damage |
| et-map-source-rebuilds | CC0 | See the caution above |
| evillair | CC BY | Name the author |
| Hourences | Free with credit and a link | Name and link in the readme |
| SimonOC | CC BY-NC-SA 3.0 | Avoid in the package |
| Dersaidin sources | CC BY-NC-ND 2.5 | Ask first |
| Pack3r, NetRadiant-custom | Own terms; GitHub names no standard licence for either | Tools only, nothing ships |

Our package already holds nine images from etl_supply_v14, etl_adlernest_v4 and sos_secret_weapon.
Their terms were not part of this survey. The map's owner has cleared them for use.

## Not checked

- Refused or offline: ws.q3df.org, the OpenArena hint page, the Sunny pack, the
  linradiant vis page. No other copy was sought.
- Not opened: videos, most texture downloads, Devil's right hand, `sd-mapobjects.pk3` and
  `etl_stuff_v1.zip` on [Aciz's server](https://aciz.etjump.com/downloads/), and most of the
  [Trello board](https://trello.com/b/zJp4pE3m/id-tech-3)'s 199 cards (all titles read, about 25 texts).
- No model was viewed and no build, benchmark or game was run.
