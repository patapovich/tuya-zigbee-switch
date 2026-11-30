/* Host harness of the 1 MB flash map's start-up (src/telink/hal/nv_map.c, nv_migrate.c), for
 * tests/nv_migrate_host.py: one 1 MB NOR flash (a write only clears bits, a 4 KB erase sets
 * them) under the SDK's drv_nv.c twice, the 512 KB map's (every global renamed old_*: the old
 * firmware) and the 1 MB map's, each with the fork's nv_resetToFactoryNew
 * (src/telink/patch_sdk/drv_nv.c). Every flash write and erase is an op: a cut at op N ends the
 * start-up there (longjmp), the op not done or done in part (a torn write: a prefix and some bits
 * of the rest; a torn erase: some bits of the sector). While the start-up step runs, an op
 * outside what it may change is counted as a violation. */
#include <setjmp.h>
#include <stdlib.h>
#include <string.h>

#include "tl_common.h"
#include "hal/nv_map.h"

/* ---- the flash ---- */
static u8       FL[0x100000];
static long     g_ops, g_cut_at, g_writes, g_erases, g_old_reads, g_violations;
static int      g_tear, g_in_init, g_transition = TRANSITION_BUILD;
static jmp_buf  g_boot;
static u32      g_boot_addr = 0x40000, g_mid = 0x146085;
static unsigned g_rnd = 1;
static u32      g_ram_fc;
static long     g_wd_starts, g_wd_stops, g_halts;
static int      g_cutting;
static u32      g_bad  = 0xFFFFFFFFu;  /* a sector whose writes do not take */
static u32      g_drop = 0xFFFFFFFFu;  /* a word whose next writes take nothing */
static int      g_drops;
static u32      g_decay = 0xFFFFFFFFu; /* a byte whose bits go back to one at a read */
static u8       g_decay_bits;
static long     g_decay_after;
static u32      g_watch = 0xFFFFFFFFu; /* a write whose op number is kept */
static long     g_watch_op;

static unsigned rnd(void) {
    g_rnd = g_rnd * 1103515245u + 12345u;
    return g_rnd >> 8;
}

void h_srand(unsigned s) {
    g_rnd = s;
}

unsigned h_rand(void) {
    return rnd();
}

/* the running image: [g_boot_addr, + its size word at +0x18), as nv_map.c reads it */
static int in_image(u32 a, u32 len) {
    u32 size;

    if (g_boot_addr != 0 && g_boot_addr != 0x40000) {
        return a < 0x80000;
    }
    memcpy(&size, FL + g_boot_addr + 0x18, 4);
    if (size > 0x40000) {
        size = 0x40000;
    }
    return a < g_boot_addr + size && a + len > g_boot_addr;
}

/* what the start-up step may write (erase: the sectors): the new NV, the factory-reset flag's
 * sector, the log; in the transition build it may also erase the 512 KB map's NV areas */
static int may_change(u32 a, u32 len, int erase) {
    u32 e = a + len;

    if (in_image(a, len)) {
        return 0;
    }
    if (a >= 0x80000 && e <= 0x96000) {
        return 1;
    }
    if (a >= 0xFC000 && e <= 0xFD000) {
        return 1;
    }
    if (erase ? (a >= 0xFD000 && e <= 0xFE000) : (a >= 0xFD800 && e <= 0xFE000)) {
        return 1;
    }
    return erase && g_transition &&
           ((a >= 0x34000 && e <= 0x40000) || (a >= 0x7A000 && e <= 0x80000));
}

static void op(int erase, u32 a, u32 len, const u8 *b) {
    if (g_in_init && !may_change(a, len, erase)) {
        g_violations++;
    }
    if (!g_cutting || ++g_ops != g_cut_at) {
        return;
    }
    if (g_tear) {
        if (erase) {
            for (u32 i = 0; i < 0x1000; i++) {
                if (rnd() & 1) {
                    FL[(a & ~0xFFFu) + i] = 0xFF;
                }
            }
        } else {
            u32 n = len ? rnd() % len : 0;

            for (u32 i = 0; i < n; i++) {
                FL[a + i] &= b[i];
            }
            if (n < len) {
                FL[a + n] &= (u8)(b[n] | (u8)rnd());
            }
        }
    }
    g_cutting = 0;
    longjmp(g_boot, 1);
}

