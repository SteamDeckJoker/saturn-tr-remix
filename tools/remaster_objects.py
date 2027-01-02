"""The object textures of Tomb Raider I-III Remastered brought to the Saturn's, for a test of their looks:
pack_level.py draws the Remix looks' objects with them where REMASTER_OBJECTS names the file made here.

    python -I tools/remaster_objects.py "STEAM FOLDER/1" LEVEL SATURN_DATA PSXDATA ROOMS.npz OUT.npz

ROOMS.npz is tools/remaster.py's. The remaster's objects are models of their own with pictures of their own, so no
texture there answers one here. Each face of the original object is a window instead: every one of its texels looks
along the face's normal at the remaster's model in the same place and takes the colour it meets. Doors, switches and
the like are in ITEM/<NAME>.TRM, in the original mesh's space; fences, icicles, frames and bridges are part of the
rooms in DATA/<LEVEL>.TRG. A texture with holes takes its outline from the remaster's model too.
What is the same picture as a room's on the PlayStation (the falling floor, a door) stays the same as the room's.
The vines are leaves in the round there, far apart when seen as a flat card: they keep the PlayStation's outline and
shade and take the remaster's leaves. Left as they are: whatever the remaster has no counterpart for, Lara, the
creatures (their models' pictures only half meet the originals' faces) and the pickups.
What belongs to what, and which objects stay old, is chosen by level, tools/remaster_levels/<LEVEL>.json:
"items" {object type: TRM name}, "statics" and "bridges" {static mesh, object type: how far off its faces the
remaster's may lie, units}, "walls" the pictures of walls and floors, never part of an object, "vines" the
PlayStation's object textures of them and "leaves" the picture of a wall of leaves, "old_objects" {why: labels, as
printed here}. An old object keeps every one of its textures, also those it shares. With "whole": true that is so of
every model and static mesh that would be new only in part, also by what it shares with the rooms (whole_objects).
"plants" {label: {"leaves": the pictures its faces with holes show, not the pot behind them; "rims": {a pot's top: its side};
"mirrors": {the same face seen from behind: the face}}}; a plant gets one change of brightness, leaves and pot alike.
"own" {label: the remaster's pictures its faces may show}, where a wall or the floor comes through otherwise.
"plates" {object texture: [picture, x0, y0, x1, y1]}, a plain piece of a picture for a texture that many faces share.
"light" {label: [red, green, blue]} sets what an object's colours are multiplied with, where neither match suits.
"old_apart" {why: static meshes} stay old beside new ones they share textures with on the PlayStation, where the Saturn
has a copy for each (saturn_textures).
"old_textures" {why: object textures} keeps single ones. "match_objects" brings an object to the original's colour,
not to its brightness alone; "whole_sides" takes textures that lie on several sides of it from the same side.
The file holds game data: it stays out of the repository.
"""
import collections
import multiprocessing
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ps1art  # noqa: E402
import remaster  # noqa: E402
import texart  # noqa: E402
import trpsx  # noqa: E402
import trsat  # noqa: E402

SAMPLES = 2         # a texel's, each way


