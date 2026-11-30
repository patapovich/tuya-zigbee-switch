#include "basic_cluster.h"
#include "base_components/network_indicator.h"
#include "build_date.h"
#include "cluster_common.h"
#include "dp_attr.h"
#include "dimmer_cluster.h"
#include "tuya_mcu_app.h"
#include "tuya_mcu_diag.h"
#include "tuya_mcu_ota.h"
#include "consts.h"
#include "device_config/config_nv.h"
#include "device_config/config_parser.h"
#include "device_config/device_params_nv.h"
#include "device_config/nvm_items.h"
#include "device_config/reset.h"
#include "hal/nvm.h"
#include "hal/system.h"
#include "hal/tasks.h"
#include <stddef.h>
#if defined(SECONDARY_MCU_IMAGE) && !defined(NO_MCU_FLASHER)
#include "zigbee/mcu_flasher.h"
#endif
#ifdef BASIC_STOCK_NV
#include "zigbee/factory_identity.h"
#include "zigbee/stock_nv.h"
#endif
#ifdef BASIC_NWK_SEC
#include "zigbee/nwk_sec.h"
#endif
#if BASIC_DOWNLINK_HINT_ATTRS
#include "zigbee/downlink_hint.h"
#endif
#ifdef NV_MAP_1M
#include "zigbee/nv_map_log.h"
#endif

#ifdef HAL_SILABS
#include "silabs_config.h"
#endif

const uint8_t zclVersion   = 0x03;
const uint8_t appVersion   = 0x03;
const uint8_t stackVersion = 0x02;
const uint8_t hwVersion    = 0x00;

// Power source - set at runtime based on battery config
uint8_t powerSource = POWER_SOURCE_MAINS_1_PHASE; // 0x01 default

const uint16_t cluster_revision = 0x01;
DEF_STR(STRINGIFY_VALUE(VERSION_STR), swBuildId);
extern network_indicator_t network_indicator;

void basic_cluster_store_attrs_to_nv();
void basic_cluster_load_attrs_from_nv();

void basic_cluster_callback_attr_write_trampoline(uint16_t attribute_id) {
    basic_cluster_store_attrs_to_nv();
    if (attribute_id == ZCL_ATTR_BASIC_DEVICE_CONFIG) {
        device_config_str.data[device_config_str.size] =
            0;              // NULL terminate the string
        device_config_write_to_nv();
        schedule_reboot(0); // Use default delay
    }
    if (attribute_id == ZCL_ATTR_BASIC_STATUS_LED_STATE) {
        network_indicator_from_manual_state(&network_indicator);
    }
    if (attribute_id == ZCL_ATTR_BASIC_MULTI_PRESS_RESET_COUNT) {
        device_params_set_multi_press_reset_count(g_multi_press_reset_count);
        dimmer_cluster_reset_presses_changed();   /* Open Dimmer counts wall switch presses */
    }
    if (attribute_id == ZCL_ATTR_BASIC_DP_CONFIG) {
        dp_config_str.data[dp_config_str.size] = 0; // NULL terminate the string
        dp_config_write_to_nv();
        schedule_reboot(0);
    }
    if (attribute_id == ZCL_ATTR_BASIC_DEVICE_CONFIG_EXT) {
        device_config_ext_str.data[device_config_ext_str.size] =
            0; // NULL terminate the string
        device_config_ext_write_to_nv();
        schedule_reboot(0);
    }
    dp_attr_on_write(attribute_id);
#if defined(SECONDARY_MCU_IMAGE) && !defined(NO_MCU_FLASHER)
    mcu_flasher_on_write(attribute_id);
#endif
#ifdef HK_DIMMER
    hk_dimmer_on_attr_write(attribute_id);
#endif
#if defined(BASIC_STOCK_NV) && defined(MCU_FLASHER_DUMP)
    if (attribute_id == ZCL_ATTR_BASIC_STOCK_NV_LOG_PAGE_NO) {
        stock_nv_log_fill_page();
    }
    if (attribute_id == ZCL_ATTR_BASIC_STOCK_NV_WIPE) {
        if (g_stock_nv_wipe_cmd >= STOCK_NV_WIPE_MAGIC &&
            g_stock_nv_wipe_cmd <= STOCK_NV_WIPE_RST_FLAG_FORCE_MAGIC && g_stock_nv_wipe) {
            g_stock_nv_wipe((uint8_t)(g_stock_nv_wipe_cmd - STOCK_NV_WIPE_MAGIC));
        }
        g_stock_nv_wipe_cmd = 0;
    }
#endif
#if defined(BASIC_NWK_SEC) && defined(MCU_FLASHER_DUMP)
    if (attribute_id == ZCL_ATTR_BASIC_NWK_SEC_TEST) {
        nwk_sec_test_on_write();
    }
#endif
#if BASIC_DOWNLINK_HINT_ATTRS
    if (attribute_id == ZCL_ATTR_BASIC_DOWNLINK_HINT_BENCH) {
        downlink_hint_bench_on_write();
    }
#endif
#if defined(NV_MAP_1M) && defined(NVMIG_FROM_512K) && defined(MCU_FLASHER_DUMP)
    if (attribute_id == ZCL_ATTR_BASIC_NV_MAP_REARM) {
        if (nvmap_rearm(g_nvmap_rearm_cmd)) {
            schedule_reboot(500);
        }
        g_nvmap_rearm_cmd = 0;
    }
#endif
    if (tuya_mcu_diag_on_write(attribute_id) == TUYA_MCU_DIAG_CONTROL_QUERY_ALL) {
        tuya_mcu_app_query_all();
    }
}

