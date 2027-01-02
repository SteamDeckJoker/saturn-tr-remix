#ifndef H_MUSEUM
#define H_MUSEUM

#include "enemy.h"

extern LevelID gNextLevel;      // game.h
void gameStartLevel(LevelID id);
void resetLara(int32 index, int32 roomIndex, const vec3i &pos, int32 angleY);

// The creature museum (Andreas' wish, after his Nintendo 64 version's): every creature of the game to be looked at
// from close by, doing no harm, each where it lives. A tour of the game's own levels as they are, so the disc holds
// nothing for it: a level loaded for the museum has its creatures, traps and pickups taken out and its triggers
// asleep, and in an open place of it one creature walks its round. Lara has no gun there and nothing can hurt her.
//
// Her step left and step right buttons go to the creature before and the next, which loads another level where
// that one lives elsewhere; her draw button has the creature show its next move. Nothing is saved there.
//
// High work RAM has no room for it, so its code and tables are a file of their own (DATA/MUSEUM.BIN, out of the same
// link as 0MAIN.BIN: saturn.ld .museum), which a level loaded for it brings along (saturn/os.cpp museumLoad). Nothing
// but museumLevel, museumUpdate and museumDraw may be called from outside, with such a level loaded; and its words have
// to be arrays, not literals, which would stay in the program.
#define MUSEUM_CODE     __attribute__((section(".museum.text"), noinline, optimize("Os")))
#define MUSEUM_TABLE    __attribute__((section(".museum.rodata")))
#define MUSEUM_DATA     __attribute__((section(".museum.data")))

struct MuseumPlace
{
    uint8 level;
    uint8 room;
    uint8 radius;       // free round its middle, in 64s
    uint8 side;         // where Lara starts, in quarter turns from the south, looking at the middle
    uint8 away;         // and how far from it, in 64s
    int16 x, y, z;      // in 256s
};

// Where the creatures show themselves: the middle of level ground without a step or a thing on it
static const MuseumPlace kMuseumPlaces[] MUSEUM_TABLE = {
    { LVL_TR1_1,   14, 44, 0, 41,  84,  26, 200 },  // the hall with the bridges
    { LVL_TR1_3A,  60, 54, 0, 51, 184,  14,  44 },  // the valley
    { LVL_TR1_3B,  27, 40, 1, 44, 278,  34, 188 },
    { LVL_TR1_5,   63, 44, 0, 42, 176,  -3, 184 },  // the arena
    { LVL_TR1_7A, 106, 36, 0, 33, 190,   0, 246 },
    { LVL_TR1_7A,   0, 30, 0, 38, 168,   9, 226 },  // in the basin
    { LVL_TR1_8A,  34, 48, 2, 32, 170,  15, 156 },
    { LVL_TR1_10A, 80, 44, 0, 40, 178, -38, 366 },
    { LVL_TR1_10B,  9, 40, 2, 37, 234,  40,  82 },
    { LVL_TR1_10C, 36, 36, 0, 33, 238, -61,  48 },
};
enum { PLACE_BASIN = 5 };

enum { MUSEUM_MOVES = 6, NO_MOVE = 0xFF };

struct MuseumPiece
{
    uint8 place;
    uint8 type;
    uint8 height;       // above the place's floor, in 64s
    uint8 walk;         // the animation of its round, from its model's first; then its other moves, in turn
    uint8 moves[MUSEUM_MOVES];
};

