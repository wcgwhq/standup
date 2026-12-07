# The room /wrapped/ ends on, as meshes. Run by Blender, never by the site:
#
#   Blender -b --python scripts/room/room.py -- --bake [--samples 256] [--out DIR]
#   Blender -b --python scripts/room/room.py -- --render out.png [--sun 0.3] [--samples 96] [--turn DEGREES_RIGHT] [--from X,Z]
#
# (Blender is /Applications/Blender.app/Contents/MacOS/Blender.) `--bake` writes what the page
# draws (src/lib/wrapped-room.ts):
#
#   public/wrapped/room/room.bin.gz every corner of every mesh, and the triangles between them
#   public/wrapped/room/light.webp  the light that reaches each surface, in eight pictures laid
#                                   out over the surfaces themselves (not over a view): from the
#                                   sky, from the lamps and the display, bounced from the moon,
#                                   and bounced from the sun at five points of its day
#   public/wrapped/room/*.webp      the photographs the paints wear
#   src/data/wrapped-room.json      which triangles wear which paint, and how bright each of the
#                                   eight pictures is
#
# It path-traces on the CPU. `--render` is a picture straight out of Blender, to judge the room by.
#
# The furniture that is not built here comes from Poly Haven (polyhaven.com), which gives its
# models and textures to the public domain (CC0). MODELS and PLANTS list them; each is fetched
# once into node_modules/.cache/room-models. The surfaces are Poly Haven's too, kept in
# scripts/room-textures: the floor (laminate_floor_02), the deck (weathered_brown_planks), the
# plaster (beige_wall_001), the oak (oak_veneer_01), the walnut (walnut_veneer_02), the jute rug
# (hessian_380), the sofa (curly_teddy_natural), the throw (waffle_pique_cotton) and the curtains
# (rough_linen, made paler). Only rug.webp, the wool under the sofa, is not: it was made with
# Amplifiers.
#
# Everything is measured in the room's own coordinates, in metres: x along the poster's wall
# (which is z = 0), y up from the floor, z out of that wall into the room. The glass wall is
# x = -2. Blender has z up, so `to_blender` turns every mesh once, when it is made.

import gzip
import json
import math
import os
import shutil
import subprocess
import sys
import time

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.dirname(os.path.dirname(HERE))
TEXTURES = os.path.join(SITE, 'scripts', 'room-textures')
PUBLIC = os.path.join(SITE, 'public', 'wrapped')
CACHE = os.path.join(SITE, 'node_modules', '.cache', 'room-models')
CWEBP = shutil.which('cwebp') or '/opt/homebrew/bin/cwebp'


def turned(angle):
    """A turn about y, the way the room measures one: x swings toward z."""
    c, s = math.cos(angle), math.sin(angle)
    return Matrix(((c, 0, -s, 0), (0, 1, 0, 0), (s, 0, c, 0), (0, 0, 0, 1)))


def moved(v):
    return Matrix.Translation(Vector(v))


# ---- where things are ----------------------------------------------------------------------

ROOM = dict(x0=-2.0, x1=5.0, z0=0.0, z1=8.0, high=3.6)
DEEP = 0.22  # how thick the glass wall is
# The sliding doors: from the floor to `top`, four leaves between z0 and z1.
DOORS = dict(z0=0.9, z1=5.7, top=3.3, leaves=4)
DECK = dict(deep=4.2, z0=-4.0, z1=12.0, top=-0.015, steps=(0.0, 6.6))
# A board of the deck, and the photograph they are all cut from: thirteen boards, one above the
# other, 1.8 m of each. `first` and `pitch` say where the boards lie down that photograph.
PLANK = dict(wide=0.14, gap=0.005, thick=0.028, tile=1.8, rows=13, first=158.8 / 2048, pitch=157.6 / 2048)
# The desk and what stands on it are measured as if the desk stood against the poster's wall,
# its sitter looking at that wall. ON_DESK then sets them in the room: facing the glass.
DESK = Vector((0.45, 0.74, 0.40))
HINGE = Vector((0.45, 0.864, 0.22))  # the middle of the display's lower edge
LEAN = 0.10
GLASS = dict(half=0.299, low=0.012, high=0.348)  # the display's glass, measured from the hinge in its own plane
LAMP = Vector((-0.2, 0.754, 0.22))
SHADE = Vector((0.02, 1.20, 0.34))
MUG = Vector((1.0, 0.754, 0.56))
BOOKS = Vector((0.93, 0.754, 0.22))
ON_DESK = moved((-0.7, 0, 3.0)) @ turned(-math.pi / 2) @ moved((-DESK.x, 0, -DESK.z))
OFF_DESK = ON_DESK.inverted()
CHAIR = Vector((0.4, 0.0, 2.55))
POSTER = dict(x=-0.8, y=1.5, half_w=0.28125, half_h=0.5)
RUG = dict(x=-0.35, z=2.9, half_w=1.5, half_d=1.7)
BALL = Vector((0.75, 0.10, 4.0))
BLOCKS = Vector((0.35, 0.01, 4.25))
PLANT = Vector((-1.3, 0.0, 0.55))
# The bookcase built into the poster's wall: cupboards to `counter`, open shelves above.
CASE = dict(x0=0.0, x1=5.0, bays=5, deep=0.30, base=0.42, counter=0.75, high=2.7, rows=(0.75, 1.23, 1.71, 2.19))
DOOR = dict(z0=5.7, z1=6.6, high=2.1)  # the way out, in the wall behind the bookcase's end
SOFA = dict(x=4.97, z=3.1, long=2.4, deep=0.98)
# Where people sit: a low table before the sofa, a rug under both, a lamp that reaches over, a globe above.
SEAT = dict(table=(3.3, 3.1), rug=(3.5, 3.1, 1.2, 1.75), lamp=(4.6, 4.85), reach=(3.95, 1.62, 4.45))
SLATS = dict(z0=1.0, z1=5.2, high=2.7)  # battens on the wall behind the sofa
SIDE_LAMP = Vector((0.75, 0.68, 7.72))  # on the sideboard
# The other lamps. No light hangs from the ceiling: the room is lit from low down, a pool at a time.
READING_LAMP = Vector((2.35, 0.548, 1.15))  # on the table by the lounge chair
CORNER_LAMP = Vector((-0.55, 0.0, 7.5))  # on the floor, between the palm and the sideboard
SCONCES = ((Vector((3.6, 1.7, 8.0)), Vector((0, 0, -1))), (Vector((5.0, 1.7, 7.2)), Vector((-1, 0, 0))))  # where each is fixed, and which way it stands out
BEAMS = (0.8, 2.4, 4.0, 5.6, 7.2)
EYE = Vector((3.4, 1.4, 6.0))
TURN = math.radians(50)
# The garden outside: a lawn from the deck to a white fence, with a gate in it straight out from
# the steps. Past the fence, shrubs and a line of trees on three sides: this is a back garden, and
# the meadow beyond it is not to be seen from the house.
FENCE = dict(x=-26.0, z0=-14.0, z1=22.0, high=1.0, gate=(2.6, 4.0))
# The land. The page grows its grass on the same ground (src/lib/wrapped-room.ts reads these
# numbers), so `ground` there and here must stay one sum: a foot below the deck, a slow fall
# away past the fence, waves (how fast each runs along x and z, where it starts, how high, and
# between which distances from the doors it comes in), a knoll (x, z, height, width) and the far
# hills (height, and between which distances they rise). `lawn` is the garden's ground (x from
# the fence to the house, then z), `deck` the deck's edge and its two ends.
LAND = dict(
    middle=(ROOM['x0'] - DEEP, 3.3),
    edge=FENCE['x'],
    foot=-0.45,
    fall=(1.6, 2.0, 60.0),
    waves=((0.11, 0.07, 0.7, 0.35, 30.0, 55.0), (-0.05, 0.09, 2.1, 0.9, 32.0, 75.0), (0.023, -0.031, 4.0, 3.0, 50.0, 160.0), (0.011, 0.016, 1.3, 7.0, 120.0, 300.0)),
    knoll=(-41.0, -22.0, 3.0, 13.0),
    ridge=(8.0, 150.0, 400.0),
    reach=420.0,
    lawn=(FENCE['x'], ROOM['x0'] - DEEP, FENCE['z0'], FENCE['z1']),
    deck=(ROOM['x0'] - DEEP - DECK['deep'], DECK['z0'], DECK['z1']),
)
WALKERS = (-19.5, 0.8)  # on the lawn, far down the garden


