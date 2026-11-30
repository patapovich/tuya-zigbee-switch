#ifndef ZIGBEE_CONSTS_H_
#define ZIGBEE_CONSTS_H_


#define ZCL_HA_PROFILE    0x0104

// Clusters

#define ZCL_CLUSTER_BASIC                      0
#define ZCL_CLUSTER_POWER_CFG                  1
#define ZCL_CLUSTER_IDENTIFY                   3
#define ZCL_CLUSTER_ON_OFF                     6
#define ZCL_CLUSTER_ON_OFF_SWITCH_CONFIG       7
#define ZCL_CLUSTER_MULTISTATE_INPUT_BASIC     0x0012
#define ZCL_CLUSTER_LEVEL_CONTROL              0x0008
#define ZCL_CLUSTER_GROUPS                     0x0004
#define ZCL_CLUSTER_SCENES                     0x0005
#define ZCL_CLUSTER_OTA_BOOTLOAD               0x0019
#define ZCL_CLUSTER_WINDOW_COVERING            0x0102
#define ZCL_CLUSTER_COVER_SWITCH_CONFIG        0xFC01
#define ZCL_CLUSTER_LIGHTING_BALLAST_CONFIG    0x0301

// Device ids (HA profile)

#define ZCL_HA_DEVICE_ID_DIMMABLE_LIGHT    0x0101
#define ZCL_HA_DEVICE_ID_DIMMER_SWITCH     0x0104


// Attributes

// Global

#define ZCL_ATTR_GLOBAL_CLUSTER_REVISION    0xFFFD

// Basic cluster

#define ZCL_ATTR_BASIC_ZCL_VER              0x0000
#define ZCL_ATTR_BASIC_APP_VER              0x0001
#define ZCL_ATTR_BASIC_STACK_VER            0x0002
#define ZCL_ATTR_BASIC_HW_VER               0x0003
#define ZCL_ATTR_BASIC_MFR_NAME             0x0004
#define ZCL_ATTR_BASIC_MODEL_ID             0x0005
#define ZCL_ATTR_BASIC_DATE_CODE            0x0006
#define ZCL_ATTR_BASIC_POWER_SOURCE         0x0007
#define ZCL_ATTR_BASIC_LOC_DESC             0x0010
#define ZCL_ATTR_BASIC_PHY_ENV              0x0011
#define ZCL_ATTR_BASIC_DEV_ENABLED          0x0012
#define ZCL_ATTR_BASIC_ALARM_MASK           0x0013
#define ZCL_ATTR_BASIC_DISABLE_LOCAL_CFG    0x0014
#define ZCL_ATTR_BASIC_SW_BUILD_ID          0x4000

/* genTime, so the coordinator can give the device a real clock. */

