// The shadows drawn by VDP1's shadow function (see shadows.cpp).
#ifndef SHADOWS_H
#define SHADOWS_H

#include <stdint.h>

extern bool gShadowsDarken;     // the level's colours let it: no hue rows
int32_t shadowsFreeSlots();     // the slots of VDP1's commands that the shadows leave

namespace render {
// The shadows' commands in the frame's list, as the draws are made (frame.cpp)
struct ShadowFaces { uint16_t draw, slot, count; };
#define MAX_SHADOW_FACES 8
extern ShadowFaces gShadowFaces[MAX_SHADOW_FACES];
extern int32_t gShadowFaceCount;

void shadowsMake();             // the frame's list is whole; after raysMake, which goes through it
}

#endif
