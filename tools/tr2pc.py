"""Reads what the build takes from a Tomb Raider 2 level of the PC game (.TR2): Lara's meshes and what they
are painted with (tools/braid.py)."""
import collections
import struct

import numpy as np

VERSION = 0x2D
Mesh = collections.namedtuple("Mesh", "vertices normals faces")     # a face: (vertices, textured, number)
Texture = collections.namedtuple("Texture", "blend page corners")   # corners in texels, 8.8 fixed


class Level:
    def __init__(self, path):
        self.data = open(path, "rb").read()
        self.at = 0
        if self.take("I")[0] != VERSION:
            raise ValueError(f"{path}: not a level of the PC's Tomb Raider 2")
        self.palette = np.frombuffer(self.skip(768), np.uint8).reshape(256, 3) << 2     # 6 bits a channel
        self.skip(1024)
        pages = self.take("I")[0]
        self.pages = np.frombuffer(self.skip(pages << 16), np.uint8).reshape(pages, 256, 256)
        self.skip(pages << 17)      # the same in 16 bits
        self.skip(4)
        for _ in range(self.take("H")[0]):
            self.skip(16)
            self.table("I", 2)
            self.table("H", 32)
            z, x = self.take("2H")
            self.skip(z * x * 8 + 6)
            self.table("H", 24)
            self.table("H", 20)
            self.skip(4)
        self.table("I", 2)          # the floor
        self.mesh_data = self.table("I", 2)
        self.mesh_offsets = self.array("I", "I")
        self.anims = self.table("I", 32)
        for size in (6, 8, 2):
            self.table("I", size)
        self.nodes = self.array("I", "i")
        self.frames = self.table("I", 2)
        self.models = {m[0]: m for m in struct.iter_unpack("<IHHIIH", self.table("I", 18))}
        self.table("I", 32)
        self.textures = []
        for t in struct.iter_unpack("<2H8H", self.table("I", 20)):
            self.textures.append(Texture(t[0], t[1] & 0x7FFF, tuple(zip(t[2::2], t[3::2]))))

    def skip(self, size):
        self.at += size
        if self.at > len(self.data):
            raise ValueError("the level ends early")
        return self.data[self.at - size:self.at]

    def take(self, form):
        return struct.unpack("<" + form, self.skip(struct.calcsize("<" + form)))

    def table(self, count, size):
        return self.skip(self.take(count)[0] * size)

    def array(self, count, form):
        return [v for v, in struct.iter_unpack("<" + form, self.table(count, struct.calcsize(form)))]

    def mesh(self, item, k):
        """An item's kth mesh; a triangle's face has three vertices."""
        _, count, start, *_ = self.models[item]
        if k >= count:
            raise ValueError(f"item {item} has {count} meshes")
        at = self.mesh_offsets[start + k] + 10

        def read(form):
            nonlocal at
            values = struct.unpack_from("<" + form, self.mesh_data, at)
            at += struct.calcsize("<" + form)
            return values

        vertices = [read("3h") for _ in range(read("h")[0])]
        n = read("h")[0]
        normals = [read("3h") for _ in range(n)] if n > 0 else read(f"{-n}h") and None
        faces = []
        for size, textured in ((4, True), (3, True), (4, False), (3, False)):
            for _ in range(read("h")[0]):
                *idx, number = read(f"{size + 1}H")
                faces.append((tuple(idx), textured, number if textured else number & 0xFF))
        return Mesh(vertices, normals, faces)
