# The room /wrapped/ ends on, as meshes. Run by Blender, never by the site:
#
#   Blender -b --python scripts/room/room.py -- --bake [--samples 256] [--out DIR]
#   Blender -b --python scripts/room/room.py -- --render out.png [--sun 0.3] [--samples 96] [--turn DEGREES_RIGHT] [--from X,Z]
#
# (Blender is /Applications/Blender.app/Contents/MacOS/Blender.) `--bake` writes what the page
# draws (src/lib/wrapped-room.ts):
#
#   public/wrapped/room/meshes.bin.gz every corner of every mesh, and the triangles between them
#                                   (packed by meshfile.py)
#   public/wrapped/room/light.webp  the light that reaches each surface, in eight pictures laid
#                                   out over the surfaces themselves (not over a view): from the
#                                   sky, from the lamps and the display, bounced from the moon,
#                                   and bounced from the sun at five points of its day
#   public/wrapped/room/*.webp      the photographs the paints wear
#   public/wrapped/room/phone/*.webp the same, no larger than 512 pixels, for a phone (phone.py)
#   public/wrapped/room/phone/meshes.bin.gz the meshes with the garden in fewer leaves, for a phone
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
sys.path.insert(0, HERE)  # Blender does not look beside the script it runs
from meshfile import pack  # noqa: E402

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
DEEP = 0.34  # deep architectural wall reveal for the arched windows
# Three tall arched divided-light windows along the west wall (x = -2.0).
# Each arch has a 1.38 m clear opening (radius 0.69 m), oak sill at y = 0.40 m,
# semicircular spring line at y = 2.48 m and crown at y = 3.17 m.
ARCHES = dict(centres=(1.50, 3.30, 5.10), radius=0.69, sill=0.40, spring=2.48, segs=64)
# The paper stars hung in the arches for December, and how far each reaches from its middle.
STAR_LIGHTS = [(ROOM['x0'] + 0.07, y, z) for y, z in zip((2.45, 2.36, 2.45), ARCHES['centres'])]
STAR_SIZES = (0.15, 0.19, 0.15)
DOORS = dict(
    z0=ARCHES['centres'][0] - ARCHES['radius'],
    z1=ARCHES['centres'][-1] + ARCHES['radius'],
    low=ARCHES['sill'],
    top=ARCHES['spring'] + ARCHES['radius'],
)
# Narrow grounded stone ledge right outside the wall so mature garden beds start just past the sills.
LEDGE = dict(deep=1.15, z0=-1.5, z1=9.5, top=-0.06)
# The desk and what stands on it are measured as if the desk stood against the poster's wall,
# its sitter looking at that wall. ON_DESK then sets them in the room: facing the middle arch.
DESK = Vector((0.45, 0.74, 0.40))
HINGE = Vector((0.45, 0.864, 0.22))  # the middle of the display's lower edge
LEAN = 0.10
GLASS = dict(half=0.299, low=0.012, high=0.348)  # the display's glass, measured from the hinge in its own plane
LAMP = Vector((-0.26, 0.749, 0.24))
SHADE = Vector((-0.14, 1.15, 0.34))  # updated automatically from desk_lamp_arm_01_light bounds
MUG = Vector((1.06, 0.754, 0.63))
BOOKS = Vector((0.94, 0.754, 0.19))
ON_DESK = moved((-0.48, 0, 3.18)) @ turned(-math.pi / 2) @ moved((-DESK.x, 0, -DESK.z))
OFF_DESK = ON_DESK.inverted()
CHAIR = Vector((0.46, 0.0, 2.94))
POSTER = dict(x=-0.76, y=1.56, half_w=0.28125, half_h=0.5)
RUG_TOP = 0.010
RUG = dict(x=-0.12, z=3.10, half_w=1.18, half_d=1.52)
PLANT = Vector((-1.32, 0.0, 0.78))
PLANT_LAMP = Vector((-1.54, 0.0, 0.34))
# Floor-to-ceiling L-corner built-in oak bookcase: cupboards to `counter`, 6 open shelf rows up to the 3.60 m ceiling.
CASE = dict(x0=0.05, x1=4.68, bays=5, deep=0.32, base=0.44, counter=0.76, high=3.60, fascia=0.07, rows=(0.76, 1.22, 1.68, 2.14, 2.60, 3.06), corner_z1=1.20)
DOOR = dict(z0=5.8, z1=6.7, high=2.14)  # the way out, in the wall behind the bookcase's end
SOFA = dict(x=4.95, z=3.25, long=2.2, deep=0.92)
# Where people sit: a low table before the sofa, a rug under both, a brass arc lamp over it.
SEAT = dict(table=(3.28, 3.25), rug=(3.55, 3.25, 1.25, 1.80), lamp=(4.58, 4.95), reach=(3.95, 1.66, 4.45))
SLATS = dict(z0=1.26, z1=5.3, high=2.76)  # oak battens on the wall behind the sofa, clear of the corner bookcase
SIDE_LAMP = Vector((0.75, 0.68, 7.72))  # on the sideboard
CORNER_LAMP = Vector((-0.55, 0.0, 7.45))  # on the floor, between the palm and the sideboard
SCONCES = ((Vector((3.6, 1.72, 8.0)), Vector((0, 0, -1))), (Vector((5.0, 1.72, 7.25)), Vector((-1, 0, 0))))
# Exposed oak ceiling beams aligned with the arched window pilasters and walls.
BEAMS = (0.58, 2.40, 4.20, 6.02, 7.45)
EYE = Vector((3.35, 1.38, 6.05))
TURN = math.radians(50)
# Ground-level mature garden right outside the arched windows: sits just 8 cm below interior floor
# level with gentle natural contours (never dropping into a canyon), densely planted with shrubs,
# ferns and mature trees from 1.5 m to 20 m out so rich foliage veils the view.
LAND = dict(
    middle=(ROOM['x0'] - DEEP, 3.3),
    edge=-18.0,
    foot=-0.08,
    fall=(0.08, 12.0, 80.0),
    waves=((0.14, 0.09, 0.7, 0.14, 6.0, 26.0), (-0.06, 0.10, 2.1, 0.35, 18.0, 55.0), (0.025, -0.03, 4.0, 1.2, 45.0, 140.0), (0.012, 0.015, 1.3, 3.5, 110.0, 280.0)),
    knoll=(-26.0, -14.0, 1.4, 11.0),
    ridge=(5.5, 120.0, 360.0),
    reach=320.0,
    lawn=(-22.0, ROOM['x0'] - DEEP, -12.0, 18.0),
    deck=(ROOM['x0'] - DEEP - LEDGE['deep'], LEDGE['z0'], LEDGE['z1']),
)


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
    'wall': dict(colour=(0.97, 0.97, 0.96), rough=0.86, picture='room/wall.webp', relief='room/wall-n.webp', wrap='repeat', tint=(1.0, 1.0, 1.02)),
    'white': dict(colour=(0.95, 0.95, 0.94), rough=0.58),
    'mat': dict(colour=(0.95, 0.94, 0.91), rough=0.88),
    'ceiling': dict(colour=(0.98, 0.98, 0.97), rough=0.88),
    'floor': dict(colour=(0.72, 0.62, 0.48), rough=0.35, picture='room/floor.webp', relief='room/floor-n.webp', wrap='repeat', gloss=0.82, tint=(1.36, 1.30, 1.20)),
    'oak': dict(colour=(0.68, 0.55, 0.39), rough=0.38, picture='room/oak.webp', relief='room/oak-n.webp', wrap='repeat', tint=(1.12, 1.06, 0.96)),
    'walnut': dict(colour=(0.38, 0.26, 0.17), rough=0.35, picture='room/walnut.webp', relief='room/walnut-n.webp', wrap='repeat', tint=(0.90, 0.76, 0.62)),
    'marble': dict(colour=(0.94, 0.93, 0.91), rough=0.28, picture='room/marble.webp', relief='room/marble-n.webp', wrap='repeat'),
    'leather': dict(colour=(0.56, 0.32, 0.16), rough=0.34, picture='room/leather.webp', relief='room/leather-n.webp', wrap='repeat'),
    'pad': dict(colour=(0.08, 0.06, 0.05), rough=0.45, picture='room/leather.webp', relief='room/leather-n.webp', wrap='repeat', tint=(0.14, 0.12, 0.10)),
    'iron': dict(colour=(0.035, 0.035, 0.038), rough=0.42, metal=0.85),
    'persian': dict(colour=(0.74, 0.42, 0.34), rough=0.96, picture='room/persian.webp', relief='room/rug-n.webp'),
    'rug': dict(colour=(0.64, 0.54, 0.42), rough=1.0, picture='room/jute.webp', relief='room/jute-n.webp', wrap='repeat'),
    'wool': dict(colour=(0.62, 0.57, 0.48), rough=1.0, picture='room/rug.webp', relief='room/rug-n.webp', wrap='repeat'),
    'steel': dict(colour=(0.035, 0.035, 0.035), rough=0.42, metal=0.6),
    'frame': dict(colour=(0.04, 0.04, 0.042), rough=0.45),
    'alu': dict(colour=(0.72, 0.73, 0.75), rough=0.26, metal=1.0),
    'black': dict(colour=(0.032, 0.032, 0.035), rough=0.42),
    'keycap': dict(colour=(0.11, 0.115, 0.125), rough=0.52),
    'keycap_mod': dict(colour=(0.22, 0.23, 0.25), rough=0.52),
    'keycap_accent': dict(colour=(0.74, 0.27, 0.16), rough=0.48),
    'mouse_body': dict(colour=(0.13, 0.135, 0.145), rough=0.36),
    'trackpad_glass': dict(colour=(0.86, 0.87, 0.88), rough=0.20),
    'screen': dict(colour=(0.02, 0.02, 0.02), rough=0.1, glow=(0.93, 0.94, 0.92), power=1.2),
    'plastic': dict(colour=(0.035, 0.035, 0.035), rough=0.45),
    'chrome': dict(colour=(0.82, 0.83, 0.84), rough=0.14, metal=1.0),
    'poster': dict(colour=(0.82, 0.82, 0.82), rough=0.58, picture='poster'),
    'linen': dict(colour=(0.68, 0.64, 0.57), rough=0.9),
    'sofa': dict(colour=(0.82, 0.75, 0.66), rough=1.0, picture='room/boucle.webp', relief='room/boucle-n.webp', wrap='repeat'),
    'throw': dict(colour=(0.75, 0.45, 0.05), rough=1.0, picture='room/waffle.webp', relief='room/waffle-n.webp', wrap='repeat'),
    'felt': dict(colour=(0.035, 0.032, 0.03), rough=1.0),
    'brass': dict(colour=(0.80, 0.60, 0.28), rough=0.26, metal=1.0),
    'bronze': dict(colour=(0.52, 0.38, 0.22), rough=0.28, metal=0.84),
    'chair_fabric': dict(colour=(0.86, 0.81, 0.74), rough=0.92, picture='room/boucle.webp', relief='room/boucle-n.webp', wrap='repeat', tint=(1.0, 0.96, 0.90)),
    'mustard': dict(colour=(0.55, 0.36, 0.07), rough=0.8),
    'blue': dict(colour=(0.06, 0.12, 0.42), rough=0.8),
    'pages': dict(colour=(0.80, 0.77, 0.69), rough=0.9),
    'stoneware': dict(colour=(0.84, 0.81, 0.76), rough=0.34),
    'ceram_mug': dict(colour=(0.88, 0.85, 0.80), rough=0.32),
    'clay_foot': dict(colour=(0.66, 0.50, 0.38), rough=0.86),
    'terracotta_lamp': dict(colour=(0.74, 0.27, 0.15), rough=0.34),
    'coffee': dict(colour=(0.92, 0.90, 0.88), rough=0.06, picture='room/coffee-crema.webp'),
    'bulb': dict(colour=(1.0, 0.92, 0.82), rough=0.4, glow=(1.0, 0.64, 0.32), power=32.0, shown=6.5),
    # What else glows, and how bright the page shows it: a linen shade lit from inside, a globe of white glass, a strip of light.
    'shade': dict(colour=(0.82, 0.76, 0.64), rough=0.9, glow=(1.0, 0.74, 0.46), power=2.4, shown=1.5),
    'washi': dict(colour=(0.98, 0.95, 0.88), rough=0.92, glow=(1.0, 0.82, 0.56), power=5.2, shown=2.1),
    'globe': dict(colour=(0.94, 0.92, 0.88), rough=0.28, glow=(1.0, 0.82, 0.60), power=9.5, shown=2.8),
    'shelf': dict(colour=(1.0, 0.92, 0.82), rough=0.5, glow=(1.0, 0.74, 0.46), power=4.5, shown=3.2),
    'cove': dict(colour=(1.0, 0.94, 0.84), rough=0.5, glow=(1.0, 0.78, 0.52), power=5.5, shown=2.6),
    'led': dict(colour=(1.0, 0.9, 0.8), rough=0.5, glow=(1.0, 0.70, 0.42), power=10.0, shown=4.0),
    'spines': dict(colour=(0.88, 0.88, 0.88), rough=0.68, picture='room/spines.webp'),
    'book_covers': dict(colour=(0.90, 0.90, 0.90), rough=0.56, picture='room/book-covers.webp'),
    'stone': dict(colour=(0.36, 0.34, 0.31), rough=0.85),
    'grass': dict(colour=(0.11, 0.18, 0.04), rough=1.0),
    'star_paper': dict(colour=(0.93, 0.88, 0.76), rough=0.92, glow=(1.0, 0.80, 0.54), power=3.0, shown=1.6),
    'fairy': dict(colour=(1.0, 0.9, 0.75), rough=0.4, glow=(1.0, 0.68, 0.36), power=14.0, shown=4.5),
    'fir': dict(colour=(0.030, 0.082, 0.045), rough=0.55, thin=0.22),
    'fir_silver': dict(colour=(0.085, 0.135, 0.112), rough=0.64, thin=0.18),
    'fir_light': dict(colour=(0.055, 0.115, 0.050), rough=0.55, thin=0.25),
    'fir_core': dict(colour=(0.010, 0.028, 0.018), rough=0.9),
    'twig': dict(colour=(0.092, 0.057, 0.030), rough=0.88),
    'cone': dict(colour=(0.20, 0.105, 0.048), rough=0.82),
    'garnet_velvet': dict(colour=(0.21, 0.010, 0.024), rough=0.9),
    'linen_cord': dict(colour=(0.62, 0.55, 0.44), rough=0.89),
    'toy_red': dict(colour=(0.58, 0.14, 0.09), rough=0.46),
    'toy_sage': dict(colour=(0.24, 0.36, 0.26), rough=0.56),
    'toy_ochre': dict(colour=(0.66, 0.45, 0.12), rough=0.54),
    'toy_slate': dict(colour=(0.18, 0.27, 0.38), rough=0.54),
    'toy_birch': dict(colour=(0.80, 0.72, 0.58), rough=0.50),
    'family_photo': dict(colour=(0.88, 0.88, 0.88), rough=0.18, picture='room/family-photo.webp'),
    'kids_drawing': dict(colour=(0.94, 0.93, 0.90), rough=0.92, picture='room/kids-drawing.webp'),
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
        if abs(n.y) > 0.5:
            return (p.x / 2.4, p.z / 2.4)
        if abs(n.z) > 0.5:
            return (p.x / 2.4, p.y / 2.4)
        return (p.z / 2.4, p.y / 2.4)
    if paint == 'floor':
        return ((p.x + 2.0) / 1.7, p.z / 1.7)
    if paint == 'oak':
        # oak.webp fibres run vertically along V, so put the plank's lengthwise axis on V.
        if abs(n.x) > 0.6:
            return (p.z / 1.15, p.y / 1.15)
        if abs(n.y) > 0.6:
            return (p.z / 1.15, (p.x + 0.3) / 1.15)
        return (p.y / 1.15, (p.x + 0.3) / 1.15)
    if paint == 'walnut':
        # walnut.webp fibres run horizontally along U.
        if abs(n.x) > 0.6:
            return (p.y / 1.2, p.z / 1.2)
        if abs(n.y) > 0.6:
            return ((p.x + 0.3) / 1.2, p.z / 1.2)
        return ((p.x + 0.3) / 1.2, p.y / 1.2)
    if paint == 'marble':
        if abs(n.y) > 0.6:
            return (p.x / 1.35, p.z / 1.35)
        if abs(n.x) > 0.6:
            return (p.z / 1.35, p.y / 1.35)
        return (p.x / 1.35, p.y / 1.35)
    if paint == 'rug':
        return (p.x / 0.6, p.z / 0.6)
    if paint == 'wool':
        return (p.x / 0.9, p.z / 0.9)
    if paint in ('sofa', 'throw', 'leather', 'pad', 'chair_fabric'):
        # Cloth and leather, laid on whichever way a face looks.
        k = 0.6 if paint == 'sofa' else 0.50 if paint == 'chair_fabric' else 0.45 if paint in ('leather', 'pad') else 0.3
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


def lathe(profile, around=64, sweep=2 * math.pi):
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


def lathe_uvs(profile, around, box=(0.0, 0.0, 1.0, 1.0)):
    """Seamless per-face UVs matching `lathe(profile, around)` mapped into `box=(u0, v0, u1, v1)`."""
    x0, y0, x1, y1 = box
    n = len(profile)
    arc_s = [0.0]
    for k in range(n - 1):
        arc_s.append(arc_s[-1] + math.hypot(profile[k + 1][0] - profile[k][0], profile[k + 1][1] - profile[k][1]))
    total = max(arc_s[-1], 1e-9)
    vs = [y0 + (y1 - y0) * (s / total) for s in arc_s]
    out = []
    for i in range(around):
        u0 = x0 + (x1 - x0) * (i / around)
        u1 = x0 + (x1 - x0) * ((i + 1) / around)
        for k in range(n - 1):
            if profile[k][0] < 1e-9 and profile[k + 1][0] < 1e-9:
                continue
            if profile[k][0] < 1e-9:
                out.append(((u0, vs[k]), (u0, vs[k + 1]), (u1, vs[k + 1])))
            elif profile[k + 1][0] < 1e-9:
                out.append(((u0, vs[k]), (u0, vs[k + 1]), (u1, vs[k])))
            else:
                out.append(((u0, vs[k]), (u0, vs[k + 1]), (u1, vs[k + 1]), (u1, vs[k])))
    return out


def arc(radius, start, end, steps, at=(0.0, 0.0)):
    """Points of a circle in the (radius, height) plane, for lathe profiles."""
    return [
        (at[0] + radius * math.cos(start + (end - start) * i / steps), at[1] + radius * math.sin(start + (end - start) * i / steps))
        for i in range(steps + 1)
    ]


def post(low, high, r, edge=0.0, around=48):
    """An upright cylinder, its rims eased by `edge`."""
    if edge > 0:
        profile = [(0, low), (r - edge, low), (r, low + edge), (r, high - edge), (r - edge, high), (0, high)]
    else:
        profile = [(0, low), (r, low), (r, high), (0, high)]
    points, faces, _ = lathe(profile, around)
    return points, faces, 'angle'


def ball(r, around=56, up=28):
    return lathe(arc(r, -math.pi / 2, math.pi / 2, up), around)


def cushion(half, square=0.45, around=64, up=32):
    """Something stuffed: a ball pressed toward a box, so its faces stay a little full and its edges round."""
    points, faces, _ = ball(1.0, around, up)

    def press(k):
        return math.copysign(abs(k) ** square, k)

    return [Vector((half[0] * press(p[0]), half[1] * press(p[1]), half[2] * press(p[2]))) for p in points], faces, True


