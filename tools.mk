help:
	@echo "Tools Makefile - Integration and Documentation Commands"
	@echo ""
	@echo "Available targets:"
	@echo ""
	@echo "  Zigbee2MQTT:"
	@echo "    clean_z2m_index        - Clear all Zigbee2MQTT OTA index files"
	@echo "    merge_pinned_ota_index - Add the pinned entries (zigbee2mqtt/ota/pinned_*.json) to the index files"
	@echo "    experimental_ota_index - Write the experimental index (the default one plus the experimental boards)"
	@echo "    update_converters      - Generate Z2M converter files based on device database"
	@echo "    freeze_ota_links       - Replace branch refs with commit hashes in OTA indices"
	@echo ""
	@echo "  ZHA:"
	@echo "    update_zha_quirk       - Generate ZHA quirks file from device database"
	@echo ""
	@echo "  HOMEd:"
	@echo "    update_homed_extension - Generate HOMEd extension file from device database"
	@echo ""
	@echo "  Documentation:"
	@echo "    update_supported_devices - Generate supported devices documentation"
	@echo ""
	@echo "  Development Utilities:"
	@echo "    unused_image_type      - Show next available firmware image type ID"
	@echo ""


# Clear all Zigbee2MQTT index files
clean_z2m_index:
	@echo "[]" > zigbee2mqtt/ota/index_router-FORCE.json
	@echo "[]" > zigbee2mqtt/ota/index_end_device-FORCE.json
	@echo "[]" > zigbee2mqtt/ota/index_router.json
	@echo "[]" > zigbee2mqtt/ota/index_end_device.json
	@echo "[]" > zigbee2mqtt/ota/index_router-EXPERIMENTAL.json

# Add the pinned entries to the index files: images kept in the index for good (the 1 MB flash
# map's transition build, board.mk TRANSITION=1), which clean_z2m_index empties with the rest.
# After the builds: an entry of the builds that offers an image to the same units wins
# (helper_scripts/make_z2m_ota_index.py --pinned). A pinned file that does not exist adds nothing.
merge_pinned_ota_index:
	@for t in router end_device; do for f in "" -FORCE; do \
		python3 helper_scripts/make_z2m_ota_index.py --pinned zigbee2mqtt/ota/pinned_$$t$$f.json \
			zigbee2mqtt/ota/index_$$t$$f.json || exit 1; \
	done; done

# The experimental index: the default router index plus the conversion entries of the
# experimental boards (device_db experimental: true: untested names that only this index offers
# an image to; helper_scripts/make_z2m_ota_index.py --experimental). After everything that
# writes the default index: the builds, the pinned merge, the links (freeze_ota_links or the
# release assets). A user opts in by setting this file as Zigbee2MQTT's OTA index.
experimental_ota_index:
	@python3 helper_scripts/make_z2m_ota_index.py --experimental --db_file device_db.yaml \
		zigbee2mqtt/ota/index_router.json zigbee2mqtt/ota/index_router-EXPERIMENTAL.json

# Update Zigbee2MQTT converter files
update_converters:
	python3 helper_scripts/make_z2m_tuya_converters.py device_db.yaml \
		> zigbee2mqtt/converters/tuya_with_ota.js 
	python3 helper_scripts/make_z2m_tuya_converters.py --z2m-v1 device_db.yaml \
		> zigbee2mqtt/converters_v1/tuya_with_ota.js 
	python3 helper_scripts/make_z2m_custom_converters.py device_db.yaml \
		> zigbee2mqtt/converters/switch_custom.js 
	python3 helper_scripts/make_z2m_custom_converters.py --z2m-v1 device_db.yaml \
		> zigbee2mqtt/converters_v1/switch_custom.js 


update_zha_quirk:
	python3 helper_scripts/make_zha_quirk.py device_db.yaml > zha/switch_quirk.py


update_homed_extension:
	python3 helper_scripts/make_homed_extension.py device_db.yaml > homed/tuya-custom.json


update_supported_devices:
	python3 helper_scripts/make_supported_devices.py device_db.yaml > docs/supported_devices.md 


freeze_ota_links:
	sed -i "s|refs\/heads\/$(shell git branch --show-current)|$(shell git rev-parse HEAD)|g" zigbee2mqtt/ota/*.json 


unused_image_type:
	@yq '[.[] | .firmware_image_type] | max + 1' device_db.yaml