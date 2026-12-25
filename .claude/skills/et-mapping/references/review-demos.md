# Review demos

The user walks a build, types a note in chat at each spot, and records it. This is the main feedback for a map.

## Record (the user does this)

Load the map with `/devmap NAME`, `/record`, then stand and look at the thing and type the note. `/stoprecord` at the end. Ask for one recording without a map restart: repeated server times stop the matching. Demos land in the client's `legacy/demos/<year-month>/`.

A demo asks for the map's BSP name and plays with whatever package is installed. Note which version it was recorded on.

## Notes to cameras

Work on the demo from outside its folder; `HHMM` is its time of day.

```sh
mkdir -p build/review/HHMM views/notes
UDT_tracks -q -o=build/review/HHMM <demo>.dm_84
python3 .claude/skills/et-mapping/scripts/notes_from_tracks.py build/review/HHMM/<demo>.tracks.json build/review/HHMM/chat.json
python3 tools/demo_views.py build/review/HHMM/chat.json build/review/HHMM/<demo>.tracks.json build/review/HHMM
cp build/review/HHMM/notes.tsv views/notes/HHMM.tsv
cp build/review/HHMM/views.json views/notes/HHMM.json
```

`UDT_tracks` comes from the `client-demo-tracks` branch of [our Uber Demo Tools fork](https://github.com/Oksii/uberdemotools/tree/client-demo-tracks). Other builds lack the client samples and timed chat this needs. Build it, then put `build/UDT_tracks` on the `PATH`:

```sh
git clone -b client-demo-tracks https://github.com/Oksii/uberdemotools.git
cmake -S uberdemotools -B uberdemotools/build && cmake --build uberdemotools/build -j --target UDT_tracks
```

`demo_views.py` needs a client sample at each note's exact time and names the first that has none. It adds 40 for the standing eye; `--eye` changes that.

Where does each note look?

```sh
python3 tools/probe/aim.py PK3 views/notes/HHMM.tsv [eye]       # the crosshair's first hit, with its texture
python3 tools/probe/near.py "u v z radius [texture]"            # layout parts round a point, and the line that made them
```

Run `aim.py` on the build the demo was recorded on, since the thing may have moved since. It ignores moving entities and prints trainyard's plan coordinates. `near.py` is trainyard-bound.

## Read the notes

- **Read all of them before changing anything.** Later notes correct, widen or withdraw earlier ones ("or even here", then "yes here").
- The note is typed after the look, so the crosshair can be off. Text, place and aim together identify the thing. A note typed as the round ends has the intermission camera's position: use the last real sample.
- "This" with no clear target: say what you took it to mean.
- One fault often has a kind. Fix the helper, and search for its other uses.
- A spawn the user places by standing there goes exactly there.
- A screenshot from a note's camera helps to find a thing (`python3 tools/ingame.py NAME --offscreen --pk3 PK3 --views views/notes/HHMM.json --only d07`). The user judges looks in the game, so skip before-and-after sheets.

## Work and report

1. List every note: number, place, what it asks, the planned change. Questions only the user can settle go to them together, before the build.
2. Group by cause and by layout function, then change the layout.
3. Build and check ([release.md](release.md)). The new note cameras join the overlap check for good.
4. Add a round at the top of `layouts/NAME.md`: what changed, with note numbers, and any cause worth knowing. Notes not done or not found are listed as such, with the reason.

Done when each number from 1 to the last appears in the report.