def capsule(a, b, r, around=28):
    """A rod with round ends from a to b."""
    a, b = Vector(a), Vector(b)
    length = (b - a).length
    profile = arc(r, -math.pi / 2, 0, 8, (0, 0)) + arc(r, 0, math.pi / 2, 8, (0, length))
    points, faces, _ = lathe(profile, around)
    turn = Vector((0, 1, 0)).rotation_difference(b - a).to_matrix().to_4x4()
    return [a + turn @ p for p in points], faces, True


def tube(path, radii, around=24):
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


def tube_uvs(n_path, around, box=(0.0, 0.0, 1.0, 1.0)):
    """Seamless per-face UVs matching `tube(path, radii, around)` mapped into `box`."""
    x0, y0, x1, y1 = box
    out = []
    for i in range(n_path - 1):
        v0 = y0 + (y1 - y0) * (i / max(n_path - 1, 1))
        v1 = y0 + (y1 - y0) * ((i + 1) / max(n_path - 1, 1))
        for k in range(around):
            u0 = x0 + (x1 - x0) * (k / around)
            u1 = x0 + (x1 - x0) * ((k + 1) / around)
            out.append(((u0, v0), (u1, v0), (u1, v1), (u0, v1)))
    for end_idx in range(2):
        vc = y0 if end_idx == 0 else y1
        for k in range(around):
            u0 = x0 + (x1 - x0) * (k / around)
            u1 = x0 + (x1 - x0) * ((k + 1) / around)
            out.append((((u0 + u1) * 0.5, vc), (u0, vc), (u1, vc)))
    return out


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

    def add(self, shape, paint, place=None, flip=False, solid=True, uv=None, lay=None, face_uv=None, face_lm=None):
        """
        Adds a shape. A solid one is closed, and is wound so its faces look outward. `uv` says
        where it falls on its photograph: one place for all of it, or one for each of its points;
        without it `laid` decides from where each point is, seen through `lay` if that is given.
        `face_uv` and `face_lm` supply per-face corner UVs for seamless closed curved surfaces.
        """
        points, faces, smooth = shape
        solid = solid and smooth is not None
        if solid:
            inside = sum(Vector(points[f[0]]).dot(Vector(points[f[i]]).cross(Vector(points[f[i + 1]]))) for f in faces for i in range(1, len(f) - 1))
            flip = inside < 0
        base = len(self.points)
        self.points += [place @ p if place else Vector(p) for p in points]
        for fi, face in enumerate(faces):
            fuv = tuple(reversed(face_uv[fi])) if (face_uv is not None and flip) else (face_uv[fi] if face_uv is not None else None)
            flm = tuple(reversed(face_lm[fi])) if (face_lm is not None and flip) else (face_lm[fi] if face_lm is not None else None)
            face = tuple(base + i for i in (reversed(face) if flip else face))
            self.faces.append((face, paint, smooth, uv, lay, base, fuv, flm))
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
    has_lm = any(entry[7] is not None for entry in thing.faces)
    lm_layer = mesh.uv_layers.new(name='light') if has_lm else None
    angled = False
    for poly, (face, paint, smooth, uv, lay, base, fuv, flm) in zip(mesh.polygons, thing.faces):
        poly.material_index = names.index(paint)
        poly.use_smooth = bool(smooth)
        angled = angled or smooth == 'angle'
        n = Vector((poly.normal.x, poly.normal.z, -poly.normal.y))
        if lay:
            n = lay.to_3x3() @ n
        for k, (loop, index) in enumerate(zip(poly.loop_indices, face)):
            if fuv is not None:
                layer.data[loop].uv = fuv[k]
            elif isinstance(uv, tuple):
                layer.data[loop].uv = uv
            elif uv:
                layer.data[loop].uv = uv[index - base]
            else:
                layer.data[loop].uv = laid(paint, lay @ thing.points[index] if lay else thing.points[index], n)
            if lm_layer is not None and flm is not None:
                lm_layer.data[loop].uv = flm[k]
    if angled:
        mesh.set_sharp_from_angle(angle=math.radians(35))
    mesh.update()
    made = bpy.data.objects.new(thing.name, mesh)
    bpy.context.scene.collection.objects.link(made)
    return made


# ---- the room ----------------------------------------------------------------------------------------


def rect_arch(t, x_in, x_out, cz, r, sill, spring, high, za, zb, segs=32):
    """One wall bay from za to zb with a semicircular arched opening centred at cz."""
    z_l, z_r = cz - r, cz + r
    # Interior and exterior wall faces below sill, and left/right piers up to spring.
    for x, facing in ((x_in, (1, 0, 0)), (x_out, (-1, 0, 0))):
        t.add(quad((x, 0, za), (x, 0, zb), (x, sill, zb), (x, sill, za), facing), 'wall')
        if z_l > za + 1e-4:
            t.add(quad((x, sill, za), (x, sill, z_l), (x, high, z_l), (x, high, za), facing), 'wall')
        if zb > z_r + 1e-4:
            t.add(quad((x, sill, z_r), (x, sill, zb), (x, high, zb), (x, high, z_r), facing), 'wall')
        # Spandrel above the semicircular arch head as one connected mesh (single clean lightmap island).
        sp_pts, sp_faces = [], []
        for i in range(segs + 1):
            a = math.pi * i / segs
            z = cz - r * math.cos(a)
            sp_pts.append(Vector((x, spring + r * math.sin(a), z)))
            sp_pts.append(Vector((x, high, z)))
        for i in range(segs):
            k = 2 * i
            sp_faces.append((k, k + 1, k + 3, k + 2) if facing[0] > 0 else (k, k + 2, k + 3, k + 1))
        t.add((sp_pts, sp_faces, None), 'wall', solid=False)
    # Deep plaster reveals: vertical jambs + curved arch intrados soffit (normals pointing into opening).
    t.add(quad((x_in, sill, z_l), (x_out, sill, z_l), (x_out, spring, z_l), (x_in, spring, z_l), (0, 0, 1)), 'wall')
    t.add(quad((x_in, sill, z_r), (x_out, sill, z_r), (x_out, spring, z_r), (x_in, spring, z_r), (0, 0, -1)), 'wall')
    pts, faces = [], []
    for i in range(segs + 1):
        a = math.pi * i / segs
        y, z = spring + r * math.sin(a), cz - r * math.cos(a)
        pts.append(Vector((x_in, y, z)))
        pts.append(Vector((x_out, y, z)))
    for i in range(segs):
        k = 2 * i
        faces.append((k, k + 2, k + 3, k + 1))
    t.add((pts, faces, True), 'wall', solid=False)
    # Deep projecting chamfered oak window sill + recessed apron trim underneath.
    sill_d = (x_in - x_out) + 0.055
    sill_cx = (x_in + x_out) / 2 + 0.022
    t.add(rbox((sill_d / 2, 0.022, r + 0.065), 0.005, 3), 'oak', moved((sill_cx, sill - 0.012, cz)))
    t.add(rbox((0.016, 0.032, r + 0.03), 0.004, 2), 'oak', moved((x_in + 0.014, sill - 0.058, cz)))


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
    # The west wall: three tall arched openings with deep plaster reveals and oak sills.
    out = x0 - DEEP
    cs, rad, sill, spring, segs = ARCHES['centres'], ARCHES['radius'], ARCHES['sill'], ARCHES['spring'], ARCHES['segs']
    splits = [z0] + [(cs[i] + cs[i + 1]) / 2 for i in range(len(cs) - 1)] + [z1]
    for i, cz in enumerate(cs):
        rect_arch(t, x0, out, cz, rad, sill, spring, high, splits[i], splits[i + 1], segs)
    # Architectural skirting (10.5 cm tall, chamfered oak trim matching the sills and beams).
    a, b = DOOR['z0'] - 0.075, DOOR['z1'] + 0.075
    sk_h, sk_t = 0.052, 0.008
    for thing, centre, half in (
        (t, ((x0 + CASE['x0']) / 2, sk_h, sk_t), ((CASE['x0'] - x0) / 2, sk_h, sk_t)),
        (t, (x0 + sk_t, sk_h, (z0 + z1) / 2), (sk_t, sk_h, (z1 - z0) / 2)),
        (back, ((x0 + x1) / 2, sk_h, z1 - sk_t), ((x1 - x0) / 2, sk_h, sk_t)),
        (back, (x1 - sk_t, sk_h, (CASE['base'] + SLATS['z0']) / 2), (sk_t, sk_h, (SLATS['z0'] - CASE['base']) / 2)),
        (back, (x1 - sk_t, sk_h, (SLATS['z1'] + a) / 2), (sk_t, sk_h, (a - SLATS['z1']) / 2)),
        (back, (x1 - sk_t, sk_h, (b + z1) / 2), (sk_t, sk_h, (z1 - b) / 2)),
    ):
        thing.add(rbox(half, 0.003, 2), 'oak', moved(centre))
    # The way out: oak casing, flush oak door and a brass/iron lever.
    mid, tall = (DOOR['z0'] + DOOR['z1']) / 2, DOOR['high']
    for centre, half in (
        ((x1 - 0.014, tall / 2, DOOR['z0'] - 0.04), (0.014, tall / 2, 0.04)),
        ((x1 - 0.014, tall / 2, DOOR['z1'] + 0.04), (0.014, tall / 2, 0.04)),
        ((x1 - 0.014, tall + 0.04, mid), (0.014, 0.04, (DOOR['z1'] - DOOR['z0']) / 2 + 0.08)),
    ):
        back.add(rbox(half, 0.003, 2), 'oak', moved(centre))
    back.add(rbox((0.008, tall / 2 - 0.004, (DOOR['z1'] - DOOR['z0']) / 2 - 0.004), 0.002, 1), 'walnut', moved((x1 - 0.008, tall / 2, mid)))
    back.add(capsule((x1 - 0.052, 1.02, DOOR['z0'] + 0.07), (x1 - 0.052, 1.02, DOOR['z0'] + 0.19), 0.008), 'brass')
    back.add(post(0.0, 0.052, 0.022, 0.003), 'brass', moved((x1, 1.02, DOOR['z0'] + 0.07)) @ Matrix.Rotation(math.pi / 2, 4, 'Z'))
    return t, back


def husk():
    """
    Solid outer shell around the room for baking: prevents stray sky light from bleeding under the
    floor or through wall joints while leaving the three arched window openings clear.
    """
    t = Thing('husk')
    x0, x1, z0, z1, high = ROOM['x0'], ROOM['x1'], ROOM['z0'], ROOM['z1'], ROOM['high']
    out, w, e = x0 - DEEP, 0.35, 0.003
    cs, rad, sill, spring = ARCHES['centres'], ARCHES['radius'], ARCHES['sill'], ARCHES['spring']
    crown = spring + rad
    boxes = [
        ((out, -w - e, z0 - w), (x1 + w, -e, z1 + w)),
        ((out, high + e, z0 - w), (x1 + w, high + w + e, z1 + w)),
        ((out, -w, z0 - w - e), (x1 + w, high + w, z0 - e)),
        ((out, -w, z1 + e), (x1 + w, high + w, z1 + w + e)),
        ((x1 + e, -w, z0 - w), (x1 + w + e, high + w, z1 + w)),
        # Solid wall under sills, above crowns, and piers between arches.
        ((out + e, 0, z0), (x0 - e, sill - e, z1)),
        ((out + e, crown + e, z0), (x0 - e, high, z1)),
        ((out + e, 0, z0), (x0 - e, high, cs[0] - rad - e)),
        ((out + e, 0, cs[-1] + rad + e), (x0 - e, high, z1)),
    ]
    for i in range(len(cs) - 1):
        boxes.append(((out + e, 0, cs[i] + rad + e), (x0 - e, high, cs[i + 1] - rad - e)))
    for a, b in boxes:
        t.add(rbox(tuple((q - p) / 2 for p, q in zip(a, b))), 'white', moved(tuple((p + q) / 2 for p, q in zip(a, b))))
    return t


def arch_ring(t, x, cy, cz, r_in, r_out, half_d, paint, segs=32):
    """A semicircular wooden arch moulding lying in the y-z plane at x."""
    pts, faces = [], []
    for i in range(segs + 1):
        a = math.pi * i / segs
        ca, sa = math.cos(a), math.sin(a)
        for rx in (r_in, r_out):
            for dx in (-half_d, half_d):
                pts.append(Vector((x + dx, cy + rx * sa, cz - rx * ca)))
    # Ring layout per step: 0:(in,-d), 1:(in,+d), 2:(out,-d), 3:(out,+d)
    for i in range(segs):
        k, n = 4 * i, 4 * (i + 1)
        faces += [
            (k + 0, k + 1, n + 1, n + 0),  # inner curve
            (k + 2, n + 2, n + 3, k + 3),  # outer curve
            (k + 1, k + 3, n + 3, n + 1),  # room-facing side (+x)
            (k + 0, n + 0, n + 2, k + 2),  # outside-facing side (-x)
        ]
    # End caps at spring line.
    faces.append((0, 2, 3, 1))
    e = 4 * segs
    faces.append((e + 0, e + 1, e + 3, e + 2))
    t.add((pts, faces, 'angle'), paint)


def doors():
    """Three tall arched divided-light oak windows with radial fanlight sunburst mullions."""
    t = Thing('doors')
    x_win = ROOM['x0'] - DEEP * 0.52
    rad, sill, spring, segs = ARCHES['radius'], ARCHES['sill'], ARCHES['spring'], ARCHES['segs']
    frame_w, frame_d = 0.044, 0.036
    muntin_w, muntin_d = 0.013, 0.020
    inner_r = rad - frame_w
    h_sash = spring - sill
    for cz in ARCHES['centres']:
        # Outer arched oak frame + vertical jamb stiles + bottom sill rail.
        arch_ring(t, x_win, spring, cz, inner_r, rad + 0.004, frame_d, 'oak', segs)
        for side in (-1, 1):
            t.add(rbox((frame_d, h_sash / 2, frame_w / 2), 0.004, 2), 'oak', moved((x_win, sill + h_sash / 2, cz + side * (rad - frame_w / 2))))
        t.add(rbox((frame_d, frame_w / 2, rad), 0.004, 2), 'oak', moved((x_win, sill + frame_w / 2, cz)))
        # Horizontal transom bar at the spring line and double-hung meeting rail at mid-height.
        t.add(rbox((frame_d * 0.92, 0.026, inner_r + 0.005), 0.004, 2), 'oak', moved((x_win, spring, cz)))
        mid_y = sill + h_sash * 0.48
        t.add(rbox((frame_d * 0.85, 0.022, inner_r + 0.005), 0.004, 2), 'oak', moved((x_win, mid_y, cz)))
        # Divided-light muntins below the spring line (3 columns x 4 rows of crisp panes).
        for k in (-1, 1):
            mz = cz + k * (inner_r / 3)
            t.add(rbox((muntin_d, h_sash / 2 - 0.02, muntin_w), 0.003, 2), 'oak', moved((x_win, sill + h_sash / 2, mz)))
        for my in (sill + h_sash * 0.24, sill + h_sash * 0.74):
            t.add(rbox((muntin_d, muntin_w, inner_r), 0.003, 2), 'oak', moved((x_win, my, cz)))
        # Radial fanlight sunburst in the semicircular arch head (concentric inner arch + 5 spokes).
        hub_r = inner_r * 0.44
        arch_ring(t, x_win, spring, cz, hub_r - muntin_w, hub_r + muntin_w, muntin_d, 'oak', 24)
        for deg in (30, 60, 90, 120, 150):
            ang = math.radians(deg)
            p0 = Vector((x_win, spring + hub_r * math.sin(ang), cz - hub_r * math.cos(ang)))
            p1 = Vector((x_win, spring + (inner_r + 0.006) * math.sin(ang), cz - (inner_r + 0.006) * math.cos(ang)))
            mid = (p0 + p1) / 2
            length = (p1 - p0).length
            rot = Matrix.Rotation(ang - math.pi / 2, 4, 'X')
            t.add(rbox((muntin_d, length / 2, muntin_w), 0.003, 2), 'oak', moved(mid) @ rot)
        # Central keystone spoke inside the inner fanlight hub.
        t.add(rbox((muntin_d, hub_r / 2, muntin_w), 0.003, 2), 'oak', moved((x_win, spring + hub_r / 2, cz)))
    return t


def ledge():
    """Narrow grounded architectural stone border right outside the arched windows."""
    t = Thing('ledge')
    near, far, top = ROOM['x0'] - DEEP, ROOM['x0'] - DEEP - LEDGE['deep'], LEDGE['top']
    z0, z1 = LEDGE['z0'], LEDGE['z1']
    t.add(rbox(((near - far) / 2, 0.06, (z1 - z0) / 2), 0.008, 2), 'stone', moved(((near + far) / 2, top - 0.06, (z0 + z1) / 2)))
    return t


def land():
    """The ground: garden bed and lush terrain spreading from right outside the stone ledge."""
    t = Thing('land')
    cx, cz = LAND['middle']

    def shape(u, v):
        r, a = 0.5 * (LAND['reach'] / 0.5) ** v, math.pi * (u - 0.5)
        x, z = cx - r * math.cos(a), cz + r * math.sin(a)
        return (x, ground(x, z), z)

    points, faces, _ = sheet(120, 72, shape)
    t.add((points, faces, True), 'grass', flip=True, solid=False)
    return t


def tapered_leg(a, b, r0, r1, around=48, u_shift=0.0):
    """A turned tapered oak leg from a (top) to b (floor) with vertical wood grain along its axis and a brass foot ferrule."""
    a, b = Vector(a), Vector(b)
    axis = b - a
    length = axis.length
    ferrule = 0.045
    r_mid = r0 + (r1 - r0) * (1 - ferrule / length)
    p_wood = [(0, 0), (r0, 0), (r_mid, length - ferrule), (0, length - ferrule)]
    p_brass = [(0, length - ferrule), (r_mid + 0.0006, length - ferrule), (r1, length - 0.004), (r1 - 0.003, length), (0, length)]
    turn = Vector((0, 1, 0)).rotation_difference(axis).to_matrix().to_4x4()
    w_pts, w_faces, _ = lathe(p_wood, around)
    b_pts, b_faces, _ = lathe(p_brass, around)
    # Explicit vertical-grain UVs along V (matching oak.webp vertical fibres), unique per leg.
    w_fuv = lathe_uvs(p_wood, around, (u_shift, 0.0, u_shift + 0.28, length / 1.1))
    return ([a + turn @ p for p in w_pts], w_faces, 'angle'), w_fuv, ([a + turn @ p for p in b_pts], b_faces, 'angle')


