#ifndef H_BRAID
#define H_BRAID

// Lara's braid: a chain of points hung from the back of her head, swung by her moves, the fall and the
// water, and a mesh drawn along each link (renderMesh). The meshes, where it is fixed and what it keeps out
// of come with the level (tools/braid.py); a level without the model has no braid.
//
// It is drawing's alone: moved as her item is drawn, on the master, by the ticks the game has run since, and
// it reads the game and writes none of it, so the logic (its random numbers too) runs as without it.
//
// Tomb Raider II's Appearance's alone (gLara2): the other's levels have the retail game's model there.

#include "common.h"

#define BRAID_SEGMENTS      6       // tools/braid.py SEGMENTS
#define BRAID_SHIFT         4       // its points in sixteenths of a unit
#define BRAID_STEPS         3       // the most ticks moved a frame
#define BRAID_JUMP          768     // she moved this far between two frames: put elsewhere, the braid hung afresh
#define BRAID_GRAVITY       (18 << BRAID_SHIFT)     // heavy: it hangs down again soon
#define BRAID_GRAVITY_WATER 12      // under water it sinks slowly

// the model's nodes, as tools/braid.py lays them
enum
{
    BRAID_NODE_ANCHOR,      // where it is fixed, from the head's joint
    BRAID_NODE_LENGTH,      // y a segment's length; z how far behind her torso's joint the shotgun on her back is
    BRAID_NODE_HEAD,        // the boxes: least corner, greatest
    BRAID_NODE_TORSO = BRAID_NODE_HEAD + 2,
    BRAID_NODE_HIPS  = BRAID_NODE_TORSO + 2
};

struct Braid
{
    const ItemObj* item;    // whose, or none yet
    LevelID level;
    uint32 time;            // the level's clock when it last moved
    vec3i root;             // where its anchor was then
    vec3i pos[BRAID_SEGMENTS + 1];
    vec3i old[BRAID_SEGMENTS + 1];      // a tick before
    int32 ambient;          // her light, eased
};

EWRAM_DATA Braid gBraid;

// saturn/render.cpp's
uint32 renderFlagsWith(const ItemObj* item, bool front);
void renderMeshWith(int32 mesh, int32 ambient, int32 range, uint32 flags);
#ifdef PAL_BLEND
#include "tween.h"
#endif

// A joint's matrix in the world but for her place, as the renderer poses it (renderer/pose.s
// drawLaraNodesLerp): under the one on top, each keyframe's, then between them.
static void braidNode(const vec3s &pos, const uint32* a, const uint32* b, int32 delta, int32 rate)
{
    if (delta)
    {
        matrixPush();
        matrixFrame(&pos, b);
        const Matrix to = matrixGet();
        matrixPop();
        matrixFrame(&pos, a);
        Matrix &m = matrixGet();
        #define BRAID_LERP(e)   m.e += (to.e - m.e) * delta / rate
        BRAID_LERP(e00); BRAID_LERP(e01); BRAID_LERP(e02); BRAID_LERP(e03);
        BRAID_LERP(e10); BRAID_LERP(e11); BRAID_LERP(e12); BRAID_LERP(e13);
        BRAID_LERP(e20); BRAID_LERP(e21); BRAID_LERP(e22); BRAID_LERP(e23);
        #undef BRAID_LERP
    } else {
        matrixFrame(&pos, a);
    }
}

// Where p (from the joint of m, in the joint's space) is in the world, from her place.
static vec3i braidPoint(const Matrix &m, const vec3s &p)
{
    const int32 shift = FIXED_SHIFT - BRAID_SHIFT;
    return _vec3i((m.e00 * p.x + m.e01 * p.y + m.e02 * p.z + m.e03) >> shift,
                  (m.e10 * p.x + m.e11 * p.y + m.e12 * p.z + m.e13) >> shift,
                  (m.e20 * p.x + m.e21 * p.y + m.e22 * p.z + m.e23) >> shift);
}

