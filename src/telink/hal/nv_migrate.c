/* The 1 MB flash map's transition build (NVMIG_FROM_512K): this firmware's NV moved from the
 * 512 KB map (modules 0..5 at 0x34000, 6 and 7 at 0x7A000, the factory-reset byte at 0x79000)
 * into the 1 MB map (0x80000..0x96000, 0xFC000) at its first start-up, so the unit keeps its
 * network, keys, bindings, scenes, reporting and settings across the move (nv_map.c, the log:
 * zigbee/nv_map_log.h).
 *
 * The 512 KB map is only read until the commit (DONE): every attempt starts with an ATTEMPT
 * record, empties the new area, copies, sets the factory-reset byte and checks the copy; a cut
 * anywhere before DONE means a whole new attempt from the same old map. After DONE its areas
 * are erased (CLEAN; again at the next start-up if that was cut short). After 8 attempts without
 * a DONE only the settings and the frame counter are taken (the unit joins again), after 10
 * only the counter: a deterministic failure ends, not a boot loop.
 *
 * Accepted: DONE is written twice and CLEAN implies it, so the log's loss after the clean-up is
 * caught (RECOVERED). Without CLEAN the old map is still there: a debug build keeps it (REARM), a
 * release unit whose clean-up cannot finish (an erase fault; where it runs not known, which a
 * started unit always knows) keeps it too. There a loss of both DONE words (a double fault) runs
 * the migration again from that old map, over what the unit wrote since (its settings, and the
 * counter back to the old load + 1024). */
#pragma pack(push, 1)
#include "tl_common.h"
#pragma pack(pop)

#include "hal/nv_map.h"

#ifndef NV_MAP_1M
#error "NVMIG_FROM_512K is the 1 MB map's transition build: FLASH_MAP=1M TRANSITION=1"
#endif

/* SDK proj/drivers/drv_nv.c, global but not in drv_nv.h: the writer of its sector change,
 * flash to flash (isFlashCopy): the source's check verified over the bytes copied, the copy
 * read back, its index entry's state written last. */
nv_sts_t nv_write_item(u8 single, u16 id, u8 itemId, u8 opSect, u16 opItemIdx, u16 len, u8 *buf,
                       bool isFlashCopy);

#define NVMIG_GIVE_UP_APP      8u    /* attempts: the settings and the counter only */
#define NVMIG_GIVE_UP_EMPTY    10u   /* attempts: nothing */

/* every module but the OTA one (module 5: empty after a completed download, and a download of
 * a 512 KB-map image resumed would be a way back) */
#define NVMIG_ALL              ((1u << NV_MAX_MODULS) - 1u - (1u << NV_MODULE_OTA))
#define NVMIG_APP              ((1u << NV_MODULE_APP) | (1u << NV_MODULE_NWK_FRAME_COUNT))

typedef struct {
    uint32_t live[NV_MAX_MODULS];   /* the old live sector, 0 none */
    uint32_t fc;                    /* the old counter as its firmware would load it */
    uint8_t  fc_ok;
    uint8_t  rst;                   /* the old factory-reset byte */
    uint16_t copied[NV_MAX_MODULS];
} nvmig_scan_t;

/* The 512 KB map holds this firmware's NV: its network information or its settings (module 4,
 * the counter, alone can be bytes that only look like it). */
static uint8_t nvmig_old_live(void) {
    return nvmap_has_entry(1, NV_MODULE_ZB_INFO) || nvmap_has_entry(1, NV_MODULE_APP);
}

/* The counter's module: u32 words after the header, appended up to the first blank one. */
static uint8_t nvmig_fc_read(uint32_t sect, uint32_t *v) {
    uint32_t last = 0;
    uint32_t prev = 0;
    uint32_t n    = 0;

    for (uint32_t a = sect + sizeof(nv_sect_info_t); a < sect + FLASH_SECTOR_SIZE; a += 4u) {
        uint32_t x;

        flash_read(a, 4, (u8 *)&x);
        if (x == 0xFFFFFFFFu) {
            break;
        }
        prev = last;
        last = x;
        n++;
    }
    *v = nvmap_fc_value(n, prev, last);
    return n != 0 && *v < NVMAP_FC_MAX;
}

