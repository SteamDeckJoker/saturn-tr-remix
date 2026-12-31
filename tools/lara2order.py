"""The orders of the faces of Lara's heads and torsos in Tomb Raider II's shapes (tools/lara2.py), for
tools/faceorder.txt, found as tools/faceorder.py finds those of the Saturn's own heads. The packer makes these meshes
as it packs a level, so their faces' numbers are read as it asks faceorder.apply for them.

    python tools/lara2order.py VIEWS        finds them and puts them in the table, in place of those it had

ER and LARA2 as for a build (LARA2 a whole path); build/data_tr2 packed; build/stepwise/vdp1lib.dll as faceorder.py's.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "crunch")]
import bodyorder  # noqa: E402
import faceorder as f  # noqa: E402

TORSO = 7
LEVELS = "LEVEL1", "GYM", "LEVEL2", "LEVEL3A", "LEVEL6", "CUT1"     # every such mesh is in one of them
MARK = "# Tomb Raider II's shapes: tools/lara2order.py\n"
PACKED = os.path.join(HERE, "../build/data_tr2")


class Read(Exception):
    pass


def shaped(job):
    """The level's heads and torsos the table hasn't, as the packer has them, in the Saturn's colours or Remix's (a
    picture plain in one may not be in the other, and the faces of a kind are kept together): (key, vertices, faces, the
    mesh's number, where)."""
    name, remix = job
    os.environ.update(PS1_PALETTE=remix, PS1_LIGHTING=remix)    # (before the packer reads them)
    import pack_level
    out, level = [], []
    make = pack_level.Packer.__init__

    def packer(self, lvl, *rest):
        level.append(lvl)
        make(self, lvl, *rest)

    def apply(meshes):
        orders = own_table()[0]
        for m in level[0].models:
            if m["type"] == 5 and name not in bodyorder.SPECIAL:    # packed empty there
                continue
            for j in (TORSO, f.HEAD) if m["type"] in f.LARAS and m["count"] == 15 else ():
                mesh = meshes[m["start"] + j]
                if mesh.faces and f.key(mesh) not in orders:
                    out.append((f.key(mesh), [tuple(v) for v in mesh.vertices], [tuple(x[1]) for x in mesh.faces],
                                m["start"] + j, f"{'torso' if j == TORSO else 'head'}, {name}:{m['type']}"))
        raise Read
    pack_level.Packer.__init__, pack_level.faceorder.apply = packer, apply
    sys.argv = ["pack_level.py", os.path.join(os.environ["ER"], "disc/files/DATA"), name, os.devnull,
                os.path.join(os.environ["ER"], "ps1/files/files/PSXDATA")]
    try:
        pack_level.main()
    except Read:
        return out


def own_table():
    """The table's other lines: {key: line}, and their text."""
    with open(f.TABLE) as file:
        text = file.read().partition(MARK)[0]
    return {line.split()[0]: line for line in text.splitlines() if line and line[0] != "#"}, text


def main():
    from multiprocessing import Pool
    count = int(sys.argv[1])
    bodyorder.PACKED = PACKED
    lines = []
    with Pool(int(os.environ.get("JOBS", "4")), maxtasksperchild=None) as pool, Pool(4, maxtasksperchild=1) as readers:
        found, orders = {}, {}
        both = readers.map(shaped, [(name, remix) for remix in "01" for name in LEVELS], 1)
        for name, meshes in zip(LEVELS, both):
            for key, *rest in meshes:
                found.setdefault(key, (name, *rest))
        for key, (name, vertices, faces, number, where) in found.items():
            body = bodyorder.Body()
            packed = bodyorder.packed(name, number, faces)
            body.commands = [(words, flags) for _, words, flags in packed]
            with open(f"{PACKED}/{name}.TEX", "rb") as file:
                body.textures = file.read()
            corners, n = [p[0] for p in packed], len(faces)
            groups = [[i for i in range(n) if len(faces[i]) == c] for c in (4, 3)]
            weight = [[0] * n for _ in range(n)]
            jobs = [(vertices, corners, body, v, ()) for v in f.views(count, 1)]
            for pairs, _, _ in pool.imap_unordered(f.over, jobs, 32):
                for (a, b), cost in pairs.items():
                    weight[a][b] += cost
            order = orders[key] = f.least(weight, groups[0]) + f.least(weight, groups[1])
            tests = [(vertices, corners, body, v, (groups[0] + groups[1], order)) for v in f.views(count // 2, 2)]
            got = [g for _, g, px in pool.imap_unordered(f.over, tests, 32) if px]
            wrong = [sum(g[i][0] for g in got) / len(got) for i in (0, 1)]
            many = [100 * sum(g[i][0] >= 5 for g in got) / len(got) for i in (0, 1)]
            print(f"{key} {n} faces, {where}: wrong pixels a view {wrong[0]:.2f} -> {wrong[1]:.2f}, views with 5 or more "
                  f"{many[0]:.0f}% -> {many[1]:.0f}%", flush=True)
            lines.append(f"# Lara's {where}\n{key} {' '.join(map(str, order))}\n")
        for key, vertices, faces, _, where in (mesh for meshes in both[len(LEVELS):] for mesh in meshes):
            if key not in orders:       # one of them with its faces kept otherwise
                same = next(k for k, v in found.items() if v[1] == vertices and sorted(v[2]) == sorted(faces))
                orders[key] = [faces.index(found[same][2][n]) for n in orders[same]]
                lines.append(f"# Lara's {where} in Remix\n{key} {' '.join(map(str, orders[key]))}\n")
    text = own_table()[1]
    with open(f.TABLE, "w", newline="\n") as file:
        file.write(text + MARK + "".join(lines))


if __name__ == "__main__":
    main()
