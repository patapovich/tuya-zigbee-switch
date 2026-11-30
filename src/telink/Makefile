# Project configuration

PROJECT_ROOT := ../..
BUILD_DIR := $(PROJECT_ROOT)/build/telink
BIN_DIR := $(BUILD_DIR)/bin
TELINK_TOOLS_DIR := $(PROJECT_ROOT)/telink_tools
SRC_DIR := $(PROJECT_ROOT)/src

# Version and board configuration
VERSION_STR ?= "0.0.0"
# The Basic cluster's dateCode (src/zigbee/build_date.h), "YYYYMMDD": given from here so that the
# code does not depend on the day of the build (BUILD_DATE=... rebuilds another day's image).
BUILD_DATE ?= $(shell date +%Y%m%d)
FILE_VERSION ?= 0
NVM_MIGRATIONS_VERSION ?= $(shell cat ../../NVM_MIGRATIONS_VERSION 2>/dev/null || echo "1")

FIRMWARE_BASENAME ?= tlc_switch
DEVICE_TYPE ?= router
DEBUG ?= 0
# The SWD master's dump job (reads an unprotected dimmer MCU over Zigbee): debug builds only
MCU_DUMP ?= 0
# The Update Device's copy with the network key alone also with a unique trust centre link
# key (hal/zigbee_security.c): bench builds only, with MCU_DUMP=1
UPDDEV_PLAIN_COPY ?= 0
CONFIG_STR ?= ja5osu5g;TS004F-Loginovo;IC4i;SC2u;BTB5;M;
# CONFIG_STR ?= jl7qyupf;TS0012-custom;BA0f;LD7;SC2f;RC0;SC3f;RB4;
MANUFACTURER_ID ?= 4417
IMAGE_TYPE ?= 43521
OTA_VERSION ?= 
OTA_MANUFACTURER_ID ?= ${MANUFACTURER_ID}
OTA_IMAGE_TYPE ?= ${IMAGE_TYPE}
# The SDK's flash map (board.mk, device_db flash_map): 512K (also when empty) or 1M
FLASH_MAP ?= 512K
# 1: the 1 MB map's transition build (board.mk TRANSITION); 0 (also when empty): any other
TRANSITION ?= 0
# Kind of the OTA file the ota target makes (board.mk): normal (the normal and the forced file,
# the board's own type in the header), from_tuya (the conversion from the factory firmware) or
# transition (the transition files of a TRANSITION=1 build, a 512 KB-map type in the header)
OTA_KIND ?= normal

# Toolchain paths
SDK_PATH := $(TELINK_TOOLS_DIR)/sdk
TOOLCHAIN_PATH := $(TELINK_TOOLS_DIR)/toolchain/tc32
TC32_PATH := $(TOOLCHAIN_PATH)/bin

# Compiler and linker
CC := $(TC32_PATH)/tc32-elf-gcc
LD := $(TC32_PATH)/tc32-elf-ld
OBJCOPY := $(TC32_PATH)/tc32-elf-objcopy
OBJDUMP := $(TC32_PATH)/tc32-elf-objdump
SIZE := $(TC32_PATH)/tc32-elf-size
NM := $(TC32_PATH)/tc32-elf-nm

# Flash tool configuration
TLSRPGM_TTY ?= /dev/serial/by-id/usb-1a86_USB_Serial-if00-port0
TLSRPGM_TOOL := $(TELINK_TOOLS_DIR)/tlsrpgm/TlsrPgm.py

# Chip and library configuration with Zigbee libraries
ifeq ($(DEVICE_TYPE), router)
	TEL_CHIP := -DMCU_CORE_8258=1 -DROUTER=1 -DMCU_STARTUP_8258=1
	LIBS := -ldrivers_8258 -lzb_router
endif

ifeq ($(DEVICE_TYPE), end_device)
	TEL_CHIP := -DMCU_CORE_8258=1 -DEND_DEVICE=1 -DMCU_STARTUP_8258=1 -DPM_ENABLE
	LIBS := -ldrivers_8258 -lzb_ed
endif


# Compiler and linker flags
GCC_FLAGS := \
	-O2 \
	-ffunction-sections \
	-fdata-sections \
	-Wall \
	-fshort-enums \
	-finline-small-functions \
	-std=gnu99 \
	-funsigned-char \
	-fshort-wchar \
	-fms-extensions \
	-nostartfiles \
	-nostdlib \
	-MMD \
	-MP

LNK_FLAGS := --gc-sections -nostartfiles 

ASM_FLAGS := \
	-fomit-frame-pointer \
	-fshort-enums \
	-Wall \
	-Wpacked \
	-Wcast-align \
	-fdata-sections \
	-ffunction-sections \
	-fno-use-cxa-atexit \
	-fno-rtti \
	-fno-threadsafe-statics