def ease(a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def ground(x, z):
    """How high the land is at a place."""
    cx, cz = LAND['middle']
    r = math.hypot(x - cx, z - cz)
    drop, near, far = LAND['fall']
    h = LAND['foot'] - drop * ease(near, far, max(0.0, LAND['edge'] - x))
    for kx, kz, phase, high, r0, r1 in LAND['waves']:
        h += high * math.sin(kx * x + kz * z + phase) * ease(r0, r1, r)
    kx, kz, high, wide = LAND['knoll']
    h += high * math.exp(-((x - kx) ** 2 + (z - kz) ** 2) / (2 * wide * wide))
    high, r0, r1 = LAND['ridge']
    return h + high * ease(r0, r1, r) * (0.55 + 0.45 * math.sin(2.3 * math.atan2(z - cz, cx - x) + 0.8))


def sun_toward(u):
    """Toward the sun at a point of its day, 0 at sunrise and 1 at sunset."""
    height, bearing = math.radians(4 + 15 * math.sin(math.pi * u)), math.radians(35 - 22 * u)
    return Vector((-math.cos(height) * math.cos(bearing), math.sin(height), math.cos(height) * math.sin(bearing)))


# ---- paint -----------------------------------------------------------------------------------
# name: colour, roughness, metal, and for a photograph its file in public/wrapped ("poster" is
# the poster the page names), how it repeats, and a tint. `thin` is how much light a sheet lets
# through, `gloss` how much of the room a floor gives back, `relief` a second picture of the same
# surface: its slopes in red and green and its roughness in blue. The models add their own paints as they are stood in the room.

PAINT = {
    'wall': dict(colour=(0.84, 0.8, 0.73), rough=0.85, picture='room/wall.webp', relief='room/wall-n.webp', wrap='repeat'),
    'white': dict(colour=(0.82, 0.8, 0.76), rough=0.7),
    'ceiling': dict(colour=(0.87, 0.85, 0.81), rough=0.9),
    'floor': dict(colour=(0.6, 0.5, 0.38), rough=0.4, picture='room/floor.webp', relief='room/floor-n.webp', wrap='repeat', gloss=0.8, tint=(1.2, 1.17, 1.12)),
    'deck': dict(colour=(0.4, 0.3, 0.22), rough=0.75, picture='room/deck.webp', relief='room/deck-n.webp', wrap='repeat'),
    'oak': dict(colour=(0.55, 0.4, 0.25), rough=0.45, picture='room/oak.webp', relief='room/oak-n.webp', wrap='repeat'),
    'walnut': dict(colour=(0.3, 0.2, 0.13), rough=0.5, picture='room/walnut.webp', relief='room/walnut-n.webp', wrap='repeat', tint=(0.62, 0.5, 0.42)),
    'rug': dict(colour=(0.62, 0.5, 0.36), rough=1.0, picture='room/jute.webp', relief='room/jute-n.webp', wrap='repeat'),
    'wool': dict(colour=(0.6, 0.55, 0.45), rough=1.0, picture='room/rug.webp', relief='room/rug-n.webp', wrap='repeat'),
    'steel': dict(colour=(0.035, 0.035, 0.035), rough=0.45),
    'frame': dict(colour=(0.045, 0.045, 0.045), rough=0.5),
    'alu': dict(colour=(0.62, 0.63, 0.65), rough=0.35, metal=1.0),
    'black': dict(colour=(0.03, 0.03, 0.03), rough=0.4),
    'screen': dict(colour=(0.02, 0.02, 0.02), rough=0.1, glow=(0.93, 0.94, 0.92), power=1.2),
    'cloth': dict(colour=(0.30, 0.285, 0.265), rough=1.0),
    'plastic': dict(colour=(0.04, 0.04, 0.04), rough=0.5),
    'chrome': dict(colour=(0.8, 0.8, 0.8), rough=0.15, metal=1.0),
    'poster': dict(colour=(0.8, 0.8, 0.8), rough=0.6, picture='poster'),
    'leaf': dict(colour=(0.07, 0.16, 0.04), rough=0.35, thin=0.7),
    'stem': dict(colour=(0.17, 0.12, 0.08), rough=0.8),
    'pot': dict(colour=(0.52, 0.25, 0.14), rough=0.85),
    'soil': dict(colour=(0.03, 0.024, 0.018), rough=1.0),
    'linen': dict(colour=(0.66, 0.63, 0.56), rough=0.9),
    'sofa': dict(colour=(0.82, 0.75, 0.66), rough=1.0, picture='room/boucle.webp', relief='room/boucle-n.webp', wrap='repeat'),
    'throw': dict(colour=(0.75, 0.45, 0.05), rough=1.0, picture='room/waffle.webp', relief='room/waffle-n.webp', wrap='repeat'),
    'felt': dict(colour=(0.035, 0.032, 0.03), rough=1.0),
    'brass': dict(colour=(0.78, 0.57, 0.26), rough=0.3, metal=1.0),
    'mustard': dict(colour=(0.55, 0.36, 0.07), rough=0.8),
    'blue': dict(colour=(0.06, 0.12, 0.42), rough=0.8),
    'pages': dict(colour=(0.72, 0.69, 0.6), rough=0.9),
    'stoneware': dict(colour=(0.78, 0.76, 0.72), rough=0.35),
    'coffee': dict(colour=(0.05, 0.026, 0.012), rough=0.05),
    'ball': dict(colour=(0.6, 0.1, 0.05), rough=0.4),
    'block': dict(colour=(0.56, 0.42, 0.26), rough=0.6),
    'block_blue': dict(colour=(0.07, 0.16, 0.45), rough=0.5),
    'block_yellow': dict(colour=(0.7, 0.5, 0.08), rough=0.5),
    'bulb': dict(colour=(1.0, 0.9, 0.8), rough=0.5, glow=(1.0, 0.58, 0.26), power=30.0, shown=6.0),
    # What else glows, and how bright the page shows it: a linen shade lit from inside, a globe of white glass, a strip of light.
    'shade': dict(colour=(0.8, 0.74, 0.62), rough=0.9, glow=(1.0, 0.72, 0.42), power=2.2, shown=1.5),
    'globe': dict(colour=(0.9, 0.88, 0.84), rough=0.3, glow=(1.0, 0.8, 0.58), power=9.0, shown=2.6),
    'shelf': dict(colour=(1.0, 0.9, 0.8), rough=0.5, glow=(1.0, 0.7, 0.42), power=2.2, shown=3.0),
    'led': dict(colour=(1.0, 0.9, 0.8), rough=0.5, glow=(1.0, 0.68, 0.38), power=10.0, shown=4.0),
    'curtain': dict(colour=(0.82, 0.79, 0.72), rough=1.0, thin=0.6, picture='room/linen.webp', relief='room/linen-n.webp', wrap='repeat'),
    'spines': dict(colour=(0.5, 0.4, 0.3), rough=0.7, picture='room/spines.webp'),
    'joist': dict(colour=(0.02, 0.017, 0.014), rough=1.0),
    'picket': dict(colour=(0.8, 0.79, 0.76), rough=0.6),
    'stone': dict(colour=(0.34, 0.32, 0.29), rough=0.9),
    'grass': dict(colour=(0.13, 0.2, 0.04), rough=1.0),
    'skin': dict(colour=(0.5, 0.33, 0.24), rough=0.7),
    'shirt': dict(colour=(0.72, 0.71, 0.68), rough=0.9),
    'denim': dict(colour=(0.07, 0.1, 0.2), rough=0.9),
}
# Two more of the posters, framed on the wall behind: the file of each and where its middle hangs along that wall.
FRAMED = (('03', 2.25), ('08', 1.25), ('14', 0.25))
for _file, _ in FRAMED:
    PAINT['framed_' + _file] = dict(colour=(0.8, 0.8, 0.8), rough=0.6, picture=_file + '.webp')
# The colours books come in, four across and four down in spines.webp.
SPINES = (
    (0.62, 0.58, 0.5), (0.5, 0.46, 0.38), (0.7, 0.68, 0.62), (0.45, 0.28, 0.06),
    (0.36, 0.1, 0.05), (0.1, 0.17, 0.1), (0.04, 0.08, 0.18), (0.2, 0.04, 0.04),
    (0.05, 0.05, 0.055), (0.25, 0.32, 0.36), (0.5, 0.42, 0.28), (0.2, 0.12, 0.07),
    (0.36, 0.33, 0.27), (0.42, 0.2, 0.15), (0.14, 0.19, 0.22), (0.58, 0.52, 0.36),
)


def laid(paint, p, n):
    """Where a point of a painted face falls on its photograph."""
    if paint == 'wall':
        if abs(n.z) > 0.5:
            return (p.x / 2.4, p.y / 2.4)
        return (p.z / 2.4, p.y / 2.4)
    if paint == 'floor':
        return ((p.x + 2.0) / 1.7, p.z / 1.7)
    if paint in ('oak', 'walnut'):
        # The grain runs along x, and up a face that looks along x.
        if abs(n.x) > 0.6:
            return (p.y / 1.2, p.z / 1.2)
        if abs(n.y) > 0.6:
            return ((p.x + 0.3) / 1.2, p.z / 1.2)
        return ((p.x + 0.3) / 1.2, p.y / 1.2)
    if paint == 'rug':
        return (p.x / 0.6, p.z / 0.6)
    if paint == 'wool':
        return (p.x / 0.9, p.z / 0.9)
    if paint in ('sofa', 'throw'):
        # Cloth, laid on whichever way a face looks.
        k = 0.6 if paint == 'sofa' else 0.3
        if abs(n.y) > 0.6:
            return (p.x / k, p.z / k)
        if abs(n.x) > 0.6:
            return (p.z / k, p.y / k)
        return (p.x / k, p.y / k)
    if paint == 'curtain':
        return (p.z / 0.5, p.y / 0.5)
    if paint == 'poster':
        return ((p.x - POSTER['x']) / POSTER['half_w'] * 0.5 + 0.5, (p.y - POSTER['y']) / POSTER['half_h'] * 0.5 + 0.5)
    if paint == 'screen':
        q = p - HINGE
        return ((q.x + GLASS['half']) / (2 * GLASS['half']), (math.cos(LEAN) * q.y - math.sin(LEAN) * q.z - GLASS['low']) / (GLASS['high'] - GLASS['low']))
    return (0.0, 0.0)


# ---- shapes: each gives (points, faces, smooth) in its own space -----------------------------


def lathe(profile, around=40, sweep=2 * math.pi):
    """A profile of (radius, height) spun about y."""
    points, faces = [], []
    closed = abs(sweep - 2 * math.pi) < 1e-6
    rings = around if closed else around + 1
    for i in range(rings):
        a = sweep * i / around
        for r, y in profile:
            points.append(Vector((r * math.cos(a), y, r * math.sin(a))))
    n = len(profile)
    for i in range(around):
        j = (i + 1) % rings
        for k in range(n - 1):
            a, b, c, d = i * n + k, i * n + k + 1, j * n + k + 1, j * n + k
            if profile[k][0] < 1e-9 and profile[k + 1][0] < 1e-9:
                continue
            if profile[k][0] < 1e-9:
                faces.append((a, b, c))
            elif profile[k + 1][0] < 1e-9:
                faces.append((a, b, d))
            else:
                faces.append((a, b, c, d))
    return points, faces, True


def arc(radius, start, end, steps, at=(0.0, 0.0)):
    """Points of a circle in the (radius, height) plane, for lathe profiles."""
    return [
        (at[0] + radius * math.cos(start + (end - start) * i / steps), at[1] + radius * math.sin(start + (end - start) * i / steps))
        for i in range(steps + 1)
    ]


def post(low, high, r, edge=0.0, around=32):
    """An upright cylinder, its rims eased by `edge`."""
    if edge > 0:
        profile = [(0, low), (r - edge, low), (r, low + edge), (r, high - edge), (r - edge, high), (0, high)]
    else:
        profile = [(0, low), (r, low), (r, high), (0, high)]
    points, faces, _ = lathe(profile, around)
    return points, faces, 'angle'


def ball(r, around=40, up=20):
    return lathe(arc(r, -math.pi / 2, math.pi / 2, up), around)


def cushion(half, square=0.45, around=40, up=20):
    """Something stuffed: a ball pressed toward a box, so its faces stay a little full and its edges round."""
    points, faces, _ = ball(1.0, around, up)

    def press(k):
        return math.copysign(abs(k) ** square, k)

    return [Vector((half[0] * press(p[0]), half[1] * press(p[1]), half[2] * press(p[2]))) for p in points], faces, True


def capsule(a, b, r, around=16):
    """A rod with round ends from a to b."""
    a, b = Vector(a), Vector(b)
    length = (b - a).length
    profile = arc(r, -math.pi / 2, 0, 5, (0, 0)) + arc(r, 0, math.pi / 2, 5, (0, length))
    points, faces, _ = lathe(profile, around)
    turn = Vector((0, 1, 0)).rotation_difference(b - a).to_matrix().to_4x4()
    return [a + turn @ p for p in points], faces, True


def tube(path, radii, around=14):
    """A rod that follows a path, as thick at each point as `radii` says."""
    path = [Vector(p) for p in path]
    points, faces = [], []
    side = Vector((1, 0, 0))
    for i, at in enumerate(path):
        ahead = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
        side = (side - ahead * side.dot(ahead)).normalized()
        other = ahead.cross(side)
        for k in range(around):
            a = 2 * math.pi * k / around
            points.append(at + radii[i] * (math.cos(a) * side + math.sin(a) * other))
    for i in range(len(path) - 1):
        for k in range(around):
            j = (k + 1) % around
            faces.append((i * around + k, i * around + j, (i + 1) * around + j, (i + 1) * around + k))
    for end, order in ((0, -1), (len(path) - 1, 1)):
        points.append(path[end])
        for k in range(around):
            j = (k + 1) % around
            faces.append((len(points) - 1, end * around + (k if order > 0 else j), end * around + (j if order > 0 else k)))
    return points, faces, True


def rbox(half, r=0.0, steps=3, cuts=0, smooth='angle'):
    """A box with eased edges. `cuts` slices it along x, for boxes that will be bent."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.0)
    bmesh.ops.scale(bm, vec=Vector(half), verts=bm.verts)
    if cuts:
        along = [e for e in bm.edges if abs((e.verts[0].co - e.verts[1].co).x) > 1e-6]
        bmesh.ops.subdivide_edges(bm, edges=along, cuts=cuts, use_grid_fill=True)
    if r > 0:
        hard = [e for e in bm.edges if len(e.link_faces) == 2 and e.link_faces[0].normal.dot(e.link_faces[1].normal) < 0.5]
        bmesh.ops.bevel(bm, geom=hard, offset=r, segments=steps, profile=0.5, affect='EDGES')
    bm.normal_update()
    bm.verts.index_update()
    points = [v.co.copy() for v in bm.verts]
    faces = [tuple(v.index for v in f.verts) for f in bm.faces]
    bm.free()
    return points, faces, smooth


def sheet(across, up, shape):
    """A grid of across x up squares; `shape(u, v)` with u and v from 0 to 1 places each point."""
    points = [Vector(shape(i / across, j / up)) for j in range(up + 1) for i in range(across + 1)]
    faces = [
        (j * (across + 1) + i, j * (across + 1) + i + 1, (j + 1) * (across + 1) + i + 1, (j + 1) * (across + 1) + i)
        for j in range(up)
        for i in range(across)
    ]
    return points, faces, True


def quad(a, b, c, d, facing):
    """Four corners, wound so the face looks along `facing`."""
    a, b, c, d = Vector(a), Vector(b), Vector(c), Vector(d)
    if (b - a).cross(c - a).dot(Vector(facing)) < 0:
        b, d = d, b
    return [a, b, c, d], [(0, 1, 2, 3)], None


def numbers(seed):
    """A fixed run of numbers from 0 to 1, so the room comes out the same every time."""
    state = [seed]

    def nxt():
        state[0] = (state[0] * 1664525 + 1013904223) % 4294967296
        return state[0] / 4294967296

    return nxt


# ---- things: shapes gathered under a name, each face with its paint -----------------------------


class Thing:
    def __init__(self, name):
        self.name, self.points, self.faces = name, [], []

    def add(self, shape, paint, place=None, flip=False, solid=True, uv=None, lay=None):
        """
        Adds a shape. A solid one is closed, and is wound so its faces look outward. `uv` says
        where it falls on its photograph: one place for all of it, or one for each of its points;
        without it `laid` decides from where each point is, seen through `lay` if that is given.
        """
        points, faces, smooth = shape
        solid = solid and smooth is not None
        if solid:
            inside = sum(Vector(points[f[0]]).dot(Vector(points[f[i]]).cross(Vector(points[f[i + 1]]))) for f in faces for i in range(1, len(f) - 1))
            flip = inside < 0
        base = len(self.points)
        self.points += [place @ p if place else Vector(p) for p in points]
        for face in faces:
            face = tuple(base + i for i in (reversed(face) if flip else face))
            self.faces.append((face, paint, smooth, uv, lay, base))
        return self


def to_blender(p):
    return (p.x, -p.z, p.y)


_paints = {}


def paint_for(name, poster):
    if name in _paints:
        return _paints[name]
    spec = PAINT[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nodes, links = m.node_tree.nodes, m.node_tree.links
    shader = nodes['Principled BSDF']
    shader.inputs['Base Color'].default_value = (*spec['colour'], 1)
    shader.inputs['Roughness'].default_value = spec['rough']
    shader.inputs['Metallic'].default_value = spec.get('metal', 0.0)
    picture = spec.get('picture')
    if picture:
        file = poster if picture == 'poster' else os.path.join(PUBLIC, picture)
        image = nodes.new('ShaderNodeTexImage')
        image.image = bpy.data.images.load(file)
        colour = image.outputs['Color']
        if spec.get('wrap') == 'mirror':
            # Side by side with its own reflection, for ever; above and below, its last row.
            image.extension = 'EXTEND'
            at, split, fold, join = (nodes.new(kind) for kind in ('ShaderNodeUVMap', 'ShaderNodeSeparateXYZ', 'ShaderNodeMath', 'ShaderNodeCombineXYZ'))
            at.uv_map, fold.operation = 'picture', 'PINGPONG'
            fold.inputs[1].default_value = 1.0
            links.new(at.outputs['UV'], split.inputs['Vector'])
            links.new(split.outputs['X'], fold.inputs[0])
            links.new(fold.outputs['Value'], join.inputs['X'])
            links.new(split.outputs['Y'], join.inputs['Y'])
            links.new(join.outputs['Vector'], image.inputs['Vector'])
        if 'tint' in spec:
            mix = nodes.new('ShaderNodeMixRGB')
            mix.blend_type = 'MULTIPLY'
            mix.inputs['Fac'].default_value = 1.0
            mix.inputs['Color2'].default_value = (*spec['tint'], 1)
            links.new(colour, mix.inputs['Color1'])
            colour = mix.outputs['Color']
        links.new(colour, shader.inputs['Emission Color' if 'glow' in spec else 'Base Color'])
    if 'glow' in spec:
        if not picture:
            shader.inputs['Emission Color'].default_value = (*spec['glow'], 1)
        shader.inputs['Emission Strength'].default_value = spec['power']
    if name == 'leaf':
        shader.inputs['Subsurface Weight'].default_value = 0.0
    if name == 'cloth':
        shader.inputs['Sheen Weight'].default_value = 0.4
    _paints[name] = m
    return m


def make(thing, poster):
    """A Thing as a Blender object, turned to Blender's axes, with the picture coordinates laid."""
    mesh = bpy.data.meshes.new(thing.name)
    mesh.from_pydata([to_blender(p) for p in thing.points], [], [face[0] for face in thing.faces])
    names = []
    for _, paint, *_ in thing.faces:
        if paint not in names:
            names.append(paint)
    for name in names:
        mesh.materials.append(paint_for(name, poster))
    layer = mesh.uv_layers.new(name='picture')
    angled = False
    for poly, (face, paint, smooth, uv, lay, base) in zip(mesh.polygons, thing.faces):
        poly.material_index = names.index(paint)
        poly.use_smooth = bool(smooth)
        angled = angled or smooth == 'angle'
        n = Vector((poly.normal.x, poly.normal.z, -poly.normal.y))
        if lay:
            n = lay.to_3x3() @ n
        for loop, index in zip(poly.loop_indices, face):
            if isinstance(uv, tuple):
                layer.data[loop].uv = uv
            elif uv:
                layer.data[loop].uv = uv[index - base]
            else:
                layer.data[loop].uv = laid(paint, lay @ thing.points[index] if lay else thing.points[index], n)
    if angled:
        mesh.set_sharp_from_angle(angle=math.radians(35))
    mesh.update()
    made = bpy.data.objects.new(thing.name, mesh)
    bpy.context.scene.collection.objects.link(made)
    return made


# ---- the room ----------------------------------------------------------------------------------------


def shell():
    r, t = ROOM, Thing('shell')
    x0, x1, z0, z1, high = r['x0'], r['x1'], r['z0'], r['z1'], r['high']
    t.add(quad((x0, 0, z0), (x1, 0, z0), (x1, 0, z1), (x0, 0, z1), (0, 1, 0)), 'floor')
    t.add(quad((x0, 0, z0), (x1, 0, z0), (x1, high, z0), (x0, high, z0), (0, 0, 1)), 'wall')
    # The ceiling and the two walls behind the camera: seen only by someone who turns round.
    back = Thing('far')
    back.add(quad((x0, high, z0), (x1, high, z0), (x1, high, z1), (x0, high, z1), (0, -1, 0)), 'ceiling')
    back.add(quad((x0, 0, z1), (x1, 0, z1), (x1, high, z1), (x0, high, z1), (0, 0, -1)), 'wall')
    back.add(quad((x1, 0, z0), (x1, 0, z1), (x1, high, z1), (x1, high, z0), (-1, 0, 0)), 'wall')
    # The glass wall: what is left of it above the doors and at their two ends, the three faces
    # of the opening, and the track the doors run in.
    top, near, far = DOORS['top'], DOORS['z0'], DOORS['z1']
    for ya, yb, za, zb in ((top, high, z0, z1), (0, top, z0, near), (0, top, far, z1)):
        t.add(quad((x0, ya, za), (x0, ya, zb), (x0, yb, zb), (x0, yb, za), (1, 0, 0)), 'wall')
    out = x0 - DEEP
    t.add(quad((x0, top, near), (out, top, near), (out, top, far), (x0, top, far), (0, -1, 0)), 'white')
    t.add(quad((x0, 0, near), (out, 0, near), (out, top, near), (x0, top, near), (0, 0, 1)), 'white')
    t.add(quad((x0, 0, far), (out, 0, far), (out, top, far), (x0, top, far), (0, 0, -1)), 'white')
    t.add(quad((x0, 0, near), (out, 0, near), (out, 0, far), (x0, 0, far), (0, 1, 0)), 'frame')
    # Skirting where a wall meets the floor with nothing in the way.
    a, b = DOOR['z0'] - 0.07, DOOR['z1'] + 0.07
    for thing, centre, half in (
        (t, ((x0 + CASE['x0']) / 2, 0.045, 0.006), ((CASE['x0'] - x0) / 2, 0.045, 0.006)),
        (t, (x0 + 0.006, 0.045, near / 2), (0.006, 0.045, near / 2)),
        (t, (x0 + 0.006, 0.045, (far + z1) / 2), (0.006, 0.045, (z1 - far) / 2)),
        (back, (1.5, 0.045, z1 - 0.006), (3.5, 0.045, 0.006)),
        (back, (x1 - 0.006, 0.045, (CASE['base'] + SLATS['z0']) / 2), (0.006, 0.045, (SLATS['z0'] - CASE['base']) / 2)),
        (back, (x1 - 0.006, 0.045, (SLATS['z1'] + a) / 2), (0.006, 0.045, (a - SLATS['z1']) / 2)),
        (back, (x1 - 0.006, 0.045, (b + z1) / 2), (0.006, 0.045, (z1 - b) / 2)),
    ):
        thing.add(rbox(half, 0.002, 1), 'white', moved(centre))
    # The way out: its casing, the door itself and a lever.
    mid, tall = (DOOR['z0'] + DOOR['z1']) / 2, DOOR['high']
    for centre, half in (
        ((x1 - 0.012, tall / 2, DOOR['z0'] - 0.035), (0.012, tall / 2, 0.035)),
        ((x1 - 0.012, tall / 2, DOOR['z1'] + 0.035), (0.012, tall / 2, 0.035)),
        ((x1 - 0.012, tall + 0.035, mid), (0.012, 0.035, (DOOR['z1'] - DOOR['z0']) / 2 + 0.07)),
    ):
        back.add(rbox(half, 0.003, 1), 'white', moved(centre))
    back.add(rbox((0.006, tall / 2 - 0.004, (DOOR['z1'] - DOOR['z0']) / 2 - 0.004), 0.002, 1), 'oak', moved((x1 - 0.006, tall / 2, mid)))
    back.add(capsule((x1 - 0.05, 1.02, DOOR['z0'] + 0.07), (x1 - 0.05, 1.02, DOOR['z0'] + 0.19), 0.008), 'steel')
    back.add(post(0.0, 0.05, 0.022, 0.003), 'steel', moved((x1, 1.02, DOOR['z0'] + 0.07)) @ Matrix.Rotation(math.pi / 2, 4, 'Z'))
    return t, back


def husk():
    """
    What the room is built into: the ground under the floor, the roof over the ceiling and the
    thickness of every wall. Nobody sees it and the page never gets it. It is there for the bake,
    which lights the last finger's width of a floor from just past its edge: without something
    solid there, that is open sky, and the floor glows along the foot of the wall.
    """
    t = Thing('husk')
    x0, x1, z0, z1, high = ROOM['x0'], ROOM['x1'], ROOM['z0'], ROOM['z1'], ROOM['high']
    top, near, far = DOORS['top'], DOORS['z0'], DOORS['z1']
    out, w, e = x0 - DEEP, 0.3, 0.003
    for a, b in (
        ((out, -w - e, z0 - w), (x1 + w, -e, z1 + w)),
        ((out, high + e, z0 - w), (x1 + w, high + w + e, z1 + w)),
        ((out, -w, z0 - w - e), (x1 + w, high + w, z0 - e)),
        ((out, -w, z1 + e), (x1 + w, high + w, z1 + w + e)),
        ((x1 + e, -w, z0 - w), (x1 + w + e, high + w, z1 + w)),
        ((out, top + e, z0), (x0 - e, high, z1)),
        ((out, 0, z0), (x0 - e, top, near - e)),
        ((out, 0, far + e), (x0 - e, top, z1)),
    ):
        t.add(rbox(tuple((q - p) / 2 for p, q in zip(a, b))), 'white', moved(tuple((p + q) / 2 for p, q in zip(a, b))))
    return t


def doors():
    """Four sliding leaves of glass, floor to head, in slim dark frames on two tracks."""
    t = Thing('doors')
    top, near, far, leaves = DOORS['top'], DOORS['z0'], DOORS['z1'], DOORS['leaves']
    wide = (far - near) / leaves
    stile, rail = 0.024, 0.032
    for k in range(leaves):
        x = ROOM['x0'] - (0.075 if k % 2 == 0 else 0.125)
        za, zb = near + k * wide - (0.02 if k else 0), near + (k + 1) * wide + (0.02 if k < leaves - 1 else 0)
        mid = (za + zb) / 2
        t.add(rbox((0.02, top / 2, stile), 0.003, 2), 'frame', moved((x, top / 2, za + stile)))
        t.add(rbox((0.02, top / 2, stile), 0.003, 2), 'frame', moved((x, top / 2, zb - stile)))
        t.add(rbox((0.02, rail, (zb - za) / 2 - 2 * stile), 0.003, 2), 'frame', moved((x, rail, mid)))
        t.add(rbox((0.02, rail * 0.7, (zb - za) / 2 - 2 * stile), 0.003, 2), 'frame', moved((x, top - rail * 0.7, mid)))
    # A pull on each of the two leaves that meet in the middle.
    for z, x in ((near + 2 * wide - 0.045, ROOM['x0'] - 0.125), (near + 2 * wide + 0.045, ROOM['x0'] - 0.075)):
        t.add(capsule((x + 0.045, 0.95, z), (x + 0.045, 1.25, z), 0.007), 'alu')
        for y in (0.98, 1.22):
            t.add(capsule((x + 0.02, y, z), (x + 0.045, y, z), 0.005), 'alu')
    return t


def plank(t, centre, half, rnd):
    """One board, eased at its edges, wearing one of the photographed boards from somewhere along its length."""
    points, faces, smooth = rbox(half, 0.004, 2)
    long_, wide = sorted(range(3), key=lambda k: -half[k])[:2]
    # A board is open underneath: nobody sees that face, and from above it would lie on the top's light.
    faces = [face for face in faces if sum(points[i].y for i in face) / len(face) > -half[1] + 0.003 or long_ == 1 or wide == 1]
    row, slide = int(rnd() * PLANK['rows']), rnd()
    middle = 1 - PLANK['first'] - PLANK['pitch'] * row
    uv = [(p[long_] / PLANK['tile'] + slide, middle + 0.4 * PLANK['pitch'] * p[wide] / half[wide]) for p in points]
    t.add((points, faces, smooth), 'deck', moved(centre), uv=uv)


def deck():
    """
    The deck outside the glass: board by board, with a gap between each two, over dark joists; boards
    round its edge, and two long steps down to the grass in front of the doors.
    """
    boards, rest, under = Thing('deck'), Thing('stairs'), Thing('joists')
    rnd = numbers(11)
    near, far, top = ROOM['x0'] - DEEP, ROOM['x0'] - DEEP - DECK['deep'], DECK['top']
    z0, z1 = DECK['z0'], DECK['z1']
    pitch, thick = PLANK['wide'] + PLANK['gap'], PLANK['thick']
    count = round((z1 - z0) / pitch)
    for k in range(count):
        plank(boards, ((near + far) / 2, top - thick / 2 - 0.0012 * rnd(), z0 + (k + 0.5) * (z1 - z0) / count), ((near - far) / 2, thick / 2, PLANK['wide'] / 2), rnd)
    under.add(quad((near, top - 0.06, z0), (far, top - 0.06, z0), (far, top - 0.06, z1), (near, top - 0.06, z1), (0, 1, 0)), 'joist')
    # The edge: three boards deep along the front and at each end.
    for i in range(3):
        y = top - 0.002 - 0.0825 - 0.17 * i
        plank(rest, (far - 0.014, y, (z0 + z1) / 2), (0.014, 0.0825, (z1 - z0) / 2 + 0.028), rnd)
        for z in (z0 - 0.014, z1 + 0.014):
            plank(rest, ((near + far) / 2, y, z), ((near - far) / 2, 0.0825, 0.014), rnd)
    # The steps: two boards to a tread, a board under its front, and a cheek at each end.
    a, b = DECK['steps']
    for k in (1, 2):
        tread = top - 0.16 * k
        for i in range(2):
            plank(rest, (far - 0.028 - 0.31 * (k - 1) - 0.0725 - 0.15 * i, tread - thick / 2, (a + b) / 2), (0.0725, thick / 2, (b - a) / 2), rnd)
        plank(rest, (far - 0.028 - 0.31 * k + 0.02, tread - thick - 0.075, (a + b) / 2), (0.012, 0.075, (b - a) / 2), rnd)
    for z in (a - 0.016, b + 0.016):
        plank(rest, (far - 0.028 - 0.31, top - 0.16 - 0.17, z), (0.31, 0.17, 0.016), rnd)
    return boards, rest, under


def land():
    """The ground: a fan of it spreading from the doors, finest near them, out past the trees to the low hills."""
    t = Thing('land')
    cx, cz = LAND['middle']

    def shape(u, v):
        r, a = 0.5 * (LAND['reach'] / 0.5) ** v, math.pi * (u - 0.5)
        x, z = cx - r * math.cos(a), cz + r * math.sin(a)
        return (x, ground(x, z), z)

    points, faces, _ = sheet(120, 72, shape)
    t.add((points, faces, True), 'grass', flip=True, solid=False)
    return t


def picket(high, wide=0.07, thick=0.018):
    """A fence's upright: a flat board with a pointed top."""
    w, t, shoulder = wide / 2, thick / 2, high - 0.6 * wide
    points = [Vector(p) for z in (-t, t) for p in ((-w, 0, z), (w, 0, z), (w, shoulder, z), (0, high, z), (-w, shoulder, z))]
    faces = [(4, 3, 2, 1, 0), (5, 6, 7, 8, 9)] + [(k, (k + 1) % 5, 5 + (k + 1) % 5, 5 + k) for k in range(5)]
    return points, faces, False


def fence():
    """The white fence round the garden: pickets on two rails between posts, open at the gate."""
    t, f = Thing('fence'), FENCE
    near = ROOM['x0'] - DEEP

    def run(a, b):
        a, b = Vector((a[0], 0, a[1])), Vector((b[0], 0, b[1]))
        along = b - a
        turn, count = math.atan2(along.z, along.x), round(along.length / 0.115)
        for k in range(count):
            at = a + along * ((k + 0.5) / count)
            t.add(picket(f['high']), 'picket', moved((at.x, ground(at.x, at.z) + 0.05, at.z)) @ turned(turn))
        mid = (a + b) / 2
        for y in (0.3, 0.76):
            t.add(rbox((along.length / 2, 0.024, 0.012), 0.003, 1), 'picket', moved((mid.x, ground(mid.x, mid.z) + y, mid.z)) @ turned(turn) @ moved((0, 0, 0.03)))
        posts = max(1, round(along.length / 2.3))
        for k in range(posts + 1):
            at = a + along * (k / posts)
            t.add(rbox((0.045, 0.57, 0.045), 0.006, 2), 'picket', moved((at.x, ground(at.x, at.z) + 0.57, at.z)) @ turned(turn) @ moved((0, 0, 0.055)))

    run((f['x'], f['z0']), (f['x'], f['gate'][0]))
    run((f['x'], f['gate'][1]), (f['x'], f['z1']))
    run((f['x'], f['z0']), (near, f['z0']))
    run((near, f['z1']), (f['x'], f['z1']))
    return t


def stones():
    """Stepping stones across the lawn, from the foot of the steps to the gate."""
    t, rnd = Thing('stones'), numbers(31)
    z = (FENCE['gate'][0] + FENCE['gate'][1]) / 2
    x = LAND['deck'][0] - 1.15
    while x > FENCE['x'] + 0.3:
        at = (x, z + 0.1 * (rnd() - 0.5))
        t.add(rbox((0.2 + 0.04 * rnd(), 0.025, 0.29 + 0.05 * rnd()), 0.02, 3), 'stone', moved((at[0], ground(*at) + 0.012, at[1])) @ turned(0.3 * (rnd() - 0.5)))
        x -= 0.72 + 0.08 * rnd()
    return t


def family():
    """A parent and two children out at the far end of the lawn: small with distance, and there by day."""
    t = Thing('family')

    def walker(along, tall, top, stride):
        # Measured for someone 1.72 m tall who walks along x, then set on the land, heading left across the view.
        x, z = WALKERS[0] - 0.55 * along, WALKERS[1] + 0.75 * along
        place = moved((x, ground(x, z), z)) @ turned(math.radians(125)) @ Matrix.Scale(tall / 1.72, 4)
        t.add(ball(0.105, 16, 10), 'skin', place @ moved((0.02, 1.6, 0)))
        t.add(capsule((0, 0.98, 0), (0.015, 1.4, 0), 0.15, 12), top, place)
        for side, swing in ((-1, stride), (1, -stride)):
            t.add(capsule((0, 0.92, 0.085 * side), (swing, 0.09, 0.085 * side), 0.075, 10), 'denim', place)
            t.add(capsule((0, 1.4, 0.2 * side), (-0.7 * swing, 0.92, 0.22 * side), 0.05, 8), top, place)

    walker(0.0, 1.72, 'shirt', 0.26)
    walker(1.0, 1.16, 'ball', 0.2)
    walker(1.9, 0.94, 'block_yellow', 0.15)
    return t


def desk():
    """A slab of oak that turns down to the floor at each end, and a board between the two."""
    t = Thing('desk')
    t.add(rbox((0.80, 0.025, 0.38), 0.005, 3), 'oak', ON_DESK @ moved((DESK.x, 0.729, DESK.z)), lay=OFF_DESK)
    for side in (-1, 1):
        t.add(rbox((0.025, 0.352, 0.38), 0.005, 3), 'oak', ON_DESK @ moved((DESK.x + side * 0.775, 0.352, DESK.z)), lay=OFF_DESK)
    t.add(rbox((0.75, 0.16, 0.012), 0.003, 1), 'oak', ON_DESK @ moved((DESK.x, 0.54, DESK.z - 0.30)), lay=OFF_DESK)
    return t


def lid():
    """The display's own space: x across it, y up its face, z out of it, from the middle of its lower edge."""
    c, s_ = math.cos(LEAN), math.sin(LEAN)
    return ON_DESK @ moved(HINGE) @ Matrix(((1, 0, 0, 0), (0, c, s_, 0), (0, -s_, c, 0), (0, 0, 0, 1)))


def computer():
    """A display on an aluminium foot, and before it a keyboard and a trackpad."""
    t, screen = Thing('computer'), Thing('screen')
    half, low, high = GLASS['half'], GLASS['low'], GLASS['high']
    face = lid()
    t.add(rbox((half + 0.008, (high + 0.012) / 2, 0.006), 0.004, 3), 'alu', face @ moved((0, (high + 0.012) / 2, -0.002)))
    t.add(quad((-half - 0.006, 0.004, 0.0042), (half + 0.006, 0.004, 0.0042), (half + 0.006, high + 0.008, 0.0042), (-half - 0.006, high + 0.008, 0.0042), (0, 0, 1)), 'black', face)
    screen.add(quad((-half, low, 0.0046), (half, low, 0.0046), (half, high, 0.0046), (-half, high, 0.0046), (0, 0, 1)), 'screen', face, lay=OFF_DESK)
    # The foot: a plate on the desk, a neck behind the display, and the block that holds it.
    top = DESK.y + 0.014
    t.add(rbox((0.11, 0.004, 0.085), 0.003, 2), 'alu', ON_DESK @ moved((HINGE.x, top + 0.004, HINGE.z - 0.03)))
    t.add(rbox((0.035, 0.095, 0.005), 0.003, 2), 'alu', ON_DESK @ moved((HINGE.x, top + 0.095, HINGE.z - 0.055)))
    t.add(rbox((0.035, 0.022, 0.022), 0.003, 2), 'alu', ON_DESK @ moved((HINGE.x, top + 0.17, HINGE.z - 0.037)))
    keys = ON_DESK @ moved((HINGE.x, top + 0.005, HINGE.z + 0.29))
    t.add(rbox((0.14, 0.005, 0.055), 0.004, 3), 'alu', keys)
    t.add(quad((-0.13, 0.0053, -0.045), (0.13, 0.0053, -0.045), (0.13, 0.0053, 0.045), (-0.13, 0.0053, 0.045), (0, 1, 0)), 'black', keys)
    t.add(rbox((0.065, 0.004, 0.055), 0.004, 3), 'alu', ON_DESK @ moved((HINGE.x + 0.245, top + 0.004, HINGE.z + 0.29)))
    return t, screen


def lamp():
    t, bulb = Thing('lamp'), Thing('bulb')
    t.add(post(0.0, 0.012, 0.075, 0.003, 40), 'steel', ON_DESK @ moved(LAMP))
    t.add(capsule(LAMP, LAMP + Vector((0, 0.47, 0)), 0.006), 'steel', ON_DESK)
    t.add(capsule(LAMP + Vector((0, 0.47, 0)), SHADE + Vector((0, 0.074, 0)), 0.006), 'steel', ON_DESK)
    # A dome open underneath: its outside, its rim, and its inside.
    start = math.asin(-0.012 / 0.0745)
    dome = arc(0.0745, start, math.pi / 2, 14) + list(reversed(arc(0.0695, start, math.pi / 2, 14)))
    dome.append(dome[0])
    t.add(lathe(dome, 40), 'steel', ON_DESK @ moved(SHADE))
    bulb.add(ball(0.022, 20, 10), 'bulb', ON_DESK @ moved(SHADE + Vector((0, 0.03, 0))))
    return t, bulb


def mug():
    t = Thing('mug')
    body = [(0, 0), (0.037, 0), (0.040, 0.003), (0.040, 0.086), (0.0385, 0.090), (0.0345, 0.090), (0.033, 0.087), (0.033, 0.058), (0, 0.058)]
    t.add(lathe(body, 40), 'stoneware', ON_DESK @ moved(MUG))
    t.add(lathe([(0, 0.0705), (0.033, 0.0705)], 40), 'coffee', ON_DESK @ moved(MUG), flip=True, solid=False)
    reach = math.radians(100)
    path = [(0.04 + 0.024 * math.cos(a), 0.046 + 0.024 * math.sin(a), 0) for a in [reach * (i / 8 - 1) for i in range(17)]]
    t.add(tube(path, [0.0055] * len(path), 12), 'stoneware', ON_DESK @ moved(MUG))
    return t


def books():
    t = Thing('books')
    for y, half, angle, cover in (
        (0.015, (0.085, 0.015, 0.12), 0.15, 'linen'),
        (0.042, (0.075, 0.012, 0.105), -0.22, 'mustard'),
        (0.064, (0.07, 0.01, 0.1), 0.4, 'blue'),
    ):
        place = ON_DESK @ moved(BOOKS + Vector((0, y, 0))) @ turned(angle)
        hx, hy, hz = half
        board = 0.0025
        for side in (-1, 1):
            t.add(rbox((hx, board / 2, hz), 0.0008, 1), cover, place @ moved((0, side * (hy - board / 2), 0)))
        t.add(rbox((board / 2, hy, hz), 0.0008, 1), cover, place @ moved((hx - board / 2, 0, 0)))
        t.add(rbox((hx - 0.004, hy - board, hz - 0.005), 0.0, 1), 'pages', place @ moved((-0.002, 0, 0)))
    return t


def chair():
    foot, seat = Thing('chair'), Thing('seat')
    stand = moved(CHAIR) @ turned(2.2)
    # The seat and its back, the bar that carries the back, and the plate under the seat.
    seat.add(rbox((0.235, 0.038, 0.225), 0.034, 5, smooth=True), 'cloth', stand @ moved((0, 0.475, 0)))
    points, faces, _ = rbox((0.215, 0.21, 0.03), 0.028, 5, cuts=14, smooth=True)
    c, s = math.cos(0.1), math.sin(0.1)
    back = stand @ moved((0, 0.83, 0.255)) @ Matrix(((1, 0, 0, 0), (0, c, s, 0), (0, -s, c, 0), (0, 0, 0, 1)))
    seat.add(([Vector((p.x, p.y, p.z - 0.6 * p.x * p.x)) for p in points], faces, True), 'cloth', back)
    seat.add(capsule((0, 0.43, 0.12), (0, 0.45, 0.285), 0.014), 'plastic', stand)
    seat.add(capsule((0, 0.45, 0.285), (0, 0.70, 0.292), 0.014), 'plastic', stand)
    seat.add(rbox((0.085, 0.016, 0.11), 0.008, 3), 'plastic', stand @ moved((0, 0.425, 0.01)))
    # The column, its bright piston, five feet and their wheels.
    foot.add(post(0.10, 0.30, 0.027, 0.003), 'plastic', stand)
    foot.add(post(0.075, 0.125, 0.056, 0.006), 'plastic', stand)
    foot.add(post(0.30, 0.42, 0.015, 0.0), 'chrome', stand)
    for k in range(5):
        leg = stand @ turned(2 * math.pi * k / 5)
        foot.add(capsule((0.03, 0.105, 0), (0.30, 0.072, 0), 0.016), 'plastic', leg)
        foot.add(post(0.03, 0.07, 0.008), 'plastic', leg @ moved((0.305, 0, 0)))
        for side in (-1, 1):
            wheel = leg @ moved((0.305, 0.03, side * 0.014)) @ Matrix.Diagonal((1, 1, 1 / 1.7, 1))
            foot.add(ball(0.029, 20, 10), 'plastic', wheel)
    return foot, seat


def rug():
    t = Thing('rug')
    t.add(rbox((RUG['half_w'], 0.005, RUG['half_d']), 0.004, 2), 'rug', moved((RUG['x'], 0.005, RUG['z'])))
    # And a wool one where people sit.
    x, z, half_w, half_d = SEAT['rug']
    t.add(rbox((half_w, 0.007, half_d), 0.006, 2), 'wool', moved((x, 0.007, z)))
    return t


def toys():
    t = Thing('toys')
    t.add(ball(0.09), 'ball', moved(BALL))
    for (dx, dz), angle, paint in (((0, 0), 0.5, 'block'), ((0.13, 0.05), -0.3, 'block_blue'), ((0.05, -0.14), 0.2, 'block_yellow')):
        t.add(rbox((0.035, 0.035, 0.035), 0.004, 2), paint, moved(BLOCKS + Vector((dx, 0.035, dz))) @ turned(angle))
    # More of them by the basket they came out of: a tower three high, and the ones that did not make it.
    by = Vector((4.05, 0.0, 5.25))
    for k, (paint, angle) in enumerate((('block_blue', 0.2), ('block', -0.4), ('block_yellow', 0.9))):
        t.add(rbox((0.035, 0.035, 0.035), 0.004, 2), paint, moved(by + Vector((0.004 * k, 0.035 + 0.07 * k, -0.003 * k))) @ turned(angle))
    for (dx, dz), angle, paint in (((-0.22, 0.1), 0.7, 'ball'), ((-0.1, -0.24), -0.2, 'block_yellow'), ((0.19, -0.15), 1.1, 'block'), ((-0.4, -0.12), 0.3, 'block_blue')):
        t.add(rbox((0.035, 0.035, 0.035), 0.004, 2), paint, moved(by + Vector((dx, 0.035, dz))) @ turned(angle))
    return t


def leaves():
    """The fig's leaves, each as its middle and three axes."""
    nxt, count, out = numbers(7), 22, []
    for i in range(count):
        up = i / (count - 1)
        bearing = i * 2.39996 + 0.6 * (nxt() - 0.5)
        pitch = 0.2 + 0.95 * up + 0.3 * (nxt() - 0.5)
        along = Vector((math.cos(pitch) * math.cos(bearing), math.sin(pitch), math.cos(pitch) * math.sin(bearing))).normalized()
        level = Vector((0, 1, 0)).cross(along).normalized()
        roll = 0.5 * (nxt() - 0.5)
        across = (level * math.cos(roll) + along.cross(level) * math.sin(roll)).normalized()
        stem = Vector((0.035 * math.sin(3 * up), 0.98 + 0.66 * up, 0.02 * math.cos(2 * up)))
        reach = 0.2 + 0.03 * nxt()
        out.append(dict(stem=stem, at=stem + along * reach, along=along, out=along.cross(across), across=across))
    return out


def fig():
    t = Thing('fig')
    pot = [(0, 0), (0.143, 0), (0.146, 0.004), (0.189, 0.332), (0.192, 0.34), (0.168, 0.34), (0.165, 0.336), (0.161, 0.31), (0, 0.31)]
    t.add(lathe(pot, 48), 'pot', moved(PLANT))
    t.add(lathe([(0, 0.312), (0.162, 0.312)], 48), 'soil', moved(PLANT), flip=True, solid=False)
    grown = leaves()
    path = [Vector((0, 0.30, 0)), Vector((0.006, 0.55, 0.012)), Vector((0.004, 0.80, 0.02))]
    path += [Vector((0.035 * math.sin(3 * u), 0.98 + 0.66 * u, 0.02 * math.cos(2 * u))) for u in [i / 10 for i in range(11)]]
    radii = [0.017, 0.016, 0.0145] + [0.013 - 0.006 * i / 10 for i in range(11)]
    t.add(tube(path, radii, 12), 'stem', moved(PLANT))
    for leaf in grown:
        frame = Matrix.Identity(4)
        for col, axis in enumerate((leaf['along'], leaf['out'], leaf['across'])):
            for row in range(3):
                frame[row][col] = axis[row]
        frame = moved(PLANT + leaf['at']) @ frame

        def shape(u, v, top=True):
            x = 0.165 * (2 * u - 1) * 0.985
            wide = 0.105 * (0.72 + 0.28 * x / 0.165) * math.sqrt(max(0.0, 1 - (x / 0.165) ** 2))
            z = wide * (2 * v - 1)
            return (x, 1.2 * z * z - 0.6 * x * x + (0.0007 if top else -0.0007), z)

        t.add(sheet(12, 6, shape), 'leaf', frame, flip=True, solid=False)
        t.add(sheet(12, 6, lambda u, v: shape(u, v, False)), 'leaf', frame, solid=False)
        base = leaf['at'] - leaf['along'] * 0.16
        t.add(tube([leaf['stem'], (leaf['stem'] + base) / 2 + Vector((0, 0.004, 0)), base], [0.0035, 0.003, 0.0025], 8), 'stem', moved(PLANT))
    return t


def poster():
    t = Thing('poster')

    def shape(u, v):
        k = max(0.0, min(1.0, v))
        bow = 0.0105 - 0.009 * (k * k * (3 - 2 * k))
        return (POSTER['x'] + POSTER['half_w'] * (2 * u - 1), POSTER['y'] + POSTER['half_h'] * (2 * v - 1), bow)

    t.add(sheet(2, 14, shape), 'poster', solid=False)
    return t


def framed():
    """Two more posters behind glassless black frames, on the wall behind the camera."""
    t, z, y, half_w, half_h, bar = Thing('framed'), ROOM['z1'], 1.62, 0.35, 0.35 * 16 / 9, 0.012
    for file, x in FRAMED:
        points, faces, _ = quad((x - half_w, y - half_h, z - 0.012), (x + half_w, y - half_h, z - 0.012), (x + half_w, y + half_h, z - 0.012), (x - half_w, y + half_h, z - 0.012), (0, 0, -1))
        uv = [((x + half_w - p.x) / (2 * half_w), (p.y - y + half_h) / (2 * half_h)) for p in points]
        t.add((points, faces, None), 'framed_' + file, uv=uv)
        for centre, half in (
            ((x, y - half_h - bar, z - 0.011), (half_w + 2 * bar, bar, 0.011)),
            ((x, y + half_h + bar, z - 0.011), (half_w + 2 * bar, bar, 0.011)),
            ((x - half_w - bar, y, z - 0.011), (bar, half_h, 0.011)),
            ((x + half_w + bar, y, z - 0.011), (bar, half_h, 0.011)),
        ):
            t.add(rbox(half, 0.002, 1), 'frame', moved(centre))
    return t


def sofa():
    """A low boucle sofa against the battens, facing the room, a throw over one end of its seat."""
    t, half, deep = Thing('sofa'), SOFA['long'] / 2, SOFA['deep']
    place = moved((SOFA['x'], 0, SOFA['z'])) @ turned(math.pi / 2)
    for x in (-half + 0.12, half - 0.12):
        for z in (0.12, deep - 0.12):
            t.add(post(0.0, 0.09, 0.022, 0.003), 'oak', place @ moved((x, 0, z)))
    t.add(rbox((half, 0.085, deep / 2), 0.045, 5, smooth=True), 'sofa', place @ moved((0, 0.175, deep / 2)))
    t.add(rbox((half, 0.24, 0.075), 0.06, 5, smooth=True), 'sofa', place @ moved((0, 0.5, 0.075)))
    lean = Matrix.Rotation(math.radians(-10), 4, 'X')
    for side in (-1, 1):
        t.add(cushion((0.10, 0.2, deep / 2 - 0.01)), 'sofa', place @ moved((side * (half - 0.10), 0.44, deep / 2)))
        t.add(cushion((0.495, 0.085, 0.38)), 'sofa', place @ moved((side * 0.5, 0.34, 0.6)))
        t.add(cushion((0.49, 0.2, 0.095)), 'sofa', place @ moved((side * 0.5, 0.6, 0.235)) @ lean)

    def drape(u, v):
        # Across the seat, over its front edge and down.
        # Thrown, not folded: it lies a little askew, rucked where it was dropped, its hem uneven.
        x = 0.38 + 0.6 * u + 0.09 * v * (1 - u) + 0.012 * math.sin(6 * v + 2 * u)
        ruck = 0.007 * math.sin(9 * u + 4 * v) + 0.005 * math.sin(23 * u - 7 * v + 1.0) + 0.004 * math.sin(41 * u + 13 * v)
        if v < 0.6:
            return (x, 0.434 + max(0.0, ruck + 0.004), 0.36 + 0.64 * v / 0.6)
        fall = (v - 0.6) / 0.4
        return (x, 0.434 - (0.25 + 0.04 * math.sin(5 * u + 0.6)) * fall, 1.0 + 0.014 * math.sin(min(1.0, fall * 3) * math.pi / 2) + (0.012 * math.sin(7 * u + 1.0) + ruck) * fall)

    t.add(sheet(40, 60, drape), 'throw', place, flip=True, solid=False)
    return t


def slats():
    """Oak battens from the floor up, along the wall behind the sofa, with dark felt between them."""
    t, x1, high = Thing('slats'), ROOM['x1'], SLATS['high']
    wide, deep = 0.032, 0.022
    count = round((SLATS['z1'] - SLATS['z0']) / (wide + 0.02))
    pitch = (SLATS['z1'] - SLATS['z0']) / count
    for k in range(count):
        za = SLATS['z0'] + k * pitch + (pitch - wide) / 2
        zb = za + wide
        # A batten shows its face and its two sides; then the felt as far as the next one.
        t.add(quad((x1 - deep, 0, za), (x1 - deep, 0, zb), (x1 - deep, high, zb), (x1 - deep, high, za), (-1, 0, 0)), 'oak')
        t.add(quad((x1 - deep, 0, za), (x1, 0, za), (x1, high, za), (x1 - deep, high, za), (0, 0, -1)), 'oak')
        t.add(quad((x1 - deep, 0, zb), (x1, 0, zb), (x1, high, zb), (x1 - deep, high, zb), (0, 0, 1)), 'oak')
        t.add(quad((x1 - 0.003, 0, zb), (x1 - 0.003, 0, zb + pitch - wide), (x1 - 0.003, high, zb + pitch - wide), (x1 - 0.003, high, zb), (-1, 0, 0)), 'felt')
    return t


def lamps():
    """
    The lamps besides the one on the desk, none of them on the ceiling: an arc of brass that
    reaches over the sofa, a pot of a lamp on the sideboard and a smaller one by the lounge
    chair, a tall one in the far corner, two small globes on the walls, a line of light under the
    cap of the battens and under every shelf, and one over the poster. What glows is kept apart
    from what is lit.
    """
    t, glow = Thing('lamps'), Thing('glows')
    # The arc: a heavy foot, a stem, a quarter turn, and a dome hung from its end.
    (bx, bz), (rx, ry, rz) = SEAT['lamp'], SEAT['reach']
    t.add(post(0.0, 0.025, 0.16, 0.006, 48), 'brass', moved((bx, 0, bz)))
    path = [Vector((bx, 0.02, bz)), Vector((bx, 0.9, bz))]
    for i in range(1, 15):
        turn = math.pi / 2 * i / 14
        path.append(Vector((bx + (rx - bx) * (1 - math.cos(turn)), 0.9 + (ry + 0.2 - 0.9) * math.sin(turn), bz + (rz - bz) * (1 - math.cos(turn)))))
    t.add(tube(path, [0.011] * len(path), 14), 'brass')
    t.add(capsule((rx, ry + 0.2, rz), (rx, ry + 0.13, rz), 0.006), 'brass')
    start = math.asin(-0.03 / 0.14)
    dome = arc(0.14, start, math.pi / 2, 18) + list(reversed(arc(0.135, start, math.pi / 2, 18)))
    dome.append(dome[0])
    t.add(lathe(dome, 48), 'brass', moved((rx, ry, rz)))
    glow.add(ball(0.03, 20, 10), 'bulb', moved((rx, ry + 0.04, rz)))

    def table_lamp(at, k):
        """A stoneware pot, a brass neck, a linen drum."""
        pot = [(0, 0), (0.05, 0), (0.078, 0.03), (0.088, 0.09), (0.072, 0.16), (0.036, 0.21), (0.022, 0.25), (0.022, 0.27), (0, 0.27)]
        t.add(lathe([(r * k, y * k) for r, y in pot], 40), 'stoneware', moved(at))
        t.add(post(0.27 * k, 0.34 * k, 0.006), 'brass', moved(at))
        glow.add(lathe([(0.15 * k, 0.3 * k), (0.125 * k, 0.52 * k)], 48), 'shade', moved(at), solid=False)

    table_lamp(SIDE_LAMP, 1.0)
    table_lamp(READING_LAMP, 0.72)
    # The tall one: a foot, a stem, and a drum at the height of a seated head.
    t.add(post(0.0, 0.02, 0.15, 0.005, 48), 'brass', moved(CORNER_LAMP))
    t.add(post(0.02, 1.3, 0.009), 'brass', moved(CORNER_LAMP))
    glow.add(lathe([(0.2, 1.24), (0.2, 1.6)], 56), 'shade', moved(CORNER_LAMP), solid=False)
    # The globes on the walls: a plate, a short arm, the glass.
    for at, out in SCONCES:
        turn = Vector((0, 1, 0)).rotation_difference(out).to_matrix().to_4x4()
        t.add(post(0.0, 0.012, 0.05, 0.003), 'brass', moved(at) @ turn)
        t.add(capsule(at, at + 0.1 * out, 0.007), 'brass')
        t.add(capsule(at + 0.1 * out, at + 0.1 * out + Vector((0, 0.05, 0)), 0.007), 'brass')
        glow.add(ball(0.075, 32, 16), 'globe', moved(at + 0.1 * out + Vector((0, 0.115, 0))))
    # The cap over the battens, and the light under it.
    x1, high, mid, half = ROOM['x1'], SLATS['high'], (SLATS['z0'] + SLATS['z1']) / 2, (SLATS['z1'] - SLATS['z0']) / 2
    t.add(rbox((0.07, 0.014, half + 0.02), 0.003, 1), 'oak', moved((x1 - 0.07, high + 0.014, mid)))
    glow.add(quad((x1 - 0.1, high - 0.001, mid - half + 0.05), (x1 - 0.075, high - 0.001, mid - half + 0.05), (x1 - 0.075, high - 0.001, mid + half - 0.05), (x1 - 0.1, high - 0.001, mid + half - 0.05), (0, -1, 0)), 'led')
    # A line of light under every shelf of the bookcase, near its front edge.
    c = CASE
    bay = (c['x1'] - c['x0']) / c['bays']
    for y in (*c['rows'][1:], c['high']):
        for k in range(c['bays']):
            xa, xb, z, under = c['x0'] + k * bay + 0.04, c['x0'] + (k + 1) * bay - 0.04, 0.012 + c['deep'] - 0.04, y - 0.0315
            glow.add(quad((xa, under, z - 0.008), (xb, under, z - 0.008), (xb, under, z + 0.008), (xa, under, z + 0.008), (0, -1, 0)), 'shelf')
    # And a picture light over the poster by the desk: an arm out of the wall, a bar, its light.
    px, top = POSTER['x'], POSTER['y'] + POSTER['half_h'] + 0.12
    t.add(capsule((px, top, 0.0), (px, top, 0.11), 0.006), 'brass')
    t.add(capsule((px - 0.19, top, 0.11), (px + 0.19, top, 0.11), 0.013), 'brass')
    glow.add(quad((px - 0.18, top - 0.0135, 0.104), (px + 0.18, top - 0.0135, 0.104), (px + 0.18, top - 0.0135, 0.116), (px - 0.18, top - 0.0135, 0.116), (0, -1, 0)), 'led')
    return t, glow


def piles():
    """Books lying about: on the low table, on the sideboard, on the floor by the lounge chair."""
    t, nxt = Thing('piles'), numbers(23)
    flat = Matrix(((0, 1, 0, 0), (-1, 0, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)))
    for (x, y, z), angle, count in (((SEAT['table'][0] - 0.12, 0.39, SEAT['table'][1] + 0.42), 1.45, 3), ((0.3, 0.68, 7.76), 0.1, 3), ((2.02, 0.0, 0.95), 0.5, 5)):
        up = y
        for _ in range(count):
            w, h, d = 0.022 + 0.022 * nxt(), 0.24 + 0.05 * nxt(), 0.17 + 0.03 * nxt()
            book(t, moved((x + 0.015 * nxt(), up + w, z + 0.015 * nxt())) @ turned(angle + 0.2 * (nxt() - 0.5)) @ flat, w, h, d, int(nxt() * 16), pages=False)
            up += w + 0.0006
    return t


def beams():
    """Beams under the ceiling, running out toward the glass."""
    t, r = Thing('beams'), ROOM
    for z in BEAMS:
        t.add(rbox(((r['x1'] - r['x0']) / 2, 0.11, 0.07), 0.004, 1), 'oak', moved(((r['x0'] + r['x1']) / 2, r['high'] - 0.11, z)))
    return t


def curtains():
    """Linen from the ceiling to the floor, drawn back to either end of the glass."""
    t = Thing('curtains')
    x, top = ROOM['x0'] + 0.13, ROOM['high'] - 0.028
    for za, zb in ((0.18, 0.95), (5.65, 6.42)):

        def shape(u, v, za=za, zb=zb):
            # The folds hang straight, gathered tighter at the track than at the floor.
            fold = math.sin(2 * math.pi * 9 * u + 0.8 * math.sin(7 * u + za))
            return (x + 0.045 * fold * (0.55 + 0.45 * v) + 0.012 * math.sin(2 * math.pi * 2.3 * u + 1.0), 0.012 + (top - 0.012) * v, za + (zb - za) * u)

        t.add(sheet(120, 3, shape), 'curtain', solid=False)
    t.add(rbox((0.014, 0.014, 3.2), 0.002, 1), 'white', moved((x, ROOM['high'] - 0.014, 3.3)))
    return t


def book(t, place, w, h, d, colour, pages=True):
    """A book in its own space: w thick along x, h tall, its spine at z = 0 and its pages behind."""
    uv = ((colour % 4 + 0.5) / 4, (colour // 4 + 0.5) / 4)
    t.add(rbox((w / 2, h / 2, d / 2), 0.0, 1), 'spines', place @ moved((w / 2, h / 2, -d / 2)), uv=uv)
    if pages:
        y = h + 0.0006
        t.add(quad((0.003, y, -d + 0.004), (w - 0.003, y, -d + 0.004), (w - 0.003, y, -0.005), (0.003, y, -0.005), (0, 1, 0)), 'pages', place)


def bookcase():
    """Cupboards along the foot of the poster's wall, shelves above them, and what stands on the shelves."""
    case, shelved, c = Thing('case'), Thing('shelved'), CASE
    x0, x1, deep, base, counter, high = c['x0'], c['x1'], c['deep'], c['base'], c['counter'], c['high']
    wide, bay, board, back = x1 - x0, (x1 - x0) / c['bays'], 0.03, 0.012
    case.add(quad((x0, counter, back), (x1, counter, back), (x1, high, back), (x0, high, back), (0, 0, 1)), 'walnut')
    # The cupboards: a dark recess at the floor, the carcass, a door to each half bay, and the top.
    case.add(rbox((wide / 2, 0.04, (base - 0.06) / 2), 0.0, 1), 'black', moved(((x0 + x1) / 2, 0.04, (base - 0.06) / 2)))
    case.add(rbox((wide / 2, (counter - board - 0.08) / 2, (base - 0.02) / 2), 0.0, 1), 'black', moved(((x0 + x1) / 2, (counter - board + 0.08) / 2, (base - 0.02) / 2)))
    for k in range(2 * c['bays']):
        case.add(
            rbox((bay / 4 - 0.002, (counter - board - 0.08) / 2 - 0.002, 0.009), 0.002, 1),
            'walnut',
            moved((x0 + (k + 0.5) * bay / 2, (counter - board + 0.08) / 2, base - 0.011)),
        )
    case.add(rbox((wide / 2, board / 2, (base + 0.012) / 2), 0.003, 1), 'walnut', moved(((x0 + x1) / 2, counter - board / 2, (base + 0.012) / 2)))
    # The shelves: uprights between the bays, a board to each row, and one over the top.
    for k in range(c['bays'] + 1):
        x = min(x1 - board / 2, max(x0 + board / 2, x0 + k * bay))
        case.add(rbox((board / 2, (high - counter) / 2, deep / 2), 0.002, 1), 'walnut', moved((x, (high + counter) / 2, back + deep / 2)))
    for y in (*c['rows'][1:], high):
        case.add(rbox((wide / 2 - board, board / 2, deep / 2 - 0.004), 0.002, 1), 'walnut', moved(((x0 + x1) / 2, y - board / 2, back + deep / 2 - 0.004)))
    # Books. Each stretch of shelf gets a run of them from one end, sometimes a pile lying flat,
    # and a clear place where something else is to stand.
    nxt = numbers(11)
    flat = Matrix(((0, 1, 0, 0), (-1, 0, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)))
    for b in range(c['bays']):
        for r, y in enumerate(c['rows']):
            left, right = x0 + b * bay + board / 2 + 0.012, x0 + (b + 1) * bay - board / 2 - 0.012
            front = back + deep - 0.03
            clear = (b, r) in SHELF_PLACES.values()
            run = (0.3 if clear else 0.42 + 0.5 * nxt()) * (right - left)
            from_left = nxt() < 0.6
            x, used = (left if from_left else right - run), 0.0
            while True:
                w, h, d = 0.018 + 0.03 * nxt() ** 2, 0.19 + 0.11 * nxt(), 0.13 + 0.06 * nxt()
                if used + w > run:
                    break
                book(shelved, moved((x + used, y, front - 0.02 * nxt())), w, h, d, int(nxt() * 16))
                used += w + 0.0008
            # A pile lying flat at the run's open end, where there is room for one.
            if not clear and (right - left) - run > 0.34 and nxt() < 0.6:
                at, up = (x + run + 0.05 if from_left else x - 0.05 - 0.26), y
                for _ in range(2 + int(nxt() * 3)):
                    w, h, d = 0.022 + 0.025 * nxt(), 0.21 + 0.05 * nxt(), 0.15 + 0.03 * nxt()
                    book(shelved, moved((at + 0.02 * nxt(), up + w, front - 0.03 * nxt())) @ flat, w, h, d, int(nxt() * 16), pages=False)
                    up += w + 0.0006
    return case, shelved


def shelf_place(name, dx=0.62, dz=0.16):
    """Where on the bookcase a thing stands: in a bay, on a row, a little out from the wall."""
    b, r = SHELF_PLACES[name]
    return (CASE['x0'] + (b + dx) * (CASE['x1'] - CASE['x0']) / CASE['bays'], CASE['rows'][r], dz)


# What stands among the books: the bay (from the poster's end) and the row (from the cupboards' top).
SHELF_PLACES = {'snapshot': (0, 1), 'elephant': (1, 2), 'trinket': (2, 0), 'sprig': (3, 1)}

# ---- free models -----------------------------------------------------------------------------
# name: the Poly Haven model, where its foot goes (`hold='back'`: where the middle of its back
# goes, for what hangs on a wall; `hold='wall'`: where its back meets the floor), its turn in degrees about y (at 0 it faces out from the
# poster's wall), `tall` to give it a height other than its own, `px` the size of its photographs
# (1024 unless said), how rough it is, and how finely light is kept on it.

MODELS = {
    'lounge': dict(model='mid_century_lounge_chair', at=(1.5, 0, 1.55), turn=64, rough=0.5, fine=2.0),
    'table': dict(model='side_table_01', at=(2.35, 0, 1.15), turn=20, rough=0.5, fine=1.5),
    'vase': dict(model='ceramic_vase_01', px=512, at=(2.78, 0, 7.72), rough=0.3),
    'basket': dict(model='wicker_basket_01', at=(-0.55, 0, 0.42), turn=8, tall=0.2, rough=0.8, fine=2.0),
    'duck': dict(model='rubber_duck_toy', px=512, at=(0.05, 0.01, 4.05), turn=140, tall=0.12, rough=0.35),
    'elephant': dict(model='carved_wooden_elephant', px=512, at=shelf_place('elephant'), turn=-20, rough=0.6),
    'snapshot': dict(model='standing_picture_frame_01', px=512, at=shelf_place('snapshot'), turn=75, rough=0.5),
    'succulent': dict(model='potted_plant_04', px=512, at=tuple(ON_DESK @ Vector((1.13, 0.754, 0.3))), rough=0.6),
    'sprig': dict(model='potted_plant_04', px=512, at=shelf_place('sprig'), turn=120, rough=0.6),
    'palm': dict(model='potted_plant_02', at=(-1.25, 0, 7.2), tall=1.25, rough=0.6, fine=1.0),
    'sideboard': dict(model='modern_wooden_cabinet', at=(1.25, 0, 7.98), turn=180, hold='wall', rough=0.5, fine=2.0),
    'pillows': dict(model='throw_pillows_01', at=(4.6, 0.43, 2.45), turn=90, rough=0.9),
    'low': dict(model='modern_coffee_table_01', at=(SEAT['table'][0], 0, SEAT['table'][1]), rough=0.5, fine=2.0),
    'jar': dict(model='ceramic_vase_04', px=512, at=(SEAT['table'][0] + 0.08, 0.39, SEAT['table'][1] - 0.3), rough=0.3),
    'bowl': dict(model='wooden_bowl_01', px=512, at=(SEAT['table'][0] - 0.05, 0.39, SEAT['table'][1] + 0.05), turn=40, rough=0.5),
    'urn': dict(model='ceramic_vase_02', px=512, at=(1.75, 0.68, 7.7), rough=0.3),
    'photo': dict(model='standing_picture_frame_02', px=512, at=(2.28, 0.68, 7.76), turn=290, rough=0.5),
    'bush': dict(model='potted_plant_01', at=(4.5, 0, 7.45), turn=40, rough=0.6, fine=1.0, most=120000),
    'hamper': dict(model='wicker_basket_02', at=(4.55, 0, 5.3), turn=70, tall=0.36, rough=0.8, fine=1.5),
    'folio': dict(model='binder_notebook', px=512, at=tuple(ON_DESK @ Vector((0.0, 0.754, 0.56))), turn=-85, rough=0.6),
    'ukulele': dict(model='Ukulele_01', at=(4.93, 0, 0.8), turn=90, rough=0.4, fine=1.5),
    'bistro': dict(model='outdoor_table_chair_set_01', at=(-4.6, DECK['top'], 4.3), turn=115, rough=0.6, fine=1.0),
    'lantern': dict(model='wooden_lantern_01', px=512, at=(-2.75, DECK['top'], 0.45), turn=30, rough=0.7, fine=1.0),
}


def fetched(model):
    """The model's glTF file, fetched from Poly Haven the first time it is asked for."""
    folder = os.path.join(CACHE, model)
    if not os.path.isdir(folder):

        def get(url, path=None):
            return subprocess.run(['curl', '-sfL', '--max-time', '180', '-A', 'room-builder/1.0', url, *(['-o', path] if path else [])], check=True, capture_output=True).stdout

        entry = json.loads(get('https://api.polyhaven.com/files/' + model))['gltf']['1k']['gltf']
        part = folder + '.part'
        for path, url in {os.path.basename(entry['url']): entry['url'], **{path: inc['url'] for path, inc in entry['include'].items()}}.items():
            target = os.path.normpath(os.path.join(part, path))
            if not target.startswith(part + os.sep):
                raise ValueError(path)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            get(url, target)
        os.rename(part, folder)
    return os.path.join(folder, next(file for file in sorted(os.listdir(folder)) if file.endswith('.gltf')))


def picture_of(material):
    """The photograph a model's material wears, if it wears one."""
    shader = next((node for node in material.node_tree.nodes if node.type == 'BSDF_PRINCIPLED'), None)
    seen, look = set(), [shader.inputs['Base Color']] if shader else []
    while look:
        for link in look.pop().links:
            node = link.from_node
            if node.type == 'TEX_IMAGE' and node.image:
                return node.image
            if node.name not in seen:
                seen.add(node.name)
                look += list(node.inputs)
    return None


def relief_of(source, target, px):
    """
    Beside a Poly Haven photograph lie two more of the same surface: its slopes and its roughness.
    Both go into one picture for the page: the slopes in red and green, the roughness in blue.
    """
    slopes, arm = source.replace('_diff_', '_nor_gl_'), source.replace('_diff_', '_arm_')
    if slopes == source or not os.path.exists(slopes) or not os.path.exists(arm):
        return False
    if os.path.exists(target) and os.path.getmtime(target) >= os.path.getmtime(slopes):
        return True

    def read(file):
        image = bpy.data.images.load(file)
        image.colorspace_settings.name = 'Non-Color'
        image.scale(px, px)
        at = np.empty(px * px * 4, np.float32)
        image.pixels.foreach_get(at)
        bpy.data.images.remove(image)
        return at.reshape(px, px, 4)

    out = np.ones((px, px, 4), np.float32)
    out[:, :, 0:2] = read(slopes)[:, :, 0:2]
    out[:, :, 2] = read(arm)[:, :, 1]
    image = bpy.data.images.new('relief', px, px, alpha=False, is_data=True)
    image.pixels.foreach_set(out.ravel())
    png = target[:-5] + '.png'
    image.filepath_raw, image.file_format = png, 'PNG'
    image.save()
    bpy.data.images.remove(image)
    subprocess.run([CWEBP, '-quiet', '-q', '86', '-m', '6', png, '-o', target], check=True)
    os.remove(png)
    return True


def dress(thing, name, rough, px, thin=()):
    """A paint of its own for each of a model's materials, with its photographs at a size the page can afford."""
    mesh = thing.data
    worn = {poly.material_index for poly in mesh.polygons}
    for slot, material in enumerate(list(mesh.materials)):
        if slot not in worn:
            continue
        paint = name if slot == 0 else f'{name}_{slot + 1}'
        image = picture_of(material)
        PAINT[paint] = dict(colour=(0.5, 0.5, 0.5), rough=rough)
        if slot in thin:
            PAINT[paint]['thin'] = 0.6
        if image:
            source, target = bpy.path.abspath(image.filepath), os.path.join(PUBLIC, 'room', f'm-{paint}.webp')
            if not os.path.exists(target) or os.path.getmtime(target) < os.path.getmtime(source):
                subprocess.run([CWEBP, '-quiet', '-q', '84', '-m', '6', '-resize', str(px), str(px), source, '-o', target], check=True)
            PAINT[paint]['picture'] = f'room/m-{paint}.webp'
            if relief_of(source, target[:-5] + '-n.webp', px):
                PAINT[paint]['relief'] = f'room/m-{paint}-n.webp'
        mesh.materials[slot] = paint_for(paint, None)


# ---- plants ---------------------------------------------------------------------------------------
# What grows in the garden. Each is one mesh, drawn by the page wherever `copies` says: x, z, a
# turn in degrees and how much larger than the first. A tree from Poly Haven is a million
# triangles and more, made of loose pieces (a spray of leaves, a twig); `keep` says what share of
# the pieces of each of its materials stay, and `swell` how much larger those are made, so the
# crown stays as full. `squash` says to what share a material that is one solid piece (a trunk)
# is thinned instead. `thin` names the materials light comes through.


def spots():
    """Where the flowers grow: along the inside of the fence, and at the two ends of the steps."""
    rnd, f, out = numbers(23), FENCE, []
    z = f['z0'] + 0.9
    while z < f['z1'] - 0.5:
        if not f['gate'][0] - 0.5 < z < f['gate'][1] + 0.5:
            out.append((f['x'] + 0.45 + 0.3 * rnd(), z, 360 * rnd(), 0.8 + 0.5 * rnd()))
        z += 1.5 + 1.2 * rnd()
    for side, inward in ((f['z0'], 1), (f['z1'], -1)):
        x = f['x'] + 1.2
        while x < LAND['deck'][0] - 1.0:
            out.append((x, side + inward * (0.45 + 0.3 * rnd()), 360 * rnd(), 0.8 + 0.5 * rnd()))
            x += 1.8 + 1.6 * rnd()
    a, b = DECK['steps']
    return out + [(LAND['deck'][0] - 0.5, a - 0.5, 40, 1.1), (LAND['deck'][0] - 0.55, b + 0.45, 200, 1.25)]


def screen():
    """Where the shrubs stand: a little way outside the fence, along its far side and down both others, each clump lying along the fence."""
    rnd, f, out = numbers(47), FENCE, []
    z = f['z0'] - 1.5
    while z < f['z1'] + 2.5:
        out.append((f['x'] - 2.4 - 0.9 * rnd(), z, 90 + 180 * round(rnd()) + 24 * (rnd() - 0.5), 0.9 + 0.3 * rnd()))
        z += 3.6 + 0.6 * rnd()
    for side, outward in ((f['z0'], -1), (f['z1'], 1)):
        x = f['x'] + 1.5
        while x < ROOM['x0'] - 2.5:
            out.append((x, side + outward * (2.3 + 0.8 * rnd()), 180 * round(rnd()) + 24 * (rnd() - 0.5), 0.9 + 0.3 * rnd()))
            x += 3.6 + 0.6 * rnd()
    return out


# The trees behind the fence stand lower where the sun crosses (out from the doors and toward +z),
# so that it clears them for most of its day and the room keeps its light.
PLANTS = {
    'canopy': dict(
        model='jacaranda_tree',
        part=12,
        tall=12.0,
        keep={0: 0.022, 2: 0.034},
        swell={0: 1.7, 2: 4.4},
        squash={1: 0.07},
        sink=0.1,
        thin=(2,),
        rough=0.6,
        # The row nearest the fence first: `casts` of them shade the garden and the room. The rest stand behind, filling the gaps.
        casts=12,
        copies=(
            (-32.5, -15.0, 20, 1.05), (-32.0, -6.0, 130, 0.98), (-33.0, 3.0, 250, 1.1), (-31.5, 12.0, 70, 0.62), (-31.5, 20.5, 310, 0.66), (-32.5, 29.5, 160, 0.85),
            (-22.0, -20.5, 200, 0.9), (-11.0, -20.0, 95, 1.0), (0.5, -21.0, 300, 0.92),
            (-22.0, 28.5, 30, 0.88), (-11.0, 28.0, 160, 0.97), (0.5, 29.0, 240, 0.9),
            (-40.0, -21.0, 60, 1.15), (-40.5, -10.5, 330, 1.1), (-39.5, -1.5, 110, 1.2), (-40.0, 7.5, 210, 1.05), (-40.0, 16.5, 15, 0.75), (-40.5, 25.5, 280, 0.78), (-39.5, 35.0, 140, 1.1),
            (-28.0, -28.5, 45, 1.1), (-15.5, -27.5, 170, 1.05), (-4.0, -28.0, 260, 1.15),
            (-28.0, 36.5, 100, 1.1), (-16.0, 36.0, 350, 1.05), (-4.0, 36.0, 190, 1.12),
        ),
    ),
    'hedge': dict(model='searsia_lucida', part=13, tall=3.6, keep={0: 0.2, 1: 0.26, 2: 0.3}, swell={0: 2.3, 1: 2.1}, thin=(0, 1), rough=0.6, copies=tuple(screen())),
    'tree': dict(model='island_tree_01', part=10, tall=8.5, keep={1: 0.2, 2: 0.1}, swell={1: 1.9}, sink=0.22, thin=(1, 2), rough=0.6, copies=((-9.3, 6.2, 0, 1.0), (-7.4, 7.6, 75, 0.55), (-18.5, -5.5, 140, 0.88), (-22.0, 15.0, 250, 1.12))),
    'flowers': dict(model='celandine_01', part=11, tall=0.4, thin=(0,), rough=0.6, copies=tuple(spots())),
}
TO_BLENDER = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))


def plant(name, spec):
    """A Poly Haven plant as one mesh standing at the room's origin, thinned if it must be, and its copies for the bake."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=fetched(spec['model']))
    bpy.context.view_layer.update()
    new = [thing for thing in bpy.data.objects if thing not in before]
    parts = [thing for thing in new if thing.type == 'MESH']
    for part in parts:
        world = part.matrix_world.copy()
        part.data = part.data.copy()
        part.parent = None
        part.matrix_world = Matrix.Identity(4)
        part.data.transform(world)
    for thing in new:
        if thing.type != 'MESH':
            bpy.data.objects.remove(thing)
    bpy.ops.object.select_all(action='DESELECT')
    for part in parts:
        part.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    if len(parts) > 1:
        bpy.ops.object.join()
    for slot, share in spec.get('squash', {}).items():
        # A trunk is one piece and cannot lose pieces: it is taken off, thinned, and put back.
        whole = parts[0]
        only(whole)
        mesh = whole.data
        worn, long = np.empty(len(mesh.polygons), np.int32), np.empty(len(mesh.polygons), np.int32)
        mesh.polygons.foreach_get('material_index', worn)
        mesh.polygons.foreach_get('loop_total', long)
        chosen = np.repeat(worn == slot, long)
        for block, key in ((mesh.vertices, 'vertex_index'), (mesh.edges, 'edge_index')):
            index, marked = np.empty(len(mesh.loops), np.int32), np.zeros(len(block), bool)
            mesh.loops.foreach_get(key, index)
            marked[index[chosen]] = True
            block.foreach_set('select', marked)
        mesh.polygons.foreach_set('select', worn == slot)
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.separate(type='SELECTED')
        bpy.ops.object.mode_set(mode='OBJECT')
        taken = next(thing for thing in bpy.context.selected_objects if thing is not whole)
        taken.modifiers.new('thin', 'DECIMATE').ratio = share
        only(taken)
        bpy.ops.object.modifier_apply(modifier='thin')
        whole.select_set(True)
        bpy.context.view_layer.objects.active = whole
        bpy.ops.object.join()
    source = parts[0].data
    source.calc_loop_triangles()
    corners, triangles, loops = len(source.vertices), len(source.loop_triangles), len(source.loops)

    def read(block, key, kind, wide):
        at = np.empty(len(block) * wide, kind)
        block.foreach_get(key, at)
        return at.reshape(-1, wide) if wide > 1 else at

    at = read(source.vertices, 'co', np.float32, 3)
    of, loop_of, paint_of = read(source.loop_triangles, 'vertices', np.int32, 3), read(source.loop_triangles, 'loops', np.int32, 3), read(source.loop_triangles, 'material_index', np.int32, 1)
    uv, facing = read(source.uv_layers[0].data, 'uv', np.float32, 2), read(source.corner_normals, 'vector', np.float32, 3)
    stay = np.ones(triangles, bool)
    if 'keep' in spec:
        # Which loose piece each corner belongs to: the lowest-numbered corner it is joined to.
        piece, ends = np.arange(corners), np.concatenate([of[:, (0, 1)], of[:, (1, 2)]])
        while True:
            low = np.minimum(piece[ends[:, 0]], piece[ends[:, 1]])
            new_ = piece.copy()
            np.minimum.at(new_, ends[:, 0], low)
            np.minimum.at(new_, ends[:, 1], low)
            new_ = new_[new_[new_]]
            if (new_ == piece).all():
                break
            piece = new_
        _, piece = np.unique(piece, return_inverse=True)
        pieces = int(piece.max()) + 1
        worn = np.zeros(pieces, np.int32)
        worn[piece[of[:, 0]]] = paint_of
        slots = max(len(source.materials), 1)
        keep = np.array([spec['keep'].get(slot, 1.0) for slot in range(slots)])[worn]
        swell = np.array([spec.get('swell', {}).get(slot, 1.0) for slot in range(slots)], np.float32)[worn]
        kept = np.random.default_rng(5).random(pieces) < keep
        total, share = np.zeros((pieces, 3), np.float64), np.zeros(pieces)
        np.add.at(total, piece, at)
        np.add.at(share, piece, 1)
        middle = (total / share[:, None]).astype(np.float32)
        at = middle[piece] + (at - middle[piece]) * swell[piece][:, None]
        stay = kept[piece[of[:, 0]]]
    # Stood at the origin, `tall` high: a trunk by the middle of its foot, a bed of plants by its own middle.
    low, top = at[:, 2].min(), at[:, 2].max()
    foot = at[at[:, 2] < low + 0.03 * (top - low)] if 'keep' in spec else at
    at = (at - np.array([(foot[:, 0].min() + foot[:, 0].max()) / 2, (foot[:, 1].min() + foot[:, 1].max()) / 2, low], np.float32)) * (spec['tall'] / (top - low))
    used, back = np.unique(of[stay], return_inverse=True)
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(at[used].tolist(), [], back.reshape(-1, 3).tolist())
    mesh.uv_layers.new(name='picture').data.foreach_set('uv', uv[loop_of[stay]].ravel())
    mesh.polygons.foreach_set('material_index', paint_of[stay])
    mesh.polygons.foreach_set('use_smooth', [True] * len(mesh.polygons))
    for material in source.materials:
        mesh.materials.append(material)
    mesh.normals_split_custom_set(facing[loop_of[stay]].reshape(-1, 3).tolist())
    mesh.update()
    bpy.data.objects.remove(parts[0])
    thing = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(thing)
    dress(thing, name, spec.get('rough', 0.6), spec.get('px', 1024), spec.get('thin', ()))
    print('ROOM plant', name, 'has', len(mesh.polygons), 'of', triangles, 'triangles', flush=True)
    # How far from its foot it reaches: the page leaves out a copy that the camera or the sun cannot see.
    spec['reach'] = round(float(np.linalg.norm(at[used], axis=1).max()), 2)
    # The page draws the one mesh at each place. The bake needs the trees there too, to shade the glass.
    thing.hide_render = True
    if 'keep' in spec:
        for k, (x, z, turn, grow) in enumerate(spec['copies']):
            copy = bpy.data.objects.new(f'{name}-{k}', mesh)
            copy.matrix_world = TO_BLENDER @ moved((x, ground(x, z) - spec.get('sink', 0.0) * grow, z)) @ turned(math.radians(turn)) @ Matrix.Scale(grow, 4) @ TO_BLENDER.inverted()
            bpy.context.scene.collection.objects.link(copy)
    return thing


def model(name, spec):
    """A Poly Haven model as one mesh, thinned, stood where `spec` says, wearing paints of its own."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=fetched(spec['model']))
    bpy.context.view_layer.update()
    new = [thing for thing in bpy.data.objects if thing not in before]
    parts = [thing for thing in new if thing.type == 'MESH']
    for part in parts:
        world = part.matrix_world.copy()
        part.data = part.data.copy()
        part.parent = None
        part.matrix_world = Matrix.Identity(4)
        part.data.transform(world)
    for thing in new:
        if thing.type != 'MESH':
            bpy.data.objects.remove(thing)
    bpy.ops.object.select_all(action='DESELECT')
    for part in parts:
        part.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    if len(parts) > 1:
        bpy.ops.object.join()
    thing, mesh = parts[0], parts[0].data
    thing.name = mesh.name = name
    # No glass: the page has none anywhere.
    panes = [slot for slot, material in enumerate(mesh.materials) if 'glass' in material.name]
    if panes:
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bmesh.ops.delete(bm, geom=[face for face in bm.faces if face.material_index in panes], context='FACES')
        bm.to_mesh(mesh)
        bm.free()
    mesh.calc_loop_triangles()
    most = spec.get('most', 60000)
    if len(mesh.loop_triangles) > most:
        thin = thing.modifiers.new('thin', 'DECIMATE')
        thin.ratio = most / len(mesh.loop_triangles)
        only(thing)
        bpy.ops.object.modifier_apply(modifier='thin')
    # Into the room's own measure, then to its place: glTF and the room agree on which way is up.
    room = TO_BLENDER
    mesh.transform(room.inverted())
    at = np.array([v.co for v in mesh.vertices])
    low, top = at.min(axis=0), at.max(axis=0)
    grow = spec['tall'] / (top[1] - low[1]) if 'tall' in spec else 1.0
    hold = spec.get('hold', 'foot')
    held = ((low[0] + top[0]) / 2, (low[1] + top[1]) / 2 if hold == 'back' else low[1], (low[2] + top[2]) / 2 if hold == 'foot' else low[2])
    print('ROOM model', name, 'is', [round(float(k), 3) for k in top - low], flush=True)
    mesh.transform(room @ moved(spec['at']) @ turned(math.radians(spec.get('turn', 0))) @ Matrix.Scale(grow, 4) @ moved([-k for k in held]))
    if 'custom_normal' in mesh.attributes:
        mesh.attributes.remove(mesh.attributes['custom_normal'])
    for poly in mesh.polygons:
        poly.use_smooth = True
    mesh.set_sharp_from_angle(angle=math.radians(50))
    while len(mesh.uv_layers) > 1:
        mesh.uv_layers.remove(mesh.uv_layers[-1])
    mesh.uv_layers[0].name = 'picture'
    dress(thing, name, spec.get('rough', 0.6), spec.get('px', 1024))
    mesh.update()
    thing['own'] = True
    FINE[name] = spec.get('fine', 4.0)
    return thing


def write_spines():
    """The colours of the books, as a small picture: sixteen squares."""
    size, cell = 256, 64
    grain = np.random.default_rng(3).random((size, size, 1), dtype=np.float32)
    sheet_ = np.ones((size, size, 4), np.float32)
    for k, colour in enumerate(SPINES):
        row, col = k // 4, k % 4
        sheet_[row * cell : (row + 1) * cell, col * cell : (col + 1) * cell, :3] = np.array(colour) ** (1 / 2.2)
    sheet_[:, :, :3] *= 0.96 + 0.08 * grain
    image = bpy.data.images.new('spines', size, size, alpha=False)
    image.pixels.foreach_set(np.clip(sheet_, 0, 1).ravel())
    png = os.path.join(PUBLIC, 'room', 'spines.png')
    image.filepath_raw, image.file_format = png, 'PNG'
    image.save()
    subprocess.run([CWEBP, '-quiet', '-q', '90', png, '-o', png[:-4] + '.webp'], check=True)
    os.remove(png)


def build(poster_file):
    for block in (bpy.data.objects, bpy.data.meshes, bpy.data.materials, bpy.data.lights, bpy.data.cameras):
        for item in list(block):
            block.remove(item)
    for name in sorted(os.listdir(TEXTURES)):
        shutil.copyfile(os.path.join(TEXTURES, name), os.path.join(PUBLIC, 'room', name))
    write_spines()
    things = [*shell(), doors(), *deck(), land(), fence(), stones(), family(), desk(), *computer(), *lamp(), mug(), books(), *chair(), rug(), toys(), fig(), poster()]
    things += [beams(), curtains(), framed(), *bookcase(), sofa(), slats(), *lamps(), piles()]
    made = {thing.name: make(thing, poster_file) for thing in things}
    made['land'].visible_shadow = False  # the page's sun reaches the glass whatever hill stands before it
    for name, spec in MODELS.items():
        made[name] = model(name, spec)
    for name, spec in PLANTS.items():
        made[name] = plant(name, spec)
    return made


# ---- light and a camera, for a picture straight out of Blender -----------------------------------------


MOON = (11.0, 30.0)  # the moon's height and bearing, in degrees; it stays put


def toward(height, bearing):
    h, a = math.radians(height), math.radians(bearing)
    return Vector((-math.cos(h) * math.cos(a), math.sin(h), math.cos(h) * math.sin(a)))


class Lights:
    """The four sources: the sky, the sun (or the moon), the lamps, the display."""

    def __init__(self):
        scene = bpy.context.scene
        world = bpy.data.worlds.new('sky')
        world.use_nodes = True
        nodes, links = world.node_tree.nodes, world.node_tree.links
        self.sky = nodes['Background']
        # Pale sky above the horizon, and under it, past the last hill, the green of the land.
        way, split, ramp = nodes.new('ShaderNodeTexCoord'), nodes.new('ShaderNodeSeparateXYZ'), nodes.new('ShaderNodeValToRGB')
        links.new(way.outputs['Generated'], split.inputs['Vector'])
        links.new(split.outputs['Z'], ramp.inputs['Fac'])
        ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[0].color = 0.0, (0.16, 0.22, 0.07, 1)
        ramp.color_ramp.elements[1].position, ramp.color_ramp.elements[1].color = 0.03, (0.6, 0.74, 1.0, 1)
        links.new(ramp.outputs['Color'], self.sky.inputs['Color'])
        scene.world = world
        sun = bpy.data.lights.new('sun', 'SUN')
        sun.angle = math.radians(1.2)
        self.sun = bpy.data.objects.new('sun', sun)
        scene.collection.objects.link(self.sun)
        # A bulb under a dome is too small for the tracer to find: each has a point of light where it is.
        self.lamps = []
        for at, watts in ((ON_DESK @ SHADE, 6.0), (Vector(SEAT['reach']) + Vector((0, 0.02, 0)), 9.0)):
            lamp_ = bpy.data.lights.new('lamp', 'POINT')
            lamp_.shadow_soft_size, lamp_.color = 0.02, (1.0, 0.58, 0.26)
            held = bpy.data.objects.new('lamp-light', lamp_)
            held.location = to_blender(at)
            scene.collection.objects.link(held)
            self.lamps.append((lamp_, watts))
        # The sky reaches the room through one opening: tell the tracer where it is.
        opening = bpy.data.lights.new('opening', 'AREA')
        opening.shape, opening.size, opening.size_y = 'RECTANGLE', DOORS['z1'] - DOORS['z0'], DOORS['top']
        opening.cycles.is_portal = True
        door = bpy.data.objects.new('opening', opening)
        door.location = to_blender(Vector((ROOM['x0'] - DEEP / 2, DOORS['top'] / 2, (DOORS['z0'] + DOORS['z1']) / 2)))
        door.rotation_euler = Vector(to_blender(Vector((-1, 0, 0)))).to_track_quat('Z', 'Y').to_euler()
        scene.collection.objects.link(door)

    def set(self, sky=0.0, sun=0.0, sun_toward_=None, sun_colour=(1, 1, 1), lamps=0.0):
        self.sky.inputs['Strength'].default_value = sky
        self.sun.data.energy, self.sun.data.color = sun, sun_colour
        if sun_toward_ is not None:
            self.sun.rotation_euler = Vector(to_blender(sun_toward_)).to_track_quat('Z', 'Y').to_euler()
        for lamp_, watts in self.lamps:
            lamp_.energy = watts * lamps
        for name, spec in PAINT.items():
            if 'glow' in spec and name in _paints:
                _paints[name].node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].default_value = spec['power'] * lamps


