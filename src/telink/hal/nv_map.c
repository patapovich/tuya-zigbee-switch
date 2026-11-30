/* The SDK's 1 MB flash map (NV_MAP_1M builds, the ZDMS16-2): at every start-up, before anything
 * reads the NV, whether the NV at 0x80000..0x96000 is this firmware's. The authority is the log
 * (zigbee/nv_map_log.h): with a DONE record it is. Without one (the first start-up of a 1 MB-map
 * build on this chip):
 * - the transition build (NVMIG_FROM_512K, nv_migrate.c) moves the 512 KB map's NV into it;
 * - with no NV of this firmware in the 512 KB map (and in every later build): the area is kept if
 *   it is an intact NV (the log lost or misread: RECOVERED), else emptied (FRESH): whatever a
 *   factory OTA staged there (the conversion image) or a bench flash left.
 * The flash outside the NV, the factory-reset flag (0xFC000), the log's sector and, in the
 * transition build, the 512 KB map's NV areas is never erased here; the running image never. */
#pragma pack(push, 1)
#include "tl_common.h"
#pragma pack(pop)

#include "hal/nv_map.h"

/* SDK zigbee/ota/ota.c: the slot the image runs from (0x0 or 0x40000; all ones: not known). */
u32 mcuBootAddrGet(void);

/* The map's places as the SDK's drv_nv.h has them in this build. */
typedef char nvmap_nv_is_the_sdks[(NV_BASE_ADDRESS == NVMAP_NEW_NV &&
                                   MODULE_SECT_END(NV_MODULE_KEYPAIR, 1) == NVMAP_NEW_NV_END &&
                                   CFG_FACTORY_RST_CNT == NVMAP_NEW_RST_FLAG &&
                                   CFG_PRE_INSTALL_CODE == NVMAP_LOG_SECTOR) ? 1 : -1];

/* A hang in the migration (2..6 s, at most ~14 s, of flash work; every flash write and erase
 * clears it) becomes a restart: a counted attempt. Off again before app_init(). */
#define NVMAP_WATCHDOG_MS    2000u

nvmap_diag_t  g_nvmap_diag;
nvmap_state_t g_nvmap_log;

#if NVMAP_DEBUG
uint16_t g_nvmap_rearm_cmd;   /* Basic 0xff61 */
uint16_t g_nvmap_fault;       /* nv_migrate.c: the step to reset at (1..), 0 none */
#endif

/* Nothing else can be done safely (a 512 KB chip, a log that cannot be written): SWS only. */
void nvmap_halt(void) {
    wd_stop();
    for (;;) {
    }
}

/* A flash-changing step (debug transition builds: the fault point of a REARM). */
void nvmap_step(void) {
    g_nvmap_diag.steps++;
#if NVMAP_DEBUG
    if (g_nvmap_diag.steps == g_nvmap_fault) {
        SYSTEM_RESET();
    }
#endif
}

static uint8_t nvmap_blank(uint32_t a, uint32_t len) {
    uint32_t w[8];

    drv_wd_clear();
    for (uint32_t o = 0; o < len; o += sizeof(w)) {
        flash_read(a + o, sizeof(w), (u8 *)w);
        for (uint8_t i = 0; i < 8u; i++) {
            if (w[i] != 0xFFFFFFFFu) {
                return 0;
            }
        }
    }
    return 1;
}

/* 1: the 4 KB sector at a is (part of) the running image; 2: where it runs is not known (then
 * nothing below 0x80000 counts as free). */
static uint8_t nvmap_in_image(uint32_t a) {
    uint32_t r    = mcuBootAddrGet();
    uint32_t size = 0;

    if (r != 0 && r != FLASH_ADDR_OF_OTA_IMAGE) {
        return a < NVMAP_NEW_NV ? 2u : 0u;
    }
    flash_read(r + 0x18u, 4, (u8 *)&size);   /* the Telink header's image size */
    if (size > FLASH_OTA_IMAGE_MAX_SIZE) {
        size = FLASH_OTA_IMAGE_MAX_SIZE;
    }
    return a < r + size && a + FLASH_SECTOR_SIZE > r;
}

/* The sector at a blank (erased if it is not): only the new NV, the factory-reset flag's and
 * the log's sector, and in the transition build the 512 KB map's NV areas; never the image. */
