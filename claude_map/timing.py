"""How long a path takes at run and at strafe speed.

Run time is the path at plain running speed: no sprint, no jumps, the floor
any player beats. Strafe time is a strafe-jumper's: every straight leg starts
at run speed and builds toward the measured strafe speed, the gain fading as
it nears it (v = v_max - (v_max - v_run) e^(-s / RAMP)). A turn sharper than
TURN_RESET or a climb costs the built speed and the next leg starts over,
which is why long open runs favour strafers and stairs and tight corners do
not. A turn is judged over TURN_SCALE of path either side, not segment by
segment, so the grid's cell-sized zigzags are not turns. Legs start at run
speed, not sprint, because sprint is short-lived: bg_pmove.c drains a full
bar in 4 s (SPRINTTIME 20000 at 5000 a second) and every jump takes another
2500.

v_run is the game's (movement.py), and the measured speed histograms peak
there (250-275 ups). STRAFE_SPEED is the reference maps' attacking players'
mean speed while above the targets file's strafe threshold (400 ups), from
its pooled attack histogram. RAMP is the one fitted constant,
fitted to carries measured in played rounds.
"""

import math

import numpy as np

from . import movement as mv

STRAFE_SPEED = 471.0
RAMP = 2400.0
# A strafer bends through a gentler turn without breaking the jump rhythm.
TURN_RESET = math.radians(45)
# How far either side of a corner its heading change is judged. A path walked
# on a 16 u grid zigzags a cell at a time along diagonal walls, and a player
# runs straight past those; over 8 cells one cell of zigzag bends the heading
# under 8 degrees. It stays under one jump's travel at run speed (256 ups for
# 2 * 270 / 800 s, 173 u), so a heading held for a whole jump still counts.
TURN_SCALE = 128.0
# Steeper than this is a stair or a ramp, climbed at run speed.
CLIMB_SLOPE = 0.3


def run_time(points):
    return float(np.linalg.norm(np.diff(points, axis=0), axis=1).sum()) / mv.RUN_SPEED


def strafe_time(points, ramp=RAMP, v_max=STRAFE_SPEED, v0=mv.RUN_SPEED):
    return strafe_profile(points, ramp, v_max, v0)[-1]


def strafe_profile(points, ramp=RAMP, v_max=STRAFE_SPEED, v0=mv.RUN_SPEED):
    """Strafe time to reach each point of the path, from its first."""
    times = [0.0]
    built = 0.0  # distance into the current leg's ramp
    turn = turns(points)
    for i, (a, b) in enumerate(zip(points[:-1], points[1:])):
        d = b - a
        flat = math.hypot(d[0], d[1])
        # Falling takes its own time, sqrt(2h / g), however little ground it covers.
        fall = math.sqrt(-2 * d[2] / mv.GRAVITY) if d[2] < 0 else 0.0
        if turn[i]:
            built = 0.0
        if flat < 1e-6:
            times.append(times[-1] + fall)
            continue
        if d[2] > CLIMB_SLOPE * flat:
            times.append(times[-1] + math.hypot(flat, d[2]) / v0)
            built = 0.0
            continue
        # A fall covers ground at the speed carried into it.
        length = flat if d[2] < 0 else math.hypot(flat, d[2])
        ramp_t = _ramp_time(built + length, ramp, v_max, v0) - _ramp_time(built, ramp, v_max, v0)
        times.append(times[-1] + max(ramp_t, fall))
        built += length
    return times


def turns(points, scale=TURN_SCALE):
    """Which points the path turns sharply at.

    The heading into a point is taken from the path scale back to it, and out
    from it to the path scale on, so a turn is only one the path holds. A
    corner sharper than TURN_RESET sets off every point within scale of it;
    the sharpest of each such run is the turn.
    """
    xy = np.asarray(points, dtype=float)[:, :2]
    s = np.concatenate(([0.0], np.cumsum(np.linalg.norm(np.diff(xy, axis=0), axis=1))))

    def at(d):
        return np.stack([np.interp(d, s, xy[:, 0]), np.interp(d, s, xy[:, 1])], axis=1)

    into, out = xy - at(s - scale), at(s + scale) - xy
    norm = np.linalg.norm(into, axis=1) * np.linalg.norm(out, axis=1)
    cos = np.einsum("ij,ij->i", into, out) / np.where(norm > 0, norm, 1)
    angle = np.where(norm > 0, np.arccos(np.clip(cos, -1, 1)), 0.0)
    turn = np.zeros(len(xy), dtype=bool)
    run = []
    for i in np.flatnonzero(angle > TURN_RESET):
        if run and s[i] - s[run[-1]] > scale:
            turn[max(run, key=angle.__getitem__)] = True
            run = []
        run.append(i)
    if run:
        turn[max(run, key=angle.__getitem__)] = True
    return turn


def _ramp_time(s, ramp, v_max, v0):
    """Time to cover s from the start of a leg: the integral of 1 / v(s)."""
    gap = v_max - v0
    return (s + ramp * math.log((v_max - gap * math.exp(-s / ramp)) / v0)) / v_max
