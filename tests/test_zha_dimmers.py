"""The dimmers under ZHA, with no radio (zha_harness.py): a ZHA gateway with this
repository's quirk file gets a module whose Zigbee side is the stub firmware, for
every dimmer build. What ZHA then shows, and what a change in ZHA does to the
firmware, is checked from both ends: the entity in ZHA and the attribute in the
firmware.

It runs the ZHA of tests/requirements-zha.txt (the versions a Home Assistant
release pins). Without those packages the whole module is skipped.

Each board runs on the stub built as its firmware is (the TS110E's flags for the
boards with its virtual MCU), with its dimming MCU behind it: Open Dimmer 2.2.8
on the AVATTO boards (own_mcu.py), the module's own on the TS110E. The MCU has
made its first contact before ZHA meets the module and answers after every call.

What it cannot tell: pairing, the interview, an OTA update and reporting need a
radio, and so does everything about timing. A report that a test needs (a wall
switch gesture) is the harness's own, with the value the firmware has; that ZHA
bound the cluster and set its reporting is checked, that the firmware then
sends is not."""

import logging
import re
import subprocess

import pytest
import yaml

pytest.importorskip("zha", reason="needs tests/requirements-zha.txt")
pytest.importorskip("zhaquirks", reason="needs tests/requirements-zha.txt")

import zha_harness as zh  # noqa: E402
import zhaquirks  # noqa: E402
from own_mcu import LAMP_COMP_BUILD, own_mcu_contact  # noqa: E402
from test_dimmer_only import dimmer_only_boards  # noqa: E402
from test_hk_dimmer_ts110e_build import FLAGS  # noqa: E402
from tuya_mcu import enum_dp, mcu_report, pump, take_tx  # noqa: E402
from zigpy.zcl import foundation  # noqa: E402

BASIC, ON_OFF, SWITCH_CFG, LEVEL_CONTROL, BALLAST = 0x0000, 0x0006, 0x0007, 0x0008, 0x0301
MULTISTATE_INPUT, ATTR_PRESENT_VALUE = 0x0012, 0x0055
ATTR_ON_OFF = ATTR_CURRENT_LEVEL = 0x0000
DIMMABLE_LIGHT = 0x0101
SETTINGS = ("number", "select", "switch")
DB = yaml.safe_load((zh.ROOT / "device_db.yaml").read_text())

# What ZHA shows for one dimmer channel of its own accord, by translation key: the
# light and the settings ZHA has for the standard attributes the firmware has. (Not its
# start-up behaviour list: the quirk has one in its place, without the toggle.)
CHANNEL = {
    "light": {"light"},
    "number": {"minimum_dimming_level", "maximum_dimming_level", "on_level",
               "start_up_current_level", "default_move_rate"},
    "select": set(),
    "switch": set(),
    "sensor": set(),
    "binary_sensor": set(),
}
# And once for the module: the quirk's setting on its first endpoint, ZHA's link sensors.
MODULE = {"number": {"multi_press_reset_count"}, "sensor": {"rssi", "lqi"}}
# And on a module with Open Dimmer's dimming MCU (the AVATTO ZDMS16): its readings (as the
# converter's mcu_version, mcu_firmware, mcu_build and health report) and the two-wire link's
# status and controls (mcu_flasher).
OPEN_DIMMER_MODULE = {
    "sensor": {"mcu_version", "mcu_firmware", "mcu_build", "mcu_uptime", "mcu_reset_cause",
               "mcu_zero_cross_losses", "mcu_uart_rx_losses", "mcu_temperature", "mcu_flasher_status"},
    "binary_sensor": {"mcu_settings_ring_moved"},
    "select": {"mcu_flasher", "mcu_flasher_confirm"},
}
# Attributes the quirk keeps in ZHA's cache, not the firmware's (OpenDimmerBasicCluster).
QUIRKS_OWN = {
    (BASIC, 0xffa0): "mcu_firmware: worked out from the version and the flasher's status",
    (BASIC, 0xffa1): "the job chosen for confirmation, written to the module as its name (0xff52)",
}
# Commands, not settings: a write starts a job of the two-wire link (or confirms one).
COMMANDS = {"mcu_flasher", "mcu_flasher_confirm"}
MCU_VERSION, MCU_HEALTH, MCU_FLASHER_STATUS, MCU_FLASHER, MCU_FLASHER_CONFIRM, MCU_BUILD = (
    0xff12, 0xff48, 0xff50, 0xff51, 0xff52, 0xff5f)

