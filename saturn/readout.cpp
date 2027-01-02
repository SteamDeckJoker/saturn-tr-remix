// See readout.h.
#include "readout.h"

#ifndef HW_LOG      // the debug overlay has the bitmap there, and its own numbers

#include "common.h"
#include "font.h"
#include "hw.h"
#include "screen.h"
#include "system.h"

extern Lara* players[MAX_PLAYERS];

// in low work RAM: seldom run, and slower to fetch
#define READOUT_CODE    __attribute__((noinline, section(".lowcode"), optimize("Os")))
#define PITCH           512     // pixels a line of the bitmap
#define MARGIN          16      // from the screen's right edge: inside the TV's
#define TOP_LINE        8
#define BOTTOM_LINE     16      // up from the last
#define CLEAR_LINES     2       // a piece's, after a picture
#define PLACE_FIELDS    12      // the place is read so often
#define LATE_FIELDS     12      // a master that never waits: a piece a frame then

static const char kTop[] = "            FPS     .  ms VDP1", kBottom[] = "X       Y       Z       R    ";
enum { TOP = sizeof(kTop) - 1, TOP_ROW = TOP / 2, BOTTOM = sizeof(kBottom) - 1, CELLS = TOP + BOTTOM };

static char gWanted[CELLS];
static char gDrawn[CELLS];      // what the bitmap shows, once it's clear
static bool gOn, gDue, gFormat;
static uint8 gCell;             // the next looked at
static int16 gLine;             // the next to clear
static uint32 gPicturesSeen = ~0u, gLinesSeen;
static uint32 gReadAt, gDueAt;
static int32 gFps, gPlace[4];   // x y z room
enum { UNITS = 3 };             // the master, the slave, VDP1
static const char kUnits[UNITS][5] = { "CPU1", "CPU2", "VDP1" };
static uint32 gTook[UNITS], gTookFrames;    // summed since the last reading
static uint32 gLongest, gLongestUnit;       // tenths of a ms

// value right-aligned, its last digit at end
READOUT_CODE static void number(char* end, int32 value, int32 width)
{
    uint32 v = value < 0 ? -value : value;
    char* const first = end - width;
    do
    {
        *end-- = char('0' + v % 10);
        v /= 10;
    } while (v && end > first);
    if (value < 0 && end > first) {
        *end-- = '-';
    }
    while (end > first) {
        *end-- = ' ';
    }
}

READOUT_CODE static void drawCell(int32 i)
{
    const bool top = i < TOP;
    const int32 x = SCREEN_WIDTH - MARGIN - 8 * (top ? TOP_ROW - i % TOP_ROW : CELLS - i);
    const int32 y = top ? TOP_LINE + 9 * (i / TOP_ROW) : SCREEN_HEIGHT - BOTTOM_LINE;
    const uint8_t* glyph = gFont8[gWanted[i] - FONT8_FIRST];
    volatile uint32* dst = (volatile uint32*)(VDP2_VRAM + (y * PITCH + x) * 2);
    uint32 above = 0;
    for (int32 row = 0; row < 8; row++, dst += PITCH / 2)
    {
        // white, its shadow a pixel right and down, else clear
        uint32 bits = glyph[row], shade = above << 1;
        above = bits;
        for (int32 k = 0; k < 4; k++, bits >>= 2, shade >>= 2)
        {
            const uint32 left = bits & 1 ? 0xFFFFu : (shade & 1) << 15, right = bits & 2 ? 0xFFFFu : (shade & 2) << 14;
            dst[k] = left << 16 | right;
        }
    }
    gDrawn[i] = gWanted[i];
}

READOUT_CODE static void readoutPiece()
{
    if (gLine < SCREEN_HEIGHT)
    {
        // a picture was there: clear before it shows over the frame
        volatile uint32* dst = (volatile uint32*)(VDP2_VRAM + gLine * PITCH * 2);
        for (int32 n = 0; n < CLEAR_LINES; n++, dst += PITCH / 2)
        {
            for (int32 i = 0; i < SCREEN_WIDTH / 2; i++) {
                dst[i] = 0;
            }
        }
        gLine += CLEAR_LINES;
        if (gLine >= SCREEN_HEIGHT)
        {
            memset(gDrawn, ' ', sizeof(gDrawn));
            screenOverlay(true);
        }
        return;
    }
    if (gFormat)
    {
        gFormat = false;
        number(gWanted + TOP_ROW - 5, gFps, 2);
        number(gWanted + TOP_ROW + 4, gLongest / 10, 3);
        gWanted[TOP_ROW + 6] = char('0' + gLongest % 10);
        memcpy(gWanted + TOP - 4, kUnits[gLongestUnit], 4);
        for (int32 i = 0; i < 3; i++) {
            number(gWanted + TOP + 6 + 8 * i, gPlace[i], 6);
        }
        number(gWanted + TOP + BOTTOM - 1, gPlace[3], 3);
        gCell = 0;
        return;
    }
    while (gCell < CELLS)
    {
        const int32 i = gCell++;
        if (gWanted[i] != gDrawn[i])
        {
            drawCell(i);
            return;
        }
    }
    gDue = false;
}

void readoutIdle()
{
    if (gDue) {
        readoutPiece();
    }
}

READOUT_CODE static void readoutSet()
{
    const uint32 now = gVblankCount;
    if (!screenOverlayFree())
    {
        gDue = false;
        return;
    }
    if (!gOn || gPicturesSeen != screenPictures() || gLinesSeen != uint32(SCREEN_HEIGHT))
    {
        gOn = true;
        gPicturesSeen = screenPictures();
        gLinesSeen = SCREEN_HEIGHT;
        gLine = 0;
        memcpy(gWanted, kTop, TOP);
        memcpy(gWanted + TOP, kBottom, BOTTOM);
        gReadAt = now - PLACE_FIELDS;
        screenOverlay(false);
    }
    if (now - gReadAt >= PLACE_FIELDS && !gDue)
    {
        gReadAt = gDueAt = now;
        gFps = X_MIN(fps, 60);
        gLongest = gLongestUnit = 0;
        for (int32 i = 0; i < UNITS; i++)
        {
            const uint32 tenths = gTookFrames ? gTook[i] / gTookFrames * 1280 / 28636 : 0;
            if (tenths > gLongest)
            {
                gLongest = X_MIN(tenths, 999u);
                gLongestUnit = i;
            }
            gTook[i] = 0;
        }
        gTookFrames = 0;
        if (const ItemObj* lara = (const ItemObj*)(const void*)players[0])
        {
            gPlace[0] = lara->pos.x;
            gPlace[1] = lara->pos.y;
            gPlace[2] = lara->pos.z;
            gPlace[3] = lara->room - rooms;
        }
        gFormat = gDue = true;
    }
    if (gDue && now - gDueAt > LATE_FIELDS) {
        readoutPiece();
    }
}

READOUT_CODE static void tookAdd(uint32 master)
{
    gTook[0] += master - X_MIN(master, gStats.waitTicks + gStats.slaveWaitTicks);
    gTook[1] += gStats.slaveWorkTicks;
    gTook[2] += gStats.vdp1Ticks;
    gTookFrames++;
}

void readoutTook(uint32_t master)
{
    if (gOn) {
        tookAdd(master);
    }
}

void readoutFrame(uint32_t took)
{
    gTook[1] += took;
    if (gShowFps && gLevelID != LVL_TR1_TITLE) {
        readoutSet();
    }
    else if (gOn)
    {
        gOn = gDue = false;
        screenOverlay(false);
    }
}

#else
void readoutFrame(uint32_t) {}
void readoutTook(uint32_t) {}
void readoutIdle() {}
#endif
