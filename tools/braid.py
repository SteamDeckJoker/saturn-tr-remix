"""Lara's braid (openlara/braid.h swings and draws it), and the back of her head shaped for it.

The Saturn's Lara wears her hair tied up in a banded club at the back of her head. add(lvl) reshapes each of
the level's meshes that is her head: the club drawn up into a stump the braid grows from, its bands' faces
in the texture of the hair above them. Then it gives the level a model LARA_BRAID, with nothing of the
game's in it but that hair's texture number or colour: SEGMENTS meshes, drawn with the hair on her own head, so the
braid is its colour in every set of levels. Where the level's golden Lara (Midas) or another special model
has hair of its own, as many again with that. (The Lost Valley's disc file holds a braid the game never
draws, the only level with one; this one takes its place.)

Where the builder has a level of the PC's Tomb Raider 2 (LARA2, its path; the Makefile finds it), the heads
and torsos take that game's shape instead of the stump: tools/lara2.py.

The model's nodes aren't joints but what braid.h reads (NODE_*): where the braid is fixed to the head, a
segment's length, and boxes round her head, torso and hips, which push it out. BRAID=0 in the environment
packs the level without any of it, and the game then draws none."""
import math
import os
import struct

import lara2
import trsat

ITEM = trsat.item_types()
JOINT_HIPS, JOINT_TORSO, JOINT_HEAD, JOINTS = 0, 7, 14, 15      # openlara/common.h LaraJoint
MAX_MESHES = 512        # common.h's

SEGMENTS = 6            # braid.h BRAID_SEGMENTS
LENGTH = 34             # a segment's
OVERLAP = 5             # each runs on this far into the next, so a bend shows no gap
WIDE = (15, 14, 13, 12, 10, 8)      # half of each segment's width at its low end
NARROW = 0.68           # its upper end's share of that: the strands' bulges
FLAT = 0.72             # its depth's share of its width
TIP = 0.35              # the last one's low end, by its width

# the head's vertices: the club, and those of them that move
CLUB = {36: (-16, 19, -31), 37: (11, 19, -31), 38: (-3, 37, -23), 41: (-14, -2, -53), 42: (10, -2, -53),
        43: (-11, 54, -50), 44: (6, 54, -50), 45: (-2, 52, -32)}
STUMP = {41: (-13, -5, -53), 42: (9, -5, -53), 43: (-9, 13, -54), 44: (5, 13, -54), 45: (-2, 23, -38)}
ABOVE = {7, 8, 3, 2}    # the quad of hair above it
ANCHOR = (-2, 5, -50)   # where the braid is fixed: inside the stump
ANCHOR2 = (-2, -12, -53)    # ... with TR2's head: inside its gathered hair


def is_head(mesh):
    return len(mesh.vertices) == 46 and all(mesh.vertices[k] == v for k, v in CLUB.items())


def hair_of(mesh):
    """What the hair at the back of a head is drawn with: (True, an object texture) or (False, a colour: gold)."""
    kind, _, flags = next(f for f in mesh.faces if len(f[1]) == 4 and set(f[1]) == ABOVE)
    return (False, flags) if kind == trsat.MESH_R_COLOR else (True, flags >> 4)


def band_of(mesh):
    """The same of the band round the club."""
    kind, _, flags = next(f for f in mesh.faces if len(f[1]) == 4 and set(f[1]) == {41, 42, 43, 44})
    return (False, flags) if kind == trsat.MESH_R_COLOR else (True, flags >> 4)


def write_mesh(mesh):
    """A mesh as MESHDATA has it (trsat.Mesh reads it back)."""
    out = struct.pack(">4hHh", *mesh.center, mesh.radius, mesh.flags, len(mesh.vertices))
    out += b"".join(struct.pack(">3h", *v) for v in mesh.vertices)
    out += struct.pack(">h", len(mesh.vertices)) + b"".join(struct.pack(">3h", *n) for n in mesh.normals)
    kinds = []
    for f in mesh.faces:
        if f[0] not in kinds:
            kinds.append(f[0])
    out += struct.pack(">2H", len(mesh.faces), len(kinds))
    for kind in kinds:
        faces = [f for f in mesh.faces if f[0] == kind]
        out += struct.pack(">2H", kind, len(faces))
        for _, idx, flags in faces:
            out += struct.pack(f">{len(idx) + 1}H", *[i << 5 for i in idx], flags)
    return out


def reshape(mesh):
    """A head's club drawn up to a stump, all of it hair."""
    textured, hair = hair_of(mesh)
    faces = []
    for kind, idx, flags in mesh.faces:
        if textured and (set(idx) & set(STUMP) or set(idx) <= set(CLUB)):
            if kind == trsat.MESH_T_TEX:
                flags = flags & 0xF000 | hair
            elif kind in (trsat.MESH_R_TEX, trsat.MESH_R_FLIP_TEX):
                flags = hair << 4
        faces.append((kind, idx, flags))
    mesh.faces = faces
    mesh.vertices = [STUMP.get(k, v) for k, v in enumerate(mesh.vertices)]