# The quirk's entities of a channel, as dimmer_<name>_<endpoint>: the names of the
# Zigbee2MQTT converter's settings (the two remote settings are one list here).
QUIRK = {
    "number": {"countdown", "on_level_local", "brightness_fade_time", "start_boost",
               "lamp_compensation", "fade_on_time", "fade_off_time", "fade_off_slow_zone",
               "hold_time", "hold_slow_zone"},
    "select": {"switch_type", "switch_mode", "remote_like_wall_switch", "bind_mode",
               "double_press_action", "triple_press_action", "dimming_curve", "start_up"},
    "switch": {"fast_press", "long_press_from_off", "double_tap_full", "execute_if_off"},
    "sensor": {"action"},
}
# More of them on the TS110E (its virtual MCU's), and on a module with two channels.
QUIRK_TS110E = {"number": {"start_boost_level", "start_boost_fade", "mcu_ramp"}}
QUIRK_TWO_CHANNELS = {"number": {"follow_on_level", "follow_off_level"}, "select": {"follow"}}

# The attributes of a channel that are the firmware's own (0xffXX on the channel's
# clusters, and the per-channel ones on Basic) and no setting in ZHA, with the reason.
NOT_IN_ZHA = {
    (BALLAST, 0xff12): "custom curve, a table of 17 numbers: the quirk builder has no text entity",
    (BASIC, 0xff3a): "the TS110E's custom curve of channel 1: as above",
    (BASIC, 0xff3b): "the TS110E's custom curve of channel 2: as above",
}
# What each list of the quirk offers and the value the firmware has for it (the firmware's
# own numbers: src/zigbee/dimmer_cluster.c, the dimming curves' device_db.yaml).
PRESS_ACTIONS = {"No action": 0, "Full": 1, "Off": 2, "Scene 1": 3, "Scene 2": 4}
OPTIONS = {
    "switch_type": {"Toggle": 0, "State": 1, "Momentary": 2},
    "switch_mode": {"Normal": 0, "Detached": 1, "Off": 2},
    "remote_like_wall_switch": {"Off": 0, "Hold": 1, "Double tap": 2, "Hold and double tap": 3},
    "bind_mode": {"Auto": 0, "Off": 1, "Mirror": 2, "Remote": 3},
    "double_press_action": PRESS_ACTIONS,
    "triple_press_action": PRESS_ACTIONS,
    "dimming_curve": {"Linear": 0, "Led": 1, "Led soft": 2, "Incandescent": 3, "Led deep": 4,
                      "Led deeper": 5, "Custom": 6},
    "start_up": {"Off": 0, "On": 1, "Previous": 255},
    # (by the channel: the other one, as its number)
    "follow": {1: {"Off": 0, "Channel 2": 2}, 2: {"Off": 0, "Channel 1": 1}},
}

# With one channel there is no other channel to follow (the firmware has the attributes).
NOT_IN_ZHA_WITH_ONE_CHANNEL = {(SWITCH_CFG, attribute) for attribute in (0xff17, 0xff18, 0xff19)}
CHANNEL_CLUSTERS = (ON_OFF, SWITCH_CFG, LEVEL_CONTROL, BALLAST)
GESTURES = ("single", "double", "triple", "hold", "release", "press")
PER_CHANNEL_ON_BASIC = range(0xff30, 0xff40)


def builds() -> dict[str, tuple[str, str]]:
    """Board -> (config, DP config), one board for each dimmer build: the boards
    after the first with a config are its twins, with the same firmware."""
    seen, out = set(), {}
    for board, build in dimmer_only_boards().items():
        if build not in seen:
            seen.add(build)
            out[board] = build
    return out


def virtual_mcu(board: str) -> bool:
    """The TS110E's: the dimming logic is the module's own."""
    return bool(DB[board].get("hk_dimmer"))