// A point (from her place) in the box from lo to hi round the joint of m goes out by its back, or by its
// front or a side if that is nearer.
static void braidOut(const Matrix &m, const vec3s &lo, const vec3s &hi, int32 back, vec3i &p)
{
    const int32 x = p.x - (m.e03 >> (FIXED_SHIFT - BRAID_SHIFT));
    const int32 y = p.y - (m.e13 >> (FIXED_SHIFT - BRAID_SHIFT));
    const int32 z = p.z - (m.e23 >> (FIXED_SHIFT - BRAID_SHIFT));
    // far off: nothing to test, and nothing below overflows
    if (abs(x) > (512 << BRAID_SHIFT) || abs(y) > (512 << BRAID_SHIFT) || abs(z) > (512 << BRAID_SHIFT))
        return;
    const int32 ly = (m.e01 * x + m.e11 * y + m.e21 * z) >> FIXED_SHIFT;
    if (ly <= lo.y << BRAID_SHIFT || ly >= hi.y << BRAID_SHIFT)
        return;
    const int32 lx = (m.e00 * x + m.e10 * y + m.e20 * z) >> FIXED_SHIFT;
    const int32 left = lx - (lo.x << BRAID_SHIFT), right = (hi.x << BRAID_SHIFT) - lx;
    if (left <= 0 || right <= 0)
        return;
    const int32 lz = (m.e02 * x + m.e12 * y + m.e22 * z) >> FIXED_SHIFT;
    const int32 behind = lz - (back << BRAID_SHIFT), ahead = (hi.z << BRAID_SHIFT) - lz;
    if (behind <= 0 || ahead <= 0)
        return;
    const int32 side = X_MIN(left, right);
    if (side < behind && side < ahead)
    {
        const int32 by = left < right ? -left : right;
        p.x += m.e00 * by >> FIXED_SHIFT;
        p.y += m.e10 * by >> FIXED_SHIFT;
        p.z += m.e20 * by >> FIXED_SHIFT;
    }
    else
    {
        const int32 by = behind <= ahead * 2 ? -behind : ahead;     // from its middle, by the back
        p.x += m.e02 * by >> FIXED_SHIFT;
        p.y += m.e12 * by >> FIXED_SHIFT;
        p.z += m.e22 * by >> FIXED_SHIFT;
    }
}

// v made length long; false for one of no length.
static bool braidSize(vec3i &v, int32 length)
{
    const int32 size = phd_sqrt(uint32(v.x * v.x) + uint32(v.y * v.y) + uint32(v.z * v.z));
    if (!size)
        return false;
    const int32 k = (length << 14) / size;  // a part of v is no more than size: the products fit
    v.x = v.x * k >> 14;
    v.y = v.y * k >> 14;
    v.z = v.z * k >> 14;
    return true;
}

// Her light at her head, as the renderer lights her (renderer/pose.s poseLightAsm): its range, and its
// direction to gLightView; the ambient by reference.
static int32 braidLight(const ItemObj* item, const vec3i &at, int32 &ambient)
{
    gLightView = _vec3i(0, 0, 0);
    if (item->intensity)
    {
        ambient = (item->intensity << 5) - 4096;
        return 0;
    }
    const RoomInfo* info = item->room->info;
    ambient = info->ambient << 5;
    if (!info->lightsCount)
        return 0;
    const int32 base = 8191 - ambient;
    int32 brightest = 0;
    vec3i dir = _vec3i(0, 0, 0);
    for (int32 i = 0; i < info->lightsCount; i++)
    {
        const Light &l = item->room->data.lights[i];
        const vec3i d = _vec3i((info->x << 8) + l.pos.x - at.x, l.pos.y - at.y, (info->z << 8) + l.pos.z - at.z);
        const int32 dist = (d.x * d.x + d.y * d.y + d.z * d.z) >> 12;
        const int32 att = X_SQR(l.radius << 8) >> 12;
        const int32 lum = dist + att > 0 ? (l.intensity << 5) * att / (dist + att) + base : base;
        if (lum > brightest)
        {
            brightest = lum;
            dir = d;
        }
    }
    const int32 mean = (brightest + base) >> 1;
    ambient = 8191 - mean;
    dir = _vec3i(dir.x >> 4, dir.y >> 4, dir.z >> 4);
    if (brightest <= mean || !braidSize(dir, 1 << 14))
        return 0;
    gLightView = lightToView(dir.x, dir.y, dir.z);
    return brightest - mean;
}