#define NO  NO_MOVE
static const MuseumPiece kMuseum[] MUSEUM_TABLE = {
    { 0, ITEM_WOLF,             0,  3, {  7, 16,  9, 23,  0, 20 } },
    { 0, ITEM_BEAR,             0, 17, {  2,  6, 14,  8, 15, 19 } },
    { 0, ITEM_BAT,             14,  1, {  2,  3,  0,  4, NO, NO } },
    { 1, ITEM_REX,              0,  2, {  1,  5,  6, 11, 10, NO } },
    { 1, ITEM_RAPTOR,           0,  5, {  1,  4, 11, 13,  9, NO } },
    { 2, ITEM_MUMMY,            0,  0, {  1, NO, NO, NO, NO, NO } },
    { 2, ITEM_LARSON,           0,  2, {  3,  6,  1,  8, 15, NO } },
    { 3, ITEM_LION_MALE,        0,  2, {  4, 12,  9, 11,  7, NO } },
    { 3, ITEM_LION_FEMALE,      0,  2, {  4, 12,  9, 11,  7, NO } },
    { 3, ITEM_GORILLA,          0,  6, {  0,  1,  2,  9,  5,  7 } },
    { 3, ITEM_PIERRE,           0,  7, {  2,  4,  9, 10, 12, NO } },
    { 3, ITEM_CROCODILE_LAND,   0,  5, {  2, 10,  0, 11, NO, NO } },
    { 5, ITEM_CROCODILE_WATER,  0,  0, {  2,  4, NO, NO, NO, NO } },
    { 4, ITEM_RAT_LAND,         0,  2, {  4,  6,  0,  8, NO, NO } },
    { 5, ITEM_RAT_WATER,        0,  0, {  1,  2, NO, NO, NO, NO } },
    { 6, ITEM_PUMA,             0, 10, {  7,  6,  1,  3,  4, NO } },
    { 6, ITEM_MUTANT_3,         0, 11, {  0,  1,  8,  5, 26, NO } },
    { 7, ITEM_SKATER,           0, 12, {  3,  7, 10, 13, NO, NO } },
    { 7, ITEM_COWBOY,           0,  8, {  0,  5,  4,  7, NO, NO } },
    { 7, ITEM_MR_T,             0,  9, {  8,  5, 10, 14, NO, NO } },
    { 8, ITEM_MUTANT_1,         0, 11, { 23,  4,  8,  5, 14, 26 } },
    { 8, ITEM_MUTANT_2,         0, 11, {  4,  8, 16, 20,  5, 26 } },
    { 8, ITEM_CENTAUR,          0,  5, {  0,  7,  1,  2,  8, NO } },
    { 8, ITEM_DOPPELGANGER,     0,  1, {  0, 11, NO, NO, NO, NO } },
    { 9, ITEM_ADAM,             0,  2, {  8, 17, 10, 11,  5, 13 } },
    { 9, ITEM_NATLA,            0, 12, {  0,  1,  2,  5,  8, 13 } },
};
#undef NO

enum { MUSEUM_COUNT = sizeof(kMuseum) / sizeof(kMuseum[0]) };

static const char kMuseumNames[][20] MUSEUM_TABLE = {
    "Wolf", "Bear", "Bat", "T-Rex", "Raptor", "Mummy", "Larson", "Lion", "Lioness", "Gorilla", "Pierre",
    "Crocodile", "Crocodile in water", "Rat", "Rat in water", "Panther", "Mummy Mutant", "Skateboard Kid",
    "Cowboy", "Kold", "Winged Mutant", "Mutant", "Centaur", "Doppelganger", "Torso Boss", "Natla"
};
static_assert(sizeof(kMuseumNames) / sizeof(kMuseumNames[0]) == MUSEUM_COUNT, "a name for each piece");

// As the file has them, so at their start with every level
MUSEUM_DATA static Enemy* gMuseumItem = NULL;
MUSEUM_DATA static uint8 gMuseumMove = 0;       // which of its moves comes next
MUSEUM_DATA static bool gMuseumShows = false;       // one is under way
MUSEUM_DATA static int16 gMuseumHeld = 0;       // ticks it has been in an animation that ends in itself
MUSEUM_DATA static int16 gMuseumHint = 30 * 8;       // ticks the buttons are shown yet
MUSEUM_DATA static uint32 gMuseumKeysWere = ~0u;

// To a piece, whose level this is: loaded anew, whether it is the one here or not. Called without the museum's file
// too, from the title (the first piece).
void museumStart(int32 index, LevelID id)
{
    gameStartLevel(id);
    gMuseum = int8(index);
}

// A level loaded for it is played (chosen at the title, its file isn't there yet)
static inline bool museumOpen()
{
    return gMuseum >= 0 && gLevelID != LVL_TR1_TITLE;
}

MUSEUM_CODE static void museumGo(int32 index)
{
    museumStart(index, LevelID(kMuseumPlaces[kMuseum[index].place].level));
}

MUSEUM_CODE static vec3i museumMiddle()
{
    const MuseumPlace &p = kMuseumPlaces[kMuseum[gMuseum].place];
    return _vec3i(p.x << 8, p.y << 8, p.z << 8);
}

MUSEUM_CODE static int32 museumAnim(int32 index)
{
    // (Lara's double has Lara's)
    return (gMuseumItem->type == ITEM_DOPPELGANGER ? 0 : level.models[gMuseumItem->type].animIndex) + index;
}

MUSEUM_CODE static void museumSet(int32 index)
{
    gMuseumItem->animSet(museumAnim(index), true);
    gMuseumItem->nextState = 0;
    gMuseumHeld = 0;
}

// From the middle to each side
static const int8 kSideX[4] MUSEUM_TABLE = { 0, -1, 0, 1 }, kSideZ[4] MUSEUM_TABLE = { -1, 0, 1, 0 };

