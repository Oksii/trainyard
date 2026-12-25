"""What stops a player at a place, read from the compiled map.

    python3 tools/probe/stuck.py MAP.bsp "x y z"...

x y z is the player's origin (a demo's position). Lists every brush a standing player's box
touches within REACH units, with its bounds, contents and the direction it blocks.
"""
import struct
import sys

import numpy as np

LOW, HIGH, REACH = np.array((-18, -18, -24.)), np.array((18, 18, 48.)), 14


def main():
    d = open(sys.argv[1], 'rb').read()
    lump = lambda i, t, w: np.frombuffer(d, t, struct.unpack_from('<i', d, 12+8*i)[0]//4, struct.unpack_from('<i', d, 8+8*i)[0]).reshape(-1, w)
    planes, sides, brushes = lump(2, '<f4', 4), lump(9, '<i4', 2), lump(8, '<i4', 3)
    o, n = struct.unpack_from('<ii', d, 16)
    names = [(d[o+72*i:o+72*i+64].split(b'\0')[0].decode(), struct.unpack_from('<ii', d, o+72*i+64)[1]) for i in range(n//72)]
    first, count = struct.unpack_from('<ii', d, struct.unpack_from('<i', d, 8+8*7)[0]+32)
    for place in sys.argv[2:]:
        p = np.array([float(x) for x in place.split()])
        print('##', place)
        for k in range(first, first+count):
            a, m, s = brushes[k]
            name, contents = names[s]
            if not contents & 0x10001:          # solid, player clip
                continue
            q = planes[sides[a:a+m, 0]]
            # How far outside each face the nearest corner of the box is.
            gap = (np.where(q[:, :3] > 0, p+LOW, p+HIGH)*q[:, :3]).sum(1)-q[:, 3]
            if gap.max() < REACH:
                w = int(gap.argmax())
                box = [round(float(v)) for v in (-q[0, 3], q[1, 3], -q[2, 3], q[3, 3], -q[4, 3], q[5, 3])]
                print(f'  {gap.max():6.1f} off, face n{np.round(q[w, :3], 2)}  x{box[0]}..{box[1]} y{box[2]}..{box[3]} z{box[4]}..{box[5]}  '
                      f'{sorted({names[t][0].replace("textures/", "") for t in sides[a:a+m, 1]})[:3]}')


if __name__ == '__main__':
    main()