def light(u):
    warm = math.sin(math.pi * u)
    Lights().set(sky=1.6, sun=7.0, sun_toward_=sun_toward(u), sun_colour=(1.0, 0.72 + 0.2 * warm, 0.5 + 0.38 * warm), lamps=1.0)


def camera(width, height, turn=0.0, stand=None):
    """The page's widest frame from EYE: 1.2 m across a metre ahead. `turn` looks that many degrees to the right."""
    scene = bpy.context.scene
    data = bpy.data.cameras.new('eye')
    data.sensor_fit, data.sensor_width = 'HORIZONTAL', 36.0
    data.lens = 36.0 / 1.2
    data.clip_start, data.clip_end = 0.05, 2000
    eye = bpy.data.objects.new('eye', data)
    way = TURN - math.radians(turn)
    ahead = Vector((-math.sin(way), 0, -math.cos(way)))
    eye.location = to_blender(Vector((stand[0], EYE.y, stand[1])) if stand else EYE)
    eye.rotation_euler = (-Vector(to_blender(ahead))).to_track_quat('Z', 'Y').to_euler()
    scene.collection.objects.link(eye)
    scene.camera = eye
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = width, height, 100


def render(path, samples):
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 8
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.exposure = 0.0
    scene.render.image_settings.file_format = 'PNG'
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