MUSEUM_CODE static void museumPut()
{
    const MuseumPiece &m = kMuseum[gMuseum];
    const MuseumPlace &p = kMuseumPlaces[m.place];

    if (gMuseumItem)
    {
        if (gMuseumItem->type != ITEM_MUMMY && gMuseumItem->extraE) {
            gMuseumItem->disable();
        }
        gMuseumItem->remove();
        gMuseumItem = NULL;
    }

    vec3i pos = museumMiddle();
    pos.x -= kSideZ[p.side] * (p.radius << 5);      // on its round, to Lara's right
    pos.z += kSideX[p.side] * (p.radius << 5);
    pos.y -= m.height << 6;
    const int16 angle = int16(p.side * ANGLE_90 + ANGLE_180);
    Enemy* item = (Enemy*)ItemObj::add(ItemType(m.type), rooms + p.room, pos, angle);
    if (!item)
        return;
    item->angle.y = angle;
    gMuseumItem = item;
    item->intensity = 0;        // by the room's light, as the levels' own
    if (m.type != ITEM_MUMMY) {
        item->enable(true);     // (not activate(), which has it think and bite)
    }
    item->flags &= ~ITEM_FLAG_STATUS;
    item->flags |= ITEM_FLAG_STATUS_ACTIVE;
    gMuseumMove = 0;
    gMuseumShows = false;
    museumSet(m.walk);
}

// What a level has that is not for the museum: its creatures, what hurts, what can be taken, and the crystals
MUSEUM_CODE static bool museumLeavesOut(int32 type)
{
    return (type >= ITEM_DOPPELGANGER && type <= ITEM_ADAM) ||
           (type >= ITEM_TRAP_SWING_BLADE && type <= ITEM_LIGHTNING && type != ITEM_DRAWBRIDGE) ||
           type == ITEM_TRAP_CEILING || (type >= ITEM_CRYSTAL && type <= ITEM_MEDIKIT_BIG) ||
           (type >= ITEM_PUZZLE_1 && type <= ITEM_PUZZLE_4) || type == ITEM_LEADBAR || type == ITEM_MIDAS_HAND ||
           (type >= ITEM_KEY_ITEM_1 && type <= ITEM_KEY_ITEM_4) ||
           (type >= ITEM_SCION_PICKUP_QUALOPEC && type <= ITEM_SCION_HOLDER) ||
           type == ITEM_MUTANT_EGG_SMALL || type == ITEM_MUTANT_EGG_BIG || type == ITEM_LAVA_EMITTER ||
           type == ITEM_TRAP_LAVA || type == ITEM_EARTHQUAKE;
}

// A level has loaded for the museum
MUSEUM_CODE void museumLevel()
{
    for (int32 i = 0; i < level.itemsCount; i++)
    {
        if (museumLeavesOut(items[i].type)) {
            items[i].remove();
        }
    }
    for (int32 i = 0; i < gEnemySlots; i++) {
        enemiesExtra[i].enemy = NULL;
    }

    const MuseumPiece &m = kMuseum[gMuseum];
    const MuseumPlace &p = kMuseumPlaces[m.place];
    vec3i pos = museumMiddle();
    const int32 off = p.away << 6;
    pos.x += kSideX[p.side] * off;
    pos.z += kSideZ[p.side] * off;
    if (m.place == PLACE_BASIN) {
        pos.y -= 512;
    } else {
        pos.y = rooms[p.room].getSector(pos.x, pos.z)->getFloor(pos.x, pos.y, pos.z);
    }
    resetLara(0, p.room, pos, int16(p.side * ANGLE_90));
    museumPut();
}