# Device definitions
DEVICE_DEFS := \
    -DVERSION_STR="$(VERSION_STR)" \
	-DBUILD_DATE_STR=\"$(BUILD_DATE)\" \
	-DFILE_VERSION=$(FILE_VERSION) \
	-DNVM_MIGRATIONS_VERSION=$(NVM_MIGRATIONS_VERSION) \
	-DDEFAULT_CONFIG="$(CONFIG_STR)" \
	-DDEFAULT_DP_CONFIG="$(DP_CONFIG_STR)" \
	$(if $(SECONDARY_MCU_IMAGE),-DSECONDARY_MCU_IMAGE) \
	$(if $(DIMMER_ONLY),-DDIMMER_ONLY -DDIMMER_SCENES -DDIMMER_BINDINGS -DTUYA_MCU_SLOW_VALUE_ANSWERS) \
	$(if $(HK_DIMMER),-DHK_DIMMER) \
	$(if $(filter 1,$(HK_CHANNELS)),-DHK_ONE_CHANNEL) \
	$(if $(filter klt,$(HK_FRAME)),-DHK_KLT) \
	-DIMAGE_TYPE=$(IMAGE_TYPE) \
	-DHAL_TELINK \
	$(TEL_CHIP) 

# The SDK's 1 MB flash map (proj/drivers/drv_nv.h FLASH_CAP_SIZE_1M, read by drv_nv.h and
# drv_nv.c only): the image slots stay at 0x0 and 0x40000, 256 KB each, the NV moves to
# 0x80000..0x96000 and the factory-reset flag to 0xFC000. 1 MB flash chips only: on a 512 KB chip
# the SDK's start-up flash size check hangs (SWS rescue only). NV_MAP_1M is the project's own
# name for it (src/device_config/config_parser.c: no image type token). Only by -D here, per
# board: the other boards' images stay as they are.
ifeq ($(FLASH_MAP),1M)
	DEVICE_DEFS := $(DEVICE_DEFS) -DFLASH_CAP_SIZE_1M=1 -DNV_MAP_1M