#define ZCL_ATTR_BASIC_DEVICE_CONFIG              0xff00
#define ZCL_ATTR_BASIC_DP_CONFIG                  0xff11
#define ZCL_ATTR_BASIC_MCU_VERSION                0xff12
#define ZCL_ATTR_BASIC_DEVICE_CONFIG_EXT          0xff16
// Secondary MCU link diagnostics (see zigbee/tuya_mcu_diag.h)
#define ZCL_ATTR_BASIC_MCU_DIAG_COUNTERS          0xff40
#define ZCL_ATTR_BASIC_MCU_DIAG_LOG_FIRST         0xff41
#define TUYA_MCU_DIAG_LOG_PAGES                   5      // 0xff41..0xff45
#define ZCL_ATTR_BASIC_MCU_DIAG_CONTROL           0xff4f
#define ZCL_ATTR_BASIC_MCU_FLASHER_STATUS         0xff50 /* SW token only (mcu_flasher.c) */
#define ZCL_ATTR_BASIC_MCU_FLASHER_CONTROL        0xff51
#define ZCL_ATTR_BASIC_MCU_FLASHER_CONFIRM        0xff52
#define ZCL_ATTR_BASIC_MCU_FLASHER_DUMP_ADDR      0xff53 /* dump job: the address to read */
#define ZCL_ATTR_BASIC_MCU_FLASHER_DUMP_DATA      0xff54 /* dump job: what is there */
#define ZCL_ATTR_BASIC_STOCK_NV                   0xff55 /* the start-up's look at the factory NV (W4c) */
#define ZCL_ATTR_BASIC_STOCK_NV_LOG_PAGE_NO       0xff56 /* debug builds: the W4c log page to read */
#define ZCL_ATTR_BASIC_STOCK_NV_LOG_PAGE          0xff57 /* debug builds: that page */
#define ZCL_ATTR_BASIC_FACTORY_IDENTITY           0xff59 /* the factory name and MCU version (zigbee/factory_identity.h) */
#define ZCL_ATTR_BASIC_STOCK_NV_WIPE              0xff58 /* debug builds: 0xA5..0xA8 empty the own network NV and restart 500 ms on, unless another restart comes first (stock_nv.h) */
/* 0xff5a, 0xff5b are taken on another branch (router diagnostics): not here. */
#define ZCL_ATTR_BASIC_RESTART_EXCEPTION          0xff5c /* the stack exception that last restarted the module since its power-up, 0: none (telink/hal/zigbee_network.c) */
#define ZCL_ATTR_BASIC_NWK_SECURITY               0xff5d /* the module's own NWK commands secured or not (zigbee/nwk_sec.h) */
#define ZCL_ATTR_BASIC_NWK_SEC_TEST               0xff5e /* debug builds: 0xA1..0xA3 clear that on purpose */
// Open Dimmer health report and build (see zigbee/tuya_mcu_ota.h)
#define ZCL_ATTR_BASIC_MCU_HEALTH                 0xff48
#define ZCL_ATTR_BASIC_MCU_BUILD                  0xff5f /* the build Open Dimmer said in its identity answer */
#define ZCL_ATTR_BASIC_NV_MAP                     0xff60 /* the 1 MB flash map's start-up (zigbee/nv_map_log.h) */
#define ZCL_ATTR_BASIC_NV_MAP_REARM               0xff61 /* debug transition builds: run the migration again (nv_map_log.h) */
#define ZCL_ATTR_BASIC_DOWNLINK_HINT_BENCH        0xff62 /* debug router builds with the downlink hint: a black hole for one address (zigbee/downlink_hint.h) */
#define ZCL_ATTR_BASIC_STATUS_LED_STATE           0xff01
#define ZCL_ATTR_BASIC_MULTI_PRESS_RESET_COUNT    0xff02

// Power Configuration cluster

#define ZCL_ATTR_POWER_CFG_BATTERY_VOLTAGE       0x0020
#define ZCL_ATTR_POWER_CFG_BATTERY_PERCENTAGE    0x0021

// Power source values
#define POWER_SOURCE_UNKNOWN                     0x00
#define POWER_SOURCE_MAINS_1_PHASE               0x01
#define POWER_SOURCE_BATTERY                     0x03
#define POWER_SOURCE_DC                          0x04

// OnOff cluster

#define ZCL_ATTR_ONOFF                    0x0000
#define ZCL_ATTR_ONOFF_ON_TIME            0x4001
#define ZCL_ATTR_START_UP_ONOFF           0x4003

#define ZCL_ATTR_ONOFF_INDICATOR_MODE     0xff01
#define ZCL_ATTR_ONOFF_INDICATOR_STATE    0xff02
#define ZCL_ATTR_ONOFF_COUNTDOWN          0xff10 /* dimmer: auto-off s (Open Dimmer) */

// OnOff configuration cluster

