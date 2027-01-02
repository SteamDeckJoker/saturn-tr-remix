"""The creatures in the textures Andreas' N64 version has for them (converted there from Tomb Raider I-III Remastered
onto the original models), for the Remaster looks: pack_level.py puts them on where REMASTER_CREATURES names the file
made here.

    python -I tools/creatureart.py "FOLDER OF mk_<name>.pkl" OUT.npz

The N64's models are the original's with each quad cut in two triangles, and each triangle has a place of its own on
pages of 64 x 64. Here every face of the Saturn's model, a quad or a triangle, gets a picture of its own again, looked up
through its texels' places on the N64's triangles. Faces that look alike, as they are or mirrored (a left leg and a right
one), share one. The pictures of a level are as fine as its share of VDP1's memory allows: what the old ones took and
a part of what is spare (budget). A creature has a few colour tables, each for the pictures nearest it. Faces the N64
version left as they were keep the original's texture; of their plain colours the N64's, which are the PC's, where they
are nearly the same: the Saturn's were greener. Where the N64's picture is smeared out along a face, its streaks are blurred.
The file holds game data: it stays out of the repository.
"""
import functools
import itertools
import collections
import math
import os
import pickle
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import diet  # noqa: E402
import texart  # noqa: E402
import trsat  # noqa: E402

NAMES = {7: "wolf", 8: "bear", 10: "croceye", 11: "croceye", 12: "lion", 13: "lioness", 14: "puma", 15: "ape", 16: "rat",
         17: "vole", 18: "trex", 19: "raptor", 20: "mummyman", 23: "centaur", 24: "mummy"}
MUTANTS = ("LEVEL8C", "LEVEL10B", "LEVEL10C", "CUT4")     # type 20 is the winged mutant here, a mummy elsewhere
FLAT = (trsat.MESH_T_COLOR, trsat.MESH_R_COLOR)
CLEAR = (trsat.MESH_T_TEX_TRANSP, trsat.MESH_R_TRANSP, trsat.MESH_R_FLIP_TRANSP)
FINEST = .3     # texels to a unit, before the pictures are made to fit
WIDTHS, HEIGHTS = (8, 16, 24, 32, 48, 64), (2, 4, 6, 8, 12, 16, 24, 32, 48, 64)
BRIGHTER = 1.35     # times, at most (gain)
MARGIN = 3072       # bytes they stay under what the old ones took: the gaps before colour tables, and a slot is 2048
TABLES = 8          # colour tables a creature, at most; its like take theirs together (LIKE)
LIKE = {"vole": "rat", "lioness": "lion"}
ALIKE = 1.2         # of 31: pictures less than this apart on the whole are one, more where there are too many
MARK = 16           # compared at this size, each way
EYE = 20, .01       # of 31: an eye's red at least, its share of the picture at least
EYES_WORTH = 6      # times as much as their faces' size says
SAMPLES = 3         # a texel's, each way
STREAKS = 10, .12   # a picture is streaks: it changes so many times more one way than the other, where it hardly does
SAME_COLOUR = 6     # of 31, in any channel
PATTERNED = {"croceye": 4}  # its old pictures' pattern (scales) goes on the new ones: in full from those at least so many of
                            # its faces share, within SOFTLY from the others (the head's, with the old eyes on them)
SOFTLY = .72, 1.35
TINTED = {"puma": .8}    # its head, plain grey there too, in its new coat's mean colour, this dark


class Safe(pickle.Unpickler):
    """A pickle of numpy arrays, lists and numbers, nothing else."""
    def find_class(self, module, name):
        if module.split(".")[0] == "numpy" and name in ("_reconstruct", "ndarray", "dtype", "scalar", "_frombuffer"):
            return super().find_class(module, name)
        raise pickle.UnpicklingError(f"{module}.{name}")


