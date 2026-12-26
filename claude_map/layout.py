"""Spawns and texts, as data. Units are game units, x east, y north, z up. A
rect is (x0, y0, x1, y1) with x0 < x1 and y0 < y1.
"""

from dataclasses import dataclass


@dataclass
class Texts:
    """What players read: limbo briefing, objective descriptions and announcements."""

    briefing: str
    allied_win: str
    axis_win: str
    allied_desc: str
    axis_desc: str