class Rooms:
    """A TRG file's rooms: triangles of (room's x, level's y, room's z), texture coordinates and pictures."""
    def __init__(self, path, rooms):
        with open(path, "rb") as f:
            b = f.read()
        words = np.frombuffer(b[:0x40000], "<u4")
        at = next(i for i in range(128, len(words) - 20) if self.record(b, i * 4, 0) and words[i - 1] < 400) * 4
        lists, last = [], 0
        while True:         # a room's list is a few words after the one before; rooms with nothing in them have none
            near = next((k for k in range(at, at + 4096, 4) if self.record(b, k, last)), None)
            if near is None:
                break
            at = near
            first, count = last, struct.unpack_from("<I", b, at)[0]
            at += 4 + 44 * count
            last = sum(struct.unpack_from("<2I", b, at - 8))
            lists.append((first, last))
        while True:         # the picture numbers: the list after which the indices and vertices end the file
            count = struct.unpack_from("<I", b, at)[0]
            after = (at + 4 + 2 * count + 3) & ~3
            if 0 < count < 1000 and after + 8 < len(b):
                indices, vertices = struct.unpack_from("<2I", b, after)
                if indices == last and after + 8 + 4 * indices + 20 * vertices == len(b):
                    break
            at += 4
        self.pictures = np.array(struct.unpack_from(f"<{count}H", b, at + 4))
        self.index = np.frombuffer(b, "<u4", indices, after + 8).astype(int)
        v = np.frombuffer(b, np.uint8, offset=len(b) - 20 * vertices).reshape(-1, 20)
        self.xyz = v[:, :6].copy().view("<i2").astype(float)
        self.picture, self.uv = v[:, 11].astype(int) - 1, v[:, [15, 19]] / 255
        # which room each list is: the one among the next few with the most of its corners
        held = [set(map(tuple, self.xyz[np.unique(self.index[first:last])].astype(int))) for first, last in lists]
        self.rooms = []
        for room in rooms:
            corners = {v[:3] for v in room.vertices}
            share, _, k = max(((len(corners & held[k]) / max(len(corners), 1), -abs(k - room.index), k)
                               for k in range(max(room.index - 8, 0), min(room.index + 3, len(lists)))), default=(0, 0, 0))
            self.rooms.append(lists[k] if share > .3 else (0, 0))

    @staticmethod
    def record(b, at, last):
        """Whether a room's list of index ranges is here, going on from index last."""
        count, kind = struct.unpack_from("<2I", b, at)
        a = struct.unpack_from("<6I", b, at + 24)
        if not (0 < count < 64 and kind < 16 and a[0] == last and a[2] == a[0] + a[1] and a[4] == a[2] + a[3]
                and a[4] + a[5] >= max(last, 1)):
            return False
        if at + 4 + 44 * count > len(b):
            return False
        for k in range(1, count):       # its other lists go on where the one before ends
            there = at + 4 + 44 * k
            if struct.unpack_from("<I", b, there)[0] >= 16 or \
                    struct.unpack_from("<I", b, there + 20)[0] != sum(struct.unpack_from("<2I", b, there - 8)):
                return False
        # the first one is searched for: a closer look
        return last > 0 or a[4] < 200000 and all(f == 0 or 1e-3 < f < 100 for f in struct.unpack_from("<4f", b, at + 8))

    def around(self, room, place, turn):
        """Room's triangles as a mesh standing at place, turned by turn, has them."""
        first, last = self.rooms[room.index]
        i = self.index[first:last]
        x = self.xyz[i] + [room.x, 0, room.z] - place
        c, s = np.cos(turn), np.sin(turn)
        x = np.stack([x[:, 0] * c - x[:, 2] * s, x[:, 1], x[:, 0] * s + x[:, 2] * c], axis=1)
        picture = self.pictures[np.clip(self.picture[i].reshape(-1, 3)[:, 0], 0, len(self.pictures) - 1)]
        return x.reshape(-1, 3, 3), self.uv[i].reshape(-1, 3, 2), picture


def item_triangles(path, joint=None, mesh=None):
    """A TRM file's triangles, as Rooms.around gives them. Of a jointed object (joint: which of its meshes) those
    hanging on that joint, moved so that their middle is the original mesh's: no bones are read."""
    with open(path, "rb") as f:
        b = f.read()
    at = 8 + 44 * struct.unpack_from("<I", b, 4)[0]
    count = struct.unpack_from("<I", b, at)[0]
    pictures = np.array(struct.unpack_from(f"<{count}H", b, at + 4))
    for at in range((at + 4 + 2 * count + 3) & ~3, len(b) - 8, 4):
        indices, vertices = struct.unpack_from("<2I", b, at)
        if indices and vertices and indices % 3 == 0 and \
                ((at + 8 + 2 * indices + 3) & ~3) + 24 * vertices == len(b):
            break
    else:
        raise ValueError(f"{path}: no vertices found")
    i = np.frombuffer(b, "<u2", indices, at + 8).astype(int).reshape(-1, 3)
    v = np.frombuffer(b, np.uint8, offset=len(b) - 24 * vertices).reshape(-1, 24)
    which, xyz = v[:, 15].astype(int), v[:, :12].copy().view("<f4").astype(float)
    if joint is not None:
        i = i[(v[:, 16][i] == joint).sum(axis=1) >= 2]
        if len(i):
            own, theirs = xyz[i].reshape(-1, 3), np.array(mesh.vertices, float)
            xyz = xyz - (own.min(axis=0) + own.max(axis=0) - theirs.min(axis=0) - theirs.max(axis=0)) / 2
    return (xyz[i], (v[:, [19, 23]] / 255)[i],
            pictures[np.clip(which[i[:, 0]] - which.min(), 0, count - 1)])


