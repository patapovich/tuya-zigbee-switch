#ifndef DEVICE_CONFIG_NVM_ITEMS_H_
#define DEVICE_CONFIG_NVM_ITEMS_H_

#define MAX_RELAYS                       6
#define MAX_SWITCHES                     5
#define MAX_COVER_SWITCHES               3
#define MAX_COVERS                       3

#define NV_ITEM_CURRENT_VERSION_IN_NV    1
#define NV_ITEM_DEVICE_CONFIG            2
#define NV_ITEM_BASIC_CLUSTER_DATA       3
// switch_idx and relay_idx below are zero indexes, e.g. first switch has
// switch_idx = 0
#define NV_ITEM_SWITCH_CLUSTER_DATA(switch_idx) \
        (NV_ITEM_BASIC_CLUSTER_DATA + 1 + switch_idx)
// The NV item ids below are frozen: a device updated over the air keeps its
// NV, so moving an id makes it read another item's data. The id layout was
// sized for 5 relays; relays beyond that get ids after the fixed block.
#define NV_LAYOUT_RELAYS    5
#define NV_ITEM_RELAY_CLUSTER_DATA(relay_idx)                            \
        ((relay_idx) < NV_LAYOUT_RELAYS                                  \
         ? (NV_ITEM_BASIC_CLUSTER_DATA + MAX_SWITCHES + 1 + (relay_idx)) \
         : (NV_ITEM_EXTRA_RELAY_CLUSTER_DATA + (relay_idx) - NV_LAYOUT_RELAYS))
#define NV_ITEM_COVER_SWITCH_CONFIG(cover_switch_idx) \
        (NV_ITEM_BASIC_CLUSTER_DATA + MAX_SWITCHES + NV_LAYOUT_RELAYS + 1 + cover_switch_idx)
#define NV_ITEM_COVER_CONFIG(cover_idx)                                                          \
        (NV_ITEM_BASIC_CLUSTER_DATA + MAX_SWITCHES + NV_LAYOUT_RELAYS + MAX_COVER_SWITCHES + 1 + \
         cover_idx)

// 3 + 5 (switches) + 5 (relays) + 3 (cover switches) + 3 (covers) = 19
// Adding room for future items, so starting from 32
#define NV_ITEM_DEVICE_TYPE                 32

#define NV_ITEM_MULTI_PRESS_RESET_COUNT     33
#define NV_ITEM_POLL_CONTROL_CONFIG         34
#define NV_ITEM_DP_CONFIG                   35
#define NV_ITEM_DEVICE_CONFIG_EXT           36
// Relays 6.. (MAX_RELAYS - NV_LAYOUT_RELAYS of them)
#define NV_ITEM_EXTRA_RELAY_CLUSTER_DATA    37
// Dimmer settings kept by the Zigbee side (OnLevel), one item per dimmer
// slot: 38..41. Frozen like the ids above; the extra relay block (37) must not
// grow into it (the NV id tests check that every id is unique).
#define NV_LAYOUT_DIMMERS    4
#define NV_ITEM_DIMMER_CLUSTER_DATA(dimmer_idx)            (38 + (dimmer_idx))
// Their DefaultMoveRate (Level Control), one byte per dimmer slot: 42..45.
#define NV_ITEM_DIMMER_MOVE_RATE(dimmer_idx)               (42 + (dimmer_idx))
// Their Level Control Options (ExecuteIfOff): 46..49.
#define NV_ITEM_DIMMER_LEVEL_OPTIONS(dimmer_idx)           (46 + (dimmer_idx))
// Their OnLevel of the wall switch (Level Control 0xff11): 50..53.
#define NV_ITEM_DIMMER_ON_LEVEL_LOCAL(dimmer_idx)          (50 + (dimmer_idx))
// Their brightness fade time (Level Control 0xff12, 2 bytes): 54..57.
#define NV_ITEM_DIMMER_BRIGHTNESS_FADE_TIME(dimmer_idx)    (54 + (dimmer_idx))

// SWD master (src/zigbee/mcu_flasher.c): an install armed for the next power-up.
#define NV_ITEM_MCU_FLASHER_JOB     58
// SWD master: the automatic install at power-up was used (once per module).
#define NV_ITEM_MCU_FLASHER_AUTO    59

/* The Scenes table of the dimmer endpoints (DIMMER_SCENES, src/zigbee/scene_cluster.c). */
#define NV_ITEM_SCENE_TABLE         60

/* The wall switch's bindings of a dimmer (DIMMER_BINDINGS: bind mode, double and triple press
 * actions, 3 bytes): 61..64. */
#define NV_ITEM_DIMMER_BIND(dimmer_idx)    (61 + (dimmer_idx))

/* Boards that carry an MCU image: the board default's SW token (two-wire install) added once
 * to a config stored before the default had it (config_nv.c). */
#define NV_ITEM_CONFIG_SWD_DEFAULT    65

/* Boards that carry an MCU image: the module's factory identity (zigbee/factory_identity.h). */
#define NV_ITEM_FACTORY_IDENTITY      66

/* Boards with the virtual MCU of the ZH-Z06 dimmers (hk_dimmer.c): its DPs and state. */
#define NV_ITEM_HK_DIMMER             67
#define NV_ITEM_HK_CUSTOM             68   /* its custom dimming curves */

/* A dimmer following another channel's wall switch (DIMMER_BINDINGS: which channel, its on and
 * off level, 3 bytes): 69..72. */
#define NV_ITEM_DIMMER_FOLLOW(dimmer_idx)    (69 + (dimmer_idx))

/* The ZH-Z06 dimmers' virtual MCU: its start boosts' level and fade. An item of its own, not a
 * layout 6 of NV_ITEM_HK_DIMMER: a build before it (a downgrade) reads its layout 5 item as
 * ever, which it would not find in a layout 6 one (hk_dimmer.c nv_load). */
#define NV_ITEM_HK_BOOST    73

/* Bound remotes like the wall switch (DIMMER_REMOTE_HOLD: Level Control 0xff13, 1 byte per dimmer
 * slot, the bits of zigbee/dimmer_remote_hold.h: the remote hold, the remote double tap): 74..77.
 * A build without it never writes them, so a unit that comes to a build with it (also through the
 * 1 MB map's transition, which copies the NV as it is) has none: both off. */
#define NV_ITEM_DIMMER_REMOTE_LOCAL(dimmer_idx)    (74 + (dimmer_idx))

#endif /* DEVICE_CONFIG_NVM_ITEMS_H_ */
