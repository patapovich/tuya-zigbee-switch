#ifndef _NV_MAP_LOG_H_
#define _NV_MAP_LOG_H_

#include <stdint.h>

/* The 1 MB flash map's NV log (NV_MAP_1M builds, the ZDMS16-2: telink/hal/nv_map.c and, in the
 * transition build, telink/hal/nv_migrate.c). Pure: no SDK, tested on the host as it is.
 *
 * The SDK's 1 MB map keeps this firmware's NV at 0x80000..0x96000; the 512 KB map kept it at
 * 0x34000..0x40000 and 0x7A000..0x80000. Whether the NV at 0x80000 is this firmware's is told by
 * an append-only log of one 32-bit word per record, outside every NV module: the second half of
 * the sector at 0xFD000 (CFG_PRE_INSTALL_CODE's, which nothing reads or writes; blank at the
 * factory, outside the factory firmware's OTA staging at 0x70000..), the magic first. The log is
 * never erased but at its first use, when it holds neither the magic nor a record (foreign data).
 *
 * A record is tag (8 bits, exactly 4 of them ones) << 24 | p (12 bits) << 12 | ~p (12 bits). A
 * write cut short leaves ones where zeros were meant (NOR programming only clears bits): its tag
 * has more than 4 ones, or its p and ~p are no longer complements. A torn record never reads as
 * one; it is passed over, and the next record goes into the next word. No tag has complementary
 * nibbles (as 0x5A or 0x0F): a word of one byte repeated (a fill) is never a record. */
#define NVMAP_LOG_SECTOR         0x000FD000u
#define NVMAP_LOG_ADDR           0x000FD800u
#define NVMAP_LOG_END            0x000FE000u /* the calibration (F_CFG_Info) follows: never touched */
#define NVMAP_LOG_MAGIC          0x314D564Eu /* "NVM1" */
/* An EPOCH or REARM needs this many words left (the records of a whole run after it). */
#define NVMAP_LOG_ROOM           16u

#define NVMAP_T_ATTEMPT          0x17u /* p: the attempt's number (a migration started) */
#define NVMAP_T_DONE             0x33u /* p: NVMAP_DONE_*: the new NV is this firmware's (written
                                        * twice: either word counts) */
#define NVMAP_T_CLEAN            0x55u /* the 512 KB map's areas are erased; implies DONE(MIGRATED) */
#define NVMAP_T_RSTFLAG          0x66u /* p: the 512 KB map's factory-reset byte, carried over */
#define NVMAP_T_EPOCH            0x99u /* a 512 KB-map firmware ran since the DONE: what came before
                                        * no longer counts (migrated again from its NV) */
#define NVMAP_T_REARM            0x2Bu /* debug builds: p: a fault point; a new epoch, the migration
                                        * run again from the 512 KB map kept (release: ignored) */
#define NVMAP_T_FC_LO            0x4Du /* debug builds: the frame counter at a REARM, bits 0..11 */
#define NVMAP_T_FC_MID           0x8Eu /* ... bits 12..23 */
#define NVMAP_T_FC_HI            0xB2u /* ... bits 24..31 */

#define NVMAP_DONE_MIGRATED      1u    /* copied from the 512 KB map */
#define NVMAP_DONE_FRESH         2u    /* no NV of this firmware anywhere: the new area emptied */
#define NVMAP_DONE_GAVE_APP      3u    /* the migration gave up: settings and frame counter kept */
#define NVMAP_DONE_GAVE_EMPTY    4u    /* the migration gave up: an empty NV */
#define NVMAP_DONE_RECOVERED     5u    /* no DONE, but the new area is an intact NV: kept */

#define NVMAP_REC(tag, p) \
        (((uint32_t)(tag) << 24) | (((uint32_t)(p) & 0xFFFu) << 12) | (~(uint32_t)(p) & 0xFFFu))

static inline uint8_t nvmap_pop8(uint8_t v) {
    v = (uint8_t)(v - ((v >> 1) & 0x55u));
    v = (uint8_t)((v & 0x33u) + ((v >> 2) & 0x33u));
    return (uint8_t)((v + (v >> 4)) & 0x0Fu);
}