# ---- the light on the surfaces, and the file the page reads ------------------------------------------------

UNLIT = ('screen', 'bulb', 'glows', 'land', 'fence', 'stones', 'family', *PLANTS)
# What stands out of doors is drawn in the sun's and the sky's own light, not from the pictures:
# the fence and the stones as they stand, the land, the walkers (there by day), and the plants, copy by copy.
OUT = {'fence': 2, 'stones': 2, 'land': 3, 'family': 4, **{name: spec['part'] for name, spec in PLANTS.items()}}
# How finely light is kept on a thing, by area, against the near walls and the floor. What is
# not named here is kept four times as finely.
FINE = {'shell': 1.0, 'far': 1.0, 'deck': 0.3, 'stairs': 0.3, 'joists': 0.01, 'beams': 0.3, 'case': 0.5, 'shelved': 0.6, 'slats': 0.6, 'rug': 0.6, 'curtains': 1.0, 'framed': 1.0, 'desk': 2.0, 'doors': 1.5, 'fig': 2.0, 'sofa': 2.0}
# What keeps its light as one flat picture, and which two of Blender's axes that picture lies along.
FLAT = {'shelved': (0, 2), 'deck': (0, 1), 'slats': (1, 2)}
SUN_STOPS = (0.04, 0.27, 0.5, 0.73, 0.96)
GAMMA = 2.6