static uint8_t nvmap_erase(uint32_t a) {
    uint8_t allowed = (a >= NVMAP_NEW_NV && a < NVMAP_NEW_NV_END) || a == NVMAP_NEW_RST_FLAG ||
                      a == NVMAP_LOG_SECTOR;

#ifdef NVMIG_FROM_512K
    allowed |= (a >= NVMAP_OLD_NV1 && a < NVMAP_OLD_NV1_END) ||
               (a >= NVMAP_OLD_NV2 && a < NVMAP_OLD_NV2_END);
#endif
    if (!allowed || (a & (FLASH_SECTOR_SIZE - 1u)) || nvmap_in_image(a)) {
        return 0;
    }
    if (nvmap_blank(a, FLASH_SECTOR_SIZE)) {
        return 1;
    }
    flash_erase(a);
    nvmap_step();
    return nvmap_blank(a, FLASH_SECTOR_SIZE);
}

/* skip_image: the sectors of the running image are passed over (the old areas' clean-up). */
uint8_t nvmap_erase_range(uint32_t from, uint32_t to, uint8_t skip_image) {
    for (; from < to; from += FLASH_SECTOR_SIZE) {
        if (!(skip_image && nvmap_in_image(from) == 1u) && !nvmap_erase(from)) {
            return 0;
        }
    }
    return 1;
}

static uint8_t nvmap_word(uint32_t a, uint32_t w) {
    uint8_t ok = flash_writeWithCheck(a, 4, (u8 *)&w);

    nvmap_step();
    return ok;
}

/* The log read (its records folded, every word: a record after a word that took nothing is not
 * lost; the next one goes after the last word that is not blank). Ours: the magic, or records (a
 * weak magic word) with a blank word after them and nothing after the first blank one (foreign
 * data with a record by chance has no blank tail, or something after it). Else (its first use):
 * blank, as at the factory, or foreign data, erased; then the magic. 0: it cannot be written. */
static uint8_t nvmap_log_open(void) {
    uint32_t w0;
    uint32_t w;
    uint32_t gap     = 0;   /* the first blank word, 0: none */
    uint8_t  records = 0;

    memset(&g_nvmap_log, 0, sizeof(g_nvmap_log));
    g_nvmap_log.next = NVMAP_LOG_ADDR + 4u;
    flash_read(NVMAP_LOG_ADDR, 4, (u8 *)&w0);
    for (uint32_t a = NVMAP_LOG_ADDR + 4u; a < NVMAP_LOG_END; a += 4u) {
        flash_read(a, 4, (u8 *)&w);
        if (w == 0xFFFFFFFFu) {
            gap = gap ? gap : a;
            continue;
        }
        records         |= nvmap_fold(&g_nvmap_log, w, NVMAP_DEBUG);
        g_nvmap_log.next = a + 4u;
    }
    if (w0 == NVMAP_LOG_MAGIC || (records && gap && g_nvmap_log.next <= gap)) {
        return 1;
    }
    if (!nvmap_blank(NVMAP_LOG_ADDR, NVMAP_LOG_END - NVMAP_LOG_ADDR)) {
        if (!nvmap_erase(NVMAP_LOG_SECTOR)) {
            return 0;
        }
        g_nvmap_diag.flags |= NVMAP_F_LOG_ERASED;
    }
    memset(&g_nvmap_log, 0, sizeof(g_nvmap_log));
    g_nvmap_log.next = NVMAP_LOG_ADDR + 4u;
    if (nvmap_word(NVMAP_LOG_ADDR, NVMAP_LOG_MAGIC)) {
        return 1;
    }
    return nvmap_word(NVMAP_LOG_ADDR, NVMAP_LOG_MAGIC);   /* once more: else a flash fault */
}

/* A record appended; a word that does not take it (cut short before, or now) is passed over. One
 * that took nothing (a write fault) is made 0, no record: no blank word inside the log. */
uint8_t nvmap_log_append(uint8_t tag, uint16_t p) {
    uint32_t w = NVMAP_REC(tag, p);

    while (g_nvmap_log.next < NVMAP_LOG_END) {
        uint32_t a = g_nvmap_log.next;
        uint32_t r;

        g_nvmap_log.next += 4u;
        if (nvmap_word(a, w)) {
            nvmap_fold(&g_nvmap_log, w, NVMAP_DEBUG);
            return 1;
        }
        flash_read(a, 4, (u8 *)&r);
        if (r == 0xFFFFFFFFu) {
            nvmap_word(a, 0);
        }
    }
    return 0;
}

/* The commit: DONE twice (either word counts); none taken is a flash fault. */
void nvmap_done(uint8_t kind) {
    uint8_t ok = nvmap_log_append(NVMAP_T_DONE, kind);

    if (!(nvmap_log_append(NVMAP_T_DONE, kind) | ok)) {
        nvmap_halt();
    }
}

/* The 1 MB map's factory-reset byte (CFG_FACTORY_RST_CNT 0xFC000). pending: set, so zb_init()
 * finishes a factory reset (the fork's nv_resetToFactoryNew: the frame counter and the settings
 * kept); else blank: a byte a factory firmware left there would make zb_init() empty the NV. */
