// Light that is added to the picture: VDP1 draws the rays (shafts.cpp) at half size into the part of its frame buffer
// right of the picture, over them, as clear shapes, what stands in front; that part goes to VDP2's bitmap, which shows it
// twice as big over the frames and adds it to them. Burning Rangers and HellSlave have their lights so.
#ifndef RAYS_H
#define RAYS_H

#include <stdint.h>

// A level begins: with the rays added if it can (not on hue rows, whose shades are VDP2's other way to mix; only with
// room in high work RAM), else they are mesh polygons in the frame.
void raysLevel(bool can);
extern bool gRaysAdded;

// A ray's quad for this frame: its corners' least and most, and its bucket
void raysQuad(int32_t x0, int32_t y0, int32_t x1, int32_t y1, int32_t bucket);

namespace render {
void raysMake();                // the frame's list is whole, VDP1 may still be drawing the last one
uint32_t frameBucket(int32_t bucket);   // the list's first command from that bucket on, its link; 0 if not known
}
void raysUpload(int32_t rooms, int32_t meshes, int32_t end);     // with the list
void raysDrawn();               // the sprite end's interrupt: the picture's rays to VDP2, before the buffers change
void raysShow();                // in the blank the frame is shown from
void raysHide();                // the bitmap is for something else

#endif