def desk():
    """
    Modern Scandinavian natural-oak architectural writing desk: crisp beveled light-oak top with
    lengthwise timber grain, minimalist flush apron with recessed shadow-gap finger pulls (no
    cheap handles) and independently offset horizontal drawer grain, four sculpted solid-oak
    tapered legs with vertical grain and brass ferrules on top of the Persian rug, and an
    espresso leather desk mat.
    """
    t = Thing('desk')
    cx, cz, top_y = DESK.x, DESK.z, 0.74
    hw, hd = 0.87, 0.39
    # Crisp 2.8 cm thick chamfered natural-oak tabletop: grain runs lengthwise along x (desk span).
    t.add(rbox((hw, 0.014, hd), 0.004, 3), 'oak', ON_DESK @ moved((cx, top_y - 0.005, cz)), lay=OFF_DESK)
    # Clean flush 8.2 cm recessed carcass box beneath the tabletop.
    ap_h = 0.082
    ap_y = top_y - 0.019 - ap_h / 2
    t.add(rbox((hw - 0.036, ap_h / 2, hd - 0.036), 0.003, 2), 'oak', ON_DESK @ moved((cx, ap_y, cz)), lay=moved((0.42, 0.17, 0.31)) @ OFF_DESK)
    # Two flush architectural oak drawer fronts with recessed shadow-gap finger pulls along the top edge
    # (zero protruding handles) and independent horizontal grain offsets so panels never repeat the tabletop.
    dw = (hw - 0.058) * 0.96
    pull_h = 0.014
    for idx, side in enumerate((-1, 1)):
        dx = cx + side * (dw / 2 + 0.005)
        # Dark recessed finger-pull shadow trough along the upper reveal of each drawer.
        t.add(rbox((dw / 2 - 0.004, pull_h / 2, 0.006), 0.001, 1), 'black', ON_DESK @ moved((dx, ap_y + ap_h / 2 - pull_h / 2 - 0.002, cz + hd - 0.036)), lay=OFF_DESK)
        # Flush mitered oak drawer front below the recessed finger reveal, chamfered cleanly on its top finger lip.
        front_h = ap_h - pull_h - 0.006
        front_y = ap_y - pull_h / 2 - 0.001
        grain_shift = moved((0.37 + idx * 0.53, 0.29 + idx * 0.41, 0.18))
        t.add(rbox((dw / 2, front_h / 2, 0.009), 0.0025, 2), 'oak', ON_DESK @ moved((dx, front_y, cz + hd - 0.031)), lay=grain_shift @ OFF_DESK)
    # Four modern architectural gently-tapered solid-oak legs with vertical grain and slim brass foot glides
    # resting cleanly ON TOP OF the Persian rug (y = RUG_TOP).
    leg_i = 0
    for sx in (-1, 1):
        for sz in (-1, 1):
            top_p = (cx + sx * (hw - 0.095), top_y - 0.095, cz + sz * (hd - 0.085))
            bot_p = (cx + sx * (hw - 0.070), RUG_TOP, cz + sz * (hd - 0.065))
            wood, wood_fuv, brass = tapered_leg(top_p, bot_p, 0.026, 0.016, around=48, u_shift=0.19 * leg_i)
            t.add(wood, 'oak', ON_DESK, face_uv=wood_fuv)
            t.add(brass, 'brass', ON_DESK, lay=OFF_DESK)
            leg_i += 1
    # Subtle recessed rear oak stretcher rail for architectural stability.
    t.add(rbox((hw - 0.09, 0.014, 0.014), 0.003, 2), 'oak', ON_DESK @ moved((cx, 0.24, cz - hd + 0.072)), lay=moved((0.61, 0.23, 0.15)) @ OFF_DESK)
    # Tailored espresso-leather desk mat.
    t.add(rbox((0.38, 0.0025, 0.175), 0.002, 2), 'pad', ON_DESK @ moved((HINGE.x + 0.04, top_y + 0.0115, HINGE.z + 0.27)), lay=OFF_DESK)
    return t


def lid():
    """The display's own space: x across it, y up its face, z out of it, from the middle of its lower edge."""
    c, s_ = math.cos(LEAN), math.sin(LEAN)
    return ON_DESK @ moved(HINGE) @ Matrix(((1, 0, 0, 0), (0, c, s_, 0), (0, -s_, c, 0), (0, 0, 0, 1)))


def keycap_mesh(hw, hd, h=0.0072, taper=0.76):
    """A sculpted, tapered PBT mechanical keycap with gently beveled edges and dished top feel."""
    tw, td = hw * taper, hd * taper
    pts = [
        Vector((-hw, 0.0, -hd)), Vector((hw, 0.0, -hd)), Vector((hw, 0.0, hd)), Vector((-hw, 0.0, hd)),
        Vector((-tw, h, -td)), Vector((tw, h, -td)), Vector((tw, h, td)), Vector((-tw, h, td)),
    ]
    faces = [
        (0, 3, 2, 1),
        (4, 5, 6, 7),
        (0, 1, 5, 4),
        (1, 2, 6, 5),
        (2, 3, 7, 6),
        (3, 0, 4, 7),
    ]
    return pts, faces, 'angle'


def sculpted_mouse():
    """
    High-poly ergonomic 2026 wireless mouse (MX Master silhouette): smooth parametric palm arch,
    subtle left thumb-rest flare, tapered front click slope, split button seam, and recessed
    machined-aluminium MagSpeed scroll wheel.
    """
    n_u, n_v = 32, 20
    pts, faces = [], []
    hw_base, hl_base = 0.036, 0.058
    for j in range(n_v + 1):
        v = j / n_v
        ang = v * (math.pi * 0.5)
        r_scale = math.cos(ang) ** 0.72
        for i in range(n_u):
            phi = 2.0 * math.pi * i / n_u
            ca, sa = math.cos(phi), math.sin(phi)
            taper_front = 0.86 if sa < 0 else 1.0
            thumb_flare = 0.0085 * max(0.0, -ca) ** 2.0 * math.exp(-((sa - 0.15) / 0.55) ** 2) * (1.0 - v * 0.85)
            x = (hw_base * taper_front * r_scale + thumb_flare) * ca
            z = hl_base * r_scale * sa
            arch = math.sin(ang) * (0.041 - 0.011 * max(0.0, -sa) ** 1.3 - 0.005 * max(0.0, sa - 0.35) ** 1.5)
            tilt_r = -0.0035 * ca * math.sin(ang)
            y = max(0.002, 0.002 + arch + tilt_r)
            pts.append(Vector((x, y, z)))
    top_pole = len(pts)
    pts.append(Vector((-0.002, 0.041, 0.008)))
    bot_pole = len(pts)
    pts.append(Vector((0.0, 0.001, 0.0)))
    for j in range(n_v):
        for i in range(n_u):
            inext = (i + 1) % n_u
            a, b = j * n_u + i, j * n_u + inext
            c, d = (j + 1) * n_u + inext, (j + 1) * n_u + i
            faces.append((a, b, c, d))
    last = n_v * n_u
    for i in range(n_u):
        inext = (i + 1) % n_u
        faces.append((last + i, last + inext, top_pole))
        faces.append((bot_pole, inext, i))
    return pts, faces, True


def computer():
    """An aluminium studio display, a CNC 75% mechanical keyboard with brass rotary knob, a Magic Trackpad, and an ergonomic sculpted mouse."""
    t, screen = Thing('computer'), Thing('screen')
    half, low, high = GLASS['half'], GLASS['low'], GLASS['high']
    face = lid()
    t.add(rbox((half + 0.009, (high + 0.014) / 2, 0.0065), 0.004, 3), 'alu', face @ moved((0, (high + 0.014) / 2, -0.0025)))
    t.add(quad((-half - 0.006, 0.004, 0.0042), (half + 0.006, 0.004, 0.0042), (half + 0.006, high + 0.008, 0.0042), (-half - 0.006, high + 0.008, 0.0042), (0, 0, 1)), 'black', face)
    screen.add(quad((-half, low, 0.0046), (half, low, 0.0046), (half, high, 0.0046), (-half, high, 0.0046), (0, 0, 1)), 'screen', face, lay=OFF_DESK)
    top = DESK.y + 0.009
    t.add(rbox((0.098, 0.0035, 0.078), 0.003, 3), 'alu', ON_DESK @ moved((HINGE.x, top + 0.0035, HINGE.z - 0.025)))
    t.add(rbox((0.042, 0.098, 0.0045), 0.003, 2), 'alu', ON_DESK @ moved((HINGE.x, top + 0.098, HINGE.z - 0.056)) @ Matrix.Rotation(math.radians(-6), 4, 'X'))
    t.add(rbox((0.042, 0.022, 0.022), 0.004, 2), 'alu', ON_DESK @ moved((HINGE.x, top + 0.174, HINGE.z - 0.036)))
    pad_top = top + 0.005

    # --- 1. Custom 75% CNC Aluminium Mechanical Keyboard with Sculpted PBT Keycaps & Brass Rotary Knob ---
    kb_w, kb_d, kb_h = 0.322, 0.132, 0.016
    keys = ON_DESK @ moved((HINGE.x - 0.03, pad_top + kb_h / 2 + 0.001, HINGE.z + 0.285)) @ Matrix.Rotation(math.radians(5.5), 4, 'X')
    t.add(rbox((kb_w / 2, kb_h / 2, kb_d / 2), 0.0035, 3), 'alu', keys)
    t.add(rbox((kb_w / 2 - 0.008, 0.0025, kb_d / 2 - 0.008), 0.001, 1), 'black', keys @ moved((0, kb_h / 2 - 0.001, 0)))
    t.add(post(0.0, 0.0115, 0.0082, 0.0014, 32), 'brass', keys @ moved((kb_w / 2 - 0.018, kb_h / 2, -kb_d / 2 + 0.018)))
    u = 0.0188
    x_left = -7.95 * u
    z_rows = [-0.0475, -0.0285, -0.0095, 0.0095, 0.0285, 0.0475]
    layout = [
        [(1.0, 'keycap_accent'), (0.35, None), *[(1.0, 'keycap') for _ in range(4)], (0.25, None), *[(1.0, 'keycap') for _ in range(4)], (0.25, None), *[(1.0, 'keycap') for _ in range(4)]],
        [(1.0, 'keycap_mod'), *[(1.0, 'keycap') for _ in range(12)], (2.0, 'keycap_mod'), (1.0, 'keycap_mod')],
        [(1.5, 'keycap_mod'), *[(1.0, 'keycap') for _ in range(12)], (1.5, 'keycap_mod'), (1.0, 'keycap_mod')],
        [(1.75, 'keycap_mod'), *[(1.0, 'keycap') for _ in range(11)], (2.25, 'keycap_accent'), (1.0, 'keycap_mod')],
        [(2.25, 'keycap_mod'), *[(1.0, 'keycap') for _ in range(10)], (1.75, 'keycap_mod'), (1.0, 'keycap_mod'), (1.0, 'keycap_mod')],
        [(1.25, 'keycap_mod'), (1.25, 'keycap_mod'), (1.25, 'keycap_mod'), (6.25, 'keycap'), (1.0, 'keycap_mod'), (1.0, 'keycap_mod'), (1.0, 'keycap_mod'), (1.0, 'keycap_mod'), (1.0, 'keycap_mod'), (1.0, 'keycap_mod')],
    ]
    for r_i, row in enumerate(layout):
        cur = 0.0
        for w_u, paint in row:
            if paint is not None:
                kx = x_left + (cur + w_u * 0.5) * u
                hw = w_u * u * 0.455
                hd = u * 0.445
                cap_h = 0.0078 if r_i in (0, 5) else 0.0068
                t.add(keycap_mesh(hw, hd, cap_h, taper=0.74), paint, keys @ moved((kx, kb_h / 2 + 0.001, z_rows[r_i])))
            cur += w_u

    # --- 2. High-Detail Apple-Style Magic Trackpad (anodized aluminium wedge + flush frosted glass surface) ---
    tp = ON_DESK @ moved((HINGE.x + 0.215, pad_top + 0.0042, HINGE.z + 0.285)) @ Matrix.Rotation(math.radians(3.5), 4, 'X')
    t.add(rbox((0.078, 0.0036, 0.056), 0.0028, 3), 'alu', tp)
    t.add(rbox((0.075, 0.0012, 0.053), 0.0012, 2), 'trackpad_glass', tp @ moved((0, 0.0032, 0)))

    # --- 3. Sculpted 2026 Ergonomic Wireless Mouse (MX Master silhouette + machined aluminium scroll wheel) ---
    ms = ON_DESK @ moved((HINGE.x + 0.345, pad_top, HINGE.z + 0.285)) @ turned(-0.08)
    t.add(sculpted_mouse(), 'mouse_body', ms)
    t.add(post(-0.0032, 0.0032, 0.0092, 0.0012, 32), 'alu', ms @ moved((-0.001, 0.032, -0.025)) @ Matrix.Rotation(math.pi / 2, 4, 'Z'))
    t.add(post(-0.0055, 0.0055, 0.0042, 0.0008, 24), 'alu', ms @ moved((-0.029, 0.017, -0.008)) @ Matrix.Rotation(math.pi / 2, 4, 'X'))
    return t, screen


def lamp():
    """Desk lamp is now built procedurally with weighted brass base + terracotta shade inside lamps()."""
    return Thing('bulb')


def mug():
    """
    2026 Hasami / Fellow-inspired specialty ceramic coffee mug (thin flared lip, raw terracotta
    stoneware foot ring, prominent sculpted D-handle turned clearly visible toward the camera,
    and velvety rosetta latte-art espresso crema) on a chamfered walnut coaster.
    """
    t = Thing('mug')
    coaster_p = [(0, 0.0), (0.047, 0.0), (0.049, 0.002), (0.049, 0.0045), (0.046, 0.0065), (0, 0.0065)]
    t.add(
        (*lathe(coaster_p, 64)[:2], 'angle'),
        'walnut',
        ON_DESK @ moved(MUG + Vector((0, -0.005, 0))),
        face_lm=lathe_uvs(coaster_p, 64, (0.02, 0.68, 0.34, 0.98)),
    )
    mug_at = ON_DESK @ moved(MUG + Vector((0, 0.0015, 0))) @ turned(0.85)
    foot_p = [(0, 0.0), (0.035, 0.0), (0.037, 0.0025), (0.0385, 0.013), (0.036, 0.013), (0, 0.013)]
    t.add(
        lathe(foot_p, 72),
        'clay_foot',
        mug_at,
        face_lm=lathe_uvs(foot_p, 72, (0.37, 0.68, 0.56, 0.98)),
    )
    body = [
        (0.0385, 0.0125), (0.0405, 0.028), (0.0412, 0.056), (0.0418, 0.082),
        (0.0425, 0.091), (0.0410, 0.094), (0.0392, 0.094), (0.0385, 0.091),
        (0.0375, 0.068), (0.0360, 0.064), (0.0, 0.064),
    ]
    t.add(
        lathe(body, 72),
        'ceram_mug',
        mug_at,
        face_lm=lathe_uvs(body, 72, (0.02, 0.02, 0.98, 0.64)),
    )
    # Velvety specialty latte-art espresso crema surface with planar circular UVs + seamless lightmap block.
    c_r, c_y, c_n = 0.0382, 0.079, 64
    c_pts = [Vector((0.0, c_y, 0.0))] + [
        Vector((c_r * math.cos(2 * math.pi * i / c_n), c_y, c_r * math.sin(2 * math.pi * i / c_n)))
        for i in range(c_n)
    ]
    c_faces = [(0, 1 + (i + 1) % c_n, 1 + i) for i in range(c_n)]
    c_uv = [(0.5, 0.5)] + [(0.5 + 0.48 * math.cos(2 * math.pi * i / c_n), 0.5 + 0.48 * math.sin(2 * math.pi * i / c_n)) for i in range(c_n)]
    c_flm = [
        (
            (0.67, 0.83),
            (0.67 + 0.09 * math.cos(2 * math.pi * ((i + 1) % c_n) / c_n), 0.83 + 0.13 * math.sin(2 * math.pi * ((i + 1) % c_n) / c_n)),
            (0.67 + 0.09 * math.cos(2 * math.pi * i / c_n), 0.83 + 0.13 * math.sin(2 * math.pi * i / c_n)),
        )
        for i in range(c_n)
    ]
    t.add((c_pts, c_faces, True), 'coffee', mug_at, solid=False, uv=c_uv, face_lm=c_flm)

    handle_pts = [
        (0.039, 0.078, 0), (0.054, 0.078, 0), (0.064, 0.072, 0), (0.067, 0.059, 0),
        (0.065, 0.043, 0), (0.057, 0.030, 0), (0.047, 0.024, 0), (0.038, 0.023, 0),
    ]
    dense_h = []
    for i in range(len(handle_pts) - 1):
        p0, p1 = Vector(handle_pts[i]), Vector(handle_pts[i + 1])
        for s in range(4):
            dense_h.append(p0.lerp(p1, s / 4))
    dense_h.append(Vector(handle_pts[-1]))
    t.add(
        tube(dense_h, [0.0046] * len(dense_h), 24),
        'ceram_mug',
        mug_at,
        face_lm=tube_uvs(len(dense_h), 24, (0.79, 0.68, 0.98, 0.98)),
    )
    return t


def hardcover(t, place, hx, hy, hz, idx):
    """
    A realistic illustrated hardcover book lying flat in its own space: 2*hx wide across x,
    2*hy thick along y, 2*hz tall along z (spine along -x, front cover on +y). Maps cover &
    spine cleanly into cell `idx` (0..7) of the 4x2 `book-covers.webp` atlas.
    """
    col, row = idx % 4, idx // 4
    cw, ch = 1.0 / 4.0, 1.0 / 2.0
    u0 = col * cw
    u_split = u0 + cw * (392.0 / 512.0)
    u1 = (col + 1) * cw
    v_top = 1.0 - row * ch
    v_bot = 1.0 - (row + 1) * ch
    e = 0.0015
    cu0, cu1 = u0 + e, u_split - e
    su0, su1 = u_split + e, u1 - e
    vb, vt = v_bot + e, v_top - e
    board = 0.0024
    t.add(rbox((hx, board / 2, hz), 0.0008, 1), 'book_covers', place @ moved((0, hy - board / 2, 0)), uv=(cu0 + 0.01, vb + 0.01))
    cov_pts, cov_faces, _ = quad((-hx + 0.001, hy + 0.0003, -hz + 0.001), (hx - 0.001, hy + 0.0003, -hz + 0.001), (hx - 0.001, hy + 0.0003, hz - 0.001), (-hx + 0.001, hy + 0.0003, hz - 0.001), (0, 1, 0))
    cov_uv = [(cu0 + ((p.x + hx) / (2 * hx)) * (cu1 - cu0), vb + ((hz - p.z) / (2 * hz)) * (vt - vb)) for p in cov_pts]
    t.add((cov_pts, cov_faces, None), 'book_covers', place, uv=cov_uv)
    t.add(rbox((hx, board / 2, hz), 0.0008, 1), 'book_covers', place @ moved((0, -hy + board / 2, 0)), uv=(cu0 + 0.01, vb + 0.01))
    t.add(rbox((board / 2, hy, hz), 0.0008, 1), 'book_covers', place @ moved((-hx + board / 2, 0, 0)), uv=(su0 + 0.01, vb + 0.01))
    sp_pts, sp_faces, _ = quad((-hx - 0.0003, -hy + 0.001, hz - 0.001), (-hx - 0.0003, -hy + 0.001, -hz + 0.001), (-hx - 0.0003, hy - 0.001, -hz + 0.001), (-hx - 0.0003, hy - 0.001, hz - 0.001), (-1, 0, 0))
    sp_uv = [(su0 + ((p.y + hy) / (2 * hy)) * (su1 - su0), vb + ((hz - p.z) / (2 * hz)) * (vt - vb)) for p in sp_pts]
    t.add((sp_pts, sp_faces, None), 'book_covers', place, uv=sp_uv)
    t.add(rbox((hx - 0.004, hy - board, hz - 0.0045), 0.0, 1), 'pages', place @ moved((0.002, 0, 0)))