#define ZCL_ATTR_ONOFF_CONFIGURATION_SWITCH_TYPE               0x0000
#define ZCL_ATTR_ONOFF_CONFIGURATION_SWITCH_ACTIONS            0x0010
#define ZCL_ATTR_ONOFF_CONFIGURATION_SWITCH_MODE               0xff00
#define ZCL_ATTR_ONOFF_CONFIGURATION_SWITCH_RELAY_MODE         0xff01
#define ZCL_ATTR_ONOFF_CONFIGURATION_SWITCH_RELAY_INDEX        0xff02
#define ZCL_ATTR_ONOFF_CONFIGURATION_SWITCH_LONG_PRESS_DUR     0xff03
#define ZCL_ATTR_ONOFF_CONFIGURATION_SWITCH_LEVEL_MOVE_RATE    0xff04
#define ZCL_ATTR_ONOFF_CONFIGURATION_SWITCH_BINDING_MODE       0xff05
#define ZCL_ATTR_ONOFF_CONFIGURATION_DIMMER_INPUT_MODE         0xff10 /* dimmer: wall switch mode */
#define ZCL_ATTR_ONOFF_CONFIGURATION_DIMMER_FAST_PRESS         0xff11 /* dimmer: fast press */
#define ZCL_ATTR_ONOFF_CONFIGURATION_DIMMER_BIND_MODE          0xff12 /* dimmer: its bindings */
#define ZCL_ATTR_ONOFF_CONFIGURATION_DIMMER_DOUBLE_ACTION      0xff13 /* dimmer: double press */
#define ZCL_ATTR_ONOFF_CONFIGURATION_DIMMER_TRIPLE_ACTION      0xff14 /* dimmer: triple press */
#define ZCL_ATTR_ONOFF_CONFIGURATION_DIMMER_DOUBLE_FULL        0xff16 /* dimmer: a double tap to full
                                                                       * (Open Dimmer 2.2.8) */
#define ZCL_ATTR_ONOFF_CONFIGURATION_DIMMER_DARK_HOLD          0xff15 /* dimmer: a long press from off rises
                                                                       * from the min (Open Dimmer 2.2.8) */
#define ZCL_ATTR_ONOFF_CONFIGURATION_DIMMER_FOLLOW             0xff17 /* dimmer: follows another channel's
                                                                       * wall switch (0 none, its index + 1) */
#define ZCL_ATTR_ONOFF_CONFIGURATION_DIMMER_FOLLOW_ON          0xff18 /* dimmer: its level at that on */
#define ZCL_ATTR_ONOFF_CONFIGURATION_DIMMER_FOLLOW_OFF         0xff19 /* dimmer: its level at that off (0: off) */


// Multistate cluster

#define ZCL_ATTR_MULTISTATE_INPUT_NUMBER_OF_STATES    0x004A
#define ZCL_ATTR_MULTISTATE_INPUT_OUT_OF_SERVICE      0x0051
#define ZCL_ATTR_MULTISTATE_INPUT_PRESENT_VALUE       0x0055
#define ZCL_ATTR_MULTISTATE_INPUT_STATUS_FLAGS        0x006F


// Groups cluster

#define ZCL_ATTR_GROUP_NAME_SUPPORT                                  0x0000

// Scenes cluster attributes and commands (requests and their responses share the ids)
#define ZCL_ATTR_SCENE_COUNT                                         0x0000
#define ZCL_ATTR_SCENE_CURRENT_SCENE                                 0x0001
#define ZCL_ATTR_SCENE_CURRENT_GROUP                                 0x0002
#define ZCL_ATTR_SCENE_SCENE_VALID                                   0x0003
#define ZCL_ATTR_SCENE_NAME_SUPPORT                                  0x0004
#define ZCL_CMD_SCENE_ADD                                            0x00
#define ZCL_CMD_SCENE_VIEW                                           0x01
#define ZCL_CMD_SCENE_REMOVE                                         0x02
#define ZCL_CMD_SCENE_REMOVE_ALL                                     0x03
#define ZCL_CMD_SCENE_STORE                                          0x04
#define ZCL_CMD_SCENE_RECALL                                         0x05
#define ZCL_CMD_SCENE_GET_MEMBERSHIP                                 0x06
#define ZCL_CMD_SCENE_ENHANCED_ADD                                   0x40
#define ZCL_CMD_SCENE_ENHANCED_VIEW                                  0x41
#define ZCL_STATUS_SUCCESS                                           0x00
#define ZCL_STATUS_INVALID_FIELD                                     0x85
#define ZCL_STATUS_INSUFFICIENT_SPACE                                0x89
#define ZCL_STATUS_NOT_FOUND                                         0x8B