/* The tag of a whole record, 0 for anything else (blank, torn, foreign); *p its value. */
static inline uint8_t nvmap_rec_tag(uint32_t w, uint16_t *p) {
    uint8_t tag = (uint8_t)(w >> 24);

    if (nvmap_pop8(tag) != 4u || ((w ^ (w >> 12)) & 0xFFFu) != 0xFFFu) {
        return 0;
    }
    *p = (uint16_t)((w >> 12) & 0xFFFu);
    return tag;
}

/* The log's state: a fold over the records of the current epoch. */
typedef struct {
    uint32_t next;      /* where the next record goes (NVMAP_LOG_END: full) */
    uint8_t  done;      /* NVMAP_DONE_* of the first DONE of the epoch, 0 none */
    uint8_t  clean;
    uint8_t  attempts;  /* ATTEMPT records */
    uint8_t  fc_parts;  /* debug: FC_* records seen since the last REARM (bits 0..2) */
    uint16_t fault;     /* debug: the last REARM's fault point */
    uint8_t  fc_ok;     /* debug: fc holds the counter of the last REARM */
    uint32_t fc;
    uint32_t fc_acc;
} nvmap_state_t;

/* One word into the state; 1 if it is one of the records. debug: REARM and the FC_* records
 * count (bench builds only), release builds pass them over. */
static inline uint8_t nvmap_fold(nvmap_state_t *s, uint32_t w, uint8_t debug) {
    uint16_t p   = 0;
    uint8_t  tag = nvmap_rec_tag(w, &p);

    switch (tag) {
    case NVMAP_T_ATTEMPT:
        if (s->attempts < 0xFFu) {
            s->attempts++;
        }
        break;
    case NVMAP_T_DONE:
        if (!s->done && p >= NVMAP_DONE_MIGRATED && p <= NVMAP_DONE_RECOVERED) {
            s->done = (uint8_t)p;
        }
        break;
    case NVMAP_T_CLEAN:
        s->clean = 1;
        if (!s->done) {
            s->done = NVMAP_DONE_MIGRATED;   /* only a migration cleans: its DONE was lost */
        }
        break;
    case NVMAP_T_EPOCH:
        s->done     = 0;
        s->clean    = 0;
        s->attempts = 0;
        s->fault    = 0;
        break;
    case NVMAP_T_REARM:
        if (debug) {
            s->done     = 0;
            s->clean    = 0;
            s->attempts = 0;
            s->fault    = p;
            s->fc_ok    = s->fc_parts == 7u;
            s->fc       = s->fc_acc;
            s->fc_parts = 0;
        }
        break;
    case NVMAP_T_FC_LO:
    case NVMAP_T_FC_MID:
    case NVMAP_T_FC_HI:
        if (debug) {
            uint8_t sh = tag == NVMAP_T_FC_LO ? 0u : tag == NVMAP_T_FC_MID ? 12u : 24u;

            s->fc_acc    = (s->fc_acc & ~(0xFFFu << sh)) | ((uint32_t)p << sh);
            s->fc_parts |= (uint8_t)(1u << (sh / 12u));
        }
        break;
    case NVMAP_T_RSTFLAG:   /* diagnostic only */
        break;
    default:
        return 0;           /* not a record (or none of ours) */
    }
    return 1;
}

/* The two maps of SDK 3.7.2.0 (proj/drivers/drv_nv.h, no bootloader): module m's first sector,
 * its sector size and its info area (header + index). old: the 512 KB map, else the 1 MB map. */
#define NVMAP_OLD_NV1         0x00034000u  /* 512 KB map: modules 0..5 */
#define NVMAP_OLD_NV1_END     0x00040000u
#define NVMAP_OLD_NV2         0x0007A000u  /* 512 KB map: modules 6, 7 */
#define NVMAP_OLD_NV2_END     0x00080000u
#define NVMAP_OLD_RST_FLAG    0x00079000u  /* 512 KB map: CFG_FACTORY_RST_CNT */
#define NVMAP_NEW_NV          0x00080000u  /* 1 MB map: modules 0..7 */
#define NVMAP_NEW_NV_END      0x00096000u
#define NVMAP_NEW_RST_FLAG    0x000FC000u  /* 1 MB map: CFG_FACTORY_RST_CNT */

