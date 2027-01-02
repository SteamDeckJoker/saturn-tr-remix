// OpenLara os* platform hooks.

#include "common.h"
#include "backup.h"
#include "savepack.h"
#include "cd.h"
#include "crash.h"
#include "detail.h"
#include "fmv.h"
#include "hw.h"
#include "input.h"
#include "plane.h"
#include "render.h"
#include "screen.h"
#include "slave.h"
#include "sound.h"
#include "trace.h"
#include "vram.h"

// Packed levels load into low work RAM, which nothing else uses: the pack,
// its texture set, then what the game asks for (osLowAlloc), under the save
// library's work area (common.h).
#define LEVEL_ADDR  ((uint8*)0x00200000)
#define LEVEL_END   (gMuseum >= 0 ? MUSEUM_ADDR : LOW_LEVEL_TOP)    // the museum's file is at its end
#define LEVEL_MAX   (LEVEL_END - uint32(LEVEL_ADDR))

// Code only the inventory runs goes to low work RAM (saturn.ld .lowcode) from where the BIOS put it, over the start of
// .bss, which is then cleared: before main and every other constructor.
extern "C" uint32 _low_code_start[], _low_code_end[], _low_code_load[];
__attribute__((constructor(101), section(".unpause"), optimize("Os"))) static void lowCodeMove()
{
    volatile uint32* from = _low_code_load;
    for (volatile uint32* to = _low_code_start; to != _low_code_end; from++)
    {
        *to++ = *from;
        *from = 0;
    }
}

static uint8* gLowFree;     // the low work RAM the level leaves, from here to LEVEL_END

void* osLowAlloc(uint32 bytes)
{
    bytes = (bytes + 15) & ~15;
    if (bytes > osLowLeft())
    {
        crashLog("LOWRAM", bytes);
        while (1);  // TODO error screen
    }
    uint8* p = gLowFree;
    gLowFree += bytes;
    return p;
}

// The room shades' tables, from the end of the level's .SUB: uint16 textures, uint16 tables, each texture's table
// (a byte), padded to 4 bytes, the tables, padded. They wait at the top of high work RAM, which the level claims
// last of all, for the rooms' stream (render.cpp renderLevelInit).
static const uint8* gShadeTables;

const void* osShadeTables(const uint8* &tableOf)
{
    const uint16* head = (const uint16*)gShadeTables;
    if (!head)
        return nullptr;
    tableOf = gShadeTables + 4;
    return tableOf + ((head[0] + 3) & ~3);
}

uint32 osLowLeft()
{
    return LEVEL_END - uint32(gLowFree);
}

// A level's files but its sound are on the disc once for each look its builder could make and each of its
// two Laras (common.h gPs1Colours, gLara2; the Makefile's LEVEL_SETS). A level loads from one of these
// folders whole (gLevelDir).
static const char* const LEVEL_DIRS[][2] = {
    { "DATA/",      "DATATR2/" },   // Original
    { "PS1DATA/",   "PS1TR2/"  },   // Remix
    { "HUEDATA/",   "HUETR2/"  },   // Remix+
    { "REMDATA/",   "REMTR2/"  },   // Remaster
    { "RMHDATA/",   "RMHTR2/"  },   // Remaster+
};
static const char* gLevelDir;   // the set the level loaded came from

int32 osPs1Colours()
{
    static int8 best = -1;
    if (best < 0)
    {
        enum { COUNT = sizeof(LEVEL_DIRS) / sizeof(LEVEL_DIRS[0]) - 1 };
        CdFile dirs[COUNT];
        for (int32 i = 0; i < COUNT; i++)
            dirs[i] = { LEVEL_DIRS[i + 1][0], 0, 0 };
        cdFindFiles("", dirs, COUNT, true);     // one look at the root
        for (best = 0; best < COUNT && dirs[best].lba; best++) {}
    }
    return best;
}

int32 osGetSystemTimeMS()
{
    return 0; // TODO FRT based timer
}

