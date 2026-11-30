# Stub build configuration
HOST_CC            ?= gcc
SRC_DIR            := ..
BUILD_DIR          := ../../build/stub
BINARY             := $(BUILD_DIR)/stub_device

CONFIG ?= X;Y;BA0u;LA1;SA2u;RA3;IA4;

# Carried secondary-MCU image (tests build a variant with a changed one)
MCU_IMAGE_SRC ?= $(SRC_DIR)/zigbee/secondary_mcu_image.c

# Default target
help:
	@echo "Stub Device Build System"
	@echo "========================"
	@echo ""
	@echo "Build Targets:"
	@echo "  build              - Compile the stub device binary for host testing"
	@echo ""
	@echo "Run Targets:"
	@echo "  run                - Build and run the stub device in interactive mode"
	@echo ""
	@echo "Cleanup:"
	@echo "  clean              - Remove build artifacts and NVM data"
	@echo ""
	@echo "About:"
	@echo "  The stub device provides a host-native simulation environment"
	@echo "  for testing Zigbee device functionality without hardware."
	@echo "  It includes a REPL interface and Python test integration."
	@echo ""
	@echo "Usage Example:"
	@echo "  make build         # Compile stub device"
	@echo "  make run           # Run interactively"
	@echo ""

# Source files for stub build
SOURCES := \
	$(SRC_DIR)/app.c \
	$(SRC_DIR)/zigbee/poll_control_cluster.c \
	$(SRC_DIR)/stub/main.c \
	$(SRC_DIR)/stub/hal/gpio.c \
	$(SRC_DIR)/stub/hal/system.c \
	$(SRC_DIR)/stub/hal/timer.c \
	$(SRC_DIR)/stub/hal/tasks.c \
	$(SRC_DIR)/stub/hal/nvm.c \
	$(SRC_DIR)/stub/hal/adc.c \
	$(SRC_DIR)/stub/hal/uart.c \
	$(SRC_DIR)/stub/hal/zigbee.c \
	$(SRC_DIR)/stub/hal/ota.c \
	$(SRC_DIR)/stub/hal/swd_io.c \
	$(SRC_DIR)/stub/hal/swd_target.c \
	$(SRC_DIR)/base_components/swd.c \
	$(SRC_DIR)/zigbee/mcu_flasher.c \
	$(SRC_DIR)/zigbee/secondary_mcu_boot.c \
	$(SRC_DIR)/stub/simple_repl.c \
	$(SRC_DIR)/stub/stub_app.c \
	$(SRC_DIR)/stub/commands.c \
	$(SRC_DIR)/stub/machine_io.c \
	$(SRC_DIR)/base_components/led.c \
	$(SRC_DIR)/base_components/relay.c \
	$(SRC_DIR)/base_components/button.c \
	$(SRC_DIR)/base_components/battery.c \
	$(SRC_DIR)/base_components/network_indicator.c \
	$(SRC_DIR)/device_config/config_parser.c \
	$(SRC_DIR)/device_config/config_nv.c \
	$(SRC_DIR)/device_config/device_params_nv.c \
	$(SRC_DIR)/device_config/reset.c \
	$(SRC_DIR)/device_config/nvm_migrations.c \
	$(SRC_DIR)/zigbee/basic_cluster.c \
	$(SRC_DIR)/zigbee/tuya_secondary_mcu.c \
	$(SRC_DIR)/zigbee/hk_dimmer.c \
	$(SRC_DIR)/zigbee/hk_fader.c \
	$(SRC_DIR)/zigbee/tuya_mcu_diag.c \
	$(SRC_DIR)/zigbee/tuya_mcu_app.c \
	$(SRC_DIR)/zigbee/tuya_mcu_ota.c \
	$(SRC_DIR)/zigbee/crc32_nibble.c \
	$(SRC_DIR)/zigbee/stock_nv.c \
	$(SRC_DIR)/zigbee/nwk_sec.c \
	$(SRC_DIR)/zigbee/tclk_check.c \
	$(SRC_DIR)/zigbee/downlink_hint.c \
	$(SRC_DIR)/zigbee/factory_identity.c \
	$(MCU_IMAGE_SRC) \
	$(SRC_DIR)/zigbee/dimmer_cluster.c \
	$(SRC_DIR)/zigbee/scene_cluster.c \
	$(SRC_DIR)/zigbee/tuya_dp_relay.c \
	$(SRC_DIR)/zigbee/dp_attr.c \
	$(SRC_DIR)/zigbee/relay_cluster.c \
	$(SRC_DIR)/zigbee/switch_cluster.c \
	$(SRC_DIR)/zigbee/group_cluster.c \
	$(SRC_DIR)/zigbee/general_commands.c \
	$(SRC_DIR)/zigbee/cover_switch_cluster.c \
	$(SRC_DIR)/zigbee/cover_cluster.c \
	$(SRC_DIR)/zigbee/battery_cluster.c

INCLUDES := \
	-I$(SRC_DIR) \
	-I$(SRC_DIR)/include

CFLAGS := -Wall -Wno-unused-parameter -Wno-unused-variable -g -O0 \
    -DHAL_STUB -DSTACK_BUILD=1001 -D_DEFAULT_SOURCE -DVERSION_STR="0.0.0" \
	-DNVM_MIGRATIONS_VERSION=1 -DSECONDARY_MCU_IMAGE -DMCU_FLASHER_DUMP -DDIMMER_SCENES -DDIMMER_BINDINGS -DTUYA_MCU_SLOW_VALUE_ANSWERS -DHK_DIMMER \
	-DDIMMER_REMOTE_HOLD \
	-std=c99

LDFLAGS := -lpthread

# NO_MCU_FLASHER=1: the shape of the 1 MB map's transition build (src/telink/Makefile
# TRANSITION=1): without the SWD master, its bit protocol and the carried PY32 bootloader; the
# carried app stays. The stub's PY32 model and pin layer (stub/hal/swd_*.c) stay: nothing drives
# them then (tests/test_no_mcu_flasher.py).
NO_MCU_FLASHER ?=
ifeq ($(NO_MCU_FLASHER),1)
SOURCES := $(filter-out $(SRC_DIR)/base_components/swd.c $(SRC_DIR)/zigbee/mcu_flasher.c \
	$(SRC_DIR)/zigbee/secondary_mcu_boot.c,$(SOURCES))
CFLAGS += -DNO_MCU_FLASHER
endif

# e.g. EXTRA_CFLAGS="-fsanitize=address,undefined -fno-sanitize-recover=all"
EXTRA_CFLAGS ?=

# Build targets
$(BUILD_DIR):
	mkdir -p $(BUILD_DIR)

build: $(BUILD_DIR)
	$(HOST_CC) $(CFLAGS) $(EXTRA_CFLAGS) $(INCLUDES) $(SOURCES) -o $(BINARY) $(LDFLAGS) $(EXTRA_CFLAGS)
	@echo "Stub binary built: $(BINARY)"

build_end_device: $(BUILD_DIR)
	$(HOST_CC) $(CFLAGS) $(EXTRA_CFLAGS) -DEND_DEVICE $(INCLUDES) $(SOURCES) -o $(BUILD_DIR)/stub_end_device $(LDFLAGS) $(EXTRA_CFLAGS)
	@echo "End device stub binary built: $(BUILD_DIR)/stub_end_device"

run: build
	./$(BINARY) --device-config "$(CONFIG)"

clean:
	rm -rf $(BUILD_DIR)
	rm -rf ../../stub_nvm_data

.PHONY: help build run test clean