_pictures = {}


def picture(folder, number):
    """A picture of the remaster's, h x w x 4, its colours linear light."""
    if number not in _pictures:
        from PIL import Image
        a = np.asarray(Image.open(os.path.join(folder, "TEX", f"{number}.DDS")).convert("RGBA")) / np.float32(255)
        c = a[..., :3]
        light = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
        _pictures[number] = np.concatenate([light, a[..., 3:]], axis=2)
    return _pictures[number]


def gamma(a):
    return np.where(a <= .0031308, a * 12.92, 1.055 * np.maximum(a, 1e-9) ** (1 / 2.4) - .055)


def original(psx, which):
    """The PlayStation's picture of an object texture, 0 .. 31, and where it is solid."""
    t = psx.object_textures[which]
    x0, y0, x1, y1 = ps1art.rect(t)
    rows = np.frombuffer(psx.tiles[t["tile"]], dtype=np.uint8).reshape(256, 128)[y0:y1]
    texels = np.stack([rows & 15, rows >> 4], axis=2).reshape(y1 - y0, 256)[:, x0:x1]
    colours = np.array(psx.cluts[t["clut"]])
    return texart.to_rgb(colours)[texels], colours[texels] != 0


def seen(folder, psx, mesh, corners, which, triangles, deep, cut, walls):
    """A face's picture, h x w x 3 linear light, which texels meet the remaster's model, which the face covers."""
    x0, y0, x1, y1 = ps1art.rect(psx.object_textures[which])
    w, h = x1 - x0, y1 - y0
    p = np.array([mesh.vertices[k] for k in corners], float)
    uv = np.array(psx.object_textures[which]["uv"][:len(corners)], float)
    if len(uv) == 4:
        uv = uv[[0, 1, 3, 2]]       # a quad's go in rows
    uv = (uv - [x0, y0]) * [w / max(w - 1, 1), h / max(h - 1, 1)]
    sx, sy = np.meshgrid((np.arange(w * SAMPLES) + .5) / SAMPLES, (np.arange(h * SAMPLES) + .5) / SAMPLES)
    at = np.stack([sx.ravel(), sy.ravel()], axis=1)
    place = np.full((len(at), 3), np.nan)
    for a, b, c in [(0, 1, 2), (0, 2, 3)][:len(p) - 2]:
        sides = np.array([uv[b] - uv[a], uv[c] - uv[a]]).T
        if abs(np.linalg.det(sides)) < 1e-6:
            continue
        k = np.linalg.solve(sides, (at - uv[a]).T).T
        inside = (k > -.02).all(axis=1) & (k.sum(axis=1) < 1.02) & np.isnan(place[:, 0])
        place[inside] = p[a] + k[inside, :1] * (p[b] - p[a]) + k[inside, 1:] * (p[c] - p[a])
    live = ~np.isnan(place[:, 0])
    n = np.cross(p[1] - p[0], p[2] - p[0])
    n /= np.linalg.norm(n) + 1e-9
    x, t, pictures = triangles
    near = ((x.max(axis=1) > p.min(axis=0) - deep) & (x.min(axis=1) < p.max(axis=0) + deep)).all(axis=1)
    if cut:
        near &= ~np.isin(pictures, walls)
    x, t, pictures = x[near], t[near], pictures[near]
    e1, e2 = x[:, 1] - x[:, 0], x[:, 2] - x[:, 0]
    normal = np.cross(e1, e2)
    slope = normal @ n
    best, colour = np.full(len(at), np.inf), np.zeros((len(at), 3))
    # the samples and the triangles' boxes seen along the normal: a triangle is tried on the samples in its box alone
    along = p[1] - p[0] if np.linalg.norm(p[1] - p[0]) > 0 else p[2] - p[1]
    along = along / (np.linalg.norm(along) + 1e-9)
    plane = np.stack([along, np.cross(n, along)], axis=1)
    flat, boxes = np.where(live[:, None], place @ plane, np.inf), x @ plane
    low, high = boxes.min(axis=1), boxes.max(axis=1)
    wider = (high - low) * .02 + 1e-6
    low, high = low - wider, high + wider
    for j in np.nonzero(np.abs(slope) > (.05 if cut else .25) * (np.linalg.norm(normal, axis=1) + 1e-9))[0]:
        some = np.nonzero(((flat > low[j]) & (flat < high[j])).all(axis=1))[0]
        if not len(some):
            continue
        off = (x[j, 0] - place[some]) @ normal[j] / slope[j]
        r = place[some] + off[:, None] * n - x[j, 0]
        u, v = np.cross(r, e2[j]) @ n / slope[j], np.cross(e1[j], r) @ n / slope[j]
        hit = (u > -.005) & (v > -.005) & (u + v < 1.005) & (np.abs(off) < np.minimum(deep, best[some]))
        if not hit.any():
            continue
        hit, off, u, v = some[hit], off[hit], u[hit], v[hit]
        st = t[j, 0] + u[:, None] * (t[j, 1] - t[j, 0]) + v[:, None] * (t[j, 2] - t[j, 0])
        a = picture(folder, pictures[j])
        size = np.array([a.shape[1], a.shape[0]])
        st = np.clip((st * size).astype(int), 0, size - 1)
        c = a[st[:, 1], st[:, 0]]
        if cut:
            hit, off, c = hit[c[:, 3] > .5], off[c[:, 3] > .5], c[c[:, 3] > .5]
        best[hit], colour[hit] = np.abs(off), c[:, :3]
    def texel(a):
        return a.reshape((h, SAMPLES, w, SAMPLES) + a.shape[1:]).sum(axis=(1, 3))
    met = np.isfinite(best)
    return texel(colour) / np.maximum(texel(met), 1)[..., None], texel(met) * 2 >= SAMPLES ** 2, \
        texel(live) * 2 >= SAMPLES ** 2