void flash_write(u32 a, u32 len, u8 *b) {
    op(0, a, len, b);
    g_writes++;
    if (a == g_watch) {
        g_watch_op = g_ops;
    }
    if ((a & ~0xFFFu) == g_bad) {
        return;
    }
    if (a == g_drop && g_drops) {
        g_drops -= g_drops > 0;
        return;
    }
    for (u32 i = 0; i < len; i++) {
        FL[a + i] &= b[i];
    }
}

void h_bad(u32 sector) {
    g_bad = sector;
}

/* the next `times` writes that start at a take nothing (a write fault; -1: every one) */
void h_drop(u32 a, int times) {
    g_drop  = a;
    g_drops = times;
}

/* a weak cell: at the first read of the byte at a once op `after` is done (ops counted: h_cut
 * armed), its bits in `bits` go back to one (programmed, read back right by its write, then lost) */
void h_decay(u32 a, u8 bits, long after) {
    g_decay       = a;
    g_decay_bits  = bits;
    g_decay_after = after;
}

/* the op number of the last write that starts at a (ops counted: h_cut armed) */
void h_watch(u32 a) {
    g_watch    = a;
    g_watch_op = 0;
}

long h_watch_op(void) {
    return g_watch_op;
}

/* every fault off (h_bad, h_drop, h_decay) */
void h_faults_off(void) {
    g_bad   = 0xFFFFFFFFu;
    g_drop  = 0xFFFFFFFFu;
    g_drops = 0;
    h_decay(0xFFFFFFFFu, 0, 0);
    h_watch(0xFFFFFFFFu);
}

void flash_write_page(u32 a, u32 len, u8 *b) {
    flash_write(a, len, b);
}

bool flash_writeWithCheck(u32 a, u32 len, u8 *b) {
    flash_write(a, len, b);
    return memcmp(FL + a, b, len) == 0;
}

void flash_read(u32 a, u32 len, u8 *b) {
    if (g_in_init && ((a < 0x40000 && a + len > 0x34000) || (a < 0x80000 && a + len > 0x78000))) {
        g_old_reads++;
    }
    if (g_decay >= a && g_decay < a + len && g_ops >= g_decay_after) {
        FL[g_decay] |= g_decay_bits;
        g_decay      = 0xFFFFFFFFu;
    }
    memcpy(b, FL + a, len);
}

void flash_erase(u32 a) {
    op(1, a & ~0xFFFu, 0x1000, NULL);
    g_erases++;
    memset(FL + (a & ~0xFFFu), 0xFF, 0x1000);
}

u32 flash_read_mid(void) {
    return g_mid;
}

u32 mcuBootAddrGet(void) {
    return g_boot_addr;
}

u8 *ev_buf_allocate(u16 size) {
    return malloc(size);
}

int ev_buf_free(u8 *b) {
    free(b);
    return 0;
}

void host_reset(void) {
    longjmp(g_boot, 2);
}

void harness_halt(void) {
    g_halts++;
    longjmp(g_boot, 3);
}

void drv_wd_setInterval(u32 ms) {
    (void)ms;
}

void drv_wd_start(void) {
    g_wd_starts++;
}

void drv_wd_clear(void) {
}

void wd_stop(void) {
    g_wd_stops++;
}

#if NVMAP_DEBUG
u32 telink_nwk_frame_counter(void) {
    return g_ram_fc;
}

#endif

/* the fork's nv_resetToFactoryNew (patch_sdk/drv_nv.c) calls these: a stand-in for each map */
static int g_left[2], g_nv_resets[2];
void telink_zigbee_network_left(void) {
    g_left[1]++;
}

