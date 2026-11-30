# ==============================================================================
# Configuration Variables
# ==============================================================================

# Help target
help:
	@echo "Board-Specific Build System"
	@echo "==========================="
	@echo ""
	@echo "Device Database Build:"
	@echo "  build              - Build firmware for specified BOARD (from device_db.yaml)"
	@echo ""
	@echo "Configuration:"
	@echo "  BOARD              - Device name from device_db.yaml (default: $(BOARD))"
	@echo "  DEVICE_TYPE        - Extracted from database (current: $(DEVICE_TYPE))"
	@echo "  TRANSITION         - 1: the 1 MB map's transition build of a flash_map 1M board (-to1m files)"
	@echo "  KNOWN_OTA_VERSIONS - a 1M board: file versions its build must be above (TRANSITION=1: required, or none)"
	@echo "                       (a TRANSITION=1 update-indexes writes the pinned files zigbee2mqtt/ota/pinned_*.json;"
	@echo "                       it needs OTA_REPO=<owner/repo>: the fork whose raw links at the commit they name)"
	@echo "  MCU_DUMP, DEBUG    - 1: a bench build (src/telink/Makefile), its file names with -debug"
	@echo ""
	@echo "Generated Files:"
	@echo "  OTA Files          - Standard, Tuya migration, and force upgrade variants"
	@echo "  Z2M Indexes        - Zigbee2MQTT OTA index updates"
	@echo ""
	@echo "Example Usage:"
	@echo "  BOARD=TUYA_TS0012 make build"
	@echo "  BOARD=MOES_3_GANG_SWITCH DEVICE_TYPE=router make build"
	@echo ""

# Parse version from VERSION file
VERSION_FILE_CONTENT := $(shell cat VERSION 2>/dev/null || echo "1.0.0")

# Split semantic version
VERSION_PARTS := $(subst ., ,$(VERSION_FILE_CONTENT))
VERSION_MAJOR := $(word 1,$(VERSION_PARTS))
VERSION_MINOR := $(word 2,$(VERSION_PARTS))
VERSION_PATCH := $(word 3,$(VERSION_PARTS))

# Get git info
GIT_HASH   := $(shell git rev-parse --short HEAD 2>/dev/null || echo "")
# "+" after the hash when what goes into the image differs from that commit (changed or new
# files under src/, the board database, this file, VERSION, NVM_MIGRATIONS_VERSION): such a
# build is not the commit's, and a unit that runs one must show it (Basic swBuildId, the file
# names). Not the generated files a build or CI writes (bin/, zigbee2mqtt/, build/).
GIT_DIRTY  := $(shell git status --porcelain --untracked-files=all -- src device_db.yaml board.mk VERSION NVM_MIGRATIONS_VERSION 2>/dev/null | grep -q . && echo 1)

# Limites to 16 characters
VERSION_STR := $(shell echo "$(VERSION_FILE_CONTENT)-$(GIT_HASH)$(if $(GIT_DIRTY),+)" | cut -c1-16)

# Zigbee file version 4 bytes are:
# APP_RELEASE, APP_BUILD, STACK_RELEASE, STACK_BUILD
# We encode MAJOR.MINOR -> APP_RELEASE (in BCD format)
# PATCH -> APP_BUILD
# and STACK_RELEASE 0x30,
# STACK_BUILD is depth from main branch, to allow easy updating during feature development.
# A depth over 255 carries into STACK_RELEASE (0x30 + depth / 256, STACK_BUILD depth % 256):
# the file version keeps growing with the depth and stays 4 bytes (a plain "%02X" of the depth
# gave 3 hex digits from 256 on). Up to 255 the version is the same as before.
STACK_BUILD := $(shell git rev-list --count origin/main..HEAD 2>/dev/null || echo "0")
VERSION_PATCH_HEX := $(shell printf "%02d" $(VERSION_PATCH))
STACK_RELEASE_HEX := $(shell printf "%02X" $$((48 + $(STACK_BUILD) / 256)))
STACK_BUILD_HEX := $(shell printf "%02X" $$(($(STACK_BUILD) % 256)))
FILE_VERSION = 0x$(VERSION_MAJOR)$(VERSION_MINOR)$(VERSION_PATCH_HEX)$(STACK_RELEASE_HEX)$(STACK_BUILD_HEX)

