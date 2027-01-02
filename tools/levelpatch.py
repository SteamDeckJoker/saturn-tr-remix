"""A level's file as its differences from another set's (tools/mkdisc.py --patch, saturn/os.cpp loadPatched).

Remaster's PKD is Remix's but for some hundred bytes, its colour tables' places and the like, and what its creatures'
shorter meshes move towards the start. The disc has Remix's once, for both, and these differences in a small file beside
Remaster's name for it. All big-endian:

    u32  the base file's bytes
    u32  the file's own
    then, till both are 0:  u16 halfwords of the base that stay, u16 n:
        below 0x8000    so many halfwords follow here in place of the base's next
        else            n's low 15 bits, signed: so many of the base's halfwords are left out (negative: gone back over)

The game makes the file in the base's place, so the base is never read at a place already written.
"""
import bisect
import struct

import numpy as np

# The differences of NAME.PKD are in NAME.PKP
PATCHES = {"PKD": "PKP", "MSH": "MSP"}
JOIN = 4        # as many halfwords the same end a difference
KEY = 8         # ... and as many anywhere else in the base are where it goes on
REACH = 0x3FFF


def make(base, new):
    """new as its differences from base, or None: longer, or not worth it."""
    if len(base) < len(new) or len(new) % 2 or len(base) % 2:
        return None
    a, b = (np.frombuffer(f, ">u2").astype(np.int32) for f in (base, new))
    places = {}
    for i in range(len(a) - KEY + 1):
        places.setdefault(base[2 * i:2 * (i + KEY)], []).append(i)
    out = bytearray(struct.pack(">2I", len(base), len(new)))

    def entry(keep, n, data=b""):
        while keep > 0xFFFF:
            out.extend(struct.pack(">2H", 0xFFFF, 0))
            keep -= 0xFFFF
        if keep or n:
            out.extend(struct.pack(">2H", keep, n) + data)

    at, shift, differ = 0, 0, np.flatnonzero(a[:len(b)] != b)
    while True:
        k = np.searchsorted(differ, at)
        end = int(differ[k]) if k < len(differ) else min(len(b), len(a) - shift)
        keep, at = end - at, end
        if at == len(b):
            entry(keep, 0)
            break
        first, move = at, 0
        while at < len(b):
            same = 2 * (at + shift)
            if base[same:same + 2 * JOIN] == new[2 * at:2 * (at + JOIN)]:
                break
            there = places.get(new[2 * at:2 * (at + KEY)])
            if there:
                i = bisect.bisect_left(there, at + shift)
                near = [p for p in there[max(i - 1, 0):i + 1] if p >= at and abs(p - at - shift) <= REACH]
                if near:
                    move = min(near, key=lambda p: abs(p - at - shift)) - at - shift
                    break
            at += 1
            if at - first == 0x7FFF:
                break
        entry(keep, at - first, new[2 * first:2 * at])
        if move:
            entry(0, 0x8000 | move & 0x7FFF)
            shift += move
            n = min(len(b), len(a) - shift)
            differ = np.flatnonzero(a[shift:shift + n] != b[:n])
    out += bytes(4)
    assert apply(base, out) == new
    return bytes(out) if len(out) < len(new) // 2 else None


def apply(base, patch):
    """What the game does (saturn/os.cpp loadPatched)."""
    out, p = bytearray(base), 8
    size, own = struct.unpack_from(">2I", patch)
    assert size == len(base)
    frm = to = 0
    while True:
        keep, n = struct.unpack_from(">HH", patch, p)
        p += 4
        if not keep and not n:
            assert to == own
            return bytes(out[:own])
        out[to:to + 2 * keep] = out[frm:frm + 2 * keep]
        frm, to = frm + 2 * keep, to + 2 * keep
        if n & 0x8000:
            frm += 2 * (((n & 0x7FFF) ^ 0x4000) - 0x4000)
        else:
            out[to:to + 2 * n] = patch[p:p + 2 * n]
            frm, to, p = frm + 2 * n, to + 2 * n, p + 2 * n
        assert frm >= to