else ifneq ($(filter-out 512K,$(FLASH_MAP)),)
$(error FLASH_MAP=$(FLASH_MAP): 512K or 1M)
endif
# The transition build (TRANSITION=1, 1 MB map only): NVMIG_FROM_512K (the move of the 512 KB
# map's NV at the first start-up) and NO_MCU_FLASHER (no SWD master and no carried PY32
# bootloader; the carried app stays), so that the image fits the 512 KB map's OTA limit with
# the migration. Every transition build has both, a debug one too (MCU_DUMP=1): a flasher
# without its bootloader array would write blank pages as the bootloader (the sources below,
# mcu_flasher.c's #error, check-open-dimmer's --no-mcu-flasher).
ifeq ($(TRANSITION),1)
ifneq ($(FLASH_MAP),1M)
$(error TRANSITION=1 is the 1 MB map's transition build: FLASH_MAP=1M only (a flash_map 1M board))
endif
	DEVICE_DEFS := $(DEVICE_DEFS) -DNVMIG_FROM_512K -DNO_MCU_FLASHER
else ifneq ($(filter-out 0,$(TRANSITION)),)
$(error TRANSITION=$(TRANSITION): 0 or 1)
endif
# ROOM_512K=1: a build of a board that carries an MCU image (the ZDMS16-2, SECONDARY_MCU_IMAGE)
# with no more room than the 512 KB map gave it: its transition build (TRANSITION=1, below the
# 512 KB map's OTA limit) or a build on the 512 KB map. Such a build leaves out the trust centre
# link key check, Mgmt_Rtg_rsp and the downlink hint (below), as the board's 512 KB-map builds
# did. Its normal build on the 1 MB map (up to the from_tuya cap 0x37000) has them, as every
# other router has, and bound remotes like the wall switch (DIMMER_REMOTE_HOLD,
# zigbee/dimmer_remote_hold.h: the remote hold and the remote double tap), which the dimmer
# builds with room have: that one and the HK builds (the TS110E, below). Every other board:
# empty.
ROOM_512K :=
ifneq ($(SECONDARY_MCU_IMAGE),)
ifneq ($(FLASH_MAP),1M)
ROOM_512K := 1
endif
ifeq ($(TRANSITION),1)
ROOM_512K := 1
endif
ifeq ($(ROOM_512K),)
	DEVICE_DEFS := $(DEVICE_DEFS) -DDIMMER_REMOTE_HOLD
endif
endif
# The HK builds (the TS110E's virtual MCU, on the 512 KB map with room for it): bound remotes like
# the wall switch too.
ifneq ($(HK_DIMMER),)
	DEVICE_DEFS := $(DEVICE_DEFS) -DDIMMER_REMOTE_HOLD
endif
ifeq ($(DEBUG), 1)
	DEVICE_DEFS := $(DEVICE_DEFS) -DUART_PRINTF_MODE=1
endif
ifeq ($(MCU_DUMP), 1)
	DEVICE_DEFS := $(DEVICE_DEFS) -DMCU_FLASHER_DUMP
endif
# A router with a unique trust centre link key sends a joining child's Update
# Device also with the network key alone, as with a global key
# (hal/zigbee_security.c): bench builds only, until hardware shows that the
# coordinator takes it. Only with MCU_DUMP=1, as the other bench hooks: a
# UPDDEV_PLAIN_COPY=1 left in the environment must not go into an image that
# looks like a release.
ifeq ($(UPDDEV_PLAIN_COPY), 1)
ifneq ($(MCU_DUMP), 1)
$(error UPDDEV_PLAIN_COPY=1 is for bench builds: it needs MCU_DUMP=1)
endif
	DEVICE_DEFS := $(DEVICE_DEFS) -DUPDDEV_PLAIN_COPY
endif

# Include paths (SDK paths first to avoid conflicts)
INCLUDE_PATHS := \
	-I. \
	-Iconfigs \
	-Ilibc_polyfills \
	-Icustom_zcl \
	-I$(SRC_DIR) \
	-I$(SDK_PATH)/platform \
	-I$(SDK_PATH)/platform/chip_8258 \
	-I$(SDK_PATH)/proj \
	-I$(SDK_PATH)/proj/common \
	-I$(SDK_PATH)/zigbee \
	-I$(SDK_PATH)/zigbee/af \
	-I$(SDK_PATH)/zigbee/include \
	-I$(SDK_PATH)/zigbee/bdb/includes \
	-I$(SDK_PATH)/zigbee/common/includes \
	-I$(SDK_PATH)/zigbee/ota \
	-I$(SDK_PATH)/zigbee/zbapi \
	-I$(SDK_PATH)/zigbee/zbhci \
	-I$(SDK_PATH)/zigbee/zcl \
	-I$(SDK_PATH)/zigbee/zdo

# Library paths
LIBRARY_PATHS := -L$(SDK_PATH)/zigbee/lib/tc32 -L$(SDK_PATH)/platform/lib

# Source files
TELINK_SOURCES := \
	main.c \
	ota_reformating/ensure_ota_scheme.c \
	ota_reformating/ram_code_flash.c \
	hal/system.c \
	hal/timer.c \
	hal/tasks.c \
	hal/gpio.c \
	hal/gpio_interrupts.c \
	hal/nvm.c \
	hal/uart.c \
	hal/zigbee.c \
	hal/zigbee_network.c \
	hal/zigbee_zcl.c \
	hal/zigbee_ota.c \
	hal/adc.c \
	libc_polyfills/atoi.c \
	custom_zcl/zcl_multistate_input.c \
	custom_zcl/zcl_onoff_configuration.c \
	custom_zcl/zcl_cover_switch_config.c \
	custom_zcl/zcl_window_covering_custom.c \
	custom_zcl/zcl_ballast_config.c \
	custom_zcl/zcl_scenes_custom.c \
	patch_sdk/drv_nv.c

ifneq ($(DIMMER_ONLY),)
TELINK_SOURCES += patch_sdk/gp_stub.c patch_sdk/ota_client_only.c patch_sdk/zcl_ota_client_only.c
endif

# The 1 MB flash map's start-up (hal/nv_map.c: whether the NV at 0x80000 is this firmware's),
# and in its transition build the move of the 512 KB map's NV (hal/nv_migrate.c).
ifeq ($(FLASH_MAP),1M)
TELINK_SOURCES += hal/nv_map.c
ifeq ($(TRANSITION),1)
TELINK_SOURCES += hal/nv_migrate.c
endif
endif

# The SWD master of the secondary MCU (src/zigbee/mcu_flasher.c): only boards
# that carry an MCU image; dormant there without the SW config token. Not in
# their transition build (TRANSITION=1: NO_MCU_FLASHER above), which leaves out
# the master, its bit protocol and the carried PY32 bootloader; there the SW
# token is ignored and an armed install waits in NV for the next build.
ifneq ($(SECONDARY_MCU_IMAGE),)
ifneq ($(TRANSITION),1)
TELINK_SOURCES += hal/swd_io.c
endif
endif

# Routers: the stack's Update Device, its APS Tunnel handler and the ZDO
# Mgmt_Permit_Joining handler wrapped for the trust centre link key check
# (hal/zigbee_security.c, src/zigbee/tclk_check.h). libzb_router.a calls the
# first two from other objects only and the third from zdp.c's table, so ld
# --wrap reaches every call; libzb_ed.a has none of them. The ZDMS16-2 only in its
# normal build on the 1 MB map: not in a ROOM_512K build (its transition build), left
# out there for room below the 512 KB map's OTA limit, as in its 512 KB-map builds.
ifeq ($(DEVICE_TYPE), router)
ifeq ($(ROOM_512K),)
TELINK_SOURCES += hal/zigbee_security.c
LNK_FLAGS += --wrap=ss_apsmeUpdateDevReq --wrap=ss_apsTunnelCmdHandle --wrap=zdo_mgmtPermitJoinIndicate
DEVICE_DEFS += -DTCLK_CHECK
endif
endif

# Routers, the ZDMS16-2 too: the "secure all" check (zigbee/nwk_sec.h) also right before the
# stack's first link status after each start as a router (hal/zigbee_network.c). libzb_router.a
# calls tl_zbNwkLinkStatusStart from zdo_nwk_manager.o's zdo_startup_complete alone, so ld --wrap
# reaches that call; the 15 s period calls it inside nwk.o, which --wrap leaves as it is.
# libzb_ed.a has no link status.
ifeq ($(DEVICE_TYPE), router)
LNK_FLAGS += --wrap=tl_zbNwkLinkStatusStart
endif

# The stack's periodic save of the NWK frame counter (hal/zigbee_network.c
# __wrap_zdo_ssInfoUpdate): in place of the library's, which skips a block's
# save when a main loop pass goes over its multiple of 1024. Both libraries
# call it from another object (zb_task_queue.o, tl_zbTaskProcedure), so ld
# --wrap reaches the call.
LNK_FLAGS += --wrap=zdo_ssInfoUpdate

# Mgmt_Rtg_rsp from the routing table (patch_sdk/zigbee/zdo/zdp.c.patch, ~330 bytes): every
# router, the ZDMS16-2 in its normal build on the 1 MB map. Not in a ROOM_512K build (the
# ZDMS16-2's transition build), left out there for room below the 512 KB map's OTA limit, as in
# its 512 KB-map builds: NO_MGMT_RTG_RSP, and that build answers Mgmt_Rtg_req NOT_SUPPORTED, as
# SDK 3.7.2.0 does (no routes from it in Zigbee2MQTT's network map).
ifneq ($(ROOM_512K),)
DEVICE_DEFS += -DNO_MGMT_RTG_RSP
endif

# Common source files (shared with Silicon Labs build)
COMMON_SOURCES := \
	$(SRC_DIR)/app.c \
	$(SRC_DIR)/zigbee/poll_control_cluster.c \
	$(SRC_DIR)/base_components/button.c \
	$(SRC_DIR)/base_components/led.c \
	$(SRC_DIR)/base_components/network_indicator.c \
	$(SRC_DIR)/base_components/relay.c \
	$(SRC_DIR)/base_components/battery.c \
	$(SRC_DIR)/device_config/config_nv.c \
	$(SRC_DIR)/device_config/device_params_nv.c \
	$(SRC_DIR)/device_config/reset.c \
	$(SRC_DIR)/device_config/config_parser.c \
	$(SRC_DIR)/device_config/nvm_migrations.c \
	$(SRC_DIR)/zigbee/basic_cluster.c \
	$(SRC_DIR)/zigbee/tuya_secondary_mcu.c \
	$(SRC_DIR)/zigbee/hk_dimmer.c \
	$(SRC_DIR)/zigbee/tuya_mcu_diag.c \
	$(SRC_DIR)/zigbee/tuya_mcu_app.c \
	$(SRC_DIR)/zigbee/tuya_mcu_ota.c \
	$(SRC_DIR)/zigbee/crc32_nibble.c \
	$(SRC_DIR)/zigbee/stock_nv.c \
	$(SRC_DIR)/zigbee/nwk_sec.c \
	$(SRC_DIR)/zigbee/tclk_check.c \
	$(SRC_DIR)/zigbee/factory_identity.c \
	$(SRC_DIR)/zigbee/secondary_mcu_image.c \
	$(SRC_DIR)/zigbee/dimmer_cluster.c \
	$(SRC_DIR)/zigbee/scene_cluster.c \
	$(SRC_DIR)/zigbee/general_commands.c \
	$(SRC_DIR)/zigbee/group_cluster.c \
	$(SRC_DIR)/zigbee/tuya_dp_relay.c \
	$(SRC_DIR)/zigbee/dp_attr.c \
	$(SRC_DIR)/zigbee/relay_cluster.c \
	$(SRC_DIR)/zigbee/switch_cluster.c \
	$(SRC_DIR)/zigbee/cover_switch_cluster.c \
	$(SRC_DIR)/zigbee/cover_cluster.c \
	$(SRC_DIR)/zigbee/battery_cluster.c 

ifneq ($(SECONDARY_MCU_IMAGE),)
ifneq ($(TRANSITION),1)
COMMON_SOURCES += \
	$(SRC_DIR)/base_components/swd.c \
	$(SRC_DIR)/zigbee/mcu_flasher.c \
	$(SRC_DIR)/zigbee/secondary_mcu_boot.c
endif
endif

# The downlink hint (src/zigbee/downlink_hint.h: a parent tells the coordinator that its route to
# an end device child is dead), ~1.2 KB (-Os) to 1.3 KB (-O2) and 130 B RAM: every router, the
# ZDMS16-2 in its normal build on the 1 MB map, the stack's NWK frame decryption wrapped
# (hal/downlink_hint.c: libzb_router.a calls it from another object only, so ld --wrap reaches
# the call). Not in a ROOM_512K build (the ZDMS16-2's transition build), left out there for room
# below the 512 KB map's OTA limit, as in its 512 KB-map builds: NO_DOWNLINK_HINT. End devices
# have no children to watch.
ifneq ($(ROOM_512K),)
DEVICE_DEFS += -DNO_DOWNLINK_HINT
endif
ifeq ($(DEVICE_TYPE), router)
ifeq ($(filter -DNO_DOWNLINK_HINT,$(DEVICE_DEFS)),)
TELINK_SOURCES += hal/downlink_hint.c
COMMON_SOURCES += $(SRC_DIR)/zigbee/downlink_hint.c
LNK_FLAGS += --wrap=ss_nwkDecryptFrame
DEVICE_DEFS += -DDOWNLINK_HINT
endif
endif

# The ZH-Z06 dimmers' fader (Open Dimmer's, src/zigbee/hk_fader.c): the HK builds only.
ifneq ($(HK_DIMMER),)
COMMON_SOURCES += $(SRC_DIR)/zigbee/hk_fader.c
endif

# All application sources
ALL_TELINK_SOURCES := $(TELINK_SOURCES) $(COMMON_SOURCES)

# Include SDK build rules
include sdk.mk

# Application object files  
TELINK_OBJS := $(TELINK_SOURCES:%.c=$(BUILD_DIR)/telink/%.o)
COMMON_OBJS := $(COMMON_SOURCES:$(SRC_DIR)/%.c=$(BUILD_DIR)/common/%.o)
ALL_APP_OBJS := $(TELINK_OBJS) $(COMMON_OBJS)

# Dependency files for application sources
TELINK_DEPS := $(TELINK_SOURCES:%.c=$(BUILD_DIR)/telink/%.d)
COMMON_DEPS := $(COMMON_SOURCES:$(SRC_DIR)/%.c=$(BUILD_DIR)/common/%.d)
ALL_APP_DEPS := $(TELINK_DEPS) $(COMMON_DEPS)

# All object files (application + common + SDK)
ALL_OBJS := $(ALL_APP_OBJS) $(SDK_OBJS)

# Linker script
LINKER_SCRIPT := $(SDK_PATH)/platform/boot/8258/boot_8258.link

# Output files
ELF_FILE := $(BUILD_DIR)/$(FIRMWARE_BASENAME).elf
LST_FILE := $(BUILD_DIR)/$(FIRMWARE_BASENAME).lst
BIN_FILE := $(BIN_DIR)/$(FIRMWARE_BASENAME).bin
OTA_FILE := $(BIN_DIR)/$(FIRMWARE_BASENAME).ota
SIZEDUMMY := $(BUILD_DIR)/sizedummy

# Default target
all: $(BIN_FILE) $(LST_FILE)
	@echo "Build complete: $(BIN_FILE)"

# Build main ELF file
$(ELF_FILE): $(ALL_APP_OBJS) sdk-build
	@echo "Linking $(ELF_FILE)"
	@$(LD) $(LNK_FLAGS) -T$(LINKER_SCRIPT) $(LIBRARY_PATHS) -o $@ $(ALL_APP_OBJS) $(SDK_OBJS) $(LIBS)


$(LST_FILE): $(ELF_FILE)
	@echo 'Invoking: TC32 Create Extended Listing'
	@$(OBJDUMP) -x -D -l -S  $(ELF_FILE)  > $(LST_FILE)

# Create binary file
$(BIN_FILE): $(ELF_FILE)
	@echo "Creating binary $(BIN_FILE)"
	@mkdir -p $(dir $@)
	@$(OBJCOPY) -O binary $< $@
	@$(SIZE) $<

# The SDK files a dimmer_only board compiles through patch_sdk/ (ota_client_only.c,
# zcl_ota_client_only.c) get the SDK's flags (sdk.mk: -fpack-struct), so their
# structures have the layout the SDK's other objects and libraries expect.
$(BUILD_DIR)/telink/patch_sdk/ota_client_only.o $(BUILD_DIR)/telink/patch_sdk/zcl_ota_client_only.o: GCC_FLAGS += -fpack-struct

# Dimmer-only boards (the ZDMS16-2, whose OTA image carries the PY32 images and is near the SDK's
# limit): the project's own objects for size, ~5 KB less; the SDK's objects stay -O2.
# -fno-jump-tables is required: tc32-gcc lays out a switch's jump table as for -Os (bytes or
# halfwords in .text) but dispatches it as for -O2 (32-bit loads), so every switch would jump to
# garbage. check-jump-tables refuses such an ELF (helper_scripts/check_jump_tables.py).
ifneq ($(DIMMER_ONLY),)
$(ALL_APP_OBJS): GCC_FLAGS += -Os -fno-jump-tables
endif

# Compile Telink-specific C files
$(BUILD_DIR)/telink/%.o: %.c
	@echo "Compiling $<"
	@mkdir -p $(dir $@)
	@$(CC) $(GCC_FLAGS) $(DEVICE_DEFS) $(INCLUDE_PATHS) -c -o $@ $<

# Compile common C files
$(BUILD_DIR)/common/%.o: $(SRC_DIR)/%.c
	@echo "Compiling $<"
	@mkdir -p $(dir $@)
	@$(CC) $(GCC_FLAGS) $(DEVICE_DEFS) $(INCLUDE_PATHS) -c -o $@ $<

# SDK compilation rules are in sdk.mk


# Open Dimmer support (the MCU identity question, treated restarts, the
# carried image) only in a board whose device_db entry has secondary_mcu_image:
# the factory MCUs of every other board never see it (tuya_mcu_ota.h,
# contract items 4 and 6). Read from the linked ELF, every board build. There
# also the SWD master with its carried bootloader, or in a transition build
# (TRANSITION=1, NO_MCU_FLASHER) neither of them.
check-open-dimmer: $(ELF_FILE)
	@python3 $(PROJECT_ROOT)/helper_scripts/check_open_dimmer_symbols.py --nm $(NM) \
	  $(if $(SECONDARY_MCU_IMAGE),--with-image $(if $(filter 1,$(TRANSITION)),--no-mcu-flasher)) \
	  $(ELF_FILE)

# The switch, relay, cover and battery endpoints left out exactly in a board
# whose device_db entry has dimmer_only (src/device_config/config_parser.c).
check-dimmer-only: $(ELF_FILE)
	@python3 $(PROJECT_ROOT)/helper_scripts/check_dimmer_only_symbols.py --nm $(NM) \
	  $(if $(DIMMER_ONLY),--dimmer-only) $(ELF_FILE)

# No switch jump table inside .text: tc32-gcc's -Os layout with an -O2 dispatch (see the
# -fno-jump-tables above; also a per-function optimize level does it). Every board build.
check-jump-tables: $(ELF_FILE)
	@python3 $(PROJECT_ROOT)/helper_scripts/check_jump_tables.py --objdump $(OBJDUMP) $(ELF_FILE)

# Mgmt_Rtg_rsp (patch_sdk/zigbee/zdo/zdp.c.patch) in every router build but a ROOM_512K one (the
# ZDMS16-2's transition build: NO_MGMT_RTG_RSP above), in no end device build. Read from the
# linked ELF, every board build.
check-mgmt-rtg: $(ELF_FILE)
	@python3 $(PROJECT_ROOT)/helper_scripts/check_mgmt_rtg_symbol.py --nm $(NM) \
	  $(if $(and $(filter router,$(DEVICE_TYPE)),$(if $(ROOM_512K),,1)),--answers,--not-answers) \
	  $(ELF_FILE)

# The downlink hint (zigbee/downlink_hint.h) in every router build but a ROOM_512K one (the
# ZDMS16-2's transition build: NO_DOWNLINK_HINT above), in no end device build; its bench aid
# only in debug builds (MCU_DUMP=1). Read from the linked ELF, every board build.
check-downlink-hint: $(ELF_FILE)
	@python3 $(PROJECT_ROOT)/helper_scripts/check_downlink_hint_symbols.py --nm $(NM) \
	  $(if $(filter -DDOWNLINK_HINT,$(DEVICE_DEFS)),--hint,--no-hint) \
	  $(if $(filter 1,$(MCU_DUMP)),--debug,--release) $(ELF_FILE)

# Build with tools check
build: all check-open-dimmer check-dimmer-only check-jump-tables check-mgmt-rtg check-downlink-hint

ifdef OTA_VERSION
OTA_VERSION_ARG := --file-version $(OTA_VERSION)
endif

# Size limit of an OTA file. The builds use the SDK's flash maps without a bootloader
# (proj/drivers/drv_nv.h), image slots at 0x0 and 0x40000 in both:
# - 512 KB map (FLASH_MAP=512K, every board but the ZDMS16-2): NV_1 at 0x34000, NV_2 at 0x7A000,
#   factory-reset flag at 0x79000, pre-install code at 0x78000; FLASH_OTA_IMAGE_MAX_SIZE 0x34000 =
#   208 KB (a bigger image in slot 0 would run into NV_1);
# - 1 MB map (FLASH_MAP=1M, the ZDMS16-2): NV at 0x80000..0x96000, factory-reset flag at 0xFC000,
#   pre-install code at 0xFD000; FLASH_OTA_IMAGE_MAX_SIZE 0x40000 = 256 KB, the whole slot.
# MAC address and calibration are where the flash chip's size puts them (1 MB chip: 0xFF000 and
# 0xFE000), whatever the map. The SDK's OTA client answers INSUFFICIENT_SPACE to a
# QueryNextImageResponse whose image size (the whole .zigbee file) is over
# FLASH_OTA_IMAGE_MAX_SIZE, ota_newImageValid() refuses a size field over it, and it erases
# size / 4096 + 1 sectors: a file of exactly the limit would also erase the sector after the
# slot (in the 1 MB map from slot 0x0: the running image's first one). So make_ota.py wants a
# file below the limit (padding and CRC included) and warns when less than 4 KB is left. Per
# OTA_KIND:
# - normal: FLASH_OTA_IMAGE_MAX_SIZE with this build's flags (its map);
# - transition: the 512 KB map's, 0x34000 (the flags without the 1 MB map's): the firmware the
#   file replaces takes it, with that limit;
# - from_tuya: the map's, at most FROM_TUYA_OTA_MAX (make_ota.py --from-tuya keeps it too): the
#   conversion (ota_reformating/ensure_ota_scheme.c) copies the image from 0x8000 to 0x40000 and
#   overwrites its own unread source above 0x38000 (an SWS-only brick); the 4 KB below it are a
#   margin. --from-tuya also checks the image bytes the conversion leaves where an NV sector
#   header or the start-up flag of a slot is read (make_ota.py). board.mk makes the from_tuya
#   file of every build, of the same size: so a 1 MB-map build's real limit is 0x37000 too, until
#   its conversion is left to the pinned transition's from_tuya file.
# A normal file of a 1 MB-map build also gets --slots-over-512k: staged in either slot, no byte
# of it may read as a 512 KB-map NV sector header (the transition build looks there, nv_migrate.c).
FROM_TUYA_OTA_MAX := 0x37000
OTA_MAX_DEFS = $(if $(filter transition,$(OTA_KIND)),$(filter-out -DFLASH_CAP_SIZE_1M=1 -DNV_MAP_1M,$(DEVICE_DEFS)),$(DEVICE_DEFS))
OTA_MAX_SIZE_EXPR = printf '\#include "tl_common.h"\nFLASH_OTA_IMAGE_MAX_SIZE\n' | \
	$(CC) $(OTA_MAX_DEFS) $(INCLUDE_PATHS) -E -P -x c - | tail -n 1
# Shell: max_size = the limit of an OTA_KIND file of this build, in bytes (0: not read)
OTA_MAX_SIZE_SH = max_size=$$($(OTA_MAX_SIZE_EXPR)); max_size=$$(($${max_size:-0})); \
	$(if $(filter from_tuya,$(OTA_KIND)),if [ "$$max_size" -gt $$(($(FROM_TUYA_OTA_MAX))) ]; then \
	max_size=$$(($(FROM_TUYA_OTA_MAX))); fi;)

# The limit of an OTA file of OTA_KIND for this build's variables (FLASH_MAP, TRANSITION), in bytes
ota-max-size:
	@$(OTA_MAX_SIZE_SH) echo $$max_size

# The OTA file's kind against the build (board.mk sets both): a TRANSITION=1 build makes only
# the transition files and its from_tuya file, never a file with the board's own type in the
# header (the 1 MB map's: a migrated unit would take it back); the transition files come only
# from a TRANSITION=1 build.
ota-checks:
	@case "$(OTA_KIND)" in normal|from_tuya|transition) ;; \
	  *) echo "ERROR: OTA_KIND=$(OTA_KIND): normal, from_tuya or transition"; exit 1;; esac
	@if [ "$(OTA_KIND)" = transition ] && [ "$(TRANSITION)" != 1 ]; then \
	  echo "ERROR: transition files (OTA_KIND=transition) come from a TRANSITION=1 build"; exit 1; fi
	@if [ "$(TRANSITION)" = 1 ] && [ "$(OTA_KIND)" = normal ]; then \
	  echo "ERROR: a TRANSITION=1 build makes the transition files and from_tuya only (board.mk)"; \
	  exit 1; fi

