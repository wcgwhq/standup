# How the room's meshes are written for the web: public/wrapped/room/meshes.bin.gz, and the
# phone's copy. room.py and phone.py work on them plain: two counts (corners, indices), 28 bytes
# a corner (place: 3 floats, facing: 4 bytes, paint: 2 floats, light: 2 shorts), then the
# triangles, 4 bytes an index. `pack` writes the same numbers in a way gzip can do more with:
#
#   - corners are numbered in the order the triangles first use them, and an index is how far back
#     from the newest corner it looks (0 is a corner not seen before);
#   - places and paint are whole steps of 0.00001, which is what room.py rounds them to;
#   - a corner's number is the step from the same number of the corner before, as 0, -1, 1, -2, 2...
#   - the numbers come one kind at a time, and of each kind the lowest byte of all of them first.
#
# `unpack` undoes it here, and src/lib/room-meshes.ts in the browser. Keep the three alike.

import array
import gzip
import struct

CORNER = 28
FINE = 100000
# A corner's numbers, in the order they are written: where each is, its kind, and its bytes.
NUMBERS = [(0, 'f', 4), (4, 'f', 4), (8, 'f', 4), (16, 'f', 4), (20, 'f', 4),
           (12, 'b', 1), (13, 'b', 1), (14, 'b', 1), (24, 'H', 2), (26, 'H', 2)]


def planes(numbers, width):
    plain = array.array('I', numbers).tobytes()
    return b''.join(plain[k::4] for k in range(width))


def joined(data, at, count, width):
    plain = bytearray(count * 4)
    for k in range(width):
        plain[k::4] = data[at + k * count:at + (k + 1) * count]
    return array.array('I', bytes(plain))


def pack(plain):
    corners, _ = struct.unpack_from('<II', plain, 0)
    body = plain[8:8 + corners * CORNER]
    triangles = array.array('I', plain[8 + corners * CORNER:])
    numbered, back = {}, []
    for corner in triangles:
        newest = len(numbered)
        back.append(newest - numbered.setdefault(corner, newest))
    out = [struct.pack('<II', len(numbered), len(triangles))]
    for at, kind, width in NUMBERS:
        column = bytearray(corners * width)
        for k in range(width):
            column[k::width] = body[at + k::CORNER]
        numbers = array.array(kind, bytes(column))
        half, last, steps = 1 << (width * 8 - 1), 0, []
        for corner in numbered:
            number = round(numbers[corner] * FINE) if kind == 'f' else numbers[corner]
            step = (number - last + half) % (2 * half) - half
            steps.append(2 * step if step >= 0 else -2 * step - 1)
            last = number
        out.append(planes(steps, width))
    out.append(planes(back, 4))
    return gzip.compress(b''.join(out), 9, mtime=0)


def unpack(packed):
    data = gzip.decompress(packed)
    corners, indices = struct.unpack_from('<II', data, 0)
    body, at = bytearray(corners * CORNER), 8
    for place, kind, width in NUMBERS:
        half, last, numbers = 1 << (width * 8 - 1), 0, array.array(kind)
        for step in joined(data, at, corners, width):
            last += step >> 1 if step % 2 == 0 else -(step >> 1) - 1
            if kind == 'b':
                last = (last + half) % (2 * half) - half
            elif kind == 'H':
                last %= 2 * half
            numbers.append(last / FINE if kind == 'f' else last)
        at += corners * width
        plain = numbers.tobytes()
        for k in range(width):
            body[place + k::CORNER] = plain[k::width]
    newest, triangles = 0, array.array('I')
    for back in joined(data, at, indices, 4):
        triangles.append(newest - back)
        newest += back == 0
    return data[:8] + bytes(body) + triangles.tobytes()
