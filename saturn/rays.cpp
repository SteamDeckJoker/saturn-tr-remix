// See rays.h.
#include "rays.h"

#include "hw.h"
#include "system.h"
#include "screen.h"
#include "slave.h"
#include "plane.h"
#include "shadows.h"
#include "frame.h"
#include "platform.h"

void* osHighAlloc(unsigned int bytes);      // common.h

#define X_MIN(a, b) ((a) < (b) ? (a) : (b))
#define X_MAX(a, b) ((a) > (b) ? (a) : (b))

#define RAY_CODE __attribute__((noinline, section(".lowcode"), optimize("O2")))

#define RAY_LEFT    SCREEN_WIDTH    // where the frame buffer is free
#define RAY_WIDTH   160
#define RAY_CMDS    256             // the block's at most: 4 to set up, the rays, what is in front, 1 to end
#define STRIP_ROWS  8               // what goes through work RAM at a time
#define PAGE_LINES  128             // the bitmap's two pages, right of its lines' shown part too: one is shown, one written
#define DOWN        2               // the rays' lines to the frame's: 1 << DOWN (they fall steeply, so few do)
#define BIAS        0x04000400      // the corners' 11 bits from 0 up
#define CORNER_BITS 0x07FF07FF
#define SIGNS       0x80008000

#define CCCTL_ADD   0x0100
#define CCCTL_N0    0x0001
#define WCTLA_N0_IN_W0  0x0003      // NBG0 clear outside window 0
#define VDP2_WPSX0  REG16(0x25F800C0)
#define VDP2_WPSY0  REG16(0x25F800C2)
#define VDP2_WPEX0  REG16(0x25F800C4)
#define VDP2_WPEY0  REG16(0x25F800C6)

struct RayBox { int16_t x, y, width, height; };     // x in half pixels, y in 1 << DOWN lines

bool gRaysAdded;
static uint32_t *gBlock, *gStrip;                   // high work RAM, the level's
static uint32_t (*gTables)[STRIP_ROWS * 3];         // the SCU's (which reads no low work RAM), there too, each from 128 bytes on
static int32_t gCount, gX0, gY0, gX1, gY1, gBucket; // the quads so far
static int32_t gBlockCmds;                          // the made list's, 0 for none
static RayBox gMade, gDrawing, gPage;
static bool gIsDrawing, gPageReady, gShown;
static uint8_t gPageAt;

RAY_CODE void raysLevel(bool can)
{
    raysHide();
    gRaysAdded = false;
    gCount = gBlockCmds = 0;
    gIsDrawing = gPageReady = false;
    if (!can)
        return;
    gBlock = (uint32_t*)osHighAlloc(RAY_CMDS * 32 + STRIP_ROWS * RAY_WIDTH * 2 + 2 * sizeof(gTables[0]) + 127);
    gStrip = gBlock + RAY_CMDS * 8;
    gTables = (uint32_t(*)[STRIP_ROWS * 3])((uintptr_t(gStrip) + STRIP_ROWS * RAY_WIDTH * 2 + 127) & ~127u);
    gRaysAdded = gBlock != nullptr;
}

RAY_CODE void raysQuad(int32_t x0, int32_t y0, int32_t x1, int32_t y1, int32_t bucket)
{
    if (!gCount++)
    {
        gX0 = gY0 = 0x7FFF;
        gX1 = gY1 = -0x7FFF;
        gBucket = bucket;
    }
    gBucket = X_MAX(gBucket, bucket);
    gX0 = X_MIN(gX0, x0);
    gY0 = X_MIN(gY0, y0);
    gX1 = X_MAX(gX1, x1);
    gY1 = X_MAX(gY1, y1);
}

static inline uint32_t halved(uint32_t corner)
{
    return (corner >> 1 & 0x03FF0000) | (corner & 0x7FF) >> DOWN;
}