# Make an ota file. It links the ELF again (sdk-build is phony), so the
# symbol checks run on that link too: an OTA file made without the board's
# DIMMER_ONLY / SECONDARY_MCU_IMAGE fails here (board.mk OTA_LINK_VARS).
ota: ota-checks $(BIN_FILE) check-open-dimmer check-dimmer-only check-jump-tables check-mgmt-rtg check-downlink-hint
	@if [ -z "$(OTA_MANUFACTURER_ID)" ] || [ "$(OTA_MANUFACTURER_ID)" = "null" ] || \
      [ -z "$(OTA_IMAGE_TYPE)" ]      || [ "$(OTA_IMAGE_TYPE)" = "null" ]; then \
        echo "Skipping OTA file generation: missing arguments"; \
        echo " "; \
    else \
	    $(OTA_MAX_SIZE_SH) \
	    if [ "$$max_size" -le 0 ]; then \
	        echo "ERROR: cannot read FLASH_OTA_IMAGE_MAX_SIZE from the SDK"; \
	        exit 1; \
	    fi; \
	    echo 'Creating OTA file $(OTA_FILE)'; \
			echo ' '; \
	    mkdir -p $(dir $(OTA_FILE)); \
	    python3 $(SRC_DIR)/telink/make_ota.py create-ota \
	      --manufacturer-id $(OTA_MANUFACTURER_ID) \
	      --image-type $(OTA_IMAGE_TYPE) \
	      --max-size $$max_size \
	      $(if $(filter from_tuya,$(OTA_KIND)),--from-tuya $(if $(filter 1M,$(FLASH_MAP)),1M,512K)) \
	      $(if $(and $(filter normal,$(OTA_KIND)),$(filter 1M,$(FLASH_MAP))),--slots-over-512k) \
	      $(OTA_VERSION_ARG) \
	      $(BIN_FILE) $(OTA_FILE) || exit 1; \
	    echo ''; \
	fi

