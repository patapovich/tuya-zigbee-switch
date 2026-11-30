/* The downlink hint's Telink side (zigbee/downlink_hint.h): router builds but the ZDMS16-2's
 * transition build (src/telink/Makefile links them with --wrap=ss_nwkDecryptFrame;
 * NO_DOWNLINK_HINT there, ROOM_512K).
 *
 * The stack's NWK frame decryption, wrapped: every secured NWK frame that reaches this router
 * passes it, from the child going up and for the child coming down, unicasts, broadcasts and
 * frames to relay alike (libzb_router.a: tl_zbMacMcpsDataIndicationHandler of nwk_data.o is its
 * only caller, a call between objects, so ld --wrap reaches it). The NWK header is parsed then
 * and the payload is plaintext after it; the relay decision comes later. */
#pragma pack(push, 1)
#include "tl_common.h"
#include "zb_api.h"
#pragma pack(pop)

#include "telink_size_t_hack.h"

#include <stddef.h>

#include "zigbee/downlink_hint.h"

#if !defined(DOWNLINK_HINT) || defined(NO_DOWNLINK_HINT) || !defined(ROUTER)
#error "the downlink hint is for router builds without NO_DOWNLINK_HINT (src/telink/Makefile)"
#endif

/* In no header of SDK 3.7.2.0 (libzb_router.a):
 * - second_clock.o: seconds since start-up, counted by the stack's 1 s timer (it stops at
 *   0xFFFFFFFF rather than wrap);
 * - nwk_route_disc.o: the stack's own sender of a NWK Network Status (nwkRouteDiscPeriodic sends
 *   0x0a with it). It fills the NWK header (destination dstAddr, source this router, radius 2 x
 *   the maximum depth, a new sequence number, no route discovery, secured as the stack's other
 *   NWK commands) and the command (0x03, statusCode, statusAddr), then
 *   tl_zbNwkSendNwkStatusCmd(buf, hdr, cmd, 0xC9): a 4-byte payload, which is all Z-Stack takes,
 *   routed by nwk_fwdPacket. The buffer is the stack's from there on: freed at the MAC confirm
 *   of handle 0xC9, as for its own status frames. */
extern u32 g_secondCnt;
void nwkRouteDiscStatusCodeSend(void *buf, u16 dstAddr, u16 statusAddr, u8 statusCode);

/* The fields read here, where the library has them (tl_zbMacMcpsDataIndicationHandler reads the
 * MAC source at +12, its mode at +20; the MAC destination follows at +21, its mode at +29, then
 * msduLength at +30). */
typedef char   mac_src_at_12[(offsetof(zb_mscp_data_ind_t, srcAddr) == 12) ? 1 : -1];
typedef char   mac_src_mode_at_20[(offsetof(zb_mscp_data_ind_t, srcAddr.addrMode) == 20) ? 1 : -1];
typedef char   mac_dst_at_21[(offsetof(zb_mscp_data_ind_t, dstAddr) == 21) ? 1 : -1];
typedef char   mac_dst_mode_at_29[(offsetof(zb_mscp_data_ind_t, dstAddr.addrMode) == 29) ? 1 : -1];
typedef char   nwk_seq_at_7[(offsetof(nwk_hdr_t, seqNum) == 7) ? 1 : -1];

uint32_t downlink_hint_now_s(void) {
    return g_secondCnt;
}

/* As the stack itself tells its end device children (nwk_fwdPacket: device type and
 * relationship of the neighbour entry); an entry not in use is not found. */
uint8_t downlink_hint_is_child(uint16_t addr) {
    tl_zb_normal_neighbor_entry_t *e = nwk_neTblGetByShortAddr(addr);

    return e && e->deviceType == NWK_DEVICE_TYPE_ED && e->relationship == NEIGHBOR_IS_CHILD;
}

uint8_t downlink_hint_is_tc(const uint8_t *ieee) {
    return !memcmp(ieee, ss_ib.trust_center_address, sizeof(addrExt_t));
}

uint8_t downlink_hint_send(uint16_t child) {
    void *buf = zb_buf_allocate();

    if (!buf) {
        return 0;
    }
    nwkRouteDiscStatusCodeSend(buf, 0x0000, child, DOWNLINK_HINT_STATUS);
    return 1;
}

/* hdrLen: the NWK header with its 14-byte auxiliary security header; msduLen: the whole NWK
 * frame with the 4-byte MIC. 0: decrypted in place; anything else: the real one has freed the
 * buffer (or passed it on), and the caller only returns. */
u8 __real_ss_nwkDecryptFrame(void *buf, u8 hdrLen, u8 msduLen, u8 *msdu, nwk_hdr_t *hdr, u8 lqi);

u8 __wrap_ss_nwkDecryptFrame(void *buf, u8 hdrLen, u8 msduLen, u8 *msdu, nwk_hdr_t *hdr, u8 lqi) {
    const zb_mscp_data_ind_t *ind = (const zb_mscp_data_ind_t *)buf;
    downlink_hint_frame_t     f;
    u8 r;

    /* read first: the buffer is gone when the real one fails. The MAC source only of a frame sent
     * to this router: an end device sends every frame of its own MAC unicast to its parent, its
     * broadcasts too (on air: a remote's NWK_addr_req), so a frame that came otherwise is not a
     * child's signal (one MAC-broadcast by a device the neighbour table still has as a child) */
    f.mac_src = ind->srcAddr.addrMode == ADDR_MODE_SHORT &&
                ind->dstAddr.addrMode == ADDR_MODE_SHORT &&
                ind->dstAddr.addr.shortAddr == NIB_NETWORK_ADDRESS() ? ind->srcAddr.addr.shortAddr :
                0xFFFF;
    r = __real_ss_nwkDecryptFrame(buf, hdrLen, msduLen, msdu, hdr, lqi);
    if (r) {
        return r;
    }
    f.aps     = msdu + hdrLen;
    f.aps_len = msduLen >= hdrLen + 4 ? (u8)(msduLen - hdrLen - 4) : 0;
    f.nwk_src = hdr->srcAddr;
    f.nwk_dst = hdr->dstAddr;
    f.nwk_seq = hdr->seqNum;
    f.data    = hdr->frameControl.frameType == FRAME_TYPE_DATA;
#ifdef MCU_FLASHER_DUMP
    /* the bench's black hole: as a failed decryption, the frame ends here */
    if (downlink_hint_bench_drop(&f)) {
        zb_buf_free(buf);
        return 1;
    }
#endif
    downlink_hint_nwk_frame(&f);
    return 0;
}
