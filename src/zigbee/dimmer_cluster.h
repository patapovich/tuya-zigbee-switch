#ifndef _DIMMER_CLUSTER_H_
#define _DIMMER_CLUSTER_H_

#include "hal/zigbee.h"
#include "hal/tasks.h"

typedef struct {
    uint8_t              dimmer_idx;
    uint8_t              endpoint;
    uint8_t              startup_mode;
    uint8_t              onoff_dpid;
    uint8_t              level_dpid;
    uint8_t              switch_type_dpid;
    uint8_t              min_level_dpid;
    uint8_t              max_level_dpid;
    uint8_t              power_on_behavior_dpid;

    /* Own PY32 firmware only (the MCU answered the identity query), and the
     * HK builds' virtual MCU: its per-channel power-on DP, used instead of the
     * shared DP 14, and its wall switch gesture DP (1 single, 2 double,
     * 3 triple, 4 hold, 5 release, 6 press), reported as genMultistateInput
     * presentValue (sequence << 4 | gesture, so every gesture is a change). */
    uint8_t              own_power_on_dpid;
    uint8_t              action_dpid;

    /* Its transition time DP (160 / 161, from OPEN_DIMMER_TRANSITION_BUILD): the ms of the
     * change written right after it; transition_at: when a time other than 0 went out (0: none
     * that could still apply). */
    uint8_t              own_transition_dpid;
    uint32_t             transition_at;
    uint8_t              action_seq;
    uint16_t             action_state;

    /* genOnOff: onoff, startup, [countdown]; genLevelCtrl after them: current level, on
     * level, default move rate, options, on level local, brightness transition, [start-up
     * level] ([]: boards with an image and the HK builds only), {remote local} ({}:
     * DIMMER_REMOTE_HOLD builds only). */
#ifdef DIMMER_REMOTE_HOLD
    hal_zigbee_attribute attr_infos[11];
#else
    hal_zigbee_attribute attr_infos[10];
#endif
    hal_zigbee_attribute multistate_attr_infos[4];   // wall switch gestures (own MCU, HK)
#ifdef HK_DIMMER
    hal_zigbee_attribute ballast_attr_infos[7];      // ..., the start boost's level and fade (HK)
#else
    hal_zigbee_attribute ballast_attr_infos[5];      // min/max level, [start boost, lamp compensation, custom curve] (lightingBallastCfg)
#endif
#ifdef DIMMER_BINDINGS
    hal_zigbee_attribute switch_type_attr_infos[11]; // ..., bind mode, double / triple press action, follow (3)
#else
    hal_zigbee_attribute switch_type_attr_infos[5];  // switch type, [wall switch mode, fast press, long press from off, double tap] (genOnOffSwitchCfg)
#endif
    hal_zigbee_attribute identify_attr_infos[1];     // [IdentifyTime] (genIdentify)

    /* Open Dimmer from OPEN_DIMMER_FEATURES_BUILD (2.2.0), as its dump and the answers to our
     * writes tell (any other MCU: never written, they keep the values of "none"): the auto-off
     * countdown in s (DP 6 / 12; 0 again when the channel goes off), the wall switch mode
     * (162 / 163; input_mode_mcu: as the MCU said), the level after a power cut
     * (StartUpCurrentLevel, 164 / 165; startup_value: the MCU's value, 0 = the last level),
     * IdentifyTime (166 / 167, counted down here: the MCU does not report the end), the
     * start boost in ms (168 / 169) and the fast press (170 / 171, genOnOffSwitchCfg 0xff11:
     * in the detached mode a momentary switch's press is reported at once as gesture 6).
     * countdown_lost: the MCU restarted with a countdown running (it comes back on without
     * one): written again when its countdown is next reported 0 with the channel on. */
    uint32_t             countdown;
    uint32_t             countdown_end;  /* hal_millis() when it ends (countdown != 0) */
    uint8_t              countdown_lost;
    uint16_t             startup_value;

    /* The last StartUpCurrentLevel written and the MCU value that write leaves (0xFFFF:
     * none): shown as written while the MCU says that value (a minimum and a level 1 may be
     * the same value). */
    uint16_t             startup_expect;
    uint8_t              startup_written;
    uint16_t             identify_time;
    uint16_t             start_boost;
#ifdef HK_DIMMER
    /* The virtual MCU's own (DPs 182..185, lightingBallastCfg 0xff13 / 0xff14): the start
     * boost's level (% of the output min..max) and its fade down (ms), as its dump and answers
     * tell. */
    uint8_t              start_boost_level;
    uint16_t             start_boost_fade;
#endif

    /* Open Dimmer 2.2.8's lamp compensation (DP 172 / 173, lightingBallastCfg 0xff11), in
     * levels like the min and max: lamp_comp_mcu as the MCU last said (0xFF: it has not said it
     * in this contact: an older MCU, none; a write sends nothing then). */
    uint8_t              lamp_comp;
    uint8_t              lamp_comp_mcu;

    /* Open Dimmer 2.2.8's custom curve (lightingBallastCfg 0xff12, octet string: 17 little-endian
     * u16, 0..10000 at 0, 1/16 .. 1 of min..max; length 0: none). The MCU keeps it (saved with
     * its settings): shown as its dump and its answers tell (DPs 174 + 3 * channel .., three
     * parts, custom_mcu once all came: custom_parts), a write passed on in three parts. The
     * buffer takes any octet string: the SDK copies a written one without checking its length. */
    struct {
        uint8_t len;
        uint8_t data[255];
    }                    custom_curve;
    uint8_t              custom_mcu[36];
    uint8_t              custom_parts;
    uint8_t              input_mode;
    uint8_t              input_mode_mcu;
    uint8_t              fast_press;     /* DP 170 / 171: detached momentary press at once (6) */
    uint8_t              fast_press_mcu;

    /* Open Dimmer 2.2.8's DP 180 (both channels' switch options, bits set = off): dark_hold 1 a
     * long press from off rises from the min, 0 the light comes on at its level; double_full 1
     * a double tap takes it to full. _mcu as the MCU last said (0xFF: not said: an older MCU, or
     * since its restart), and only then written */
    uint8_t              dark_hold;
    uint8_t              dark_hold_mcu;
    uint8_t              double_full;
    uint8_t              double_full_mcu;
    uint8_t              startup_level;
    hal_task_t           identify_task;
    uint8_t              current_level;
    uint8_t              min_level;
    uint8_t              max_level;
    uint8_t              switch_type;
    uint8_t              on;

    /* ZCL OnLevel: the level the light comes on at, from the wall switch or
     * an On command. 0xFF (default) = wherever the MCU left it. Kept in NV
     * (NV_ITEM_DIMMER_CLUSTER_DATA); on_level_saved is the value stored
     * there, so only a real change is written. */
    uint8_t              on_level;

    /* The OnLevel of the wall switch (Level Control 0xff11, same values, NV-kept like it):
     * when set, a wall switch on goes there instead of to OnLevel; 0xFF (default): OnLevel.
     * Used with Open Dimmer from OPEN_DIMMER_FEATURES_BUILD and the HK builds' virtual MCU
     * only (kept for any MCU). */
    uint8_t              on_level_local;
    uint8_t              on_level_local_saved;

    /* The fade of a level change without a time while lit, as the time for the whole range
     * (Level Control 0xff12, 1/10 s, NV-kept; 0xFFFF: none, the MCU's own rate, 2 s for the
     * whole range), for Open Dimmer from OPEN_DIMMER_TRANSITION_BUILD and the HK builds'
     * virtual MCU. */
    uint16_t             brightness_fade_time;
    uint16_t             brightness_fade_time_saved;

    /* The last timed lit-to-lit move sent (MCU values from / to, its ms, when; fade_ms 0:
     * none running): where the light is during it, the "from" of the next change (a slider
     * drag sends one before the move ends). fade_pending: the level write that follows it.
     * (Not for the HK builds' virtual MCU: the module asks it, hk_dimmer_fading().) */
    uint16_t             fade_from;
    uint16_t             fade_to;
    uint16_t             fade_ms;
    uint32_t             fade_at;
    uint8_t              fade_pending;

    /* Level Control Options (bit 0 ExecuteIfOff), NV-kept. A level command without OnOff
     * while off, with ExecuteIfOff in effect, sets the level the light comes on at: Open
     * Dimmer keeps a level written while off; a stock MCU does not, so it is kept here
     * (current_level, pending_level) and written at the next on. */
    uint8_t              level_options;
    uint8_t              level_options_saved;
    uint8_t              pending_level;

    /* Set once the MCU has told us its on/off state, so its first report
     * after boot is not taken for a switch press. */
    uint8_t              state_known;
    uint8_t              on_level_saved;

    /* What the MCU uses: its own min/max brightness (Tuya 10..1000, 0 =
     * not known yet) and the last level value written to or reported by it. */
    uint16_t             mcu_min;
    uint16_t             mcu_max;
    uint32_t             level_value;

    /* Spread ZCL levels 1..254 over mcu_min..mcu_max (default). Cleared by
     * the DR config token for the stock behaviour (1..254 -> 10..1000, the
     * MCU clamps, so the ends of the slider do nothing). */
    uint8_t              scale_levels;

    /* Level ramp (ZCL Move / MoveWithOnOff): a step every DIMMER_RAMP_PERIOD_MS at the
     * command's rate in levels/s (move_acc: thousandths of a level left for the next step).
     * DefaultMoveRate is the rate of a Move with rate 0xFF (0xFF: the built-in one); kept in
     * NV like OnLevel (default_move_rate_saved). */
    hal_task_t           ramp_task;
    uint8_t              move_direction; /* 0 = down, 1 = up */
    uint8_t              move_active;    /* HK builds: 2 once the ramp has written a step */
    uint8_t              move_with_onoff;
    uint8_t              move_rate;
    uint16_t             move_acc;
    uint8_t              default_move_rate;
    uint8_t              default_move_rate_saved;

#ifdef DIMMER_REMOTE_HOLD
    /* Bound remotes like the wall switch (Level Control 0xff13, NV-kept: _saved as in NV), the
     * bits of zigbee/dimmer_remote_hold.h. The remote hold (DIMMER_REMOTE_HOLD_BIT): a network
     * Move goes the way the dimmer picks and stops at the minimum with the light on.
     * remote_hold_last: the way of the last such hold since the light came on
     * (DIMMER_REMOTE_HOLD_NONE, _UP, _DOWN), remote_hold_open: its Stop has not come yet,
     * remote_hold_start_at: hal_millis() of its Move, remote_hold_end_at: hal_millis() of its
     * end, never 0 (its Stop, or the end of the range before it; 0: running). The remote double
     * tap (DIMMER_REMOTE_TAP_BIT): remote_tap the window (DIMMER_REMOTE_TAP_NONE, _OFF: the off
     * of a Toggle waits for remote_tap_task, _ON: a Toggle switched the light on),
     * remote_tap_at: hal_millis() of that Toggle. */
    uint8_t              remote_local;
    uint8_t              remote_local_saved;
    uint8_t              remote_hold_last;
    uint8_t              remote_hold_open;
    uint8_t              remote_tap;
    uint32_t             remote_hold_start_at;
    uint32_t             remote_hold_end_at;
    uint32_t             remote_tap_at;
    hal_task_t           remote_tap_task;
#endif

    /* The MCU fades towards a written level and reports where it is on the
     * way. While a fade we started is running, those reports are kept aside
     * instead of overwriting current_level. */
    hal_task_t           holdoff_task;
    uint8_t              level_holdoff;
    uint32_t             off_at;      /* hal_millis() | 1 of the MCU's own last off (0: none) */
    uint8_t              has_held_report;
    uint32_t             held_report_value;
    uint32_t             last_written_value;

    /* A wall switch hold of Open Dimmer in progress (its HOLD gesture, normal mode: the finger
     * dims the light); hold_at: hal_millis() of that gesture or of its last level report. */
    uint8_t              hold;
    uint32_t             hold_at;

#ifdef DIMMER_BINDINGS
    /* Its wall switch's own endpoint (dimmer_cluster_add_switch_endpoint; 0: none), for the
     * lights bound to it; bind_hold_down: its next hold (detached mode) dims down. Following
     * a wall switch hold (normal mode): bind_dir the Move they have (0 none, 1 up, 2 down),
     * bind_reports its level reports so far (0: no hold, at most 2), bind_rate the levels/s
     * of the last Move or measured (0: none yet), bind_after_on: switched on by the wall
     * switch and no level since, bind_time the ms of the last report or of that on,
     * bind_task the hold's end (no report for a while). */
    uint8_t              bind_endpoint;
    uint8_t              bind_hold_down;
    uint8_t              bind_dir;
    uint8_t              bind_reports;
    uint8_t              bind_rate;
    uint8_t              bind_after_on;
    uint32_t             bind_time;
    hal_task_t           bind_task;

    /* Kept in NV (NV_ITEM_DIMMER_BIND): bind mode (DIMMER_BIND_*), double and triple press
     * action (DIMMER_ACT_*). */
    uint8_t              bind_cfg[3];

    /* Kept in NV (NV_ITEM_DIMMER_FOLLOW): the channel follows another channel's wall switch
     * (0: none, else that channel's dimmer_idx + 1), the level it goes to at that wall
     * switch's on, the level at its off (0: off). */
    uint8_t              follow_cfg[3];
    uint8_t              follow_saved[3]; /* as in NV: only a change is written */
#endif
} zigbee_dimmer_cluster;

