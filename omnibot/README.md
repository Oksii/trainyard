# Omni-bot files for trainyard

| File | What it is |
| --- | --- |
| `trainyard.way` | The waypoints Omni-bot loads (2844 waypoints, 10721 links). |
| `trainyard.gm` | The goal script: opens and closes the gates, moves both teams from the switch to the carriage to the beacon. |
| `trainyard_goals.gm` | The posts each team takes around the switch, the carriage and the beacon. |
| `trainyard.way.csv` | The waypoints as text, the form `waypoint_import` reads. Only needed to make the `.way`. |

To install, copy the first three to `legacy/omni-bot/et/nav/` on the server and
turn bots on (`omnibot_enable 1`). Clients need nothing.

After a change to walkable ground, make them again from the new build:

    python3 tools/trainyard_waypoints.py build/trainyard/trainyard.pk3 omnibot
    python3 tools/omnibot_server.py start wp build/trainyard/trainyard.pk3 --nav omnibot
    python3 tools/omnibot_server.py import wp trainyard omnibot
    python3 tools/omnibot_server.py stop wp

To watch a round without a client, and see what the bots did:

    python3 tools/omnibot_server.py start r1 build/trainyard/trainyard.pk3 --nav omnibot --track
    python3 tools/omnibot_server.py bots r1 24
    python3 tools/omnibot_rounds.py ${XDG_RUNTIME_DIR}/trainyard-omnibot/r1.log

The posts and objectives keep bots on the main routes: about half of the waypoints
saw a bot in four rounds. The bots are for load, not for balance conclusions.