NVM_MIGRATIONS_VERSION := $(shell cat NVM_MIGRATIONS_VERSION 2>/dev/null || echo "1")

PROJECT_NAME := tlc_switch
BOARD ?= TUYA_TS0012
DEVICE_DB_FILE := device_db.yaml

# ==============================================================================
# Database-Derived Variables
# ==============================================================================
DEVICE_TYPE ?= $(shell yq -r .$(BOARD).device_type $(DEVICE_DB_FILE))
MCU ?= $(shell yq -r .$(BOARD).mcu $(DEVICE_DB_FILE))
MCU_FAMILY := $(shell yq -r .$(BOARD).mcu_family $(DEVICE_DB_FILE))
CONFIG_STR := $(shell yq -r .$(BOARD).config_str $(DEVICE_DB_FILE))
# Datapoint map, derived from the structured dp_attributes list. Kept in a
# separate string because a single ZCL write caps at ~74 characters.
DP_CONFIG_STR := $(shell yq -r '.$(BOARD).dp_attributes // [] | map(.dp + .type + .attr + ";") | join("")' $(DEVICE_DB_FILE))
# Firmware image of an own secondary MCU carried by this board's firmware
# (src/zigbee/secondary_mcu_image.c): "true" (yq prints the YAML boolean), or empty.
SECONDARY_MCU_IMAGE := $(shell yq -r '.$(BOARD).secondary_mcu_image // ""' $(DEVICE_DB_FILE))
# A board whose endpoints are all dimmers driven by the secondary MCU: the
# firmware leaves out the GPIO buttons, LEDs, relays and battery and the
# switch, relay and cover endpoints (src/device_config/config_parser.c).
DIMMER_ONLY := $(shell yq -r '.$(BOARD).dimmer_only // ""' $(DEVICE_DB_FILE))
# The ZH-Z06 dimmers (TS110E): the virtual MCU in front of the factory dimming MCU (hk_dimmer.c).
HK_DIMMER := $(shell yq -r '.$(BOARD).hk_dimmer // ""' $(DEVICE_DB_FILE))
# A one-channel board of that family (hk_channels: 1, hk_dimmer.c HK_ONE_CHANNEL); none: both
# channels.
HK_CHANNELS := $(shell yq -r '.$(BOARD).hk_channels // ""' $(DEVICE_DB_FILE))
# A board of that family with another level frame (hk_frame: klt, hk_dimmer.c HK_KLT); none: the
# ZH-Z06 one.
HK_FRAME := $(shell yq -r '.$(BOARD).hk_frame // ""' $(DEVICE_DB_FILE))
FROM_STOCK_MANUFACTURER_ID := $(shell yq -r .$(BOARD).stock_manufacturer_id $(DEVICE_DB_FILE))
FROM_STOCK_IMAGE_TYPE := $(shell yq -r .$(BOARD).stock_image_type $(DEVICE_DB_FILE))
FIRMWARE_IMAGE_TYPE := $(shell yq -r .$(BOARD).firmware_image_type $(DEVICE_DB_FILE))
# The SDK's flash map of the firmware: 512K (the default) or 1M (the ZDMS16-2 boards), which
# src/telink/Makefile compiles the SDK's NV driver and OTA client for (-DFLASH_CAP_SIZE_1M=1).
FLASH_MAP := $(shell yq -r '.$(BOARD).flash_map // "512K"' $(DEVICE_DB_FILE))
# A 1M board's image types of its earlier 512 KB-map builds: the header types of its transition
# files (TRANSITION=1 below), in order (one per line from yq, joined by the shell function; the
# form works in jq's yq, CI's, and in mikefarah's).
TRANSITION_IMAGE_TYPES := $(shell yq -r '.$(BOARD).transition_image_types // [] | .[]' $(DEVICE_DB_FILE))

