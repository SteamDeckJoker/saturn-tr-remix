// Even motion on a PAL Saturn (PAL_BLEND). The game takes 30 ticks a second there and shows 25 frames, so every fifth
// frame is two ticks from the last. Each is drawn between the last two ticks instead, all of them 1.2 ticks apart: the
// camera, the items' places and turns, their animations and Lara's joints. Nothing the game's logic reads changes.
// At 60 Hz the same makes 60 fps of the 30 ticks where a frame is done in a field (main.cpp): a tick's first frame is
// drawn halfway from the tick before to it, the second, with no tick of its own, at it.
#ifndef TWEEN_H
#define TWEEN_H

#ifdef PAL_BLEND
namespace render { struct ItemRecord; struct PoseItem; }

// A level's notes, in the low work RAM.
void tweenLevel();
// Whether it has them: frames can be drawn between its ticks.
bool tweenReady();
// The updates' frame is drawn at part / parts (fifths or halves) of the way from the tick before the last to the last.
void tweenSet(int32 part, int32 parts);
// A frame with no tick of its own, drawn at the last: the camera and the view its own again.
void tweenSame();
// The updates begin: the camera gets its own place back.
void tweenBegin();
// Before the last tick of a frame: the camera, Lara and the active items noted.
void tweenNote();
// The updates done: the camera put between its places, and the view with it.
void tweenView();
// An item's place and turn as it is recorded to draw, then its animation's frames as it is to be posed.
void tweenItem(render::ItemRecord &record);
void tweenPose(render::PoseItem &pose);
// A point that goes with an item, was at the tick before the last, now at the last: where it is drawn.
vec3i tweenPoint(const ItemObj* item, const vec3i &was, const vec3i &now);
// Whether frames are drawn between ticks now.
extern bool gTweenOn;
#endif

#endif
