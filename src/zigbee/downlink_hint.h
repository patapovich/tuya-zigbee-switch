#ifndef _DOWNLINK_HINT_H_
#define _DOWNLINK_HINT_H_

#include <stdint.h>

/* The downlink hint: a router tells the coordinator that its route to one of the router's end
 * device children is dead.
 *
 * A coordinator keeps its mesh route to an end device as long as frames go over it, and a
 * Z-Stack coordinator repairs it only when a NWK Network Status with a link failure code names
 * the device: it drops its routing entry and starts a route discovery, whoever sent the status
 * (its NLME_ProcessNetworkStatus has no sender check). A router on that route that takes every
 * frame for the end device (MAC ACK) and then drops it without a word (no forward, no route
 * request, no status; seen at IKEA routers) leaves the coordinator with MAC success only, and
 * herdsman sends without an APS ACK request. Nothing for the child reaches its parent, and a
 * sleepy remote that misses the coordinator's APS ACKs gives the coordinator up, for good on
 * some (only a reboot of the remote brought it back). The parent is the only device that sees
 * both sides: the child's frames go up through it and nothing comes back.
 *
 * So on one of two signals, the parent sends one NWK Network Status, code 0x02 (link failure:
 * 0x00 and 0x01 mean the same to a receiver but R23 senders must not use them), destination
 * field = the child, unicast to 0x0000:
 *  - APS retry: the child sends an APS-ACK-requested data frame to 0x0000 again (the APS
 *    counter of one of its last two such frames, a new NWK sequence number, within
 *    DOWNLINK_HINT_RETRY_S of that frame's try before) and no frame for the child came down
 *    through this router since that try: the ACK was lost upstream. A remote retries at +2 s
 *    and +4 s, and a coordinator answers a hint with a route discovery in some 100 ms, so the
 *    ACK of the last retry finds the new route. Two frames sent back to back (a report and a
 *    check-in at a wake) are retried in turn: each is matched with its own try.
 *  - The child asks for the coordinator's address (ZDO NWK_addr_req for the trust centre's IEEE
 *    address): it has given the coordinator up already, and the coordinator's answer (sent
 *    with APS retries of its own) needs a working route.
 * A frame for the child that comes down ends the wait for a retry: a frame that reaches this
 * router and then expires in its own queue (the child did not poll) is not the route's fault.
 * Missed ZCL Default Responses would warn earlier, but they depend on the host sending them and
 * on which commands it answers: not counted.
 *
 * Only for a live child: the signal came from the child itself, sent to this router (MAC source
 * = NWK source, so not a frame relayed by another router for a child that moved there; MAC
 * unicast, as an end device sends even its broadcasts to its parent, so not one MAC-broadcast by
 * a device the table still has as a child) and the neighbour table says end device and child,
 * checked again just before the status goes (the child may have left).
 * Claiming a child that is no longer ours would draw the coordinator's route to this router.
 *
 * Bounds:
 *  - per child: the first hint at once; then a gap of at least DOWNLINK_HINT_GAP_S before the
 *    next one, doubling with each further hint up to DOWNLINK_HINT_GAP_MAX_S (a route the hint
 *    cannot repair costs one route discovery an hour). Only time takes the doubling back: one
 *    step for each whole DOWNLINK_HINT_GAP_MAX_S in which the child gave no signal (one held
 *    back by its gap or the budget counts too) and had no hint. Frames that come down for it
 *    change nothing, so a child that loses only some of its ACKs, or keeps asking for the
 *    coordinator's address while the answers come down, backs off as a dead route does: in any
 *    span of L s from one hint about a child to another there are at most 7 + L / 3600 of them
 *    (while it keeps its slot).
 *  - router-wide: at most DOWNLINK_HINT_BUDGET hints in a burst, one more every
 *    DOWNLINK_HINT_REFILL_S (more children than slots must not get round the per-child gaps).
 *  - never a broadcast; every hint is one unicast frame, and the coordinator's answer one route
 *    discovery for that child.
 * Times are seconds of a 32-bit clock (the stack's second counter), compared by unsigned
 * difference: no wrap in the life of a unit, and a gap counts from the last hint whatever came
 * in between (a 16-bit clock wrapped every 18.2 h and could hold a hint back for hours).
 *
 * Router builds (telink/hal/downlink_hint.c, which wraps the stack's NWK frame decryption; the
 * ZDMS16-2 in its normal build on the 1 MB map, not in its transition build, src/telink/Makefile
 * ROOM_512K: NO_DOWNLINK_HINT); the stub has it for every config (the dlhint command). RAM only:
 * a restart starts over. */