uint8_t nvmap_flag(uint8_t pending) {
    if (!pending) {
        return nvmap_erase(NVMAP_NEW_RST_FLAG);
    }
    if (!nv_facrotyNewRstFlagCheck()) {
        nv_facrotyNewRstFlagSet();
        nvmap_step();
    }
    return nv_facrotyNewRstFlagCheck();
}

/* nv_sector_read()'s choice of module m's sector (old: in the 512 KB map), read only: sector 0
 * first; a "ready" header with its check right (of any module: the SDK finishes that switch)
 * wins, else a valid one of this module (its check right, if it has one). The sector number in
 * the header counts (the SDK's sectNo); 2 or 3 point past the module: none. 0: none. */
uint32_t nvmap_live(uint8_t old, uint8_t m) {
    uint32_t base = nvmap_mod_base(old, m);
    uint32_t size = nvmap_sect_bytes(old, m);

    for (uint8_t s = 0; s < MODULE_SECTOR_NUM; s++) {
        nv_sect_info_t h;
        uint8_t        two[2];

        flash_read(base + s * size, sizeof(h), (u8 *)&h);
        two[0] = h.idName;
        two[1] = h.opSect & NV_SECT_INFO_SECTNO_BITMASK;
        uint8_t check = (xcrc32(two, 2, 0xFFFFFFFFu) & NV_SECT_INFO_CHECK_BITMASK) ==
                        (uint32_t)(h.opSect >> NV_SECT_INFO_SECTNO_BITS);

        if ((h.usedFlag == NV_SECTOR_VALID_READY_CHECKCRC && check) ||
            (h.idName == m && (h.usedFlag == NV_SECTOR_VALID ||
                               (h.usedFlag == NV_SECTOR_VALID_CHECKCRC && check)))) {
            return two[1] < MODULE_SECTOR_NUM ? base + two[1] * size : 0;
        }
    }
    return 0;
}

/* An index entry of the sector at sect that the SDK's sector change would copy: inside the
 * sector after its info area, its item header agreeing (id, size, kind), and for a CRC item
 * the index entry's CRC in it. Its header's kind (ITEM_HDR_FIELD_VALID_*), 0: not. */
uint8_t nvmap_entry_ok(const nv_info_idx_t *e, uint32_t sect, uint8_t old, uint8_t m) {
    uint32_t  end = sect + nvmap_sect_bytes(old, m);
    itemHdr_t h;

    if (e->size < sizeof(h) || e->offset < sect + nvmap_info_bytes(old, m) || e->offset >= end ||
        end - e->offset < e->size) {
        return 0;
    }
    flash_read(e->offset, sizeof(h), (u8 *)&h);
    if (h.itemId != e->itemId || h.size != e->size - sizeof(h)) {
        return 0;
    }
    if (h.used == ITEM_HDR_FIELD_VALID_CHECKSUM) {
        return h.used;
    }
    if (h.used != ITEM_HDR_FIELD_VALID_CHECKCRC ||
        ((xcrc32((const u8 *)e, sizeof(*e) - 1u, 0xFFFFFFFFu) ^ (h.checkSum >> 16)) & 0xFFFFu)) {
        return 0;
    }
    return h.used;
}

/* The entry's payload against its header's check (byte sum or CRC), as nv_write_item()'s flash
 * copy and nv_flashReadByIndex() check it. */
uint8_t nvmap_payload_ok(const nv_info_idx_t *e) {
    itemHdr_t h;
    uint32_t  crc = 0xFFFFFFFFu;
    uint32_t  sum = 0;
    uint8_t   b[32];

    flash_read(e->offset, sizeof(h), (u8 *)&h);
    for (uint16_t o = 0; o < h.size; o += sizeof(b)) {
        uint16_t l = (uint16_t)(h.size - o < sizeof(b) ? h.size - o : sizeof(b));

        flash_read(e->offset + sizeof(h) + o, l, b);
        crc = xcrc32(b, l, crc);
        for (uint16_t i = 0; i < l; i++) {
            sum += b[i];
        }
    }
    if (h.used == ITEM_HDR_FIELD_VALID_CHECKSUM) {
        return sum == h.checkSum;
    }
    crc = xcrc32((u8 *)&h.size, 4, crc);
    return ((crc ^ h.checkSum) & 0xFFFFu) == 0;
}

/* Module m (old: of the 512 KB map) holds this firmware's NV: a live sector with an intact
 * entry of a CRC item (the sector, index and payload checks: bytes that only look like NV, a
 * factory OTA's staging, do not pass). */
