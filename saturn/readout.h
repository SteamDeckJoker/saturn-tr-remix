// The Graphics item's Show FPS: top right the frames a second and the longest of what a frame takes the two CPUs and
// VDP1 (60 a second needs 16.7 ms of each), Lara's place and room bottom right. VDP2 draws them (NBG0's
// bitmap, over the frame), so VDP1 has nothing more to do, and the master writes them while it waits for the next
// frame's time, a character at a time and only those that changed: the frame's own work is a few compares.
#ifndef READOUT_H
#define READOUT_H

#include <stdint.h>

// Each frame, at its top: what is to be shown. took: the slave's update, FRT ticks.
void readoutFrame(uint32_t took);
// ... and at its end: the master's, its waits in it.
void readoutTook(uint32_t master);
// The master has nothing to do: a small piece of what there is to write.
void readoutIdle();

#endif