def only(thing):
    bpy.ops.object.select_all(action='DESELECT')
    thing.select_set(True)
    bpy.context.view_layer.objects.active = thing


def unwrap(made):
    """
    Gives every lit thing a second set of picture coordinates, all in one square, and joins them.
    A model keeps the layout its maker gave it, whole, as one block of that square: its
    thousands of scraps were set out with room between them once, and need not be again.
    """
    lit = [name for name in made if name not in UNLIT]
    blocks = []
    for name in lit:
        thing, mesh = made[name], made[name].data
        own = bool(thing.get('own'))
        mesh.attributes.new('block', 'INT', 'FACE').data.foreach_set('value', [len(blocks) + 1 if own else 0] * len(mesh.polygons))
        # A model is already laid out flat for its photograph: the light can use the same layout.
        mesh.uv_layers.active = mesh.uv_layers['picture']
        mesh.uv_layers.active = mesh.uv_layers.new(name='light')
        part = mesh.attributes.new('part', 'INT', 'FACE')
        part.data.foreach_set('value', [1 if name == 'seat' else 0] * len(mesh.polygons))
        if name in FLAT:
            # Hundreds of books would be thousands of scraps. Seen from the room they are one
            # flat picture of spines, so that is how their light is kept: along the wall and up.
            # The deck's boards are kept the same way, as one floor seen from above.
            flat = np.empty(len(mesh.vertices) * 3, np.float32)
            mesh.vertices.foreach_get('co', flat)
            corners = np.empty(len(mesh.loops), np.int32)
            mesh.loops.foreach_get('vertex_index', corners)
            spread = flat.reshape(-1, 3)[corners][:, FLAT[name]] * math.sqrt(FINE[name])
            mesh.uv_layers['light'].data.foreach_set('uv', spread.ravel())
            continue
        if not own:
            only(thing)
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_all(action='SELECT')
            bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.0)
            bpy.ops.object.mode_set(mode='OBJECT')
        # The same share of the square for the same area of surface, times how fine this thing is kept.
        layer = mesh.uv_layers['light']
        at = np.empty(len(mesh.loops) * 2, np.float32)
        layer.data.foreach_get('uv', at)
        at = at.reshape(-1, 2)
        flat = 0.0
        for poly in mesh.polygons:
            ring = at[poly.loop_start : poly.loop_start + poly.loop_total]
            turn = np.roll(ring, -1, axis=0)
            flat += abs(float(np.sum(ring[:, 0] * turn[:, 1] - turn[:, 0] * ring[:, 1]))) / 2
        real = sum(poly.area for poly in mesh.polygons)
        at *= math.sqrt(FINE.get(name, 4.0) * real / max(flat, 1e-12))
        if own:
            at -= at.min(axis=0)
            blocks.append(at.max(axis=0) * 1.02)
        layer.data.foreach_set('uv', at.ravel())
    bpy.ops.object.select_all(action='DESELECT')
    for name in lit:
        made[name].select_set(True)
    bpy.context.view_layer.objects.active = made['shell']
    bpy.ops.object.join()
    joined = made['shell']
    joined.name = 'lit'
    mesh = joined.data
    mesh.uv_layers.active = mesh.uv_layers['light']

    def read(block, key, kind, wide=1):
        at = np.empty(len(block) * wide, kind)
        block.foreach_get(key, at)
        return at.reshape(-1, wide) if wide > 1 else at

    # One triangle of each model stands in for its whole block while the square is packed: its
    # corners go to three corners of the block, and where they land says where the block landed.
    which, start, total = read(mesh.attributes['block'].data, 'value', np.int32), read(mesh.polygons, 'loop_start', np.int32), read(mesh.polygons, 'loop_total', np.int32)
    of = np.repeat(which, total)
    at = read(mesh.uv_layers['light'].data, 'uv', np.float32, 2)
    before = at.copy()
    stood = [int(np.argmax(which == k + 1)) for k in range(len(blocks))]
    for face, (wide, high) in zip(stood, blocks):
        at[start[face] : start[face] + 3] = ((0, 0), (wide, 0), (0, high))
    mesh.uv_layers['light'].data.foreach_set('uv', at.ravel())
    chosen = which == 0
    chosen[stood] = True
    bpy.context.scene.tool_settings.use_uv_select_sync = False
    bpy.context.tool_settings.mesh_select_mode = (False, False, True)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='DESELECT')
    bpy.ops.object.mode_set(mode='OBJECT')
    mesh.polygons.foreach_set('select', chosen)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.uv.select_all(action='SELECT')
    bpy.ops.uv.pack_islands(rotate=True, shape_method='AABB', margin_method='FRACTION', margin=0.003)
    bpy.ops.object.mode_set(mode='OBJECT')
    at = read(mesh.uv_layers['light'].data, 'uv', np.float32, 2)
    for k, (face, (wide, high)) in enumerate(zip(stood, blocks)):
        corner, across, up = (at[start[face] + i].copy() for i in range(3))
        mine = of == k + 1
        at[mine] = corner + np.outer(before[mine, 0] / wide, across - corner) + np.outer(before[mine, 1] / high, up - corner)
    mesh.uv_layers['light'].data.foreach_set('uv', at.ravel())
    print('ROOM packed', len(blocks), 'blocks; the square is', round(float(at.max()), 3), 'wide', flush=True)
    return joined


