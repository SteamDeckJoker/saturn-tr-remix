// Trial: daylight falling through the openings in the roofs, as in Andreas' N64 version, but of VDP1's mesh polygons.
// From each rim of an opening rays hang down, leaning outwards, fading into the dark by their gouraud colours. Of the
// four sides only those that face the camera are drawn (from inside, those that face away): two of them never overlap.
#include "common.h"
#include "render.h"
#include "hw.h"
#include "rays.h"

#ifndef SHAFT_MODE
#define SHAFT_MODE 2
#endif

// All of it waits and runs in low work RAM: Tihocan's tomb has no high work RAM left for it.
#define SHAFT_CODE __attribute__((noinline, section(".lowcode")))
#define SHAFT_DATA __attribute__((section(".lowcode.data")))
#define SHAFT_CONST __attribute__((section(".lowcode.const")))

#if SHAFT_MODE
struct ShaftInfo
{
    int32 level, x0, x1, z0, z1, top, length;
    uint8 begin[4], spread[4], rooms[6];
};
SHAFT_CONST static const ShaftInfo kShafts[] = {
#include "light_places.h"
};
enum { SHAFT_TABLES = 128, SHAFT_NEAR = 900 };
// a ray: its edges across the side (of 64), how far down it goes (of 64), how bright
struct Ray { uint8 from, to, down, light; };
#if SHAFT_MODE == 1 || SHAFT_MODE == 4       // the side whole
#define SHAFT_TAPER 0
SHAFT_CONST static const Ray kRays[] = { { 0, 64, 44, 64 } };
#else
#define SHAFT_TAPER 6
SHAFT_CONST static const Ray kRays[] = { { 2, 14, 36, 50 }, { 20, 29, 46, 64 }, { 35, 47, 38, 56 }, { 53, 61, 46, 64 } };
#endif
#if SHAFT_MODE == 3
#define SHAFT_HOW   0x4100  // half transparent in the mesh
#elif SHAFT_MODE == 4
#define SHAFT_HOW   0x4300  // half transparent, no mesh
#else
#define SHAFT_HOW   0x4000
#endif

SHAFT_DATA uint16 gShaftTables[SHAFT_TABLES * 4] __attribute__((aligned(16))) = {};
static uint32 gShaftTable, gShaftSeen, gShaftLevel = ~0u;
static const ShaftInfo* gShaftFirst;
static int32 gShaftCount;
enum { SHAFT_LEVEL_MOST = 12 };
SHAFT_DATA static RectMinMax gShaftClip[SHAFT_LEVEL_MOST] = {};     // what the picture shows of each one's rooms, through their doors

SHAFT_CODE bool shaftLevel()
{
    if (!gPs1Colours)
        return false;   // Original: the game as it was
    for (uint32 i = 0; i < sizeof(kShafts) / sizeof(kShafts[0]); i++) {
        if (kShafts[i].level == gLevelID)
            return true;
    }
    return false;
}

SHAFT_CODE void shaftSeen(int32 room)
{
    if (!gPs1Colours)
        return;
    if (gShaftLevel != uint32(gLevelID))
    {
        gShaftLevel = gLevelID;
        gShaftCount = 0;
        for (uint32 i = 0; i < sizeof(kShafts) / sizeof(kShafts[0]); i++) {
            if (kShafts[i].level == gLevelID && !gShaftCount++) {
                gShaftFirst = kShafts + i;
            }
        }
    }
    for (int32 k = 0; k < gShaftCount; k++) {
        for (int32 i = 0; i < 6; i++) {
            if (gShaftFirst[k].rooms[i] == room) {
                const RectMinMax &c = rooms[room].clip;
                RectMinMax &all = gShaftClip[k];
                if (!(gShaftSeen >> k & 1)) {
                    all = c;
                }
                all.x0 = X_MIN(all.x0, c.x0);
                all.y0 = X_MIN(all.y0, c.y0);
                all.x1 = X_MAX(all.x1, c.x1);
                all.y1 = X_MAX(all.y1, c.y1);
                gShaftSeen |= 1 << k;
            }
        }
    }
}

