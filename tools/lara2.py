"""Lara's hair drawn back and her bust rounded, as Tomb Raider 2 shapes them, on the Saturn's own Lara
(tools/braid.py). The shapes are read from the builder's own copy of a level of the PC's Tomb Raider 2
(tools/tr2pc.py) as the level is packed: nothing of that game is in this repository.

Her face and her joints are the same in both games, corner for corner, so the two fit without a seam:
  head(...)   her own face as it is; the rest of the head TR2's, in the Saturn's hair, its hairline's picture
              in her own skin's and hair's colours
  torso(...)  her own neck, back, pack and waist; the front and the sides TR2's, painted with what was there:
              each texel is the old torso's nearest one, so every outfit keeps its own (the gym's, the torn, gold)

New pictures go after the level's object textures and use its colour tables, so nothing else changes colour."""
import math
import struct

import numpy as np

import tr2pc
import trsat

LARA, TORSO, HEAD = 0, 7, 14        # TR2's item, and its meshes
SAME = 3.3              # corners this near are the same one in both games
FLATTEST = 0.80         # two triangles make one quad if their normals' product is over this
DENSITY = 0.42          # texels to a unit, about the old torso's
PLAIN = 6.0             # a picture whose texels differ from their mean by less is a colour
PLAIN_CLOTH = 2.0       # ... on her torso, whose front's own green is only some 4 off its sides' bluer flat one


# --- what a mesh is painted with --------------------------------------------------------------------------

def rgb(words):
    w = np.asarray(words, np.int64)
    return np.stack([w & 31, w >> 5 & 31, w >> 10 & 31], -1) * 255.0 / 31


VARIANT = {0: 0, 10: 0, 2: 1, 8: 1, 4: 2, 14: 2, 6: 3, 12: 3}      # a triangle's flags' top bits -> its tile
CORNERS = {0: ((0, 0), (1, 0), (0, 1)), 1: ((0, 1), (0, 0), (1, 1)),
           2: ((0, 0), (0, 1), (1, 0)), 3: ((0, 1), (1, 1), (0, 0))}
ARRANGED = {0: 0, 4: 0, 10: 2, 14: 2, 2: 1, 6: 1, 8: 3, 12: 3}


