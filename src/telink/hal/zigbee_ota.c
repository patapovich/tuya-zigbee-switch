#pragma pack(push, 1)
#include "tl_common.h"
#include "zcl_include.h"
#include "ota.h"
#pragma pack(pop)

#include "telink_size_t_hack.h"

#include "hal/zigbee_ota.h"
#include "telink_zigbee_hal.h"
#include "version_cfg.h"
#ifdef HK_DIMMER
#include "zigbee/hk_dimmer.h"
#endif

/* The 1 MB flash map's image types (device_db flash_map 1M) go with that map, both ways: the OTA
 * client takes only files of its own type, so a 512 KB-map image of such a type would be taken
 * by units on the 1 MB map (and come up without their NV), and a 1 MB-map image of another type
 * by units still on the 512 KB map (without the move of their NV). 47123: the ZDMS16-2 boards,
 * whose 512 KB-map builds had other types (the transition). 47131..47138: the ZDMS16-1 boards
 * and the fjms2pi9 ZDMS16-2 names, on the 1 MB map from their first build (no unit ever ran a
 * 512 KB-map build of these types). */
#define IMAGE_TYPE_FLASH_MAP_1M          47123
#define IMAGE_TYPE_FLASH_MAP_1M_FIRST    47131
#define IMAGE_TYPE_FLASH_MAP_1M_LAST     47138
#if IMAGE_TYPE == IMAGE_TYPE_FLASH_MAP_1M
#define IMAGE_TYPE_IS_FLASH_MAP_1M       1
#elif IMAGE_TYPE >= IMAGE_TYPE_FLASH_MAP_1M_FIRST && IMAGE_TYPE <= IMAGE_TYPE_FLASH_MAP_1M_LAST
#define IMAGE_TYPE_IS_FLASH_MAP_1M       1
#else
#define IMAGE_TYPE_IS_FLASH_MAP_1M       0
#endif
#if defined(FLASH_CAP_SIZE_1M) && FLASH_CAP_SIZE_1M
#if !IMAGE_TYPE_IS_FLASH_MAP_1M
#error "a 1 MB flash map build (FLASH_CAP_SIZE_1M): image type 47123 or 47131..47138 (device_db)"
#endif
#elif IMAGE_TYPE_IS_FLASH_MAP_1M
#error "image types 47123 and 47131..47138 are the 1 MB flash map's: FLASH_MAP=1M (device_db)"
#endif

// Forward declarations

void ota_process_msg_callback(u8 evt, u8 status);

// ota data structs

ota_preamble_t ota_preamble = {
    .fileVer          = FILE_VERSION,
    .imageType        = IMAGE_TYPE,
    .manufacturerCode = MANUFACTURER_CODE_TELINK,
};

ota_callBack_t ota_callback = {
    ota_process_msg_callback,
};

void hal_ota_cluster_setup(hal_zigbee_cluster *cluster) {
    if (cluster == NULL) {
        return;
    }
    cluster->cluster_id = ZCL_CLUSTER_OTA;
    cluster->is_server  = 0;
    // Attrs are managed by SDK internally
}

void ota_process_msg_callback(u8 evt, u8 status) {
    if (evt == OTA_EVT_COMPLETE) {
        if (status == ZCL_STA_SUCCESS) {
#ifdef HK_DIMMER
            hk_dimmer_before_reboot();  /* its state saved now (the light stays as it is) */
#endif
            ota_mcuReboot();
        } else {
            ota_queryStart(OTA_PERIODIC_QUERY_INTERVAL);
        }
    }
}

void hal_zigbee_init_ota() {
    // This registers OTA cluster in ZCL and does all SDK-internal setup
    ota_init(OTA_TYPE_CLIENT, telink_zigbee_hal_zcl_get_descriptors(),
             &ota_preamble, &ota_callback);
}

void hal_zigbee_set_image_type(uint16_t image_type) {
    ota_preamble.imageType = image_type;
}
