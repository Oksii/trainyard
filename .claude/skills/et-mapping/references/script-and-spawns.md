# Map script, spawns and stages

Script blocks are Python lists made into text by `logic._block`; `script()` in `layouts/trainyard.py` joins them. `claude_map/checks.py` checks actions, triggers, targets and spawn names at build time. If it rejects an action you believe in, look it up in the engine source (`src/game/g_script.c` in the local clone) and extend the list.

## Engine facts that cost us a build

**Start of a round**
- Entities are not all there in the first moment: begin their spawn events with `wait 200`. A mover hidden at spawn must wait 200 ms, since the engine links it again after 100.
- The game puts the first players down before `setautospawn` has run, near the first spawn marker in the map's order. Switch later starts on after half a second.
- Warmup runs the spawn scripts as well, so a log shows them twice.

**Objectives**
- A constructible needs a parent `trigger_objective_info`. An `origin` key on a `func_constructible` stops it being drawn.
- `constructible_class`: 2 falls to satchels and dynamite, 3 to dynamite only, 1 to every explosive.
  Class 1 loses its destroy sign once built and dynamite cannot be armed on it (seen in `tools/cutout.py class1`), so keep 2, let a hull take the grenades, and give the trigger `customaxisimage`/`customalliesimage` with `logic.GRENADE_ICONS`.
- Signs: the attackers see what destroys it, the defenders the object with a shield (`logic.DEFEND_ICONS`). A trigger set invisible hides its sign, so an objective of a later stage has a `misc_commandmap_marker` standing in until its stage opens.
- The engine announces dynamite planted and defused, with picture and voice. Never announce it in the script as well. All other events use plain `wm_announce`, as the stock maps do.
- Voices: `logic.voices(allies, axis)` beside each announcement. `allies_hq_*`/`axis_hq_*` work on every map; a stock map's own lines have to be named again in the map's `.sounds` file (`SCRIPT` in `tools/trainyard_train.py`).
- The sign under the crosshair comes from the first solid or trigger entity the look hits. Everything a player aims at has to be in the objective's own entity; over an unseen hull goes `logic.hint_through` (never without its flags: the Use key would set the objective off).
- Try a change to these in the small map first: `python3 tools/cutout.py build`, then its modes, up to three at once.
- `constructible_chargebarreq 1.5` sets the cost in charge bars. Engineers with the stamina skill pay two thirds.
- Damage by grenades and airstrikes: an unseen `script_mover` hull with health round the object, whose death runs `kill`. A scripted kill raises no `death` event; call your own trigger. `tools/gentest.py` proves the whole pattern, including why the object needs a buried brush for blasts to see it.
- To remove an objective's icon, `delete` its trigger. `setstate invisible` leaves it.
- A construction's sign is lost if its zone is off at the start; `marks()` in `layouts/trainyard_stage3.py` stands in until something is built.

**Sounds and smoke**
- `disablespeaker` works on speaker scripts only. Toggle a looping `target_speaker` with `alertentity`.
- Sounds fade to nothing about 1330 units away. For the whole map use a sound script with `global`.
- `target_smoke` reads a puff's life from `speed`; `time` does nothing.

**Winning**
- One place sets the winner and ends the round, guarded by an `accum`, so an objective triggered twice counts once.

## Spawns

Positions are the user's. The rest is engine behaviour:

- `alertentity` on a spawn group turns it on, and a second time turns it off.
- Both teams share one row of numbers for `setspawnpt`, in the order of the `team_WOLF_objective` markers in the map. Give the low numbers to those who need them. What a player types must be what `listspawnpt` and the fireteam list show.
- 0 is automatic: point `setautospawn` at the foremost start as the round moves on. Most players never type anything else, so the others are for going back or avoiding the command post.
- Starts of which only one is open at a time can share a marker. The flag on the map stands at the marker, so it has to move along: `set` its `origin`, then `setstate` it to `invisible` and back to `default`. The engine sends the place on, to the clients and to its own choice of a start, only when the state changes: `default` on a marker that is `default` already does nothing. `starts1` to `starts3` read the place from the client.
- `logic.start_block()` lays a start out as one block and gives each place its `id`: from 1 in every start, front row first, left to right. 32 places a start.
- `python3 tools/probe/starts.py PK3` stands a player's box on every place: none stuck, none too close, none high over its ground.
- A team loses a start with its stage.
- A pick made in warmup survives the restart, and a restart puts everyone down some 300 ms in. Starts and `setautospawn` have to be on by then: `wait 200`, not the usual `wait 500` (the markers themselves need 100). `kept` and `keptnolast` test it.

## Stages

Keep the state in `game_manager` with an `accum`, and move on with one trigger per stage that sets objective status, main objective, gates, zones and starts together. `transition()` in `layouts/trainyard.py` is the example. Switch zones of later stages off at the start, and test that nothing counts early.

Put options for servers in one commented block in the spawn event, one line each. A server overrides the script with its own copy in `mapscripts/`; the `nolast` and `flat` checks do exactly that.

The script is read by server owners and other mappers, so it is laid out as etl_base, etl_supply, etl_adlernest and etl_sp_delivery are. `logic._block` does it (`tidy`): accums, `setstate`, objectives, settings, triggers, spawns with both `setautospawn` together, then between `vo` lines `wm_announce` with the voices right after, winner; a blank line between groups. Nothing passes a `wait` or a condition. Pass `timed=True` for a timeline. An event with comment lines is left as written. `logic.arrange` puts a banner over each part of the map; a new block has to be named in `SECTIONS`.

Flags (`team_WOLF_objective`) and spawn places (`team_CTF_*spawn`) are not connected: the game uses the enabled place of the team nearest the chosen flag. Switch a flag and its places in the same event. `set { message "..." }` renames a flag; toggle its state to send the change. `setautospawn` with a name no flag has at that moment stops the server.

An MG 42 cannot start broken, and script `kill` removes it. `logic.gun_entities` gives it 1 health and breaks it with a tiny `func_explosive`; `repairmg42` or an engineer mends it.

## Trainyard only

Clock 12 minutes for the whole map, set once. Respawn 30 s for Axis, 20 s for Allies, as nearly every competitive map script has it. `STARTS` has the marker order. Axis 1 and 2 are the second and third stage's starts, Allies 3 is their one marker, which moves and changes its name with the stage (`ALLIED_NAMES`: South Basin, Rail Bridge, Crash Site), 4 is the command post, 5 is Gas Works.