static void nvmig_scan(nvmig_scan_t *sc) {
    memset(sc, 0, sizeof(*sc));
    for (uint8_t m = 0; m < NV_MAX_MODULS; m++) {
        sc->live[m] = nvmap_live(1, m);
    }
    if (sc->live[NV_MODULE_NWK_FRAME_COUNT]) {
        sc->fc_ok = nvmig_fc_read(sc->live[NV_MODULE_NWK_FRAME_COUNT], &sc->fc);
    }
    flash_read(NVMAP_OLD_RST_FLAG, 1, &sc->rst);
}

/* One module into sector 0 of the new map, compacted, in the old index order: key pairs and
 * the address map are read by index and the first match wins, and the W4c take's trust centre
 * pair is a single among the stack's multi entries. Every intact multi entry, and of each single
 * id only its newest intact copy (picked first, newest to oldest: a bad newest copy gives way to
 * an older one, as for the old reader after it dropped the bad one). The module's header last. */
static uint8_t nvmig_copy_module(uint8_t m, uint32_t sect, nvmig_scan_t *sc) {
    uint16_t n = (uint16_t)((nvmap_info_bytes(1, m) - sizeof(nv_sect_info_t)) /
                            sizeof(nv_info_idx_t));
    uint16_t      w = 0;
    uint8_t       seen[32];   /* single ids taken */
    uint8_t       keep[16];   /* old slots taken (127 at most) */
    nv_info_idx_t e;

    memset(seen, 0, sizeof(seen));
    memset(keep, 0, sizeof(keep));
    for (uint16_t i = n; i-- > 0;) {
        flash_read(sect + sizeof(nv_sect_info_t) + i * sizeof(e), sizeof(e), (u8 *)&e);
        if (e.usedState != ITEM_FIELD_VALID_SINGLE ||
            (seen[e.itemId >> 3] & (1u << (e.itemId & 7u)))) {
            continue;
        }
        if (nvmap_entry_ok(&e, sect, 1, m) && nvmap_payload_ok(&e)) {
            seen[e.itemId >> 3] |= (uint8_t)(1u << (e.itemId & 7u));
            keep[i >> 3]        |= (uint8_t)(1u << (i & 7u));
        } else {
            g_nvmap_diag.bad++;   /* an older copy may follow */
        }
    }
    for (uint16_t i = 0; i < n; i++) {
        flash_read(sect + sizeof(nv_sect_info_t) + i * sizeof(e), sizeof(e), (u8 *)&e);
        uint8_t single = e.usedState == ITEM_FIELD_VALID_SINGLE;

        if (single ? !(keep[i >> 3] & (1u << (i & 7u))) : e.usedState != ITEM_FIELD_VALID) {
            continue;
        }
        if (!single && !nvmap_entry_ok(&e, sect, 1, m)) {
            g_nvmap_diag.bad++;
            continue;
        }
        nv_sts_t r = nv_write_item(single, m, e.itemId, 0, w, (u16)(e.size - sizeof(itemHdr_t)),
                                   (u8 *)(uintptr_t)e.offset, TRUE);

        nvmap_step();
        w++;
        if (r == NV_DATA_CHECK_ERROR) {
            g_nvmap_diag.bad++;   /* its slot stays unfinished (0xFA): no reader takes it */
            continue;
        }
        if (r != NV_SUCC) {
            return 0;             /* the new area did not take it */
        }
        g_nvmap_diag.copied++;
        sc->copied[m]++;
    }
    if (!w) {
        return 1;
    }
    nv_sect_info_t h = { NV_SECTOR_VALID_CHECKCRC, m, 0 };

    h.opSect = (u8)((xcrc32(&h.idName, 2, 0xFFFFFFFFu) & NV_SECT_INFO_CHECK_BITMASK) <<
                    NV_SECT_INFO_SECTNO_BITS);
    uint8_t ok = flash_writeWithCheck(MODULE_SECT_START(m, 0), sizeof(h), (u8 *)&h);

    nvmap_step();
    g_nvmap_diag.modules |= (uint8_t)(1u << m);
    return ok;
}