// Level Control cluster
#define ZCL_ATTR_LEVEL_CURRENT_LEVEL                                 0x0000
#define ZCL_ATTR_LEVEL_ON_LEVEL                                      0x0011
#define ZCL_ATTR_LEVEL_OPTIONS                                       0x000F
#define ZCL_ATTR_LEVEL_DEFAULT_MOVE_RATE                             0x0014
#define ZCL_ATTR_LEVEL_ON_LEVEL_LOCAL                                0xff11 /* dimmer: OnLevel of the wall switch */
#define ZCL_ATTR_LEVEL_BRIGHTNESS_FADE_TIME                          0xff12 /* dimmer: whole-range fade, 1/10 s */
#define ZCL_ATTR_LEVEL_REMOTE_LOCAL                                  0xff13 /* dimmer: bound remotes like the wall switch (bits) */
#define ZCL_ATTR_LEVEL_START_UP_CURRENT_LEVEL                        0x4000

// Identify cluster
#define ZCL_ATTR_IDENTIFY_TIME                                       0x0000

// WindowCovering cluster
#define ZCL_ATTR_WINDOW_COVERING_TYPE                                0x0000
#define ZCL_ATTR_WINDOW_COVERING_CURRENT_POSITION_LIFT_PERCENTAGE    0x0008
#define ZCL_ATTR_WINDOW_COVERING_MOVING                              0xff00
#define ZCL_ATTR_WINDOW_COVERING_MOTOR_REVERSAL                      0xff01
#define ZCL_ATTR_WINDOW_COVERING_OPEN_TIME                           0xff02
#define ZCL_ATTR_WINDOW_COVERING_CLOSE_TIME                          0xff03
#define ZCL_ATTR_WINDOW_COVERING_OPEN_DEADZONE                       0xff04
#define ZCL_ATTR_WINDOW_COVERING_CLOSED_DEADZONE                     0xff05

// Cover Switch Configuration cluster
#define ZCL_ATTR_COVER_SWITCH_CONFIG_SWITCH_TYPE                     0x0000
#define ZCL_ATTR_COVER_SWITCH_CONFIG_COVER_INDEX                     0x0001
#define ZCL_ATTR_COVER_SWITCH_CONFIG_REVERSAL                        0x0002
#define ZCL_ATTR_COVER_SWITCH_CONFIG_LOCAL_MODE                      0x0003
#define ZCL_ATTR_COVER_SWITCH_CONFIG_BINDED_MODE                     0x0004
#define ZCL_ATTR_COVER_SWITCH_CONFIG_LONG_PRESS_DUR                  0x0005

// Lighting ballast configuration cluster (standard, 0x0301)
#define ZCL_ATTR_BALLAST_MIN_LEVEL                                   0x0010
#define ZCL_ATTR_BALLAST_MAX_LEVEL                                   0x0011
#define ZCL_ATTR_BALLAST_START_BOOST                                 0xff10 /* ms (Open Dimmer) */
#define ZCL_ATTR_BALLAST_LAMP_COMP                                   0xff11 /* levels (Open Dimmer 2.2.8) */
#define ZCL_ATTR_BALLAST_CUSTOM_CURVE                                0xff12 /* 17 u16 (Open Dimmer 2.2.8) */
#define ZCL_ATTR_BALLAST_START_BOOST_LEVEL                           0xff13 /* % (HK builds) */
#define ZCL_ATTR_BALLAST_START_BOOST_FADE                            0xff14 /* ms (HK builds) */

// Poll Control cluster
#define ZCL_CLUSTER_POLL_CONTROL                                     0x0020

// Poll Control attributes
#define ZCL_ATTR_POLL_CTRL_CHECK_IN_INTERVAL                         0x0000
#define ZCL_ATTR_POLL_CTRL_LONG_POLL_INTERVAL                        0x0001
#define ZCL_ATTR_POLL_CTRL_SHORT_POLL_INTERVAL                       0x0002
#define ZCL_ATTR_POLL_CTRL_FAST_POLL_TIMEOUT                         0x0003

