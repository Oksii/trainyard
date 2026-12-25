"""Player movement constants, read from ET: Legacy's game code.

Every number here is the game's own; the file and symbol it comes from is
noted beside it so a change upstream can be checked. Nothing in this module is
fitted: the calibrated part of the speed model lives in routes.py.
"""

# g_client.c playerMins / playerMaxs: the standing hull about the origin.
HULL_MINS = (-18.0, -18.0, -24.0)
HULL_MAXS = (18.0, 18.0, 48.0)
# g_client.c: crouchMaxZ = maxs[2] - (standViewHeight - crouchViewHeight),
# with DEFAULT_VIEWHEIGHT 40 and CROUCH_VIEWHEIGHT 16 (bg_public.h).
CROUCH_MAXS_Z = HULL_MAXS[2] - (40 - 16)

# bg_local.h
STEPSIZE = 18.0
JUMP_VELOCITY = 270.0
MIN_WALK_NORMAL = 0.7
# bg_public.h DEFAULT_GRAVITY, g_main.c g_gravity default
GRAVITY = 800.0

# A jump rises v^2 / 2g, and PM_StepSlideMove still steps up STEPSIZE once the
# upward velocity is spent, so a ledge this high can be climbed.
JUMP_UP = JUMP_VELOCITY**2 / (2 * GRAVITY) + STEPSIZE

# PM_CrashLand: landing with delta = v^2 / 10000 above 38.75 hurts and clears the
# player's velocity. Below it a drop costs nothing, so routes may fall this far.
SAFE_DROP = 38.75 * 10000 / (2 * GRAVITY)

# g_main.c g_speed 320, scaled per stance in g_client.c ClientSpawn.
G_SPEED = 320.0
RUN_SPEED = G_SPEED * 0.8  # runSpeedScale
CROUCH_SPEED = G_SPEED * 0.25  # crouchSpeedScale