def beside(mesh, triangles, deep):
    """The triangles that lie within deep of a mesh's box."""
    corners, (x, t, pictures) = np.array(mesh.vertices, float), triangles
    near = ((x.max(axis=1) > corners.min(axis=0) - deep) & (x.min(axis=1) < corners.max(axis=0) + deep)).all(axis=1)
    return x[near], t[near], pictures[near]


def faces_of(job):
    """Each face of one placed object: (object texture, label, how much of it is met, its size, picture, ...)."""
    folder, psx, walls, label, mesh, triangles, deep, leaves, own = job
    out = []
    x, t, pictures = triangles
    k = np.isin(pictures, leaves or pictures)
    green = x[k], t[k], pictures[k]
    k = np.isin(pictures, own or pictures)
    triangles = x[k], t[k], pictures[k]
    for corners, which in mesh.quads + mesh.triangles:
        if which < 256:
            continue        # a plain colour
        solid = original(psx, which)[1]
        cut = not solid.all()
        colour, met, live = seen(folder, psx, mesh, corners, which, green if cut else triangles, deep, cut, walls)
        p = np.array([mesh.vertices[k] for k in corners[:3]], float)
        size = np.linalg.norm(np.cross(p[1] - p[0], p[2] - p[0]))
        n = np.cross(p[1] - p[0], p[2] - p[0]) / (size + 1e-9)
        out.append((which, label, (met & live).sum() / max(live.sum(), 1), size, gamma(colour) * 31, met, live,
                    (tuple(n.round(1) + 0.), round(float(p[0] @ n)))))
    return out