def books():
    """
    Three meaningful real hardcover books stacked on the desk (The Creative Act, Deep Work,
    Four Thousand Weeks) plus ONE classic black Moleskine hardcover notebook and brushed-brass pen.
    """
    t = Thing('books')
    y_cur = 0.0
    for half, angle, idx in (
        ((0.092, 0.015, 0.122), 0.14, 2),   # bottom: The Creative Act (Rick Rubin)
        ((0.084, 0.013, 0.112), -0.16, 1),  # middle: Deep Work (Cal Newport)
        ((0.078, 0.012, 0.104), 0.28, 0),   # top: Four Thousand Weeks (Oliver Burkeman)
    ):
        hx, hy, hz = half
        place = ON_DESK @ moved(BOOKS + Vector((0, y_cur + hy - 0.004, 0))) @ turned(angle)
        hardcover(t, place, hx, hy, hz, idx)
        y_cur += 2 * hy + 0.0006

    # ONE classic black Moleskine Large hardcover notebook with elastic closure band + brushed-brass pen.
    nb = ON_DESK @ moved((1.06, 0.749, 0.43)) @ turned(-0.18)
    nw, nh, nd = 0.066, 0.0085, 0.104
    t.add(rbox((nw, 0.0014, nd), 0.0012, 2), 'black', nb @ moved((0, 0.0014, 0)))
    t.add(rbox((nw, 0.0014, nd), 0.0012, 2), 'black', nb @ moved((0, 2 * nh - 0.0014, 0)))
    t.add(rbox((0.0022, nh, nd), 0.0016, 2), 'black', nb @ moved((-nw + 0.0015, nh, 0)))
    t.add(rbox((nw - 0.0035, nh - 0.0016, nd - 0.003), 0.001, 1), 'pages', nb @ moved((0.001, nh, 0)))
    t.add(rbox((0.0042, nh + 0.0005, nd + 0.0008), 0.0006, 1), 'black', nb @ moved((nw - 0.015, nh, 0)))
    t.add(rbox((0.0028, 0.0004, 0.018), 0.0, 1), 'black', nb @ moved((0.012, 0.0008, nd + 0.014)) @ turned(0.22))
    pen = nb @ moved((0.008, 2 * nh + 0.0046, 0.004)) @ turned(0.32)
    t.add(post(-0.068, 0.048, 0.0042, 0.0008, 6), 'brass', pen @ Matrix.Rotation(math.pi / 2, 4, 'X'))
    t.add(post(0.048, 0.066, 0.0036, 0.0012, 16), 'black', pen @ Matrix.Rotation(math.pi / 2, 4, 'X'))
    t.add(rbox((0.0012, 0.0014, 0.018), 0.0005, 1), 'brass', pen @ moved((0.0045, 0.0015, -0.042)))
    return t


def keepsakes():
    """
    Personal keepsakes on the left wing of the desk beside the display: a walnut-and-brass framed
    family photograph taken in the courtyard outside these arched windows, and a child's crayon
    drawing ("WORLD'S GREATEST PARENT") resting flat on a piece of sketch paper right beside it.
    """
    t = Thing('keepsakes')
    y_top = 0.749

    # 1. Framed 4:3 family photo standing right next to the left side of the monitor.
    pw, ph = 0.072, 0.054          # photo opening: 14.4 cm x 10.8 cm (exact 4:3)
    mw, mh = 0.088, 0.070          # archival off-white mat outer bounds
    bar, hd = 0.013, 0.009         # walnut frame rail width & half-depth
    cy = mh + bar                  # frame center height above its bottom edge
    tilt = math.radians(13)
    base_frame = ON_DESK @ moved((-0.02, y_top, 0.24)) @ turned(0.30)
    # Pivot elevated by hd * sin(tilt) so the rear bottom edge sits flush on y_top with zero penetration.
    frame = base_frame @ moved((0, hd * math.sin(tilt), 0)) @ Matrix.Rotation(-tilt, 4, 'X')

    # Family portrait recessed behind the archival mat for subtle real depth and glossy glass sheen.
    pts, faces, _ = quad((-pw, cy - ph, 0.0038), (pw, cy - ph, 0.0038), (pw, cy + ph, 0.0038), (-pw, cy + ph, 0.0038), (0, 0, 1))
    uv = [((p.x + pw) / (2 * pw), (p.y - (cy - ph)) / (2 * ph)) for p in pts]
    t.add((pts, faces, None), 'family_photo', frame, uv=uv)

    # Off-white archival mat strips framing the portrait cleanly with no z-fighting.
    mat_z, mat_hd = 0.0050, 0.0010
    for centre, half in (
        ((0, cy + (ph + mh) / 2, mat_z), (mw, (mh - ph) / 2, mat_hd)),
        ((0, cy - (ph + mh) / 2, mat_z), (mw, (mh - ph) / 2, mat_hd)),
        ((-(pw + mw) / 2, cy, mat_z), ((mw - pw) / 2, ph + 0.0005, mat_hd)),
        (((pw + mw) / 2, cy, mat_z), ((mw - pw) / 2, ph + 0.0005, mat_hd)),
    ):
        t.add(rbox(half, 0.0004, 1), 'mat', frame @ moved(centre))

    # Brushed-brass hairline inner fillet between mat and walnut frame.
    fil, fil_z = 0.0022, 0.0068
    for centre, half in (
        ((0, cy + mh - fil / 2, fil_z), (mw, fil / 2, 0.0012)),
        ((0, cy - mh + fil / 2, fil_z), (mw, fil / 2, 0.0012)),
        ((-mw + fil / 2, cy, fil_z), (fil / 2, mh, 0.0012)),
        ((mw - fil / 2, cy, fil_z), (fil / 2, mh, 0.0012)),
    ):
        t.add(rbox(half, 0.0005, 1), 'brass', frame @ moved(centre))

    # Mitered chamfered walnut outer frame rails and solid backing board.
    for centre, half in (
        ((0, cy + mh + bar / 2, 0), (mw + bar, bar / 2, hd)),
        ((0, cy - mh - bar / 2, 0), (mw + bar, bar / 2, hd)),
        ((-mw - bar / 2, cy, 0), (bar / 2, mh, hd)),
        ((mw + bar / 2, cy, 0), (bar / 2, mh, hd)),
    ):
        t.add(rbox(half, 0.002, 2), 'walnut', frame @ moved(centre), lay=OFF_DESK)
    t.add(rbox((mw + 0.002, mh + 0.002, 0.0035), 0.001, 1), 'walnut', frame @ moved((0, cy, -0.0055)), lay=OFF_DESK)

    # Angled walnut easel kickstand leg reaching cleanly down to the desktop at y = y_top.
    hinge_y = cy * 1.15
    hinge_p = Vector((0, hd * math.sin(tilt) + hinge_y * math.cos(tilt) - hd * math.sin(tilt), -hinge_y * math.sin(tilt) - hd * math.cos(tilt)))
    foot_p = Vector((0, 0.0, -0.072))
    strut_v = foot_p - hinge_p
    strut_len = strut_v.length
    strut_mid = (hinge_p + foot_p) * 0.5
    strut_ang = math.atan2(-strut_v.z, -strut_v.y)
    t.add(
        rbox((0.022, strut_len / 2, 0.0035), 0.0012, 1),
        'walnut',
        base_frame @ moved(strut_mid) @ Matrix.Rotation(strut_ang, 4, 'X'),
        lay=OFF_DESK,
    )

    # 2. Child's crayon drawing ("WORLD'S GREATEST PARENT"): a loose sheet of sketch paper resting
    #    flat and slightly askew on the oak desk right next to the framed photo and desk mat.
    paper_place = ON_DESK @ moved((-0.17, y_top, 0.50)) @ turned(0.24)
    dw, dh = 0.180, 0.240          # 18 cm x 24 cm sketch paper (exact 3:4)
    across, up = 14, 18

    def paper_shape(u, v):
        # Lies flush on the oak tabletop with a whisper-thin natural corner lift (~1.5 mm) like real paper.
        x = (u - 0.5) * dw
        z = (0.5 - v) * dh
        edge = (2.0 * u - 1.0) ** 2 * (v ** 2)
        wave = 0.0004 * math.sin(math.pi * u) * math.sin(math.pi * v)
        y = 0.0006 + 0.0016 * edge + wave
        return (x, y, z)

    p_uv = [(i / across, j / up) for j in range(up + 1) for i in range(across + 1)]
    t.add(sheet(across, up, paper_shape), 'kids_drawing', paper_place, solid=False, uv=p_uv)
    return t


def chair():
    """
    Sculpted cream boucle tub swivel desk chair (after Radu's reference): continuous thick-walled
    horseshoe bucket with gently domed backrest curving smoothly down into low tub armrests,
    tailored top-rim piping welt, plush domed seat cushion, and a warm antique-bronze 5-star
    angled spider base with hooded brass ball casters.
    """
    foot, seat = Thing('chair'), Thing('seat')
    stand = moved(CHAIR + Vector((0.0, RUG_TOP, 0.0))) @ turned(1.78)

    def sm(a, b, x):
        t = max(0.0, min(1.0, (x - a) / (b - a)))
        return t * t * (3.0 - 2.0 * t)

    def rim_y(phi):
        """Top rim height around the tub: phi=0 is rear center (+z), |phi|=pi is front center (-z)."""
        a = abs(phi)
        # Gently domed backrest peaking at 0.855 m, sweeping via an S-curve down into curved
        # low tub armrests (~0.625 m with a gentle organic front prow swell), then dropping cleanly
        # to the rounded seat front lip (~0.458 m).
        back_dome = 0.855 - 0.032 * min(1.0, a / 1.05) ** 2
        arm_drop = sm(0.76, 1.56, a)
        y = back_dome * (1.0 - arm_drop) + 0.620 * arm_drop
        # Subtle upward prow swell at the front curve of each armrest (like the reference photo).
        prow = math.exp(-((a - 1.98) / 0.24) ** 2)
        y += 0.016 * prow
        # Drop cleanly into the open front seat edge.
        front_drop = sm(2.04, 2.48, a)
        y = y * (1.0 - front_drop) + 0.456 * front_drop
        return y

    def plan_radius(phi):
        """Outer horizontal footprint (rx, rz) of the sculpted tub at angle phi."""
        c, s = math.cos(phi), math.sin(phi)
        # Slightly wider across the arms (rx=0.315) than deep; soft rounded squircle feel.
        rx = 0.312
        rz = 0.298 if c >= 0 else 0.285
        # Superellipse exponent ~2.25 gives an organic rounded tub without boxy corners.
        p = 2.25
        denom = (abs(s) ** p + abs(c) ** p) ** (1.0 / p)
        return rx / denom, rz / denom

    # Continuous closed sculpted bucket shell: outer bowl belly -> swept outer wall -> thick
    # rounded upholstered lip -> inner wall -> inner seat deck.
    n_phi, n_prof = 128, 40
    shell_pts, shell_faces, shell_fuv, shell_flm = [], [], [], []
    # Cross-section profile parameters (radial frac r_f, height frac h_f, flare, wall inset):
    # Builds a plush, rounded, watertight tub body from underside hub (j=0) to inner floor (j=n_prof).
    for j in range(n_prof + 1):
        t = j / n_prof
        for i in range(n_phi):
            phi = -math.pi + 2.0 * math.pi * i / n_phi
            sa, ca = math.sin(phi), math.cos(phi)
            rx, rz = plan_radius(phi)
            y_top = rim_y(phi)
            y_bot = 0.368
            y_deck = 0.418
            # Thick plush upholstery wall (~6.2 cm at back/arms, ~5.0 cm across front lip).
            is_front = sm(2.10, 2.55, abs(phi))
            wall_t = 0.062 * (1.0 - is_front) + 0.048 * is_front
            # Slight graceful outward recline on the backrest (+4.5 cm) and arms (+2.5 cm).
            flare_z = 0.045 * max(0.0, ca) ** 1.4
            flare_x = 0.024 * abs(sa) ** 1.4

            if t <= 0.25:
                # Rounded bowl underside curving smoothly from central swivel hub to outer belly.
                u = t / 0.25
                rf = 0.04 + 0.96 * math.sin(u * math.pi * 0.5)
                y = y_bot + (0.445 - y_bot) * (1.0 - math.cos(u * math.pi * 0.5))
                x = rx * rf * sa
                z = rz * rf * ca
            elif t <= 0.58:
                # Swept outer backrest & armrest wall rising to the rounded lip shoulder.
                u = (t - 0.25) / 0.33
                y_sh = max(0.448, y_top - wall_t * 0.45)
                y = 0.445 + (y_sh - 0.445) * u
                bulge = 0.012 * math.sin(u * math.pi)
                x = (rx + bulge + flare_x * u) * sa
                z = (rz + bulge + flare_z * u) * ca
            elif t <= 0.78:
                # Thick semicircular rolled top rim seamlessly turning into the interior.
                u = (t - 0.58) / 0.20
                ang = u * math.pi
                rad_lip = wall_t * 0.5
                y_c = max(0.448, y_top - rad_lip)
                # Center of rim circle sits inset by rad_lip from outer edge.
                ox = rx + flare_x - rad_lip * (1.0 - math.cos(ang))
                oz = rz + flare_z - rad_lip * (1.0 - math.cos(ang))
                x = ox * sa
                z = oz * ca
                y = y_c + rad_lip * math.sin(ang)
            else:
                # Sculpted inner cavity descending cleanly to the inner seat deck.
                u = (t - 0.78) / 0.22
                y_sh = max(0.448, y_top - wall_t * 0.45)
                y = y_sh * (1.0 - u) + y_deck * u
                # Inner wall tapers gently down into the seat basin.
                in_x = max(0.06, (rx + flare_x * (1.0 - u) - wall_t) * (1.0 - 0.10 * u))
                in_z = max(0.06, (rz + flare_z * (1.0 - u) - wall_t) * (1.0 - 0.10 * u))
                x = in_x * sa
                z = in_z * ca
            shell_pts.append(Vector((x, y, z)))

    # Add bottom & inner-floor center pole vertices to close the bucket cleanly.
    bot_pole = len(shell_pts)
    shell_pts.append(Vector((0.0, 0.368, 0.0)))
    top_pole = len(shell_pts)
    shell_pts.append(Vector((0.0, 0.418, 0.0)))

    # Single continuous seam-free UV map for BOTH cream boucle texture & lightmap (zero rim seams!).
    for j in range(n_prof):
        v0, v1 = j / n_prof, (j + 1) / n_prof
        lv0, lv1 = 0.02 + 0.58 * v0, 0.02 + 0.58 * v1
        for i in range(n_phi):
            inext = (i + 1) % n_phi
            u0, u1 = i / n_phi, (i + 1) / n_phi
            lu0, lu1 = 0.02 + 0.96 * u0, 0.02 + 0.96 * u1
            a = j * n_phi + i
            b = j * n_phi + inext
            c = (j + 1) * n_phi + inext
            d = (j + 1) * n_phi + i
            shell_faces.append((a, b, c, d))
            shell_fuv.append(((u0 * 5.2, v0 * 2.8), (u1 * 5.2, v0 * 2.8), (u1 * 5.2, v1 * 2.8), (u0 * 5.2, v1 * 2.8)))
            shell_flm.append(((lu0, lv0), (lu1, lv0), (lu1, lv1), (lu0, lv1)))
    for i in range(n_phi):
        inext = (i + 1) % n_phi
        u0, u1 = i / n_phi, (i + 1) / n_phi
        lu0, lu1 = 0.02 + 0.96 * u0, 0.02 + 0.96 * u1
        shell_faces.append((bot_pole, inext, i))
        shell_fuv.append((((u0 + u1) * 2.6, 0.0), (u1 * 5.2, 0.05), (u0 * 5.2, 0.05)))
        shell_flm.append((((lu0 + lu1) * 0.5, 0.02), (lu1, 0.02), (lu0, 0.02)))
        last_row = n_prof * n_phi
        shell_faces.append((top_pole, last_row + i, last_row + inext))
        shell_fuv.append((((u0 + u1) * 2.6, 2.8), (u0 * 5.2, 2.75), (u1 * 5.2, 2.75)))
        shell_flm.append((((lu0 + lu1) * 0.5, 0.60), (lu0, 0.60), (lu1, 0.60)))
    seat.add((shell_pts, shell_faces, True), 'chair_fabric', stand, face_uv=shell_fuv, face_lm=shell_flm)

    # Tailored perimeter upholstery welt / piping cord tracing the outer crest of the rim.
    welt_pts = []
    for i in range(n_phi + 1):
        phi = -math.pi + 2.0 * math.pi * (i % n_phi) / n_phi
        sa, ca = math.sin(phi), math.cos(phi)
        rx, rz = plan_radius(phi)
        y_top = rim_y(phi)
        is_front = sm(2.10, 2.55, abs(phi))
        wall_t = 0.062 * (1.0 - is_front) + 0.048 * is_front
        flare_z = 0.045 * max(0.0, ca) ** 1.4
        flare_x = 0.024 * abs(sa) ** 1.4
        ox = rx + flare_x - wall_t * 0.18
        oz = rz + flare_z - wall_t * 0.18
        welt_pts.append((ox * sa, y_top - wall_t * 0.06, oz * ca))
    seat.add(
        tube(welt_pts, [0.0055] * len(welt_pts), 20),
        'chair_fabric',
        stand,
        face_uv=tube_uvs(len(welt_pts), 20, (0.0, 0.0, 0.3, 6.0)),
        face_lm=tube_uvs(len(welt_pts), 20, (0.64, 0.64, 0.98, 0.78)),
    )

    # Plush domed boucle seat cushion nestled snugly inside the tub cavity.
    c_prof = arc(1.0, -math.pi / 2, math.pi / 2, 36)
    c_pts, c_faces, _ = cushion((0.252, 0.044, 0.238), square=0.42, around=72, up=36)
    c_pts = [Vector((p.x, p.y + (0.012 if p.y > 0 else 0.0) * (1.0 - min(1.0, (p.x / 0.252) ** 2 + (p.z / 0.238) ** 2)), p.z)) for p in c_pts]
    seat.add(
        (c_pts, c_faces, True),
        'chair_fabric',
        stand @ moved((0, 0.448, -0.012)),
        face_uv=lathe_uvs(c_prof, 72, (0.0, 0.0, 3.0, 1.8)),
        face_lm=lathe_uvs(c_prof, 72, (0.02, 0.64, 0.60, 0.98)),
    )

    # Under-seat swivel plate & dark bronze gas cylinder column.
    swivel_p = [(0, 0.352), (0.084, 0.352), (0.088, 0.356), (0.088, 0.372), (0.084, 0.376), (0, 0.376)]
    seat.add((*lathe(swivel_p, 48)[:2], 'angle'), 'iron', stand, face_lm=lathe_uvs(swivel_p, 48, (0.64, 0.81, 0.98, 0.98)))
    foot.add(post(0.155, 0.356, 0.021, 0.003, 48), 'iron', stand)
    # Antique-bronze 5-star central hub collar (sitting at y = 0.24..0.285 m, cylinder peeks below).
    foot.add(post(0.232, 0.288, 0.038, 0.006, 48), 'bronze', stand)
    foot.add(post(0.288, 0.320, 0.026, 0.003, 48), 'iron', stand)

    # Five sleek steeply-angled antique-bronze spider legs sloping down to hooded brass ball casters.
    for k in range(5):
        leg = stand @ turned(2 * math.pi * k / 5 + 0.32)
        # Tapered angled leg blade: taller & wider at hub, razor-tapered at the knuckle.
        pts, faces = [], []
        stations = (
            (0.030, 0.278, 0.236, 0.016),
            (0.115, 0.228, 0.198, 0.013),
            (0.225, 0.156, 0.136, 0.010),
            (0.296, 0.106, 0.090, 0.0085),
            (0.306, 0.096, 0.082, 0.008),
        )
        for sx, yt, yb, hw in stations:
            pts += [
                Vector((sx, yt, -hw * 0.72)),
                Vector((sx, yt, hw * 0.72)),
                Vector((sx, yb, hw)),
                Vector((sx, yb, -hw)),
            ]
        for s_i in range(len(stations) - 1):
            a, b = 4 * s_i, 4 * (s_i + 1)
            for f_i in range(4):
                fn = (f_i + 1) % 4
                faces.append((a + f_i, a + fn, b + fn, b + f_i))
        faces.append((0, 3, 2, 1))
        e = 4 * (len(stations) - 1)
        faces.append((e, e + 1, e + 2, e + 3))
        foot.add((pts, faces, 'angle'), 'bronze', leg)
        # Short vertical caster knuckle drop + hooded spherical brass ball caster touching y = 0.
        foot.add(post(0.048, 0.092, 0.0085, 0.002, 32), 'bronze', leg @ moved((0.304, 0, 0)))
        # Curved brass caster hood over top half of ball.
        hood = [(0.0, 0.052), (0.016, 0.050), (0.025, 0.040), (0.027, 0.025), (0.023, 0.025), (0.021, 0.038), (0.012, 0.045), (0.0, 0.046)]
        foot.add(lathe(hood, 36), 'bronze', leg @ moved((0.304, 0, 0)))
        # Spherical antique-brass ball wheel (radius 0.0235 m, bottom at y = 0.001 m).
        ball_prof = [(0.0235 * math.sin(math.pi * m / 24), 0.0245 - 0.0235 * math.cos(math.pi * m / 24)) for m in range(25)]
        foot.add(lathe(ball_prof, 36), 'bronze', leg @ moved((0.304, 0, 0)))
    return foot, seat


