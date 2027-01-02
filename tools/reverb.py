"""The room reverb's program for the sound chip's own DSP (the SCSP's, not the SCU DSP of our scene work) and its
coefficients for each size of room, as a header for saturn/sound.cpp.

It is OpenLara's reverb for the PC (its src/sound.h, Reverberation): a feedback delay network. What the voices send is
written to LINES delay lines; what comes out of each is softened and weakened as the walls would (more in a small room,
whose sound meets them more often), and goes back into all of them, mixed so that nothing is gained or lost; the left
and right outputs are the lines' sums with different signs. OpenLara has 16 lines of 281 to 953 samples. Here they are
12 of those, which fill the shortest ring buffer the SCSP has, 8K words (16 KB of sound RAM), and take its DSP 24
memory accesses a sample.

The DSP runs 128 steps each sample (44.1 kHz), each with one multiply-add:
    accumulator = X * Y / 4096 + (0, the accumulator or TEMP)
its shifter giving TEMP, sound RAM and the outputs what the accumulator was before the step. Sound RAM is asked at odd
steps only, and what was read can be stored in MEMS two steps on. TEMP's addresses go back by one each sample: what was
written at t is at t + 1 in the next. What a step writes in MEMS or TEMP is read two steps on at the earliest here,
as the chip's pipeline may not have it before (the MiSTer core's has not; Mednafen's has).

usage: python tools/reverb.py OUT.h
"""
import sys

# OpenLara's lengths, in samples
LENGTHS = (331, 419, 461, 593, 641, 683, 727, 769, 811, 853, 907, 953)
LINES = len(LENGTHS)
RING = 0x2000               # words

# The rooms: volume over surface, in 1/256 sectors, ROOMS steps from the smallest to the largest
ROOMS = 16
ROOM_MIN, ROOM_MAX = 0.17, 4.5
SECTOR = 2.419              # metres, as OpenLara takes it
ABSORPTION = 0.1            # of a wall

IN_MIX = 0x20               # the DSP's inputs: MIXS 0, where the voices' sends add up
SEND_LEVEL = 4              # IMXL: a voice at 1/8, so that all eight at full level fit
SILENCE = 0x6000            # 0 as the DSP's 16-bit floats in sound RAM have it: a word of 0 is half of full level
OUT_LEFT, OUT_RIGHT = 8, 9  # EFREG, the slots that send them on
# OpenLara's output is the lines' mean. Ours, for the sends' 1/8 and for fewer lines (the same power)
OUTPUT = 8 / (16 * LINES) ** 0.5
# OpenLara feeds back only the positive half of each line's share, in 16-bit whole numbers, so its sound dies away sooner
# than its formula has it, and its level is its own. Measured with the game's steps and shots over the rooms' sizes,
# these bring ours, which feeds back all of it, to within 1.5 dB of its level and a fifth of its decay: a factor on the
# decay time; and dB on the output at the smallest room, less by a power of the size, and at all.
DECAY = 0.74
LOUDER, LOUDER_POWER, LOUDER_ALL = 8.6, 0.78, -6.6
ONE, MINUS_ONE = 0x0FFF, 0x1000     # as near 1 as a coefficient gets; -1 exactly

# COEF: the room's, a line's absorption, two for each, and the output's level; then the program's own
C_LINES = 0
C_OUT, C_OUT_MINUS = 2 * LINES, 2 * LINES + 1
ROOM_COEFS = 2 * LINES + 2
C_ONE, C_MINUS, C_ZERO, C_MIX = range(ROOM_COEFS, ROOM_COEFS + 4)
# TEMP: each line's output, then what all are fed
T_FEED = 2 * LINES


class Program:
    """Steps of the DSP's, as {field: value}, and their encoding."""
    FIELDS = dict(NXADR=(0, 1), ADREB=(1, 1), MASA=(2, 5), NOFL=(8, 1), CRA=(9, 6), BSEL=(16, 1), ZERO=(17, 1),
                  NEGB=(18, 1), YRL=(19, 1), SHFT=(20, 2), FRCL=(22, 1), ADRL=(23, 1), EWA=(24, 4), EWT=(28, 1),
                  MRD=(29, 1), MWT=(30, 1), TABLE=(31, 1), IWA=(32, 5), IWT=(37, 1), IRA=(38, 6), YSEL=(45, 2),
                  XSEL=(47, 1), TWA=(48, 7), TWT=(55, 1), TRA=(56, 7))

    def __init__(self):
        self.steps = {}

    def at(self, step, **fields):
        s = self.steps.setdefault(step, {})
        for k, v in fields.items():
            assert s.get(k, v) == v, f"step {step}: {k} both {s[k]} and {v}"
            s[k] = v

    def words(self):
        self.check()
        out = []
        for step in range(max(self.steps) + 1):
            w = 0
            # a step with nothing to add keeps the accumulator at 0
            for k, v in self.steps.get(step, {"ZERO": 1}).items():
                bit, size = self.FIELDS[k]
                assert 0 <= v < 1 << size
                w |= v << bit
            out.append(w)
        return out

    def check(self):
        assert max(self.steps) < 128
        stored, temp = {}, {}
        for step in sorted(self.steps):
            s = self.steps[step]
            if s.get("MRD") or s.get("MWT"):
                assert step & 1 and not (s.get("MRD") and s.get("MWT")), step
            if s.get("IWT"):
                assert self.steps[step - 2].get("MRD")
                stored[s["IWA"]] = step
            if s.get("TWT"):
                temp[s["TWA"]] = step
            if s.get("XSEL") and s["IRA"] < 0x20:
                assert step - stored[s["IRA"]] >= 2, step
            if "TRA" in s and s["TRA"] in temp:
                assert step - temp[s["TRA"]] >= 2, step


