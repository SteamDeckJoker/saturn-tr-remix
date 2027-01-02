"""The levels of the PC's expansion Unfinished Business as the Saturn's and the PlayStation's discs would hold them, which
never had them: <LEVEL>.SAT, .SAD, .SPR and .SND (tools/trsat.py), and <LEVEL>.PSX (tools/trpsx.py), for the packer.

Each of the four was made from a level of the game, with its objects unchanged (the same models, meshes, animations,
statics, sprites and sounds: DONORS), so all of those are the donor's own files, the Saturn's and the PlayStation's. The
rooms, what is in them and their light are the expansion's, from the PC's level. A room texture that any of the game's
levels has on the PC too is the Saturn's and the PlayStation's own picture of it, found by the faces that have it in the
level; one of the expansion's own is the PC's picture in 16 colours, moved to the colours each console's pictures have
beside the PC's (fitted over all the pictures they share).

usage: python tools/unfinished.py <PC levels dir> <expansion dir> <DATA dir> <PSXDATA dir> <out dir> [<LEVEL> ...]
       (writes <out dir>/DATA and <out dir>/PSXDATA; the PC's levels are the game's 15, in order, .PHD)
"""
import collections
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import texart  # noqa: E402
import trpsx  # noqa: E402
import trphd  # noqa: E402
import trsat  # noqa: E402

# level: (its place in the expansion, the level of the game its objects are)
DONORS = {"EGYPT": (1, "LEVEL8A"), "CAT": (2, "LEVEL8A"), "END": (3, "LEVEL10B"), "END2": (4, "LEVEL10B")}
GAME = ["GYM", "LEVEL1", "LEVEL2", "LEVEL3A", "LEVEL3B", "LEVEL4", "LEVEL5", "LEVEL6", "LEVEL7A", "LEVEL7B",
        "LEVEL8A", "LEVEL8B", "LEVEL8C", "LEVEL10A", "LEVEL10B", "LEVEL10C"]
# the pictures of a level's rooms this near another (the mean of 31 a channel) are drawn as that one (alike)
ALIKE = {"CAT": 3.0, "EGYPT": 1.2, "END": 1.0}
ROOM_TEXTURES = 288         # at most: renderer/frame.h MAX_ROOM_TEXTURES
CRYSTAL_SPRITES = 231       # the room sprites' sequence
# the save crystals, which the PC's levels have none of (it saves anywhere): room, x, y, z, each on a flat sector with no
# trigger, by a wall or a corner where it bars no way
CRYSTALS = {
    "EGYPT": [(90, 49664, -2304, 12800), (25, 50688, -7680, 8704), (18, 86528, -1280, 10752), (33, 80384, -3840, 45568),
              (74, 89600, -2560, 73216)],
    "CAT": [(7, 72192, -1024, 54784), (32, 53760, -5888, 55808), (17, 56832, -5888, 72192), (60, 43520, -5888, 40448),
            (82, 43520, -5376, 88576), (64, 38400, -5888, 56832)],
    "END": [(13, 51712, -26368, 50688), (12, 47616, -14336, 48640), (25, 34304, -16896, 65024), (62, 52736, -3584, 49664)],
    "END2": [(43, 56832, 8192, 32256), (8, 67072, 7936, 39424), (9, 41472, 11264, 44544)],
}
CRYSTAL = 83                # the item's type
SATURN_WIDTH = {16: 32, 48: 64}     # the Saturn holds textures this wide drawn out to the next width it uses


def numbered(folder, number):
    (name,) = [n for n in os.listdir(folder) if n.startswith(f"{number:02d}") and n.upper().endswith((".PHD", ".TUB"))]
    return trphd.load(os.path.join(folder, name))


def corners(lvl, tex, n):
    """The n corners of a PC object texture, (x, y) texels."""
    return [(u >> 8, v >> 8) for u, v in lvl.object_textures[tex]["corners"][:n]]


def upright(points):
    """How many places on from its first the top left corner is, if they go round as a texture does; None: mirrored."""
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    box = [(min(xs), min(ys)), (max(xs), min(ys)), (max(xs), max(ys)), (min(xs), max(ys))]
    for k in range(4):
        if [points[(i + k) % 4] for i in range(4)] == box:
            return k
    return None