def bake(lit, lights, samples, size):
    """The eight pictures of light, each `size` square: (name, red green blue per square, bottom row first)."""
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = samples
    scene.cycles.max_bounces = 8
    # Most of this light has bounced off a small bright patch first: let the tracer learn where from.
    scene.cycles.use_guiding = True
    target = bpy.data.images.new('light', size, size, alpha=True, float_buffer=True, is_data=True)
    for paint in lit.data.materials:
        node = paint.node_tree.nodes.new('ShaderNodeTexImage')
        node.image = target
        paint.node_tree.nodes.active = node
    # A sun of strength pi gives a face turned to it a direct light of 1: bounced light is kept
    # in the same measure, so the page adds its own direct light to it without a factor.
    passes = [('sky', dict(sky=1.0), {'DIRECT', 'INDIRECT'}), ('lamps', dict(lamps=1.0), {'DIRECT', 'INDIRECT'})]
    passes.append(('moon', dict(sun=math.pi, sun_toward_=toward(*MOON)), {'INDIRECT'}))
    passes += [(f'sun {stop}', dict(sun=math.pi, sun_toward_=sun_toward(stop)), {'INDIRECT'}) for stop in SUN_STOPS]
    out = []
    for name, setting, which in passes:
        lights.set(**setting)
        # The lamp's light finds the walls by way of its own shade now and then, as stray bright
        # specks: no one path of it may count for more than a lit face does.
        scene.cycles.sample_clamp_indirect = 1.0 if name == 'lamps' else 0.0
        scene.cycles.blur_glossy = 1.0 if name == 'lamps' else 0.0
        # It is also the only light there is at night, shown three times as bright: it gets more
        # samples, and no guiding, whose guesses show on a lamplit wall as soft blotches.
        scene.cycles.samples = samples * (6 if name == 'lamps' else 1)
        scene.cycles.use_guiding = name != 'lamps'
        only(lit)
        began = time.time()
        bpy.ops.object.bake(type='DIFFUSE', pass_filter=which, margin=0, use_clear=True, uv_layer='light')
        got = np.empty(size * size * 4, np.float32)
        target.pixels.foreach_get(got)
        got = settled(got.reshape(size, size, 4), 3 if name == 'lamps' else 1)
        print('ROOM baked', name, 'in', round(time.time() - began), 's, mean', float(got.mean()), flush=True)
        out.append((name, got))
    return out


