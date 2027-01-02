"""saturn/doors.txt to a C header.

doors.py IN OUT     the header: gDoorWays (saturn/render.cpp renderDoors)
"""
import re
import sys

LINE = re.compile(r'(LVL_\w+)\s+(\d+)(?:\+(\d+))?\s+(\d+)\s+(\d+)$')


def parse(src):
    """(level, item, the second leaf's item less the first's, room, portal) each."""
    ways = []
    for n, line in enumerate(open(src), 1):
        line = line.split('#')[0].strip()
        if not line:
            continue
        m = LINE.match(line)
        if not m:
            sys.exit(f'{src}:{n}: not "level item[+item] room portal": {line}')
        item, room, portal = int(m.group(2)), int(m.group(4)), int(m.group(5))
        second = int(m.group(3)) - item if m.group(3) else 0
        if item > 255 or room > 255 or portal > 63 or not 0 <= second <= 3:
            sys.exit(f'{src}:{n}: a number out of range: {line}')
        ways.append((m.group(1), item, second, room, portal))
    return ways


def main():
    src, out = sys.argv[1], sys.argv[2]
    rows = [f'    {{ {level}, {item}, {room}, {second << 6 | portal} }},' for level, item, second, room, portal in parse(src)]
    with open(out, 'w', newline='\n') as f:
        f.write(f'// Made from {src} by tools/doors.py\n')
        f.write('static const DoorWay gDoorWays[] = {\n')
        # with none, one for no level, as gDepthHints has
        f.write('\n'.join(rows) + '\n' if rows else '    { 0xFF, 0, 0, 0 },\n')
        f.write('};\n')


if __name__ == '__main__':
    main()