static inline uint32_t nvmap_mod_base(uint8_t old, uint8_t m) {
    if (!old) {
        return NVMAP_NEW_NV + m * 0x2000u;
    }
    return m < 6u ? NVMAP_OLD_NV1 + m * 0x2000u : NVMAP_OLD_NV2 + (uint32_t)(m - 6u) * 0x2000u;
}

static inline uint32_t nvmap_sect_bytes(uint8_t old, uint8_t m) {    /* NV_SECTOR_SIZE */
    return m != 7u ? 0x1000u : old ? 0x2000u : 0x4000u;
}

static inline uint32_t nvmap_info_bytes(uint8_t old, uint8_t m) {    /* MODULE_INFO_SIZE */
    return m == 7u ? (old ? 0x400u : 0xC00u) : (m == 1u || m == 5u) ? 0x400u : 0x200u;
}

/* What nv_nwkFrameCountFromFlash() (drv_nv.c) loads from the last two of a sector's n words: the
 * last one; with 3 or more, a last one more than 1024 above the one before (u32: also one below
 * it) is taken for a bad write, the one before + 1024 instead. */
static inline uint32_t nvmap_fc_value(uint32_t n, uint32_t prev, uint32_t last) {
    return (n >= 3u && last - prev > 1024u) ? prev + 1024u : last;
}

/* The migrated counter: the load + 1024 (the SDK's gap between two saves). A load this high is
 * not a counter in use but bytes that look like one: not taken. */
#define NVMAP_FC_MARGIN      1024u
#define NVMAP_FC_MAX         0xF0000000u

/* No usable old counter while the network is copied: far above any counter in use, below the
 * 0x80000000 at which the SDK switches the network key. */
#define NVMAP_FC_FALLBACK    0x18000000u

/* Basic 0xff60 (read only, an octet string): what the start-up found and did. */
typedef struct __attribute__((packed)) {
    uint8_t  len;       /* sizeof - 1 (the octet string's length byte) */
    uint8_t  format;    /* 1 */
    uint8_t  result;    /* NVMAP_R_*: this start-up's */
    uint8_t  done;      /* NVMAP_DONE_* in the log after it */
    uint8_t  attempts;  /* ATTEMPT records of the epoch */
    uint8_t  modules;   /* bit m: module m copied (this start-up) */
    uint16_t copied;    /* entries copied */
    uint8_t  bad;       /* entries not copied: their check failed */
    uint8_t  flags;     /* NVMAP_F_* */
    uint16_t steps;     /* flash-changing steps of this start-up (debug: the fault points) */
} nvmap_diag_t;

#define NVMAP_DIAG_FORMAT     1u

#define NVMAP_R_TRUSTED       0u  /* a DONE was there: nothing to do */
#define NVMAP_R_MIGRATED      1u
#define NVMAP_R_FRESH         2u
#define NVMAP_R_GAVE_UP       3u
#define NVMAP_R_CLEANED       4u  /* the clean-up of an earlier start-up finished */
#define NVMAP_R_RECOVERED     5u

#define NVMAP_F_COUNTER       0x01u  /* the frame counter migrated (load + 1024) */
#define NVMAP_F_RESET         0x02u  /* a pending factory reset carried over */
#define NVMAP_F_CLEAN         0x04u  /* the 512 KB map's areas are clean (log: CLEAN) */
#define NVMAP_F_FALLBACK      0x08u  /* the frame counter is the fallback */
#define NVMAP_F_EPOCH         0x10u  /* a 512 KB-map firmware had run since: migrated again */
#define NVMAP_F_LOG_ERASED    0x20u  /* foreign data in the log's place erased (its first use) */
#define NVMAP_F_OLD_LIVE      0x40u  /* later builds: a FRESH with a 512 KB-map NV left (kept) */

extern nvmap_diag_t g_nvmap_diag;

#if defined(NVMIG_FROM_512K) && defined(MCU_FLASHER_DUMP)

/* Debug transition builds (Basic 0xff61, uint16): N runs the migration again at the next
 * start-up from the 512 KB map kept, with a reset at its N-th flash-changing step; 1: the write
 * is taken (the caller restarts the module). */
extern uint16_t g_nvmap_rearm_cmd;
uint8_t nvmap_rearm(uint16_t n);

#endif

#endif