// OTA cluster

#define ZCL_ATTR_OTA_UPGRADE_SERVER_ID                  0x0000
#define ZCL_ATTR_OTA_FILE_OFFSET                        0x0001
#define ZCL_ATTR_OTA_CURRENT_FILE_VERSION               0x0002
#define ZCL_ATTR_OTA_CURRENT_ZIGBEE_STACK_VERSION       0x0003
#define ZCL_ATTR_OTA_DOWNLOADED_FILE_VERSION            0x0004
#define ZCL_ATTR_OTA_DOWNLOADED_ZIGBEE_STACK_VERSION    0x0005
#define ZCL_ATTR_OTA_IMAGE_UPGRADE_STATUS               0x0006
#define ZCL_ATTR_OTA_MANUFACTURER_ID                    0x0007
#define ZCL_ATTR_OTA_IMAGE_TYPE_ID                      0x0008
#define ZCL_ATTR_OTA_MINIMUM_BLOCK_PERIOD               0x0009
#define ZCL_ATTR_OTA_IMAGE_STAMP                        0x000A

// Attr values

// OnOff cluster

#define ZCL_START_UP_ONOFF_SET_ONOFF_TO_OFF         0x00
#define ZCL_START_UP_ONOFF_SET_ONOFF_TO_ON          0x01
#define ZCL_START_UP_ONOFF_SET_ONOFF_TOGGLE         0x02
#define ZCL_START_UP_ONOFF_SET_ONOFF_TO_PREVIOUS    0xFF

#define ZCL_ONOFF_INDICATOR_MODE_SAME               0x00
#define ZCL_ONOFF_INDICATOR_MODE_OPPOSITE           0x01
#define ZCL_ONOFF_INDICATOR_MODE_MANUAL             0x02

// OnOff configuration cluster

#define ZCL_ONOFF_CONFIGURATION_SWITCH_TYPE_TOGGLE                     0x00
#define ZCL_ONOFF_CONFIGURATION_SWITCH_TYPE_MOMENTARY                  0x01
#define ZCL_ONOFF_CONFIGURATION_SWITCH_TYPE_MOMENTARY_NC               0x02

#define ZCL_ONOFF_CONFIGURATION_SWITCH_ACTION_ONOFF                    0x00
#define ZCL_ONOFF_CONFIGURATION_SWITCH_ACTION_OFFON                    0x01
#define ZCL_ONOFF_CONFIGURATION_SWITCH_ACTION_TOGGLE_SIMPLE            0x02
#define ZCL_ONOFF_CONFIGURATION_SWITCH_ACTION_TOGGLE_SMART_SYNC        0x03
#define ZCL_ONOFF_CONFIGURATION_SWITCH_ACTION_TOGGLE_SMART_OPPOSITE    0x04

#define ZCL_ONOFF_CONFIGURATION_RELAY_MODE_DETACHED                    0x00
#define ZCL_ONOFF_CONFIGURATION_RELAY_MODE_RISE                        0x01
#define ZCL_ONOFF_CONFIGURATION_RELAY_MODE_LONG                        0x02
#define ZCL_ONOFF_CONFIGURATION_RELAY_MODE_SHORT                       0x03

#define ZCL_ONOFF_CONFIGURATION_BINDED_MODE_RISE                       0x01
#define ZCL_ONOFF_CONFIGURATION_BINDED_MODE_LONG                       0x02
#define ZCL_ONOFF_CONFIGURATION_BINDED_MODE_SHORT                      0x03


// Level cluster

#define ZCL_LEVEL_MOVE_UP      0x00
#define ZCL_LEVEL_MOVE_DOWN    0x01

// StartUpCurrentLevel values besides a level

#define ZCL_START_UP_CURRENT_LEVEL_MINIMUM     0x00
#define ZCL_START_UP_CURRENT_LEVEL_PREVIOUS    0xFF

// Options bits