void dimmer_cluster_add_to_endpoint(zigbee_dimmer_cluster *cluster,
                                    hal_zigbee_endpoint *endpoint);

/** The MCU (re)starts or makes contact again: what only lived in it is gone (an identify
 *  blink) or to be written again (a countdown). */
/* The multi-press reset count changed: to Open Dimmer, which counts its wall switch presses
 * (DP 181, from 2.2.8), if it has said it has them since its start. */
void dimmer_cluster_reset_presses_changed(void);
void dimmer_cluster_mcu_restarted(void);


// Returns HAL_ZIGBEE_CMD_SKIPPED-equivalent behavior: no-op if this endpoint
// has no registered dimmer cluster (e.g. the write targeted a relay endpoint
// sharing the same ZCL_CLUSTER_ON_OFF cluster id). Attribute ids repeat across
// clusters (OnLevel and the ballast max are both 0x0011, OnOff and the switch
// type both 0x0000), so the cluster id picks the attribute.
void dimmer_cluster_callback_attr_write_trampoline(uint8_t endpoint,
                                                   uint16_t cluster_id,
                                                   uint16_t attribute_id);

#ifdef DIMMER_BINDINGS

/** The endpoint of the dimmer's wall switch: On/Off and Level Control clients, for bindings of
 *  other lights to it (Dimmer Switch). */
void dimmer_cluster_add_switch_endpoint(zigbee_dimmer_cluster *cluster,
                                        hal_zigbee_endpoint *endpoint);

#endif

#ifdef DIMMER_SCENES

/** For Store Scene: the endpoint's state as scene flags (scene_cluster.h; the level only when
 *  one is known) and level. */
void dimmer_cluster_scene_state(uint8_t endpoint, uint8_t *flags, uint8_t *level);

/** Recall Scene: flags and level as stored, transition in 1/10 s (0xFFFF: the fade settings). */
void dimmer_cluster_scene_recall(uint8_t endpoint, uint8_t flags, uint8_t level,
                                 uint16_t transition);

#endif

#endif
