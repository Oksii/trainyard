#!/bin/sh
# Loads one map in the client and runs the shots tools/ingame.py wrote into
# the homepath, then quits:
#
#   shoot <map> <width>x<height> <timeout>
#
# Mounts: the install at /game (read-only), the map's pk3 at /map, a fresh
# homepath at /shots. The client's log is written to /shots/client.log.
set -eu

map=$1 size=$2 limit=$3
w=${size%x*} h=${size#*x}

# A basepath holding only the retail paks, the map's pk3 and the mod: the
# install's own cfgs (autoexec.cfg, etconfig.cfg and the per-map autoexecs)
# are its owner's settings, and the shots are taken with the game's defaults.
base=/tmp/base
mkdir -p "$base/etmain" "$base/legacy"
for pak in pak0 pak1 pak2; do
    ln -s "/game/etmain/$pak.pk3" "$base/etmain/"
done
ln -s /map/*.pk3 "$base/etmain/"
for f in /game/legacy/*.pk3 /game/legacy/*.so; do
    ln -s "$f" "$base/legacy/"
done

# A fresh homepath runs the recommended preset and restarts the renderer
# after the command line; here it runs first, so the restart comes before the
# map rather than during its load. Xvfb has no gamma ramp, so gamma goes into
# the image (r_ignorehwgamma), as on a display without one.
timeout "$limit" xvfb-run -a -s "-screen 0 ${w}x${h}x24" /game/etl.x86_64 \
    +set fs_basepath "$base" +set fs_homepath /shots +set fs_game legacy \
    +set com_recommendedSet 1 +set com_introPlayed 1 +set com_ignorecrash 1 \
    +set r_mode -1 +set r_customwidth "$w" +set r_customheight "$h" +set r_fullscreen 0 \
    +set r_ignorehwgamma 1 \
    +exec preset_high.cfg +exec ingame/settings.cfg +vid_restart \
    +devmap "$map" >/shots/client.log 2>&1