namespace render {

// The rays' commands taken out of the frame's list and into the block, halved, and after them, clear, each face
// nearer than the first of them that reaches into their box.
RAY_CODE void raysMake()
{
    int32_t rays = gCount;
    gCount = gBlockCmds = 0;
    if (!rays)
        return;
    int32_t left = X_MAX(gX0, 0) >> 1, right = X_MIN(gX1, SCREEN_WIDTH - 1) >> 1;
    const int32_t top = X_MAX(gY0, 0) >> DOWN, bottom = X_MIN(gY1, SCREEN_HEIGHT - 1) >> DOWN;
    left &= ~1;
    if (right < left || bottom < top)
        return;
    if (right - left >= RAY_WIDTH)
    {
        left = (left + right - RAY_WIDTH + 1) >> 1 & ~1;
        right = left + RAY_WIDTH - 1;
    }
    gMade.x = left;
    gMade.y = top;
    gMade.width = (right - left + 2) & ~1;
    gMade.height = bottom - top + 1;

    const uint32_t low = uint32_t(left * 2 + 1024) << 16 | ((top << DOWN) + 1024);
    const uint32_t high = (uint32_t(right * 2 + 1025) << 16 | ((bottom << DOWN) + 1023 + (1 << DOWN))) | SIGNS;
    uint32_t link = frameBucket(gBucket);
    if (!link) {
        link = *uncached(&gFrameCmds[0].w[0]) & 0xFFFF;
    }
    uint32_t* out = gBlock + 4 * 8;
    const int32_t room = X_MIN(RAY_CMDS, X_MAX(shadowsFreeSlots() - 1 - gFrameEnd, gMeshFirst - facesSlot(gRoomList.link)));
    if (room < rays + 5)
        return;
    uint32_t* const end = gBlock + (room - 1) * 8;
    const uint32_t* const figures = (const uint32_t*)(gFrameCmds + gMeshFirst);
    cachePurge();       // the slave wrote some of them
    bool behind = true;
    for (int32_t n = 0; n < MAX_CMDS && out < end; n++)
    {
        uint32_t* const w = (uint32_t*)((uint8_t*)gFrameCmds + (link * 8 - VRAM_FRAME_CMDS));
        const uint32_t w0 = w[0], w1 = w[1];
        if (int32_t(w0) < 0)
            break;
        link = w0 & 0xFFFF;
        if (w0 >> 30)
            continue;
        const bool ray = (w1 & 0x01040000) == 0x01040000;      // gouraud and mesh: theirs alone
        if (ray)
        {
            behind = false;
            rays--;
            w[0] = w0 | CMD_SKIP << 16;
        }
        else if (behind || w1 & 0x01030000 || (rays > 0 && w < figures))
            continue;       // what is see-through covers nothing; of the rooms only what is nearer than every ray
        uint32_t a = (w[3] & CORNER_BITS) ^ BIAS, c = (w[5] & CORNER_BITS) ^ BIAS, b, d;
        if ((w0 >> 16 & 15) == CMD_SCALED_SPRITE)
        {
            b = (c & 0xFFFF0000) | (a & 0xFFFF);
            d = (a & 0xFFFF0000) | (c & 0xFFFF);
        }
        else
        {
            b = (w[4] & CORNER_BITS) ^ BIAS;
            d = (w[6] & CORNER_BITS) ^ BIAS;
        }
        const uint32_t from = ((a | SIGNS) - low) | ((b | SIGNS) - low) | ((c | SIGNS) - low) | ((d | SIGNS) - low);
        const uint32_t to = (high - a) | (high - b) | (high - c) | (high - d);
        if (~(from & to) & SIGNS)
            continue;
        out[0] = CMD_POLYGON << 16;
        out[1] = ray ? uint32_t(PMOD_USER_CLIP | PMOD_NO_ECD_SPD | PMOD_GOURAUD) << 16 | 0x8000
                     : uint32_t(PMOD_USER_CLIP | PMOD_NO_ECD_SPD) << 16;
        out[3] = halved(a);
        out[4] = halved(b);
        out[5] = halved(c);
        out[6] = halved(d);
        out[7] = w[7];
        out += 8;
    }

    uint32_t* const block = gBlock;
    const uint32_t corner = uint32_t(RAY_LEFT + gMade.width - 1) << 16 | (gMade.height - 1);
    block[0] = CMD_SYSTEM_CLIP << 16;
    block[5] = 511 << 16 | 255;
    block[8] = CMD_USER_CLIP << 16;
    block[11] = RAY_LEFT << 16;
    block[13] = corner;
    block[16] = CMD_POLYGON << 16;              // cleared, the local coordinates still the last list's: none
    block[17] = PMOD_NO_ECD_SPD << 16;
    block[19] = RAY_LEFT << 16;
    block[20] = corner & 0xFFFF0000;
    block[21] = corner;
    block[22] = RAY_LEFT << 16 | (corner & 0xFFFF);
    block[24] = CMD_LOCAL_COORD << 16;
    block[27] = uint32_t(RAY_LEFT - left - 512) << 16 | uint16_t(-(1024 >> DOWN) - top);
    out[0] = (0x1000 | CMD_SYSTEM_CLIP) << 16 | 0x20 / 8;   // the frame's again, on to the list's second command
    out[5] = (SCREEN_WIDTH - 1) << 16 | (SCREEN_HEIGHT - 1);
    gBlockCmds = (out - block) / 8 + 1;
}

}