// The one saved game lives in backup RAM under a name of its own. Retail's
// (its write, 0604605c) is "TOMBRAIDER_", comment "SAVE_FILE": ours isn't
// retail's format, so under that name the game would read a retail save as
// its own and overwrite it on saving.
#if defined(SAVE_SPOT) || defined(LOAD_SPOT) || defined(TICK_REPLAY)
#define SAVE_FILE       "TOMBRAIDSPT"   // testing (main.cpp spotSave, a replay's saves): a file of its own, never the player's
#elif defined(START_LEVEL)
#define SAVE_FILE       "TOMBRAIDLVL"   // testing: a disc that starts in a level, whose saves must never go over the player's
#else
#define SAVE_FILE       "TOMBRAIDSAT"
#endif
#define SAVE_COMMENT    "SAVE_FILE"

// The level last loaded, and whether the next load skips its video: a saved
// game or a restart goes straight back in.
static LevelID gLoadedLevel = LVL_MAX;
static bool gSkipVideo;
static bool gGameComplete;

void osGameComplete()
{
    gGameComplete = true;
}

void osSetGamma(int32 gamma)
{
    screenGamma(gamma);
}

void osFadeOut()
{
    screenFadeOut();
}

void osDimTitle(bool dim)
{
    screenDimPicture(dim);
}

bool osCheckSave()
{
    return backupExists(SAVE_FILE);
}

uint8 progressPs1Colours();     // game.h
extern uint8 gFinished;     // game.h (not in common.h: the packer reads that)
#define SAVED_FINISHED  7   // its bit of the saved game's shadows byte

// The file whose first `used` bytes are in the saved game's area: packed, the
// rest to SAVE_FILE_BYTES zeros, and written.
static bool saveAreaWrite(uint32 used)
{
    // moved to the buffer's end, and packed from there to its start
    uint8* area = (uint8*)SAVE_AREA_ADDR;
    uint8* top = area + SAVEGAME_SIZE;
    memmove(top - used, area, used);
    used = savePack(top - used, top, area) - area;
    if (used > SAVE_FILE_BYTES)
        return false;
    memset(area + used, 0, SAVE_FILE_BYTES - used);
    return backupWrite(SAVE_FILE, SAVE_COMMENT, (const void*)SAVE_AREA_ADDR, SAVE_FILE_BYTES);
}

// The saved game's file read into its area, unpacked.
static bool saveAreaRead()
{
    if (!backupRead(SAVE_FILE, (void*)SAVE_AREA_ADDR, SAVEGAME_SIZE))
        return false;
    uint8* area = (uint8*)SAVE_AREA_ADDR;
    if (*area)      // packed (a plain file, from an older build, is as it is)
    {
        uint8* top = area + SAVEGAME_SIZE;
        memmove(top - SAVE_FILE_BYTES, area, SAVE_FILE_BYTES);
        saveUnpack(top - SAVE_FILE_BYTES, top, area);
    }
    return true;
}

bool osSaveGame()
{
    // the file: the game's header and progress, then its items, there
    // already (gSaveData)
    uint32 used = sizeof(SaveFile) + gSaveGame.dataSize;
    gProgress.ps1Colours = progressPs1Colours();
    gProgress.shadows = uint8(gShadowsOriginal | gResolutionTall << 1 | gWidescreen << 2 | !gReverb << 3 | !gFps60 << 4 | gFinished << SAVED_FINISHED);
    memcpy((void*)SAVE_AREA_ADDR, &gSaveFile, sizeof(SaveFile));
    return saveAreaWrite(used);
}

// The game finished, and "Save Game?" answered No: the saved game, if there is
// one, keeps that alone, so the title offers New Game+ after a power-off. Its
// level, position and choices stay as they were saved. In the file's area
// only: the game being played isn't touched.
void osMarkFinished()
{
    if (!osCheckSave() || !saveAreaRead())
        return;
    SaveFile* file = (SaveFile*)SAVE_AREA_ADDR;
    if (file->progress.shadows >> SAVED_FINISHED)
        return;
    file->progress.shadows |= 1 << SAVED_FINISHED;
    saveAreaWrite(sizeof(SaveFile) + file->game.dataSize);
}

BackupState osBackupState(int32 device, uint32* blocks)
{
    uint32_t n = 0;
    BackupState state = backupState(device, SAVE_FILE, SAVE_FILE_BYTES, &n);
    if (blocks) {
        *blocks = n;
    }
    return state;
}

void osBackupUse(int32 device)
{
    backupUse(device);
}

bool osBackupOn()
{
    return backupOn();
}

// game.h's (not in common.h: the packer reads that, and would pack every level again)
void progressGraphics();