#define ZCL_LEVEL_OPTIONS_EXECUTE_IF_OFF    0x01

// WindowCovering cluster

#define ZCL_ATTR_WINDOW_COVERING_MOVING_STOPPED    0x00
#define ZCL_ATTR_WINDOW_COVERING_MOVING_OPENING    0x01
#define ZCL_ATTR_WINDOW_COVERING_MOVING_CLOSING    0x02

// Cover Switch Configuration cluster

#define ZCL_COVER_SWITCH_TYPE_TOGGLE         0x00
#define ZCL_COVER_SWITCH_TYPE_MOMENTARY      0x01

#define ZCL_COVER_SWITCH_MODE_IMMEDIATE      0x00
#define ZCL_COVER_SWITCH_MODE_SHORT_PRESS    0x01
#define ZCL_COVER_SWITCH_MODE_LONG_PRESS     0x02
#define ZCL_COVER_SWITCH_MODE_HYBRID         0x03

// Commands

// OnOff Cluster

#define ZCL_CMD_ONOFF_OFF                      0x00
#define ZCL_CMD_ONOFF_ON                       0x01
#define ZCL_CMD_ONOFF_TOGGLE                   0x02
#define ZCL_CMD_OFF_WITH_EFFECT                0x40
#define ZCL_CMD_ON_WITH_RECALL_GLOBAL_SCENE    0x41
#define ZCL_CMD_ON_WITH_TIMED_OFF              0x42

// Identify Cluster

#define ZCL_CMD_IDENTIFY    0x00

// Level Cluster

#define ZCL_CMD_LEVEL_MOVE_TO_LEVEL                0x00
#define ZCL_CMD_LEVEL_MOVE                         0x01
#define ZCL_CMD_LEVEL_STEP                         0x02
#define ZCL_CMD_LEVEL_STOP                         0x03
#define ZCL_CMD_LEVEL_MOVE_TO_LEVEL_WITH_ON_OFF    0x04
#define ZCL_CMD_LEVEL_MOVE_WITH_ON_OFF             0x05
#define ZCL_CMD_LEVEL_STEP_WITH_ON_OFF             0x06
#define ZCL_CMD_LEVEL_STOP_WITH_ON_OFF             0x07

// WindowCovering Cluster

#define ZCL_CMD_WINDOW_COVERING_UP_OPEN                  0x00
#define ZCL_CMD_WINDOW_COVERING_DOWN_CLOSE               0x01
#define ZCL_CMD_WINDOW_COVERING_STOP                     0x02
#define ZCL_CMD_WINDOW_COVERING_GO_TO_LIFT_PERCENTAGE    0x05

// OTA Cluster

#define ZCL_CMD_OTA_IMAGE_NOTIFY                           0x00
#define ZCL_CMD_OTA_QUERY_NEXT_IMAGE_REQUEST               0x01
#define ZCL_CMD_OTA_QUERY_NEXT_IMAGE_RESPONSE              0x02
#define ZCL_CMD_OTA_IMAGE_BLOCK_REQUEST                    0x03
#define ZCL_CMD_OTA_IMAGE_PAGE_REQUEST                     0x04
#define ZCL_CMD_OTA_IMAGE_BLOCK_RESPONSE                   0x05
#define ZCL_CMD_OTA_UPGRADE_END_REQUEST                    0x06
#define ZCL_CMD_OTA_UPGRADE_END_RESPONSE                   0x07
#define ZCL_CMD_OTA_QUERY_DEVICE_SPECIFIC_FILE_REQUEST     0x08
#define ZCL_CMD_OTA_QUERY_DEVICE_SPECIFIC_FILE_RESPONSE    0x09

// Poll Control Cluster (client -> server)
#define ZCL_CMD_POLL_CTRL_CHECK_IN_RSP                     0x00
#define ZCL_CMD_POLL_CTRL_FAST_POLL_STOP                   0x01
#define ZCL_CMD_POLL_CTRL_SET_LONG_POLL_INTERVAL           0x02
#define ZCL_CMD_POLL_CTRL_SET_SHORT_POLL_INTERVAL          0x03

