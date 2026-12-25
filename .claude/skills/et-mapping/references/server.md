# Local test server

`tools/omnibot_server.py` runs ET: Legacy's server in the `oksii/etlegacy:latest` container with the map mounted. It takes any map; the pk3 must be called `NAME.pk3`.

```sh
python3 tools/omnibot_server.py start r1 PK3 --nav omnibot               # no network at all
python3 tools/omnibot_server.py start r1 PK3 --nav omnibot --port 27970  # to join from this machine
python3 tools/omnibot_server.py say r1 "status" "map_restart 0"          # console commands
python3 tools/omnibot_server.py log r1 "goals loaded|error"              # its log, filtered
python3 tools/omnibot_server.py bots r1 24                               # bots in all
python3 tools/omnibot_server.py stop r1
```

- `r1` is the container's name. `start` first removes any container of that name, so choose your own.
- With `--port` it listens on 127.0.0.1 only: `/connect 127.0.0.1:27970`. Without, nobody can join.
- `--track` logs each bot's place once a second, for `tools/omnibot_rounds.py` and `bench.py spots`.
- Logs are in `$XDG_RUNTIME_DIR/trainyard-omnibot/r1.log`; `OMNIBOT_RUN` moves that folder.
- It starts with a 5 s warmup and `sv_pure 0`. A restart follows about 30 s in and reloads Omni-bot's scripts.
- Stop what you started when done.

**A client can only join a server of its own mod version.** If the image's differs from the install's, run the install's server in the container. The command line has no switch for it:

```sh
python3 -c "import sys, pathlib; sys.path.insert(0, 'tools'); import omnibot_server as s; s.start('r1', 'PK3', nav='omnibot', port=27970, etl=pathlib.Path.home()/'Games/ETLegacy-dev')"
```

`cheats=True` there starts it with `devmap`.

## No server needed

`/devmap NAME` in the client is enough for looks and a review demo. Scripted checks use the headless client: `python3 tools/ingame.py NAME --offscreen --pk3 PK3` for screenshots at `views/NAME.json`, and `check_trainyard.py` for objectives. `ingame.py` without `--offscreen` does the same in a container.

## A server for other players

Not done from this repo yet. The image's own README documents it: mount a folder of pk3s at `/maps`, name the map in `MAPS` and `STARTMAP`, publish the UDP port, and use the `stable` tag for play. The user runs live servers of their own; leave those to them. Give a server the versioned pk3, and give players a way to download it.

Server cost with bots: `serverload.py` in [performance.md](performance.md).