def like_rooms(lvl, psx, rooms, wanted):
    """{object texture: the picture} of those that are a part of a room texture on the PlayStation."""
    theirs = {i: original(psx, c.most_common(1)[0][0])[0] for i, c in ps1art.faces_there(lvl, psx).items()}
    out = {}
    for which in wanted:
        a, solid = original(psx, which)
        h, w = solid.shape
        if not solid.all() or h * w < 256:
            continue
        for i, b in theirs.items():
            for y in range(0, b.shape[0] - h + 1, 8):
                for x in range(0, b.shape[1] - w + 1, 8):
                    if str(i) in rooms and which not in out and np.abs(b[y:y + h, x:x + w] - a).mean() < .2:
                        out[which] = rooms[str(i)][y:y + h, x:x + w]
    return out


def whole_objects(psx, meshes, art, apart=()):
    """Takes the textures of every model (but Lara and her hands, types 0 to 6) and static mesh that has only some of
    them in art out of it, until none is left new in part; those in apart are old altogether. Returns what was taken out, {object: its textures}."""
    things = {f"type {m['type']}": meshes[m["start"]:m["start"] + m["count"]] for m in psx.models if m["type"] > 6}
    things.update({f"static {s['id']}": [meshes[s["mesh"]]] for s in psx.static_meshes if f"static {s['id']}" not in apart})
    used = {k: {f[1] for mesh in v for f in mesh.quads + mesh.triangles
                if f[1] >= 256 and original(psx, f[1])[1].any()} for k, v in things.items()}
    taken, again = {}, True
    while again:
        again = False
        for thing, textures in used.items():
            new = textures & set(art)
            if new and new != textures:
                taken[thing] = sorted(new)
                for which in new:
                    del art[which]
                again = True
    return taken


def plate(folder, number, box, size):
    """A piece of one of the remaster's pictures (x0, y0, x1, y1, 0 .. 1) at size, h x w x 3, 0 .. 31."""
    a, (h, w), (x0, y0, x1, y1) = picture(folder, number), size, box
    n = 8
    y = ((y0 + (y1 - y0) * (np.arange(h * n) + .5) / (h * n)) * a.shape[0]).astype(int)
    x = ((x0 + (x1 - x0) * (np.arange(w * n) + .5) / (w * n)) * a.shape[1]).astype(int)
    return gamma(a[y][:, x, :3].reshape(h, n, w, n, 3).mean(axis=(1, 3))) * 31


def rooted(rgb, met):
    """A plant's picture moved down to its lower edge, where up to 4 rows of it showed its pot alone."""
    gap = met.shape[0] - 1 - np.nonzero(met.any(axis=1))[0].max()
    if not 0 < gap <= 4:
        return rgb, met
    rgb, met = np.roll(rgb, gap, axis=0), np.roll(met, gap, axis=0)
    met[:gap] = False
    return rgb, met