def convert(folder, out):
    """The N64 version's files as one: per creature its triangles' corners (at rest, with their joint's place), joints,
    pages (-1: left as it was) and texture coordinates, and the pages, h x w x 4, 0 .. 31 and solid."""
    arrays = {}
    for name in sorted(set(NAMES.values()) | {"mutant"}):
        with open(os.path.join(folder, f"mk_{name}.pkl"), "rb") as f:
            o = Safe(f).load()
        arrays[name + "_at"] = np.array([r[0] for r in o["R"]], np.float32)
        arrays[name + "_joint"] = np.array([r[1] for r in o["R"]], np.int16)
        arrays[name + "_page"] = np.array([-1 if p is None else p[0] for p in o["out"]], np.int16)
        arrays[name + "_flat"] = np.array([x[1][0][:3] >> 3 if r[2] < 0 and p is None else [255] * 3
                                           for r, x, p in zip(o["R"], o["X"], o["out"])], np.uint8)
        arrays[name + "_uv"] = np.array([np.zeros((3, 2)) if p is None else np.array(p[1]) / 4 + .5 for p in o["out"]], np.float32)
        pages = []
        for texels, colours in o["P"]:
            c = np.array(colours, int)
            table = np.stack([c >> 11 & 31, c >> 6 & 31, c >> 1 & 31, c & 1], axis=1)
            pages.append(table[np.asarray(texels)].astype(np.uint8))
        arrays[name + "_pages"] = np.array(pages)
    np.savez_compressed(out, **arrays)
    print(f"{out}: {len(arrays) // 6} creatures")


class Skin:
    def __init__(self, file, name):
        self.at, self.joint, self.page, self.uv, self.flat, pages = (
            file[f"{name}_{k}"] for k in ("at", "joint", "page", "uv", "flat", "pages"))
        self.name, self.tint = name, None
        if name in TINTED:
            self.tint = np.concatenate([p[..., :3][p[..., 3] > 0] for p in pages]).mean(axis=0) * TINTED[name]
        self.pages = [texart.filled(p[..., :3].astype(float), p[..., 3] > 0) for p in pages]

    def joints(self, meshes):
        """{joint: {its triangle's corners in the mesh: the triangle}}"""
        out = {}
        for j, mesh in enumerate(meshes):
            mine = np.flatnonzero(self.joint == j)
            if not len(mine) or not mesh.faces:
                continue
            ours = np.array([mesh.vertices[k] for f in mesh.faces for k in f[1]])
            shift = self.at[mine].reshape(-1, 3).min(axis=0) - ours.min(axis=0)
            out[j] = {frozenset(map(tuple, np.round(self.at[i] - shift).astype(int).tolist())): (i, self.at[i] - shift) for i in mine}
        return out


def triangles_of(skin, there, corners):
    """The N64's one or two triangles of a face, each (number, its corners), and whether it has a picture there."""
    v = [tuple(c) for c in corners]
    for ways in ([v],) if len(v) == 3 else ([v[:3], [v[0], v[2], v[3]]], [[v[0], v[1], v[3]], v[1:]]):
        found = [there.get(frozenset(w)) for w in ways]
        if None not in found:
            return found, all(skin.page[i] >= 0 for i, _ in found)
    raise ValueError(f"a face the N64's model lacks: {v}")


