# Trainyard guide

For gibhub's community guides, posted with the map's release.

- **Title:** Trainyard: routes, defence and objectives
- **Summary:** Every attack route and defence position on Trainyard, shown on the map in 3D, with its objectives, what damages them, all spawns and what a server can change.
- **Kind:** guide

## Posting it

The form is for callout editors: gibhub.gg/community/new?kind=guide. Nothing is public before Publish.

1. Fill in title and summary, replace the template in the Article field with all of `article.md`, and press Create draft.
2. For each `![...](images/<name>)` line in the body: delete the line, leave the caret there and drop `images/<name>` onto the text (or press Image and pick it). The upload goes in at the caret as `![](...)`; the old line's description can go between the brackets. One at a time, or they all land in one place.
3. Upload `images/thumbnail.png` as the thumbnail. It isn't used in the body.
4. Save draft, then View.

`article.md` is the text as posted on gibhub (trimmed by the map's author, 25 December 2026). When the post is changed, change it here too.
The post's pictures are uploads, `/api/articles/images/<id>`. Only those redrawn need a new upload:

| Picture | Id in the post |
| --- | --- |
| `overview.png` | `baad874c-5061-4107-8ad0-6d94da5dddbf` |
| `allies-1.gif` | `8321b167-2e4e-4c75-b53b-450ef8d8aaad` |
| `allies-2.gif` | `309d1af2-1d07-43b3-b250-1f62cc0bdb0e` |
| `allies-3.gif` | `9af8ee09-9a32-401e-9ab8-58d57cc77cc2` |
| `axis-1.gif` | `8f5f98ee-ae50-4d18-9279-2ce37d88decf` |
| `defence-1.gif` | `884effce-55fa-4e21-8c00-7a94f3d8ca36` |
| `axis-2.gif` | `0e48b7d6-3cd8-4aea-aa81-d69b6514937d` |
| `defence-2.gif` | `62789aa6-6705-4967-bb0a-7375ba5ae250` |
| `axis-3.gif` | `e081cc81-1577-4149-b6b4-a8fbb7344bbc` |
| `defence-3.gif` | `8ec548a0-864e-438f-8623-4d3f7c3f8419` |

## Seeing it first

```sh
node gen/preview/preview.mjs      # http://127.0.0.1:4179, the article as gibhub draws it
```

## A new version of the map

Redo it when a version changes something the guide shows or says: a spawn, a way through, an objective, a gate, a name,
what damages what, a server setting, a respawn time or the clock. Fixes to looks and frame rate need nothing.
Run `check` for every version all the same; it takes seconds and finds a route that now runs into something.

```sh
python3 -I gen/bake.py            # the model, from this repo's build/trainyard/trainyard.pk3
python3 -I gen/gen.py check       # the routes and spawns against the new model
python3 -I gen/gen.py             # every image, about four minutes
```

`bake.py` takes another pk3 as its argument, `gen.py` as `PK3=`. Then check the article's numbers against the new `maps/trainyard.script`. The routes keep the recorded way, but are drawn as smoothed lines that all take the same time, with nothing of the run's pace: `check` says which ones start off their spawn or run into something the new version moved.

`gen/extract.py` is for new recordings only. `gen/routes.json` holds the routes and positions the pictures use.

## The model on gibhub

`model/trainyard.mesh` and `model/trainyard.jpg` are the map's mesh and light in the form the `maps` table keeps them, made by gibhub's own bake (`api/internal/mapmesh`) through `api/cmd/bake-map-file`, which writes files instead of the table. gibhub's timelapse and spam maps need them in the table, and that takes three things once the map has been played on a server:

1. The `[maps.trainyard...]` blocks of `gen/configs/luascripts/config.toml` in legacy-configs, which link the gates and constructions to the objectives.
2. `cmd/bake-map` on the released pk3, a8 or later. gibhub has to run the version of `internal/mapmesh` that takes a visibility lump without its last rows.
3. `cmd/map-stills`, for the map's still.

## What the images need

Pillow, numpy, ffmpeg, Chromium, Go, the Noto Sans fonts, `pak0.pk3` in `~/Games/ETLegacy/etmain`, and the gibhub checkout (beside this repo, or named in `GIBHUB`) with its web packages installed: the 3D view, the players at the defence positions and the lines are its own (`gen/scene`). Chromium draws on the processor, on the cores `CORES` names (`0-3`).