def build():
    """(the program's words, MADRS)"""
    p = Program()
    acc, temp, inputs = dict(BSEL=1), dict(XSEL=0), dict(XSEL=1)
    coef = lambda c: dict(YSEL=1, CRA=c)
    start, at = [], 0
    for n in LENGTHS:
        start.append(at)
        at += n + 1
    assert at <= RING
    madrs = start + [s + n for s, n in zip(start, LENGTHS)]
    for j in range(LINES):
        # what was written the line's length ago
        p.at(1 + 2 * j, MRD=1, MASA=LINES + j)
        p.at(3 + 2 * j, IWT=1, IWA=j)
        # the walls: y = a x + d y'
        p.at(6 + 2 * j, ZERO=1, IRA=j, **inputs, **coef(C_LINES + 2 * j))
        p.at(7 + 2 * j, TRA=2 * j + 1, **acc, **temp, **coef(C_LINES + 2 * j + 1))
        p.at(8 + 2 * j, TWT=1, TWA=2 * j)
    step = 8 + 2 * LINES
    # what all lines are fed: the voices and 2 / LINES of the lines' sum
    for j in range(LINES):
        p.at(step, TRA=2 * j, **(dict(ZERO=1) if j == 0 else acc), **temp, **coef(C_MIX))
        step += 1
    p.at(step, IRA=IN_MIX, **acc, **inputs, **coef(C_ONE))
    p.at(step + 1, TWT=1, TWA=T_FEED, ZERO=1, **temp, **coef(C_ZERO))
    step += 3
    step += not step & 1
    # each, less the output of the line before it
    for j in range(LINES):
        p.at(step, TRA=T_FEED, BSEL=0, **temp, **coef(C_ZERO))
        p.at(step + 1, TRA=2 * ((j - 1) % LINES), **acc, **temp, **coef(C_MINUS))
        p.at(step + 2, MWT=1, MASA=j)
        step += 2
    # left and right, with OpenLara's signs
    for side, signs in ((OUT_LEFT, lambda j: j & 1), (OUT_RIGHT, lambda j: j >> 1 & 1)):
        for j in range(LINES):
            p.at(step, TRA=2 * j, **(dict(ZERO=1) if j == 0 else acc), **temp,
                 **coef(C_OUT_MINUS if signs(j) else C_OUT))
            step += 1
        p.at(step, EWT=1, EWA=side)
    p.at(step, ZERO=1)
    return p.words(), madrs


def register(c):
    """A coefficient of 4096ths as its register has it: 13 bits, the top ones."""
    return (c & 0x1FFF) << 3


def fixed_coefs():
    return [ONE, MINUS_ONE, 0, 2 * 4096 // LINES]


def room_sizes():
    return [ROOM_MIN * (ROOM_MAX / ROOM_MIN) ** (i / (ROOMS - 1)) for i in range(ROOMS)]


def room_coefs(size):
    """Each line's a and d for a room, OpenLara's setRoomSize, and the output's level"""
    rt = DECAY * 0.161 * size * SECTOR / ABSORPTION
    out = []
    for n in LENGTHS:
        v = 10 ** (-10 * n / (44100 * rt))
        d = 1 - 2 / (1 + v ** (1 - 1 / 0.15))
        a, d = int(v * (1 - d) * 4096), int(d * 4096)
        assert a + d < 4096
        out += [a, d]
    level = round(OUTPUT * 4096 * 10 ** ((LOUDER * (ROOM_MIN / size) ** LOUDER_POWER + LOUDER_ALL) / 20))
    assert level <= ONE
    return out + [level, -level]


def room_limits():
    """volume / surface * 256 from which the next step is the nearer"""
    s = room_sizes()
    return [round((a * b) ** 0.5 * 256) for a, b in zip(s, s[1:])]


def main():
    words, madrs = build()

    def table(name, values, per):
        rows = [", ".join(f"0x{v:04x}" for v in values[i:i + per]) for i in range(0, len(values), per)]
        return f"static const uint16_t {name}[{len(values)}] = {{\n    " + ",\n    ".join(rows) + ",\n};\n"

    with open(sys.argv[1], "w", newline="\n") as f:
        f.write("// The room reverb's program for the SCSP's DSP, by tools/reverb.py\n")
        f.write(f"#define REVERB_LINES {LINES}\n#define REVERB_ROOMS {ROOMS}\n#define REVERB_SEND {SEND_LEVEL}\n")
        f.write(f"#define REVERB_SILENCE 0x{SILENCE:04x}\n")
        f.write(f"#define REVERB_ROOM_COEFS {ROOM_COEFS}\n")
        f.write(f"#define REVERB_SLOT_LEFT {OUT_LEFT}\n#define REVERB_SLOT_RIGHT {OUT_RIGHT}\n")
        f.write(table("kReverbProgram", [w >> s & 0xFFFF for w in words for s in (48, 32, 16, 0)], 8))
        f.write(table("kReverbAddresses", madrs, LINES))
        f.write(table("kReverbFixed", [register(c) for c in fixed_coefs()], 8))
        f.write("// volume / surface of a room, in 1/256 sectors, from which the next size is the nearer\n")
        f.write(table("kReverbSizes", room_limits(), 15))
        f.write("// a room size's coefficients, REVERB_ROOM_COEFS each\n")
        f.write(table("kReverbRooms", [register(c) for s in room_sizes() for c in room_coefs(s)], ROOM_COEFS))


if __name__ == "__main__":
    main()