/* mask: the modules to copy. The counter by its own rule: what the old firmware would load +
 * 1024, written twice (the load takes two equal words as they are: no later write can pull it
 * back); none, but the network copied: the fallback (the floor alone would go back to
 * 0x10000001, below what the neighbours saw). */
static uint8_t nvmig_copy(nvmig_scan_t *sc, uint8_t mask) {
    for (uint8_t m = 0; m < NV_MAX_MODULS; m++) {
        if (m == NV_MODULE_NWK_FRAME_COUNT || !(mask & (1u << m)) || !sc->live[m]) {
            continue;
        }
        if (!nvmig_copy_module(m, sc->live[m], sc)) {
            return 0;
        }
    }
    if (!(mask & (1u << NV_MODULE_NWK_FRAME_COUNT))) {
        return 1;
    }
    uint32_t l  = sc->fc;
    uint8_t  ok = sc->fc_ok;

#if NVMAP_DEBUG
    /* a re-run (REARM): never below the counter of the run before it */
    if (g_nvmap_log.fc_ok && g_nvmap_log.fc < NVMAP_FC_MAX && (!ok || g_nvmap_log.fc > l)) {
        l  = g_nvmap_log.fc;
        ok = 1;
    }
#endif
    uint32_t v    = l + NVMAP_FC_MARGIN;
    u32      back = 0;

    if (!ok) {
        if (!sc->copied[NV_MODULE_ZB_INFO]) {
            return 1;             /* no network copied: no counter needed */
        }
        v = NVMAP_FC_FALLBACK;
    }
    nv_nwkFrameCountSaveToFlash(v);
    nv_nwkFrameCountSaveToFlash(v);
    nvmap_step();
    if (nv_nwkFrameCountFromFlash(&back) != NV_SUCC || back != v) {
        return 0;
    }
    g_nvmap_diag.flags |= ok ? NVMAP_F_COUNTER : NVMAP_F_FALLBACK;
    return 1;
}

/* Read back through the SDK's own 1 MB-map code: each module copied has its header and index
 * (sector 0), and as many valid entries as were copied (a state byte that did not take). */
static uint8_t nvmig_verify(nvmig_scan_t *sc) {
    for (uint8_t m = 0; m < NV_MAX_MODULS; m++) {
        itemIfno_t info;
        uint16_t   n = 0;

        if (!(g_nvmap_diag.modules & (1u << m))) {
            continue;
        }
        if (nv_flashReadNew(0, m, ITEM_FIELD_IDLE, 0, (u8 *)&info) != NV_SUCC || info.opSect != 0) {
            return 0;
        }
        for (uint16_t i = 0; i <= info.opIndex; i++) {
            nv_info_idx_t e;

            flash_read(MODULE_IDX_START(m, 0) + i * sizeof(e), sizeof(e), (u8 *)&e);
            n += e.usedState == ITEM_FIELD_VALID || e.usedState == ITEM_FIELD_VALID_SINGLE;
        }
        if (n != sc->copied[m]) {
            return 0;
        }
    }
    return 1;
}

/* After DONE(MIGRATED), release builds: the 512 KB map's areas erased (non-blank sectors only;
 * the running image's never), then CLEAN. Debug builds keep them (REARM). */
static void nvmig_cleanup(void) {
#if !NVMAP_DEBUG
    if (nvmap_erase_range(NVMAP_OLD_NV1, NVMAP_OLD_NV1_END, 1) &&
        nvmap_erase_range(NVMAP_OLD_NV2, NVMAP_OLD_NV2_END, 1)) {
        nvmap_log_append(NVMAP_T_CLEAN, 0);
    }
#endif
}

/* 8 attempts without a DONE: the settings and the counter only (the network not: the unit joins
 * again), a factory reset carried, so that zb_init() drops what of the settings was the
 * network's (scenes, bindings). From 10 attempts, or if that fails: an empty NV, but for the
 * counter (its own module; the floor alone would go back below what the neighbours saw): carried
 * while an attempt is counted for it (up to the 10th: a hang in it ends at the 11th without it).
 * The old map stays (a read-out on the bench). */