// Poll Control Cluster (server -> client)
#define ZCL_CMD_POLL_CTRL_CHECK_IN                         0x00

// Data types

#define ZCL_DATA_TYPE_NO_DATA            0x00
#define ZCL_DATA_TYPE_DATA8              0x08
#define ZCL_DATA_TYPE_DATA16             0x09
#define ZCL_DATA_TYPE_DATA24             0x0a
#define ZCL_DATA_TYPE_DATA32             0x0b
#define ZCL_DATA_TYPE_DATA40             0x0c
#define ZCL_DATA_TYPE_DATA48             0x0d
#define ZCL_DATA_TYPE_DATA56             0x0e
#define ZCL_DATA_TYPE_DATA64             0x0f
#define ZCL_DATA_TYPE_BOOLEAN            0x10
#define ZCL_DATA_TYPE_BITMAP8            0x18
#define ZCL_DATA_TYPE_BITMAP16           0x19
#define ZCL_DATA_TYPE_BITMAP24           0x1a
#define ZCL_DATA_TYPE_BITMAP32           0x1b
#define ZCL_DATA_TYPE_BITMAP40           0x1c
#define ZCL_DATA_TYPE_BITMAP48           0x1d
#define ZCL_DATA_TYPE_BITMAP56           0x1e
#define ZCL_DATA_TYPE_BITMAP64           0x1f
#define ZCL_DATA_TYPE_UINT8              0x20
#define ZCL_DATA_TYPE_UINT16             0x21
#define ZCL_DATA_TYPE_UINT24             0x22
#define ZCL_DATA_TYPE_UINT32             0x23
#define ZCL_DATA_TYPE_UINT40             0x24
#define ZCL_DATA_TYPE_UINT48             0x25
#define ZCL_DATA_TYPE_UINT56             0x26
#define ZCL_DATA_TYPE_UINT64             0x27
#define ZCL_DATA_TYPE_INT8               0x28
#define ZCL_DATA_TYPE_INT16              0x29
#define ZCL_DATA_TYPE_INT24              0x2a
#define ZCL_DATA_TYPE_INT32              0x2b
#define ZCL_DATA_TYPE_INT40              0x2c
#define ZCL_DATA_TYPE_INT48              0x2d
#define ZCL_DATA_TYPE_INT56              0x2e
#define ZCL_DATA_TYPE_INT64              0x2f
#define ZCL_DATA_TYPE_ENUM8              0x30
#define ZCL_DATA_TYPE_ENUM16             0x31
#define ZCL_DATA_TYPE_SEMI_PREC          0x38
#define ZCL_DATA_TYPE_SINGLE_PREC        0x39
#define ZCL_DATA_TYPE_DOUBLE_PREC        0x3a
#define ZCL_DATA_TYPE_OCTET_STR          0x41
#define ZCL_DATA_TYPE_CHAR_STR           0x42
#define ZCL_DATA_TYPE_LONG_OCTET_STR     0x43
#define ZCL_DATA_TYPE_LONG_CHAR_STR      0x44
#define ZCL_DATA_TYPE_ARRAY              0x48
#define ZCL_DATA_TYPE_STRUCT             0x4c
#define ZCL_DATA_TYPE_SET                0x50
#define ZCL_DATA_TYPE_BAG                0x51
#define ZCL_DATA_TYPE_TOD                0xe0
#define ZCL_DATA_TYPE_DATE               0xe1
#define ZCL_DATA_TYPE_UTC                0xe2
#define ZCL_DATA_TYPE_CLUSTER_ID         0xe8
#define ZCL_DATA_TYPE_ATTR_ID            0xe9
#define ZCL_DATA_TYPE_BAC_OID            0xea
#define ZCL_DATA_TYPE_IEEE_ADDR          0xf0
#define ZCL_DATA_TYPE_128_BIT_SEC_KEY    0xf1
#define ZCL_DATA_TYPE_UNKNOWN            0xff



#endif /* ZIGBEE_CONSTS_H_ */