# Flash binary to device
flash: $(BIN_FILE)
	@echo "Flashing $(BIN_FILE) to device via $(TLSRPGM_TTY)"
	@python3 $(TLSRPGM_TOOL) -p$(TLSRPGM_TTY) -t25 -a 20 --mrst we 0 $(BIN_FILE)

# Restart device
restart:
	@echo "Restarting device via $(TLSRPGM_TTY)"
	@python3 $(TLSRPGM_TOOL) -p$(TLSRPGM_TTY)  -t25 -a 20 --mrst

# Wipe device
wipe: 
	@echo "Wiping device via $(TLSRPGM_TTY)"
	@python3 $(TLSRPGM_TOOL) -p$(TLSRPGM_TTY) -t25 -a 20 ea

flasher:
	@python3 $(TLSRPGM_TOOL) -p$(TLSRPGM_TTY) $(ARGS)

# Include dependency files (if they exist)
-include $(ALL_APP_DEPS)

# Clean build artifacts
clean: sdk-clean
	@echo "Cleaning Telink build artifacts..."
	@rm -rf $(BUILD_DIR)/telink
	@rm -rf $(BUILD_DIR)/common
	@rm -rf $(BIN_DIR)


# Delegate tools targets to tools.mk
tools/%:
	$(MAKE) -f tools.mk $*