static void nvmig_give_up(nvmig_scan_t *sc) {
    uint8_t kind = NVMAP_DONE_GAVE_EMPTY;
    uint8_t n    = g_nvmap_log.attempts;
    uint8_t fc   = n <= NVMIG_GIVE_UP_EMPTY &&
                   nvmap_log_append(NVMAP_T_ATTEMPT, (uint16_t)(n + 1u));

    if (n < NVMIG_GIVE_UP_EMPTY) {
        if (!fc) {
            nvmap_halt();
        }
        if (nvmap_erase_range(NVMAP_NEW_NV, NVMAP_NEW_NV_END, 0) && nvmig_copy(sc, NVMIG_APP) &&
            nvmig_verify(sc) && nvmap_flag(1)) {
            kind = NVMAP_DONE_GAVE_APP;
        }
    }
    if (kind == NVMAP_DONE_GAVE_EMPTY) {
        g_nvmap_diag.modules = 0;
        g_nvmap_diag.flags  &= (uint8_t) ~(NVMAP_F_COUNTER | NVMAP_F_FALLBACK);
        if (!nvmap_erase_range(NVMAP_NEW_NV, NVMAP_NEW_NV_END, 0) || !nvmap_flag(0)) {
            nvmap_halt();
        }
        if (fc) {
            nvmig_copy(sc, 1u << NV_MODULE_NWK_FRAME_COUNT);   /* its result: the flag only */
        }
    }
    nvmap_done(kind);
    g_nvmap_diag.result = NVMAP_R_GAVE_UP;
}

static void nvmig_migrate(nvmig_scan_t *sc) {
    uint8_t pending = sc->rst != 0xFFu;

#if NVMAP_DEBUG
    g_nvmap_fault = g_nvmap_log.attempts == 0 ? g_nvmap_log.fault : 0;   /* the run after a REARM */
#endif
    if (!nvmap_log_append(NVMAP_T_ATTEMPT, (uint16_t)(g_nvmap_log.attempts + 1u))) {
        nvmap_halt();
    }
    if (!nvmap_erase_range(NVMAP_NEW_NV, NVMAP_NEW_NV_END, 0) || !nvmig_copy(sc, NVMIG_ALL) ||
        !nvmap_flag(pending) || !nvmig_verify(sc)) {
        SYSTEM_RESET();           /* the next start-up tries again: an attempt counted */
    }
    if (pending) {
        nvmap_log_append(NVMAP_T_RSTFLAG, sc->rst);
        g_nvmap_diag.flags |= NVMAP_F_RESET;
    }
    nvmap_done(NVMAP_DONE_MIGRATED);   /* the commit */
    g_nvmap_diag.result = NVMAP_R_MIGRATED;
    nvmig_cleanup();
}

void nvmig_start(void) {
    nvmig_scan_t sc;

    if (g_nvmap_log.done == NVMAP_DONE_MIGRATED && !g_nvmap_log.clean) {
#if !NVMAP_DEBUG
        nvmig_cleanup();          /* cut short before: again, sector by sector */
        g_nvmap_diag.result = g_nvmap_log.clean ? NVMAP_R_CLEANED : NVMAP_R_TRUSTED;
#endif
        return;
    }
    if (g_nvmap_log.done) {
        /* gave up: the old map stays as it is; else it is gone (cleaned, or never ours) unless a
         * 512 KB-map firmware has run since (a bench flash): its NV is newer than this one */
        if (g_nvmap_log.done == NVMAP_DONE_GAVE_APP || g_nvmap_log.done == NVMAP_DONE_GAVE_EMPTY ||
            !nvmig_old_live() || NVMAP_LOG_END - g_nvmap_log.next < NVMAP_LOG_ROOM * 4u ||
            !nvmap_log_append(NVMAP_T_EPOCH, 0)) {
            return;
        }
        g_nvmap_diag.flags |= NVMAP_F_EPOCH;
    } else if (!nvmig_old_live()) {
        nvmap_fresh_or_recovered();   /* a stock conversion, a blank chip, a lost log */
        return;
    }
    nvmig_scan(&sc);
    if (g_nvmap_log.attempts >= NVMIG_GIVE_UP_APP) {
        nvmig_give_up(&sc);
        return;
    }
    nvmig_migrate(&sc);
}