def settled(got, passes=1):
    """Takes the last grain out of a baked picture, in `passes` goes, and spreads it past the edges of its islands."""
    light_, there = got[:, :, :3].copy(), (got[:, :, 3] > 0.5).astype(np.float32)

    def around(values, weights):
        total, share = np.zeros_like(values), np.zeros_like(weights)
        for dy, dx, k in ((0, 0, 4), (0, 1, 2), (0, -1, 2), (1, 0, 2), (-1, 0, 2), (1, 1, 1), (1, -1, 1), (-1, 1, 1), (-1, -1, 1)):
            total += k * np.roll(values * weights[:, :, None], (dy, dx), (0, 1))
            share += k * np.roll(weights, (dy, dx), (0, 1))
        return total, share

    # A small blur that never reads outside the surfaces: islands sit a few squares apart.
    for _ in range(passes):
        total, share = around(light_, there)
        light_ = np.where(there[:, :, None] > 0, total / np.maximum(share, 1e-9)[:, :, None], 0)
    # Then each empty square next to a filled one takes its neighbours' mean, eight times over.
    for _ in range(8):
        total, share = around(light_, there)
        grow = (there == 0) & (share > 0)
        light_[grow] = (total / np.maximum(share, 1e-9)[:, :, None])[grow]
        there = np.where(grow, 1.0, there).astype(np.float32)
    return light_