// In VDP1's memory the block lies after the list, or between its rooms' commands and the meshes'.
RAY_CODE void raysUpload(int32_t rooms, int32_t meshes, int32_t end)
{
    uint32_t start = CMD_SYSTEM_CLIP << 16;
    const int32_t freeSlot = end + gBlockCmds <= shadowsFreeSlots() ? end : rooms;
    gIsDrawing = gBlockCmds && (freeSlot == end || rooms + gBlockCmds <= meshes);
    if (gIsDrawing)
    {
        const uint32_t to = VRAM_FRAME_CMDS + freeSlot * 32;
        dmaToVdp1(gBlock, to, gBlockCmds * 32);
        gDrawing = gMade;
        start |= 0x1000 << 16 | to / 8;
    }
    gBlockCmds = 0;
    REG32(VDP1_VRAM) = start;
}

RAY_CODE static void raysRun(const uint32_t* table, uint32_t add)
{
    SCU_D0W = uint32_t(table) & 0x07FFFFFF;
    SCU_D0AD = add;
    SCU_D0MD = 0x01000007;      // by the table, started by the CPU
    SCU_D0EN = 0x101;
    dmaWait();
}

RAY_CODE void raysDrawn()
{
    if (!gIsDrawing)
        return;
    gIsDrawing = false;
    dmaWait();
    gPageAt ^= 1;
    gPage = gDrawing;
    const uint32_t bytes = gPage.width * 2, ram = uint32_t(gStrip) & 0x07FFFFFF;
    uint32_t from = (VDP1_FB & 0x07FFFFFF) + RAY_LEFT * 2;
    uint32_t to = (VDP2_VRAM & 0x07FFFFFF) + gPageAt * PAGE_LINES * 1024 + RAY_LEFT * 2;
    for (int32_t rows = gPage.height; rows > 0; rows -= STRIP_ROWS)
    {
        volatile uint32_t *in = uncached(gTables[0]), *out = uncached(gTables[1]);
        const int32_t n = X_MIN(rows, STRIP_ROWS);
        for (int32_t i = 0; i < n; i++, in += 3, out += 3, from += 1024, to += 1024)
        {
            const uint32_t last = i == n - 1 ? 0x80000000 : 0, at = ram + i * bytes;
            in[0] = out[0] = bytes;
            in[1] = at;
            in[2] = from | last;
            out[1] = to;
            out[2] = at | last;
        }
        raysRun(gTables[0], 0x102);     // the SCU doesn't go from VDP1 to VDP2
        raysRun(gTables[1], 0x101);
    }
    gPageReady = true;
}

RAY_CODE static void bitmapPlain()
{
    gShown = false;
    VDP2_CCCTL = planeCalc();
    VDP2_WCTLA = 0;
    VDP2_SCXIN0 = 0;
    VDP2_SCYIN0 = 0;
    VDP2_ZMXIN0 = 1;
    VDP2_ZMXDN0 = 0;
    VDP2_ZMYIN0 = 1;
    VDP2_ZMYDN0 = 0;
}

RAY_CODE void raysShow()
{
    if (gPageReady && screenOverlayFree())
    {
        gPageReady = false;
        gShown = true;
        VDP2_WPSX0 = gPage.x * 4;       // in half dots
        VDP2_WPEX0 = (gPage.x + gPage.width) * 4 - 2;
        VDP2_WPSY0 = gPage.y << DOWN;
        VDP2_WPEY0 = ((gPage.y + gPage.height) << DOWN) - 1;
        VDP2_WCTLA = WCTLA_N0_IN_W0;
        VDP2_SCXIN0 = (RAY_LEFT - gPage.x) & 0x7FF;
        VDP2_SCYIN0 = (gPageAt * PAGE_LINES - gPage.y) & 0x7FF;
        VDP2_ZMXIN0 = 0;
        VDP2_ZMXDN0 = 0x8000;
        VDP2_ZMYIN0 = 0;
        VDP2_ZMYDN0 = 0x10000 >> DOWN;
        VDP2_CCCTL = planeCalc() | CCCTL_ADD | CCCTL_N0;
        screenRays(true);
    }
    else if (gShown)
    {
        bitmapPlain();
        screenRays(false);
    }
}

RAY_CODE void raysHide()
{
    gPageReady = false;
    if (gShown)
    {
        bitmapPlain();
        screenRays(false);
    }
}