# TRANSITION=1: the 1 MB map's transition build of a 1M board. It runs the 512 KB map's firmware
# out (the NV moves to the 1 MB map at its first start-up) and is taken as that firmware's update:
# its OTA files carry the transition types in the header, below the 512 KB map's OTA limit; the
# image reports the board's own type. Without the SWD master (src/telink/Makefile). Its files:
# -to1m.zigbee and -to1m-forced.zigbee per transition type (every type after the first:
# -to1m-<type>), and -to1m-from_tuya.zigbee; no file with the board's own type in the header.
TRANSITION ?= 0

# The file version order of a 1M board (helper_scripts/check_ota_versions.py, decision 11 of the
# 1 MB plan): every OTA file of a 1M board, the transition's and every later build's, must be
# newer than every known build of its transition types, or the units on them are not offered it;
# a normal build (not TRANSITION=1) also newer than every known build of the board's own type
# (FIRMWARE_IMAGE_TYPE) and not older than its entries in the index files.
# Known: the entries of those types in OTA_VERSION_INDEXES (the index file and the pinned file
# that exist: the published transition's entries are pinned, so CI's normal builds see them
# although CI empties the index first) and KNOWN_OTA_VERSIONS (versions on units or published
# elsewhere, of any of those types, e.g. "0x11033105 0x11033110"). The transition build (built
# once, then frozen) must state them: KNOWN_OTA_VERSIONS=<versions>, or KNOWN_OTA_VERSIONS=none.
# CI states none: explicitly versioned builds on units (bench builds) are not seen there, so a
# version of theirs above CI's depth versions needs the VERSION bump of decision 11 b in the
# commit that brings the 1 MB map to CI's branch (check_ota_versions.py).
KNOWN_OTA_VERSIONS ?=
OTA_VERSION_INDEXES ?= $(wildcard zigbee2mqtt/ota/index_$(DEVICE_TYPE).json zigbee2mqtt/ota/pinned_$(DEVICE_TYPE).json)

# The transition's pinned entries (update-indexes with TRANSITION=1, the one-time publish of
# helper_scripts/ota_release_assets.py): the fork's GitHub repository, owner/repo, whose raw
# links at the build's commit they name (then moved to its release); no default (the branch's
# remote, as for the other entries, can be upstream's or none).
OTA_REPO ?=
GIT_COMMIT := $(shell git rev-parse HEAD 2>/dev/null)
# origin, which FILE_VERSION's depth is counted from (origin/main): for the transition the fork,
# as in CI (a clone of upstream counts from upstream's main: another depth)
ORIGIN_URL := $(shell git remote get-url origin 2>/dev/null)

# A bench build (MCU_DUMP=1 or DEBUG=1; src/telink/Makefile refuses its other bench switches
# without MCU_DUMP=1) has "-debug" in its file names: ota_release_assets.py publishes none of
# them, and the transition's release names are never a debug image's.
DEBUG_BUILD := $(if $(filter 1,$(MCU_DUMP) $(DEBUG)),1)
FILE_TAG := $(if $(DEBUG_BUILD),-debug)

# ==============================================================================
# Platform Configuration
# ==============================================================================
# TODO: make MCU_FAMILY lowercase in device_db.yaml and remove this line
PLATFORM_PREFIX := $(shell echo $(MCU_FAMILY) | tr A-Z a-z)

# ==============================================================================
# Path Variables
# ==============================================================================
BOARD_DIR := $(BOARD)$(if $(filter end_device,$(DEVICE_TYPE)),_END_DEVICE)
BIN_PATH := bin/$(DEVICE_TYPE)/$(BOARD_DIR)
HELPERS_PATH := ./helper_scripts