def rug():
    """Compact hand-knotted Persian Heriz rug framing just the desk and chair, plus the sofa wool rug."""
    t = Thing('rug')
    rx, rz, hw, hd = RUG['x'], RUG['z'], RUG['half_w'], RUG['half_d']
    pts, faces, smooth = rbox((hw, RUG_TOP / 2, hd), 0.004, 2)
    uv = [(max(0.0, min(1.0, (p.z + hd) / (2 * hd))), max(0.0, min(1.0, (p.x + hw) / (2 * hw)))) for p in pts]
    t.add((pts, faces, smooth), 'persian', moved((rx, RUG_TOP / 2, rz)), uv=uv)
    x, z, half_w, half_d = SEAT['rug']
    t.add(rbox((half_w, 0.008, half_d), 0.007, 2), 'wool', moved((x, 0.008, z)))
    return t


def poster():
    """Poster 04 mounted inside a warm archival gallery mat and mitered oak frame."""
    t = Thing('poster')
    px, py, hw, hh = POSTER['x'], POSTER['y'], POSTER['half_w'], POSTER['half_h']
    t.add(quad((px - hw, py - hh, 0.014), (px + hw, py - hh, 0.014), (px + hw, py + hh, 0.014), (px - hw, py + hh, 0.014), (0, 0, 1)), 'poster')
    mw, mh, bar, depth = hw + 0.055, hh + 0.065, 0.022, 0.028
    t.add(rbox((mw, mh, 0.006), 0.001, 1), 'mat', moved((px, py, 0.007)))
    for centre, half in (
        ((px, py - mh - bar / 2, depth / 2), (mw + bar, bar / 2, depth / 2)),
        ((px, py + mh + bar / 2, depth / 2), (mw + bar, bar / 2, depth / 2)),
        ((px - mw - bar / 2, py, depth / 2), (bar / 2, mh, depth / 2)),
        ((px + mw + bar / 2, py, depth / 2), (bar / 2, mh, depth / 2)),
    ):
        t.add(rbox(half, 0.003, 2), 'oak', moved(centre))
    return t


def paper_star(t, at, radius, points=8):
    """A folded paper star lantern: each point is two faces meeting on a ridge, lit from inside."""
    place = moved(at)
    for face in (-1, 1):
        crown = Vector((face * radius * 0.30, 0, 0))
        for i in range(points):
            a = math.tau * i / points + math.pi / 2
            tip = Vector((0, radius * math.sin(a), radius * math.cos(a)))
            for side in (-1, 1):
                b = a + side * math.pi / points
                valley = Vector((0, radius * 0.42 * math.sin(b), radius * 0.42 * math.cos(b)))
                order = (0, 1, 2) if face * side > 0 else (0, 2, 1)
                t.add(([crown, tip, valley], [order], None), 'star_paper', place, solid=False)


def ribbon(t, path, widths, across, cut=0.0):
    """A strip of velvet along `path`, `widths[i]` wide along `across[i]`; `cut` notches its last end."""
    vertices, faces = [], []
    for i, p in enumerate(path):
        for j in (-1, 0, 1):
            dip = cut if (i == len(path) - 1 and j == 0) else 0.0
            back = (path[i - 1] - p).normalized() * dip if i else Vector()
            vertices.append(p + across[i] * (j * widths[i] / 2) + back)
        if i:
            for j in range(2):
                k = 3 * (i - 1) + j
                faces.append((k, k + 1, k + 4, k + 3))
    t.add((vertices, faces, True), 'garnet_velvet', solid=False)


def bow(t, knot, rand):
    """Two flattened loops pinched at a knot, and two tails falling either side of the star's cord."""
    out = Vector((1, 0, 0))
    for sign in (-1, 1):
        axis = Vector((0, 0.42, sign)).normalized()
        across = out.cross(axis).normalized()
        length, steps = 0.125, 18
        path, widths, sides = [], [], []
        for k in range(steps + 1):
            phi = math.tau * k / steps
            u = length / 2 * (1 - math.cos(phi))
            depth = 0.012 + 0.020 * math.sin(phi) + 0.006 * (u / length)
            path.append(knot + axis * u + out * depth)
            widths.append(0.028 + 0.030 * math.sin(min(u / length, 1) * math.pi / 2))
            # The loop's far end turns a little, so its fold catches light.
            sides.append(Matrix.Rotation(0.35 * sign * math.sin(phi / 2) ** 2, 3, axis) @ across)
        ribbon(t, path, widths, sides)
    for sign, long in ((-1, 0.30), (1, 0.36)):
        path, widths, sides = [], [], []
        for k in range(10):
            u = k / 9
            path.append(knot + Vector((0.010 + 0.028 * math.sin(u * math.pi * 0.8), -long * u,
                                       sign * (0.012 + 0.07 * u + 0.012 * math.sin(u * 5.0)))))
            widths.append(0.034 + 0.012 * u)
            sides.append(Matrix.Rotation(sign * 0.9 * math.sin(u * 2.6), 3, Vector((0, 1, 0))) @ Vector((0, 0, 1)))
        ribbon(t, path, widths, sides, cut=0.026)
    t.add(cushion((0.016, 0.022, 0.017), 0.55, 16, 8), 'garnet_velvet', moved(knot + out * 0.016))


def cone(t, at, aim, size, rand):
    """A small spruce cone, its scales stepped down its length."""
    profile = [(0.0, 0.0)]
    for k in range(1, 9):
        y = -k / 8
        r = math.sin(math.pi * min(1.0, k / 7.5)) ** 0.7 * 0.36
        profile += [(r * 0.78, y + 0.06), (r, y)]
    profile.append((0.0, -1.06))
    turn = Vector((0, -1, 0)).rotation_difference(aim).to_matrix().to_4x4()
    t.add(lathe([(r * size, y * size) for r, y in profile], 9), 'cone', moved(at) @ turn)


def garland(t, cz, rand):
    """Fresh fir bound round an arch on the wall's face, from one jamb up over the crown and down the other."""
    R, wall, low, spring = ARCHES['radius'] + 0.07, ROOM['x0'], 2.02, ARCHES['spring']
    out = Vector((1, 0, 0))
    line = [Vector((wall, low + (spring - low) * k / 8, cz - R)) for k in range(8)]
    line += [Vector((wall, spring + R * math.sin(math.pi * k / 48), cz - R * math.cos(math.pi * k / 48))) for k in range(49)]
    line += [Vector((wall, spring - (spring - low) * k / 8, cz + R)) for k in range(1, 9)]
    run = [0.0]
    for a, b in zip(line, line[1:]):
        run.append(run[-1] + (b - a).length)
    total = run[-1]

    def at(s):
        """Where the garland's middle is a distance s along it, its direction there, and how full it is."""
        s = min(max(s, 0.0), total)
        i = max(1, next(k for k, r in enumerate(run) if r >= s - 1e-9))
        f = (s - run[i - 1]) / max(run[i] - run[i - 1], 1e-9)
        full = 0.45 + 0.55 * (1 - (1 - min(min(s, total - s) / 0.5, 1.0)) ** 2)
        return line[i - 1].lerp(line[i], f) + out * 0.03, (line[i] - line[i - 1]).normalized(), full

    # A thin bound core of dark branches, so the wall does not show between sprigs.
    core = [at(total * k / 80) for k in range(81)]
    t.add(tube([p for p, _, _ in core], [0.03 * f for _, _, f in core], 6), 'fir_core')

    def sprig(root, aim, face, reach):
        """A flat fir sprig: a woody stem, needles in two combs either side, shorter toward the tip."""
        side = aim.cross(face).normalized()
        bend = face * reach * (0.06 + 0.08 * rand())
        stem = [root + aim * reach * v + bend * math.sin(v * math.pi) for v in (0.0, 0.5, 1.0)]
        t.add(tube(stem, [0.0022, 0.0016, 0.0007], 3), 'twig')
        paint = ('fir', 'fir', 'fir_silver', 'fir_light')[int(rand() * 4)]
        count = int(reach / 0.0055)
        for k in range(count):
            v = (k + 0.5) / count
            foot = root + aim * reach * v + bend * math.sin(v * math.pi)
            length = 0.019 * (1.1 - 0.55 * v) * (0.85 + 0.3 * rand())
            for sgn in (-1, 1):
                d = (side * sgn * 0.82 + aim * 0.5 + face * (0.18 + 0.2 * rand())).normalized()
                w = aim * 0.0017
                t.add(([foot - w, foot + w, foot + d * length], [(0, 1, 2)], None), paint, solid=False)

    # Sprigs wired on in overlapping layers, swept away from the crown, the outline left uneven.
    s = 0.0
    while s < total:
        p, d, full = at(s)
        sweep = -d if s < total / 2 else d
        o = out.cross(d).normalized()
        for _ in range(3):
            th = (rand() * 2 - 1) * 1.6
            u = out * math.cos(th) + o * math.sin(th)
            aim = (u * (0.45 + 0.35 * rand()) + sweep * 0.85 + Vector((0, (rand() - .5) * .3, 0))).normalized()
            face = (out * 0.8 + u * 0.4 + Vector(((rand() - .5) * .4, (rand() - .5) * .4, (rand() - .5) * .4))).normalized()
            reach = (0.075 + 0.065 * rand()) * (0.6 + 0.4 * full)
            sprig(p + u * 0.02 * full, aim, face, reach)
            # A warm grain-of-rice light caught among the needles of one sprig in several.
            if abs(th) < 1.1 and rand() < 0.2:
                t.add(ball(0.0036, 6, 4), 'fairy', moved(p + u * 0.02 * full + aim * reach * (0.35 + 0.4 * rand()) + face * 0.012))
        s += 0.019

    # Cones tucked in at irregular steps.
    s = 0.3 + 0.1 * rand()
    while s < total - 0.25:
        p, d, full = at(s)
        o = out.cross(d).normalized()
        th = (rand() * 2 - 1) * 0.8
        u = out * math.cos(th) + o * math.sin(th)
        sweep = -d if s < total / 2 else d
        cone(t, p + u * 0.05, (sweep * 0.7 + u * 0.5 + Vector((0, -0.4, 0))).normalized(), 0.05 + 0.014 * rand(), rand)
        s += 0.32 + 0.25 * rand()

    return line[28] + out * 0.12


