"""Spawns and texts, as data. Units are game units, x east, y north, z up. A
rect is (x0, y0, x1, y1) with x0 < x1 and y0 < y1.
"""

from dataclasses import dataclass


@dataclass
class SpawnPoints:
    """Spawn points for one team, laid out on a grid inside rect."""

    team: str
    rect: tuple
    floor: int = 0
    facing: int = 90
    count: int = 8


@dataclass
class Spawn:
    """One spawn as limbo lists it: a team_WOLF_objective and the points around it.

    The engine puts a player on the active point nearest the spawn's marker, so
    `marker` (x, y, z) belongs among its points; it defaults to the first group's centre.
    """

    name: str
    points: list
    marker: tuple = None

    def marker_pos(self):
        if self.marker:
            return self.marker
        g = self.points[0]
        x0, y0, x1, y1 = g.rect
        return ((x0 + x1) // 2, (y0 + y1) // 2, g.floor + 40)


@dataclass
class Texts:
    """What players read: limbo briefing, objective descriptions and announcements."""

    briefing: str
    allied_win: str
    axis_win: str
    allied_desc: str
    axis_desc: str