def look(skin, found, corners, w, h):
    """The picture of a face, its corners round it from the top left (the last twice: a triangle), h x w x 3."""
    p = np.array(corners, float)
    n = SAMPLES
    s, t = np.meshgrid((np.arange(w * n) + .5) / (w * n), (np.arange(h * n) + .5) / (h * n))
    s, t = s.reshape(-1, 1), t.reshape(-1, 1)
    at = (p[0] * (1 - s) + p[1] * s) * (1 - t) + (p[3] * (1 - s) + p[2] * s) * t
    best, rgb = np.full(len(at), -np.inf), np.zeros((len(at), 3))
    for i, tri in found:
        a, b = tri[1] - tri[0], tri[2] - tri[0]
        k = np.linalg.lstsq(np.stack([a, b], axis=1), (at - tri[0]).T, rcond=None)[0].T
        bary = np.concatenate([1 - k.sum(axis=1, keepdims=True), k], axis=1)
        inside = bary.min(axis=1)
        bary = np.maximum(bary, 0)
        uv = (bary / bary.sum(axis=1, keepdims=True)) @ skin.uv[i]
        page = skin.pages[skin.page[i]]
        x, y = (np.clip(uv[:, c].astype(int), 0, 63) for c in (0, 1))
        better = inside > best
        rgb[better], best[better] = page[y, x][better], inside[better]
    rgb = rgb.reshape(h, n, w, n, 3).mean(axis=(1, 3))
    across, down = ((np.diff(rgb, axis=k) ** 2).mean() + .02 if rgb.shape[k] > 1 else .02 for k in (1, 0))
    if max(across, down) > STREAKS[0] * min(across, down) < STREAKS[0] * STREAKS[1]:
        k = int(across > down)
        m = np.arange(rgb.shape[k])
        near = np.exp(-.5 * ((m[:, None] - m[None]) / (len(m) / 6)) ** 2)
        rgb = np.moveaxis(np.tensordot(near / near.sum(axis=1, keepdims=True), rgb, axes=(1, k)), 0, k)
    return rgb


def old_texture(lvl, kind, flags):
    """A face's object texture's number, its tile and where on it, 0 .. 1, each of the face's corners lies."""
    if kind == trsat.MESH_T_TEX_WHOLE or kind not in trsat.MESH_TRIANGLES:
        number = flags & 0x1FFF if kind == trsat.MESH_T_TEX_WHOLE else flags >> 4
        left = float(kind in FLIPPED)
        return number, lvl.object_textures[number]["tile"], [(left, 0.), (1 - left, 0.), (1 - left, 1.), (left, 1.)]
    way = diet.TRIANGLE_ARRANGEMENT[flags >> 12]
    at = [(0., 1.), (0., 0.), (1., 1.)] if way & 1 else [(0., 0.), (1., 0.), (0., 1.)]
    if way & 2:
        at[1], at[2] = at[2], at[1]
    return flags & 0xFFF, lvl.object_textures[flags & 0xFFF]["sub"][diet.TRIANGLE_VARIANT[flags >> 12] - 1], at