def stub_flags(board: str) -> str | None:
    """The flags of a stub built as the board's firmware is (src/telink/Makefile); None: the
    stub of the other tests, which has what an AVATTO board's firmware has."""
    entry = DB[board]
    if not entry.get("hk_dimmer"):
        return None
    return (FLAGS + (" -DHK_KLT" if entry.get("hk_frame") == "klt" else "")
            + (" -DHK_ONE_CHANNEL" if entry.get("hk_channels") == 1 else ""))


CHIPS = {}          # the stub's process -> the Open Dimmer model behind it


def open_dimmer(proc, device):
    """Open Dimmer 2.2.8 on the dimming MCU, after its first contact."""
    CHIPS[proc] = own_mcu_contact(proc, device, build=LAMP_COMP_BUILD)
    return CHIPS[proc].serve


def a_gesture(zha, gesture: int, endpoint: int = 1) -> None:
    """A gesture of a channel's wall switch reaches the firmware: Open Dimmer tells of it
    (DP 105 / 106); the TS110E's module sees the switch itself, a short press (a single)."""
    if not virtual_mcu(zha.board):
        mcu_report(zha.proc, enum_dp(104 + endpoint, gesture))
        return
    assert gesture == 1 and endpoint == 1
    pin = next(token for token in zha.config.split(";") if token.startswith("HK"))[2:4]
    zha.firmware.press_button(pin)
    zha.settle(100)
    zha.firmware.release_button(pin)
    zha.settle(1500)                                   # (past the wait for a second press)