SHAFT_CODE static vec3i shaftView(int32 x, int32 y, int32 z)
{
    const int32 dx = x - gCameraViewPos.x, dy = y - gCameraViewPos.y, dz = z - gCameraViewPos.z;
    const int16* m = gViewRotation;
    return _vec3i((m[0] * dx + m[1] * dy + m[2] * dz) >> FIXED_SHIFT,
                  (m[3] * dx + m[4] * dy + m[5] * dz) >> FIXED_SHIFT,
                  (m[6] * dx + m[7] * dy + m[8] * dz) >> FIXED_SHIFT);
}

SHAFT_CODE static int32 shaftOut(const ShaftInfo &s, int32 i, int32 y)
{
    return s.begin[i] == 255 ? 0 : X_MAX(y - s.begin[i] * 64, 0) * s.spread[i] >> 8;
}

// the corner between sides i - 1 and i, y under the rim
SHAFT_CODE static vec3i shaftCorner(const ShaftInfo &s, int32 i, int32 y)
{
    i &= 3;
    return shaftView(i == 0 || i == 3 ? s.x0 - shaftOut(s, 3, y) : s.x1 + shaftOut(s, 1, y), s.top + y,
                     i < 2 ? s.z0 - shaftOut(s, 0, y) : s.z1 + shaftOut(s, 2, y));
}

// light of 64 over what the rays end in, as a gouraud table's colour for a middle grey face. In the mesh a ray
// replaces half the pixels, so one darker than what is behind it would darken it: bright (0 to 8) lifts both ends.
SHAFT_CODE static uint16 shaftColor(int32 light, int32 bright)
{
    if (gRaysAdded)     // over black: 16 is none
        return 0x8000 | (16 + (9 * light >> 6)) << 10 | (16 + (8 * light >> 6)) << 5 | (16 + (7 * light >> 6));
    const int32 r = X_MIN(5 + bright * 2 + (12 * light >> 6), 28), g = X_MIN(6 + bright * 2 + (14 * light >> 6), 29),
                b = X_MIN(7 + bright * 2 + (16 * light >> 6), 30);
    return 0x8000 | (b + 1) << 10 | (g + 1) << 5 | (r + 1);
}

// each opening's, by the picture behind it
SHAFT_CONST static const uint8 kBright[] = { 7, 7, 6, 6, 0, 0, 4, 4, 4, 4, 4, 4,  3, 3, 3, 3, 3, 3, 3,  3, 0, 3, 0 };

