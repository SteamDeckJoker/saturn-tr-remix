# Tomb Raider for the Sega Saturn

A new engine for the 1996 game, running on a real Saturn: OpenLara's game logic,
corrected against the retail game, on a renderer written for the Saturn's two
SH-2s, DSP and VDP1. It plays the game's data from your own disc.

**No game data is in this repository.** You need your own copy of the game to
build a disc, and a disc you build contains that game's data, so don't
distribute it.

This is a work in progress. [OPEN_ISSUES.md](OPEN_ISSUES.md) lists what is known
to differ from the retail game or to be broken.

## Just want to play?

The [Releases](https://github.com/AJBats/saturn-tr-remix/releases) have a program for
Windows and Linux that builds the disc from your own rips.

## What you need

| | |
|---|---|
| Retail Saturn *Tomb Raider* (USA) | Required: levels, pictures, videos, CD audio |
| PlayStation *Tomb Raider* (USA) (Rev 1) | Optional: sound effects at a higher sample rate, see [below](#with-or-without-the-playstation-disc) |
| Python 3.10 or newer | The level packer and other build tools |
| GNU Make 4.3 or newer, and a POSIX shell | |
| Git | |
| ffmpeg | Required with the PlayStation disc, for its videos: `make disc` stops without it. Install it with the rest, below |

The compilers come from `tools/setup_toolchain.py`, about 310 MB of downloads.

**On Windows**, use Git Bash from [Git for Windows](https://git-scm.com/download/win),
and get make and ffmpeg with

```bash
winget install ezwinports.make
winget install Gyan.FFmpeg
```

Then close Git Bash and open it again, so that it finds them. Make won't run from PowerShell or
`cmd` unless a `sh` is on PATH. The checkout's path can have spaces, but must be 130
characters or fewer and fit your Windows code page: `C:\Users\you\saturn-tr-remix` is fine.

**On Linux** (x86-64), `sudo apt install make python3-venv binutils-m68k-linux-gnu ffmpeg`
or your system's equivalent. The discs it builds are byte for byte those built on Windows.

**On macOS**, see [Other systems](#other-systems).

## Building

```bash
git clone https://github.com/SteamDeckJoker/saturn-tr-remix
cd saturn-tr-remix

python3 -m venv .venv               # if python3 isn't found: python -m venv .venv
source .venv/Scripts/activate       # Linux: source .venv/bin/activate
pip install -r requirements.txt

python tools/setup_toolchain.py

# put your disc images in external_resources/ (next section), then:
make extract-ps1                    # only with the PlayStation disc
make -j8 disc
```

The result is `build/disc/tomb.cue`, with its data track and 56 audio tracks beside
it. Activate the virtual environment again in each new shell before running `make`.

Only the first command may need `python3`: once the virtual environment is active,
`python` is the right one everywhere.

Add the PlayStation disc later if you like: `make extract-ps1`, then `make disc`
again, packs the levels again with its sounds.

## The discs

Rip your own discs as raw images, one `.bin` per track, and give them these names:

```
external_resources/
    tomb_raider_usa/
        Tomb Raider (USA).cue
        Tomb Raider (USA) (Track 01).bin
        ...
        Tomb Raider (USA) (Track 57).bin
    ps1/
        Tomb Raider (USA) (Rev 1) (Track 01).bin
```

Only the PlayStation disc's first track is read. If yours has another name, use
`make extract-ps1 PS1TRACK="path/to/track01.bin"`.

The build has been tested with discs whose data tracks have these checksums. The
European Saturn disc won't do: it holds an earlier version of the levels. The disc made
from the USA one starts on PAL Saturns too (tried in Mednafen only).

| Track 01 | SHA-1 |
|---|---|
| Saturn | `4ecca92d2c381edbe72acc32ac7dce2ffe6bac1d` |
| PlayStation | `83fd6516fc658cfc12cb1941907cfed054b72c13` |

## With or without the PlayStation disc

The disc changes the sound effects and the videos, and adds the Remix looks. The
levels' textures and meshes in the Saturn's colours are byte for byte the same either way.

| | Sound effect samples | Videos |
|---|---|---|
| With | The PlayStation's, at 11025 Hz | The PlayStation's pictures, re-encoded for the Saturn in 24-bit colour, with the Saturn's own sound |
| Without | The retail Saturn's: 5512.5 Hz, or 2500 Hz for 56 of the sounds | The retail Saturn's |

## The Graphics options

Five rows of the options ring's Graphics item (the sunglasses) change the game, left and right, each free of
the others and saved with the game:

- **Targeting**: with *Auto Change* (the first choice) the next enemy is targeted when hers dies with the fire
  button still held, as in Tomb Raider 2, and with two enemies ahead of her each pistol, magnum or Uzi aims at one of
  its own, as in OpenLara's PC version (the shotgun at one); with *Manual Change* she aims at one, and the button must
  be let go first, as in the original. It takes effect at once.
- **Aspect Ratio**: *4:3* (the first choice), or *16:9* for a widescreen TV or emulator set to stretch the picture to
  its full width: as much is seen up and down as at 4:3 and a third more across, and the world keeps its proportions.
  The texts, menus, pictures and videos are stretched with it. It takes effect at once.
- **Frame Cap** (not on a PAL Saturn): *60 fps* (the first choice) starts each frame as soon as the last is done and
  draws frames between the game's 30 ticks a second, which stay as they are; *30 fps* is the game as before.
- **Show FPS**: *Off* (the first choice), or *On*: top right the frames a second and the longest of what a frame takes the
  two CPUs and VDP1 (60 a second needs 16.7 ms of each), bottom right Lara's place and her room's number.
- **Reverberation**: *On* (the first choice): Lara's, the creatures' and the level's sounds echo by the size of the
  room the camera is in, as in OpenLara's PC version, worked out by the sound chip's own DSP (`tools/reverb.py`). The
  music doesn't. *Off*: as in the original. It takes effect at once.
- **Visual Enhancements**, only with the PlayStation disc:
  - *Original*: the Saturn's textures, colours and light.
  - *Remix* (the first choice): the PlayStation's pictures for the rooms, its light and its colours for everything
    else but Lara's top, which keeps the Saturn's green, and the crunch lab's smoother room textures
    (`tools/texart.py`, Anti-Crunch).
  - *Remix+*: the same with light that multiplies the colours as the PlayStation's does, where the Saturn's shading
    adds to them (`tools/huerows.py`, Multiply Light). It takes 15 KB more of work RAM. `make disc HUE_ROWS=0`
    leaves it out.
  - *Remaster* and *Remaster+*: *Remix* and *Remix+* with textures of *Tomb Raider I-III Remastered*, only for those who
    have converted them from their own copy (`tools/remaster.py`) into `external_resources/remaster/`, as
    `LEVEL1.rooms.npz` and `LEVEL1.objects.npz`. A level without them is Remix's or Remix+'s, and with none at all the
    menu is without the two.
- **Appearance**: Lara as in *Tomb Raider*, the Saturn's own model, or as in *Tomb Raider II* (the first choice), with
  the braid and shape [below](#laras-braid).

The next level loaded has the last two, which a line under them says until then: the disc has the levels once for each
look with each Lara (`LEVEL_SETS` in the Makefile).

Every level has all its sounds either way. A few cutscene sounds stay the Saturn's in
both, as the PlayStation disc has none for them. A disc built without it has so far
been tested only in Mednafen.

With the PlayStation disc there, `make disc` builds its videos, which needs
[ffmpeg](https://ffmpeg.org/) on the PATH, or in a folder named by `FFMPEG_DIR`
(`make disc FFMPEG_DIR=path/to/ffmpeg`, or that line in a file `local.mk` beside the
Makefile); make stops if it can't find it. `make disc FMV=saturn` keeps the retail
videos instead. The game is built with one video player or the other, never both, so
a change between them means a full rebuild. The first build encodes every
video at several settings, which takes about 15 minutes on 16 cores; later builds reuse
the encodes in `build/fmv/cache` (2.2 GB). The videos add a 186 MB track to the disc,
and the disc runs about 62 minutes.

## Lara's braid

With Appearance at Tomb Raider II Lara has a braid that swings with her moves, the fall and the water
(`openlara/braid.h`, `tools/braid.py`), in every level and cutscene. With the PC's Tomb Raider 2 at hand, her hairline,
the back of her head and her rounder torso are that game's, in the Saturn's own colours
(`tools/lara2.py`): put its first level at
`external_resources/tomb_raider_resources/Tomb-Raider-2/01-Great-Wall.TR2` (or `WALL.TR2`, straight in
`tomb_raider_resources`) before `make disc`. Without it the build shapes the head for the braid by itself.
Her top keeps the Saturn's green under the Remix lighting too (`keep_top` in `tools/pack_level.py`).

## The loading bar

The loading pictures, and the title's while it loads, have the PlayStation version's bar in the gold of the health
bar (`screenBar`, `saturn/screen.cpp`), which goes by the bytes read from the disc. A level's files are looked up in one pass
for it, which also shortens the load (the Caves from the picture to the level: 15.3 s before, 10.7 s now, in
Mednafen).

### If make can't find ffmpeg

[What you need](#what-you-need) has the commands that install it. Without the PlayStation
disc, or with `make disc FMV=saturn`, it isn't used.

To check, `ffmpeg -version` and `ffprobe -version` should each print a version. If they
don't, download ffmpeg from [ffmpeg.org](https://ffmpeg.org/download.html), unpack it, and
name the folder that holds `ffmpeg` and `ffprobe` (its `bin`) when you build:

```bash
make -j8 disc FFMPEG_DIR=C:/ffmpeg/bin
```

## Playing

- **Emulator:** open `build/disc/tomb.cue` in [Mednafen](https://mednafen.github.io/),
  which needs a Saturn BIOS image of your own.
- **Saturn:** this is tested with a [Satiator](https://www.satiator.net/): copy the cue,
  the `.iso` and the `.bin` files into one folder on its card.

## Troubleshooting

| Message | What to do |
|---|---|
| `No POSIX shell on PATH` | Run make from Git Bash |
| `GNU Make 4.3 or newer is needed` | Install a newer make; on macOS, Homebrew's is `gmake` |
| `can't import numpy, scipy and PIL` | Activate the virtual environment, or `pip install -r requirements.txt`. An install outside a virtual environment has to reach Python's own packages: make runs Python with `-I`, which ignores `pip install --user` |
| `No SH toolchain` | `python tools/setup_toolchain.py` |
| `No 68000 binutils` | Windows: `python tools/setup_toolchain.py`. Elsewhere: install them, and if their prefix isn't the usual one (`m68k-linux-gnu-`, or `m68k-elf-` on macOS), use `make M68K_PREFIX=prefix-` |
| `nothing to unpack them with` | `pip install -r requirements.txt` in the virtual environment, then run the setup again |
| `could not download` | A pinned download has moved. The compilers' URLs and checksums are at the top of `tools/setup_toolchain.py`; `make SH_BIN=... M68K_PREFIX=...` builds with others of your own |
| `checkout's path is too long`, or `No such file or directory` for a C++ header | Move the checkout to a path of 130 characters or fewer |
| `No rule to make target 'extract-ps1'`, `Nothing to be done` in a fresh checkout, or `cannot find 'ld'` | The folder's name has characters outside your Windows code page: move it |
| `Cannot create temporary file in C:\WINDOWS\` | That's MSYS2's make in Git Bash. Use it in MSYS2's own shell, or use the make above in Git Bash |
| `no such file` or `not a raw 2352-byte data track` | See [The discs](#the-discs). A single-file `.bin`, an `.iso`, or another name won't do |

Only the build needs what's above. The tools for working on the engine, such as the
debugging fork of Mednafen (`git submodule update --init tools/mednafen`), have needs of
their own, and some assume Windows and the author's setup.

## Other systems

**Linux** on x86-64 is tested on Ubuntu 24.04. The prebuilt compiler is statically
linked, so other distributions should work. On other machines, build
[the compiler](https://github.com/willll/Saturn-SDK-GCC-SH2) yourself and pass
`SH_BIN=its/bin` to make.

**macOS has never been tried.** The surest way there is the Linux steps in an x86-64
container or virtual machine, whose compiler gives the same disc as everywhere else.
Directly, on Apple silicon with macOS 15 or newer, this should be close:

```bash
brew install make zstd m68k-elf-binutils ffmpeg    # macOS's own make is too old
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python tools/setup_toolchain.py
gmake extract-ps1                           # only with the PlayStation disc
gmake -j8 disc
```

That compiler is GCC 14.1.0, the release's only macOS build, not the 14.2.0 used
everywhere else, so the program it builds may differ, and it hasn't been run on anything.

## Licence

The engine is GPL-3.0-only ([LICENSE](LICENSE)). It builds on
[OpenLara](https://github.com/XProger/OpenLara) (BSD-2-Clause, [openlara/LICENSE](openlara/LICENSE))
and [libyaul](https://github.com/yaul-org/libyaul) (MIT, notices in `saturn/cd.cpp` and
`saturn/font.cpp`). Its creature AI and traps follow [TR1X/TRX](https://github.com/LostArtefacts/TRX)
(GPL-3). The [SlaveDriver engine](https://github.com/Lobotomy-Software/SlaveDriver-Engine)
was studied for ideas; none of its code is used. Tomb Raider's game data is © Core Design /
Eidos, and comes from your own disc.
