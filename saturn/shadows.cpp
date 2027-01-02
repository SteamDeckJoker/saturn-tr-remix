// The shadows under Lara and the others darken what they lie on, by VDP1's own shadow function: it halves the pixel
// under it. A distorted polygon's lines go over some pixels more than once, which would be halved again each time, so
// each of a shadow's quads becomes upright rectangles, a few lines high, that touch each pixel once. They take the
// quad's place in the frame's list. Where VDP1 can't read the floor's colour (VDP2's floors, hue rows) the quads stay the
// mesh they are, and so they do when there is no room.
#include "shadows.h"

#include "hw.h"
#include "system.h"
#include "screen.h"
#include "plane.h"
#include "slave.h"
#include "frame.h"
#include "draws.h"
#include "platform.h"

#define SHADOW_CODE __attribute__((noinline, section(".lowcode.shadows"), optimize("O2")))

extern unsigned char gShadowsOriginal;      // common.h

bool gShadowsDarken;

#define BANK_CMDS   (SHADOW_SLOTS / 2)      // a list's, at the end of VDP1's commands; the one being drawn has the other bank
#define QUAD_ROWS   16      // rectangles a whole shadow's height is split in at the most
#define SHADOW_LAST (MAX_CMDS - SHADOW_SLOTS)

__attribute__((noinline, section(".lowcode.shadows"))) int32_t shadowsFreeSlots()
{
    return gShadowsDarken ? SHADOW_LAST : MAX_CMDS;
}

static uint8_t gBank;
static int32_t gEndBefore;     // the last list's gFrameEnd

namespace render {

__attribute__((section(".lowcode.data"))) ShadowFaces gShadowFaces[MAX_SHADOW_FACES] = {};
int32_t gShadowFaceCount;

SHADOW_CODE void shadowsNote(uint32_t draw, const Command* first, const Command* end)
{
    if (gShadowFaceCount < MAX_SHADOW_FACES) {
        gShadowFaces[gShadowFaceCount++] = { uint16_t(draw), uint16_t(first - gFrameCmds), uint16_t(end - first) };
    }
}

static inline int32_t cornerX(uint32_t c) { return int16_t(c >> 16); }
static inline int32_t cornerY(uint32_t c) { return int16_t(c); }

// The quad's rectangles from VDP1's slot on, step lines each, to the list's command `link`: the next free slot.
// left: how many there is room for. 0: not done.
SHADOW_CODE static int32_t shadowQuad(const uint32_t* w, int32_t slot, int32_t left, int32_t step)
{
    struct Edge { int32_t top, bottom, x, slope; } edges[4];
    int32_t count = 0, top = 0x7FFF, bottom = -0x7FFF;
    for (int32_t i = 0; i < 4; i++)
    {
        uint32_t a = w[3 + i], b = w[3 + ((i + 1) & 3)];
        if (cornerY(a) == cornerY(b))
            continue;
        if (cornerY(a) > cornerY(b))
        {
            const uint32_t t = a;
            a = b;
            b = t;
        }
        Edge &e = edges[count++];
        e.top = cornerY(a);
        e.bottom = cornerY(b);
        e.slope = (cornerX(b) - cornerX(a)) * 65536 / (e.bottom - e.top);
        e.x = cornerX(a) * 65536;
        top = e.top < top ? e.top : top;
        bottom = e.bottom > bottom ? e.bottom : bottom;
    }
    top = top < 0 ? 0 : top;
    bottom = bottom > SCREEN_HEIGHT ? SCREEN_HEIGHT : bottom;
    volatile uint32_t* out = (volatile uint32_t*)(VDP1_VRAM + VRAM_FRAME_CMDS) + slot * 8;
    int32_t made = 0;
    for (int32_t y = top & ~(step - 1); y < bottom; y += step)
    {
        const int32_t from = y < top ? top : y, to = y + step < bottom ? y + step : bottom;
        int32_t x0 = 0x7FFFFFFF, x1 = -0x7FFFFFFF;
        for (int32_t i = 0; i < count; i++)
        {
            const Edge &e = edges[i];
            if (from < e.top || from >= e.bottom)
                continue;
            const int32_t x = e.x + e.slope * (from - e.top);
            x0 = x < x0 ? x : x0;
            x1 = x > x1 ? x : x1;
        }
        // a pixel on the edge of two quads is the right one's
        int32_t l = (x0 + 0xFFFF) >> 16, r = ((x1 + 0xFFFF) >> 16) - 1;
        l = l < 0 ? 0 : l;
        r = r > SCREEN_WIDTH - 1 ? SCREEN_WIDTH - 1 : r;
        if (x0 > x1 || l > r)
            continue;
        if (made == left)
            return -1;
        out[0] = (0x1000 | CMD_POLYGON) << 16 | (VRAM_FRAME_CMDS + (slot + made + 1) * 32) / 8;
        out[1] = (w[1] & ~(uint32_t(PMOD_MESH) << 16)) | uint32_t(PMOD_SHADOW) << 16;
        out[3] = uint32_t(l) << 16 | from;
        out[4] = uint32_t(r) << 16 | from;
        out[5] = uint32_t(r) << 16 | (to - 1);
        out[6] = uint32_t(l) << 16 | (to - 1);
        out += 8;
        made++;
    }
    if (made) {
        out[-8] = (0x1000 | CMD_POLYGON) << 16 | (w[0] & 0xFFFF);
    }
    return made;
}

SHADOW_CODE void shadowsMake()
{
    const int32_t count = gShadowFaceCount, drawing = gEndBefore;
    gShadowFaceCount = 0;
    gEndBefore = gFrameEnd;
    // the banks free of this list's commands, and of the last one's, which VDP1 may be drawing
    if (!gShadowsDarken || gShadowsOriginal || !count || gFrameEnd >= SHADOW_LAST || drawing >= SHADOW_LAST)
        return;
    gBank ^= 1;
    int32_t slot = SHADOW_LAST + gBank * BANK_CMDS, left = BANK_CMDS;
    const DrawList &list = drawsList();
    const int32_t floorY = planeFloorY();
    for (int32_t n = 0; n < count; n++)
    {
        const ShadowFaces &s = gShadowFaces[n];
        int32_t floor = floorY;
        for (uint32_t k = 0; k < list.shadowCount; k++)
        {
            if (list.shadows[k].draw == s.draw) {
                floor = list.shadows[k].floor;
            }
        }
        if (floor == floorY)
            continue;
        int32_t top = 0x7FFF, bottom = -0x7FFF;
        for (int32_t i = 0; i < s.count; i++)
        {
            const uint32_t* w = gFrameCmds[s.slot + i].w;
            for (int32_t k = 3; k < 7; k++)
            {
                const int32_t y = cornerY(w[k]);
                top = y < top ? y : top;
                bottom = y > bottom ? y : bottom;
            }
        }
        int32_t step = 1;
        while (bottom - top > QUAD_ROWS * step) {
            step *= 2;
        }
        for (int32_t i = 0; i < s.count; i++)
        {
            uint32_t* const w = gFrameCmds[s.slot + i].w;
            if ((w[0] >> 16 & 0x400F) != CMD_POLYGON || !(w[1] >> 16 & PMOD_MESH))
                continue;
            const int32_t made = shadowQuad(w, slot, left, step);
            if (made < 0)
                return;
            // the quad itself skipped: on to its rectangles, and from their last to the next
            w[0] = made ? uint32_t(CMD_SKIP_JUMP) << 16 | (VRAM_FRAME_CMDS + slot * 32) / 8 : w[0] | uint32_t(CMD_SKIP) << 16;
            slot += made;
            left -= made;
        }
    }
}

}
