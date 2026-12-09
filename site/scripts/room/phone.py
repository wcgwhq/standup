# The room's pictures for a phone: every picture in public/wrapped/room wider or taller than
# 512 pixels, again at 512 pixels on its longer side, in public/wrapped/room/phone. Their names
# go in src/data/wrapped-room.json as `phone`, and a phone loads those copies instead
# (src/lib/wrapped-room.ts). The sheet of light makes its own half when it is baked.
#
#   python3 scripts/room/phone.py
#
# scripts/room/room.py runs it at the end of every bake. It needs cwebp.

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


def main():
    if os.path.isdir(PHONE):
        shutil.rmtree(PHONE)
    os.makedirs(PHONE)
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
    with open(DATA) as file:
        room = json.load(file)
    room['phone'] = made
    with open(DATA, 'w') as file:
        json.dump(room, file, indent=1)
        file.write('\n')
    print('PHONE wrote', len(made), 'pictures', flush=True)


if __name__ == '__main__':
    main()