bool osLoadGame()
{
    if (!osReadSave())
        return false;

    progressGraphics();
    gSkipVideo = true;
    return true;
}

// The saved game read: its header and progress into gSaveFile, its items
// left in low work RAM (gSaveData) for the load.
bool osReadSave()
{
    if (!saveAreaRead())
        return false;
    memcpy(&gSaveFile, (const void*)SAVE_AREA_ADDR, sizeof(SaveFile));
    // a finished game's save, or any made since; one from before the bit was kept has the bonus game alone
    gFinished |= gProgress.bonus | gProgress.shadows >> SAVED_FINISHED;
    return true;
}

void osJoyVibrate(int32 index, int32 L, int32 R)
{
}

void osSetPalette(const uint16* palette)
{
}

// The title's background: the inventory ring draws over it.
static uint8 gTitlePicture;

const void* osLoadScreen(LevelID id)
{
    traceStop();    // the picture stages over the trace
    screenShow("USAOPT", 352);
    traceResume();
    screenRelease(true);
    return &gTitlePicture;
}

const void* osPressStart()
{
    traceStop();
    screenShow("USATIT", 352);
    traceResume();
    screenRelease(true);
    return &gTitlePicture;
}

// Into the saved game's area: nothing saves or loads in a demo. The words are
// little-endian on the disc.
const int32* osLoadDemo(LevelID id)
{
    char path[32] = "DEMODATA/";
    strcat(path, (const char*)gLevelInfo[id].data);
    strcat(path, ".DEM");

    uint32* words = (uint32*)SAVE_AREA_ADDR;
    int32 size = cdLoadFile(path, words, SAVEGAME_SIZE);
    if (size < int32(8 * sizeof(int32)))
        return NULL;
    for (int32 i = 0; i < size / 4; i++) {
        words[i] = swap32(words[i]);
    }
    return (const int32*)words;
}

#ifndef NO_LEVEL_STARTS
// Into the saved game's area too, read as the level starts.
const void* osLoadStarts(int32 &size)
{
    size = cdLoadFile("DATA/STARTS.DAT", (void*)SAVE_AREA_ADDR, SAVEGAME_SIZE);
    return size > 0 ? (const void*)SAVE_AREA_ADDR : nullptr;
}
#endif

// The original's videos, each before its level (as its own debug menu pairs
// them), and the ending's
static const char* levelVideo(LevelID id)
{
    switch (id)
    {
        case LVL_TR1_GYM : return "MANSION";
        case LVL_TR1_1   : return "SNOW";
        case LVL_TR1_4   : return "LIFT";
        case LVL_TR1_8A  : return "VISION";
        case LVL_TR1_10A : return "CANYON";
        case LVL_TR1_10B : return "PYRAMID";
        case LVL_TR1_CUT_4 : return "PRISON";     // after Atlantis, before its cutscene
        default          : return NULL;
    }
}

static void playVideos(LevelID id)
{
    if (gGameComplete && id == LVL_TR1_TITLE)
    {
        gGameComplete = false;
        fmvPlay("END", false);
        // as the PlayStation's (80028ad0): "THE END" (tools/ps1picture.py: not on a disc made without the
        // PlayStation's), then the credits, each 5 s after its fade up; retail Saturn has the credits alone, 15 s
        fmvPicture("THEEND", 352, 30 + 300);
        fmvPicture("CRED224", 352, 30 + 300);
        fmvPlay("CORELOGO", false);
        fmvPlay("CAFE");
        return;
    }

    // the first load is the title, or a level started directly for testing
    bool fresh = (id != gLoadedLevel) && !gSkipVideo && gMuseum < 0 && (gLoadedLevel != LVL_MAX);
    gLoadedLevel = id;
    gSkipVideo = false;

    const char* video = levelVideo(id);
    if (fresh && video) {
        fmvPlay(video);
    }
}

// The original's loading pictures, one per area
static const char* loadingPicture(LevelID id)
{
    if (id == LVL_TR1_TITLE)
        return "USATIT";
    if (id == LVL_TR1_GYM)
        return "GYM224";
    if (id <= LVL_TR1_CUT_1)
        return "AZTEC224";  // Peru
    if (id <= LVL_TR1_CUT_2)
        return "GREEK224";
    if (id <= LVL_TR1_8C)
        return "EGYPT224";
    if (id == LVL_TR1_EGYPT || id == LVL_TR1_CAT)
        return "EGYPT224";
    return "ATLAN224";
}

