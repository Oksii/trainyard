"""The command map's place in the world and its shaders.

ET draws the command map from levelshots/<name>_cc.tga and pins it to the
world with worldspawn's mapcoordsmins (top left) and mapcoordsmaxs (bottom
right). The square covers the bounds, so the image is never stretched. The
image itself is drawn by tools/trainyard_cmap.py.
"""


def square(layout):
    """(left, top, right, bottom) in world units: a square around the bounds."""
    x0, y0, x1, y1 = layout.bounds
    side = max(x1 - x0, y1 - y0)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    return cx - side / 2, cy + side / 2, cx + side / 2, cy - side / 2


def mapcoords(layout):
    left, top, right, bottom = square(layout)
    return {"mapcoordsmins": f"{left:g} {top:g}", "mapcoordsmaxs": f"{right:g} {bottom:g}"}


def shader(name):
    """The two shaders cgame asks for beside the image: the automap and the faded overlay."""
    image = f"levelshots/{name}_cc.tga"
    return (
        f"levelshots/{name}_cc_automap\n"
        "{\n\tnopicmip\n\tnocompress\n\tnomipmaps\n"
        f"\t{{\n\t\tclampmap {image}\n\t\tdepthFunc equal\n\t\trgbGen identity\n\t}}\n"
        "}\n\n"
        f"levelshots/{name}_cc_trans\n"
        "{\n\tnopicmip\n\tnocompress\n\tnomipmaps\n"
        f"\t{{\n\t\tclampmap {image}\n\t\tblendfunc blend\n\t\trgbGen identity\n\t\talphaGen vertex\n\t}}\n"
        "}\n"
    )
