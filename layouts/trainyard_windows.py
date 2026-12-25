"""Painted windows for Trainyard (after).

Each window is one opaque face, a concrete sill and a steel lintel in place of
the old stitched glass, sill, head, mullions and transom: 26 triangles
against 72-86, none blended. Each kind of building has its own look and every
look comes in variants that take turns along a facade, so no two neighbours
repeat. The images are painted by tools/winpaint.py and were proved in
tools/wintest.py.
"""

# name: (painter, its keywords, lit, portrait image)
WINDOWS = {
    'factory_a': ('factory', dict(seed=1), False, False),
    'factory_b': ('factory', dict(seed=2, broken=1), False, False),
    'factory_c': ('factory', dict(cols=5, rows=4, seed=3, broken=3), False, False),
    'factory_lit_a': ('factory', dict(lit=True, seed=1, blackout=3), True, False),
    'factory_lit_b': ('factory', dict(lit=True, cols=5, rows=4, seed=4, blackout=2), True, False),
    'tall_a': ('factory', dict(cols=3, rows=5, size=(192, 256), seed=9), False, True),
    'tall_b': ('factory', dict(cols=3, rows=5, size=(192, 256), seed=10, broken=1), False, True),
    'tall_c': ('factory', dict(cols=4, rows=6, size=(192, 256), seed=11, broken=3), False, True),
    'tall_lit_a': ('factory', dict(lit=True, cols=3, rows=5, size=(192, 256), seed=9, blackout=2), True, True),
    'small_a': ('factory', dict(cols=4, rows=3, seed=7, broken=1), False, False),
    'small_b': ('factory', dict(cols=4, rows=3, seed=8, broken=2), False, False),
    'blackout_a': ('factory', dict(blackout=24, broken=0, seed=5), False, False),
    'boarded_a': ('boarded', dict(seed=3), False, False),
    'boarded_b': ('boarded', dict(seed=6), False, False),
    'green_a': ('sash', dict(seed=5), False, True),
    'green_wide': ('sash', dict(seed=12, size=(256, 192)), False, False),
    'green_lit': ('sash', dict(lit=True, seed=5), True, True),
    'grey_wide': ('sash', dict(seed=8, paint=(110, 104, 92), size=(256, 192)), False, False),
    'grey_lit_wide': ('sash', dict(lit=True, seed=8, paint=(110, 104, 92), size=(256, 192)), True, False),
    'brown_a': ('sash', dict(seed=14, paint=(92, 62, 44)), False, True),
    'brown_b': ('sash', dict(seed=15, paint=(92, 62, 44), curtain=False), False, True),
    'brown_lit': ('sash', dict(lit=True, seed=14, paint=(92, 62, 44)), True, True),
}
# Looks per kind of building: (wide, tall, lit wide, lit tall) variant lists.
FACTORY = (['factory_a', 'factory_b', 'factory_c'], ['tall_a', 'tall_b', 'tall_c'],
           ['factory_lit_a', 'factory_lit_b'], ['tall_lit_a'])
SMALL = (['small_a', 'small_b'], ['tall_a', 'tall_b'], ['factory_lit_a'], ['tall_lit_a'])
STORE = (['small_a', 'boarded_a', 'small_b', 'boarded_b'], ['tall_b', 'tall_c'], ['factory_lit_b'], ['tall_lit_a'])
BLIND = (['factory_a', 'blackout_a', 'factory_c', 'blackout_a'], ['tall_a', 'tall_c'], ['factory_lit_a'], ['tall_lit_a'])
BOARDED = (['boarded_a', 'boarded_b'], ['boarded_a', 'boarded_b'], ['factory_lit_b'], ['tall_lit_a'])
GREEN_SASH = (['green_wide'], ['green_a'], ['green_lit'], ['green_lit'])
GREY_SASH = (['grey_wide'], ['grey_wide'], ['grey_lit_wide'], ['grey_lit_wide'])
BROWN_SASH = (['brown_a', 'brown_b'], ['brown_a', 'brown_b'], ['brown_lit'], ['brown_lit'])
def window_board(name):
    painter, keys, lit, portrait = WINDOWS[name]
    def paint():
        import winpaint
        return getattr(winpaint, painter)(**keys)
    return paint


def window_glow(name):
    painter, keys, lit, portrait = WINDOWS[name]
    def paint():
        import winpaint
        rest = {k: v for k, v in keys.items() if k != 'lit'}
        return getattr(winpaint, painter+'_glow')(**rest)
    return paint


def shaders():
    out = []
    for name, (_, _, lit, _) in WINDOWS.items():
        if lit:
            out.append(f"""
textures/ty_switch/win_{name}
{{
    qer_editorimage textures/ty_switch/win_{name}.jpg
    q3map_surfacelight 120
    surfaceparm nomarks
    {{
        map $lightmap
        rgbGen identity
    }}
    {{
        map textures/ty_switch/win_{name}.jpg
        blendFunc GL_DST_COLOR GL_ZERO
        rgbGen identity
    }}
    {{
        map textures/ty_switch/win_{name}_glow.jpg
        blendFunc GL_ONE GL_ONE
    }}
}}
""")
    return ''.join(out)




def boards():
    """(name, painter) for every image the windows use."""
    return [*[('win_'+n, window_board(n)) for n in WINDOWS],
            *[('win_'+n+'_glow', window_glow(n)) for n in WINDOWS if WINDOWS[n][2]]]


def image(name):
    """The texture and its pixel size for a variant."""
    return 'ty_switch/win_'+name, (192, 256) if WINDOWS[name][3] else (256, 192)


# Plan rectangles (u0, v0, u1, v1) of the buildings and the look each takes;
# the first that holds a window wins, and FACTORY is the default.
BUILDINGS = [
    ((209, 930, 231, 971), BROWN_SASH),     # the plain block north of the right approach
    ((150, 965, 231, 1007), FACTORY),       # Railworks
    # The freight office ends at the monitor building's west wall (u 262), whose windows are the bays'.
    ((228, 1030, 261.9, 1140), GREEN_SASH), # freight office
    ((252, 1090, 267, 1140), GREEN_SASH),   # its south range
    ((80, 985, 125, 995), SMALL),           # backdrop north of the depot
    ((386, 995, 395, 1010), GREY_SASH),     # gate office
    ((387, 985, 392, 995), STORE),          # pump annex
    ((376, 1055, 402, 1100), SMALL),        # canal warehouse
    ((262, 930, 296, 936), BLIND),          # north warehouse
    ((270, 1110, 278, 1146), BOARDED),      # canal-end warehouse, high up
    ((259, 934, 263, 938), BROWN_SASH),     # the north outbuilding
    ((240, 940, 392, 966), STORE),          # sheds along the north
    ((392, 1030, 407, 1033), GREEN_SASH),   # signal house
    ((244, 1030, 311, 1090), FACTORY),      # monitor roof bays
    ((245, 1005, 256, 1030), BLIND),        # the high block west of the switch
]