// A level's files, in the order they load: all looked up before the first is read, so that the loading bar knows
// how much there is to come, and in one pass over their directory. Size 0: the disc has none.
enum { FILE_TEX, FILE_MSH, FILE_PKD, FILE_SUB, FILE_PLC, FILE_PLN, FILE_SFX, FILE_ITX, FILE_MSP, FILE_PKP, FILE_COUNT };
static const char* const FILE_EXTS[FILE_COUNT] = { ".TEX", ".MSH", ".PKD", ".SUB", ".PLC", ".PLN", ".SFX", ".ITX", ".MSP", ".PKP" };
static CdFile gFiles[FILE_COUNT];
static uint32 gBytesLoaded, gBytesTotal;    // of all of them, by the files before the one being read

static void filesFind(const char* level)
{
    char names[FILE_COUNT][16];
    for (int32 i = 0; i < FILE_COUNT; i++)
    {
        strcpy(names[i], level);
        strcat(names[i], FILE_EXTS[i]);
        gFiles[i] = { names[i], 0, 0 };
    }
    cdFindFiles(gLevelDir, gFiles, FILE_COUNT);
    if (gLevelDir != LEVEL_DIRS[0][0]) {
        cdFindFiles(LEVEL_DIRS[0][0], &gFiles[FILE_SFX], 1);     // every set's sound
    }

    gBytesLoaded = gBytesTotal = 0;
    for (int32 i = 0; i < FILE_COUNT; i++)
    {
        gFiles[i].name = nullptr;
        gBytesTotal += gFiles[i].size;
    }
}

static void loadProgress(uint32_t bytes)
{
    screenBar(gBytesLoaded + bytes, gBytesTotal);
}

// The bytes read, 0 without the file or the room for it, or a negative error.
static int32 fileLoad(int32 file, void* dst, uint32 maxSize)
{
    const uint32 size = gFiles[file].size;
    if (!size || size > maxSize)
        return 0;
    cdReadProgress = loadProgress;
    int32 ret = cdRead(gFiles[file].lba, size, dst);
    cdReadProgress = nullptr;
    gBytesLoaded += size;
    return ret ? ret : int32(size);
}

static uint32 loadOrHalt(int32 file, void* dst, uint32 maxSize)
{
    int32 size = fileLoad(file, dst, maxSize);
    crashLog(FILE_EXTS[file] + 1, size);
    if (size <= 0)
    {
        while (1); // TODO error screen
    }
    return size;
}

// The end of the low work RAM's share of a texture set too big for it, size bytes of which fit there and room in VDP2's
// VRAM: a whole number of sectors, the last of them the first in VDP2's VRAM too, so that a texture (a sector at most)
// that crosses from one to the other is whole there (renderer/textures.h TextureSet.tailAt).
static uint32 lowShare(uint32 size, int32 fits, uint32 room)
{
    const int32 least = int32((size + 2 * CD_SECTOR_SIZE - 1) & ~(CD_SECTOR_SIZE - 1)) - int32(room & ~(CD_SECTOR_SIZE - 1));
    return X_MAX(X_MAX(least, fits & ~(CD_SECTOR_SIZE - 1)), CD_SECTOR_SIZE);
}

// A file that may be another set's, with what differs in this one in the file patch (tools/levelpatch.py), read past its
// end for a moment.
static uint32 loadPatched(int32 file, int32 patch, void* dst, uint32 maxSize)
{
    const uint32 size = loadOrHalt(file, dst, maxSize);
    if (!gFiles[patch].size)
        return size;

    const uint32 end = (size + 15) & ~15;
    const uint16* p = (const uint16*)((uint8*)dst + end);
    loadOrHalt(patch, (void*)p, maxSize > end ? maxSize - end : 0);
    if (*(const uint32*)p != size)
    {
        crashLog("PATCH", size);
        while (1);  // TODO error screen
    }
    const uint32 own = ((const uint32*)p)[1];
    p += 4;
    uint16* to = (uint16*)dst;
    const uint16* from = to;
    while (p[0] | p[1])
    {
        uint32 keep = p[0];
        uint32 n = p[1];
        p += 2;
        if (from == to) {
            from = to += keep;
        } else {
            while (keep--)
                *to++ = *from++;
        }
        if (n & 0x8000) {
            from += int16(n << 1) >> 1;
        } else {
            from += n;
            while (n--)
                *to++ = *p++;
        }
    }
    return own;
}