void basic_cluster_add_to_endpoint(zigbee_basic_cluster *cluster,
                                   hal_zigbee_endpoint *endpoint) {
    uint8_t attr_idx = 13; // first free slot after the fixed attributes above

    // Set power source based on runtime battery configuration
    if (battery.pin != HAL_INVALID_PIN) {
        powerSource = POWER_SOURCE_BATTERY;
    }

    // Initialize build date buffer
    zb_build_date_init(ZB_BUILD_DATE_YYYYMMDD);

    // Fill Attrs

    SETUP_ATTR(0, ZCL_ATTR_BASIC_ZCL_VER, ZCL_DATA_TYPE_UINT8, ATTR_READONLY,
               zclVersion);

    SETUP_ATTR(1, ZCL_ATTR_BASIC_APP_VER, ZCL_DATA_TYPE_UINT8, ATTR_READONLY,
               appVersion);
    SETUP_ATTR(2, ZCL_ATTR_BASIC_STACK_VER, ZCL_DATA_TYPE_UINT8, ATTR_READONLY,
               stackVersion);
    SETUP_ATTR(3, ZCL_ATTR_BASIC_HW_VER, ZCL_DATA_TYPE_UINT8, ATTR_READONLY,
               hwVersion);
    SETUP_ATTR(4, ZCL_ATTR_BASIC_MFR_NAME, ZCL_DATA_TYPE_CHAR_STR, ATTR_READONLY,
               cluster->manuName);
    SETUP_ATTR(5, ZCL_ATTR_BASIC_MODEL_ID, ZCL_DATA_TYPE_CHAR_STR, ATTR_READONLY,
               cluster->modelId);
    SETUP_ATTR(6, ZCL_ATTR_BASIC_POWER_SOURCE, ZCL_DATA_TYPE_ENUM8, ATTR_READONLY,
               powerSource);
    SETUP_ATTR(7, ZCL_ATTR_BASIC_DEV_ENABLED, ZCL_DATA_TYPE_BOOLEAN,
               ATTR_WRITABLE, cluster->deviceEnable);
    SETUP_ATTR(8, ZCL_ATTR_BASIC_SW_BUILD_ID, ZCL_DATA_TYPE_CHAR_STR,
               ATTR_READONLY, swBuildId);
    SETUP_ATTR(9, ZCL_ATTR_BASIC_DATE_CODE, ZCL_DATA_TYPE_CHAR_STR, ATTR_READONLY,
               ZB_BUILD_DATE_YYYYMMDD);
    SETUP_ATTR(10, ZCL_ATTR_GLOBAL_CLUSTER_REVISION, ZCL_DATA_TYPE_UINT16,
               ATTR_READONLY, cluster_revision);
    SETUP_ATTR(11, ZCL_ATTR_BASIC_DEVICE_CONFIG, ZCL_DATA_TYPE_LONG_CHAR_STR,
               ATTR_WRITABLE, device_config_str);
    SETUP_ATTR(12, ZCL_ATTR_BASIC_MULTI_PRESS_RESET_COUNT, ZCL_DATA_TYPE_UINT8,
               ATTR_WRITABLE, g_multi_press_reset_count);
    if (network_indicator.has_dedicated_led) {
        SETUP_ATTR(attr_idx, ZCL_ATTR_BASIC_STATUS_LED_STATE, ZCL_DATA_TYPE_BOOLEAN,
                   ATTR_WRITABLE, network_indicator.manual_state_when_connected);
        attr_idx++;
    }
    SETUP_ATTR(attr_idx, ZCL_ATTR_BASIC_DP_CONFIG, ZCL_DATA_TYPE_LONG_CHAR_STR,
               ATTR_WRITABLE, dp_config_str);
    attr_idx++;
    SETUP_ATTR(attr_idx, ZCL_ATTR_BASIC_DEVICE_CONFIG_EXT, ZCL_DATA_TYPE_LONG_CHAR_STR,
               ATTR_WRITABLE, device_config_ext_str);
    attr_idx++;
    attr_idx += dp_attr_register(cluster->attr_infos, attr_idx);
    if (tuya_mcu_app_in_use()) {
        attr_idx += tuya_mcu_app_register_attrs(cluster->attr_infos, attr_idx);
        attr_idx += tuya_mcu_diag_register(cluster->attr_infos, attr_idx);
        attr_idx += tuya_mcu_ota_register_attrs(cluster->attr_infos, attr_idx);
    }
#if defined(SECONDARY_MCU_IMAGE) && !defined(NO_MCU_FLASHER)
    attr_idx += mcu_flasher_register_attrs(cluster->attr_infos, attr_idx);
#endif
#ifdef HK_DIMMER
    attr_idx += hk_dimmer_register_attrs(cluster->attr_infos, attr_idx);
#endif
#ifdef BASIC_STOCK_NV
    SETUP_ATTR(attr_idx, ZCL_ATTR_BASIC_STOCK_NV, ZCL_DATA_TYPE_OCTET_STR, ATTR_READONLY,
               g_stock_nv_diag);
    attr_idx++;
    SETUP_ATTR(attr_idx, ZCL_ATTR_BASIC_FACTORY_IDENTITY, ZCL_DATA_TYPE_CHAR_STR, ATTR_READONLY,
               g_factory_identity_attr);
    attr_idx++;
    SETUP_ATTR(attr_idx, ZCL_ATTR_BASIC_RESTART_EXCEPTION, ZCL_DATA_TYPE_UINT8, ATTR_READONLY,
               g_restart_exception);
    attr_idx++;
#ifdef MCU_FLASHER_DUMP
    SETUP_ATTR(attr_idx, ZCL_ATTR_BASIC_STOCK_NV_LOG_PAGE_NO, ZCL_DATA_TYPE_UINT8, ATTR_WRITABLE,
               g_stock_nv_log_page_no);
    attr_idx++;
    SETUP_ATTR(attr_idx, ZCL_ATTR_BASIC_STOCK_NV_LOG_PAGE, ZCL_DATA_TYPE_OCTET_STR, ATTR_READONLY,
               g_stock_nv_log_page);
    attr_idx++;
    SETUP_ATTR(attr_idx, ZCL_ATTR_BASIC_STOCK_NV_WIPE, ZCL_DATA_TYPE_UINT8, ATTR_WRITABLE,
               g_stock_nv_wipe_cmd);
    attr_idx++;
#endif
#endif
#ifdef BASIC_NWK_SEC
    SETUP_ATTR(attr_idx, ZCL_ATTR_BASIC_NWK_SECURITY, ZCL_DATA_TYPE_ENUM8, ATTR_READONLY,
               g_nwk_sec_state);
    attr_idx++;
#ifdef MCU_FLASHER_DUMP
    SETUP_ATTR(attr_idx, ZCL_ATTR_BASIC_NWK_SEC_TEST, ZCL_DATA_TYPE_UINT8, ATTR_WRITABLE,
               g_nwk_sec_test_cmd);
    attr_idx++;
#endif
#endif
#if BASIC_DOWNLINK_HINT_ATTRS
    SETUP_ATTR(attr_idx, ZCL_ATTR_BASIC_DOWNLINK_HINT_BENCH, ZCL_DATA_TYPE_UINT32, ATTR_WRITABLE,
               g_downlink_hint_bench);
    attr_idx++;
#endif
#ifdef NV_MAP_1M
    SETUP_ATTR(attr_idx, ZCL_ATTR_BASIC_NV_MAP, ZCL_DATA_TYPE_OCTET_STR, ATTR_READONLY,
               g_nvmap_diag);
    attr_idx++;
#if defined(NVMIG_FROM_512K) && defined(MCU_FLASHER_DUMP)
    SETUP_ATTR(attr_idx, ZCL_ATTR_BASIC_NV_MAP_REARM, ZCL_DATA_TYPE_UINT16, ATTR_WRITABLE,
               g_nvmap_rearm_cmd);
    attr_idx++;
#endif
#endif

    endpoint->clusters[endpoint->cluster_count].cluster_id      = ZCL_CLUSTER_BASIC;
    endpoint->clusters[endpoint->cluster_count].attribute_count = attr_idx;
    endpoint->clusters[endpoint->cluster_count].attributes      = cluster->attr_infos;
    endpoint->clusters[endpoint->cluster_count].is_server       = 1;
    endpoint->cluster_count++;

    device_params_load_from_nv();
    basic_cluster_load_attrs_from_nv();
    if (hal_zigbee_get_network_status() == HAL_ZIGBEE_NETWORK_JOINED &&
        network_indicator.has_dedicated_led) {
        network_indicator_from_manual_state(&network_indicator);
    }
}

typedef struct {
    uint8_t network_led_on;
} zigbee_basic_cluster_config;

static zigbee_basic_cluster_config nv_config_buffer;

void basic_cluster_store_attrs_to_nv() {
    nv_config_buffer.network_led_on =
        network_indicator.manual_state_when_connected;

    hal_nvm_write(NV_ITEM_BASIC_CLUSTER_DATA, sizeof(zigbee_basic_cluster_config),
                  (uint8_t *)&nv_config_buffer);
}

void basic_cluster_load_attrs_from_nv() {
    hal_nvm_status_t st = hal_nvm_read(NV_ITEM_BASIC_CLUSTER_DATA,
                                       sizeof(zigbee_basic_cluster_config),
                                       (uint8_t *)&nv_config_buffer);

    if (st != HAL_NVM_SUCCESS) {
        return;
    }
    network_indicator.manual_state_when_connected =
        nv_config_buffer.network_led_on;
}