def christmas_decorations():
    """Fir garlands round the three arches, each with a velvet bow at its crown and a paper star hung from it."""
    t, rand = Thing('christmas'), numbers(202612)
    for cz, (sx, sy, sz), radius in zip(ARCHES['centres'], STAR_LIGHTS, STAR_SIZES):
        crown = garland(t, cz, rand)
        knot = Vector((crown.x + 0.01, crown.y - 0.01, cz))
        bow(t, knot, rand)
        paper_star(t, (sx, sy, sz), radius)
        t.add(tube([knot + Vector((0.004, -0.01, 0)), Vector((sx, sy + radius - 0.004, sz))], [0.0012, 0.0012], 5), 'linen_cord')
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
    t.add(rbox((half, 0.085, deep / 2), 0.045, 8, smooth=True), 'sofa', place @ moved((0, 0.175, deep / 2)))
    t.add(rbox((half, 0.24, 0.075), 0.06, 8, smooth=True), 'sofa', place @ moved((0, 0.5, 0.075)))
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

    t.add(sheet(64, 96, drape), 'throw', place, flip=True, solid=False)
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
    Architectural & designer lighting throughout the room:
    - Weighted-base brushed-brass & matte-terracotta articulated designer desk lamp (zero clamp!)
    - Brass arc floor lamp over the sofa with visible glowing opal bulb
    - Sculptural stone-plinth opal globe floor lamp behind the corner ficus
    - Iconic Noguchi Akari-inspired ribbed washi-paper sculptural floor lantern in the SE corner
    - Vertical architectural brass & fluted opal-glass linear wall sconce on the south wall
    - Warm indirect recessed ceiling perimeter cove lighting along east & south walls
    - Continuous architectural warm under-shelf LED strips across every bookcase bay
    """
    t, glow = Thing('lamps'), Thing('glows')

    # --- 1. 2026 Sculptural Designer Desk Lamp (weighted brass base + twin brass arm + matte-terracotta dome) ---
    dl = ON_DESK @ moved((-0.27, 0.749, 0.23)) @ turned(0.48)
    # Heavy turned brushed-brass circular weighted base resting 100% flush on the oak tabletop.
    t.add(post(0.0, 0.018, 0.078, 0.004, 64), 'brass', dl)
    t.add(post(0.018, 0.036, 0.016, 0.002, 32), 'brass', dl)
    # Articulated twin brushed-brass lower & upper cantilever arms with machined knuckle joints.
    p_base = Vector((0.0, 0.032, 0.0))
    p_elbow = Vector((-0.075, 0.275, -0.045))
    p_head = Vector((0.125, 0.455, 0.055))
    for off in (Vector((0, 0, -0.008)), Vector((0, 0, 0.008))):
        t.add(capsule(p_base + off * 0.7, p_elbow + off, 0.0042, 20), 'brass', dl)
    t.add(ball(0.012, 28, 16), 'brass', dl @ moved(p_elbow))
    t.add(capsule(p_elbow, p_head, 0.0052, 24), 'brass', dl)
    t.add(ball(0.011, 28, 16), 'brass', dl @ moved(p_head))
    # Spun matte-terracotta designer dome shade tilted gently down toward the work area + warm glowing bulb inside.
    shade_at = dl @ moved(p_head + Vector((0.024, -0.022, 0.010))) @ Matrix.Rotation(math.radians(-16), 4, 'Z')
    t.add(post(0.022, 0.056, 0.022, 0.003, 40), 'brass', shade_at)
    outer_cone = [(0.022, 0.025), (0.045, 0.012), (0.088, -0.032), (0.095, -0.052), (0.091, -0.055), (0.083, -0.034), (0.041, 0.008), (0.020, 0.020)]
    t.add(lathe(outer_cone, 64), 'terracotta_lamp', shade_at)
    glow.add(ball(0.026, 32, 16), 'bulb', shade_at @ moved((0, -0.016, 0)))

    # --- 2. Brass Arc Floor Lamp over the sofa (clean weighted stone/brass base + visible glowing opal bulb) ---
    (bx, bz), (rx, ry, rz) = SEAT['lamp'], SEAT['reach']
    t.add(post(0.0, 0.032, 0.165, 0.007, 64), 'stone', moved((bx, 0, bz)))
    t.add(post(0.032, 0.044, 0.145, 0.004, 64), 'brass', moved((bx, 0, bz)))
    path = [Vector((bx, 0.04, bz)), Vector((bx, 0.92, bz))]
    for i in range(1, 29):
        turn = math.pi / 2 * i / 28
        path.append(Vector((bx + (rx - bx) * (1 - math.cos(turn)), 0.92 + (ry + 0.22 - 0.92) * math.sin(turn), bz + (rz - bz) * (1 - math.cos(turn)))))
    t.add(tube(path, [0.011] * len(path), 24), 'brass')
    t.add(capsule((rx, ry + 0.22, rz), (rx, ry + 0.13, rz), 0.0065), 'brass')
    start = math.asin(-0.03 / 0.145)
    dome = arc(0.145, start, math.pi / 2, 32) + list(reversed(arc(0.139, start, math.pi / 2, 32)))
    dome.append(dome[0])
    t.add(lathe(dome, 72), 'brass', moved((rx, ry, rz)))
    # Prominent glowing frosted-opal globe bulb nested visibly under the brass dome!
    glow.add(ball(0.044, 40, 20), 'globe', moved((rx, ry + 0.034, rz)))

    def table_lamp(at, k):
        """A stoneware pot, a brass neck, a linen drum."""
        pot = [(0, 0), (0.05, 0), (0.078, 0.03), (0.088, 0.09), (0.072, 0.16), (0.036, 0.21), (0.022, 0.25), (0.022, 0.27), (0, 0.27)]
        t.add(lathe([(r * k, y * k) for r, y in pot], 64), 'stoneware', moved(at))
        t.add(post(0.27 * k, 0.34 * k, 0.006), 'brass', moved(at))
        glow.add(lathe([(0.15 * k, 0.3 * k), (0.125 * k, 0.52 * k)], 72), 'shade', moved(at), solid=False)

    table_lamp(SIDE_LAMP, 1.0)
    # Sculptural corner floor lamp right behind the corner ficus: weighted stone cylinder plinth,
    # slim brushed-brass stem, and a warm glowing frosted opal glass globe for evening light.
    t.add(post(0.0, 0.042, 0.115, 0.004, 64), 'stone', moved(PLANT_LAMP))
    t.add(post(0.042, 1.53, 0.0085, 0.001, 32), 'brass', moved(PLANT_LAMP))
    t.add(post(1.50, 1.55, 0.028, 0.003, 40), 'brass', moved(PLANT_LAMP))
    glow.add(ball(0.145, 64, 32), 'globe', moved(PLANT_LAMP + Vector((0, 1.66, 0))))

    # Tall corner floor lamp near the west-south sideboard corner.
    t.add(post(0.0, 0.02, 0.15, 0.005, 64), 'brass', moved(CORNER_LAMP))
    t.add(post(0.02, 1.3, 0.009), 'brass', moved(CORNER_LAMP))
    glow.add(lathe([(0.2, 1.24), (0.2, 1.6)], 72), 'shade', moved(CORNER_LAMP), solid=False)

    # --- 3. Iconic Noguchi Akari-Inspired Sculptural Ribbed Washi-Paper Floor Lantern in the SE Corner ---
    ak = Vector((4.36, 0.0, 7.28))
    # Three slender matte-black steel wire tripod legs lifting the lantern gracefully off the oak floor.
    for k in range(3):
        a = math.radians(25 + 120 * k)
        foot = ak + Vector((0.20 * math.cos(a), 0.0, 0.20 * math.sin(a)))
        hip = ak + Vector((0.11 * math.cos(a), 0.25, 0.11 * math.sin(a)))
        t.add(capsule(foot, hip, 0.0045, 16), 'iron')
    t.add(post(0.22, 0.25, 0.125, 0.002, 48), 'iron', moved(ak))
    # Organic glowing ribbed washi-paper sculptural cocoon (height 0.24 m to 1.22 m).
    ak_prof = []
    n_ak = 36
    for i in range(n_ak + 1):
        u = i / n_ak
        y = 0.24 + 0.98 * u
        # Graceful asymmetric ovoid lantern silhouette with subtle organic ribbing.
        r = 0.225 * math.sin(math.pi * (0.08 + 0.84 * u)) ** 0.78 * (1.0 - 0.12 * u)
        r *= 1.0 + 0.018 * math.sin(u * math.pi * 18.0)
        ak_prof.append((max(0.018, r), y))
    glow.add(lathe(ak_prof, 64), 'washi', moved(ak), solid=False)
    # Delicate dark bamboo structural rings wrapping the outside of the paper lantern.
    for u_ring in (0.14, 0.30, 0.46, 0.62, 0.78, 0.92):
        y_r = 0.24 + 0.98 * u_ring
        r_r = 0.227 * math.sin(math.pi * (0.08 + 0.84 * u_ring)) ** 0.78 * (1.0 - 0.12 * u_ring)
        ring_pts = [ak + Vector((r_r * math.cos(2 * math.pi * j / 48), y_r, r_r * math.sin(2 * math.pi * j / 48))) for j in range(49)]
        t.add(tube(ring_pts, [0.0020] * len(ring_pts), 10), 'iron')
    t.add(post(1.20, 1.225, 0.068, 0.002, 40), 'iron', moved(ak))

    # --- 4. Sculptural Vertical Brass & Opal-Glass Architectural Wall Sconce on the South Wall ---
    sc = Vector((3.12, 1.72, ROOM['z1']))
    t.add(rbox((0.022, 0.24, 0.009), 0.002, 2), 'brass', moved(sc + Vector((0, 0, -0.009))))
    for dy in (-0.17, 0.17):
        t.add(capsule(sc + Vector((0, dy, -0.012)), sc + Vector((0, dy, -0.056)), 0.006, 16), 'brass')
        t.add(post(-0.008, 0.008, 0.022, 0.002, 32), 'brass', moved(sc + Vector((0, dy, -0.056))))
    glow.add(post(-0.165, 0.165, 0.019, 0.006, 40), 'globe', moved(sc + Vector((0, 0, -0.056))))

    # --- 5. Cap over the oak battens and warm linear wash under it ---
    x1, high, mid, half = ROOM['x1'], SLATS['high'], (SLATS['z0'] + SLATS['z1']) / 2, (SLATS['z1'] - SLATS['z0']) / 2
    t.add(rbox((0.07, 0.014, half + 0.02), 0.003, 1), 'oak', moved((x1 - 0.07, high + 0.014, mid)))
    glow.add(quad((x1 - 0.1, high - 0.001, mid - half + 0.05), (x1 - 0.075, high - 0.001, mid - half + 0.05), (x1 - 0.075, high - 0.001, mid + half - 0.05), (x1 - 0.1, high - 0.001, mid + half - 0.05), (0, -1, 0)), 'led')

    # --- 6. Architectural Recessed Ceiling Perimeter Cove Lighting (east & south plaster walls) ---
    cove_y = ROOM['high'] - 0.20
    # Sleek architectural white plaster cove ledge concealing warm upward-grazing linear LED strips.
    t.add(rbox((0.048, 0.018, (ROOM['z1'] - 1.24) / 2), 0.002, 1), 'ceiling', moved((x1 - 0.048, cove_y, (1.24 + ROOM['z1']) / 2)))
    t.add(rbox((0.010, 0.032, (ROOM['z1'] - 1.24) / 2), 0.002, 1), 'ceiling', moved((x1 - 0.088, cove_y + 0.016, (1.24 + ROOM['z1']) / 2)))
    glow.add(quad((x1 - 0.070, cove_y + 0.020, 1.32), (x1 - 0.032, cove_y + 0.020, 1.32), (x1 - 0.032, cove_y + 0.020, ROOM['z1'] - 0.12), (x1 - 0.070, cove_y + 0.020, ROOM['z1'] - 0.12), (0, 1, 0)), 'cove')
    t.add(rbox(((x1 - ROOM['x0'] - 0.16) / 2, 0.018, 0.048), 0.002, 1), 'ceiling', moved(((ROOM['x0'] + x1) / 2, cove_y, ROOM['z1'] - 0.048)))
    t.add(rbox(((x1 - ROOM['x0'] - 0.16) / 2, 0.032, 0.010), 0.002, 1), 'ceiling', moved(((ROOM['x0'] + x1) / 2, cove_y + 0.016, ROOM['z1'] - 0.088)))
    glow.add(quad((ROOM['x0'] + 0.18, cove_y + 0.020, ROOM['z1'] - 0.070), (x1 - 0.14, cove_y + 0.020, ROOM['z1'] - 0.070), (x1 - 0.14, cove_y + 0.020, ROOM['z1'] - 0.032), (ROOM['x0'] + 0.18, cove_y + 0.020, ROOM['z1'] - 0.032), (0, 1, 0)), 'cove')

    # --- 7. Continuous architectural warm LED strips cleanly below every shelf of both bookcase wings ---
    c = CASE
    bay = (c['x1'] - c['x0']) / c['bays']
    top_led = c['high'] - c['fascia']
    for y in (*c['rows'][1:], top_led):
        under = y - 0.0332 if y < top_led else top_led - 0.0018
        for k in range(c['bays']):
            xa, xb, z = c['x0'] + k * bay + 0.03, c['x0'] + (k + 1) * bay - 0.03, 0.012 + c['deep'] - 0.042
            glow.add(quad((xa, under, z - 0.010), (xb, under, z - 0.010), (xb, under, z + 0.010), (xa, under, z + 0.010), (0, -1, 0)), 'shelf')
        za, zb, x = c['deep'] + 0.03, c['corner_z1'] - 0.03, ROOM['x1'] - 0.012 - c['deep'] + 0.042
        glow.add(quad((x - 0.010, under, za), (x + 0.010, under, za), (x + 0.010, under, zb), (x - 0.010, under, zb), (0, -1, 0)), 'shelf')

    # --- 8. Brushed-brass picture light over the Wrapped poster beside the desk ---
    px, top = POSTER['x'], POSTER['y'] + POSTER['half_h'] + 0.12
    t.add(capsule((px, top, 0.0), (px, top, 0.11), 0.006), 'brass')
    t.add(capsule((px - 0.19, top, 0.11), (px + 0.19, top, 0.11), 0.013), 'brass')
    glow.add(quad((px - 0.18, top - 0.0135, 0.104), (px + 0.18, top - 0.0135, 0.104), (px + 0.18, top - 0.0135, 0.116), (px - 0.18, top - 0.0135, 0.116), (0, -1, 0)), 'led')
    return t, glow


def coffee_table():
    """Architectural honed warm-marble & natural-oak trestle coffee table before the boucle sofa."""
    t = Thing('coffee_table')
    tx, tz = SEAT['table']
    top_y, slab_h = 0.405, 0.034
    hx, hz = 0.31, 0.61   # 62 cm deep x 122 cm long along the sofa
    # Thick beveled honed-marble tabletop slab.
    t.add(rbox((hx, slab_h / 2, hz), 0.006, 3), 'marble', moved((tx, top_y - slab_h / 2, tz)))
    # Two sculpted mitered light-oak architectural slab trestle legs inset cleanly under the marble top.
    leg_h = top_y - slab_h
    for sz in (-1, 1):
        lz = tz + sz * (hz - 0.16)
        t.add(rbox((hx - 0.06, leg_h / 2, 0.024), 0.004, 2), 'oak', moved((tx, leg_h / 2, lz)), lay=moved((0.21 * sz, 0.0, 0.14)))
    # Recessed longitudinal oak stretcher beam uniting the two trestle legs.
    t.add(rbox((0.022, 0.044, hz - 0.16), 0.003, 2), 'oak', moved((tx, 0.14, tz)), lay=moved((0.45, 0.11, 0.27)))
    return t


def sideboard():
    """
    Sunlit Scandinavian light-oak fluted/reeded credenza along the south wall (matching the
    built-in oak bookcase and writing desk): crisp mitered oak carcass, 44 individually modelled
    rounded vertical light-oak tambour slats with recessed shadow reveals, and 6 slender tapered
    oak legs with brushed-brass ferrules.
    """
    t = Thing('sideboard')
    cx, cz = 1.25, 7.72
    hw, hd, high, leg_h = 1.20, 0.24, 0.68, 0.165
    body_h = high - leg_h
    body_cy = leg_h + body_h / 2
    thick = 0.024
    # Top & bottom mitered natural-oak slabs (grain running lengthwise along x!).
    t.add(rbox((hw, thick / 2, hd), 0.004, 2), 'oak', moved((cx, high - thick / 2, cz)))
    t.add(rbox((hw, thick / 2, hd), 0.003, 2), 'oak', moved((cx, leg_h + thick / 2, cz)), lay=moved((0.35, 0.0, 0.22)))
    # Left & right vertical oak end panels.
    for sx in (-1, 1):
        t.add(rbox((thick / 2, (body_h - 2 * thick) / 2, hd), 0.003, 2), 'oak', moved((cx + sx * (hw - thick / 2), body_cy, cz)), lay=moved((0.17 * sx, 0.12, 0.0)))
    # Recessed matte-black inner carcass behind the reeded vertical oak slats so shadow gaps read crisply.
    inner_w = hw - thick
    inner_h = (body_h - 2 * thick) / 2
    t.add(rbox((inner_w, inner_h, hd - 0.016), 0.001, 1), 'black', moved((cx, body_cy, cz + 0.014)))
    # 44 crisp vertical rounded light-oak fluted slats across four flush doors facing into the room (-z).
    doors = 4
    door_w = (2 * inner_w - 0.012) / doors
    slats_per = 11
    for d_i in range(doors):
        dx0 = (cx - inner_w + 0.006) + d_i * door_w + 0.004
        dw = door_w - 0.008
        pitch = dw / slats_per
        slat_w = pitch * 0.68
        for s_i in range(slats_per):
            sx_pos = dx0 + (s_i + 0.5) * pitch
            # Rotate lay so vertical oak slats show crisp vertical oak grain along V!
            t.add(
                rbox((slat_w / 2, inner_h - 0.004, 0.009), 0.003, 2),
                'oak',
                moved((sx_pos, body_cy, cz - hd + 0.010)),
                lay=Matrix.Rotation(math.pi / 2, 4, 'Z') @ moved((0.0, 0.13 * (d_i * 7 + s_i), 0.0)),
            )
    # Six slender tapered light-oak architectural legs with brushed-brass ferrules resting cleanly on y = 0.
    leg_i = 0
    for lx in (cx - hw + 0.11, cx, cx + hw - 0.11):
        for lz in (cz - hd + 0.065, cz + hd - 0.065):
            wood, wood_fuv, brass = tapered_leg((lx, leg_h, lz), (lx, 0.0, lz), 0.020, 0.013, around=32, u_shift=0.17 * leg_i)
            t.add(wood, 'oak', face_uv=wood_fuv)
            t.add(brass, 'brass')
            leg_i += 1
    return t


def piles():
    """Curated illustrated editorial monographs stacked neatly on the honed-marble coffee table and oak sideboard."""
    t = Thing('piles')
    # Coffee-table monograph stack (centered well inside the 1.22 x 0.62 m marble slab!).
    tx, tz = SEAT['table']
    y_cur = 0.405
    for half, angle, idx in (
        ((0.135, 0.015, 0.168), 1.48, 5),   # bottom: Saul Leiter: Early Color
        ((0.124, 0.014, 0.155), 1.62, 4),   # middle: Kinfolk Home
        ((0.114, 0.012, 0.142), 1.38, 3),   # top: Dieter Rams: Ten Principles for Good Design
    ):
        hx, hy, hz = half
        hardcover(t, moved((tx - 0.02, y_cur + hy, tz + 0.30)) @ turned(angle), hx, hy, hz, idx)
        y_cur += 2 * hy + 0.0006

    # Sideboard monograph stack (resting cleanly on top of the light-oak fluted credenza at y = 0.68).
    y_cur = 0.68
    for half, angle, idx in (
        ((0.132, 0.015, 0.164), 3.04, 7),   # bottom: Magnum Contact Sheets
        ((0.120, 0.013, 0.150), 3.22, 6),   # top: Architectural Digest at 100
    ):
        hx, hy, hz = half
        hardcover(t, moved((0.36, y_cur + hy, 7.70)) @ turned(angle), hx, hy, hz, idx)
        y_cur += 2 * hy + 0.0006
    return t


def knee_brace(t, z, x_wall, y_beam, drop=0.88, reach=0.72, half_w=0.062, thick=0.105, segs=36):
    """A refined curved natural-oak knee-brace with arc-following wood grain UVs (V along grain for oak.webp)."""
    p0 = Vector((x_wall + 0.03, y_beam - drop, z))
    pc = Vector((x_wall + 0.20, y_beam - 0.20, z))
    p1 = Vector((x_wall + reach, y_beam + 0.015, z))
    rings, arc_s = [], [0.0]
    prev = None
    for i in range(segs + 1):
        u = i / segs
        at = (1 - u) ** 2 * p0 + 2 * (1 - u) * u * pc + u ** 2 * p1
        if prev is not None:
            arc_s.append(arc_s[-1] + (at - prev).length)
        prev = at
        tan = (2 * (1 - u) * (pc - p0) + 2 * u * (p1 - pc)).normalized()
        n = Vector((-tan.y, tan.x, 0))
        rings.append((
            Vector((at.x - n.x * thick / 2, at.y - n.y * thick / 2, z - half_w)),
            Vector((at.x - n.x * thick / 2, at.y - n.y * thick / 2, z + half_w)),
            Vector((at.x + n.x * thick / 2, at.y + n.y * thick / 2, z + half_w)),
            Vector((at.x + n.x * thick / 2, at.y + n.y * thick / 2, z - half_w)),
        ))
    for ia, ib, span in ((0, 1, 2 * half_w), (2, 3, 2 * half_w), (1, 2, thick), (3, 0, thick)):
        s_pts, s_faces, s_uv = [], [], []
        for i, ring in enumerate(rings):
            s_pts.append(ring[ia])
            s_pts.append(ring[ib])
            # oak.webp fibres run along V, so put arc length on V!
            s_uv.append((0.0, arc_s[i] * 0.72))
            s_uv.append((span * 0.72, arc_s[i] * 0.72))
        for i in range(segs):
            k = 2 * i
            s_faces.append((k, k + 2, k + 3, k + 1))
        t.add((s_pts, s_faces, True), 'oak', solid=False, uv=s_uv)
    t.add(rbox((0.056, (drop + 0.14) / 2, half_w + 0.004), 0.004, 2), 'oak', moved((x_wall + 0.056, y_beam - drop / 2 + 0.03, z)))


def beams():
    """
    Authentic architectural structural white-oak ceiling beams: substantial chamfered tie beams
    (17.5 cm wide x 20.5 cm deep) landing cleanly onto continuous oak wall-plate header beams on
    BOTH west and east walls, supported by curved knee-braces on the west arch piers and sculpted
    chamfered timber corbel brackets on the east wall.
    """
    t, r = Thing('beams'), ROOM
    beam_h, beam_w = 0.205, 0.175
    for idx, z in enumerate(BEAMS):
        bx1 = CASE['x1'] if idx == 0 else r['x1'] - 0.05
        t.add(
            rbox(((bx1 - r['x0']) / 2, beam_h / 2, beam_w / 2), 0.006, 2),
            'oak',
            moved(((r['x0'] + bx1) / 2, r['high'] - beam_h / 2, z)),
            lay=moved((0.27 * idx, 0.11 * idx, 0.0)),
        )
        # Sculpted chamfered oak corbel bracket supporting each tie beam cleanly against the east wall (never raw sticks!).
        if idx > 0:
            corbel = moved((r['x1'] - 0.16, r['high'] - beam_h - 0.045, z))
            t.add(rbox((0.15, 0.048, beam_w / 2 + 0.006), 0.005, 2), 'oak', corbel, lay=moved((0.33 * idx, 0.0, 0.19)))
            t.add(rbox((0.075, 0.055, beam_w / 2 - 0.006), 0.005, 2), 'oak', moved((r['x1'] - 0.085, r['high'] - beam_h - 0.115, z)), lay=moved((0.51 * idx, 0.0, 0.19)))
    # Continuous perimeter oak wall-plate header beams on BOTH west (above arches) and east walls!
    t.add(rbox((0.070, 0.085, (r['z1'] - r['z0']) / 2), 0.004, 2), 'oak', moved((r['x0'] + 0.070, r['high'] - 0.085, (r['z0'] + r['z1']) / 2)))
    t.add(rbox((0.058, 0.085, (r['z1'] - CASE['corner_z1']) / 2), 0.004, 2), 'oak', moved((r['x1'] - 0.058, r['high'] - 0.085, (CASE['corner_z1'] + r['z1']) / 2)))
    # Curved oak knee-braces descending onto the four piers flanking the three arched windows.
    for z in BEAMS[:4]:
        knee_brace(t, z, r['x0'], r['high'] - beam_h)
    return t


def book(t, place, w, h, d, idx, pages=True):
    """
    A detailed upright book in its own space: w thick along x, h tall along y, d deep along -z
    (spine at z = 0 facing +z). Maps the spine cleanly to one of 48 real titled book spines in
    `spines.webp` (8 cols x 6 rows) and covers/backs to its matching cloth swatch strip.
    """
    idx = idx % 48
    col, row = idx % 8, idx // 8
    cw, ch = 1.0 / 8.0, 1.0 / 6.0
    u0 = col * cw
    u_spine0 = u0 + cw * 0.02
    u_spine1 = u0 + cw * 0.81
    u_swatch = u0 + cw * 0.91
    v_top = 1.0 - row * ch - 0.003
    v_bot = 1.0 - (row + 1) * ch + 0.003
    v_mid = 0.5 * (v_bot + v_top)
    # Book body in matching cloth swatch colour.
    t.add(rbox((w / 2, h / 2, d / 2), 0.0, 1), 'spines', place @ moved((w / 2, h / 2, -d / 2)), uv=(u_swatch, v_mid))
    # Crisp printed spine quad on the visible +z front face!
    sp_pts, sp_faces, _ = quad((0.0, 0.0, 0.0005), (w, 0.0, 0.0005), (w, h, 0.0005), (0.0, h, 0.0005), (0, 0, 1))
    sp_uv = [(u_spine0 + (p.x / max(w, 1e-5)) * (u_spine1 - u_spine0), v_bot + (p.y / max(h, 1e-5)) * (v_top - v_bot)) for p in sp_pts]
    t.add((sp_pts, sp_faces, None), 'spines', place, uv=sp_uv)
    if pages:
        y = h + 0.0006
        t.add(quad((0.003, y, -d + 0.004), (w - 0.003, y, -d + 0.004), (w - 0.003, y, -0.005), (0.003, y, -0.005), (0, 1, 0)), 'pages', place)


def bookcase():
    """Floor-to-ceiling L-corner built-in oak bookcase: lower flush cupboards with brass pulls, 6 shelf rows to the 3.60 m ceiling, and styled books."""
    case, shelved, shelved_e, c = Thing('case'), Thing('shelved'), Thing('shelved_e'), CASE
    x0, x1, deep, base, counter, high, fascia = c['x0'], c['x1'], c['deep'], c['base'], c['counter'], c['high'], c['fascia']
    wide, bay, board, back = x1 - x0, (x1 - x0) / c['bays'], 0.032, 0.012
    top_inner = high - fascia
    # --- North wall built-in bookcase (x = 0.05..4.68, z = 0..0.332, floor to 3.60 m ceiling) ---
    case.add(quad((x0, counter, back), (x1, counter, back), (x1, high, back), (x0, high, back), (0, 0, 1)), 'oak')
    case.add(rbox((wide / 2, 0.04, (base - 0.06) / 2), 0.0, 1), 'black', moved(((x0 + x1) / 2, 0.04, (base - 0.06) / 2)))
    case.add(rbox((wide / 2, (counter - board - 0.08) / 2, (base - 0.02) / 2), 0.0, 1), 'black', moved(((x0 + x1) / 2, (counter - board + 0.08) / 2, (base - 0.02) / 2)))
    for k in range(2 * c['bays']):
        dx_door = x0 + (k + 0.5) * bay / 2
        dy_door = (counter - board + 0.08) / 2
        case.add(
            rbox((bay / 4 - 0.003, (counter - board - 0.08) / 2 - 0.003, 0.010), 0.003, 2),
            'oak',
            moved((dx_door, dy_door, base - 0.010)),
        )
        # Sculpted brushed-brass knob on each lower cabinet door.
        knob_x = dx_door + (0.075 if k % 2 == 0 else -0.075)
        case.add(post(0.0, 0.018, 0.005, 0.001, 20), 'brass', moved((knob_x, counter - board - 0.065, base)) @ Matrix.Rotation(math.pi / 2, 4, 'X'))
        case.add(ball(0.011, 24, 12), 'brass', moved((knob_x, counter - board - 0.065, base + 0.020)))
    case.add(rbox((wide / 2, board / 2, (base + 0.016) / 2), 0.004, 2), 'oak', moved(((x0 + x1) / 2, counter - board / 2, (base + 0.016) / 2)))
    for k in range(c['bays'] + 1):
        x = min(x1 - board / 2, max(x0 + board / 2, x0 + k * bay))
        case.add(rbox((board / 2, (top_inner - counter) / 2, deep / 2), 0.003, 2), 'oak', moved((x, (top_inner + counter) / 2, back + deep / 2)))
    for y in c['rows'][1:]:
        case.add(rbox((wide / 2 - board, board / 2, deep / 2 - 0.004), 0.003, 2), 'oak', moved(((x0 + x1) / 2, y - board / 2, back + deep / 2 - 0.004)))
    # Flush architectural ceiling crown / top fascia uniting the bookcase seamlessly with the 3.60 m ceiling.
    case.add(rbox((wide / 2, fascia / 2, (deep + back) / 2), 0.003, 2), 'oak', moved(((x0 + x1) / 2, high - fascia / 2, (deep + back) / 2)))

    # --- East-wall L-corner return wing (x = 4.668..5.00, z = 0.0..1.20, floor to 3.60 m ceiling) ---
    rx1 = ROOM['x1']
    ez0, ez1 = 0.0, c['corner_z1']
    open_z0 = back + deep  # 0.332 m — butts cleanly against the front of the north bookcase
    ewide = ez1 - open_z0
    # Solid oak corner carcass behind the miter (z = 0..open_z0) + full-height east back panel.
    case.add(quad((rx1 - back, counter, ez0), (rx1 - back, counter, ez1), (rx1 - back, high, ez1), (rx1 - back, high, ez0), (-1, 0, 0)), 'oak')
    # Lower corner cupboard (z = 0..ez1, x = rx1 - base..rx1) with flush oak doors facing -X.
    case.add(rbox(((base - 0.06) / 2, 0.04, ez1 / 2), 0.0, 1), 'black', moved((rx1 - (base - 0.06) / 2, 0.04, ez1 / 2)))
    case.add(rbox(((base - 0.02) / 2, (counter - board - 0.08) / 2, ez1 / 2), 0.0, 1), 'black', moved((rx1 - (base - 0.02) / 2, (counter - board + 0.08) / 2, ez1 / 2)))
    # Two flush oak doors along the exposed lower face (z = base..ez1) with matching brass knobs.
    ed_z0 = base
    ed_w = (ez1 - ed_z0) / 2
    for k in range(2):
        dz_door = ed_z0 + (k + 0.5) * ed_w
        dy_door = (counter - board + 0.08) / 2
        case.add(
            rbox((0.010, (counter - board - 0.08) / 2 - 0.003, ed_w / 2 - 0.003), 0.003, 2),
            'oak',
            moved((rx1 - base + 0.010, dy_door, dz_door)),
        )
        knob_z = dz_door + (0.075 if k == 0 else -0.075)
        case.add(post(0.0, 0.018, 0.005, 0.001, 20), 'brass', moved((rx1 - base, counter - board - 0.065, knob_z)) @ Matrix.Rotation(math.pi / 2, 4, 'Z'))
        case.add(ball(0.011, 24, 12), 'brass', moved((rx1 - base - 0.020, counter - board - 0.065, knob_z)))
    # Matching oak counter ledge mitering into the north counter.
    case.add(rbox(((base + 0.016) / 2, board / 2, ez1 / 2), 0.004, 2), 'oak', moved((rx1 - (base + 0.016) / 2, counter - board / 2, ez1 / 2)))
    # Full-height vertical oak side panels flanking the open corner bay (z = open_z0 and z = ez1).
    for z_side in (open_z0 + board / 2, ez1 - board / 2):
        case.add(rbox((deep / 2, (top_inner - counter) / 2, board / 2), 0.003, 2), 'oak', moved((rx1 - back - deep / 2, (top_inner + counter) / 2, z_side)))
    # Corner filler panel closing the blind corner cleanly (x = x1..rx1, z = 0..open_z0).
    case.add(rbox(((rx1 - x1) / 2, (high - counter) / 2, open_z0 / 2), 0.002, 1), 'oak', moved(((x1 + rx1) / 2, (high + counter) / 2, open_z0 / 2)))
    # 5 upper horizontal shelves + flush ceiling cornice fascia on the east L-return bay.
    for y in c['rows'][1:]:
        case.add(rbox((deep / 2 - 0.004, board / 2, ewide / 2 - board), 0.003, 2), 'oak', moved((rx1 - back - deep / 2 + 0.004, y - board / 2, (open_z0 + ez1) / 2)))
    case.add(rbox(((deep + back) / 2, fascia / 2, ewide / 2), 0.003, 2), 'oak', moved((rx1 - (deep + back) / 2, high - fascia / 2, (open_z0 + ez1) / 2)))

    # --- Curated storytelling books on north wing (`shelved`) and east L-return wing (`shelved_e`) ---
    # Eye-level shelves (Row 2) showcase intentional collections:
    #   Bay 0: Harry Potter I-VII + The Hobbit (0..7)
    #   Bay 1: Steve Jobs & Jony Ive / Apple Design (8..15)
    #   Bay 2: Startups & Entrepreneurship (16..23)
    #   Bay 3: Design, Architecture & Typography (32..39)
    #   Bay 4: Software Craft & Living (40..47)
    curated = {
        (0, 2): list(range(0, 8)),
        (1, 2): list(range(8, 16)),
        (2, 2): list(range(16, 24)),
        (3, 2): list(range(32, 40)),
        (4, 2): list(range(40, 48)),
        (2, 1): list(range(24, 32)),
        (1, 1): list(range(16, 24)),
        (3, 3): list(range(8, 16)),
        (0, 3): list(range(32, 40)),
    }
    nxt = numbers(11)
    flat = Matrix(((0, 1, 0, 0), (-1, 0, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)))
    for b in range(c['bays']):
        for r, y in enumerate(c['rows']):
            left, right = x0 + b * bay + board / 2 + 0.012, x0 + (b + 1) * bay - board / 2 - 0.012
            front = back + deep - 0.03
            clear = (b, r) in SHELF_PLACES.values()
            if (b, r) in curated and not clear:
                series = curated[(b, r)]
                x, used = left + 0.02, 0.0
                for idx in series:
                    # Harry Potter 1-7 get cohesive boxed-series height; other shelves vary naturally.
                    if idx < 7:
                        w, h, d = 0.032 + 0.004 * (idx // 2), 0.245, 0.165
                    else:
                        w, h, d = 0.028 + 0.018 * nxt(), 0.21 + 0.075 * nxt(), 0.145 + 0.045 * nxt()
                    if used + w > (right - left) - 0.04:
                        break
                    book(shelved, moved((x + used, y, front - 0.012 * nxt())), w, h, d, idx)
                    used += w + 0.0012
                # Fill any remaining room in the bay with a complementary horizontal stack of 2-3 books.
                if (right - left) - used > 0.34:
                    at, up = x + used + 0.05, y
                    for _ in range(2 + int(nxt() * 2)):
                        w, h, d = 0.026 + 0.016 * nxt(), 0.22 + 0.04 * nxt(), 0.15 + 0.03 * nxt()
                        book(shelved, moved((at + 0.015 * nxt(), up + w, front - 0.025 * nxt())) @ flat, w, h, d, int(nxt() * 48), pages=False)
                        up += w + 0.0006
                continue
            run = (0.3 if clear else 0.46 + 0.44 * nxt()) * (right - left)
            from_left = nxt() < 0.6
            x, used = (left if from_left else right - run), 0.0
            while True:
                w, h, d = 0.024 + 0.026 * nxt() ** 1.5, 0.20 + 0.095 * nxt(), 0.14 + 0.05 * nxt()
                if used + w > run:
                    break
                book(shelved, moved((x + used, y, front - 0.018 * nxt())), w, h, d, int(nxt() * 48))
                used += w + 0.001
            if not clear and (right - left) - run > 0.34 and nxt() < 0.6:
                at, up = (x + run + 0.05 if from_left else x - 0.05 - 0.26), y
                for _ in range(2 + int(nxt() * 3)):
                    w, h, d = 0.024 + 0.022 * nxt(), 0.21 + 0.05 * nxt(), 0.15 + 0.03 * nxt()
                    book(shelved, moved((at + 0.02 * nxt(), up + w, front - 0.03 * nxt())) @ flat, w, h, d, int(nxt() * 48), pages=False)
                    up += w + 0.0006

    # East-wall L-corner return bay books (facing -X into the room).
    turn_e = turned(-math.pi / 2)
    e_front = rx1 - back - deep + 0.03
    for r, y in enumerate(c['rows']):
        left_z, right_z = open_z0 + board + 0.014, ez1 - board - 0.014
        run = (0.48 + 0.42 * nxt()) * (right_z - left_z)
        from_left = nxt() < 0.55
        z_cur, used = (left_z if from_left else right_z - run), 0.0
        while True:
            w, h, d = 0.024 + 0.026 * nxt() ** 1.5, 0.20 + 0.095 * nxt(), 0.14 + 0.05 * nxt()
            if used + w > run:
                break
            book(shelved_e, moved((e_front + 0.018 * nxt(), y, z_cur + used + w)) @ turn_e, w, h, d, int(nxt() * 48))
            used += w + 0.001
        if (right_z - left_z) - run > 0.26 and nxt() < 0.65:
            at_z, up = (z_cur + run + 0.04 if from_left else z_cur - 0.04 - 0.22), y
            for _ in range(2 + int(nxt() * 3)):
                w, h, d = 0.024 + 0.020 * nxt(), 0.20 + 0.04 * nxt(), 0.14 + 0.03 * nxt()
                book(shelved_e, moved((e_front + 0.03 * nxt(), up + w, at_z + 0.20)) @ turn_e @ flat, w, h, d, int(nxt() * 48), pages=False)
                up += w + 0.0006
    return case, shelved, shelved_e


def toys():
    """Tasteful Scandinavian wooden kids' toys scattered naturally near the desk and Persian rug edge."""
    t = Thing('toys')

    def ring_torus(major_r, tube_r, around=56, segs=24):
        prof = [(major_r + tube_r * math.cos(2 * math.pi * i / segs), tube_r + tube_r * math.sin(2 * math.pi * i / segs)) for i in range(segs + 1)]
        return lathe(prof, around)

    # 1. Montessori wooden stacking-ring tower on the sunlit oak floor between chair and bookcase.
    tx, tz = 1.18, 1.88
    t.add(post(0.0, 0.018, 0.062, 0.005, 56), 'toy_birch', moved((tx, 0.0, tz)))
    t.add(capsule((tx, 0.018, tz), (tx, 0.168, tz), 0.013, 32), 'toy_birch')
    y_ring = 0.018
    for major_r, tube_r, paint in (
        (0.046, 0.0145, 'toy_red'),
        (0.040, 0.0138, 'toy_ochre'),
        (0.034, 0.0132, 'toy_sage'),
        (0.028, 0.0125, 'toy_slate'),
    ):
        t.add(ring_torus(major_r, tube_r), paint, moved((tx, y_ring, tz)))
        y_ring += tube_r * 1.92
    # Top natural birch ring dropped playfully beside the base on the oak floor.
    t.add(ring_torus(0.023, 0.0115), 'toy_birch', moved((1.31, 0.0, 1.98)))

    # 2. Classic matte terracotta-red child's play ball resting on the sunlit oak planks.
    t.add(ball(0.078, 64, 32), 'toy_red', moved((1.39, 0.078, 1.72)))

    # 3. Beveled Scandinavian wooden building blocks & roof prism on the sunlit Persian rug beside the desk.
    t.add(rbox((0.032, 0.032, 0.032), 0.005, 4), 'toy_birch', moved((-0.68, RUG_TOP + 0.032, 4.24)) @ turned(0.28))
    t.add(rbox((0.032, 0.032, 0.032), 0.005, 4), 'toy_sage', moved((-0.60, RUG_TOP + 0.032, 4.21)) @ turned(-0.18))
    # Triangular wooden roof prism resting atop the two base blocks.
    prism_pts = [
        Vector((-0.056, 0.0, -0.028)), Vector((0.056, 0.0, -0.028)), Vector((0.0, 0.052, -0.028)),
        Vector((-0.056, 0.0, 0.028)), Vector((0.056, 0.0, 0.028)), Vector((0.0, 0.052, 0.028)),
    ]
    prism_faces = [(0, 2, 1), (3, 4, 5), (0, 1, 4, 3), (1, 2, 5, 4), (2, 0, 3, 5)]
    t.add((prism_pts, prism_faces, 'angle'), 'toy_red', moved((-0.64, RUG_TOP + 0.064, 4.225)) @ turned(0.06))
    # Scattered single blocks nearby on the rug.
    t.add(rbox((0.028, 0.028, 0.028), 0.004, 4), 'toy_ochre', moved((-0.52, RUG_TOP + 0.028, 4.36)) @ turned(0.72))
    t.add(rbox((0.028, 0.028, 0.052), 0.004, 4), 'toy_slate', moved((-0.80, RUG_TOP + 0.028, 4.34)) @ turned(-0.54))
    t.add(rbox((0.026, 0.026, 0.026), 0.004, 4), 'toy_birch', moved((-0.74, RUG_TOP + 0.026, 4.44)) @ turned(1.12))

    # 4. Sculpted Scandinavian beechwood toy car with turned walnut wheels & brass axles on the rug edge.
    car = moved((-0.34, RUG_TOP, 4.28)) @ turned(0.42)
    t.add(rbox((0.072, 0.020, 0.034), 0.009, 5), 'toy_birch', car @ moved((0.0, 0.036, 0.0)))
    t.add(rbox((0.038, 0.018, 0.030), 0.011, 5), 'toy_birch', car @ moved((-0.006, 0.064, 0.0)))
    wheel_turn = Matrix.Rotation(math.pi / 2, 4, 'X')
    for wx in (-0.042, 0.042):
        t.add(post(-0.044, 0.044, 0.0035, 0.001, 20), 'brass', car @ moved((wx, 0.021, 0.0)) @ wheel_turn)
        for wz in (-0.038, 0.038):
            t.add(post(-0.007, 0.007, 0.021, 0.003, 36), 'walnut', car @ moved((wx, 0.021, wz)) @ wheel_turn)
    return t