# OTA Files
ifeq ($(PLATFORM_PREFIX),silabs)
BIN_FILE := $(BIN_PATH)/$(PROJECT_NAME)-$(VERSION_STR)$(FILE_TAG).s37
else
BIN_FILE := $(BIN_PATH)/$(PROJECT_NAME)-$(VERSION_STR)$(FILE_TAG).bin
endif
OTA_FILE := $(BIN_PATH)/$(PROJECT_NAME)-$(VERSION_STR)$(FILE_TAG).zigbee
FROM_TUYA_OTA_FILE := $(BIN_PATH)/$(PROJECT_NAME)-$(VERSION_STR)$(FILE_TAG)-from_tuya.zigbee
FORCE_OTA_FILE := $(BIN_PATH)/$(PROJECT_NAME)-$(VERSION_STR)$(FILE_TAG)-forced.zigbee
# The transition files (TRANSITION=1): each transition type's "<type>:<suffix>", the suffix "" for
# the first type and "-<type>" for every other; <base><suffix>.zigbee, <base><suffix>-forced.zigbee.
TO1M_FILE_BASE := $(BIN_PATH)/$(PROJECT_NAME)-$(VERSION_STR)$(FILE_TAG)-to1m
TO1M_TYPES := $(foreach t,$(TRANSITION_IMAGE_TYPES),$(t):$(if $(filter $(t),$(firstword $(TRANSITION_IMAGE_TYPES))),,-$(t)))
ifeq ($(TRANSITION),1)
FROM_TUYA_OTA_FILE := $(BIN_PATH)/$(PROJECT_NAME)-$(VERSION_STR)$(FILE_TAG)-to1m-from_tuya.zigbee
endif

# Index Files
Z2M_INDEX_FILE := zigbee2mqtt/ota/index_$(DEVICE_TYPE).json
Z2M_FORCE_INDEX_FILE := zigbee2mqtt/ota/index_$(DEVICE_TYPE)-FORCE.json
# The pinned entry files: images that stay in the index for good, the transition build's
# (helper_scripts/make_z2m_ota_index.py --pinned; CI merges them after its builds).
PINNED_INDEX_FILE := zigbee2mqtt/ota/pinned_$(DEVICE_TYPE).json
PINNED_FORCE_INDEX_FILE := zigbee2mqtt/ota/pinned_$(DEVICE_TYPE)-FORCE.json
ifeq ($(TRANSITION),1)
Z2M_INDEX_FILE := $(PINNED_INDEX_FILE)
Z2M_FORCE_INDEX_FILE := $(PINNED_FORCE_INDEX_FILE)
endif

# Main target - builds firmware and generates all OTA files
build: drop-old-files build-firmware generate-ota-files update-indexes

# Build the firmware for the specified board
build-firmware:
ifeq ($(PLATFORM_PREFIX),silabs)
	$(MAKE) silabs/gen \
		VERSION_STR=$(VERSION_STR) \
		NVM_MIGRATIONS_VERSION=$(NVM_MIGRATIONS_VERSION) \
		FILE_VERSION=$(FILE_VERSION) \
		DEVICE_TYPE=$(DEVICE_TYPE) \
		CONFIG_STR="$(CONFIG_STR)" \
		DP_CONFIG_STR="$(DP_CONFIG_STR)" \
		IMAGE_TYPE=$(FIRMWARE_IMAGE_TYPE) \
		BIN_FILE=../../$(BIN_FILE) \
		MCU=$(MCU) 
endif
ifeq ($(PLATFORM_PREFIX),telink)
	$(MAKE) -C src/telink clean $(OTA_LINK_VARS)
endif
	$(MAKE) -C src/$(PLATFORM_PREFIX) build \
		VERSION_STR=$(VERSION_STR) \
		NVM_MIGRATIONS_VERSION=$(NVM_MIGRATIONS_VERSION) \
		FILE_VERSION=$(FILE_VERSION) \
		DEVICE_TYPE=$(DEVICE_TYPE) \
		CONFIG_STR="$(CONFIG_STR)" \
		DP_CONFIG_STR="$(DP_CONFIG_STR)" \
		$(OTA_LINK_VARS) \
		IMAGE_TYPE=$(FIRMWARE_IMAGE_TYPE) \
		BIN_FILE=../../$(BIN_FILE) \
		 -j32