# Help target
help:
	@echo "Telink Build System"
	@echo "=================="
	@echo ""
	@echo "Tools Setup Targets:"
	@echo "  tools/all          - Download and install all Telink tools"
	@echo "  tools/status       - Show installation status and verify tools"
	@echo "  tools/verify       - Verify installed tools"
	@echo "  tools/help         - Show detailed tools help"
	@echo ""
	@echo "Quick Start:"
	@echo "  make build          - Check tools and build firmware"
	@echo "  make all            - Build firmware (assumes tools installed)"
	@echo ""
	@echo "Build Targets:"
	@echo "  build               - Build with tools verification"
	@echo "  all                 - Build firmware (ELF + BIN + LST files)"
	@echo "  ota                 - Create OTA update file from binary"
	@echo "  ota-max-size        - Print the size limit of an OTA file of OTA_KIND"
	@echo "  clean               - Clean build artifacts"
	@echo "  sdk-build           - Build SDK sources only"
	@echo "  sdk-clean           - Clean SDK build artifacts"
	@echo "  sdk-help            - Show SDK build help"
	@echo ""
	@echo "Hardware/Device Targets:"
	@echo "  flash               - Flash binary to device via programmer"
	@echo "  restart             - Restart device via programmer"
	@echo "  wipe                - Wipe device flash via programmer"
	@echo "  flasher             - Run programmer tool with custom ARGS"
	@echo ""
	@echo "Configuration Variables:"
	@echo "  APP_RELEASE         - Application release version (default: $(APP_RELEASE))"
	@echo "  APP_BUILD           - Application build version (default: $(APP_BUILD))"
	@echo "  STACK_RELEASE       - Stack release version (default: $(STACK_RELEASE))"
	@echo "  STACK_BUILD         - Stack build version (default: $(STACK_BUILD))"
	@echo "  DEVICE_TYPE         - router or end_device (default: $(DEVICE_TYPE))"
	@echo "  FLASH_MAP           - The SDK's flash map, 512K or 1M (default: $(FLASH_MAP))"
	@echo "  TRANSITION          - 1: the 1 MB map's transition build, FLASH_MAP=1M (default: $(TRANSITION))"
	@echo "  OTA_KIND            - ota: normal, from_tuya or transition (default: $(OTA_KIND))"
	@echo "  CONFIG_STR          - Device pin configuration string"
	@echo "  DEBUG               - Enable debug output (0/1, default: $(DEBUG))"
	@echo "  MCU_DUMP            - The SWD master's dump job, debug builds (0/1, default: $(MCU_DUMP))"
	@echo "  UPDDEV_PLAIN_COPY   - Update Device also with the network key alone, bench builds with MCU_DUMP=1 (0/1, default: $(UPDDEV_PLAIN_COPY))"
	@echo "  TLSRPGM_TTY         - Programmer serial port (default: $(TLSRPGM_TTY))"
	@echo ""
	@echo "Help Targets:"
	@echo "  help                - Show this help"
	@echo ""
	@echo "Output Files:"
	@echo "  ELF: $(ELF_FILE)"
	@echo "  BIN: $(BIN_FILE)"
	@echo "  LST: $(LST_FILE)"

.PHONY: check-open-dimmer check-dimmer-only check-mgmt-rtg check-downlink-hint all build clean ota ota-checks ota-max-size flash restart wipe flasher help
