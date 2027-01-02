"""A level's file as its differences from another set's of the same size (tools/mkdisc.py --patch, saturn/os.cpp patchFile).

Remaster's PKD is Remix's but for some hundred bytes, its colour tables' places and the like. The disc has Remix's once, for
both, and these differences in a small file beside Remaster's name for it. All big-endian:

    u32  the file's bytes
    then, till both are 0:  u16 halfwords that stay, u16 halfwords that follow here in place of the next
"""
import struct

import numpy as np

# The differences of NAME.PKD are in NAME.PKP
PATCHES = {"PKD": "PKP", "MSH": "MSP"}
JOIN = 2        # a gap this short costs no more than a new entry


def make(base, new):
    """new as its differences from base, or None: another size, or not worth it."""
    if len(base) != len(new) or len(new) % 2:
        return None
    a, b = np.frombuffer(base, ">u2"), np.frombuffer(new, ">u2")
    at = np.flatnonzero(a != b)
    out, done = bytearray(struct.pack(">I", len(new))), 0
    if len(at):
        cuts = np.flatnonzero(np.diff(at) > JOIN + 1)
        for first, last in zip(at[np.r_[0, cuts + 1]].tolist(), at[np.r_[cuts, len(at) - 1]].tolist()):
            while first - done > 0xFFFF:
                out += struct.pack(">HH", 0xFFFF, 0)
                done += 0xFFFF
            while done <= last:
                n = min(last + 1 - first, 0xFFFF)
                out += struct.pack(">HH", first - done, n) + new[2 * first:2 * (first + n)]
                done = first = first + n
    out += bytes(4)
    assert apply(base, out) == new
    return bytes(out) if len(out) < len(new) // 2 else None


def apply(base, patch):
    """What the game does (saturn/os.cpp patchFile)."""
    out, at, p = bytearray(base), 0, 4
    assert struct.unpack_from(">I", patch)[0] == len(base)
    while True:
        keep, n = struct.unpack_from(">HH", patch, p)
        p += 4
        if not keep and not n:
            return bytes(out)
        at += 2 * keep
        out[at:at + 2 * n] = patch[p:p + 2 * n]
        at, p = at + 2 * n, p + 2 * n