void telink_zigbee_nv_reset(void) {
    g_nv_resets[1]++;
}

void old_telink_zigbee_network_left(void) {
    g_left[0]++;
}

void old_telink_zigbee_nv_reset(void) {
    g_nv_resets[0]++;
}

int h_left(int old) {
    return g_left[!old];
}

/* ---- the two drivers ---- */
nv_sts_t old_nv_flashWriteNew(u8 single, u16 id, u8 itemId, u16 len, u8 *buf);
nv_sts_t old_nv_flashReadNew(u8 single, u8 id, u8 itemId, u16 len, u8 *buf);
nv_sts_t old_nv_flashReadByIndex(u8 id, u8 itemId, u8 opSect, u16 opIdx, u16 len, u8 *buf);
nv_sts_t old_nv_itemDeleteByIndex(u8 id, u8 itemId, u8 opSect, u16 opIdx);
nv_sts_t old_nv_nwkFrameCountSaveToFlash(u32 v);
nv_sts_t old_nv_nwkFrameCountFromFlash(u32 *v);
nv_sts_t old_nv_resetToFactoryNew(void);
bool     old_nv_facrotyNewRstFlagCheck(void);

u8 *h_flash(void) {
    return FL;
}

void h_counters(long *out) {
    out[0] = g_ops;
    out[1] = g_writes;
    out[2] = g_erases;
    out[3] = g_old_reads;
    out[4] = g_violations;
    out[5] = g_wd_starts;
    out[6] = g_wd_stops;
    out[7] = g_halts;
}

void h_zero(void) {
    g_ops       = g_writes = g_erases = g_old_reads = g_violations = 0;
    g_wd_starts = g_wd_stops = g_halts = 0;
    g_left[0]   = g_left[1] = g_nv_resets[0] = g_nv_resets[1] = 0;
}

void h_boot_at(u32 addr) {
    g_boot_addr = addr;
}

void h_mid(u32 mid) {
    g_mid = mid;
}

void h_ram_fc(u32 v) {
    g_ram_fc = v;
}

/* a cut at the at-th op from now (0: none); tear: done in part */
void h_cut(long at, int tear) {
    g_ops     = 0;
    g_cut_at  = at;
    g_tear    = tear;
    g_cutting = at > 0;
}

long h_ops_now(void) {
    return g_ops;
}

/* One start-up's step: 0 done, 1 cut (power), 2 SYSTEM_RESET, 3 halted. */
int h_boot(void) {
    int why = setjmp(g_boot);

    if (why) {
        g_in_init = 0;
        return why;
    }
    g_in_init = 1;
    telink_nv_map_init();
    g_in_init = 0;
    return 0;
}

/* Start-ups until one completes (at most max): their number, -1 none did. second: a second cut
 * at that op of the start-up after the first cut (0 none), torn. */
int h_boot_until_done(int max, long second) {
    for (int b = 0; b < max; b++) {
        int why = h_boot();

        if (why == 0) {
            return b + 1;
        }
        if (why == 3) {
            return -3;
        }
        if (b == 0 && second) {
            h_cut(second, 1);
        }
    }
    return -1;
}

nvmap_diag_t *h_diag(void) {
    return &g_nvmap_diag;
}

nvmap_state_t *h_log(void) {
    return &g_nvmap_log;
}

/* ---- the old firmware ---- */
int h_old_write(int single, int m, int id, int len, const u8 *buf) {
    int why = setjmp(g_boot);

    if (why) {
        return -why;
    }
    return old_nv_flashWriteNew((u8)single, (u16)m, (u8)id, (u16)len, (u8 *)buf);
}

int h_old_fc_save(u32 v) {
    int why = setjmp(g_boot);

    if (why) {
        return -why;
    }
    return old_nv_nwkFrameCountSaveToFlash(v);
}

