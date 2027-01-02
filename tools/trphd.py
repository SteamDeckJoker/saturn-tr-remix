"""Read the PC Tomb Raider's level files (.PHD, and the expansion Unfinished Business', .TUB or .PHD): rooms, objects,
textures, items, sounds. For the expansion's levels, which neither the Saturn nor the PlayStation had.

usage: python tools/trphd.py <file> ...   (prints a summary of each)
"""
import struct
import sys

import numpy as np


class Level:
    pass


class Room:
    pass


def load(path, palette_first=None):
    """The level. palette_first: the palette before the cameras, as the expansion's own files have it; None: found out."""
    data = open(path, "rb").read()
    if palette_first is None:
        try:
            return parse(data, False)
        except (ValueError, struct.error, IndexError):
            return parse(data, True)
    return parse(data, palette_first)


def parse(data, palette_first):
    pos = 0

    def get(fmt):
        nonlocal pos
        v = struct.unpack_from("<" + fmt, data, pos)
        pos += struct.calcsize("<" + fmt)
        return v

    def one(fmt):
        return get(fmt)[0]

    def table(fmt, count=None):
        nonlocal pos
        n = one("I") if count is None else count
        size = struct.calcsize("<" + fmt)
        if pos + n * size > len(data):
            raise ValueError(f"{n} records of {size} bytes at {pos:#x} run past the file")
        v = list(struct.iter_unpack("<" + fmt, data[pos:pos + n * size]))
        pos += n * size
        return v

    def words(fmt, count=None):
        return [v[0] for v in table(fmt, count)]

    lvl = Level()
    if one("I") != 32:
        raise ValueError("not a Tomb Raider 1 level")
    n = one("I")
    lvl.tiles = np.frombuffer(data, np.uint8, n * 65536, pos).reshape(n, 256, 256)
    pos += n * 65536
    get("I")
    lvl.rooms = []
    for index in range(one("H")):
        r = Room()
        r.index = index
        r.x, r.z, r.y_bottom, r.y_top = get("4i")
        size = one("I")
        start = pos
        r.vertices = table("hhhh", one("H"))          # x, y, z, light: 0 bright, 8191 dark
        r.quads = table("5H", one("H"))
        r.triangles = table("4H", one("H"))
        r.sprites = table("2H", one("H"))
        if pos != start + size * 2:
            raise ValueError(f"room {index}: {pos - start} bytes of mesh, {size * 2} told")
        r.portals = [(v[0], v[1:4], [v[4 + 3 * i:7 + 3 * i] for i in range(4)]) for v in table("H15h", one("H"))]
        r.z_sectors, r.x_sectors = get("2H")
        r.sectors = table("HHBbBb", r.z_sectors * r.x_sectors)
        r.ambient = one("h")
        r.lights = [dict(x=x, y=y, z=z, intensity=i, radius=f) for x, y, z, i, f in table("iiihI", one("H"))]
        r.static_meshes = [dict(x=x, y=y, z=z, rotation=rot, intensity=i, mesh_id=m)
                           for x, y, z, rot, i, m in table("iiiHHH", one("H"))]
        r.alternate, r.flags = one("h"), one("H")
        lvl.rooms.append(r)
    lvl.floors = words("H")
    n = one("I")
    lvl.mesh_data = data[pos:pos + n * 2]
    pos += n * 2
    lvl.mesh_offsets = words("I")
    lvl.anims = [dict(frame_offset=a[0], frame_rate=a[1], frame_size=a[2], state=a[3], speed=a[4], accel=a[5],
                      frame_begin=a[6], frame_end=a[7], next_anim=a[8], next_frame=a[9], states_count=a[10],
                      states_start=a[11], commands_count=a[12], commands_start=a[13]) for a in table("IBBHii8H")]
    lvl.states = table("3H")
    lvl.ranges = table("4H")
    lvl.commands = words("h")
    lvl.nodes = words("i")
    lvl.frames = words("H")
    lvl.models = [dict(type=m[0], count=m[1], start=m[2], node=m[3], frame=m[4], anim=m[5]) for m in table("IHHIIH")]
    lvl.static_meshes = [dict(id=s[0], mesh=s[1], vbox=s[2:8], cbox=s[8:14], flags=s[14]) for s in table("IH12hH")]
    lvl.object_textures = [dict(attribute=t[0], tile=t[1] & 0x7FFF, corners=[(t[2 + 2 * i], t[3 + 2 * i]) for i in range(4)])
                           for t in table("2H8H")]
    lvl.sprite_textures = [dict(tile=s[0], x=s[1], y=s[2], w=s[3], h=s[4], l=s[5], t=s[6], r=s[7], b=s[8])
                           for s in table("HBBHH4h")]
    lvl.sprite_sequences = table("ihH")
    if palette_first:
        palette(lvl, words("3s", 256))
    lvl.cameras = table("iiihH")
    lvl.sound_sources = table("iiiHH")
    lvl.boxes = table("iiiihH")
    lvl.overlaps = words("H")
    n = len(lvl.boxes)
    lvl.zones = {(tag, flipped): words("H", n) for flipped in (False, True) for tag in ("GND_ZONE", "GND_ZON2", "FLY_ZONE")}
    lvl.anim_textures = words("H")
    lvl.items = [dict(type=i[0], room=i[1], x=i[2], y=i[3], z=i[4], rotation=i[5], intensity=i[6], flags=i[7])
                 for i in table("HHiiihhH")]
    pos += 32 * 256
    if not palette_first:
        palette(lvl, words("3s", 256))
    lvl.camera_frames = table("8h", one("H"))
    n = one("H")
    pos += n
    lvl.sound_map = words("h", 256)
    lvl.sound_infos = table("4H")
    n = one("I")
    samples = data[pos:pos + n]
    pos += n
    starts = words("I")
    lvl.samples = [samples[a:b] for a, b in zip(starts, starts[1:] + [n])]
    if pos != len(data):
        raise ValueError(f"{len(data) - pos} bytes left over")
    return lvl


def palette(lvl, entries):
    """256 colours, 6 bits a channel in the file, here 0..255"""
    p = np.frombuffer(b"".join(entries), np.uint8).reshape(256, 3).astype(int)
    if p.max() > 63:
        raise ValueError("no palette there")
    lvl.palette = p * 255 // 63


def main():
    for path in sys.argv[1:]:
        lvl = load(path)
        print(f"{path}: {len(lvl.rooms)} rooms, {sum(len(r.vertices) for r in lvl.rooms)} vertices, "
              f"{sum(len(r.quads) for r in lvl.rooms)} quads, {sum(len(r.triangles) for r in lvl.rooms)} triangles, "
              f"{sum(len(r.sectors) for r in lvl.rooms)} sectors, {len(lvl.floors)} floor words, {len(lvl.boxes)} boxes, "
              f"{len(lvl.overlaps)} overlaps, {len(lvl.items)} items, {len(lvl.models)} models, "
              f"{len(lvl.static_meshes)} statics, {len(lvl.mesh_offsets)} meshes, {len(lvl.anims)} anims, "
              f"{len(lvl.frames)} frame words, {len(lvl.object_textures)} textures, {len(lvl.tiles)} tiles, "
              f"{len({q[4] for r in lvl.rooms for q in r.quads} | {t[3] for r in lvl.rooms for t in r.triangles})} room textures, "
              f"{len(lvl.samples)} samples")


if __name__ == "__main__":
    main()
