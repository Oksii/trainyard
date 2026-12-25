# Materials, shaders, light

Packs from outside are in [et-mapping-resources.md](../../../../docs/et-mapping-resources.md).

## Browse what maps really use

```sh
python3 tools/materials.py --etmain ~/Games/ETLegacy/etmain --out build/materials pak0 etl_adlernest_v4 sos_secret_weapon
```

Writes a searchable `index.html` and `materials.tsv`. The arguments are pk3 names without the ending; the `--etmain` folder must hold them **and** `pak0`-`pak2`. Name them yourself: the defaults, list and folder, fail because those maps are no longer in the dev install.

## Rules

- **Private paths.** Images and shaders that ship with the map get a folder of their own under `textures/`. A stock path in your pk3 changes other maps too.
- **Stock files stay in the paks.** Only borrowed or painted images ship. Borrowed ones are kept in `assets/borrowed/<map>/` and credited in the readme ([release.md](release.md)). Settle the author's terms before adding one.
- **Fit pictures to faces.** `Box.fit` and `Brush.fit` map one image on one face from its pixel size; `Frame.picture` does it at any angle.
- **Models have no lightmap.** A shader with a `$lightmap` stage on a model shows whatever page came last and flickers. Give models shaders of their own.
- **Footsteps** come from `surfaceparm` (`metalsteps`, `woodsteps`, `gravelsteps`, `grasssteps`) on the face the player's trace hits. Landmines need `surfaceparm landmine`.
- **Water**: `surfaceparm water` on top, `common/nodrawwater` on the sides and bottom, deep enough to reach the feet.
- **Decals**: `polygonOffset`, `nonsolid`, `nomarks`, `alphaFunc GE128`, the other five sides `common/nodrawnonsolid`.
- **Glass**: tint what is behind and add a fixed sheen. An environment map swims when the camera moves. Real glass only where players look through.
- **Fine grain shimmers** without mipmaps, and many players use `GL_LINEAR`. Soften it in the image.
- **Small painted pictures**: save JPEG with full colour resolution (`subsampling=0`), or dark frames get coloured fringes.

`claude_map/checks.py` stops the build on a texture, sound or model that is in neither the stock paks nor the build's own files. The two `q3map_surfacesurfaceparm` warnings and the missing `sd_siwasky` image are stock and harmless.

## Stock surfaces that work

Paths omit `textures/` unless they begin with `models/`. `miltary` is how the stock paks spell it.

| Map | Materials worth keeping | Where to use them |
| --- | --- | --- |
| Goldrush | `egypt_walls_sd/roughbrick02`, `egypt_windows_sd/windowtrim01`, `tobruk_windows_sd/tobruk_windows_off` and `tobruk_windows_sd/tobruk_windows_bright`, `lights/light_c04` | Give a plaster facade a heavier base. Alternate dark and occupied rooms behind deep sills. Place the lamp over the door players actually use. |
| Oasis | `models/mapobjects/toolshed/generator`, `metals_sd/grate_a`, `props_sd/wires01`, `props/box_m04a_sd` | The generator is a 256² model atlas with gauges in one corner. Use its model UVs. On brush-built machinery, separate the gauge panel from the cooling fins. Route cables between terminals. |
| Railgun | `bunker_sd/girder03`, `railgun_props/tug_side`, `swf/spipe_03`, `props/box_t_m01a`, `props/controlpanel_c06` | Frame an opening with narrow steel flanges. Separate crossing diagonals in depth. Pair a tarped side with a canvas lid and leave room for the shunter silhouette. |
| Radar | `alpha/mesh_c02`, `alpha/fence_m06b`, `lights/light_m25r`, `lights/light_c01_2k`, `props/controlpanel_c02`, `radar/road_bigpuddle` | Show a lit machine through a mesh panel. Place warning lamps inside the recess. The puddle shader calls rain-circle models, so a dry canal can use just the environment and water stages. |
| Missile | `xlab_props/panel_m01`, `props/panel_tram3`, `alpha/barb_wire`, `props/box_t_m01`, `props/box_t_m01a` | The broad console face is 512×256. Give it a deep casing. One tarped stack, loose crates and an open side make a loading bay readable from above. |
| ETL Adlernest | `props/controlpanel_c03`, `xlab_props/xpanel_c07`, `xlab_props/xpanel_c04a`, `swf/spipe_04`, `bunker_sd/int_wall01_white` | Fit the green meter bank and the darker breaker face separately. Use the tall switch strip beside a door. Break long pipe runs with collars and feet. |
| Secret Weapon | `sos/sos_multiplepipes`, `sos/sos_metal_hatch`, `sos/sos_door_garage2`, `sos/sos_door_metal_002`, `sos/sos_metal_crate3` | The pipe bank fits a narrow riser. Keep numbered shutters square and personnel doors tall. Place the square hatch on a roof or maintenance deck. |
| ETL Supply | `ischbinz/awall9`, `battery_wall/metal_trim1`, `bunker_sd/girder03`, `mp_railgun/cable`, `alpha/mesh_c02` | Use the weathered brick on warehouse masses. Add a concrete footing, a narrow projecting eave and contrasting timber or steel. Leave sky visible through hoist supports. |

## Paint and shape

Painters return image bytes from a fixed seed, so a build repeats: `tools/winpaint.py` (windows), `tools/trainyard_paint.py` (signs, stencils, ground, verges). A new building gets a row in `layouts/trainyard_windows.py`, not new window code.

## Light

- q3map2 runs with `-fast -samples 3 -bounce 2`: this project's "full light".
- Put a point light in front of every visible lamp, set away from the wall. Check the underside and the pool on the floor.
- Lamps between joists get shaded by them. Hang them below, or centre them in the bay.
- **The terrain's shader shows its light twice as bright as flat ground.** `light_pages()` in `tools/trainyard.py` halves those pages and eases back to full at listed seams, where terrain meets flat floor.
- The engine brightens external light pages itself; brightening them again burns them out.

Trainyard's moon, sky and ambient values are in `tools/trainyard.py` and in `Yard.sun` and `Yard.build()`.

## Flicker

Two faces in one plane, looking the same way.

```sh
python3 tools/check_overlap.py PK3 views/NAME.json [camera ...]
python3 tools/probe/tie.py PK3 views/NAME.json CAMERA      # which two faces
```

Run it on the standing cameras and on every set in `views/notes/`. It treats shaders as opaque and sees neither moving entities nor places between cameras. `tie.py` prints places in trainyard's plan coordinates. Fix by insetting one part or ending it inside the other, and look for the same fault wherever that helper is used.

If a face flickers and nothing is tied, think of a model with a `$lightmap` stage, an environment map, or fine grain.