/* the stack's removal of a multi entry (a neighbour, a key pair): the idx-th valid one */
int h_old_delete(int m, int id, int nth) {
    itemIfno_t info;
    int        why = setjmp(g_boot);

    if (why) {
        return -why;
    }
    if (old_nv_flashReadNew(0, (u8)m, ITEM_FIELD_IDLE, 0, (u8 *)&info) != NV_SUCC) {
        return 1;
    }
    return old_nv_itemDeleteByIndex((u8)m, (u8)id, info.opSect, (u16)(nth % (info.opIndex + 1)));
}

/* the old firmware's factory reset (the fork's: modules 4 and 6 kept), cut as h_cut() says */
int h_old_reset(void) {
    int why = setjmp(g_boot);

    if (why) {
        return -why;
    }
    old_nv_resetToFactoryNew();
    return 0;
}

/* zb_init() of the new firmware: a pending factory reset finished (the fork's) */
void h_zb_init(void) {
    if (nv_facrotyNewRstFlagCheck()) {
        nv_resetToFactoryNew();
    }
}

int h_write(int single, int m, int id, int len, const u8 *buf) {
    return nv_flashWriteNew((u8)single, (u16)m, (u8)id, (u16)len, (u8 *)buf);
}

void h_fc_save(u32 v) {
    nv_nwkFrameCountSaveToFlash(v);
}

/* ---- the readers ---- */

/* single: the newest copy, as the reader gets it (a bad copy is dropped and the next read finds
 * an older one); 1 found */
int h_read(int old, int m, int id, int len, u8 *buf) {
    for (int tries = 0; tries < 8; tries++) {
        nv_sts_t r = old ? old_nv_flashReadNew(1, (u8)m, (u8)id, (u16)len, buf)
                         : nv_flashReadNew(1, (u8)m, (u8)id, (u16)len, buf);

        if (r == NV_SUCC) {
            return 1;
        }
        if (r != NV_CHECK_SUM_ERROR) {
            return 0;
        }
    }
    return 0;
}

/* multi: every slot up to the last used one, by index (as ss_devKeyPairFind walks them): each
 * readable entry of this id and length; their count */
int h_read_list(int old, int m, int id, int len, u8 *buf, int max) {
    itemIfno_t info;
    int        n = 0;
    nv_sts_t   r = old ? old_nv_flashReadNew(0, (u8)m, ITEM_FIELD_IDLE, 0, (u8 *)&info)
                       : nv_flashReadNew(0, (u8)m, ITEM_FIELD_IDLE, 0, (u8 *)&info);

    if (r != NV_SUCC) {
        return 0;
    }
    for (u16 i = 0; i <= info.opIndex && n < max; i++) {
        r = old ? old_nv_flashReadByIndex((u8)m, (u8)id, info.opSect, i, (u16)len, buf + n * len)
                : nv_flashReadByIndex((u8)m, (u8)id, info.opSect, i, (u16)len, buf + n * len);
        n += r == NV_SUCC;
    }
    return n;
}

int h_fc(int old, u32 *v) {
    return (old ? old_nv_nwkFrameCountFromFlash(v) : nv_nwkFrameCountFromFlash(v)) == NV_SUCC;
}

int h_rst_flag(int old) {
    return old ? old_nv_facrotyNewRstFlagCheck() : nv_facrotyNewRstFlagCheck();
}

/* Everything the readers get, item by item (items: m, id, multi, len lo, len hi each), into out:
 * per item a u16 count and the payloads; its length. */
int h_digest(int old, const u8 *items, int n_items, u8 *out, int max) {
    int at = 0;

    for (int k = 0; k < n_items; k++) {
        const u8 *it   = items + 5 * k;
        int       len  = it[3] | it[4] << 8;
        int       room = (max - at - 2) / len;
        int       n;

        if (room <= 0) {
            return -1;
        }
        n = it[2] ? h_read_list(old, it[0], it[1], len, out + at + 2, room)
                  : h_read(old, it[0], it[1], len, out + at + 2);
        out[at]     = (u8)n;
        out[at + 1] = (u8)(n >> 8);
        at         += 2 + n * len;
    }
    return at;
}