// Its tick: an animation, its round, and back from a move to it
MUSEUM_CODE static void museumWalk()
{
    Enemy* item = gMuseumItem;
    const MuseumPiece &m = kMuseum[gMuseum];

    if (item->type == ITEM_MUMMY && !gMuseumShows)
    {
        item->hitMask = 0;
        item->update();     // it stands, and looks at Lara
        return;
    }

    item->hitMask = 0;
    const int32 before = item->animIndex;
    item->animProcess();
    item->flags &= ~(ITEM_FLAG_STATUS | ITEM_FLAG_GRAVITY);     // a death doesn't end it
    item->flags |= ITEM_FLAG_STATUS_ACTIVE;
    item->vSpeed = 0;

    if (gMuseumShows)
    {
        // a move ends with the first animation that only follows itself, shown once through and a while longer
        const Anim* anim = level.anims + item->animIndex;
        if (item->animIndex != before) {
            gMuseumHeld = 0;
        }
        if (item->animIndex == museumAnim(m.walk)) {
            gMuseumShows = false;
        } else if (anim->nextAnimIndex == item->animIndex && ++gMuseumHeld > anim->frameEnd - anim->frameBegin + 45) {
            gMuseumShows = false;
            museumSet(m.walk);
        }
    }

    // round the middle, at half the free ground's radius
    const vec3i mid = museumMiddle();
    const int32 free = kMuseumPlaces[m.place].radius << 6;
    const int32 round = free >> 1;
    int32 dx = item->pos.x - mid.x, dz = item->pos.z - mid.z;
    int32 dist = phd_sqrt(dx * dx + dz * dz);
    if (item->hSpeed && dist)
    {
        const int32 in = X_CLAMP((dist - round) * ANGLE_90 / round, -ANGLE(75), ANGLE(75));
        const int16 turn = int16(phd_atan(dz, dx) + ANGLE_90 + in - item->angle.y);
        const int32 most = ANGLE(1) + abs(item->hSpeed) * 16384 / round;
        item->angle.y += X_CLAMP(turn, -most, most);
    }
    const int32 edge = free - 256;
    if (dist > edge)
    {
        item->pos.x = mid.x + dx * edge / dist;
        item->pos.z = mid.z + dz * edge / dist;
    }

    // the torso's turns, as its own control makes them
    if (item->type == ITEM_ADAM)
    {
        const int32 frame = item->frameIndex - level.anims[item->animIndex].frameBegin;
        if (item->animIndex == museumAnim(Adam::ANIM_TURN_L) && frame >= 14 && frame <= 22) {
            item->angle.y -= ANGLE(9);
        }
        if (item->animIndex == museumAnim(Adam::ANIM_TURN_R) && frame >= 17 && frame <= 22) {
            item->angle.y += ANGLE(14);
        }
    }

    // on the floor there is; flying or in the water, over the middle
    int32 up = m.height << 6, y = mid.y;
    if ((item->type == ITEM_MUTANT_1 && item->state == 13) || (item->type == ITEM_NATLA && item->state == 2)) {
        up = 512;
    } else if (!up && m.place != PLACE_BASIN) {
        y = item->room->getSector(item->pos.x, item->pos.z)->getFloor(item->pos.x, item->pos.y, item->pos.z);
    }
    item->pos.y += X_CLAMP(y - up - item->pos.y, -24, 24);
    item->updateRoom();
}

// The tick of a level played for the museum, after Lara's
MUSEUM_CODE void museumUpdate()
{
    Lara* lara = players[0];
    if (gNextLevel != LVL_MAX)
        return;
    if (lara->health <= 0 || visualWanted() != gPs1Colours || gLara2Wanted != gLara2)
    {
        museumGo(gMuseum);      // fallen to her death; or other graphics chosen: shown at once
        return;
    }
    lara->health = LARA_MAX_HEALTH;
    lara->oxygen = LARA_MAX_OXYGEN;

    if (gMuseumHint) {
        gMuseumHint--;
    }

    const uint32 hit = gMuseumKeys & ~gMuseumKeysWere;
    gMuseumKeysWere = gMuseumKeys;

    if (hit & (IN_STEP_LEFT | IN_STEP_RIGHT))
    {
        const int32 to = (gMuseum + (hit & IN_STEP_RIGHT ? 1 : MUSEUM_COUNT - 1)) % MUSEUM_COUNT;
        if (kMuseum[to].place != kMuseum[gMuseum].place)
        {
            museumGo(to);
            return;
        }
        gMuseum = int8(to);
        museumPut();
    }

    if (!gMuseumItem)
        return;

    if (hit & IN_WEAPON)
    {
        const uint8* moves = kMuseum[gMuseum].moves;
        if (gMuseumMove == MUSEUM_MOVES || moves[gMuseumMove] == NO_MOVE) {
            gMuseumMove = 0;
        }
        museumSet(moves[gMuseumMove++]);
        gMuseumShows = true;
    }
    museumWalk();
}

// The piece's name, and the buttons for a while
MUSEUM_CODE void museumDraw()
{
    char text[40];
    strcpy(text, kMuseumNames[gMuseum]);
    char* p = text + strlen(text);
    *p++ = ' ';
    *p++ = ' ';
    const int32 n[2] = { gMuseum + 1, MUSEUM_COUNT };
    for (int32 i = 0; i < 2; i++)
    {
        if (n[i] >= 10) {
            *p++ = char('0' + n[i] / 10);
        }
        *p++ = char('0' + n[i] % 10);
        *p++ = i ? 0 : '/';
    }
    drawText(0, LAYOUT_HEIGHT - 16, text, TEXT_ALIGN_CENTER);
    if (gMuseumHint)
    {
        static const char kHints[3][28] MUSEUM_TABLE = {
            "X / Z: Creature   C: Move", "L / R: Creature   Z: Move", "L / R: Creature   X: Move"
        };
        drawText(0, 26, kHints[gControlMethod], TEXT_ALIGN_CENTER);
    }
}

#endif