def write_light(layers, size, path):
    """Two pictures across and four down, each as (value / scale) ^ (1 / gamma). Returns the scales."""
    sheet_ = np.zeros((4 * size, 2 * size, 4), np.float32)
    sheet_[:, :, 3] = 1
    scales = []
    for i, (_, got) in enumerate(layers):
        # Up to the brightest surface, but not so far that a lamp's own shade costs the room its shades.
        scale = max(min(float(np.percentile(got, 99.95)) * 1.05, float(np.percentile(got, 99.0)) * 3), 1e-6)
        scales.append(round(scale, 5))
        row, col = 3 - i // 2, i % 2  # the first picture is top left; Blender counts rows from the bottom
        sheet_[row * size : (row + 1) * size, col * size : (col + 1) * size, :3] = np.clip(got / scale, 0, 1) ** (1 / GAMMA)
    image = bpy.data.images.new('sheet', 2 * size, 4 * size, alpha=False, float_buffer=False, is_data=True)
    image.pixels.foreach_set(sheet_.ravel())
    image.filepath_raw, image.file_format = path, 'PNG'
    image.save()
    return scales


def export(things, path):
    """Every corner of every mesh once, in the room's own coordinates, and the triangles by paint."""
    seen, corners, groups = {}, [], {}
    for thing in things:
        mesh = thing.data
        mesh.calc_loop_triangles()
        picture = mesh.uv_layers['picture'].data
        light_at = mesh.uv_layers['light'].data if 'light' in mesh.uv_layers else None
        parts = mesh.attributes['part'].data if 'part' in mesh.attributes else None
        normals = mesh.corner_normals
        for tri in mesh.loop_triangles:
            paint = mesh.materials[tri.material_index].name
            part = parts[tri.polygon_index].value if parts else 0
            for loop in tri.loops:
                p, n = mesh.vertices[mesh.loops[loop].vertex_index].co, normals[loop].vector
                uv, lm = picture[loop].uv, light_at[loop].uv if light_at else (0.0, 0.0)
                corner = (
                    round(p.x, 5), round(p.z, 5), round(-p.y, 5),
                    round(n.x * 127), round(n.z * 127), round(-n.y * 127),
                    round(uv[0], 5), round(1 - uv[1], 5),
                    round(lm[0] * 65535), round((1 - lm[1]) * 65535),
                )
                key = (corner, paint, part)
                if key not in seen:
                    seen[key] = len(corners)
                    corners.append(corner)
                groups.setdefault((paint, part), []).append(seen[key])
    kind = np.dtype([('p', '<f4', 3), ('n', 'i1', 4), ('uv', '<f4', 2), ('lm', '<u2', 2)])
    packed = np.zeros(len(corners), kind)
    for i, c in enumerate(corners):
        packed[i] = (c[0:3], (*c[3:6], 0), c[6:8], (min(65535, max(0, c[8])), min(65535, max(0, c[9]))))
    order, listed, first = [], [], 0
    for (paint, part), indices in sorted(groups.items()):
        listed.append(dict(paint=paint, part=part, first=first, count=len(indices)))
        order += indices
        first += len(indices)
    with open(path, 'wb') as file:
        file.write(np.array([len(corners), len(order)], '<u4').tobytes())
        file.write(packed.tobytes())
        file.write(np.array(order, '<u4').tobytes())
    return listed, len(corners), len(order) // 3


def places():
    """What the page has to know about where things are."""
    along = [[CASE['x0'] + 0.3 + 0.55 * k, 0.05, 0.8] for k in range(9)]
    desk_ = [list((ON_DESK @ Vector((DESK.x + dx, 0, DESK.z))).xz) + [0.62] for dx in (-0.55, 0.0, 0.55)]
    couch = [[SOFA['x'] - SOFA['deep'] / 2, SOFA['z'] + dz, 0.8] for dz in (-0.9, -0.3, 0.3, 0.9)]
    couch += [[SEAT['table'][0], SEAT['table'][1] + dz, 0.55] for dz in (-0.35, 0.35)]
    couch += [[*SEAT['lamp'], 0.4], [MODELS['hamper']['at'][0], MODELS['hamper']['at'][2], 0.55], [MODELS['bush']['at'][0], MODELS['bush']['at'][2], 0.65]]
    face = lid()
    glass = [face @ Vector((x, y, 0.0046)) for x, y in ((-GLASS['half'], GLASS['low']), (GLASS['half'], GLASS['low']), (GLASS['half'], GLASS['high']), (-GLASS['half'], GLASS['high']))]
    board = [[MODELS['sideboard']['at'][0] + dx, 7.75, 0.6] for dx in (-0.65, 0.0, 0.65)]
    stood = [[spec['at'][0], spec['at'][2], reach] for spec, reach in ((MODELS['lounge'], 0.8), (MODELS['table'], 0.5), (MODELS['palm'], 0.75), (MODELS['basket'], 0.5), (MODELS['vase'], 0.45))]
    stood.append([CORNER_LAMP.x, CORNER_LAMP.z, 0.5])
    return dict(
        sunStops=list(SUN_STOPS),
        eye=list(EYE),
        turn=math.degrees(TURN),
        chair=[CHAIR.x, CHAIR.z],
        # The display's glass: its corners as someone facing it sees them, from the lower left round to the upper left.
        screen=[[round(k, 5) for k in corner] for corner in glass],
        room=[ROOM['x0'], ROOM['x1'], 0.0, ROOM['high'], ROOM['z0'], ROOM['z1']],
        # The doors' opening: its outer and inner faces, its foot and head, its two ends.
        opening=[ROOM['x0'] - DEEP, ROOM['x0'], 0.0, DOORS['top'], DOORS['z0'], DOORS['z1']],
        # What a walker goes round, as circles on the floor: x, z and radius.
        land={key: [list(wave) for wave in value] if key == 'waves' else (list(value) if isinstance(value, tuple) else value) for key, value in LAND.items()},
        # Each plant's part, whether it is tall enough to shade the garden and the room, and its copies: x, y, z, a turn in degrees, and how much larger.
        plants={name: dict(part=spec['part'], shade='keep' in spec, casts=spec.get('casts', len(spec['copies'])), reach=spec['reach'], copies=[[x, round(ground(x, z) - spec.get('sink', 0.0) * grow, 4), z, round(turn, 2), round(grow, 3)] for x, z, turn, grow in spec['copies']]) for name, spec in PLANTS.items()},
        # The garden, for the sun's second picture: the ground the trees shade, out to the trees behind the fence, and how high they stand.
        garden=[FENCE['x'] - 20.0, ROOM['x0'] - DEEP, -1.0, 16.0, FENCE['z0'] - 19.0, FENCE['z1'] + 19.0],
        # What stands on the deck and throws a shadow there: the sun's picture of the room takes it in.
        porch=[ROOM['x0'] - DEEP - 3.6, ROOM['x0'] - DEEP, DECK['top'], 1.1, DOORS['z0'] - 0.6, DOORS['z1'] + 0.6],
        avoid=[[CHAIR.x, CHAIR.z, 0.6], [PLANT.x, PLANT.z, 0.85], *desk_, *stood, *along, *couch, *board],
    )


def main():
    given = sys.argv[sys.argv.index('--') + 1 :] if '--' in sys.argv else []

    def option(name, fallback):
        return given[given.index(name) + 1] if name in given else fallback

    with open(os.path.join(SITE, 'src', 'data', 'wrapped.json')) as file:
        poster_file = os.path.join(PUBLIC, json.load(file)['room']['poster'] + '.webp')
    made = build(poster_file)
    print('ROOM made', {name: len(o.data.polygons) for name, o in made.items()})
    if '--render' in given:
        light(float(option('--sun', '0.3')))
        camera(int(option('--width', '1600')), int(option('--height', '900')), float(option('--turn', '0')), [float(k) for k in option('--from', '').split(',')] if '--from' in given else None)
        render(os.path.abspath(option('--render', 'room.png')), int(option('--samples', '96')))
    if '--bake' in given:
        # `--out` sends the meshes, the light and the list somewhere else, to try a bake without touching the site.
        out = os.path.abspath(option('--out', SITE))
        pictures, data = os.path.join(out, 'public', 'wrapped', 'room'), os.path.join(out, 'src', 'data')
        os.makedirs(pictures, exist_ok=True)
        os.makedirs(data, exist_ok=True)
        size, samples = int(option('--size', '1024')), int(option('--samples', '256'))
        lit = unwrap(made)
        make(husk(), poster_file)
        layers = bake(lit, Lights(), samples, size)
        sheet_ = os.path.join(pictures, 'light.png')
        scales = write_light(layers, size, sheet_)
        subprocess.run([CWEBP, '-quiet', '-q', '90', '-m', '6', '-sharp_yuv', sheet_, '-o', sheet_[:-4] + '.webp'], check=True)
        # The same sheet at half the size, for a GPU that cannot hold the whole of it.
        subprocess.run([CWEBP, '-quiet', '-q', '90', '-m', '6', '-sharp_yuv', '-resize', str(size), str(size * 2), sheet_, '-o', sheet_[:-4] + '-half.webp'], check=True)
        os.remove(sheet_)
        raw = os.path.join(pictures, 'room.bin')
        for name, part in OUT.items():
            made[name].data.attributes.new('part', 'INT', 'FACE').data.foreach_set('value', [part] * len(made[name].data.polygons))
        groups, corners, triangles = export([lit] + [made[name] for name in UNLIT], raw)
        with open(raw, 'rb') as plain, open(raw + '.gz', 'wb') as file, gzip.GzipFile('', 'wb', 9, file, 0) as small:
            small.write(plain.read())
        os.remove(raw)
        paints = {
            name: {key: (list(value) if isinstance(value, tuple) else value) for key, value in spec.items()}
            for name, spec in PAINT.items()
            if any(group['paint'] == name for group in groups)
        }
        # A model's photograph that no paint wears any more has no business on the site.
        worn = {spec.get(key) for spec in paints.values() for key in ('picture', 'relief')}
        for file in os.listdir(os.path.join(PUBLIC, 'room')):
            if file.startswith('m-') and 'room/' + file not in worn:
                os.remove(os.path.join(PUBLIC, 'room', file))
        note = (
            'Written by scripts/room/room.py; do not edit by hand. public/wrapped/room/room.bin.gz holds the meshes, gzipped: two counts '
            '(corners, indices), then 28 bytes a corner (place, facing, where it falls on its paint, where it falls on the light), '
            'then the triangles, drawn in the groups listed here. public/wrapped/room/light.webp holds eight pictures of light, '
            'two across and four down (sky, lamps and display, moon, then the sun at five points of its day), each as '
            '(value / scale) ^ (1 / gamma). A paint\'s picture is a file in public/wrapped, or "poster" for the poster on the wall. '
            'A group\'s part says how it is drawn: 0 as it stands, 1 turning with the seat, and out of doors 2 as it stands, 3 the land, '
            '4 the walkers, 10 and up a plant, once for each of its copies. A paint\'s relief is a second picture: slopes in red and green, roughness in blue.'
        )
        with open(os.path.join(data, 'wrapped-room.json'), 'w') as file:
            json.dump(dict(_note=note, samples=samples, gamma=GAMMA, size=size, scales=scales, **places(), corners=corners, triangles=triangles, groups=groups, paints=paints), file, indent=1)
            file.write('\n')
        print('ROOM wrote', corners, 'corners', triangles, 'triangles', len(groups), 'groups', flush=True)
    if '--save' in given:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(option('--save', 'room.blend')))


main()