// High work RAM the program leaves (from its bss's end to the master's
// stack, MASTER_STACK of it kept for that): the level's, taken in order as it
// loads (its mesh store, the renderer's tables, the block its rooms' vertices
// and faces are copied into: renderer/roomstream.h), all of it again for the next.
extern "C" uint8 _bss_end[], _stack_top[];     // saturn.ld's __bss_end, __stack_top
#define MASTER_STACK    (8 * 1024)
static uint8* gHighFree;
static const void* gMeshStore;

static void highReset()
{
    gHighFree = (uint8*)((uint32(_bss_end) + 15) & ~15);
}

uint32 osHighLeft()
{
    return uint32(_stack_top) - MASTER_STACK - uint32(gHighFree);
}

void* osHighAlloc(uint32 bytes)
{
    bytes = (bytes + 15) & ~15;
    if (bytes > osHighLeft())
        return nullptr;
    uint8* p = gHighFree;
    gHighFree += bytes;
    return p;
}

// The level's path searches: in low work RAM, or what's spare of high work RAM where a big level leaves too little there
// (gameLoadLevel).
#define LOW_KEPT        (48 * 1024)     // left for the eased light, the bodies and the changeable sectors
uint32 renderHighNeed();                // render.cpp

void* osCellsAlloc(uint32 bytes)
{
    if (level.version == PKD_TIGHT && osLowLeft() < bytes + LOW_KEPT && osHighLeft() >= bytes + renderHighNeed())
        return osHighAlloc(bytes);
    return osLowAlloc(bytes);
}

const void* osMeshStore()
{
    return gMeshStore;
}

// The meshes only the inventory's ring draws, in VDP2's VRAM or low work RAM, and their bytes; none: they're in the store.
#define RING_LOW_KEPT   0x10000     // the low work RAM they leave for the path searches and the changeable sectors
static uint8* gRingMeshes;
static uint32 gRingBytes;

const void* osRingMeshes(uint32 &bytes)
{
    bytes = gRingBytes;
    return gRingMeshes;
}

// The level's file as it loaded, in low work RAM (osLoadLevel).
const uint8* osLevelFile()
{
    return LEVEL_ADDR;
}

// A title picture kept in low work RAM for screenShow, if the title leaves room.
#define TITLE_LOW_SPARE (64 * 1024)     // left for the title level's own (its sectors take the rest)

#define TITLE_PICTURE   (352 * 224 * 2)

static void holdPicture(const char* name)
{
    const uint32 bytes = TITLE_PICTURE;
    if (osLowLeft() < bytes + TITLE_LOW_SPARE)
        return;
    char path[32] = "BINDATA/";
    strcat(path, name);
    strcat(path, ".BIN");
    void* data = osLowAlloc(bytes);
    if (screenCopyShown(name, 352, data) || cdLoadFile(path, data, bytes) == int32(bytes)) {
        screenHoldPicture(name, data);
    }
}

// The creature museum's code and tables (openlara/museum.h, saturn.ld .museum), a file beside the program. Its first
// words are the program's own ends: another build's would call into nowhere.
extern "C" uint8 _bss_end[];
__attribute__((section(".museum.head"), used)) static const void* const kMuseumHead[2] = { _bss_end, _low_code_load };

static_assert(MUSEUM_ADDR + MUSEUM_BYTES <= LOW_LEVEL_TOP, "the museum runs into the save area");

static void museumLoad()
{
    const int32 size = cdLoadFile("DATA/MUSEUM.BIN", (void*)MUSEUM_ADDR, MUSEUM_BYTES);
    crashLog("MUSEUM", size);
    const void* const volatile* head = (const void* const volatile*)MUSEUM_ADDR;
    if (size <= 0 || head[0] != _bss_end || head[1] != _low_code_load)
    {
        while (1);  // TODO error screen
    }
    cachePurge();
}

bool gExpansion;
bool gMuseumHere;