def rim(top, side):
    """A pot's rim around the earth, a texel wide as in the original: the upper row of its side's picture."""
    def row(n):
        return side[0][np.arange(n) * side.shape[1] // n, :3]
    h, w = top.shape[:2]
    top[0, :, :3] = top[-1, :, :3] = row(w)
    top[:, 0, :3] = top[:, -1, :3] = row(h)


def saturn_textures(lvl, apart):
    """The Saturn's object textures of the static meshes in apart. Its statics have textures of their own where the
    PlayStation's share one, so one of them can stay old beside a new one; it is an error if they share there too."""
    meshes, mine, others = trsat.meshes(lvl, edited=False), set(), set()
    flat = (trsat.MESH_T_COLOR, trsat.MESH_R_COLOR)
    statics = {s["mesh"]: f"static {s['id']}" for s in lvl.static_meshes}
    lara = {k for m in lvl.models if m["type"] <= 6 for k in range(m["start"], m["start"] + m["count"])}    # always old
    for i, mesh in enumerate(meshes):
        if i in lara:
            continue
        (mine if statics.get(i) in apart else others).update(f[2] >> 4 for f in mesh.faces if f[0] not in flat)
    mine, others = ({n for n in part if n < len(lvl.object_textures)} for part in (mine, others))
    def tiles(part):
        return {v for n in part for t in [lvl.object_textures[n]] for v in (t["tile"], *t["sub"]) if v != 1}
    if mine & others or tiles(mine) & tiles(others):
        raise ValueError(f"{lvl.name}: {sorted(apart)} share textures {sorted(mine & others)} on the Saturn too")
    return sorted(mine)


def main():
    folder, name, data_dir, psx_dir, rooms_file, out = sys.argv[1:7]
    chosen = remaster.choices(name)
    items, statics, bridges = ({int(k): v for k, v in chosen.get(key, {}).items()} for key in ("items", "statics", "bridges"))
    walls, vines = chosen.get("walls", []), chosen.get("vines", [])
    plants, plates = chosen.get("plants", {}), chosen.get("plates", {})
    old = {label for group in chosen.get("old_objects", {}).values() for label in group}
    apart = {label for group in chosen.get("old_apart", {}).values() for label in group}
    lvl, psx = trsat.load(data_dir, name), trpsx.load(psx_dir, name)
    meshes = trpsx.meshes(psx)
    there = Rooms(os.path.join(folder, "DATA", name + ".TRG"), psx.rooms) if statics or bridges else None
    models = {m["type"]: meshes[m["start"]] for m in psx.models}
    jobs = []
    for s in psx.static_meshes:
        if s["id"] in statics:
            places = [(r, m) for r in psx.rooms for m in r.static_meshes if m["mesh"] == s["id"]]
            jobs += [(f"static {s['id']}", meshes[s["mesh"]],
                      there.around(r, [m["x"], m["y"], m["z"]], m["rotation"] * np.pi / 32768), statics[s["id"]])
                     for r, m in places[:3]]
    counts = {m["type"]: (m["start"], m["count"]) for m in psx.models}
    for kind, item in items.items():
        path, (start, count) = os.path.join(folder, "ITEM", item + ".TRM"), counts.get(kind, (0, 0))
        jobs += [(item, mesh, item_triangles(path, *(() if count == 1 else (k, mesh))), 90)
                 for k, mesh in enumerate(meshes[start:start + count])]
    for kind, deep in bridges.items():
        jobs += [(f"bridge {kind}", models[kind],
                  there.around(psx.rooms[i["room"]], [i["x"], i["y"], i["z"]], i["rotation"] * np.pi / 32768), deep)
                 for i in [i for i in psx.items if i["type"] == kind][1:2]]
    # an old object is not looked at, its textures only kept
    kept = {f[1] for label, mesh, *_ in jobs if label in old - apart for f in mesh.quads + mesh.triangles}
    jobs = [job for job in jobs if job[0] not in old]
    found, shown = collections.defaultdict(list), {}
    with multiprocessing.Pool() as pool:
        for faces in pool.imap(faces_of, [(folder, psx, walls, label, mesh, beside(mesh, triangles, deep), deep,
                                            plants.get(label, {}).get("leaves"), chosen.get("own", {}).get(label))
                                           for label, mesh, triangles, deep in jobs], 1):
            for face in faces:
                found[face[0]].append(face)
            if chosen.get("whole_sides"):       # what each side of it shows in all, the best of its textures' faces
                for side in {f[7] for f in faces}:
                    best = {}
                    for f in faces:
                        if f[7] == side:
                            best[f[0]] = max(best.get(f[0], 0), f[2])
                    shown.update({id(f): round(sum(best.values()), 1) for f in faces if f[7] == side})
    with np.load(rooms_file) as file:
        everything = {f[1] for m in psx.models if m["type"] for mesh in meshes[m["start"]:m["start"] + m["count"]]
                      for f in mesh.quads + mesh.triangles if f[1] >= 256}
        same = like_rooms(lvl, psx, {n: file[n] for n in file.files}, sorted(everything | set(found)))
    taken, by = {}, collections.defaultdict(list)
    for which, faces in sorted(found.items()):
        good = max(f[2] for f in faces) - .15
        _, label, cover, _, rgb, met, live, _ = max(faces, key=lambda f: (shown and f[2] >= good, shown.get(id(f), 0),
                                                                          round(f[2] * 10), f[3]))
        was, solid = original(psx, which)
        cut = not solid.all()
        if which in same or ((met & solid).sum() <= .25 * solid.sum() if cut else cover <= .6):
            continue
        if str(which) in plates:
            number, *box = plates[str(which)]
            rgb, met = plate(folder, number, box, was.shape[:2]), live
        taken[which] = rgb, met, live, cut, label
        by[label].append((rgb[met], was[solid]))
    art = {}
    # one change of brightness an object, to the original's, or of each channel
    means = {label: [np.concatenate([part[k] for part in parts]) for k in (0, 1)] for label, parts in by.items()}
    gain = {label: np.clip(b.mean(axis=0) / np.maximum(a.mean(axis=0), .5), .6, 1.7) if chosen.get("match_objects") and label not in plants
            else float(np.clip(texart.lum(b).mean() / texart.lum(a).mean(), .6, 1.7)) for label, (a, b) in means.items()}
    gain.update({label: np.array(light) for label, light in chosen.get("light", {}).items()})
    for which, (rgb, met, live, cut, label) in taken.items():
        was, solid = original(psx, which)
        rgb = np.clip(rgb * gain[label], 0, 31)
        if cut:
            if label in plants:
                rgb, met = rooted(rgb, met)
            rgb, solid = np.where(met[..., None], rgb, was), np.where(live, met, solid)
        else:
            rgb = texart.filled(rgb, met)
        art[which] = np.concatenate([rgb, solid[..., None]], axis=2)
    for which, rgb in same.items():
        art[which] = np.concatenate([rgb, np.ones(rgb.shape[:2] + (1,))], axis=2)
    if vines:
        leaves = picture(folder, chosen["leaves"])[..., :3]
        n = leaves.shape[0] // 64
        leaves = gamma(leaves.reshape(64, n, 64, n, 3).mean(axis=(1, 3)))
        for which in vines:
            was, solid = original(psx, which)
            h, w = solid.shape
            light = texart.lum(texart.filled(was, solid))
            shade = texart.gauss(light, 2.0)
            rgb = leaves[np.arange(h) % 64][:, np.arange(w) % 64] * (shade / shade[solid].mean())[..., None] ** .8
            rgb *= light[solid].mean() / texart.lum(rgb[solid]).mean()
            art[which] = np.concatenate([np.clip(rgb, 0, 31), solid[..., None]], axis=2)
    for top, side in ((int(k), v) for plant in plants.values() for k, v in plant.get("rims", {}).items()):
        if top in art and side in art:
            rim(art[top], art[side])
    for back, front in ((int(k), v) for plant in plants.values() for k, v in plant.get("mirrors", {}).items()):
        if back in art and front in art:
            art[back] = art[front][:, ::-1].copy()
    kept |= {which for group in chosen.get("old_textures", {}).values() for which in group}
    for which in kept & set(art):
        del art[which]
    if chosen.get("whole"):
        print(f"{name}: new in part only, so kept old:", whole_objects(psx, meshes, art, apart))
    print(f"{name}: {len(art)} object textures the remaster's, {len(set(same) & set(art))} of them as in the rooms: {sorted(art)}")
    print(f"{name}: kept {sorted(kept | set(found) - set(art))}; light x", {k: np.round(v, 2).tolist() for k, v in gain.items()})
    stay = saturn_textures(lvl, apart)
    print(f"{name}: old apart, the Saturn's object textures {stay}")
    np.savez_compressed(out, **{str(i): a.astype(np.float32) for i, a in art.items()}, **({"stay": np.array(stay)} if stay else {}))


if __name__ == "__main__":
    main()
