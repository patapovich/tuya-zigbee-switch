"""The dimmers under ZHA, with no radio (zha_harness.py): a ZHA gateway with this
repository's quirk file gets a module whose Zigbee side is the stub firmware, for
every dimmer build. What ZHA then shows, and what a change in ZHA does to the
firmware, is checked from both ends: the entity in ZHA and the attribute in the
firmware.

It runs the ZHA of tests/requirements-zha.txt (the versions a Home Assistant
release pins). Without those packages the whole module is skipped.

The module is as it is right after power-up, with the time frozen: its dimmer
chip has said nothing yet and answers nothing here. So a setting the chip keeps
(CHIP_KEPT) is only checked for being taken; what the chip makes of it is in
test_dimmer_mcu.py, test_own_mcu.py and test_hk_dimmer.py.

What it cannot tell: pairing, the interview, an OTA update and reporting need a
radio, and so does everything about timing."""

import logging

import pytest

pytest.importorskip("zha", reason="needs tests/requirements-zha.txt")
pytest.importorskip("zhaquirks", reason="needs tests/requirements-zha.txt")

import zha_harness as zh  # noqa: E402
import zhaquirks  # noqa: E402
from test_dimmer_only import dimmer_only_boards  # noqa: E402
from zigpy.zcl import foundation  # noqa: E402

ON_OFF, LEVEL_CONTROL = 0x0006, 0x0008
ATTR_ON_OFF = ATTR_CURRENT_LEVEL = 0x0000
DIMMABLE_LIGHT = 0x0101
SETTINGS = ("number", "select", "switch")

# What ZHA shows for one dimmer channel, by translation key: the light and its
# settings. All but the switch type are ZHA's own entities for the standard
# attributes the firmware has; the switch type is the quirk's (<n> is the
# endpoint).
CHANNEL = {
    "light": {"light"},
    "number": {"minimum_dimming_level", "maximum_dimming_level", "on_level",
               "start_up_current_level", "default_move_rate"},
    "select": {"start_up_on_off", "dimmer_switch_type_<n>"},
    "switch": set(),
}
# And once for the module, on its first endpoint.
MODULE = {"number": {"multi_press_reset_count"}}
# Kept by the dimmer chip: the firmware passes a write on and shows what the chip
# then reports (a value the chip does not have comes back as one it has).
CHIP_KEPT = {"start_up_current_level", "start_up_on_off"}


def builds() -> dict[str, tuple[str, str]]:
    """Board -> (config, DP config), one board for each dimmer build: the boards
    after the first with a config are its twins, with the same firmware."""
    seen, out = set(), {}
    for board, build in dimmer_only_boards().items():
        if build not in seen:
            seen.add(build)
            out[board] = build
    return out


@pytest.fixture(scope="session")
def quirks(tmp_path_factory):
    return zh.write_quirk(tmp_path_factory.mktemp("zha") / "custom_zha_quirks")


@pytest.fixture(params=sorted(builds()))
def zha(request, quirks, tmp_path, monkeypatch):
    # No SWD wires in the PY32 model, as in test_dimmer_only.py: with them the automatic
    # install would start at power-up.
    monkeypatch.setenv("SWD_TARGET_CONNECT", "0")
    config, dp_config = builds()[request.param]
    with zh.running(config, dp_config, quirks, tmp_path) as bench:
        yield bench


def channels(zha) -> list[int]:
    return [endpoint for endpoint, layout in zha.layout.items()
            if layout.device_type == DIMMABLE_LIGHT]


def firmware(zha, endpoint: int, cluster: int, attribute: int) -> int:
    return int(zha.firmware.read_zigbee_attr(endpoint, cluster, attribute))


def at_start(zha) -> dict[tuple[int, int, int], str]:
    """Every attribute's value in the firmware, as the stub prints it."""
    return {(endpoint, cluster, attribute): zha.firmware.read_zigbee_attr(endpoint, cluster, attribute)
            for endpoint, layout in zha.layout.items()
            for cluster, attributes in layout.server.items() for attribute in attributes}


def written(zha, change) -> tuple[int, int, int]:
    """Make a change of a setting: the (endpoint, cluster, attribute) it wrote."""
    before = len(zha.bridge.frames)
    zha.run(change)
    writes = [frame for frame in zha.bridge.frames[before:] if frame.kind == "write"]
    assert len(writes) == 1 and len(writes[0].attributes) == 1, writes
    return writes[0].endpoint, writes[0].cluster, writes[0].attributes[0][0]


def backing(zha, entity) -> tuple[int, int, int]:
    """(endpoint, cluster, attribute) behind a setting: where a write of the
    value it already has goes."""
    if str(entity.PLATFORM) == "number":
        return written(zha, entity.async_set_native_value(entity.native_value))
    if str(entity.PLATFORM) == "select":
        return written(zha, entity.async_select_option(entity.current_option))
    return written(zha, entity.async_turn_on() if entity.state.state else entity.async_turn_off())


def test_the_quirk_file_loads_in_zha(quirks, caplog):
    """ZHA logs a quirk file it cannot import and goes on without it."""
    with caplog.at_level(logging.WARNING):
        zhaquirks.setup(str(quirks))
    assert [record.getMessage() for record in caplog.records
            if record.levelno >= logging.ERROR] == []


