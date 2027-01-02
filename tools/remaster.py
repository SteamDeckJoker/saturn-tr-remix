"""The room textures of Tomb Raider I-III Remastered brought to the Saturn's sizes, for a test of their looks:
pack_level.py draws the Remix looks with them where REMASTER_TEX names the file made here.

    python -I tools/remaster.py "STEAM FOLDER/1" LEVEL SATURN_DATA PSXDATA OUT.npz

The remaster's level (DATA/<LEVEL>.PHD) is the PC's with its room faces as they were, and DATA/<LEVEL>.TEX names the
picture (TEX/<n>.DDS, 512 x 512) each of its textures is drawn from now. A Saturn room texture's picture is that of
the faces on the same corners (ps1art.faces_there); all lie the same way round. Each block of texels is meant in
linear light, and one change of brightness a channel, the same for the whole level so that seams stay closed, brings
the pictures to the PlayStation's. The file holds game data: it stays out of the repository.
"""
import collections
import json
import os
import struct
import sys
import types

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ps1art  # noqa: E402
import texart  # noqa: E402
import trpsx  # noqa: E402
import trsat  # noqa: E402


LEVELS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "remaster_levels")
SNOW_COLOURS = 12   # of a picture's 16 what the snow takes, the same ones in all of these so that none is tinted
PRINT_LIGHT = 22    # of 31: the PlayStation's texels darker than this are its prints, lighter ones its snow
EDGE = (23, 25)     # of 31: the snow right beside a print, and off its corners (the snow: 27)


def choices(name):
    """What was chosen for a level, LEVELS/<name>.json, {} without one: here "paw_prints", the pictures of prints in
    the snow (next to invisible at the Saturn's size, so they are the plain "snow" with the PlayStation's prints on
    it, printed()), "old_pictures", {why: the pictures that stay the PlayStation's}, and "other_pictures", those the remaster
    uses for something else now (water, a waterfall or a window's view is made anew there), which stay so too and don't
    count for the brightness; "match", true or a list of pictures: each of these gets a change of colour of its own, to the
    mean of the PlayStation's picture, so that it stands beside an old one as the old pictures did (matched()); the rest is tools/remaster_objects.py's. A thing of several textures is all old or all new."""
    path = os.path.join(LEVELS, name + ".json")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class Phd:
    """A PC level's rooms and object textures, all that is read of it."""

    def __init__(self, path):
        with open(path, "rb") as f:
            self.data = f.read()
        self.at = 4
        self.skip(65536)            # the tiles
        self.take("I")
        self.rooms = [self.room() for _ in range(self.take("H")[0])]
        # floors, mesh data, mesh offsets, animations, state changes, ranges, commands, mesh trees, frames, models,
        # static meshes
        for size in (2, 2, 4, 32, 6, 8, 2, 4, 2, 18, 32):
            self.skip(size)
        self.object_textures = []
        for _ in range(self.take("I")[0]):
            values = self.take("2H16B")
            self.object_textures.append({"uv": [(values[i + 1], values[i + 3]) for i in range(2, 18, 4)]})
        self.anim_ranges = []

    def take(self, form):
        values = struct.unpack_from("<" + form, self.data, self.at)
        self.at += struct.calcsize("<" + form)
        return values

    def skip(self, size, count="I"):
        n = self.take(count)[0]
        self.at += n * size

    def faces(self, corners):
        return [f[:-1] + (f[-1] & 0x7FFF,) for f in (self.take("%dH" % (corners + 1)) for _ in range(self.take("H")[0]))]

    def room(self):
        self.take("4i")
        end = self.take("I")[0] * 2 + self.at
        room = types.SimpleNamespace(vertices=[self.take("4h") for _ in range(self.take("H")[0])],
                                     quads=self.faces(4), triangles=self.faces(3))
        self.at = end
        self.skip(32, "H")          # portals
        deep, wide = self.take("2H")
        self.at += deep * wide * 8 + 2
        self.skip(18, "H")          # lights
        self.skip(18, "H")          # static meshes
        self.at += 4
        return room


def pictures_of(path):
    """Each object texture's picture number from a .TEX file, None for one without."""
    with open(path, "rb") as f:
        words = np.frombuffer(f.read(), dtype="<u2").tolist()
    numbers = words[1:1 + words[0]]
    return [numbers[w] if w < len(numbers) else None for w in words[1 + words[0]:]]


def linear(a):
    return np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4)


def gamma(a):
    return np.where(a <= .0031308, a * 12.92, 1.055 * np.maximum(a, 1e-9) ** (1 / 2.4) - .055)


def light(path):
    from PIL import Image
    return linear(np.asarray(Image.open(path).convert("RGB")).astype(np.float64) / 255)


def cut(a, x0, y0, x1, y1, w, h):
    """The part of a picture (linear light) at x0 .. x1, y0 .. y1 of 64, in w x h texels (the Saturn has some textures
    wider than the PC's: those stretched)."""
    n = a.shape[0] // 64
    a = a[y0 * n:y1 * n, x0 * n:x1 * n]
    down, across = a.shape[0] // h, a.shape[1] // w
    return gamma(a.reshape(h, down, w, across, 3).mean(axis=(1, 3))) * 31


MATCH = (.7, 1.45)      # as far as a picture's own change of colour goes, each channel