SHAFT_CODE static void shaftSide(const ShaftInfo &s, int32 i, int32 near)
{
    const int32 bright = uint32(&s - kShafts) < sizeof(kBright) ? kBright[&s - kShafts] : 0;
    const int32 begin = s.begin[i] * 64, reach = s.length - begin;
    const vec3i a = shaftCorner(s, i, begin), b = shaftCorner(s, i + 1, begin);
    const vec3i d = shaftCorner(s, i, s.length), c = shaftCorner(s, i + 1, s.length);
    if (reach <= 0 || (a.z < 256 && b.z < 256 && c.z < 256 && d.z < 256))
        return;
    // one piece a ray; close by two, so that what passes the camera doesn't take the whole ray with it
    const int32 rows = a.z > 1024 && b.z > 1024 && c.z > 1024 && d.z > 1024 ? 1 : 2, shift = (rows - 1) * 2;
    for (uint32 n = 0; n < sizeof(kRays) / sizeof(kRays[0]); n++)
    {
        const Ray &ray = kRays[n];
        int32 left = 0, right = 0, depth = 0;
        bool good = false;
        for (int32 row = 0; row <= rows; row++)
        {
            const int32 t = ray.down * row >> (rows - 1);
            const int32 less = SHAFT_TAPER * (ray.to - ray.from) * row >> (3 + rows);   // narrower further down
            const int32 from = ray.from + less, to = ray.to - less;
            #define ALONG(e, k) (((a.k * (64 - e) + b.k * e) >> 6) * (64 - t) + ((d.k * (64 - e) + c.k * e) >> 6) * t >> 6)
            const int32 z0 = ALONG(from, z), z1 = ALONG(to, z);
            bool in = z0 >= 192 && z1 >= 192 && z0 < 20000 && z1 < 20000;
            int32 l = 0, r = 0;
            if (in)
            {
                const int32 x0 = FRAME_WIDTH / 2 + (ALONG(from, x) << 8) / z0, y0 = FRAME_HEIGHT / 2 + (ALONG(from, y) << 8) / z0;
                const int32 x1 = FRAME_WIDTH / 2 + (ALONG(to, x) << 8) / z1, y1 = FRAME_HEIGHT / 2 + (ALONG(to, y) << 8) / z1;
                in = abs(x0) < 1000 && abs(x1) < 1000 && abs(y0) < 1000 && abs(y1) < 1000;
                l = int32(uint32(x0) << 16 | uint16(y0));
                r = int32(uint32(x1) << 16 | uint16(y1));
            }
            if (in && good)
            {
                const int32 x[4] = { left >> 16, right >> 16, r >> 16, l >> 16 };
                const int32 y[4] = { int16(left), int16(right), int16(r), int16(l) };
                // what of it can be seen
                const RectMinMax &c = gShaftClip[&s - gShaftFirst];
                const int32 x0 = X_MAX(X_MIN(X_MIN(x[0], x[1]), X_MIN(x[2], x[3])), c.x0), x1 = X_MIN(X_MAX(X_MAX(x[0], x[1]), X_MAX(x[2], x[3])), c.x1);
                const int32 y0 = X_MAX(X_MIN(X_MIN(y[0], y[1]), X_MIN(y[2], y[3])), c.y0), y1 = X_MIN(X_MAX(X_MAX(y[0], y[1]), X_MAX(y[2], y[3])), c.y1);
                if (x0 < x1 && y0 < y1)
                {
                    const uint32 at = gShaftTable++ & (SHAFT_TABLES - 1);
                    const int32 light = ray.light * near >> 6;
                    const int32 p = rows - row + 1, q = rows - row;
                    uint16* table = (uint16*)(uint32(gShaftTables + at * 4) | 0x20000000);
                    // VDP1 draws lines from side A-D to side B-C: along the ray, so few and long ones
                    table[0] = table[3] = shaftColor(light * p * p >> shift, bright);
                    table[1] = table[2] = shaftColor(light * q * q >> shift, bright);
                    const int32 bucket = renderShaftQuad(SHAFT_HOW | at, left, l, r, right, (depth + z0 + z1) >> 2);
                    if (gRaysAdded && bucket >= 0) {
                        raysQuad(x0, y0, x1, y1, bucket);
                    }
                }
            }
            left = l;
            right = r;
            depth = z0 + z1;
            good = in;
        }
    }
}

SHAFT_CODE void shaftFlush()
{
    const uint32 seen = gShaftSeen;
    gShaftSeen = 0;
    for (int32 k = 0; seen >> k; k++)
    {
        if (!(seen >> k & 1))
            continue;
        const ShaftInfo &s = gShaftFirst[k];
        const int32 y = gCameraViewPos.y - s.top;
        // how far the camera is outside each side's plane, at its own height
        const int32 out[4] = { s.z0 - shaftOut(s, 0, y) - gCameraViewPos.z, gCameraViewPos.x - s.x1 - shaftOut(s, 1, y),
                               gCameraViewPos.z - s.z1 - shaftOut(s, 2, y), s.x0 - shaftOut(s, 3, y) - gCameraViewPos.x };
        bool outside = false;
        for (int32 i = 0; i < 4; i++) {
            outside |= s.begin[i] != 255 && out[i] > 0;
        }
        for (int32 i = 0; i < 4; i++)
        {
            const int32 near = X_MIN(abs(out[i]) * 64 / SHAFT_NEAR, 64);
            if (s.begin[i] != 255 && (out[i] > 0) == outside && near > 16) {
                shaftSide(s, i, near);
            }
        }
    }
}
#else
uint16 gShaftTables[4];
bool shaftLevel() { return false; }
void shaftSeen(int32) {}
void shaftFlush() {}
#endif