const void* osLoadLevel(LevelID id)
{
    const char* name = (const char*)gLevelInfo[id].data;

    screenHeldForget();     // in the low work RAM the level is about to take
    crashHold(true);
    traceStop();    // the loading picture stages over the trace
    crashLog("LEVEL", id);
#ifdef HW_LOG
    crashLog("PAD", padRaw());
#endif
    if (gLoadedLevel != LVL_MAX) {
        screenFadeOut();    // what showed to black first (retail's 0603a19c)
    }
    playVideos(id);
    screenShow(loadingPicture(id), id == LVL_TR1_TITLE ? 352 : 320);
    screenBarStart();
    // the disc looked up here whatever is wanted, never from a menu: a lookup under CD music restarts it
    gPs1Colours = visualWanted();
    gLara2 = gLara2Wanted;
    gLevelDir = LEVEL_DIRS[gPs1Colours][gLara2];

    filesFind(name);
    if (gMuseum >= 0) {
        museumLoad();
    }
    if (id == LVL_TR1_TITLE) {
        CdFile files[2] = { { "EGYPT.PKD", 0, 0 }, { "MUSEUM.BIN", 0, 0 } };
        cdFindFiles("DATA/", files, 2);
        gExpansion = files[0].size;
        gMuseumHere = files[1].size;
        gBytesTotal += TITLE_PICTURE;   // its options' picture (holdPicture)
    }

    // textures go straight to VDP1 VRAM, where the level's texture entries point
    uint32 texSize = loadOrHalt(FILE_TEX, (void*)(VDP1_VRAM + VRAM_TEX_BASE), VRAM_TEX_SIZE);
#ifdef HUE_ROWS
    texSize = renderHueLoaded(texSize);
#endif

    // high work RAM: the meshes as the renderer reads them, first
    highReset();
    gMeshStore = gHighFree;
    const uint32 storeSize = loadPatched(FILE_MSH, FILE_MSP, gHighFree, osHighLeft());
    osHighAlloc(storeSize);

    // low work RAM: the level, then the full-res room texture set, which the
    // CPU reads only to upload, as the original lays them out
    uint32 levelSize = (loadPatched(FILE_PKD, FILE_PKP, LEVEL_ADDR, LEVEL_MAX) + 15) & ~15;
    uint8* subData = LEVEL_ADDR + levelSize;
    uint32 subSize = gFiles[FILE_SUB].size;
    // the path searches and the rest have to fit beside it (gameLoadLevel): of a level too big for that, the set's end
    // is in VDP2's VRAM, under the inventory's textures and meshes (below), where no floor is drawn there
    const uint8* subEnd = subData + subSize;
    uint8* tail = nullptr;
    uint32 tailAt = 0;
    const uint32 cellBytes = (MAX_ENEMIES + MAX_PLAYERS) * ((const Level*)LEVEL_ADDR)->boxesCount * sizeof(Nav::Cell);
    const int32 fits = int32(LEVEL_MAX - levelSize - cellBytes - LOW_KEPT);
    if (((const Level*)LEVEL_ADDR)->version == PKD_TIGHT && !gFiles[FILE_PLC].size && int32(subSize) > fits)
    {
        const uint32 ringAt = ((const render::MeshStore*)gMeshStore)->ring;
        const uint32 above = ((gFiles[FILE_ITX].size + 15) & ~15) + (ringAt ? (storeSize - ringAt + 15) & ~15 : 0);
        const uint32 low = lowShare(subSize, fits, VDP2_BANK_B_END - VDP2_BANK_B - above);
        tail = (uint8*)VDP2_BANK_B;
        tailAt = low - CD_SECTOR_SIZE;
        crashLog("TAIL", subSize - tailAt);
        cdReadProgress = loadProgress;
        if (low > LEVEL_MAX - levelSize || cdRead(gFiles[FILE_SUB].lba, low, subData) ||
            cdRead(gFiles[FILE_SUB].lba + tailAt / CD_SECTOR_SIZE, subSize - tailAt, tail))
        {
            crashLog("SUB", low);
            while (1);  // TODO error screen
        }
        cdReadProgress = nullptr;
        gBytesLoaded += subSize;
        subEnd = tail + subSize - tailAt;
    }
    else {
        loadOrHalt(FILE_SUB, subData, LEVEL_MAX - levelSize);
    }
    // its last word: the bytes of the room shades' tables at its end, that word among them (4: no tables)
    const uint32 shadeBytes = *(const uint32*)(subEnd - 4);
    subSize -= shadeBytes;
    gShadeTables = nullptr;
    if (shadeBytes > 4)
    {
        uint8* kept = (uint8*)((uint32(_stack_top) - MASTER_STACK - shadeBytes) & ~3);
        memcpy(kept, subEnd - shadeBytes, shadeBytes);
        gShadeTables = kept;
    }
    detailInit(VRAM_TEX_BASE + texSize, subData, subSize, tail, tailAt);
    gLowFree = (uint8*)((uint32(subData) + (tail ? tailAt + CD_SECTOR_SIZE : subSize) + 15) & ~15);

    // the title's two pictures held: its pages change pictures with no CD read,
    // which would stop its music and start it over (osPressStart, osLoadScreen)
    if (id == LVL_TR1_TITLE)
    {
        holdPicture("USATIT");      // (the one shown: not read)
        cdReadProgress = loadProgress;
        holdPicture("USAOPT");
        cdReadProgress = nullptr;
        gBytesLoaded += TITLE_PICTURE;
    }

    // a floor and ceiling on VDP2, if the level has them: straight to bank B
    uint32 planeCells = gFiles[FILE_PLC].size;
    uint32 planeNames = 0;
    if (planeCells)
    {
        loadOrHalt(FILE_PLC, planeCellsAt(), planeCells);
        planeNames = loadOrHalt(FILE_PLN, planeNamesAt(), gFiles[FILE_PLN].size);
    }
    planeFar(renderDrawFar(id));
    planeLoaded(planeCells, planeNames);

    // VDP2's VRAM past the bitmap, at its top (hw.h): the inventory's item
    // textures, which the CPU copies to VDP1 VRAM when asked (some cutscenes
    // have none)
    uint32 itemSize = (gFiles[FILE_ITX].size + 15) & ~15;
    uint8* items = planeItemsAt(itemSize);
    if (!items || itemSize > VDP2_BANK_B_END - VDP2_BANK_B)
    {
        crashLog("ITEMS", itemSize);
        while (1);  // TODO error screen
    }

    // sound effects straight to sound RAM, and inventory item textures (some
    // cutscenes have neither)
    sndStop();
    fileLoad(FILE_SFX, (void*)(SOUND_RAM + SOUND_SAMPLES_ADDR), SOUND_REVERB_ADDR - SOUND_SAMPLES_ADDR);
    detailItemInit(items, X_MAX(0, fileLoad(FILE_ITX, items, itemSize)));

    // the meshes only the inventory's ring draws, the store's last, beside them: their high work RAM is the
    // level's (saturn/render.cpp ringLevel). Without the room there (Caves) they go in low work RAM, and where that
    // has little to spare they stay with the others
    gRingMeshes = nullptr;
    const uint32 ring = ((const render::MeshStore*)gMeshStore)->ring;
    if (ring)
    {
        gRingBytes = (storeSize - ring + 15) & ~15;
        gRingMeshes = planeRingAt(items, gRingBytes);
        if (!gRingMeshes && osLowLeft() >= gRingBytes + RING_LOW_KEPT) {
            gRingMeshes = (uint8*)osLowAlloc(gRingBytes);
        }
    }
    if (gRingMeshes)
    {
        const uint32* from = (const uint32*)((const uint8*)gMeshStore + ring);
        for (uint32 i = 0; i < gRingBytes / 4; i++) {
            ((volatile uint32*)gRingMeshes)[i] = from[i];
        }
        gHighFree = (uint8*)from;
    }

    if (planeLevel()) {
        traceLevel((const void*)VDP2_BITMAP_TAIL(SCREEN_HEIGHT), (const void*)VDP2_BANK_B);
    } else {
        traceLevel((const void*)(VDP2_BANK_B + (tail ? (gFiles[FILE_SUB].size - tailAt + 15) & ~15 : 0)), gRingMeshes && gRingMeshes < items && uint32(gRingMeshes) >= VDP2_BANK_B ? gRingMeshes : items);
    }

    if (id == LVL_TR1_TITLE) {
        screenBarEnd();     // its picture stays up behind the menu
    }
    planeReady();
    screenPlaneLevel(planeLevel());
    screenFadeIn();
    screenRelease(false);
    crashHold(false);
    return LEVEL_ADDR;
}