def matched(means):
    """{picture: its channels' change} from {picture: [(faces, mean colour, the PlayStation's)]}: one for all its parts."""
    out = {}
    for number, parts in means.items():
        faces = sum(n for n, _, _ in parts)
        ours, theirs = (sum(part[0] * part[k] for part in parts) / faces for k in (1, 2))
        out[number] = np.clip(theirs / np.maximum(ours, .5), *MATCH)
    return out


def reduced(path):
    return cut(light(path), 0, 0, 64, 64, 64, 64)


def snow_fitted(snow):
    """The plain snow in SNOW_COLOURS colours."""
    table = np.round(texart.kmeans_colors(snow, SNOW_COLOURS))
    return table[((snow[:, :, None] - table) ** 2 * texart.WEIGHTS).sum(axis=-1).argmin(axis=-1)]


def printed(snow, was):
    """The snow with the prints of the PlayStation's picture, as they are there but for the white around them and
    for single dark texels of its snow."""
    from scipy import ndimage
    dark = texart.lum(was) < PRINT_LIGHT
    parts, n = ndimage.label(dark, np.ones((3, 3)))
    size = ndimage.sum(dark, parts, range(n + 1))
    near = ndimage.binary_dilation(dark & (size[parts] >= 4), np.ones((3, 3)), iterations=2)     # a print's toes stand apart
    dark &= near
    # the snow pressed aside: a row of light grey round each print, fainter at its corners, so that none looks stamped on
    out = np.where(ndimage.binary_dilation(dark, np.ones((3, 3)))[..., None], np.minimum(snow, EDGE[1]), snow)
    out = np.where(ndimage.binary_dilation(dark)[..., None], np.minimum(snow, EDGE[0]), out)
    return np.where(dark[..., None], was, out)


def main():
    folder, name, data_dir, psx_dir, out = sys.argv[1:6]
    lvl, psx = trsat.load(data_dir, name), trpsx.load(psx_dir, name)
    pc = Phd(os.path.join(folder, "DATA", name + ".PHD"))
    numbers = pictures_of(os.path.join(folder, "DATA", name + ".TEX"))
    tiles, art, ours, theirs, prints, old = {}, {}, [], [], {}, []
    chosen = choices(name)
    snow_number, paw_prints = chosen.get("snow"), set(chosen.get("paw_prints", []))
    stay = {n for group in chosen.get("old_pictures", {}).values() for n in group}
    other = set(chosen.get("other_pictures", []))
    means, number_of = collections.defaultdict(list), {}
    ps1 = ps1art.faces_there(lvl, psx)
    for i, which in sorted(ps1art.faces_there(lvl, pc).items()):
        which = which.most_common(1)[0][0]
        number, t = numbers[which], lvl.room_textures[i]
        x0, y0, x1, y1 = ps1art.rect(pc.object_textures[which])
        w, h = t["w"] * 2, t["h"] * 2
        if number in other:
            old.append(i)
            continue
        if number is None or (x1 - x0) * 8 % w or h != y1 - y0 or i not in ps1:
            print(f"{name}: room texture {i} keeps its own")
            continue
        if number not in tiles:
            tiles[number] = light(os.path.join(folder, "TEX", f"{number}.DDS"))
        left, top = x0 & 63, y0 & 63
        art[i] = cut(tiles[number], left, top, left + x1 - x0, top + y1 - y0, w, h)
        was = psx.object_textures[ps1[i].most_common(1)[0][0]]
        px0, py0, px1, py1 = ps1art.rect(was)
        rows = np.frombuffer(psx.tiles[was["tile"]], dtype=np.uint8).reshape(256, 128)[py0:py1]
        texels = np.stack([rows & 15, rows >> 4], axis=2).reshape(py1 - py0, 256)[:, px0:px1]
        was = texart.to_rgb(psx.cluts[was["clut"]])[texels]
        if number in paw_prints | {snow_number}:
            prints[i] = (number, y0 & 63, x0 & 63, was)
        faces = sum(ps1[i].values())
        ours.append((faces, art[i].reshape(-1, 3).mean(axis=0)))
        theirs.append((faces, was.reshape(-1, 3).mean(axis=0)))
        number_of[i] = number
        means[number].append((faces * w * h, ours[-1][1], theirs[-1][1]))
        if number in stay:      # (it counts for the gain all the same)
            old.append(i)
    mean = [sum(n * m for n, m in side) / sum(n for n, _ in side) for side in (ours, theirs)]
    gain = mean[1] / mean[0]
    match, own = chosen.get("match", []), matched(means)
    gains = {n: own[n] if match is True or n in match else gain for n in own}
    art = {i: np.clip(a * gains[number_of[i]], 0, 31) for i, a in art.items()}
    if prints:
        snow = snow_fitted(np.clip(reduced(os.path.join(folder, "TEX", f"{snow_number}.DDS")) * gain, 0, 31))
    for i, (number, y, x, was) in prints.items():
        part = snow[y:y + was.shape[0], x:x + was.shape[1]]
        art[i] = part if number == snow_number else printed(part, was)
    for i in old:
        art.pop(i, None)
    print(f"{name}: room textures kept old by choice: {sorted(old)}")
    print(f"{name}: {len(art)} of {len(lvl.room_textures)} room textures, {len(tiles)} pictures; channels x {gain.round(3)}")
    np.savez_compressed(out, **{str(i): a.astype(np.float32) for i, a in art.items()})


if __name__ == "__main__":
    main()