def module_alone(proc, device):
    """The TS110E after its start: time for what the module does on its own (what it sends
    to its dimming MCU goes nowhere: that one never answers)."""
    def passes(ms: int = 300) -> None:
        for _ in range(ms // 50):
            device.step_time(50)
            pump(proc)
            take_tx(proc)
    passes(5000)
    return passes


@pytest.fixture(scope="session")
def quirks(tmp_path_factory):
    return zh.write_quirk(tmp_path_factory.mktemp("zha") / "custom_zha_quirks")


@pytest.fixture(scope="session")
def stub_of(tmp_path_factory):
    """Board -> the stub built as its firmware is. The TS110E family's are builds of their own
    (test_hk_dimmer_ts110e_build.py, and the one-channel and KLT ones): the stub of the other
    tests has every feature, and so not every attribute of those boards' channels."""
    built = {}

    def stub(board: str):
        flags = stub_flags(board)
        if flags is None:
            return zh.STUB
        if flags not in built:
            built[flags] = tmp_path_factory.mktemp("zha_stub") / "stub_device"
            subprocess.run(["make", "-s", "-C", str(zh.ROOT / "src/stub"), "build",
                            f"BINARY={built[flags]}", flags], check=True, capture_output=True)
        return built[flags]
    return stub


@pytest.fixture(params=sorted(builds()))
def zha(request, quirks, stub_of, tmp_path, monkeypatch):
    # No SWD wires in the PY32 model, as in test_dimmer_only.py: with them the automatic
    # install would start at power-up.
    monkeypatch.setenv("SWD_TARGET_CONNECT", "0")
    config, dp_config = builds()[request.param]
    chip = module_alone if virtual_mcu(request.param) else open_dimmer
    with zh.running(config, dp_config, quirks, tmp_path, stub_of(request.param), chip) as bench:
        bench.board, bench.config = request.param, config
        yield bench
        CHIPS.pop(bench.proc, None)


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
    return written(zha, entity.async_turn_on() if entity.is_on else entity.async_turn_off())


def quirk_settings(zha) -> dict[str, tuple]:
    """Translation key -> (metadata, (endpoint, cluster, attribute)) of the quirk's settings."""
    out = {}
    for setting in zha.module.quirk_metadata.entity_metadata:
        cluster = zha.module.device.endpoints[setting.endpoint_id].in_clusters[setting.cluster_id]
        attribute = cluster.find_attribute(setting.attribute_name).id
        out[setting.translation_key] = setting, (setting.endpoint_id, setting.cluster_id, attribute)
    return out


def own(zha, platform: str) -> list:
    """The quirk's own settings of the channels, of one kind."""
    return [entity for entity in zha.entities(platform)
            if entity.translation_key.startswith("dimmer_")]


def expected_of_the_quirk(zha, platform: str) -> set[str]:
    names = set(QUIRK.get(platform, ()))
    if virtual_mcu(zha.board):
        names |= QUIRK_TS110E.get(platform, set())
    if len(channels(zha)) > 1:
        names |= QUIRK_TWO_CHANNELS.get(platform, set())
    return {f"dimmer_{name}_{endpoint}" for name in names for endpoint in channels(zha)}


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
    module = {platform: MODULE.get(platform, set())
              | (set() if virtual_mcu(zha.board) else OPEN_DIMMER_MODULE.get(platform, set()))
              for platform in CHANNEL}
    expected = {
        platform: sorted([key for _ in channels(zha) for key in keys]
                         + list(module[platform]) + list(expected_of_the_quirk(zha, platform)))
        for platform, keys in CHANNEL.items()}
    assert shown == expected


def test_every_setting_of_the_quirk_is_an_attribute_of_the_firmware(zha):
    """Or one the quirk keeps itself (QUIRKS_OWN), which the firmware must then not have."""
    for key, (setting, (endpoint, cluster, attribute)) in quirk_settings(zha).items():
        if (cluster, attribute) in QUIRKS_OWN:
            assert attribute not in zha.layout[endpoint].server[cluster], key
        else:
            assert attribute in zha.layout[endpoint].server[cluster], key
        shown = [entity for entity in zha.entities(str(setting.entity_platform.value))
                 if entity.translation_key == key]
        assert len(shown) == 1, key


def test_every_setting_of_a_channel_in_the_firmware_is_one_in_zha(zha):
    """The firmware's own attributes of a channel: each is behind a setting of the quirk, or
    NOT_IN_ZHA says why not. A new one in the firmware fails here until it is in one of them."""
    behind = {where for _, where in quirk_settings(zha).values()}
    left_out = set(NOT_IN_ZHA) | (NOT_IN_ZHA_WITH_ONE_CHANNEL if len(channels(zha)) == 1 else set())
    missing = []
    for endpoint in channels(zha):
        for cluster in CHANNEL_CLUSTERS:
            missing += [(endpoint, cluster, attribute)
                        for attribute in zha.layout[endpoint].server[cluster]
                        if attribute >= 0xff00 and (endpoint, cluster, attribute) not in behind
                        and (cluster, attribute) not in left_out]
    missing += [(1, BASIC, attribute) for attribute in zha.layout[1].server[BASIC]
                if attribute in PER_CHANNEL_ON_BASIC and (1, BASIC, attribute) not in behind
                and (BASIC, attribute) not in NOT_IN_ZHA]
    assert [f"endpoint {e} cluster 0x{c:04x} attribute 0x{a:04x}" for e, c, a in missing] == []


def test_no_setting_shows_twice(zha):
    """As min and max level did: the quirk had a number for each, and so has ZHA."""
    seen = {}
    for entity in (entity for platform in SETTINGS for entity in zha.entities(platform)
                   if entity.translation_key not in COMMANDS):
        seen.setdefault(backing(zha, entity), []).append(entity.translation_key)
    assert {where: keys for where, keys in seen.items() if len(keys) > 1} == {}
    assert zha.bridge.refused("write") == []


def test_a_number_of_zha_shows_the_firmware_value_and_a_change_reaches_the_firmware(zha):
    start = at_start(zha)
    for entity in zha.entities("number"):
        if entity in own(zha, "number"):
            continue
        shown = entity.native_value
        # Ten away, not one: the two-channel TS110E raises a minimum level below 3 to 3.
        new = shown + 10 if shown + 10 <= entity.native_max_value else shown - 10
        where = written(zha, entity.async_set_native_value(new))
        assert int(start[where]) == shown, entity.translation_key
        assert firmware(zha, *where) == new == entity.native_value, entity.translation_key
    assert zha.bridge.refused("write") == []


def test_a_number_of_the_quirk_takes_its_whole_range(zha):
    """Both ends of the range ZHA offers and a value between them: each is what the firmware
    then has (and the dimming MCU, for a setting it keeps), in the firmware's unit."""
    settings = quirk_settings(zha)
    assert own(zha, "number")
    for light in zha.entities("light"):
        zha.run(light.async_turn_on())             # a countdown is taken only while on
    for entity in own(zha, "number"):
        setting, where = settings[entity.translation_key]
        multiplier = setting.multiplier or 1
        low, high, step = entity.native_min_value, entity.native_max_value, entity.native_step
        between = low + step * round((high - low) / step / 3)
        for value in (high, low, between):
            assert written(zha, entity.async_set_native_value(value)) == where
            assert firmware(zha, *where) == round(value / multiplier), (entity.translation_key, value)
            assert entity.native_value == pytest.approx(value), entity.translation_key
    assert zha.bridge.refused("write") == []


def test_an_unset_fade_time_shows_as_the_modules_own_two_seconds(zha):
    for endpoint in channels(zha):
        assert firmware(zha, endpoint, LEVEL_CONTROL, 0xff12) == 0xFFFF
        entity = zha.entity("number", f"dimmer_brightness_fade_time_{endpoint}", by="translation_key")
        assert entity.native_value == 2.0


def test_every_option_of_a_select_reaches_the_firmware(zha):
    """Every option of every list: the firmware then has a value of that option's own, and for
    a list of the quirk the one the firmware knows the option by (OPTIONS). Not the flasher's
    lists: they start jobs (test_a_flasher_job_that_writes_runs_only_after_its_confirmation)."""
    settings = quirk_settings(zha)
    for entity in zha.entities("select"):
        if entity.translation_key in COMMANDS:
            continue
        where = backing(zha, entity)
        first = entity.current_option
        values = {}
        for option in entity.state.options:
            zha.run(entity.async_select_option(option))
            assert entity.current_option == option
            values[option] = firmware(zha, *where)
        assert len(set(values.values())) == len(values), (entity.translation_key, values)
        if entity.translation_key in settings:
            name = entity.translation_key.removeprefix("dimmer_").rsplit("_", 1)[0]
            expected = OPTIONS[name]
            assert values == (expected[where[0]] if name == "follow" else expected), entity.translation_key
        zha.run(entity.async_select_option(first))
    assert zha.bridge.refused("write") == []


def test_a_setting_made_in_zha_is_what_open_dimmer_gets(zha):
    """From the entity in ZHA through the quirk and the firmware to the dimming MCU: the value
    Open Dimmer ends up with, in its own unit, for each setting it keeps."""
    if virtual_mcu(zha.board):
        pytest.skip("no dimming MCU that keeps settings: the module's own are its attributes")
    chip = CHIPS[zha.proc]

    def entity(platform: str, name: str, endpoint: int):
        return zha.entity(platform, f"dimmer_{name}_{endpoint}", by="translation_key")

    for endpoint in channels(zha):
        channel = chip.ch[endpoint - 1]
        zha.run(zha.entities("light")[endpoint - 1].async_turn_on())    # a countdown: while on only
        for name, value, key, kept in (
                ("fade_on_time", 2000, "fade_on", 2000), ("fade_off_time", 500, "fade_off", 500),
                ("fade_off_slow_zone", 30, "soft_end", 30), ("hold_time", 5000, "hold", 5000),
                ("hold_slow_zone", 40, "hold_end", 40), ("start_boost", 300, "boost", 300),
                ("lamp_compensation", 10, "lamp_comp", 40),     # (the MCU's is in quarters)
                ("countdown", 600, "countdown", 600)):
            zha.run(entity("number", name, endpoint).async_set_native_value(value))
            assert channel[key] == kept, (name, endpoint)
        for name, option, key, kept in (
                ("dimming_curve", "Incandescent", "curve", 3), ("switch_mode", "Detached", "input", 1),
                ("switch_type", "Momentary", "switch_type", 2),
                ("start_up", "On", "power_on", 1), ("start_up", "Previous", "power_on", 2)):
            zha.run(entity("select", name, endpoint).async_select_option(option))
            assert channel[key] == kept, (name, option, endpoint)
        zha.run(entity("switch", "fast_press", endpoint).async_turn_on())
        zha.run(entity("switch", "long_press_from_off", endpoint).async_turn_off())
        zha.run(entity("switch", "double_tap_full", endpoint).async_turn_off())
        assert (channel["fast_press"], channel["dark_hold"], channel["double_full"]) == (1, 0, 0)
    assert zha.bridge.refused("write") == []


def test_the_brightness_fade_time_is_in_seconds(zha):
    """The firmware keeps it in tenths of a second."""
    for endpoint in channels(zha):
        entity = zha.entity("number", f"dimmer_brightness_fade_time_{endpoint}", by="translation_key")
        zha.run(entity.async_set_native_value(3.5))
        assert firmware(zha, endpoint, LEVEL_CONTROL, 0xff12) == 35 and entity.native_value == 3.5


def test_the_start_up_list_has_no_toggle(zha):
    """A dimmer has no toggle at power-up (the firmware keeps Previous for it): ZHA's own list,
    which offers it, is not shown, and the quirk's has the three a dimmer has."""
    for endpoint in channels(zha):
        entity = zha.entity("select", f"dimmer_start_up_{endpoint}", by="translation_key")
        assert entity.state.options == ["Off", "On", "Previous"]
    assert [entity for entity in zha.entities("select")
            if entity.translation_key == "start_up_on_off"] == []


def test_a_wall_switch_gesture_is_an_event_in_zha(zha):
    """ZHA binds the gestures' cluster and asks for reports of changes only. A gesture's report
    is then an event with the gesture as its command, on the channel's endpoint, and what the
    channel's action sensor shows; the same report again (the module repeats one that got no
    acknowledgement) is no second event."""
    events = []
    zha.module.on_event("zha_event", lambda event: events.append(event.data))
    for endpoint in channels(zha):
        assert (endpoint, MULTISTATE_INPUT) in zha.bridge.binds
        assert [frame.attributes for frame in zha.bridge.frames
                if frame.kind == "report" and (frame.endpoint, frame.cluster) == (endpoint, MULTISTATE_INPUT)
                ] == [((ATTR_PRESENT_VALUE, foundation.Status.SUCCESS),)]
    sensor = zha.entity("sensor", "dimmer_action_1", by="translation_key")
    assert sensor.native_value == "none"
    # A momentary switch: the type whose presses are gestures.
    zha.run(zha.entity("select", "dimmer_switch_type_1", by="translation_key").async_select_option("Momentary"))

    a_gesture(zha, 1)
    value = firmware(zha, 1, MULTISTATE_INPUT, ATTR_PRESENT_VALUE)
    assert value & 0x0F == 1
    zha.report(1, MULTISTATE_INPUT, ATTR_PRESENT_VALUE)
    zha.report(1, MULTISTATE_INPUT, ATTR_PRESENT_VALUE)
    assert [(event["command"], event["endpoint_id"], event["cluster_id"]) for event in events
            ] == [("single", 1, MULTISTATE_INPUT)]
    assert sensor.native_value == "single"


def test_every_gesture_of_open_dimmer_is_an_event_and_a_device_trigger(zha):
    """Each gesture Open Dimmer tells of, on each channel; the same one twice is two events (the
    value's counter moves). And ZHA has a device trigger for each, whose command and endpoint
    are the event's."""
    triggers = {(trigger["command"], trigger["endpoint_id"])
                for trigger in zha.module.device_automation_triggers.values() if "command" in trigger}
    assert triggers == {(gesture, endpoint) for gesture in GESTURES for endpoint in channels(zha)}
    if virtual_mcu(zha.board):
        return                  # (its gestures come from the switch pin: the test above)
    events = []
    zha.module.on_event("zha_event", lambda event: events.append(event.data))
    expected = []
    for endpoint in channels(zha):
        for gesture in (*GESTURES, GESTURES[0], GESTURES[0]):
            a_gesture(zha, GESTURES.index(gesture) + 1, endpoint)
            zha.report(endpoint, MULTISTATE_INPUT, ATTR_PRESENT_VALUE)
            expected.append((gesture, endpoint))
    assert [(event["command"], event["endpoint_id"]) for event in events] == expected
    assert triggers >= set(expected)


def test_a_switch_of_the_quirk_sets_its_attribute(zha):
    settings = quirk_settings(zha)
    assert own(zha, "switch")
    for entity in own(zha, "switch"):
        where = settings[entity.translation_key][1]
        for turn, value in ((entity.async_turn_off, 0), (entity.async_turn_on, 1),
                            (entity.async_turn_off, 0)):
            assert written(zha, turn()) == where
            assert firmware(zha, *where) == value and entity.is_on is bool(value), entity.translation_key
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


def open_dimmer_board(zha) -> None:
    if virtual_mcu(zha.board):
        pytest.skip("the TS110E's dimming MCU keeps its factory firmware: no readings, no two-wire link")


def reading(zha, key: str, platform: str = "sensor"):
    entity = zha.entity(platform, key, by="translation_key")
    return entity.is_on if platform == "binary_sensor" else entity.native_value


def test_the_dimming_mcu_shows_in_zha(zha):
    """Open Dimmer 2.2.8 (the model) told the module its version and build at its first
    contact: ZHA reads them at its start, and the quirk names the firmware from the version.
    ZHA binds the Basic cluster, to which the module sends them when they change, and asks a
    report of the version's changes, nothing more. The quirk's own attributes and the job
    register (0 again at once in the module) are never read from the module."""
    open_dimmer_board(zha)
    assert zha.firmware.read_zigbee_attr(1, BASIC, MCU_VERSION) == "2.2.8 own"
    assert (reading(zha, "mcu_version"), reading(zha, "mcu_firmware"), reading(zha, "mcu_build")) == \
        ("2.2.8", "Open Dimmer", LAMP_COMP_BUILD)
    assert (1, BASIC) in zha.bridge.binds
    assert [frame.attributes for frame in zha.bridge.frames if frame.kind == "report" and frame.cluster == BASIC
            ] == [((MCU_VERSION, foundation.Status.SUCCESS),)]
    read = {attribute for frame in zha.bridge.frames if frame.kind == "read" and frame.cluster == BASIC
            for attribute, _ in frame.attributes}
    assert {MCU_VERSION, MCU_HEALTH, MCU_FLASHER_STATUS, MCU_BUILD} <= read
    assert read & ({MCU_FLASHER} | {attribute for _, attribute in QUIRKS_OWN}) == set()
    # Before Open Dimmer's first health report: nothing (as the converter).
    assert [reading(zha, key) for key in ("mcu_uptime", "mcu_reset_cause", "mcu_temperature")] == [None] * 3


def test_open_dimmers_health_report_shows_in_zha(zha):
    """The model's health report (DPs 130..139) goes into Basic 0xff48 in the module; its
    report reaches ZHA, which shows it in the converter's words and units."""
    open_dimmer_board(zha)
    chip = CHIPS[zha.proc]
    chip.send(chip.health(uptime_min=125, reset=0x18, zc_losses=3, uart_losses=2, temperature=-5))
    chip.serve(300)
    zha.report(1, BASIC, MCU_HEALTH)
    assert [reading(zha, key) for key in ("mcu_uptime", "mcu_reset_cause", "mcu_zero_cross_losses",
                                          "mcu_uart_rx_losses", "mcu_temperature")] == \
        [125, "software,power", 3, 2, -5]
    assert reading(zha, "mcu_settings_ring_moved", "binary_sensor") is False
    temperature = zha.entity("sensor", "mcu_temperature", by="translation_key")
    uptime = zha.entity("sensor", "mcu_uptime", by="translation_key")
    assert (temperature.native_unit_of_measurement, uptime.native_unit_of_measurement) == ("\u00b0C", "min")


def flasher_job(zha, option: str) -> str:
    """Choose a job in MCU flasher; the status ZHA shows when it has ended."""
    zha.run(zha.entity("select", "mcu_flasher", by="translation_key").async_select_option(option))
    for _ in range(100):
        zha.firmware.step_time(100)
        if bytes.fromhex(zha.firmware.read_zigbee_attr(1, BASIC, MCU_FLASHER_STATUS))[1] != 1:
            break
    zha.settle()
    zha.report(1, BASIC, MCU_FLASHER_STATUS)
    return reading(zha, "mcu_flasher_status")


def test_a_flasher_job_that_writes_runs_only_after_its_confirmation(zha):
    """As in Zigbee2MQTT: the module runs update_bootloader (and install) only when its name
    was written to 0xff52 within 60 s, which MCU flasher confirm does. Without it the job is
    refused (error 7); with it the job runs, and ends here at the attach, as the model has
    no two-wire target behind the module (SWD_TARGET_CONNECT=0). A survey needs no
    confirmation. The controls and the status are hidden at first, as in the converter."""
    open_dimmer_board(zha)
    for key, platform in (("mcu_flasher", "select"), ("mcu_flasher_confirm", "select"),
                          ("mcu_flasher_status", "sensor")):
        assert zha.entity(platform, key, by="translation_key").entity_registry_enabled_default is False, key
    confirm = zha.entity("select", "mcu_flasher_confirm", by="translation_key")
    assert confirm.current_option is None
    assert flasher_job(zha, "Update bootloader") == \
        "idle job 0; error: not confirmed: choose the job in MCU flasher confirm first (valid 60 s)"

    zha.run(confirm.async_select_option("Update bootloader"))
    assert zha.firmware.read_zigbee_attr(1, BASIC, MCU_FLASHER_CONFIRM) == "update_bootloader"
    # Both lists are empty again after a choice: Home Assistant sends no option that is
    # already selected, so the same step can be chosen again (issue #3 of open-dimmer).
    assert confirm.current_option is None
    assert zha.entity("select", "mcu_flasher", by="translation_key").current_option is None
    assert flasher_job(zha, "Update bootloader").startswith(
        "failed update_bootloader; error: no answer (wires? power?)")
    assert flasher_job(zha, "Survey dp").startswith("failed survey_dp; error: no answer (wires? power?)")
    assert zha.entity("select", "mcu_flasher", by="translation_key").current_option is None
    assert flasher_job(zha, "Survey dp").startswith("failed survey_dp; error: no answer (wires? power?)")
    assert zha.bridge.refused("write") == []
    assert [frame.attributes for frame in zha.bridge.frames if frame.kind == "write" and frame.cluster == BASIC] == [
        ((MCU_FLASHER, foundation.Status.SUCCESS),), ((MCU_FLASHER_CONFIRM, foundation.Status.SUCCESS),),
        ((MCU_FLASHER, foundation.Status.SUCCESS),), ((MCU_FLASHER, foundation.Status.SUCCESS),),
        ((MCU_FLASHER, foundation.Status.SUCCESS),)]


def test_each_job_of_the_list_is_the_converters_and_the_firmwares(zha):
    """The list is the converter's (names and numbers), whose numbers are the module's
    (src/zigbee/mcu_flasher.h, less "none" and the debug builds' dump); the confirmation
    offers the jobs that write, whose names the module compares."""
    open_dimmer_board(zha)
    header = (zh.ROOT / "src" / "zigbee" / "mcu_flasher.h").read_text()
    firmware_jobs = {int(value, 0) for value in
                     re.findall(r"#define MCU_FLASHER_JOB_\w+\s+(0x[0-9A-Fa-f]+|\d+)", header)}
    template = (zh.ROOT / "helper_scripts" / "templates" / "switch_custom.js.jinja").read_text()
    converter_jobs = {name: int(value, 0) for name, value in re.findall(
        r"(\w+): (0x[0-9a-f]+|\d+)", re.search(r"const jobs = \{([^}]*)\}", template).group(1))}
    cluster = zha.module.device.endpoints[1].in_clusters[BASIC]
    jobs = {member.name.lower(): int(member) for member in cluster.find_attribute("mcu_flasher").type}
    assert jobs == converter_jobs
    assert set(jobs.values()) == firmware_jobs - {0, 6}
    confirm = {member.name.lower(): int(member) for member in cluster.find_attribute("mcu_flasher_confirm_job").type}
    assert confirm == {name: jobs[name] for name in ("update_bootloader", "update_bootloader_force", "install")}
    assert zha.entity("select", "mcu_flasher", by="translation_key").options == [
        name.replace("_", " ").capitalize() for name in converter_jobs]


def test_the_firmware_has_every_attribute_zha_asks_a_report_of(zha):
    assert [frame for frame in zha.bridge.frames if frame.kind == "report"]
    assert zha.bridge.refused("report") == []