def shelf_place(name, dx=0.62, dz=0.16):
    """Where on the bookcase a thing stands: in a bay, on a row, a little out from the wall."""
    b, r = SHELF_PLACES[name]
    return (CASE['x0'] + (b + dx) * (CASE['x1'] - CASE['x0']) / CASE['bays'], CASE['rows'][r], dz)


# What stands among the books: the bay (from the poster's end) and the row (from the cupboards' top).
SHELF_PLACES = {'snapshot': (0, 1), 'elephant': (1, 2), 'camera': (2, 1), 'brass_pot': (0, 0), 'sprig': (3, 1)}

# ---- free models -----------------------------------------------------------------------------
MODELS = {
    'ficus': dict(model='potted_plant_01', at=(PLANT.x, 0, PLANT.z), turn=28, tall=1.54, rough=0.55, fine=1.5, most=60000),
    'windowplant': dict(model='potted_plant_02', at=(-1.36, 0, 6.45), turn=40, tall=1.08, rough=0.55, fine=1.5, most=42000),
    'vase': dict(model='ceramic_vase_01', px=1024, at=(2.78, 0, 7.72), rough=0.3),
    'elephant': dict(model='carved_wooden_elephant', px=1024, at=shelf_place('elephant'), turn=-20, rough=0.6),
    'snapshot': dict(model='standing_picture_frame_01', px=1024, at=shelf_place('snapshot'), turn=75, rough=0.5),
    'camera': dict(model='Camera_01', px=1024, at=shelf_place('camera'), turn=22, tall=0.11, rough=0.4, most=18000),
    'brass_pot': dict(model='brass_vase_04', px=1024, at=shelf_place('brass_pot'), turn=15, tall=0.24, rough=0.3),
    # Single lush broad-leafed tropical potted plant (alocasia/monstera-style) on the desk corner reaching monitor height (~47 cm tall).
    'deskplant': dict(model='potted_plant_02', px=1024, at=tuple(ON_DESK @ Vector((1.17, 0.749, 0.21))), turn=55, tall=0.47, rough=0.48, fine=2.5, most=32000),
    'sprig': dict(model='potted_plant_04', px=512, at=shelf_place('sprig'), turn=120, rough=0.58),
    'palm': dict(model='potted_plant_02', at=(-1.28, 0, 7.35), tall=1.28, rough=0.58, fine=1.0, most=42000),
    'pillows': dict(model='throw_pillows_01', at=(4.58, 0.43, 2.6), turn=90, rough=0.9),
    'jar': dict(model='ceramic_vase_04', px=1024, at=(SEAT['table'][0] + 0.08, 0.405, SEAT['table'][1] - 0.30), rough=0.3),
    'bowl': dict(model='wooden_bowl_01', px=1024, at=(SEAT['table'][0] - 0.05, 0.405, SEAT['table'][1] + 0.02), turn=40, rough=0.48),
    'urn': dict(model='ceramic_vase_02', px=1024, at=(1.75, 0.68, 7.72), rough=0.3),
    'photo': dict(model='standing_picture_frame_02', px=1024, at=(2.24, 0.68, 7.76), turn=290, rough=0.5),
    'bush': dict(model='potted_plant_01', at=(3.64, 0, 7.46), turn=40, rough=0.58, fine=1.0, most=60000),
    'hamper': dict(model='wicker_basket_02', at=(4.55, 0, 5.35), turn=70, tall=0.36, rough=0.8, fine=1.5),
    # Ukulele resting flat on its back on the sunlit oak floor beside the bookcase/slats (zero floating!).
    'ukulele': dict(model='Ukulele_01', px=1024, at=(4.42, 0.0, 1.56), turn=38, lie=True, rough=0.4, fine=2.0),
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
        if name == 'desklamp' and 'light' in material.name.lower():
            PAINT[paint] = dict(colour=(1.0, 0.9, 0.8), rough=0.4, glow=(1.0, 0.68, 0.34), power=24.0, shown=5.0)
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


def fern_border():
    """Delicate ground-level ferns outside the west wall, safely clear of the plaster facade (x <= -4.95)."""
    rnd, out = numbers(23), []
    z = -0.8
    while z < 8.4:
        out.append((-4.95 - 0.60 * rnd(), z, 360 * rnd(), 0.85 + 0.35 * rnd()))
        z += 1.05 + 0.45 * rnd()
    return out


def close_shrubs():
    """Sunlit ground-level garden shrubs rising outside the window sills, safely clear of the west wall."""
    rnd, out = numbers(37), []
    z = -1.6
    while z < 9.6:
        out.append((-6.25 - 1.35 * rnd(), z, 360 * rnd(), 0.76 + 0.30 * rnd()))
        z += 1.80 + 0.45 * rnd()
    return out


def mid_hedge():
    """Lush garden understory sealing the lower-to-mid horizon (x = -7.6 to -10.4) while letting sky light pour through the upper arches."""
    rnd, out = numbers(47), []
    z = -7.0
    while z < 14.5:
        out.append((-7.6 - 2.2 * rnd(), z, 90 + 180 * round(rnd()) + 30 * (rnd() - 0.5), 0.72 + 0.26 * rnd()))
        z += 2.6 + 0.45 * rnd()
    for side, outward in ((-6.5, -1), (13.5, 1)):
        x = -13.0
        while x < -5.8:
            out.append((x, side + outward * (1.4 + 0.8 * rnd()), 180 * round(rnd()) + 24 * (rnd() - 0.5), 0.82 + 0.28 * rnd()))
            x += 3.2 + 0.5 * rnd()
    return out


# Lush, sunlit, ground-level mature backyard right outside the arched windows:
# low ferns & mid shrubs veil the sills and lower horizon cleanly, while airy mature garden trees
# frame the left & right with a sunlit cathedral clearing so golden dappled sunbeams pour straight
# through the arches onto the walnut desk, cognac leather chair, oak floor and poster wall.
PLANTS = {
    'canopy': dict(
        model='jacaranda_tree',
        part=12,
        tall=10.6,
        keep={0: 0.020, 2: 0.030},
        swell={0: 1.7, 2: 4.0},
        squash={1: 0.07},
        sink=0.1,
        thin=(2,),
        rough=0.55,
        casts=10,
        copies=(
            (-16.5, -7.5, 25, 0.96), (-17.5, -1.5, 135, 1.00), (-18.5, 4.0, 245, 0.84), (-18.0, 12.0, 70, 0.92), (-16.0, 16.5, 305, 0.95),
            (-11.5, -11.0, 200, 0.92), (-6.0, -12.0, 95, 0.95), (-11.5, 16.5, 35, 0.90), (-6.0, 17.0, 160, 0.94),
            (-24.0, -11.0, 60, 1.15), (-24.5, -3.5, 325, 1.16), (-24.5, 3.0, 115, 1.05), (-25.0, 11.5, 215, 1.08), (-23.5, 17.0, 15, 1.10),
        ),
    ),
    'hedge': dict(model='searsia_lucida', part=13, tall=2.95, keep={0: 0.22, 1: 0.28, 2: 0.32}, swell={0: 2.15, 1: 2.0}, thin=(0, 1), rough=0.55, casts=10, copies=tuple(mid_hedge())),
    'shrub': dict(model='shrub_02', part=14, tall=2.05, keep={0: 0.72, 1: 0.72}, swell={0: 1.14, 1: 1.14}, thin=(0, 1), rough=0.55, casts=8, copies=tuple(close_shrubs())),
    'tree': dict(
        model='island_tree_01',
        part=10,
        tall=7.4,
        keep={1: 0.12, 2: 0.06},
        swell={1: 1.75},
        sink=0.18,
        thin=(1, 2),
        rough=0.55,
        casts=6,
        copies=(
            (-7.8, -0.5, 25, 0.94),
            (-9.6, 1.8, 145, 0.84),
            (-8.8, 8.2, 255, 0.90),
            (-7.6, 11.2, 75, 0.88),
            (-13.4, 0.2, 195, 1.02),
            (-13.8, 4.6, 315, 0.92),
            (-13.6, 10.6, 110, 0.98),
            (-10.5, -5.0, 40, 0.98),
        ),
    ),
    'ferns': dict(model='fern_02', part=11, tall=0.72, thin=(0,), rough=0.55, copies=tuple(fern_border())),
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
    # Guarantee no outdoor foliage frond can ever poke past the west facade (x = -2.34) into the room.
    pts_room = at[used]  # Blender coords: X=room.x, Y=-room.z, Z=room.y
    rad_xz = float(np.hypot(pts_room[:, 0], pts_room[:, 1]).max())
    safe_copies = []
    for x, z, turn, grow in spec['copies']:
        max_x = x + rad_xz * grow
        if -0.5 < z + rad_xz * grow and z - rad_xz * grow < 8.5 and max_x > -2.42:
            shift = max_x - (-2.42)
            x -= shift
            print(f'ROOM nudged outdoor {name} copy outward by {shift:.2f}m -> x={x:.2f} (z={z:.2f})', flush=True)
        safe_copies.append((x, z, turn, grow))
    spec['copies'] = tuple(safe_copies)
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
    if spec.get('lie'):
        mesh.transform(Matrix.Rotation(-math.pi / 2, 4, 'X'))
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
    things = [*shell(), doors(), ledge(), land(), desk(), *computer(), mug(), books(), keepsakes(), *chair(), rug(), poster(), toys(), christmas_decorations()]
    things += [beams(), framed(), *bookcase(), sofa(), coffee_table(), sideboard(), slats(), *lamps(), piles()]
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
        lamp_at = ON_DESK @ Vector((-0.14, 1.15, 0.28))
        for at, watts, soft in (
            (lamp_at, 12.0, 0.03),
            (PLANT_LAMP + Vector((0.06, 1.66, 0.06)), 18.0, 0.14),
            (Vector(SEAT['reach']) + Vector((0, 0.01, 0)), 22.0, 0.05),
            (Vector((4.36, 0.78, 7.28)), 16.0, 0.20),
        ):
            lamp_ = bpy.data.lights.new('lamp', 'POINT')
            lamp_.shadow_soft_size, lamp_.color = soft, (1.0, 0.62, 0.30)
            held = bpy.data.objects.new('lamp-light', lamp_)
            held.location = to_blender(at)
            scene.collection.objects.link(held)
            self.lamps.append((lamp_, watts))
        # The sky reaches the room through the three arched openings: place a portal across their span.
        opening = bpy.data.lights.new('opening', 'AREA')
        opening.shape, opening.size, opening.size_y = 'RECTANGLE', DOORS['z1'] - DOORS['z0'], DOORS['top'] - DOORS['low']
        opening.cycles.is_portal = True
        door = bpy.data.objects.new('opening', opening)
        door.location = to_blender(Vector((ROOM['x0'] - DEEP / 2, (DOORS['low'] + DOORS['top']) / 2, (DOORS['z0'] + DOORS['z1']) / 2)))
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


def enable_cycles_gpu(scene):
    """Cycles runs reliably on multi-core CPU in headless `-b` mode (Metal stalls without a window server)."""
    scene.cycles.device = 'CPU'
    return False


def render(path, samples):
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    enable_cycles_gpu(scene)
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 8
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.exposure = 0.0
    scene.render.image_settings.file_format = 'PNG'
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


# ---- the light on the surfaces, and the file the page reads ------------------------------------------------

UNLIT = ('screen', 'glows', 'land', *PLANTS)
# What stands out of doors is drawn in the sun's and the sky's own light, not from the pictures:
# the ground-level land and every botanical layer (ferns, shrubs, hedge, close trees, woodland canopy).
OUT = {'land': 3, **{name: spec['part'] for name, spec in PLANTS.items()}}
# How finely light is kept on a thing, by area, against the near walls and the floor. What is
# not named here is kept four times as finely.
FINE = {'shell': 2.2, 'far': 1.8, 'ledge': 0.35, 'beams': 1.4, 'case': 1.2, 'shelved': 0.8, 'shelved_e': 0.8, 'slats': 0.8, 'rug': 4.5, 'framed': 1.2, 'desk': 3.5, 'chair': 4.0, 'seat': 4.5, 'mug': 5.0, 'keepsakes': 6.0, 'toys': 5.0, 'doors': 2.5, 'sofa': 2.5, 'coffee_table': 3.5, 'sideboard': 2.5}
# What keeps its light as one flat picture, and which two of Blender's axes that picture lies along.
FLAT = {'shelved': (0, 2), 'shelved_e': (1, 2), 'slats': (1, 2)}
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
        has_lm = 'light' in mesh.uv_layers
        own = bool(thing.get('own')) or has_lm
        mesh.attributes.new('block', 'INT', 'FACE').data.foreach_set('value', [len(blocks) + 1 if own else 0] * len(mesh.polygons))
        # A model or custom-unwrapped curved mesh keeps its seamless layout as one packed block.
        if has_lm:
            mesh.uv_layers.active = mesh.uv_layers['light']
        else:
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
    bpy.ops.uv.pack_islands(rotate=True, shape_method='AABB', margin_method='FRACTION', margin=0.004)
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
    gpu = enable_cycles_gpu(scene)
    scene.cycles.samples = samples
    scene.cycles.max_bounces = 8
    # OpenImageDenoise & path guiding where supported (CPU supports guiding; GPU uses fast Metal raytracing).
    scene.cycles.use_guiding = not gpu
    target = bpy.data.images.new('light', size, size, alpha=True, float_buffer=True, is_data=True)
    for paint in lit.data.materials:
        # Cycles DIFFUSE bake returns black on Metallic=1 surfaces; zero Metallic during bake so
        # chrome, brushed aluminium and brass record true incoming room irradiance for WebGL sheen.
        bsdf = paint.node_tree.nodes.get('Principled BSDF')
        if bsdf:
            bsdf.inputs['Metallic'].default_value = 0.0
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
        # Clamp indirect fireflies and soften glossy bounces on every pass so baked bounce light
        # never produces bright speckles on plaster walls, ceilings, or upholstery.
        scene.cycles.sample_clamp_indirect = 1.5 if name == 'lamps' else 2.5
        scene.cycles.blur_glossy = 1.0
        # Guiding leaves soft blotches on indirect walls; keep pure unbiased path tracing + denoising.
        scene.cycles.use_guiding = False
        scene.cycles.samples = samples * 3 if name == 'lamps' else (int(samples * 1.4) if name == 'sky' else samples)
        only(lit)
        began = time.time()
        bpy.ops.object.bake(type='DIFFUSE', pass_filter=which, margin=0, use_clear=True, uv_layer='light')
        got = np.empty(size * size * 4, np.float32)
        target.pixels.foreach_get(got)
        is_direct = name in ('sky', 'lamps')
        got = settled(got.reshape(size, size, 4), passes=4 if is_direct else 14, bilateral=is_direct)
        print('ROOM baked', name, 'in', round(time.time() - began), 's, mean', float(got.mean()), flush=True)
        out.append((name, got))
    return out


def settled(got, passes=1, bilateral=False):
    """Suppresses Cycles fireflies, denoises strictly inside each UV island, and dilates into margins."""
    light_ = np.nan_to_num(got[:, :, :3].copy(), nan=0.0, posinf=0.0, neginf=0.0)
    there = (got[:, :, 3] > 0.5).astype(np.float32)
    nbrs = ((0, 1, 2), (0, -1, 2), (1, 0, 2), (-1, 0, 2), (1, 1, 1), (1, -1, 1), (-1, 1, 1), (-1, -1, 1))

    # 1. Remove single-pixel Cycles fireflies before smoothing so they cannot bloom into blotches.
    for _ in range(2):
        n_sum, n_w = np.zeros_like(light_), np.zeros_like(there)
        for dy, dx, k in nbrs:
            w = k * np.roll(there, (dy, dx), (0, 1))
            n_sum += np.roll(light_, (dy, dx), (0, 1)) * w[:, :, None]
            n_w += w
        n_mean = n_sum / np.maximum(n_w, 1e-9)[:, :, None]
        lum = light_.mean(axis=2)
        n_lum = n_mean.mean(axis=2)
        spike = (there > 0) & (n_w >= 3.0) & (lum > 2.1 * n_lum + 0.015)
        light_[spike] = n_mean[spike]

    def around(values, weights):
        total, share = 4.0 * values * weights[:, :, None], 4.0 * weights
        for dy, dx, k in nbrs:
            w = k * np.roll(weights, (dy, dx), (0, 1))
            total += np.roll(values, (dy, dx), (0, 1)) * w[:, :, None]
            share += w
        return total, share

    # 2. Island-masked denoising: bilateral on direct+indirect (keeps contact shadows razor-crisp),
    #    multi-pass binomial Gaussian on pure indirect bounce layers (silky noise-free GI).
    if bilateral:
        for _ in range(passes):
            sigma = 0.16 * np.maximum(light_.mean(axis=2), 0.03) + 0.012
            inv2s2 = 0.5 / (sigma * sigma)
            total, share = 4.0 * light_ * there[:, :, None], 4.0 * there
            for dy, dx, k in nbrs:
                vn = np.roll(light_, (dy, dx), (0, 1))
                wn = np.roll(there, (dy, dx), (0, 1))
                diff2 = np.sum((vn - light_) ** 2, axis=2)
                w = k * wn * np.exp(-diff2 * inv2s2)
                total += vn * w[:, :, None]
                share += w
            light_ = np.where(there[:, :, None] > 0, total / np.maximum(share, 1e-9)[:, :, None], 0.0)
    else:
        for _ in range(passes):
            total, share = around(light_, there)
            light_ = np.where(there[:, :, None] > 0, total / np.maximum(share, 1e-9)[:, :, None], 0.0)

    # 3. Dilate island borders cleanly into UV margins so bilinear sampling never pulls black.
    for _ in range(12):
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
    along += [[ROOM['x1'] - 0.15, 0.45, 0.65], [ROOM['x1'] - 0.15, 1.0, 0.65]]
    desk_ = [list((ON_DESK @ Vector((DESK.x + dx, 0, DESK.z))).xz) + [0.62] for dx in (-0.55, 0.0, 0.55)]
    couch = [[SOFA['x'] - SOFA['deep'] / 2, SOFA['z'] + dz, 0.8] for dz in (-0.9, -0.3, 0.3, 0.9)]
    couch += [[SEAT['table'][0], SEAT['table'][1] + dz, 0.55] for dz in (-0.35, 0.35)]
    couch += [[*SEAT['lamp'], 0.4], [MODELS['hamper']['at'][0], MODELS['hamper']['at'][2], 0.55], [MODELS['bush']['at'][0], MODELS['bush']['at'][2], 0.65]]
    face = lid()
    glass = [face @ Vector((x, y, 0.0046)) for x, y in ((-GLASS['half'], GLASS['low']), (GLASS['half'], GLASS['low']), (GLASS['half'], GLASS['high']), (-GLASS['half'], GLASS['high']))]
    board = [[1.25 + dx, 7.75, 0.6] for dx in (-0.65, 0.0, 0.65)]
    stood = [[spec['at'][0], spec['at'][2], reach] for spec, reach in ((MODELS['palm'], 0.75), (MODELS['windowplant'], 0.65), (MODELS['vase'], 0.45))]
    stood.append([CORNER_LAMP.x, CORNER_LAMP.z, 0.5])
    stood.append([PLANT_LAMP.x, PLANT_LAMP.z, 0.45])
    stood.append([4.36, 7.28, 0.55])
    return dict(
        starLights=STAR_LIGHTS,
        sunStops=list(SUN_STOPS),
        eye=list(EYE),
        turn=math.degrees(TURN),
        chair=[CHAIR.x, CHAIR.z],
        # The display's glass: its corners as someone facing it sees them, from the lower left round to the upper left.
        screen=[[round(k, 5) for k in corner] for corner in glass],
        room=[ROOM['x0'], ROOM['x1'], 0.0, ROOM['high'], ROOM['z0'], ROOM['z1']],
        # The arched windows' outer bounding opening: outer/inner x, sill to arch crown, first to last arch.
        opening=[ROOM['x0'] - DEEP, ROOM['x0'], DOORS['low'], DOORS['top'], DOORS['z0'], DOORS['z1']],
        # What a walker goes round, as circles on the floor: x, z and radius.
        land={key: [list(wave) for wave in value] if key == 'waves' else (list(value) if isinstance(value, tuple) else value) for key, value in LAND.items()},
        # Each plant's part, whether it is tall enough to shade the garden and the room, and its copies: x, y, z, a turn in degrees, and how much larger.
        plants={name: dict(part=spec['part'], shade='keep' in spec, casts=spec.get('casts', len(spec['copies'])), reach=spec['reach'], copies=[[x, round(ground(x, z) - spec.get('sink', 0.0) * grow, 4), z, round(turn, 2), round(grow, 3)] for x, z, turn, grow in spec['copies']]) for name, spec in PLANTS.items()},
        # The garden, for the sun's second picture: covers the lush close foliage and woodland backdrop.
        garden=[-28.0, ROOM['x0'] - DEEP, -1.0, 14.0, -14.0, 20.0],
        # Stone ledge and close garden border right outside the arched windows.
        porch=[ROOM['x0'] - DEEP - 2.4, ROOM['x0'] - DEEP, LEDGE['top'], 1.2, DOORS['z0'] - 0.6, DOORS['z1'] + 0.6],
        avoid=[[CHAIR.x, CHAIR.z, 0.65], [PLANT.x, PLANT.z, 0.85], *desk_, *stood, *along, *couch, *board],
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
        lights = Lights()
        # Render 512x256 equirectangular Cycles IBL reflection probe from center of room BEFORE zeroing Metallic for diffuse bake.
        lights.set(sky=1.6, sun=6.0, sun_toward_=sun_toward(0.42), sun_colour=(1.0, 0.91, 0.80), lamps=0.4)
        scene = bpy.context.scene
        scene.render.engine = 'CYCLES'
        enable_cycles_gpu(scene)
        probe_data = bpy.data.cameras.new('probe')
        probe_data.type, probe_data.panorama_type = 'PANO', 'EQUIRECTANGULAR'
        probe_obj = bpy.data.objects.new('probe', probe_data)
        probe_obj.location = to_blender(Vector((0.15, 1.35, 3.05)))
        probe_obj.rotation_euler = (math.pi / 2, 0.0, 0.0)
        scene.collection.objects.link(probe_obj)
        scene.camera = probe_obj
        scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 512, 256, 100
        scene.cycles.samples, scene.cycles.use_denoising, scene.cycles.max_bounces = 32, True, 8
        scene.view_settings.view_transform, scene.view_settings.exposure = 'AgX', 0.0
        env_png = os.path.join(pictures, 'env.png')
        scene.render.image_settings.file_format, scene.render.filepath = 'PNG', env_png
        bpy.ops.render.render(write_still=True)
        subprocess.run([CWEBP, '-quiet', '-q', '88', '-m', '6', env_png, '-o', os.path.join(pictures, 'env.webp')], check=True)
        os.remove(env_png)
        layers = bake(lit, lights, samples, size)
        sheet_ = os.path.join(pictures, 'light.png')
        scales = write_light(layers, size, sheet_)
        subprocess.run([CWEBP, '-quiet', '-q', '90', '-m', '6', '-sharp_yuv', sheet_, '-o', sheet_[:-4] + '.webp'], check=True)
        # The same sheet at half the size, for a GPU that cannot hold the whole of it.
        subprocess.run([CWEBP, '-quiet', '-q', '90', '-m', '6', '-sharp_yuv', '-resize', str(size), str(size * 2), sheet_, '-o', sheet_[:-4] + '-half.webp'], check=True)
        os.remove(sheet_)
        raw = os.path.join(pictures, 'meshes.bin')
        for name, part in OUT.items():
            made[name].data.attributes.new('part', 'INT', 'FACE').data.foreach_set('value', [part] * len(made[name].data.polygons))
        groups, corners, triangles = export([lit] + [made[name] for name in UNLIT], raw)
        with open(raw, 'rb') as plain, open(raw + '.gz', 'wb') as file:
            file.write(pack(plain.read()))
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
            'Written by scripts/room/room.py; do not edit by hand. public/wrapped/room/meshes.bin.gz holds the meshes, packed by scripts/room/meshfile.py: two counts '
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
        # The pictures and meshes again at a size a phone holds (scripts/room/phone.py).
        if out == SITE:
            subprocess.run([sys.executable, os.path.join(HERE, 'phone.py')], check=True)
    if '--save' in given:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(option('--save', 'room.blend')))


main()