def patterned(lvl, face, idx, picture, softly):
    """A picture with the light and dark of the face's old one, idx its corners round the picture."""
    kind, was, flags = face
    number, tile, at = old_texture(lvl, kind, flags)
    t = lvl.object_textures[number]
    pix, lut = tile * 8, (t["clut"] + tile & 0xFFFF) * 8
    texels = texart.texels_of(bytes(lvl.object_tex_data[pix:pix + t["w"] * t["h"] // 2]), t["w"], t["h"])
    light = texart.to_rgb(struct.unpack_from(">16H", lvl.object_tex_data, lut))[texels].mean(axis=2)
    shown = texels != 15 if kind in trsat.MESH_TRIANGLES and kind != trsat.MESH_T_TEX_WHOLE else np.ones(texels.shape, bool)
    light = np.where(shown, light / max(light[shown].mean(), 1), 1)
    if softly:
        light = np.clip(light, *SOFTLY)
    where = dict(zip(was, at))
    c = np.array([where[v] for v in idx] + [where[idx[-1]]] * (len(idx) == 3))
    h, w = picture.shape[:2]
    s, t = np.meshgrid((np.arange(w * SAMPLES) + .5) / (w * SAMPLES), (np.arange(h * SAMPLES) + .5) / (h * SAMPLES))
    s, t = s[..., None], t[..., None]
    uv = (c[0] * (1 - s) + c[1] * s) * (1 - t) + (c[3] * (1 - s) + c[2] * s) * t
    x, y = (np.clip((uv[..., k] * n).astype(int), 0, n - 1) for k, n in ((0, light.shape[1]), (1, light.shape[0])))
    drawn = light[y, x].reshape(h, SAMPLES, w, SAMPLES).mean(axis=(1, 3))
    return np.clip(picture * drawn[..., None], 0, 31)


def plain(skin, found, own):
    """The colour for a face left plain on the N64, own the Saturn's, or None: that stays."""
    there = skin.flat[found[0][0]].astype(float)
    if skin.tint is not None:
        return skin.tint
    return there if np.abs(there - texart.to_rgb([own])[0]).max() <= SAME_COLOUR else None


def turned(corners, order):
    """A face's corners taken round so that its lines run along its long side: few long ones."""
    p = np.array(corners, float)
    side = lambda a, b: np.linalg.norm(p[a] - p[b])
    if len(order) == 3:
        k = max(range(3), key=lambda k: side(k, (k + 1) % 3))
    else:
        k = int(side(1, 2) + side(3, 0) > side(0, 1) + side(2, 3))
    return order[k:] + order[:k]


def size(corners, density):
    p = np.array(corners, float)
    across = max(math.dist(p[0], p[1]), math.dist(p[3], p[2]))
    down = max(math.dist(p[1], p[2]), math.dist(p[0], p[3]))
    return min(64, 8 * max(1, round(across * density / 8))), min(64, max(4, 4 * round(down * density / 4)))


@functools.lru_cache(None)
def means(n, m):
    """n texels brought to m, each the mean of what it covers: m x n."""
    edge = np.arange(m + 1) * n / m
    k = np.arange(n)
    return np.array([np.clip(np.minimum(k + 1, hi) - np.maximum(k, lo), 0, 1) * m / n for lo, hi in zip(edge, edge[1:])])


def smaller(picture, w, h):
    return np.stack([means(picture.shape[0], h) @ picture[..., c] @ means(picture.shape[1], w).T for c in range(3)], axis=2)


def choices(picture, area):
    """(bytes, how far off on all its face, w, h) for each size the picture could have."""
    h, w = picture.shape[:2]
    out = []
    for m in (v for v in WIDTHS if v <= w):
        for n in (v for v in HEIGHTS if v <= h):
            small = smaller(picture, m, n)
            again = small[np.arange(h) * n // h][:, np.arange(w) * m // w]
            out.append((m * n // 2, ((again - picture) ** 2).mean() * area, m, n))
    return out


def fitted(groups, budget):
    """A size for each picture, {number: (w, h)}: what its bytes are worth, the same for all, so that they fit."""
    every = [choices(picture, area) for picture, area in groups]
    low, high = 0., 1e9
    for _ in range(40):
        worth = (low * high) ** .5 if low else high / 1e3
        picked = [min(c, key=lambda v: v[1] + worth * v[0]) for c in every]
        if sum(p[0] for p in picked) > budget:
            low = worth
        else:
            high, best = worth, picked
        if low and high / low < 1.02:
            break
    return [(w, h) for _, _, w, h in best]


def eyed(picture):
    """Whether it has a yellow eye on it: that is kept, however few the pictures are."""
    r, g, b = np.moveaxis(picture, 2, 0)
    return (EYE[0] < r) & (g > .7 * r) & (b < .4 * r)


def mark(picture, skin):
    """What joined compares of it: small, and where a pattern goes on its hue too, and far from all without an eye."""
    small = smaller(picture, MARK, MARK)
    if skin.name in PATTERNED:      # differences under a pattern show more
        small = small * 1.8
    hue = np.stack([small[..., 0] - small[..., 1], small[..., 1] - small[..., 2]], axis=2) * (skin.name in PATTERNED)
    return np.concatenate([small, hue, np.full((MARK, MARK, 1), 100. * (skin.name in PATTERNED and eyed(picture).mean() > EYE[1]))], axis=2) * 2 ** .5     # six channels, three of them mostly 0


def joined(marks, apart):
    """Pictures (MARK each way) less than apart (of 31) from a larger face's, as they are or mirrored, give way to it, whatever their
    size: for each its group and whether it is mirrored there; each group's first. The largest faces' come first."""
    marks = np.array(marks)
    groups, where = [], []
    for k, mark in enumerate(marks):
        if groups:
            off = (((marks[groups][:, None] - np.stack([mark, mark[:, ::-1]])[None]) ** 2).mean(axis=(2, 3, 4)))
            g, flip = np.unravel_index(off.argmin(), off.shape)
            if off[g, flip] < apart ** 2:
                where.append((int(g), bool(flip)))
                continue
        where.append((len(groups), False))
        groups.append(k)
    return where, groups


def gain(lvl, old, faces, pictures, lit):
    """How much brighter pictures have to be to be as bright as the faces' old ones on the whole (their strongest
    channel), at most BRIGHTER: the game's light is added and taken away, so a dark creature goes dark twice."""
    means = {}

    def mean(kind, flags):
        if kind in FLAT:
            return texart.to_rgb([lit(flags)])[0]
        whole, three = kind == trsat.MESH_T_TEX_WHOLE, kind in trsat.MESH_TRIANGLES
        t = lvl.object_textures[flags & 0x1FFF if whole else flags & 0xFFF if three else flags >> 4]
        if id(t) not in means:
            pix, lut = t["tile"] * 8, (t["clut"] + t["tile"] & 0xFFFF) * 8
            texels = texart.texels_of(bytes(lvl.object_tex_data[pix:pix + t["w"] * t["h"] // 2]), t["w"], t["h"])
            means[id(t)] = texart.to_rgb(struct.unpack_from(">16H", lvl.object_tex_data, lut))[texels].mean(axis=(0, 1))
        return means[id(t)]
    was = sum(f[5] * mean(*o) for f, o in zip(faces, old))
    now = sum(f[5] * texart.to_rgb([lit(texart.from_rgb(p.mean(axis=(0, 1))))])[0] for f, p in zip(faces, pictures))
    return float(np.clip(was.max() / now.max(), 1, BRIGHTER))


def tables(pictures):
    """Up to TABLES lists of 14 colours and which each picture takes."""
    flat = [p.reshape(-1, 3) for p in pictures]
    marks = np.array([[*p.mean(axis=0), *p.std(axis=0)] for p in flat])
    count = min(TABLES, len(pictures))
    picked = [int(np.argmax([len(p) for p in flat]))]
    while len(picked) < count:          # the first ones far apart
        picked.append(int(np.argmax(np.min([((marks - marks[k]) ** 2).sum(axis=1) for k in picked], axis=0))))
    of = np.argmin([((marks - marks[k]) ** 2).sum(axis=1) for k in picked], axis=0)
    for _ in range(6):
        made = [texart.kmeans_colors(np.concatenate([p for p, t in zip(flat, of) if t == k]), 14) if (of == k).any() else None
                for k in range(count)]
        off = np.array([[np.inf if c is None else ((p[:, None] - np.round(c)[None]) ** 2).sum(axis=2).min(axis=1).sum() for c in made]
                        for p in flat])
        now = off.argmin(axis=1)
        if (now == of).all():
            break
        of = now
    return made, of


FLIPPED = (trsat.MESH_R_FLIP_TEX, trsat.MESH_R_FLIP_TRANSP)


def old_bytes(lvl, faces, others):
    """What the textures of the faces take in VDP1's memory now that none of the others has, and how many textures
    all of theirs are for the renderer."""
    def seen(faces):
        for kind, idx, flags in faces:
            if kind in FLAT:
                continue
            whole = kind == trsat.MESH_T_TEX_WHOLE
            three = not whole and kind in trsat.MESH_TRIANGLES
            t = lvl.object_textures[flags & 0x1FFF if whole else flags & 0xFFF if three else flags >> 4]
            tile = t["sub"][diet.TRIANGLE_VARIANT[flags >> 12] - 1] if three else t["tile"]
            turned_too = kind in (trsat.MESH_R_TEX, trsat.MESH_R_TRANSP) and t["h"] >= 2 * t["w"] and t["h"] % 8 == 0    # a transposed copy
            size = t["w"] * t["h"] // 2
            lut = (t["clut"] + tile & 0xFFFF) * 8
            yield (tile, turned_too, kind in FLIPPED, kind in CLEAR), turned_too, *(
                lvl.object_tex_data[at:at + n] for at, n in ((tile * 8, size), (lut, 32)))
    def parts(textures):        # equal ones are stored once (Textures.drop_unread)
        return {x for _, turned_too, pixels, table in textures
                for x in [pixels, table, *[("turned", pixels)] * turned_too]}
    mine, theirs = list(seen(faces)), list(seen(others))
    freed = parts(mine) - parts(theirs)
    return (sum(len(x[1] if isinstance(x, tuple) else x) for x in freed),
            len({x[0] for x in mine} - {x[0] for x in theirs}))


class Room:
    """The level's object texture data with what the faces' textures alone read free for others: the whole of it has to
    fit VDP1's memory for the packer, which drops what nothing reads only later."""

    def __init__(self, lvl, faces):
        self.data = bytearray(lvl.object_tex_data)
        number = lambda kind, flags: (flags & 0x1FFF if kind == trsat.MESH_T_TEX_WHOLE else
                                      flags & 0xFFF if kind in trsat.MESH_TRIANGLES else flags >> 4)
        theirs = {number(kind, flags) for kind, _, flags in faces if kind not in FLAT}
        state = np.zeros(len(self.data) + 1, np.uint8)
        for which, value in ((True, 1), (False, 0)):        # any other texture's stays
            for i, t in enumerate(lvl.object_textures):
                if (i in theirs) == which:
                    for tile in {t["tile"], *t["sub"]}:
                        lut = (t["clut"] + tile & 0xFFFF) * 8
                        state[tile * 8:tile * 8 + t["w"] * t["h"] // 2] = state[lut:lut + 32] = value
        state[-1] = 0
        edges = np.flatnonzero(np.diff(np.concatenate([[0], state])))
        self.free = [[int(a), int(b)] for a, b in zip(edges[::2], edges[1::2])]

    def put(self, blob, step):
        """Where the bytes lie now, at a multiple of step."""
        for span in self.free:
            at = -(-span[0] // step) * step
            if at + len(blob) <= span[1]:
                self.data[at:at + len(blob)] = blob
                self.free.append([at + len(blob), span[1]])
                span[1] = at
                return at
        self.data.extend(bytes(-len(self.data) % step))
        self.data.extend(blob)
        return len(self.data) - len(blob)


def written(mesh):
    """A mesh as MESHDATA has it, its faces in their order."""
    out = struct.pack(">4hHh", *mesh.center, mesh.radius, mesh.flags, len(mesh.vertices))
    out += b"".join(struct.pack(">3h", *v) for v in mesh.vertices)
    if mesh.normals:
        out += struct.pack(">h", len(mesh.vertices)) + b"".join(struct.pack(">3h", *n) for n in mesh.normals)
    else:
        out += struct.pack(">h", -len(mesh.vertices)) + struct.pack(f">{len(mesh.vertices)}h", *mesh.intensities)
    runs = [(kind, list(faces)) for kind, faces in itertools.groupby(mesh.faces, key=lambda f: f[0])]
    out += struct.pack(">2H", len(mesh.faces), len(runs))
    for kind, faces in runs:
        out += struct.pack(">2H", kind, len(faces))
        for _, idx, flags in faces:
            out += struct.pack(f">{len(idx) + 1}H", *[i << 5 for i in idx], flags)
    return out


def skinned(lvl, path, lit, extra=0):
    """The level's creatures in the file's pictures: their meshes in mesh_data again with faces on object textures of
    their own, appended to the level's. lit(colour): a 15-bit colour at the level's base light. extra: how many bytes
    more than now they may take in VDP1's memory."""
    with np.load(path) as file:
        file = {k: file[k] for k in file.files}
    meshes = [trsat.Mesh(lvl.mesh_data, at) for at in lvl.mesh_offsets]
    jobs, done = {}, set()
    for m in lvl.models:
        name = "mutant" if m["type"] == 20 and lvl.name in MUTANTS else NAMES.get(m["type"])
        mine = range(m["start"], m["start"] + m["count"])
        if not name or lvl.mesh_offsets[mine[0]] in done:
            continue
        done |= {lvl.mesh_offsets[i] for i in mine}
        skin = Skin(file, name)
        of, faces = jobs.setdefault(LIKE.get(name, name), ({}, []))
        of[name] = 0
        for j, there in skin.joints([meshes[i] for i in mine]).items():
            mesh = meshes[mine[j]]
            for k, (kind, idx, flags) in enumerate(mesh.faces):
                corners = [mesh.vertices[v] for v in idx]
                if kind in CLEAR:
                    continue
                found, new = triangles_of(skin, there, corners)
                colour = plain(skin, found, flags) if not new and kind in FLAT else None
                if new or colour is not None:
                    order = turned(corners, list(range(len(idx))))
                    round_ = [corners[v] for v in order]
                    area = sum(np.linalg.norm(np.cross(t[1] - t[0], t[2] - t[0])) for _, t in found)
                    faces.append((mine[j], k, [idx[v] for v in order], round_ + round_[2:] * (len(idx) == 3), found, area, skin, colour))
                    of[name] += 1
    if not jobs:
        return
    mine = {(i, k) for _, faces in jobs.values() for i, k, *_ in faces}
    new = {lvl.mesh_offsets[i] for i, _ in mine}
    budget, entries = old_bytes(lvl, [meshes[i].faces[k] for i, k in mine], [
        face for i, mesh in enumerate(meshes) for k, face in enumerate(mesh.faces)
        if (i, k) not in mine and (lvl.mesh_offsets[i] not in new or i in {j for j, _ in mine})])
    budget += extra - MARGIN
    sets, brighter = [], []
    for of, faces in jobs.values():
        faces.sort(key=lambda f: -f[5])
        sets.append((" and ".join(f"{name} ({n} faces)" for name, n in of.items()), faces,
                     [look(f[6], f[4], f[3], *size(f[3], FINEST)) if f[7] is None else np.full((2, 8, 3), f[7]) for f in faces]))
    shares = collections.Counter(old_texture(lvl, kind, flags)[0] for _, faces in jobs.values() for i, k, *_ in faces
                                 for kind, _, flags in [meshes[i].faces[k]] if kind not in FLAT)
    marks = []      # by these faces share a picture: what is under the pattern
    for _, faces, pictures in sets:
        bare = list(pictures)
        marks.append([None] * len(faces))
        for n, (i, k, idx, *_, skin, colour) in enumerate(faces):
            face = meshes[i].faces[k]
            if skin.name in PATTERNED and colour is None and face[0] not in FLAT:
                pictures[n] = patterned(lvl, face, idx, pictures[n],
                                        shares[old_texture(lvl, face[0], face[2])[0]] < PATTERNED[skin.name])
        for skin in {id(f[6]) for f in faces}:
            on = [k for k, f in enumerate(faces) if id(f[6]) == skin]
            up = gain(lvl, [meshes[faces[k][0]].faces[faces[k][1]][::2] for k in on],
                      [faces[k] for k in on], [pictures[k] for k in on], lit)
            for k in on:
                pictures[k] = np.minimum(pictures[k] * up, 31)
                marks[-1][k] = mark(np.minimum(bare[k] * up, 31), faces[k][6])
            brighter.append(f"{up:.2f}")
    low, high, split = ALIKE, 16., None
    for _ in range(7):      # as few as the old ones were: each costs the level's high work RAM
        apart = low if split is None else (low + high) / 2
        tried = [joined(seen, apart) for seen in marks]
        if sum(len(set(where)) for where, _ in tried) <= entries:
            split, high = tried, apart
            if apart == ALIKE:
                break
        else:
            split, low = split or tried, apart
    free = budget - 32 * sum(min(TABLES, len(groups)) for _, groups in split)
    areas = [[sum(f[5] for f, (g, _) in zip(faces, where) if g == n) * (EYES_WORTH if seen[k][0, 0, -1] else 1)
              for n, k in enumerate(groups)] for (_, faces, _), seen, (where, groups) in zip(sets, marks, split)]
    sizes = iter(fitted([(pictures[k], a) for (_, _, pictures), (_, groups), many in zip(sets, split, areas)
                         for k, a in zip(groups, many)], free))
    made = [(name, [(f, *w) for f, w in zip(faces, where)], [smaller(pictures[k], *next(sizes)) for k in groups])
            for (name, faces, pictures), (where, groups) in zip(sets, split)]
    took = sum(p.shape[0] * p.shape[1] // 2 for _, _, pictures in made for p in pictures)
    room, textures = Room(lvl, [meshes[i].faces[k] for i, k in mine]), list(lvl.object_textures)
    for name, faces, pictures in made:
        colours, of = tables(pictures)
        luts = {}
        for k, c in enumerate(colours):
            if c is None:
                continue
            words = [lit(texart.from_rgb(x)) for x in c]
            luts[k] = (room.put(struct.pack(">16H", words[0], *words, words[-1]), 32),    # 0 and 15 can be see-through and an end
                       [texart.from_rgb(x) for x in c])
        number = {}
        for g, picture in enumerate(pictures):
            lut, table = luts[of[g]]
            tile = room.put(texart.pack_texels(texart.nearest_colors(picture, table, range(14)) + 1), 8) // 8
            h, w = picture.shape[:2]
            t = dict(tile=tile, sub=[1] * 4, clut=(lut // 8 - tile) & 0xFFFF, w=w, h=h, i5=0)
            for flip in sorted({f[2] for f in faces if f[1] == g}):
                number[g, flip] = len(textures)
                textures.append(dict(t, flip=flip))
        for (i, k, idx, *_), g, flip in faces:
            n = number[g, flip]
            meshes[i].faces[k] = (trsat.MESH_R_TEX, tuple(idx), n << 4) if len(idx) == 4 else (trsat.MESH_T_TEX_WHOLE, tuple(idx), n)
    if len(room.data) > 0x80000 or len(textures) > 0xFFF:
        raise ValueError(f"{lvl.name}: no room for the creatures' pictures")
    lvl.object_tex_data, lvl.object_textures = bytes(room.data), textures
    blob, put = bytearray(lvl.mesh_data), {}
    for i in sorted({f[0][0] for _, faces, _ in made for f in faces}):
        blob.extend(bytes(-len(blob) % 4))
        put[lvl.mesh_offsets[i]] = len(blob)
        blob.extend(written(meshes[i]))
    lvl.mesh_data, lvl.mesh_offsets = bytes(blob), [put.get(at, at) for at in lvl.mesh_offsets]
    print(f"{lvl.name}: creatures in the N64 version's textures: " + ", ".join(
        f"{name} {len(pictures)} pictures" for name, _, pictures in made)
        + f"; {took} bytes of {free}, {sum(len({f[1:] for f in faces}) for _, faces, _ in made)} textures where {entries} were, brighter {' '.join(brighter)}")


if __name__ == "__main__":
    convert(*sys.argv[1:3])