// The braid on item, Lara or a cutscene's (extra none: nothing of her turned but by her frames).
void braidDraw(const ItemObj* item, const ExtraInfoLara* extra)
{
    const Model &braid = level.models[ITEM_LARA_BRAID];
    const Model &model = level.models[item->type];
    if (!gLara2 || braid.count < BRAID_SEGMENTS || model.count != JOINT_MAX || !(item->visibleMask & (1 << JOINT_HEAD)))
        return;

    const ModelNode* fixed = level.nodes + braid.nodeIndex;
    const ModelNode* node = level.nodes + model.nodeIndex;
    const int32 length = fixed[BRAID_NODE_LENGTH].pos.y << BRAID_SHIFT;

    // her joints
    const AnimFrame *frameA, *frameB;
    int32 rate;
    const int32 delta = item->getFrames(frameA, frameB, rate);
    const uint32* a = (const uint32*)(frameA->angles + 1);
    const uint32* b = (const uint32*)(frameB->angles + 1);

    Matrix* oldMatrixPtr = gMatrixPtr;
    matrixPush();
    matrixSetIdentity();
    matrixRotateYXZ(item->angle.x, item->angle.y, item->angle.z);
    alignas(4) vec3s place = frameA->pos;      // matrixFrame reads it by the long
    if (delta)
    {
        place.x += (frameB->pos.x - place.x) * delta / rate;
        place.y += (frameB->pos.y - place.y) * delta / rate;
        place.z += (frameB->pos.z - place.z) * delta / rate;
    }
    braidNode(place, a, b, delta, rate);
    const Matrix hips = matrixGet();
    braidNode(node[JOINT_TORSO - 1].pos, a + JOINT_TORSO, b + JOINT_TORSO, delta, rate);
    if (extra) {
        matrixRotateYXZ(extra->torso.angle.x, extra->torso.angle.y, extra->torso.angle.z);
    }
    const Matrix torso = matrixGet();
    braidNode(node[JOINT_HEAD - 1].pos, a + JOINT_HEAD, b + JOINT_HEAD, delta, rate);
    if (extra) {
        matrixRotateYXZ(extra->head.angle.x, extra->head.angle.y, extra->head.angle.z);
    }
    const Matrix head = matrixGet();
    gMatrixPtr = oldMatrixPtr;

    // the points are kept in the world
    const vec3i origin = _vec3i(item->pos.x << BRAID_SHIFT, item->pos.y << BRAID_SHIFT, item->pos.z << BRAID_SHIFT);
    const vec3i root = origin + braidPoint(head, fixed[BRAID_NODE_ANCHOR].pos);

    Braid &h = gBraid;
    int32 steps = int32(gSaveGame.time - h.time);
    vec3i moved = root - h.root;
    int32 ambient;
    const int32 range = braidLight(item, _vec3i(root.x >> BRAID_SHIFT, root.y >> BRAID_SHIFT, root.z >> BRAID_SHIFT),
                                   ambient);
    if (h.item != item || h.level != gLevelID || steps < 0 || steps > 30 ||
        X_MAX(X_MAX(abs(moved.x), abs(moved.y)), abs(moved.z)) > (BRAID_JUMP << BRAID_SHIFT))
    {
        h.item = item;
        h.level = gLevelID;
        for (int32 i = 0; i <= BRAID_SEGMENTS; i++) {
            h.pos[i] = h.old[i] = _vec3i(root.x, root.y + length * i, root.z);
        }
        h.root = root;
        moved = _vec3i(0, 0, 0);
        h.ambient = ambient;
        steps = BRAID_STEPS;        // out of her back
    }
    steps = X_MIN(steps, BRAID_STEPS);
    h.time = gSaveGame.time;

    const bool water = ROOM_FLAG_WATER(item->room->info->flags);
    // the floor under her (a cutscene's actor walks out of its room: none)
    int32 floor = 0x7FFFFFFF;
    if (extra)
    {
        const int32 y = item->room->getSector(item->pos.x, item->pos.z)->getFloor(item->pos.x, item->pos.y, item->pos.z);
        floor = (y - 6) << BRAID_SHIFT;
    }
    // the shotgun on her back
    int32 back = fixed[BRAID_NODE_TORSO].pos.z;
    if (extra && extra->meshes[JOINT_TORSO] == level.models[ITEM_LARA_SHOTGUN].start + JOINT_TORSO) {
        back = X_MIN(back, fixed[BRAID_NODE_LENGTH].pos.z);
    }

    const vec3i from = h.root;
    // what its anchor goes a tick
    const vec3i carry = steps ? _vec3i(moved.x / steps, moved.y / steps, moved.z / steps) : _vec3i(0, 0, 0);
    for (int32 s = 1; s <= steps; s++)
    {
        // its anchor along the way it went meanwhile; her body as it is now, so nothing to come out of before the last
        h.old[0] = h.pos[0];
        h.pos[0] = _vec3i(from.x + moved.x * s / steps, from.y + moved.y * s / steps, from.z + moved.z * s / steps);
        for (int32 i = 1; i <= BRAID_SEGMENTS; i++)
        {
            vec3i &p = h.pos[i];
            vec3i v = p - h.old[i];
            h.old[i] = p;
            if (water)
            {
                v.x -= v.x >> 2;
                v.y -= v.y >> 2;
                v.z -= v.z >> 2;
            }
            else
            {
                // the air slows it, and its own stiffness its swing: what it moves other than she does
                v.x -= (v.x >> 4) + ((v.x - carry.x) >> 3);
                v.y -= (v.y >> 4) + ((v.y - carry.y) >> 3);
                v.z -= (v.z >> 4) + ((v.z - carry.z) >> 3);
            }
            p = p + v;
            p.y += water ? BRAID_GRAVITY_WATER : BRAID_GRAVITY;

            if (s == steps)
            {
                vec3i q = p - origin;
                braidOut(hips, fixed[BRAID_NODE_HIPS].pos, fixed[BRAID_NODE_HIPS + 1].pos, fixed[BRAID_NODE_HIPS].pos.z, q);
                braidOut(torso, fixed[BRAID_NODE_TORSO].pos, fixed[BRAID_NODE_TORSO + 1].pos, back, q);
                if (i > 1) {
                    braidOut(head, fixed[BRAID_NODE_HEAD].pos, fixed[BRAID_NODE_HEAD + 1].pos, fixed[BRAID_NODE_HEAD].pos.z, q);
                }
                p = q + origin;
            }
            p.y = X_MIN(p.y, X_MAX(floor, h.pos[0].y));

            vec3i d = p - h.pos[i - 1];
            if (!braidSize(d, length)) {
                d = _vec3i(0, length, 0);
            }
            p = h.pos[i - 1] + d;
        }
        h.ambient += (ambient - h.ambient) >> 2;
    }
    if (!steps)
    {
        // no tick since: it goes with her
        for (int32 i = 0; i <= BRAID_SEGMENTS; i++)
        {
            h.pos[i] = h.pos[i] + moved;
            h.old[i] = h.old[i] + moved;
        }
    }
    h.root = root;

    // a mesh along each link: y down it, x near her head's own, so its back stays the back
    int32 mesh = braid.start;
    if (extra && braid.count > BRAID_SEGMENTS && extra->meshes[JOINT_HEAD] == level.models[ITEM_LARA_SPEC].start + JOINT_HEAD) {
        mesh += BRAID_SEGMENTS;     // the special head's hair: gold
    }
    // before her as the camera sees it: sorted over what it lies on
    const int32 facing = (gViewRotation[6] * (head.e02 >> 2) + gViewRotation[7] * (head.e12 >> 2) +
                          gViewRotation[8] * (head.e22 >> 2));
    const uint32 flags = renderFlagsWith(item, facing > 0);
    const vec3i* at = h.pos;
#ifdef PAL_BLEND
    // she is drawn between two ticks, and it with her
    vec3i between[BRAID_SEGMENTS + 1];
    const int32 fifths = gTweenOn ? tweenFifths(item) : 5;
    if (fifths != 5)
    {
        for (int32 i = 0; i <= BRAID_SEGMENTS; i++)
        {
            const vec3i d = h.pos[i] - h.old[i];
            between[i] = _vec3i(h.old[i].x + d.x * fifths / 5, h.old[i].y + d.y * fifths / 5, h.old[i].z + d.z * fifths / 5);
        }
        at = between;
    }
#endif
    vec3i z = _vec3i(head.e02, head.e12, head.e22);
    matrixPush();
    for (int32 i = 0; i < BRAID_SEGMENTS; i++)
    {
        vec3i y = at[i + 1] - at[i];
        braidSize(y, 1 << 14);
        // z square to y, from the last one's: x = y by z, z = x by y
        vec3i x = _vec3i((y.y * z.z - y.z * z.y) >> 14, (y.z * z.x - y.x * z.z) >> 14, (y.x * z.y - y.y * z.x) >> 14);
        if (abs(x.x) + abs(x.y) + abs(x.z) < 2048 || !braidSize(x, 1 << 14)) {
            x = _vec3i(head.e00, head.e10, head.e20);     // the link lies along z
        }
        z = _vec3i((x.y * y.z - x.z * y.y) >> 14, (x.z * y.x - x.x * y.z) >> 14, (x.x * y.y - x.y * y.x) >> 14);

        // under the scene's view as the renderer takes it (object.h BodyPart)
        Matrix &m = matrixGet();
        m.e00 = gViewRotation[0]; m.e01 = gViewRotation[1]; m.e02 = gViewRotation[2]; m.e03 = 0;
        m.e10 = gViewRotation[3]; m.e11 = gViewRotation[4]; m.e12 = gViewRotation[5]; m.e13 = 0;
        m.e20 = gViewRotation[6]; m.e21 = gViewRotation[7]; m.e22 = gViewRotation[8]; m.e23 = 0;
        matrixTranslateAbs(at[i].x >> BRAID_SHIFT, at[i].y >> BRAID_SHIFT, at[i].z >> BRAID_SHIFT);
        const int16* r = gViewRotation;
        #define BRAID_ROW(e0, e1, e2)\
            m.e0 = (r[0] * x.x + r[1] * x.y + r[2] * x.z) >> 14;\
            m.e1 = (r[0] * y.x + r[1] * y.y + r[2] * y.z) >> 14;\
            m.e2 = (r[0] * z.x + r[1] * z.y + r[2] * z.z) >> 14;\
            r += 3
        BRAID_ROW(e00, e01, e02);
        BRAID_ROW(e10, e11, e12);
        BRAID_ROW(e20, e21, e22);
        #undef BRAID_ROW

        int32 shade = h.ambient;
        const int32 depth = m.e23 >> FIXED_SHIFT;
        if (depth > FOG_MIN) {
            shade = X_MIN(shade + depth - FOG_MIN, 8191);
        }
        renderMeshWith(mesh + i, shade, range, flags);
    }
    matrixPop();
}

#endif
