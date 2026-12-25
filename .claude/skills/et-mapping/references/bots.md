# Bots: waypoints and goals

Omni-bot runs in the server only; clients need nothing. A map has a binary `NAME.way` and a goal script `NAME.gm` in `omni-bot/et/nav/`. Ours are in `omnibot/`. They serve for load, for the frame-time demos and for finding places bots cannot reach. They are no evidence about balance.

The waypoints also feed the build: `hidden.py` takes its views from `omnibot/trainyard.way.csv`.

## Make waypoints

After any change to walkable ground, a gate, a spawn or an objective:

```sh
mkdir -p build/nav
python3 tools/trainyard_waypoints.py PK3 build/nav          # from the walk grid: NAME.way.csv
python3 tools/omnibot_server.py start wp PK3 --nav build/nav
python3 tools/omnibot_server.py import wp NAME build/nav    # Omni-bot turns the text into NAME.way
python3 tools/omnibot_server.py stop wp
```

Then copy the results to `omnibot/`. Use a fresh folder: `start` mounts an existing `NAME.way` read-only, and the tool's own comment says saving over it is refused. `omnibot/README.md` runs it on `omnibot/` directly; if you do, check that the `.way` is new.

The waypoint tool works for another map's plain ground. Its gates, stages, starts and posts are trainyard's, and it writes `NAME_goals.gm` only for names that begin with `trainyard`.

What it does that a new map needs as well:

- Every link is a straight walk without a jump, and a waypoint is kept only if a bot can walk back from it.
- Waypoints in a gate are named `gate_<targetname>` so the script can close and open them.
- It stops unless both teams reach each stage's objective, and nobody a later stage early. Keep that check: it is the one that finds a wrong gate.

## Goal script

`omnibot/trainyard.gm` is the pattern to copy:

- `OnTrigger("<announcement>", function)` follows the round. The text must equal the script's `wm_announce` word for word, so change both together.
- `Wp.SetWaypointFlag("gate_NAME", "closed", true or false)` when a gate changes.
- `SetAvailableMapGoals` per stage. Goals out of reach must be off, or bots set out for them all the same.
- Limit users and camp times on `ATTACK_` and `DEFEND_` posts, or bots pile up.

Goal names such as `PLANT_Track_Switch` come from the entities' names in the map. Read them in the server log rather than guessing.

## Watch a round

```sh
python3 tools/omnibot_server.py start r1 PK3 --nav omnibot --track
python3 tools/omnibot_server.py bots r1 24
python3 tools/omnibot_rounds.py $XDG_RUNTIME_DIR/trainyard-omnibot/r1.log     # trainyard-bound
python3 tools/omnibot_server.py stop r1
```

It lists objective events, bots that stood still without a reason, and how much of the graph was visited. Run several rounds. Good when both teams leave their spawns, each objective has been done at least once, a round ends by objective or time, no script error (`callstack`, `.gm(`) shows, and nobody stands stuck. About half the waypoints were visited in four trainyard rounds; that is normal for bots that keep to main routes.
