#ifndef _DIMMER_REMOTE_HOLD_H_
#define _DIMMER_REMOTE_HOLD_H_

#include <stdint.h>

/* Bound remotes like the wall switch (DIMMER_REMOTE_HOLD builds, the ZDMS16-2's normal build on
 * the 1 MB map and the HK builds (the TS110E): Level Control 0xff13 per dimmer, NV-kept,
 * zigbee/dimmer_cluster.c). Two opt-in settings, one bit each (both off by default: ZCL as
 * before):
 *  - the remote hold (bit 0): a Move or Move with On/Off from the network goes the way the dimmer
 *    picks, as Open Dimmer picks the way of its wall switch hold (open-dimmer src/dimmer.c
 *    dimmer_hold_begin(), without the ways it learns per level band), and a move down stops at
 *    the minimum with the light on. For a single-button switch, which only alternates up and
 *    down; a remote with separate up and down buttons needs the sender's way;
 *  - the remote double tap (bit 1): two Toggles within DIMMER_REMOTE_TAP_MS take the light to
 *    full, as the wall switch's double tap. A Toggle that would switch the light off waits that
 *    long for a second one; a Toggle that switches it on acts at once.
 * The rule of the hold's way is pure: tested on the host. */

/* The setting's bits. Any other bit is none: dropped from a write; a stored value with one is no
 * value of this build's, both off. */
#define DIMMER_REMOTE_HOLD_BIT           0x01
#define DIMMER_REMOTE_TAP_BIT            0x02
#define DIMMER_REMOTE_BITS               (DIMMER_REMOTE_HOLD_BIT | DIMMER_REMOTE_TAP_BIT)

/* The ZCL levels of a lit light (dimmer_cluster.c: spread over the MCU's min..max). */
#define DIMMER_REMOTE_HOLD_MIN           1
#define DIMMER_REMOTE_HOLD_MAX           254

/* At or near an end: within this many levels of the minimum or the maximum. Open Dimmer takes two
 * steps of its hold (6 of its 10..1000), which is about 2 levels here. */
#define DIMMER_REMOTE_HOLD_END_LEVELS    2

/* A hold that starts this soon after the end of the last one goes the other way (a correction;
 * Open Dimmer's HOLD_SEQ_MS). */
#define DIMMER_REMOTE_HOLD_SEQ_MS        2000u

/* A Move this soon after the start of a hold whose Stop has not come yet is a copy of that
 * hold's Move (a switch bound to the light and to a group of it): it keeps the hold's way. A
 * later one is the next hold after a lost Stop: the other way. Below this firmware's long press
 * time (800 ms by default), so a new press cannot come that soon. */
#define DIMMER_REMOTE_HOLD_SAME_MS       500u

/* The last hold's way (none: since the light came on there was none). */
#define DIMMER_REMOTE_HOLD_NONE          0
#define DIMMER_REMOTE_HOLD_UP            1
#define DIMMER_REMOTE_HOLD_DOWN          2

/* The way a hold goes, 1 up or 0 down: from off (a Move with On/Off: it comes on at the
 * minimum) and at or near the minimum up; at or near the maximum down; within
 * DIMMER_REMOTE_HOLD_SEQ_MS of the last hold's end (since_ms) the other way than that one
 * (last); else towards the far end (from the lower half up, from the upper half down, as Open
 * Dimmer's level bands at first). */
static inline uint8_t dimmer_remote_hold_up(uint8_t on, uint8_t level, uint8_t last,
                                            uint32_t since_ms) {
    if (!on || level <= DIMMER_REMOTE_HOLD_MIN + DIMMER_REMOTE_HOLD_END_LEVELS)
        return 1;

    if (level >= DIMMER_REMOTE_HOLD_MAX - DIMMER_REMOTE_HOLD_END_LEVELS)
        return 0;

    if (last != DIMMER_REMOTE_HOLD_NONE && since_ms <= DIMMER_REMOTE_HOLD_SEQ_MS)
        return last == DIMMER_REMOTE_HOLD_DOWN;

    return level < DIMMER_REMOTE_HOLD_MIN +
           (DIMMER_REMOTE_HOLD_MAX - DIMMER_REMOTE_HOLD_MIN + 1) / 2;
}

/* The remote double tap: the window after a Toggle, in which a second Toggle takes the light to
 * full. Open Dimmer's own tap gap is 400 ms (GESTURE_GAP_MS), plus the radio's and the switch's
 * timing. */
#define DIMMER_REMOTE_TAP_MS      500u

/* Full as the wall switch's double tap goes there for the lights bound to it: MoveToLevelWithOnOff
 * 254 in this many 1/10 s (dimmer_cluster.c DIMMER_BIND_FADE). */
#define DIMMER_REMOTE_TAP_FADE    4

/* The window (none: the next Toggle starts a sequence): a Toggle's off waits for its end; a Toggle
 * switched the light on. */
#define DIMMER_REMOTE_TAP_NONE    0
#define DIMMER_REMOTE_TAP_OFF     1
#define DIMMER_REMOTE_TAP_ON      2

#endif