#define DOWNLINK_HINT_SLOTS            4    /* children watched at once */
#define DOWNLINK_HINT_RETRY_S          10   /* an APS retry comes within this of the try before */
#define DOWNLINK_HINT_GAP_S            60   /* per child, after the first hint */
#define DOWNLINK_HINT_GAP_MAX_S        3600
#define DOWNLINK_HINT_BUDGET           4    /* router-wide, in a burst */
#define DOWNLINK_HINT_REFILL_S         600  /* one more each */
#define DOWNLINK_HINT_SEND_TRIES       4    /* no buffer: tried again ... */
#define DOWNLINK_HINT_SEND_RETRY_MS    250  /* ... this far apart, inside a remote's 2 s retry */

#define DOWNLINK_HINT_STATUS           0x02 /* NWK status: link failure */

/* A NWK frame that reached this router's NWK layer, after its NWK security: for this router,
 * for a child, to relay, or a broadcast. */
typedef struct {
    const uint8_t *aps;      /* the NWK payload, plaintext: an APS frame for a data frame */
    uint16_t       mac_src;  /* the MAC source of a frame MAC-unicast to this router; 0xFFFF for
                              * any other (a MAC broadcast, a long address) */
    uint16_t       nwk_src;
    uint16_t       nwk_dst;
    uint8_t        nwk_seq;
    uint8_t        data;     /* a NWK data frame (0: a NWK command) */
    uint8_t        aps_len;
} downlink_hint_frame_t;

/* The platform calls it for each such frame. */
void downlink_hint_nwk_frame(const downlink_hint_frame_t *f);

/* The platform's part (telink/hal/downlink_hint.c; the stub's: stub/hal/zigbee.c). */
uint32_t downlink_hint_now_s(void);                 /* seconds since start-up */
uint8_t  downlink_hint_is_child(uint16_t addr);     /* an end device child of this router */
uint8_t  downlink_hint_is_tc(const uint8_t *ieee);  /* the trust centre's IEEE address, 8 bytes
                                                     * as on air */

/* The NWK status about child to 0x0000 handed to the stack (1), or no buffer for it (0). */
uint8_t  downlink_hint_send(uint16_t child);

#ifdef MCU_FLASHER_DUMP

/* Debug builds (MCU_DUMP=1), a bench aid: Basic 0xff62 (uint32, written; the Telink router
 * builds with the hint; the stub: dlhint bench). This router as a black hole for one address,
 * as the IKEA routers were: every NWK frame for it that reaches this router from another
 * device (secured, which is every frame of a secured network) is dropped after its MAC ACK,
 * nothing sent. As a relay on the coordinator's route to an end device it is that fault; as the
 * end device's parent the frames for the child vanish before the hint sees them, as an upstream
 * black hole looks from there.
 *  - bits 0..15: the address;
 *  - bits 16..23: frames to drop, 255: no count (until the time is up);
 *  - bits 24..29: for at most this many minutes;
 *  - bit 30: APS ACK frames only;
 *  - bit 31: instead, send one hint about the address now (to see what the coordinator does
 *    with a hint from a router that is not on its route; no child check, no bounds).
 * The attribute reads what is left (the count goes down) and 0 once it has ended; a write of 0,
 * no frame count or no minutes ends it. */
#define DOWNLINK_HINT_BENCH_FRAMES_ANY    0xFFu
#define DOWNLINK_HINT_BENCH_ACK_ONLY      (1ul << 30)
#define DOWNLINK_HINT_BENCH_SEND_NOW      (1ul << 31)

extern uint32_t g_downlink_hint_bench;

/* The attribute was written. */
void downlink_hint_bench_on_write(void);

/* 1: the platform drops this frame (frees its buffer, sends nothing). */
uint8_t downlink_hint_bench_drop(const downlink_hint_frame_t *f);

#endif

#endif