class Segment:
    """One of the braid's: four sides round the y axis, from its joint down; no ends, which the stump and
    the next segment hide."""

    def __init__(self, k, hair):
        last = k == SEGMENTS - 1
        rings = [(-2, WIDE[k] * NARROW), (LENGTH + (0 if last else OVERLAP), WIDE[k] * (TIP if last else 1))]
        # an edge to the back and one to each side: from behind, two sides show, lit apart
        round_ = [(0, -1), (1, 0), (0, 1), (-1, 0)]
        self.vertices = [(round(x * r), y, round(z * r * FLAT)) for y, r in rings for x, z in round_]
        self.normals = [(16383 * x, 0, 16383 * z) for _ in rings for x, z in round_]
        kind, flags = (trsat.MESH_R_TEX, hair[1] << 4) if hair[0] else (trsat.MESH_R_COLOR, hair[1])
        self.faces = [(kind, (i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4), flags) for i in range(4)]
        self.center = (0, LENGTH // 2, 0)
        self.radius = math.ceil(max(math.dist(v, self.center) for v in self.vertices))
        self.flags = 0


def box(mesh):
    return [tuple(f(v[k] for v in mesh.vertices) for k in range(3)) for f in (min, max)]


def add(lvl, flat=lambda c: c):
    """The level's braid and heads, once its textures are as they will be and before its meshes are packed.
    flat: a flat face's colour as the level's palette will have it."""
    models = {m["type"]: m for m in lvl.models}
    meshes = [trsat.Mesh(lvl.mesh_data, at) for at in lvl.mesh_offsets]

    def joint(name, k):
        m = models.get(ITEM[name])
        return m["start"] + k if m and m["count"] == JOINTS else None

    # who wears it: Lara, or a cutscene's
    who = next((n for n in ("LARA", "CUT_1") if joint(n, JOINT_HEAD) is not None
                and is_head(meshes[joint(n, JOINT_HEAD)])), None)
    if who is None or os.environ.get("BRAID") == "0":
        return
    hairs = [hair_of(meshes[joint(who, JOINT_HEAD)])]
    spec = joint("LARA_SPEC", JOINT_HEAD)
    if spec is not None and is_head(meshes[spec]) and hair_of(meshes[spec]) != hairs[0]:
        hairs.append(hair_of(meshes[spec]))
    count = SEGMENTS * len(hairs)
    if len(meshes) + count > MAX_MESHES:
        raise ValueError(f"{lvl.name}: no room for the braid's {count} meshes after {len(meshes)}")

    data = bytearray(lvl.mesh_data)

    def put(mesh):
        data.extend(bytes(-len(data) % 4))
        at = len(data)
        data.extend(write_mesh(mesh))
        return at

    path = os.environ.get("LARA2")
    shapes, pictures = lara2.Shapes(path) if path else None, lara2.Pictures(lvl)
    heads, torsos = {}, {}
    hers = {m["start"] + k for m in lvl.models if m["count"] == JOINTS for k in (JOINT_HEAD, JOINT_TORSO)}
    for i in sorted(hers):
        mesh, at = meshes[i], lvl.mesh_offsets[i]
        if at not in heads and is_head(mesh):
            if shapes:
                lara2.head(lvl, mesh, shapes.head, shapes.level, pictures, flat, hair_of(mesh), band_of(mesh))
            else:
                reshape(mesh)
            heads[at] = put(mesh)
        elif shapes and at not in torsos and lara2.is_torso(mesh):
            lara2.torso(lvl, mesh, shapes.torso, pictures, flat)
            torsos[at] = put(mesh)
    pictures.store()
    offsets = [heads.get(at, torsos.get(at, at)) for at in lvl.mesh_offsets]
    head, torso, hips = (trsat.Mesh(data, offsets[joint(who, k)]) for k in (JOINT_HEAD, JOINT_TORSO, JOINT_HIPS))
    start = len(offsets)
    offsets += [put(Segment(k, hair)) for hair in hairs for k in range(SEGMENTS)]
    old = models.get(ITEM["LARA_BRAID"])
    if old:     # the disc's own, drawn by nothing: its numbers stay, for one of these
        offsets[old["start"]:old["start"] + old["count"]] = [offsets[start]] * old["count"]
        lvl.models = [m for m in lvl.models if m is not old]
    lvl.mesh_data, lvl.mesh_offsets = bytes(data), offsets

    # the shotgun on her back stands out behind the torso's box
    gun = joint("LARA_SHOTGUN", JOINT_TORSO)
    back = min(v[2] for v in meshes[gun].vertices) if gun is not None else 0
    nodes = [ANCHOR2 if shapes else ANCHOR, (0, LENGTH, back), *box(head), *box(torso), *box(hips)]
    nodes += [(0, 0, 0)] * (count - 1 - len(nodes))     # the renderer reads one a mesh after the first
    lvl.models = lvl.models + [dict(type=ITEM["LARA_BRAID"], count=count, start=start, node=len(lvl.nodes), frame=0,
                                    anim=0xFFFF)]
    lvl.nodes = lvl.nodes + [v for n in nodes for v in (0, *n)]
    print(f"{lvl.name}: Lara's braid, {count} meshes, {len(heads)} heads shaped for it" +
          (f", {len(torsos)} torsos, {len(pictures.textures)} pictures" if shapes else ""))