uint8_t nvmap_has_entry(uint8_t old, uint8_t m) {
    uint32_t sect = nvmap_live(old, m);
    uint16_t n    = (uint16_t)((nvmap_info_bytes(old, m) - sizeof(nv_sect_info_t)) /
                               sizeof(nv_info_idx_t));

    for (uint16_t i = 0; sect && i < n; i++) {
        nv_info_idx_t e;

        flash_read(sect + sizeof(nv_sect_info_t) + i * sizeof(e), sizeof(e), (u8 *)&e);
        if ((e.usedState == ITEM_FIELD_VALID || e.usedState == ITEM_FIELD_VALID_SINGLE) &&
            nvmap_entry_ok(&e, sect, old, m) == ITEM_HDR_FIELD_VALID_CHECKCRC &&
            nvmap_payload_ok(&e)) {
            return 1;
        }
    }
    return 0;
}

/* No DONE, and no NV of this firmware to move: the new area kept if it is an intact NV of this
 * firmware (network information or settings: the log was lost), else emptied with the
 * factory-reset byte (a factory firmware's staging, a bench flash). */
void nvmap_fresh_or_recovered(void) {
    if (nvmap_has_entry(0, NV_MODULE_ZB_INFO) || nvmap_has_entry(0, NV_MODULE_APP)) {
        nvmap_done(NVMAP_DONE_RECOVERED);
        g_nvmap_diag.result = NVMAP_R_RECOVERED;
        return;
    }
#ifndef NVMIG_FROM_512K
    /* A later build that a unit on the 512 KB map took (the wrong file: an i47123 token in its
     * config): that NV is left as it is (never erased here; the transition can still move it,
     * an SWS flash on the bench), and 0xff60 shows it. */
    if (nvmap_has_entry(1, NV_MODULE_ZB_INFO) || nvmap_has_entry(1, NV_MODULE_APP)) {
        g_nvmap_diag.flags |= NVMAP_F_OLD_LIVE;
    }
#endif
    if (!nvmap_erase_range(NVMAP_NEW_NV, NVMAP_NEW_NV_END, 0) || !nvmap_flag(0)) {
        nvmap_halt();
    }
    nvmap_done(NVMAP_DONE_FRESH);
    g_nvmap_diag.result = NVMAP_R_FRESH;
}

void telink_nv_map_init(void) {
    memset(&g_nvmap_diag, 0, sizeof(g_nvmap_diag));
    g_nvmap_diag.len    = sizeof(g_nvmap_diag) - 1u;
    g_nvmap_diag.format = NVMAP_DIAG_FORMAT;

    /* A 512 KB chip: 0x80000 would be the image at 0x0. The SDK's start-up check
     * (internalFlashSizeCheck) stops a 1 MB-map build there before this; were that to change,
     * nothing is written here either. */
    if ((uint8_t)(flash_read_mid() >> 16) < FLASH_SIZE_1M) {
        nvmap_halt();
    }
    drv_wd_setInterval(NVMAP_WATCHDOG_MS);
    drv_wd_start();
    if (!nvmap_log_open()) {
        nvmap_halt();
    }
#ifdef NVMIG_FROM_512K
    nvmig_start();
#else
    if (!g_nvmap_log.done) {
        nvmap_fresh_or_recovered();
    }
#endif
#if NVMAP_DEBUG
    g_nvmap_fault = 0;
#endif
    g_nvmap_diag.done     = g_nvmap_log.done;
    g_nvmap_diag.attempts = g_nvmap_log.attempts;
    if (g_nvmap_log.clean) {
        g_nvmap_diag.flags |= NVMAP_F_CLEAN;
    }
    wd_stop();
}

#if NVMAP_DEBUG

/* Basic 0xff61: refused unless the migration is done and its old map kept (debug builds keep
 * it: no CLEAN), with room in the log. The counter now goes into the log first, so the run
 * after it never starts lower. */
uint8_t nvmap_rearm(uint16_t n) {
    uint32_t fc = telink_nwk_frame_counter();

    if (g_nvmap_log.done != NVMAP_DONE_MIGRATED || g_nvmap_log.clean || n == 0 || n > 0xFFFu ||
        NVMAP_LOG_END - g_nvmap_log.next < NVMAP_LOG_ROOM * 4u) {
        return 0;
    }
    return nvmap_log_append(NVMAP_T_FC_LO, (uint16_t)(fc & 0xFFFu)) &&
           nvmap_log_append(NVMAP_T_FC_MID, (uint16_t)((fc >> 12) & 0xFFFu)) &&
           nvmap_log_append(NVMAP_T_FC_HI, (uint16_t)(fc >> 24)) &&
           nvmap_log_append(NVMAP_T_REARM, n);
}

#endif
