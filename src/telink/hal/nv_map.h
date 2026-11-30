#ifndef _TELINK_NV_MAP_H_
#define _TELINK_NV_MAP_H_

#include <stdint.h>

#include "zigbee/nv_map_log.h"

/* The 1 MB flash map's start-up step (NV_MAP_1M builds: nv_map.c; the transition build's
 * migration of the 512 KB map's NV: nv_migrate.c). After tl_common.h (drv_nv.h's types). */

/* main.c real_main(): after os_init(), before irq_enable() and app_init(), not after a deep
 * retention: nothing has read the NV yet. Decides whether the NV at 0x80000 is this firmware's,
 * and makes it so (the log, zigbee/nv_map_log.h). */
void telink_nv_map_init(void);

#if defined(MCU_FLASHER_DUMP) && defined(NVMIG_FROM_512K)
#define NVMAP_DEBUG    1
#else
#define NVMAP_DEBUG    0
#endif

/* nv_map.c, for nv_migrate.c */
extern nvmap_state_t g_nvmap_log;
void nvmap_halt(void) __attribute__((noreturn));
void nvmap_step(void);
uint8_t nvmap_erase_range(uint32_t from, uint32_t to, uint8_t skip_image);
uint8_t nvmap_log_append(uint8_t tag, uint16_t p);
void nvmap_done(uint8_t kind);
uint8_t nvmap_flag(uint8_t pending);
uint32_t nvmap_live(uint8_t old, uint8_t m);
uint8_t nvmap_entry_ok(const nv_info_idx_t *e, uint32_t sect, uint8_t old, uint8_t m);
uint8_t nvmap_payload_ok(const nv_info_idx_t *e);
uint8_t nvmap_has_entry(uint8_t old, uint8_t m);
void nvmap_fresh_or_recovered(void);

/* nv_migrate.c (NVMIG_FROM_512K): the transition build's part, once the log is open */
void nvmig_start(void);

#if NVMAP_DEBUG
extern uint16_t g_nvmap_fault;   /* the step nvmap_step() resets at (1..), 0 none */

/* hal/zigbee_network.c: the outgoing NWK frame counter now (the stack's RAM copy) */
uint32_t telink_nwk_frame_counter(void);

#endif

#endif