def picture(lvl, tex, n):
    """The PC's picture in a texture's box, colours 0..255, and where it is see-through (colour 0 of a face that may)."""
    points, t = corners(lvl, tex, n), lvl.object_textures[tex]
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    texels = lvl.tiles[t["tile"], min(ys):max(ys) + 1, min(xs):max(xs) + 1]
    clear = (texels == 0) if t["attribute"] == 1 else np.zeros(texels.shape, bool)
    return lvl.palette[texels], clear


def key_of(rgb, clear):
    return rgb.shape, rgb.astype(np.uint8).tobytes(), clear.tobytes()


def drawn_out(a, w, h):
    """A picture at another size, its texels repeated."""
    return a[np.arange(h) * a.shape[0] // h][:, np.arange(w) * a.shape[1] // w]


class Library:
    """The pictures the game's levels have on the PC, each with its Saturn and its PlayStation one."""

    def __init__(self, pc_dir, data_dir, psx_dir, wanted):
        """wanted: the keys looked for (the others serve to fit the colours alone)"""
        self.saturn, self.playstation = {}, {}
        pairs = {"saturn": ([], []), "playstation": ([], [])}
        for number, name in enumerate(GAME):
            pc, sat, psx = numbered(pc_dir, number), trsat.load(data_dir, name), trpsx.load(psx_dir, name)
            ours, theirs = {}, {}
            for a, b, c in zip(pc.rooms, sat.rooms, psx.rooms):
                for faces, sats, psxs, n in ((a.quads, b.quads, c.quads, 4), (a.triangles, b.triangles, c.triangles, 3)):
                    def places(room, face):
                        return tuple(room.vertices[i][:3] for i in face[:n])
                    at = {frozenset(places(b, f)): f for f in sats}
                    ps = {places(c, f): f for f in psxs}
                    for f in faces:
                        g, h = at.get(frozenset(places(a, f))), ps.get(places(a, f))
                        start = upright(corners(pc, f[4], 4)) if n == 4 else 0
                        if g and start == 0 and places(b, g)[0] == places(a, f)[0]:
                            ours.setdefault((f[n], n), collections.Counter())[g[n]] += 1
                        if h:
                            theirs.setdefault((f[n], n), collections.Counter())[h[n]] += 1
            for (tex, n), found in ours.items():
                rgb, clear = picture(pc, tex, n)
                got = self.saturn_picture(sat, found.most_common(1)[0][0])
                self.pair(pairs["saturn"], rgb, clear, got)
                self.saturn.setdefault(key_of(rgb, clear), (name, *got))
            for (tex, n), found in theirs.items():
                rgb, clear = picture(pc, tex, n)
                got = self.playstation_picture(psx, found.most_common(1)[0][0])
                self.pair(pairs["playstation"], rgb, clear, got)
                self.playstation.setdefault(key_of(rgb, clear), (name, *got))
        self.colours = {}
        for console, (x, y) in pairs.items():
            x, y = np.concatenate(x), np.concatenate(y)
            self.colours[console] = np.linalg.lstsq(np.c_[x, np.ones(len(x))], y, rcond=None)[0]
            off = np.abs(np.c_[x, np.ones(len(x))] @ self.colours[console] - y).mean()
            print(f"the PC's colours to the {console}'s: {len(x)} texels, {np.abs(x - y).mean():.2f} apart, {off:.2f} once moved")

    @staticmethod
    def pair(into, rgb, clear, got):
        texels, colors = got
        if texels.shape == clear.shape and not clear.any():
            into[0].append(rgb.reshape(-1, 3)[::7] / 255 * 31)
            into[1].append(texart.to_rgb(colors)[texels].reshape(-1, 3)[::7])

    @staticmethod
    def saturn_picture(sat, tex):
        import pack_level
        t = sat.room_textures[tex]
        w, h = t["w"] * 2, t["h"] * 2
        lut = pack_level.TextureTable.room_lut(t)
        return (texart.texels_of(pack_level.whole_texture(sat.room_tex_sub, t), w, h),
                list(struct.unpack_from(">16H", sat.room_tex_qtr, lut)))

    @staticmethod
    def playstation_picture(psx, tex):
        import ps1art
        t = psx.object_textures[tex]
        x0, y0, x1, y1 = ps1art.rect(t)
        rows = np.frombuffer(psx.tiles[t["tile"]], np.uint8).reshape(256, 128)[y0:y1]
        return np.stack([rows & 15, rows >> 4], 2).reshape(y1 - y0, 256)[:, x0:x1].copy(), list(psx.cluts[t["clut"]])

    def fitted(self, console, rgb, clear):
        """A picture of the expansion's own in 16 colours, as the console's pictures are."""
        x = rgb.reshape(-1, 3) / 255 * 31
        x = np.clip(np.c_[x, np.ones(len(x))] @ self.colours[console], 0, 31).reshape(rgb.shape)
        texels, colors = texart.kmeans_fit(x, ~clear, bool(clear.any()), 0)
        return texels, [int(c) for c in colors]


def textures(lvl):
    """The level's room textures, each picture once: [(the PC's texture, corners)], the animated ranges first and each in
    one piece; {(texture, corners): its place}; and the ranges, (first, last)."""
    order, place, ranges = [], {}, []
    words, at = lvl.anim_textures, 1
    for _ in range(words[0] if words else 0):
        frames = words[at + 1:at + 2 + words[at]]
        at += 2 + words[at]
        ranges.append((len(order), len(order) + len(frames) - 1))
        for tex in frames:
            if (tex, 4) in place:
                raise ValueError(f"texture {tex} in two animated ranges")
            place[tex, 4] = len(order)
            order.append((tex, 4))
    by_picture = {}
    for room in lvl.rooms:
        for faces, n in ((room.quads, 4), (room.triangles, 3)):
            for f in faces:
                if (f[n], n) in place:
                    continue
                key = key_of(*picture(lvl, f[n], n)), lvl.object_textures[f[n]]["attribute"]
                if key not in by_picture:
                    by_picture[key] = len(order)
                    order.append((f[n], n))
                place[f[n], n] = by_picture[key]
    return order, place, ranges


def alike(lvl, order, place, ranges, apart):
    """order and place with the pictures that are less than apart (the mean of 31 a channel) from a more used one of their
    size drawn as that one: the expansion has many a wall twice, a shade apart, and the level's memory is short."""
    used = collections.Counter(place[f[n], n] for room in lvl.rooms for faces, n in ((room.quads, 4), (room.triangles, 3))
                               for f in faces)
    moving = {i for first, last in ranges for i in range(first, last + 1)}
    pictures = [picture(lvl, *o) for o in order]
    kept, to = [], {}
    for i in sorted(range(len(order)), key=lambda i: (i not in moving, -used[i], i)):
        rgb, clear = pictures[i]
        near = None
        if i not in moving:
            for k in kept:
                other, holes = pictures[k]
                if k in moving or order[k][1] != order[i][1] or other.shape != rgb.shape or (holes != clear).any() or \
                        lvl.object_textures[order[k][0]]["attribute"] != lvl.object_textures[order[i][0]]["attribute"]:
                    continue
                off = np.abs(other.astype(int) - rgb).mean() * 31 / 255
                if off < apart and (near is None or off < near[0]):
                    near = off, k
        if near:
            to[i] = near[1]
        else:
            kept.append(i)
    number = {i: n for n, i in enumerate(sorted(kept))}
    print(f"{len(to)} of {len(order)} room textures drawn as one less than {apart} from them")
    return [order[i] for i in sorted(kept)], {t: number[to.get(i, i)] for t, i in place.items()}, ranges


def turned(lvl, face, n):
    """A face's corners from its texture's top left one round."""
    if n == 3:
        (x0, y0), (x1, y1), (x2, y2) = corners(lvl, face[3], 3)
        if not (y0 == y1 and x0 == x2 and x0 < x1 and y0 < y2):
            raise ValueError(f"a triangle whose texture lies another way: {corners(lvl, face[3], 3)}")
        return face[:3]
    k = upright(corners(lvl, face[4], 4))
    if k is None:
        raise ValueError(f"a mirrored texture: {corners(lvl, face[4], 4)}")
    return tuple(face[(i + k) % 4] for i in range(4))


# --- the Saturn's -----------------------------------------------------------

def saturn_textures(lvl, order, library):
    """ROOMTINF's records, ROOMTQTR, ROOMTSUB"""
    records, qtr, sub, own = [], bytearray(), bytearray(), 0
    for tex, n in order:
        rgb, clear = picture(lvl, tex, n)
        found = library.saturn.get(key_of(rgb, clear))
        if found:
            _, texels, colors = found
        else:
            own += 1
            h, w = clear.shape
            w = SATURN_WIDTH.get(w, w)
            texels, colors = library.fitted("saturn", drawn_out(rgb, w, h), drawn_out(clear, w, h))
        h, w = texels.shape
        if w % 32 or h % 16 or w > 64 or h > 64:
            raise ValueError(f"room texture {tex}: {w} x {h}")
        quarters = [texels[:h // 2, :w // 2], texels[:h // 2, w // 2:], texels[h // 2:, w // 2:], texels[h // 2:, :w // 2]]
        at = len(sub)
        for q in quarters:
            sub += texart.pack_texels(q)
        tile = len(qtr)
        qtr += texart.pack_texels(texels[::2, ::2]) + struct.pack(">16H", *colors)
        records.append(((tile // 8) & 0xFFFF, *[(at + q * w * h // 8) // 8 for q in range(4)], w * h // 8 // 8,
                        w // 16, h // 2, 1))
    return records, bytes(qtr), bytes(sub), own


def sat_file(lvl, donor, order, place, ranges, library, sprite_shift):
    out = bytearray()

    def chunk(tag, fmt="", *values):
        out.extend(tag.encode().ljust(8, b"\0") + struct.pack(">" + fmt, *values))

    def put(fmt, *values):
        out.extend(struct.pack(">" + fmt, *values))

    records, qtr, sub, own = saturn_textures(lvl, order, library)
    chunk("ROOMFILE", "II", 0, 0x20)
    chunk("ROOMTINF", "II", 0x10, len(records))
    for r in records:
        put("6H2BH", *r)
    chunk("ROOMTQTR", "II", 1, len(qtr)); out.extend(qtr)
    chunk("ROOMTSUB", "II", 1, len(sub)); out.extend(sub)
    chunk("ROOMTPAL", "II", 3, len(donor.room_pal24) // 3); out.extend(donor.room_pal24)
    chunk("ROOMSPAL", "II", 2, len(donor.room_pal16) // 2); out.extend(donor.room_pal16)
    chunk("ROOMDATA", "II", 0x44, len(lvl.rooms))
    for room in lvl.rooms:
        chunk("ROOMNUMB", "II", 0, room.index)
        chunk("MESHPOS ", "4i", room.x, room.z, room.y_bottom, room.y_top)
        solid, clear = [], []
        for f in room.quads:
            see = lvl.object_textures[f[4]]["attribute"] == 1
            (clear if see else solid).append((*turned(lvl, f, 4), place[f[4], 4]))
        groups = [(33, clear), (37, solid), (36, [(*turned(lvl, f, 3), place[f[3], 3]) for f in room.triangles]),
                  (39, [(v, s - sprite_shift) for v, s in room.sprites])]
        groups = [g for g in groups if g[1]]
        chunk("MESHSIZE", "II", 2, 0)
        put("H", len(room.vertices))
        for x, y, z, light in room.vertices:
            k = 31 - min(31, max(0, light >> 8))
            put("3hH", x, y, z, 0x8000 | k * 0x421)
        put("2H", sum(len(f) for _, f in groups), len(groups))
        for kind, faces in groups:
            put("2H", kind, len(faces))
            for f in faces:
                put(f"{len(f)}H", *[v << 4 for v in f])
        chunk("DOORDATA", "II", room.index, len(room.portals))
        for to, normal, verts in room.portals:
            put("H3h12h", to, *normal, *[c for v in verts for c in v])
        chunk("FLOORDAT", "II", room.z_sectors, room.x_sectors)
        chunk("FLOORSIZ", "II", 8, len(room.sectors))
        for s in room.sectors:
            put("2HBbBb", *s)
        chunk("LIGHTAMB", "II", room.ambient, room.ambient)
        chunk("LIGHTSIZ", "II", 0x14, len(room.lights))
        for l in room.lights:
            put("3i2hi", l["x"], l["y"], l["z"], l["intensity"], l["intensity"], l["radius"])
        chunk("RM_FLIP ", "Ii", 2, room.alternate)
        chunk("RM_FLAGS", "II", 2, room.flags)
        chunk("MESHSIZE", "II", 0x14, len(room.static_meshes))
        for m in room.static_meshes:
            put("3i4H", m["x"], m["y"], m["z"], m["rotation"], m["intensity"], m["mesh_id"], m["mesh_id"])
    chunk("FLORDATA", "II", 2, len(lvl.floors)); put(f"{len(lvl.floors)}H", *lvl.floors)
    chunk("CAMERAS ", "II", 0x10, len(lvl.cameras))
    for c in lvl.cameras:
        put("3ihH", *c)
    chunk("SOUNDFX ", "II", 0x10, len(lvl.sound_sources))
    for s in lvl.sound_sources:
        put("3i2H", *s)
    chunk("BOXES   ", "II", 0x14, len(lvl.boxes))
    for b in lvl.boxes:
        put("4ihH", *b)
    chunk("OVERLAPS", "II", 2, len(lvl.overlaps)); put(f"{len(lvl.overlaps)}H", *lvl.overlaps)
    for flipped in (False, True):
        for tag in ("GND_ZONE", "GND_ZON2", "FLY_ZONE"):
            zone = lvl.zones[tag, flipped]
            chunk(tag, "II", 2, len(zone)); put(f"{len(zone)}H", *zone)
    chunk("ARANGES ", "II", 8, len(ranges))
    for r in ranges:
        put("2I", *r)
    chunk("ITEMDATA", "II", 0x14, len(lvl.items))
    for i in lvl.items:
        put("2H3i3hH", i["type"], i["room"], i["x"], i["y"], i["z"], i["rotation"], i["intensity"],
            0 if i["intensity"] < 0 else i["intensity"], i["flags"])
    chunk("ROOMEND ", "II", 0, 0)
    return bytes(out), own


# --- the PlayStation's ------------------------------------------------------

class Tiles:
    """The PlayStation level's tiles with the pictures only its rooms had taken out, room for others in their place."""
    GRID = 16

    def __init__(self, psx):
        self.tiles = [np.stack([a & 15, a >> 4], 2).reshape(256, 256).copy()
                      for a in (np.frombuffer(t, np.uint8).reshape(256, 128) for t in psx.tiles)]
        kept = {t for m in trpsx.meshes(psx) for _, t in m.quads + m.triangles if t < len(psx.object_textures)}
        rooms = {f[4] for r in psx.rooms for f in r.quads} | {f[3] for r in psx.rooms for f in r.triangles}
        rooms |= {t for frames in psx.anim_ranges for t in frames}
        keep = [t for i, t in enumerate(psx.object_textures) if i in kept or i not in rooms]
        keep += psx.sprite_textures
        self.taken = [np.zeros((256 // self.GRID,) * 2, bool) for _ in self.tiles]
        for t in keep:
            x0, y0, x1, y1 = trpsx.texture_rect(t)
            g = self.GRID
            self.taken[t["tile"]][y0 // g:(y1 + g - 1) // g, x0 // g:(x1 + g - 1) // g] = True
        used = {t["clut"] for t in keep}
        self.cluts = list(psx.cluts)
        self.free = [i for i in range(len(psx.cluts)) if i not in used]
        self.table = {}

    def clut(self, colors):
        key = tuple(colors)
        if key not in self.table:
            self.table[key] = self.free.pop(0)
            self.cluts[self.table[key]] = key
        return self.table[key]

    def add(self, texels):
        """The picture's tile, x and y."""
        g = self.GRID
        h, w = texels.shape
        rows, columns = (h + g - 1) // g, (w + g - 1) // g
        for n in range(len(self.tiles) + 1):
            if n == len(self.tiles):        # (a disc's level has 13; trpsx.py reads more)
                self.tiles.append(np.zeros((256, 256), np.uint8))
                self.taken.append(np.zeros((256 // g,) * 2, bool))
            taken = self.taken[n]
            for y in range(0, 256 // g - rows + 1, rows):
                for x in range(0, 256 // g - columns + 1, columns):
                    if not taken[y:y + rows, x:x + columns].any():
                        taken[y:y + rows, x:x + columns] = True
                        self.tiles[n][y * g:y * g + h, x * g:x * g + w] = texels
                        return n, x * g, y * g


def psx_file(lvl, data, psx, order, place, ranges, library):
    """The donor's file, its rooms, room textures, boxes and items the level's (trpsx.load has the layout)."""
    r = trpsx.Reader(data)
    r.pos = 16
    start = r.u32() + 8
    r.pos = start + trpsx.TILE_SIZE * trpsx.TILE_COUNT + trpsx.CLUT_COUNT * 32
    after_cluts = data[r.pos:r.pos + 4]
    r.pos += 4
    for i in range(r.u16()):
        trpsx.read_room(r, i)
    r.skip(r.u32(), 2)
    objects = r.pos                     # the meshes, animations, models and statics, as they are
    r.skip(r.u32(), 2)
    for size in (4, 32, 6, 8, 2, 4, 2, 20, 32):
        r.skip(r.u32(), size)
    objects = data[objects:r.pos]
    count = r.u32()
    records = data[r.pos:r.pos + count * 16]
    r.skip(count, 16)
    sprites = r.pos
    r.skip(r.u32(), 16)
    r.skip(r.u32(), 8)
    sprites = data[sprites:r.pos]
    for size in (16, 16):
        r.skip(r.u32(), size)
    boxes = r.u32()
    r.skip(boxes, 20)
    r.skip(r.u32(), 2)
    r.skip(boxes, 12)
    r.skip(r.u32(), 2)
    r.skip(r.u32(), 22)
    sounds = data[r.pos:]

    tiles, own, new = Tiles(psx), 0, bytearray()
    for tex, n in order:
        rgb, clear = picture(lvl, tex, n)
        found = library.playstation.get(key_of(rgb, clear))
        if found:
            _, texels, colors = found
        else:
            own += 1
            texels, colors = library.fitted("playstation", rgb, clear)
        tile, x, y = tiles.add(texels)
        h, w = texels.shape
        new += struct.pack("<BBHBBHBBHBBH", x, y, tiles.clut(colors), x + w - 1, y, tile, x, y + h - 1, 0,
                           x + w - 1, y + h - 1, lvl.object_textures[tex]["attribute"])

    out = bytearray(data[:start])
    out[:len(trpsx.MADE)] = trpsx.MADE
    struct.pack_into("<H", out, trpsx.TILES_AT, len(tiles.tiles))

    def put(fmt, *values):
        out.extend(struct.pack("<" + fmt, *values))

    for t in tiles.tiles:
        out += (t[:, 0::2] | t[:, 1::2] << 4).astype(np.uint8).tobytes()
    for c in tiles.cluts:
        put("16H", *c)
    out += after_cluts
    put("H", len(lvl.rooms))
    for room in lvl.rooms:
        put("4i", room.x, room.z, room.y_bottom, room.y_top)
        mesh = struct.pack("<2H", 0, len(room.vertices))
        for x, y, z, light in room.vertices:
            mesh += struct.pack("<3hH", x, y, z, min(255, max(0, (8191 - light) >> 5)))
        mesh += struct.pack("<H", len(room.quads))
        for f in room.quads:
            a, b, c, d = turned(lvl, f, 4)
            mesh += struct.pack("<5H", a, b, d, c, count + place[f[4], 4])
        mesh += struct.pack("<H", len(room.triangles))
        for f in room.triangles:
            mesh += struct.pack("<4H", *f[:3], count + place[f[3], 3])
        mesh += struct.pack("<H", len(room.sprites))
        for v, s in room.sprites:
            mesh += struct.pack("<2H", v, s)
        mesh += bytes(-len(mesh) % 2)
        put("I", len(mesh) // 2)
        out += mesh
        put("H", len(room.portals))
        for to, normal, verts in room.portals:
            put("H15h", to, *normal, *[c for v in verts for c in v])
        put("2H", room.z_sectors, room.x_sectors)
        for s in room.sectors:
            put("2HBbBb", *s)
        put("2H", room.ambient, len(room.lights))
        for l in room.lights:
            put("3i2Hi", l["x"], l["y"], l["z"], l["intensity"] & 0xFFFF, 0, l["radius"])
        put("H", len(room.static_meshes))
        for m in room.static_meshes:
            put("3i4H", m["x"], m["y"], m["z"], m["rotation"], m["intensity"], m["mesh_id"], 0)
        put("hH", room.alternate, room.flags)
    put(f"I{len(lvl.floors)}H", len(lvl.floors), *lvl.floors)
    out += objects
    put("I", count + len(order))
    out += records + new + sprites
    put("I", len(lvl.cameras))
    for c in lvl.cameras:
        put("3ihH", *c)
    put("I", len(lvl.sound_sources))
    for s in lvl.sound_sources:
        put("3i2H", *s)
    put("I", len(lvl.boxes))
    for b in lvl.boxes:
        put("4ihH", *b)
    put(f"I{len(lvl.overlaps)}H", len(lvl.overlaps), *lvl.overlaps)
    for flipped in (False, True):
        for tag in ("GND_ZONE", "GND_ZON2", "FLY_ZONE"):
            put(f"{len(lvl.boxes)}H", *lvl.zones[tag, flipped])
    words = [len(ranges)] if ranges else []
    for first, last in ranges:
        words += [last - first] + [count + t for t in range(first, last + 1)]
    put(f"I{len(words)}H", len(words), *words)
    put("I", len(lvl.items))
    for i in lvl.items:
        put("2H3i2hH", i["type"], i["room"], i["x"], i["y"], i["z"], i["rotation"], i["intensity"], i["flags"])
    out += sounds
    return bytes(out), own, len(tiles.tiles)


def main():
    pc_dir, expansion, data_dir, psx_dir, out_dir = sys.argv[1:6]
    names = sys.argv[6:] or list(DONORS)
    library = Library(pc_dir, data_dir, psx_dir, None)
    for folder in ("DATA", "PSXDATA"):
        os.makedirs(os.path.join(out_dir, folder), exist_ok=True)
    for name in names:
        number, donor_name = DONORS[name]
        lvl = numbered(expansion, number)
        donor, psx = trsat.load(data_dir, donor_name), trpsx.load(psx_dir, donor_name)
        first = {s[0]: s[2] for s in lvl.sprite_sequences}
        ours = {s[0]: s[2] for s in donor.sprite_sequences}
        shift = first.get(CRYSTAL_SPRITES, 0) - ours.get(CRYSTAL_SPRITES, 0)
        lvl.items += [dict(type=CRYSTAL, room=room, x=x, y=y, z=z, rotation=0, intensity=-1, flags=0)
                      for room, x, y, z in CRYSTALS[name]]
        order, place, ranges = textures(lvl)
        if name in ALIKE:
            apart = ALIKE[name]
            fewer = alike(lvl, order, place, ranges, apart)
            while len(fewer[0]) > ROOM_TEXTURES:
                apart = round(apart + 0.1, 1)
                fewer = alike(lvl, order, place, ranges, apart)
            order, place, ranges = fewer
        if len(order) > ROOM_TEXTURES:
            raise ValueError(f"{name}: {len(order)} room textures, {ROOM_TEXTURES} at most")
        sat, own = sat_file(lvl, donor, order, place, ranges, library, shift)
        base = os.path.join(out_dir, "DATA", name)
        with trsat.write_new(base + ".SAT") as f:
            f.write(sat)
        for ext in (".SAD", ".SPR", ".SND"):
            with open(os.path.join(data_dir, donor_name + ext), "rb") as f, trsat.write_new(base + ext) as g:
                g.write(f.read())
        with open(os.path.join(psx_dir, donor_name + ".PSX"), "rb") as f:
            made, own_ps1, tiles = psx_file(lvl, f.read(), psx, order, place, ranges, library)
        with trsat.write_new(os.path.join(out_dir, "PSXDATA", name + ".PSX")) as f:
            f.write(made)
        print(f"{name}: {len(lvl.rooms)} rooms, {sum(len(r.quads) + len(r.triangles) for r in lvl.rooms)} faces, {len(order)} "
              f"room textures: {own} for the Saturn and {own_ps1} for the PlayStation the expansion's own, the rest from the "
              f"game's levels; {tiles} tiles")


if __name__ == "__main__":
    main()