class Paint:
    """Triangles with their pictures, to be asked for the colour at the nearest place on them."""

    def __init__(self):
        self.points, self.uvs, self.images, self.tables = [], [], [], set()

    def add(self, corners, uv, image):
        for k in range(1, len(corners) - 1):
            self.points.append([corners[0], corners[k], corners[k + 1]])
            self.uvs.append([uv[0], uv[k], uv[k + 1]])
            self.images.append(image)

    def add_face(self, lvl, mesh, face, flat):
        """A face of the Saturn's. flat: the colour a flat one is drawn in."""
        kind, idx, flags = face
        corners = [mesh.vertices[i] for i in idx]
        if kind in (trsat.MESH_T_COLOR, trsat.MESH_R_COLOR):
            return self.add(corners, [(0, 0)] * len(idx), rgb([[flat(flags)]]))
        if kind in (trsat.MESH_T_TEX, trsat.MESH_T_TEX_TRANSP):
            t, uv = lvl.object_textures[flags & 0xFFF], CORNERS[ARRANGED[flags >> 12]]
            tile = t["sub"][VARIANT[flags >> 12]]
        else:
            t = lvl.object_textures[flags & 0x1FFF if kind == trsat.MESH_T_TEX_WHOLE else flags >> 4]
            uv = ((1, 0), (0, 0), (0, 1), (1, 1)) if kind in (trsat.MESH_R_FLIP_TEX, trsat.MESH_R_FLIP_TRANSP) else \
                ((0, 0), (1, 0), (1, 1), (0, 1))
            tile = t["tile"]
        lut = ((t["clut"] + tile) & 0xFFFF) * 8
        self.tables.add(lut)
        b = np.frombuffer(bytes(lvl.object_tex_data[tile * 8:tile * 8 + t["w"] * t["h"] // 2]), np.uint8)
        texels = np.stack([b >> 4, b & 15], 1).reshape(t["h"], t["w"])
        self.add(corners, uv[:len(idx)], rgb(struct.unpack_from(">16H", lvl.object_tex_data, lut))[texels])

    def at(self, places):
        """The colours at the places (n x 3) nearest on the triangles."""
        a, b, c = np.moveaxis(np.array(self.points, float), 1, 0)
        best, out = np.full(len(places), 1e18), np.zeros((len(places), 3))
        for k in range(len(a)):
            w = nearest(places, a[k], b[k], c[k])
            d = ((w @ np.array([a[k], b[k], c[k]]) - places) ** 2).sum(1)
            closer = d < best - 1e-6
            if closer.any():
                best[closer] = d[closer]
                uv, image = w[closer] @ np.array(self.uvs[k], float), self.images[k]
                h, wide = image.shape[:2]
                out[closer] = image[np.clip((uv[:, 1] * h).astype(int), 0, h - 1),
                                    np.clip((uv[:, 0] * wide).astype(int), 0, wide - 1)]
        return out


def nearest(p, a, b, c):
    """The weights of a, b and c at the triangle's place nearest each of p."""
    def edge(u, v):
        t = np.clip((p - u) @ (v - u) / max((v - u) @ (v - u), 1e-9), 0, 1)
        return t, ((u + t[:, None] * (v - u) - p) ** 2).sum(1)
    n = np.cross(b - a, c - a)
    area = n @ n
    out = np.zeros((len(p), 3))
    if area > 1e-9:
        out[:, 1] = np.cross(p - a, c - a) @ n / area
        out[:, 2] = np.cross(b - a, p - a) @ n / area
        out[:, 0] = 1 - out[:, 1] - out[:, 2]
    outside = (out < 0).any(1) | (area <= 1e-9)
    edges = [(edge(a, b), 0, 1), (edge(b, c), 1, 2), (edge(c, a), 2, 0)]
    which = np.argmin([e[0][1] for e in edges], 0)
    for k, ((t, _), i, j) in enumerate(edges):
        on = outside & (which == k)
        out[on] = 0
        out[on, i], out[on, j] = 1 - t[on], t[on]
    return out


class Pictures:
    """New object textures of a level, each once."""

    def __init__(self, lvl):
        self.lvl, self.data, self.textures, self.made = lvl, bytearray(lvl.object_tex_data), [], {}

    def face(self, corners, paint, flats, plain=PLAIN):
        """The kind and flags of a face between the corners (three or four) painted as paint has it: a colour
        of flats' ({a face's flags: its colour}) where that is all there is, within plain."""
        p = np.array(corners if len(corners) == 4 else [*corners, corners[2]], float)
        across = max(math.dist(p[0], p[1]), math.dist(p[3], p[2]))
        down = max(math.dist(p[1], p[2]), math.dist(p[0], p[3]))
        w, h = 8 * max(1, round(across * DENSITY / 8)), max(4, 2 * round(down * DENSITY / 2))
        s, t = np.meshgrid((np.arange(w) + 0.5) / w, (np.arange(h) + 0.5) / h)
        s, t = s.reshape(-1, 1), t.reshape(-1, 1)
        seen = paint.at((p[0] * (1 - s) + p[1] * s) * (1 - t) + (p[3] * (1 - s) + p[2] * s) * t)
        quad = len(corners) == 4
        if flats:
            flags, off = min(((f, np.abs(seen - c).mean()) for f, c in flats.items()), key=lambda v: v[1])
            if off < plain or not paint.tables:
                return (trsat.MESH_R_COLOR if quad else trsat.MESH_T_COLOR), flags
        found = None
        for lut in sorted(paint.tables):
            words = struct.unpack_from(">16H", self.data, lut)
            held = [i for i in range(1, 15) if words[i] & 0x8000]   # 0 and 15 can be see-through and an end
            if held:
                d = ((seen[:, None] - rgb([words[i] for i in held])[None]) ** 2).sum(2)
                off = d.min(1).sum()
                if found is None or off < found[0]:
                    found = off, lut, np.array(held)[d.argmin(1)]
        _, lut, texels = found
        texels = texels.astype(np.uint8)
        key = (lut, w, h, (texels[0::2] << 4 | texels[1::2]).tobytes())
        if key not in self.made:
            self.data.extend(bytes(-len(self.data) % 8))
            tile = len(self.data) // 8
            self.data.extend(key[3])
            if tile + w * h // 16 > 0xFFFF:
                raise ValueError(f"{self.lvl.name}: no room for Lara's new pictures")
            self.made[key] = len(self.lvl.object_textures) + len(self.textures)
            self.textures.append(dict(tile=tile, sub=[1] * 4, clut=(lut // 8 - tile) & 0xFFFF, w=w, h=h, i5=0))
        tex = self.made[key]
        return (trsat.MESH_R_TEX, tex << 4) if quad else (trsat.MESH_T_TEX_WHOLE, tex)

    def store(self):
        self.lvl.object_tex_data = bytes(self.data)
        self.lvl.object_textures = self.lvl.object_textures + self.textures


# --- shapes -----------------------------------------------------------------------------------------------

def normal(vertices, idx):
    a, b, c = (np.array(vertices[i], float) for i in idx[:3])
    n = np.cross(b - a, c - a)
    return n / max(np.linalg.norm(n), 1e-9)


def joined(vertices, faces):
    """Faces [(corners, group)], the triangles of a group two and two made quads where they are flat enough."""
    tris = [(i, f) for i, f in enumerate(faces) if len(f[0]) == 3]
    edges = {}
    for i, (idx, group) in tris:
        for k in range(3):
            edges[(idx[k], idx[(k + 1) % 3], group)] = (i, idx[(k + 2) % 3])
    pairs = []
    for (a, c, group), (i, d) in edges.items():
        if (c, a, group) not in edges or a > c:
            continue
        j, b = edges[(c, a, group)]
        quad = (a, b, c, d)     # c a b one triangle, a c d the other
        n = [normal(vertices, (quad[k], quad[(k + 1) % 4], quad[(k + 2) % 4])) for k in range(4)]
        flat = min(n[p] @ n[q] for p in range(4) for q in range(p))
        if flat > FLATTEST:
            sides = [math.dist(vertices[quad[k]], vertices[quad[(k + 1) % 4]]) for k in range(4)]
            pairs.append((-flat + 0.1 * max(sides) / max(min(sides), 1), i, j, quad, group))
    # the triangles with the fewest partners choose first, so few are left over
    out, left = [], {i for i, _ in tris}
    while pairs:
        ways = {}
        for p in pairs:
            for i in p[1:3]:
                ways[i] = ways.get(i, 0) + 1
        best = min(pairs, key=lambda p: (min(ways[p[1]], ways[p[2]]), p[0]))
        out.append((best[3], best[4]))
        left -= {best[1], best[2]}
        pairs = [p for p in pairs if p[1] in left and p[2] in left]
    return [f for i, f in enumerate(faces) if len(f[0]) == 4 or i in left] + out


def kept(mesh, vertices, normals, faces):
    """mesh with these faces, and only the vertices they use."""
    used = sorted({i for f in faces for i in f[1]})
    place = {i: k for k, i in enumerate(used)}
    mesh.vertices = [tuple(vertices[i]) for i in used]
    mesh.normals = [tuple(normals[i]) for i in used]
    mesh.faces = [(kind, tuple(place[i] for i in idx), flags) for kind, idx, flags in faces]


def unit(normals):
    """Normals as the Saturn has them, 1 << 14 long."""
    out = []
    for n in normals:
        size = max(math.sqrt(sum(c * c for c in n)), 1)
        out.append(tuple(round(c * 16383 / size) for c in n))
    return out


# TR2's torso: the bust's own corners, and which of the Saturn's its others are
BUST = range(22, 54)
BODY = {0: 0, 1: 1, 2: 4, 3: 5, 4: 6, 5: 7, 6: 8, 7: 9, 8: 10, 9: 11, 10: 9, 11: 8}
TIP = {12: (-47, -100, 61), 13: (47, -100, 61)}     # the Saturn's bust: two points
BACKS = ({8, 9, 10, 11}, {6, 7, 10, 11}, {4, 5, 6, 7})      # the faces that stay among those round the trunk


def is_torso(mesh):
    return len(mesh.vertices) >= 26 and all(mesh.vertices[k] == v for k, v in TIP.items())


def torso(lvl, mesh, theirs, pictures, flat):
    """The Saturn's torso with TR2's front and sides."""
    own, old = [], []
    for f in mesh.faces:
        (old if set(f[1]) <= set(range(14)) and set(f[1]) not in BACKS else own).append(f)
    if not old:
        return
    paint = Paint()
    for f in old:
        paint.add_face(lvl, mesh, f, flat)
    flats = {f[2]: rgb([flat(f[2])]) for f in old if f[0] in (trsat.MESH_T_COLOR, trsat.MESH_R_COLOR)}
    n = len(mesh.vertices)
    vertices = list(mesh.vertices) + [theirs.vertices[i] for i in BUST]
    normals = list(mesh.normals) + unit(theirs.normals[i] for i in BUST)
    place = {**BODY, **{i: n + k for k, i in enumerate(BUST)}}
    faces = []
    for idx, _, _ in theirs.faces:
        if not set(idx) <= set(place):
            continue
        idx = [place[i] for i in idx]
        idx = tuple(v for k, v in enumerate(idx) if v != idx[k - 1])
        if len(set(idx)) == len(idx) >= 3 and set(idx) not in BACKS:
            faces.append((idx, 0))
    for idx, _ in joined(vertices, faces):
        kind, flags = pictures.face([vertices[i] for i in idx], paint, flats, PLAIN_CLOTH)
        own.append((kind, idx, flags))
    kept(mesh, vertices, normals, own)


def tone(lvl2, face):
    """The mean colour of a face of TR2's."""
    _, textured, number = face
    if not textured:
        return lvl2.palette[number].astype(float)
    return picture2(lvl2, face)[1].reshape(-1, 3).mean(0)


def picture2(lvl2, face):
    """A textured face of TR2's: its corners' places in its picture, and the picture."""
    idx, _, number = face
    t = lvl2.textures[number]
    uv = np.array(t.corners[:len(idx)]) / 256.0
    lo, hi = np.floor(uv.min(0)).astype(int), np.ceil(uv.max(0)).astype(int)
    hi = np.maximum(hi, lo + 1)
    return (uv - lo) / (hi - lo), lvl2.palette[lvl2.pages[t.page][lo[1]:hi[1], lo[0]:hi[0]]].astype(float)


HAIRLINE = {36: 3, 33: 11, 34: 12}      # corners TR2 has more round her face: hers there, so no gap shows
FRONT = {0, 1, 2, 3, 4, 7, *range(10, 22), 32, 33, 34, 35, 42}
SIDES = {28, 29}        # the Saturn's corners in front of her ears
CHEEK = {4, 13, 17}     # a face of the Saturn's in the plain colour of her skin
LIGHT = np.array([0.3, 0.6, 0.1])
RING = {43, 44, 45, 46, 47, 49, 50, 53, 54, 56}     # the band round the hair gathered at the back


def head(lvl, mesh, theirs, lvl2, pictures, flat, hair, band):
    """The Saturn's face on TR2's head. hair, band: what the hair and the band round it are drawn with, each
    (True, an object texture) or (False, a colour)."""
    vertices = [theirs.vertices[HAIRLINE.get(i, i)] for i in range(len(theirs.vertices))]
    near = {}
    for k, v in enumerate(mesh.vertices):
        d, i = min((math.dist(v, w), i) for i, w in enumerate(vertices))
        if d <= SAME:
            near[k] = i
    # her face, whole, for TR2's faces between FRONT's corners
    face = [f for f in mesh.faces if all(i in near for i in f[1]) and
            not (hair[0] and f[0] == trsat.MESH_T_TEX and f[2] & 0xFFF == hair[1])]

    def drawn(quad, what):
        if what[0]:
            return (trsat.MESH_R_TEX, what[1] << 4) if quad else (trsat.MESH_T_TEX_WHOLE, what[1])
        return (trsat.MESH_R_COLOR if quad else trsat.MESH_T_COLOR), what[1]

    out, groups = [(kind, tuple(near[i] for i in idx), flags) for kind, idx, flags in face], []
    sides = []
    tones = {f: tone(lvl2, f) @ LIGHT for f in theirs.faces}
    dark, light = min(tones.values()), sorted(tones.values())[-10]
    for f in theirs.faces:
        idx = tuple(HAIRLINE.get(i, i) for i in f[0])
        if len(set(idx)) < 3 or set(f[0]) <= FRONT:
            continue
        if set(idx) <= RING:
            groups.append((idx, "band"))
        elif tones[f] < dark + 0.25 * (light - dark):
            groups.append((idx, "hair"))
        else:
            groups.append((idx, "side"))
            sides.append((idx, *f[1:]))
    # the hairline: TR2's picture from its dark to its light, in this head's hair and skin
    paint, skin = Paint(), Paint()
    flats = {}
    for f in mesh.faces:
        if f[0] in (trsat.MESH_T_COLOR, trsat.MESH_R_COLOR):
            flats[f[2]] = rgb([flat(f[2])])
        elif SIDES & set(f[1]) and (f[0] != trsat.MESH_T_TEX or f[2] & 0xFFF != hair[1]):
            skin.add_face(lvl, mesh, f, flat)       # for the colour tables of her own hairline
    if hair[0]:
        t = lvl.object_textures[hair[1]]
        words = struct.unpack_from(">16H", lvl.object_tex_data, ((t["clut"] + t["tile"]) & 0xFFFF) * 8)
        shades = rgb(words[1:15])
        low = shades[np.argsort(shades @ LIGHT)[:7]].mean(0)
        high = next(rgb([flat(f[2])])[0] for f in mesh.faces if set(f[1]) == CHEEK)
        lights = np.concatenate([(picture2(lvl2, f)[1] @ LIGHT).ravel() for f in sides])
        light = np.percentile(lights[lights > (dark + light) / 2], 25)      # her bare skin
        for f in sides:
            if f[1]:
                uv, image = picture2(lvl2, f)
                k = np.clip((image @ LIGHT - dark) / (light - dark), 0, 1)[..., None]
                paint.add([vertices[i] for i in f[0]], uv, low + k * (high - low))
        paint.tables = skin.tables
    for idx, group in joined(vertices, groups):
        if group == "side" and hair[0]:
            kind, flags = pictures.face([vertices[i] for i in idx], paint, flats)
        else:
            quad = len(idx) == 4
            # the hair's strands run down its picture: its top the corners farthest forward and up
            turns = [idx[k:] + idx[:k] for k in range(len(idx))] if quad else [idx]
            idx = min(turns, key=lambda q: sum(vertices[q[k]][1] - vertices[q[k]][2] for k in (0, 1)))
            kind, flags = drawn(quad, band if group == "band" else hair)
        out.append((kind, idx, flags))
    kept(mesh, vertices, unit(theirs.normals), out)


class Shapes:
    """TR2's torso and head, from a level of it."""

    def __init__(self, path):
        self.level = tr2pc.Level(path)
        self.torso, self.head = self.level.mesh(LARA, TORSO), self.level.mesh(LARA, HEAD)
        if (len(self.torso.vertices), len(self.head.vertices)) != (70, 61):
            raise ValueError(f"{path}: not the Lara this takes her shapes from (one of The Great Wall is)")