drop-old-files:
	rm -f $(BIN_PATH)/*.bin
	rm -f $(BIN_PATH)/*.s37
	rm -f $(BIN_PATH)/*.zigbee

# The build's variant variables, for build-firmware and for every OTA file: the ota target of
# src/telink/Makefile links the ELF again (sdk-build is phony). The objects are not compiled
# again, but which objects are linked depends on these (a dimmer_only board leaves Green Power
# out, sdk.mk; the 1 MB map takes patched SDK objects), and so do the OTA file's size limit and
# its checks: the same values as build-firmware, or the OTA files carry another link than the
# checked one, or are checked against another map's limit.
OTA_LINK_VARS := SECONDARY_MCU_IMAGE="$(SECONDARY_MCU_IMAGE)" DIMMER_ONLY="$(DIMMER_ONLY)" HK_DIMMER="$(HK_DIMMER)" HK_CHANNELS="$(HK_CHANNELS)" HK_FRAME="$(HK_FRAME)" \
	FLASH_MAP="$(FLASH_MAP)" TRANSITION="$(TRANSITION)"

# Generate the OTA files: normal, from_tuya and forced, or in a TRANSITION=1 build the transition
# files and from_tuya. On Telink each must stay below its kind's limit (src/telink/Makefile
# OTA_KIND: the map's FLASH_OTA_IMAGE_MAX_SIZE, the 512 KB map's 0x34000 for a transition file,
# at most 0x37000 for from_tuya): the ota target fails the build otherwise.
ifeq ($(TRANSITION),1)
generate-ota-files: generate-transition-ota generate-tuya-ota
else
generate-ota-files: generate-normal-ota generate-tuya-ota generate-force-ota
endif

# A 1M board's files only after the version order check (none for the other boards).
ifeq ($(FLASH_MAP),1M)
generate-normal-ota generate-tuya-ota generate-force-ota generate-transition-ota: check-ota-versions
endif

check-ota-versions:
ifeq ($(strip $(TRANSITION_IMAGE_TYPES)),)
ifeq ($(TRANSITION),1)
	@echo "ERROR: $(BOARD) has no transition_image_types in $(DEVICE_DB_FILE)"; exit 1
else
	@echo "check-ota-versions: $(BOARD) has no transition image types: nothing to compare"
endif
else
	@python3 $(HELPERS_PATH)/check_ota_versions.py --file-version $(FILE_VERSION) \
		--types $(TRANSITION_IMAGE_TYPES) $(if $(filter 1,$(TRANSITION)),,--own-type $(FIRMWARE_IMAGE_TYPE)) \
		--index $(OTA_VERSION_INDEXES) \
		$(if $(strip $(KNOWN_OTA_VERSIONS)),--known $(KNOWN_OTA_VERSIONS)) \
		$(if $(filter 1,$(TRANSITION)),--need-known)
endif

generate-normal-ota:
	$(MAKE) $(PLATFORM_PREFIX)/ota \
		DEVICE_TYPE=$(DEVICE_TYPE) \
		$(OTA_LINK_VARS) \
		FILE_VERSION=$(FILE_VERSION) \
		OTA_KIND=normal \
		OTA_IMAGE_TYPE=$(FIRMWARE_IMAGE_TYPE) \
		OTA_FILE=../../$(OTA_FILE)

generate-tuya-ota:
ifneq ($(PLATFORM_PREFIX),silabs)  # Silabs platform does not support Tuya migration OTAs
	$(MAKE) $(PLATFORM_PREFIX)/ota \
		OTA_VERSION=0xFFFFFFFF \
		DEVICE_TYPE=$(DEVICE_TYPE) \
		$(OTA_LINK_VARS) \
		OTA_KIND=from_tuya \
		OTA_IMAGE_TYPE=$(FROM_STOCK_IMAGE_TYPE) \
		OTA_MANUFACTURER_ID=$(FROM_STOCK_MANUFACTURER_ID) \
		OTA_FILE=../../$(FROM_TUYA_OTA_FILE)
endif

generate-force-ota:
	$(MAKE) $(PLATFORM_PREFIX)/ota \
		OTA_VERSION=0xFFFFFFFF \
		DEVICE_TYPE=$(DEVICE_TYPE) \
		$(OTA_LINK_VARS) \
		OTA_KIND=normal \
		OTA_IMAGE_TYPE=$(FIRMWARE_IMAGE_TYPE) \
		OTA_FILE=../../$(FORCE_OTA_FILE)

# The transition files of a TRANSITION=1 build: per transition type a normal and a forced file
# with that type in the header (TO1M_TYPES above).
generate-transition-ota:
	@if [ -z "$(TRANSITION_IMAGE_TYPES)" ]; then \
		echo "ERROR: $(BOARD) has no transition_image_types in $(DEVICE_DB_FILE)"; exit 1; fi
	@set -e; for pair in $(TO1M_TYPES); do \
		type=$${pair%%:*}; suffix=$${pair#*:}; \
		$(MAKE) $(PLATFORM_PREFIX)/ota \
			DEVICE_TYPE=$(DEVICE_TYPE) \
			$(OTA_LINK_VARS) \
			FILE_VERSION=$(FILE_VERSION) \
			OTA_KIND=transition \
			OTA_IMAGE_TYPE=$$type \
			OTA_FILE=../../$(TO1M_FILE_BASE)$$suffix.zigbee; \
		$(MAKE) $(PLATFORM_PREFIX)/ota \
			OTA_VERSION=0xFFFFFFFF \
			DEVICE_TYPE=$(DEVICE_TYPE) \
			$(OTA_LINK_VARS) \
			OTA_KIND=transition \
			OTA_IMAGE_TYPE=$$type \
			OTA_FILE=../../$(TO1M_FILE_BASE)$$suffix-forced.zigbee; \
	done

# Update Zigbee2MQTT index files. A TRANSITION=1 build's entries go into the pinned files (above),
# never into the index: it is the frozen transition, published once (helper_scripts/
# ota_release_assets.py, given the pinned files as its index files, moves their links to the
# build's release; then they are committed to home-dimmer), which CI merges into the index after
# the builds of every run. Its from_tuya entry (-to1m-from_tuya.zigbee) is pinned too: the normal
# 1 MB build's from_tuya entry stands for the same units and wins while there is one (a stock
# conversion in one step, the SWD install included: decision 13 of the 1 MB plan); the
# transition's is the conversion image once there is none. Pinned only:
# - from a clean tree: its build id is a commit's (no "+");
# - from a release build: no MCU_DUMP / DEBUG (its file names would be "-debug" ones anyway),
#   and the linked ELF without the debug build's REARM (Basic 0xff61);
# - with the version board.mk makes (no FILE_VERSION given: a later CI build, at its depth, would
#   be below it; a VERSION bump instead, ota_release_assets.py);
# - from a commit of home-dimmer, not of home-dimmer_build (its fork-ci build step, CI's commits:
#   a version above the next CI builds', and a branch CI makes again at every build);
# - with OTA_REPO=<owner/repo>: raw links at the commit (GIT_COMMIT), never a branch's.
TRANSITION_ELF := build/telink/$(PROJECT_NAME).elf
TRANSITION_NM := telink_tools/toolchain/tc32/bin/tc32-elf-nm
update-indexes:
ifeq ($(TRANSITION),1)
	@if [ -n "$(GIT_DIRTY)" ]; then \
		echo "ERROR: the transition's pinned entries only from a clean tree ($(VERSION_STR) is no commit's build)"; exit 1; fi
	@if [ -n "$(DEBUG_BUILD)" ]; then \
		echo "ERROR: the transition's pinned entries only from a release build (MCU_DUMP and DEBUG not 1)"; exit 1; fi
	@if [ "$(origin FILE_VERSION)" = "command line" ]; then \
		echo "ERROR: the transition's pinned entries only with board.mk's own version (FILE_VERSION=$(FILE_VERSION) given): if check-ota-versions refuses that one, bump VERSION's minor in the transition's commit (decision 11 b)"; exit 1; fi
	@if grep -q "(fork build branch)" .github/workflows/build.yml 2>/dev/null || \
		git log -1 --format=%s 2>/dev/null | grep -qE "^(Update firmware files|Freeze links in OTA index files|Point OTA index files)"; then \
		echo "ERROR: the transition's pinned entries only from a commit of home-dimmer (a local branch of it), not of home-dimmer_build (fork-ci's build step, CI's commits)"; exit 1; fi
	@if ! echo "$(OTA_REPO)" | grep -qE '^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$$' || \
		! echo "$(GIT_COMMIT)" | grep -qE '^[0-9a-f]{40}$$'; then \
		echo "ERROR: the transition's pinned entries need OTA_REPO=<owner/repo> (the fork) and the commit (GIT_COMMIT '$(GIT_COMMIT)'): their links name it"; exit 1; fi
	@if ! echo "$(ORIGIN_URL)" | grep -qiE '^(https://github\.com/|git@github\.com:)$(OTA_REPO)(\.git)?/?$$'; then \
		echo "ERROR: the transition only in a clone whose origin is $(OTA_REPO) (origin: '$(ORIGIN_URL)'): its version's depth is counted from origin/main, as CI counts it"; exit 1; fi
	@if [ -e "$(TRANSITION_ELF)" ] && [ -x "$(TRANSITION_NM)" ] && \
		"$(TRANSITION_NM)" "$(TRANSITION_ELF)" | grep -qwE "nvmap_rearm|g_nvmap_rearm_cmd"; then \
		echo "ERROR: $(TRANSITION_ELF) is a debug transition (nvmap_rearm): build the release one again"; exit 1; fi
	@set -e; for pair in $(TO1M_TYPES); do suffix=$${pair#*:}; \
		python3 $(HELPERS_PATH)/make_z2m_ota_index.py --db_file $(DEVICE_DB_FILE) --base-url https://github.com/$(OTA_REPO)/raw/$(GIT_COMMIT) $(TO1M_FILE_BASE)$$suffix.zigbee $(Z2M_INDEX_FILE) --board $(BOARD); \
		python3 $(HELPERS_PATH)/make_z2m_ota_index.py --db_file $(DEVICE_DB_FILE) --base-url https://github.com/$(OTA_REPO)/raw/$(GIT_COMMIT) $(TO1M_FILE_BASE)$$suffix-forced.zigbee $(Z2M_FORCE_INDEX_FILE) --board $(BOARD); \
	done
else
	@python3 $(HELPERS_PATH)/make_z2m_ota_index.py --db_file $(DEVICE_DB_FILE) $(OTA_FILE) $(Z2M_INDEX_FILE) --board $(BOARD)
endif
ifneq ($(PLATFORM_PREFIX),silabs)  # Silabs platform does not support Tuya migration OTAs
ifneq ($(FROM_STOCK_MANUFACTURER_ID),null)
ifneq ($(FROM_STOCK_IMAGE_TYPE),null)
	@python3 $(HELPERS_PATH)/make_z2m_ota_index.py --db_file $(DEVICE_DB_FILE) $(if $(filter 1,$(TRANSITION)),--base-url https://github.com/$(OTA_REPO)/raw/$(GIT_COMMIT)) $(FROM_TUYA_OTA_FILE) $(Z2M_INDEX_FILE) --board $(BOARD)
endif
endif
endif
ifneq ($(TRANSITION),1)
	@python3 $(HELPERS_PATH)/make_z2m_ota_index.py --db_file $(DEVICE_DB_FILE) $(FORCE_OTA_FILE) $(Z2M_FORCE_INDEX_FILE) --board $(BOARD)
endif


flash_telink: build-firmware
	@echo "Flashing $(BIN_FILE) to device via $(TLSRPGM_TTY)"
	$(MAKE) telink/flasher ARGS="-t25 -a 20 --mrst we 0 ../../$(BIN_FILE)"

.PHONY: help build build-firmware drop-old-files generate-ota-files generate-normal-ota generate-tuya-ota generate-force-ota generate-transition-ota check-ota-versions update-indexes clean_z2m_index update_converters update_zha_quirk update_homed_extension update_supported_devices freeze_ota_links

