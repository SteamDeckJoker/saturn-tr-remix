// The shadows drawn by VDP1's shadow function (see shadows.cpp).
#ifndef SHADOWS_H
#define SHADOWS_H

#include <stdint.h>

#include "types.h"

extern bool gShadowsDarken;     // the level's colours let it: no hue rows
#define SHADOW_SLOTS    128     // of VDP1's commands, the last ones: two lists'
int32_t shadowsFreeSlots();     // the slots of VDP1's commands that the shadows leave

namespace render {
// The shadows' commands in the frame's list, as the draws are made (frame.cpp)
struct ShadowFaces { uint16_t draw, slot, count; };
#define MAX_SHADOW_FACES 8
void shadowsNote(uint32_t draw, const Command* first, const Command* end);

void shadowsMake();             // the frame's list is whole; after raysMake, which goes through it
}

#endif
