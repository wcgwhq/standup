# The room for a phone, in public/wrapped/room/phone, which a phone loads in place of the rest
# (src/lib/wrapped-room.ts):
#
#   *.webp       every picture in public/wrapped/room wider or taller than 512 pixels, again at
#                512 pixels on its longer side. The sheet of light makes its own half when it is baked.
#   room.bin.gz  the meshes, with the garden's plants in fewer leaves: of each plant's clusters of
#                leaves LEAVES are kept, each made larger by as much as the others leave bare.
#
# First, of the pictures in public/wrapped/room that are the same, it keeps one.
#
# What it made goes in src/data/wrapped-room.json as `phone`: the pictures, and the groups of the
# phone's meshes, which begin and end in other places than the whole room's.
#
#   python3 scripts/room/phone.py
#
# scripts/room/room.py runs it at the end of every bake. It needs cwebp.

import array
import gzip
import hashlib
import json
import os
import shutil
import struct
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.dirname(os.path.dirname(HERE))
ROOM = os.path.join(SITE, 'public', 'wrapped', 'room')
PHONE = os.path.join(ROOM, 'phone')
DATA = os.path.join(SITE, 'src', 'data', 'wrapped-room.json')
CWEBP = shutil.which('cwebp') or '/opt/homebrew/bin/cwebp'
LARGEST = 512
LEAVES = 0.4
CORNER = 28  # bytes: place (3 floats), facing (4 bytes), paint (2 floats), light (2 shorts)


def size(path):
    """A WebP picture's width and height, read from its header."""
    with open(path, 'rb') as file:
        head = file.read(30)
    kind = head[12:16]
    if kind == b'VP8 ':
        width, height = struct.unpack('<HH', head[26:30])
        return width & 0x3FFF, height & 0x3FFF
    if kind == b'VP8L':
        bits = int.from_bytes(head[21:25], 'little')
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    return int.from_bytes(head[24:27], 'little') + 1, int.from_bytes(head[27:30], 'little') + 1


def once(room):
    """Models from one scan come with the same photographs: keep one file of each, for all that wear it.
    The page cuts a thin paint's leaves out of its photograph, so a thin paint shares with thin ones alone."""
    first, spare = {}, set()
    for paint in room['paints'].values():
        for key in ('picture', 'relief'):
            name = paint.get(key)
            if not name or name == 'poster':
                continue
            with open(os.path.join(SITE, 'public', 'wrapped', name), 'rb') as file:
                same = (hashlib.sha256(file.read()).digest(), key, paint.get('thin'), paint.get('wrap'))
            paint[key] = first.setdefault(same, name)
            if paint[key] != name:
                spare.add(name)
    worn = {paint.get(key) for paint in room['paints'].values() for key in ('picture', 'relief')}
    for name in spare - worn:
        os.remove(os.path.join(SITE, 'public', 'wrapped', name))


def pictures():
    made = []
    for name in sorted(os.listdir(ROOM)):
        # The sheet of light has its own half, made from the bake rather than from the picture.
        if not name.endswith('.webp') or name.startswith('light'):
            continue
        width, height = size(os.path.join(ROOM, name))
        if max(width, height) <= LARGEST:
            continue
        scale = LARGEST / max(width, height)
        subprocess.run(
            [CWEBP, '-quiet', '-q', '90', '-m', '6', '-sharp_yuv', '-resize', str(round(width * scale)),
             str(round(height * scale)), os.path.join(ROOM, name), '-o', os.path.join(PHONE, name)],
            check=True,
        )
        made.append('room/' + name)
    return made


def clusters(triangles):
    """The triangles in groups that share corners (a leaf, a sprig), in the order they first appear."""
    parent = {}

    def root(corner):
        while parent.setdefault(corner, corner) != corner:
            parent[corner] = parent[parent[corner]]
            corner = parent[corner]
        return corner

    for a, b, c in triangles:
        parent[root(b)] = root(a)
        parent[root(c)] = root(a)
    found = {}
    for triangle in triangles:
        found.setdefault(root(triangle[0]), []).append(triangle)
    return list(found.values())


def meshes(room):
    raw = gzip.decompress(open(os.path.join(ROOM, 'room.bin.gz'), 'rb').read())
    corners, indices = struct.unpack_from('<II', raw, 0)
    body = raw[8:8 + corners * CORNER]
    every = array.array('I')
    every.frombytes(raw[8 + corners * CORNER:8 + corners * CORNER + indices * 4])
    kept, order, groups = bytearray(), array.array('I'), []
    for group in room['groups']:
        triangles = [tuple(every[i:i + 3]) for i in range(group['first'], group['first'] + group['count'], 3)]
        about = {}
        if group['part'] >= 10 and room['paints'][group['paint']].get('thin'):
            # Every cluster whose turn comes up, spread evenly along the plant; each grows about
            # its own middle so that the plant covers as much as before.
            chosen = [cluster for k, cluster in enumerate(clusters(triangles)) if (k * 0.6180339887) % 1 < LEAVES]
            triangles = [triangle for cluster in chosen for triangle in cluster]
            for cluster in chosen:
                own = {corner for triangle in cluster for corner in triangle}
                places = [struct.unpack_from('<3f', body, corner * CORNER) for corner in own]
                middle = [sum(axis) / len(places) for axis in zip(*places)]
                for corner in own:
                    about[corner] = middle
        grow = LEAVES ** -0.5
        renumbered = {}
        first = len(order)
        for triangle in triangles:
            for corner in triangle:
                if corner not in renumbered:
                    renumbered[corner] = len(kept) // CORNER
                    data = bytearray(body[corner * CORNER:(corner + 1) * CORNER])
                    if corner in about:
                        place = struct.unpack_from('<3f', data, 0)
                        middle = about[corner]
                        struct.pack_into('<3f', data, 0, *(m + (p - m) * grow for p, m in zip(place, middle)))
                    kept += data
                order.append(renumbered[corner])
        groups.append(dict(group, first=first, count=len(order) - first))
    head = struct.pack('<II', len(kept) // CORNER, len(order))
    with open(os.path.join(PHONE, 'room.bin.gz'), 'wb') as file:
        file.write(gzip.compress(head + bytes(kept) + order.tobytes(), 9, mtime=0))
    return groups, len(order) // 3


def main():
    if os.path.isdir(PHONE):
        shutil.rmtree(PHONE)
    os.makedirs(PHONE)
    with open(DATA) as file:
        room = json.load(file)
    once(room)
    made = pictures()
    groups, triangles = meshes(room)
    room['phone'] = dict(pictures=made, groups=groups)
    with open(DATA, 'w') as file:
        json.dump(room, file, indent=1)
        file.write('\n')
    print('PHONE wrote', len(made), 'pictures and', triangles, 'triangles', flush=True)


if __name__ == '__main__':
    main()