def test_there_is_a_build_for_each_dimmer_family():
    assert {"MODULE_AVATTO_ZDMS16_2", "MODULE_TUYA_TS110E_3MPWQZUU"} <= set(builds())


def test_zha_uses_the_quirk_for_the_module(zha):
    manufacturer, model = zha.module.manufacturer, zha.module.model
    assert zha.module.quirk_applied
    assert manufacturer in zha.module.quirk_class and model in zha.module.quirk_class


def test_each_channel_is_a_light_and_no_other_endpoint_is(zha):
    assert channels(zha)
    assert sorted(light.unique_id for light in zha.entities("light")) == [
        f"{zh.MODULE_IEEE}-{endpoint}" for endpoint in channels(zha)]


def test_what_zha_shows_for_the_module(zha):
    shown = {platform: sorted(entity.translation_key for entity in zha.entities(platform))
             for platform in CHANNEL}
    expected = {
        platform: sorted([key.replace("<n>", str(endpoint)) for endpoint in channels(zha)
                          for key in keys] + list(MODULE.get(platform, ())))
        for platform, keys in CHANNEL.items()}
    assert shown == expected


def test_every_setting_of_the_quirk_is_an_attribute_of_the_firmware(zha):
    for setting in zha.module.quirk_metadata.entity_metadata:
        cluster = zha.module.device.endpoints[setting.endpoint_id].in_clusters[setting.cluster_id]
        attribute = cluster.find_attribute(setting.attribute_name).id
        assert attribute in zha.layout[setting.endpoint_id].server[setting.cluster_id], (
            setting.translation_key)
        shown = [entity for entity in zha.entities(str(setting.entity_platform.value))
                 if entity.translation_key == setting.translation_key]
        assert len(shown) == 1, setting.translation_key


def test_no_setting_shows_twice(zha):
    """As min and max level did: the quirk had a number for each, and so has ZHA."""
    seen = {}
    for entity in (entity for platform in SETTINGS for entity in zha.entities(platform)):
        seen.setdefault(backing(zha, entity), []).append(entity.translation_key)
    assert {where: keys for where, keys in seen.items() if len(keys) > 1} == {}
    assert zha.bridge.refused("write") == []


def test_a_number_shows_the_firmware_value_and_a_change_reaches_the_firmware(zha):
    start = at_start(zha)
    for entity in zha.entities("number"):
        shown = entity.native_value
        # Ten away, not one: the two-channel TS110E raises a minimum level below 3 to 3.
        new = shown + 10 if shown + 10 <= entity.native_max_value else shown - 10
        where = written(zha, entity.async_set_native_value(new))
        assert int(start[where]) == shown, entity.translation_key
        assert entity.native_value == new
        if entity.translation_key not in CHIP_KEPT:
            assert firmware(zha, *where) == new, entity.translation_key
    assert zha.bridge.refused("write") == []


def test_every_option_of_a_select_reaches_the_firmware(zha):
    own = {setting.translation_key: setting.enum
           for setting in zha.module.quirk_metadata.entity_metadata if hasattr(setting, "enum")}
    for entity in zha.entities("select"):
        where = backing(zha, entity)
        values = {}
        for option in entity.state.options:
            zha.run(entity.async_select_option(option))
            assert entity.current_option == option
            values[option] = firmware(zha, *where)
        if entity.translation_key not in CHIP_KEPT:
            assert len(set(values.values())) == len(values), (entity.translation_key, values)
        if entity.translation_key in own:       # the quirk's own: its enum is the firmware's
            assert values == {member.name: int(member)
                              for member in own[entity.translation_key]}
    assert zha.bridge.refused("write") == []


def test_a_light_switches_and_dims_its_channel(zha):
    for endpoint in channels(zha):
        light = zha.entity("light", f"-{endpoint}")
        zha.run(light.async_turn_on(brightness=128))
        assert (firmware(zha, endpoint, ON_OFF, ATTR_ON_OFF),
                firmware(zha, endpoint, LEVEL_CONTROL, ATTR_CURRENT_LEVEL)) == (1, 128)
        assert (light.state.on, light.state.brightness) == (True, 128)
        zha.run(light.async_turn_off())
        assert firmware(zha, endpoint, ON_OFF, ATTR_ON_OFF) == 0 and light.state.on is False
        zha.run(light.async_turn_on())
        assert firmware(zha, endpoint, ON_OFF, ATTR_ON_OFF) == 1 and light.state.on is True
        others = [other for other in channels(zha) if other != endpoint]
        assert all(firmware(zha, other, ON_OFF, ATTR_ON_OFF) == 0 for other in others)
        zha.run(light.async_turn_off())
    assert [frame for frame in zha.bridge.frames if frame.cluster in (ON_OFF, LEVEL_CONTROL)
            and frame.kind == "command" and frame.status != foundation.Status.SUCCESS] == []


def test_the_firmware_has_every_attribute_zha_asks_a_report_of(zha):
    assert [frame for frame in zha.bridge.frames if frame.kind == "report"]
    assert zha.bridge.refused("report") == []
