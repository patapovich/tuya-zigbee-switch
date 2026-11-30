"""The one-channel boards of the TS110E's family (device_db `hk_channels: 1`, built with
-DHK_ONE_CHANNEL; EXPERIMENTAL: no unit exists, docs/ts110e.md "One-channel names"): the virtual
MCU's first channel only.

On a stub built with the board's flags (the TS110E's and HK_ONE_CHANNEL):
- the wire: only channel 01 frames, the second level byte always 0 (the frame the Wi-Fi
  one-channel sibling takes), the range command with mask 01 in its two forms;
- one light endpoint and one wall switch endpoint; the wall switch, the module button, its reset;
- the channel's settings where a two-channel board has channel 1's (the DPs' attributes, the
  custom curve 0xff3a, the slow zones 0xff3c / 0xff3e, bound remotes like the wall switch
  Level Control 0xff13), none of channel 2's;
- the token without S2, and the two-channel token refused;
- the HK tests of the two-channel board that only use channel 1, again on this build.

The two-channel build is not touched by any of it: test_hk_dimmer.py and
test_hk_dimmer_ts110e_build.py run on it as before, and the tested boards' images are compared
byte for byte when this build changes (docs/ts110e.md)."""
import inspect
import re
import subprocess
from pathlib import Path

import pytest
import test_hk_dimmer
import test_hk_dimmer_boost
import test_hk_dimmer_od_features
import test_hk_dimmer_od_paths
import test_hk_dimmer_od_switch
import yaml
from client import StubProc
from conftest import Device
from test_hk_dimmer import (ATTR_FADE_ON, ATTR_HOLD_END, ATTR_SOFT_END, BUTTON, LED, MIN, S1, S2,
                            SWITCH_MOMENTARY, ZCL_ATTR_DP_CONFIG, ZCL_ATTR_START_UP_ON_OFF, frames, hk, hk_out, level,
                            level_frame, move, onoff, run_t, set_setting, set_switch_type, setting,
                            zcl_value)
from test_hk_dimmer_ts110e_build import DIAG, FLAGS
from tuya_mcu import pump, take_tx

from tests.zcl_consts import (
    ZCL_CLUSTER_BASIC,
    ZCL_CLUSTER_LEVEL_CONTROL,
    ZCL_CLUSTER_ON_OFF,
    ZCL_CMD_ONOFF_OFF,
    ZCL_CMD_ONOFF_ON,
)

ROOT = Path(__file__).resolve().parent.parent
BOARD = "MODULE_TUYA_TS110E_1CH_K1MSUVG6"
ONE = "k1msuvg6;TS110E-HK-1CH;DM1;WB1B7;Y9600;HKB4C3C2;"
ONE_DP_CONFIG = "70V30;72V32;74V34;76V36;78E38;"
ONE_FLAGS = FLAGS + " -DHK_ONE_CHANNEL"


def range_frame(payload: str) -> bytes:
    """A range command in the 12 bytes the link sends: 55 AA 00 FE, the length, the payload, the
    sum of all of it, then 0."""
    data = bytes.fromhex(payload)
    f = bytes.fromhex("55AA00FE") + len(data).to_bytes(2, "big") + data
    f += bytes([sum(f) % 256])
    return f + bytes(12 - len(f))


# The two forms a one-channel build of the two-channel stock code could send (hk_dimmer.c
# hk_send_range): its 5 bytes with the second channel's left 0, then 3 bytes. Mask 01.
RANGE_5 = range_frame("01" "03FF" "0000")
RANGE_3 = range_frame("01" "03FF")
OFF = level_frame(1, 0)


@pytest.fixture(scope="module")
def one_stub(tmp_path_factory) -> str:
    binary = tmp_path_factory.mktemp("ts110e_one") / "stub_device"
    subprocess.run(["make", "-s", "-C", str(ROOT / "src/stub"), "build", f"BINARY={binary}", ONE_FLAGS],
                   check=True, capture_output=True)
    return str(binary)


@pytest.fixture(scope="module")
def one_debug_stub(tmp_path_factory) -> str:
    """With the other tests' stub flags (the link's counters, a debug build's)."""
    binary = tmp_path_factory.mktemp("ts110e_one_debug") / "stub_device"
    subprocess.run(["make", "-s", "-C", str(ROOT / "src/stub"), "build", f"BINARY={binary}",
                    "EXTRA_CFLAGS=-DHK_ONE_CHANNEL"], check=True, capture_output=True)
    return str(binary)


def start(dp_config: str = ONE_DP_CONFIG, config: str = ONE) -> tuple[StubProc, Device, list[bytes]]:
    proc = StubProc(device_config=config, dp_config=dp_config).start()
    device = Device(proc)
    return proc, device, frames(proc, device, 5000)


@pytest.fixture
def unit(one_stub, monkeypatch):
    monkeypatch.setenv("STUB_DEVICE", one_stub)
    proc, device, boot = start()
    yield proc, device, boot
    proc.stop()


def test_the_board_is_the_one_these_tests_run():
    db = yaml.safe_load((ROOT / "device_db.yaml").read_text())
    board = db[BOARD]
    assert board["config_str"] == ONE and board["hk_channels"] == 1 and board["hk_dimmer"] is True
    assert "".join(a["dp"] + a["type"] + a["attr"] + ";" for a in board["dp_attributes"]) == ONE_DP_CONFIG
    assert {a["dimmer"] for a in board["dp_attributes"]} == {1}
    # the same settings, with the same DPs and attributes, as channel 1 of the tested board
    tested = [a for a in db["MODULE_TUYA_TS110E_3MPWQZUU"]["dp_attributes"] if a["dimmer"] == 1]
    assert board["dp_attributes"] == tested
    # the frames above are what the build sends, not this file's own idea of them
    assert RANGE_5.hex() == "55aa00fe00050103ff000005" and RANGE_3.hex() == "55aa00fe00030103ff030000"
    assert OFF.hex() == "0000ff5501000000000a0000"


# ---- the wire -------------------------------------------------------------------------------


def test_boot_sends_the_range_in_both_forms_and_the_one_channel_twice(unit):
    _, _, boot = unit
    # Power-on default: off. The range (a power-up) first, then the level; all of it once more a
    # little later (as the two-channel board sends its range and both levels twice).
    assert boot == [RANGE_5, RANGE_3, OFF] * 2


def test_no_frame_ever_names_channel_2_and_its_level_byte_stays_0(unit):
    proc, device, boot = unit
    sent = list(boot)
    device.call_zigbee_cmd(1, ZCL_CLUSTER_ON_OFF, ZCL_CMD_ONOFF_ON)
    sent += frames(proc, device, 1500)
    move(device, 90)
    sent += frames(proc, device, 1500)
    device.press_button(S1)                          # the wall switch (a toggle switch): off
    sent += frames(proc, device, 2000)
    device.click_button(BUTTON)                      # the module button: on
    sent += frames(proc, device, 2000)
    sent += frames(proc, device, 65000)              # the keep-alive (60 s without a frame)
    levels = [f for f in sent if f[2:4] == b"\xFF\x55"]
    assert len(levels) > 20 and len(levels) + 4 == len(sent)       # (the range frames of the start)
    assert {f[4] for f in levels} == {1} and {f[6] for f in levels} == {0}
    assert {f[:4] + f[9:] for f in levels} == {bytes.fromhex("0000FF55" "0A0000")}
    assert levels[-1][5] == hk_out(zcl_value(90)) and onoff(device) == 1    # (the level kept)


def test_the_range_goes_at_a_power_up_only(one_stub, monkeypatch):
    """Not after a reset of the module alone (a config write: the dimming MCU kept driving the
    light), where the level goes as it is: as on the two-channel board."""
    monkeypatch.setenv("STUB_DEVICE", one_stub)
    proc, device, _ = start()
    move(device, 150)
    frames(proc, device, 1500)
    device.write_zigbee_attr(1, ZCL_CLUSTER_BASIC, ZCL_ATTR_DP_CONFIG, ONE_DP_CONFIG)
    device.step_time(400)
    assert proc.wait_for_exit(2.0)
    proc, device, boot = start()
    lit = hk_out(zcl_value(150))
    assert boot == [level_frame(1, lit)] * 2
    assert onoff(device) == 1 and abs(level(device) - 150) <= 1


# ---- endpoints, the wall switch, the button -------------------------------------------------


def test_one_light_endpoint_and_one_wall_switch_endpoint(one_stub, monkeypatch, tmp_path):
    """Light 1, wall switch 2 (a two-channel board: 1 / 2 and 3 / 4); within the Telink HAL's
    tables, with more room left than the two-channel board has."""
    from test_zcl_tables import counts
    monkeypatch.setenv("STUB_DEVICE", one_stub)
    got = counts(tmp_path, ONE, ONE_DP_CONFIG)
    assert got["endpoints"] == (2, 8)
    two = {"in_clusters": 17, "out_clusters": 7, "zcl_clusters": 24, "attributes": 114}
    for table, used in two.items():
        assert 0 < got[table][0] < used and got[table][1] >= 32, (table, got[table])


def test_the_wall_switch_and_the_button_switch_the_one_light(unit):
    proc, device, _ = unit
    device.press_button(S1)                          # a toggle switch: every change toggles
    assert hk(frames(proc, device, 1500))[-1] == 255 and onoff(device) == 1
    device.release_button(S1)
    assert hk(frames(proc, device, 2000))[-1] == 0 and onoff(device) == 0
    device.press_button(S1)
    assert hk(frames(proc, device, 1500))[-1] == 255 and onoff(device) == 1
    device.click_button(BUTTON)                      # any on: all off
    assert hk(frames(proc, device, 2000))[-1] == 0 and onoff(device) == 0
    device.click_button(BUTTON)                      # none on: all on
    assert hk(frames(proc, device, 1500))[-1] == 255 and onoff(device) == 1


def test_the_wall_switchs_bound_lights_get_its_commands_from_endpoint_2(unit):
    """The wall switch's Bind source endpoint: 2 here (3 and 4 on the two-channel board)."""
    from test_dimmer_bindings import sent
    proc, device, _ = unit
    frames(proc, device, 300)
    sent(device, eps=(1, 2, 3, 4))
    device.press_button(S1)                          # a toggle switch: on, mirrored to the bound
    frames(proc, device, 100)
    assert sent(device, eps=(1, 2, 3, 4)) == [(2, ZCL_CLUSTER_ON_OFF, ZCL_CMD_ONOFF_ON, b"")]
    device.release_button(S1)
    frames(proc, device, 100)
    assert sent(device, eps=(1, 2, 3, 4)) == [(2, ZCL_CLUSTER_ON_OFF, ZCL_CMD_ONOFF_OFF, b"")]
    device.click_button(BUTTON)                      # the module button: on, mirrored too
    frames(proc, device, 200)
    assert sent(device, eps=(1, 2, 3, 4)) == [(2, ZCL_CLUSTER_ON_OFF, ZCL_CMD_ONOFF_ON, b"")]


def test_the_two_channel_boards_second_switch_pin_is_no_input_here(unit):
    """C0 (S2 on the two-channel board) is not read: nothing happens."""
    proc, device, _ = unit
    device.press_button(S2)
    assert frames(proc, device, 1500) == [] and onoff(device) == 0
    device.release_button(S2)
    assert frames(proc, device, 1500) == [] and onoff(device) == 0


def test_a_hold_of_a_momentary_wall_switch_dims(unit):
    proc, device, _ = unit
    set_switch_type(proc, device, 1, SWITCH_MOMENTARY)
    move(device, 60)
    frames(proc, device, 1500)
    device.press_button(S1)
    held = hk(frames(proc, device, 2500))
    device.release_button(S1)
    frames(proc, device, 500)
    assert len(set(held)) > 5 and (held == sorted(held) or held == sorted(held, reverse=True))
    assert onoff(device) == 1 and level(device) != 60


def test_the_button_held_and_let_go_resets_the_device(unit):
    proc, device, _ = unit
    assert device.is_joined()
    device.press_button(BUTTON)
    assert hk(frames(proc, device, 3500)) == []
    assert device.is_joined() and device.get_gpio(LED, refresh=True)
    device.release_button(BUTTON)
    assert hk(frames(proc, device, 300)) == []
    assert not device.is_joined()


# ---- the settings ---------------------------------------------------------------------------


def test_the_channels_settings_are_where_channel_1_has_them(unit):
    proc, device, _ = unit
    set_setting(proc, device, ATTR_FADE_ON, 700)
    assert setting(device, ATTR_FADE_ON) == 700
    for attr, value in ((ATTR_SOFT_END, 22), (ATTR_HOLD_END, 33)):      # Basic 0xff3c, 0xff3e
        device.write_zigbee_attr(1, ZCL_CLUSTER_BASIC, attr, value)
        run_t(proc, device, 300)
        assert int(device.read_zigbee_attr(1, ZCL_CLUSTER_BASIC, attr)) == value
    # bound remotes like the wall switch: Level Control 0xff13 (both bits)
    device.write_zigbee_attr(1, ZCL_CLUSTER_LEVEL_CONTROL, 0xFF13, 3)
    run_t(proc, device, 300)
    assert int(device.read_zigbee_attr(1, ZCL_CLUSTER_LEVEL_CONTROL, 0xFF13)) == 3


def test_channel_2s_attributes_are_not_there(unit):
    """The custom curve and the slow zones of L2 (Basic 0xff3b, 0xff3d, 0xff3f), a second light
    endpoint, a second wall switch endpoint."""
    _, device, _ = unit
    for attr in (0xFF3B, 0xFF3D, 0xFF3F):
        with pytest.raises(Exception):
            device.read_zigbee_attr(1, ZCL_CLUSTER_BASIC, attr)
    assert int(device.read_zigbee_attr(1, ZCL_CLUSTER_BASIC, 0xFF3C)) == 15       # (L1's is)
    with pytest.raises(Exception):
        device.read_zigbee_attr(2, ZCL_CLUSTER_ON_OFF, 0)        # endpoint 2: the wall switch's
    with pytest.raises(Exception):
        device.read_zigbee_attr(3, ZCL_CLUSTER_ON_OFF, 0)


def test_a_dp_of_channel_2_gets_no_answer(one_debug_stub, monkeypatch):
    """A config that still names channel 2's DPs (0x71 its ramp, 0x73 its fade on): the virtual
    MCU does not keep them, so no frame comes back (as any DP it does not keep), and the link
    goes on."""
    from test_mcu_diag import counters
    monkeypatch.setenv("STUB_DEVICE", one_debug_stub)
    proc, device, _ = start(ONE_DP_CONFIG + "71V31;73V33;")
    frames(proc, device, 300)
    before = counters(device)["rx_frames"]
    for attr in (0xFF31, 0xFF33):
        device.write_zigbee_attr(1, ZCL_CLUSTER_BASIC, attr, 5)
        frames(proc, device, 300)
    assert counters(device)["rx_frames"] == before
    set_setting(proc, device, ATTR_FADE_ON, 700)
    assert setting(device, ATTR_FADE_ON) == 700
    proc.stop()


def test_power_on_previous_brings_the_level_back_after_a_power_cut(one_stub, monkeypatch):
    """The state is kept in NV (the item of the two-channel board, its second channel's part
    unused) and comes back fading in, after the range."""
    monkeypatch.setenv("STUB_DEVICE", one_stub)
    proc, device, _ = start()
    device.write_zigbee_attr(1, ZCL_CLUSTER_ON_OFF, ZCL_ATTR_START_UP_ON_OFF, 0xFF)
    move(device, 127)
    frames(proc, device, 6000)                       # kept in NV 5 s after the last change
    proc.stop()                                      # a power cut
    proc, device, boot = start()
    levels = hk(boot)
    assert boot[:2] == [RANGE_5, RANGE_3]
    assert levels[0] == MIN and abs(levels[-1] - hk_out(zcl_value(127))) <= 1 and levels == sorted(levels)
    assert onoff(device) == 1 and abs(level(device) - 127) <= 1


# ---- the converter against this build's ZCL tables ------------------------------------------

# The module's own attributes of this build that its converter does not show: the two-channel
# build's (diagnostics, dp_config), and the follow settings, which need another channel (the
# cluster's code is shared; nothing follows here, as on the one-channel ZDMS16-1).
FOLLOW = {(1, 0x0007, a): "follow: there is no other channel to follow" for a in (0xFF17, 0xFF18, 0xFF19)}


@pytest.fixture
def one_converter(monkeypatch):
    """test_hk_dimmer_ts110e_build.py's look at the converter and at the build, for this board."""
    import test_hk_dimmer_ts110e_build as two
    uses = two.USES.replace('d.model === "TS110E_2gang_2"', '(d.zigbeeModel ?? []).includes("TS110E-HK-1CH")') \
                   .replace("{l1: 1, l2: 2}", "{dimmer: 1}")
    assert uses != two.USES and "TS110E-HK-1CH" in uses and "{dimmer: 1}" in uses
    monkeypatch.setattr(two, "USES", uses)
    monkeypatch.setattr(test_hk_dimmer, "TS110E", ONE)
    monkeypatch.setattr(test_hk_dimmer, "TS110E_DP_CONFIG", ONE_DP_CONFIG)
    return two


def test_everything_the_converter_uses_is_in_the_one_channel_build(one_stub, one_converter, tmp_path):
    tables = one_converter.listing(one_stub, tmp_path / "list")
    used = one_converter.uses()
    assert len(used) > 60 and {ep for _, ep, _, _ in used} == {1}
    missing = [(what, ep, hex(c), None if a is None else hex(a)) for what, ep, c, a in used
               if (ep, c) not in tables or (a is not None and a not in tables[(ep, c)])]
    assert missing == []


def test_every_own_attribute_of_the_one_channel_build_is_on_the_converters_page(one_stub, one_converter, tmp_path):
    tables = one_converter.listing(one_stub, tmp_path / "list")
    assert {ep for ep, _ in tables} == {1}           # (endpoint 2, the wall switch's: clients only)
    used = {(ep, c, a) for _, ep, c, a in one_converter.uses()}
    own = {(ep, c, a) for (ep, c), attrs in tables.items() for a in attrs if 0xFF00 <= a < 0xFFF0}
    not_shown = {**one_converter.NOT_SHOWN, **FOLLOW}
    assert sorted(hex(a) for ep, c, a in own - used - set(not_shown)) == []
    assert set(not_shown) <= own
    # none of the second channel's own attributes is in the build
    assert not {a for ep, c, a in own if c == 0 and a in (0xFF31, 0xFF33, 0xFF35, 0xFF37, 0xFF39, 0xFF3B, 0xFF3D, 0xFF3F)}


# ---- the token ------------------------------------------------------------------------------


def wire(config: str, ms: int = 5000) -> bytes:
    """Everything the module writes to the UART in its first ms with that config."""
    proc = StubProc(device_config=config, dp_config=ONE_DP_CONFIG).start()
    device = Device(proc)
    raw = b""
    for _ in range(ms // 10):
        device.step_time(10)
        pump(proc, 2)
        raw += take_tx(proc)
    proc.stop()
    return raw


def hk_frames_in(raw: bytes) -> int:
    return raw.count(bytes.fromhex("0000FF55")) + raw.count(bytes.fromhex("55AA00FE"))


@pytest.mark.parametrize("token", ["HKB4C0C3C2", "HKB4C3", "HKB4C3C2C"])
def test_only_the_three_pin_token_starts_the_virtual_mcu(one_stub, monkeypatch, token):
    """The two-channel board's token (four pins; this build would read S2's pin as the button)
    and a short or odd one: refused, so no level frame and no range goes to the dimming MCU
    (the module then takes the UART for a Tuya MCU's, as any build without the token)."""
    monkeypatch.setenv("STUB_DEVICE", one_stub)
    assert hk_frames_in(wire(ONE)) == 6                 # (the range in two forms and the level, twice)
    assert hk_frames_in(wire(ONE.replace("HKB4C3C2", token))) == 0


def test_the_two_channel_build_refuses_the_three_pin_token():
    """(The default stub: both channels.) The one-channel image is a build of its own."""
    assert hk_frames_in(wire(ONE)) == 0


# ---- the two-channel board's tests that only use channel 1 ----------------------------------

# A test that names channel 2, both channels, the second switch, the range command or the first
# sending at a start (its frames are counted there) is the two-channel board's own.
TWO = re.compile(r"\bS2\b|ep=2|ch=2|\b2\)|\(2,|, 2,|\bl2\b|L2|both|RANGE|boot|other|channels|"
                 r"0xFF3[BDF]|0xff3[bdf]|\+ 1\)|follow|TS110E\b|start\(|\[\"|restart|NV_")


def selected(module) -> list:
    return [f for name, f in inspect.getmembers(module, inspect.isfunction)
            if name.startswith("test_") and f.__module__ == module.__name__ and name not in DIAG
            and not inspect.signature(f).parameters
            and not any(m.name == "xfail" for m in getattr(f, "pytestmark", []))
            and not TWO.search(inspect.getsource(f).replace("proc, device, _ = start()", ""))]


SHARED = (selected(test_hk_dimmer) + selected(test_hk_dimmer_od_paths) +
          selected(test_hk_dimmer_od_features) + selected(test_hk_dimmer_od_switch) +
          selected(test_hk_dimmer_boost))


def test_the_shared_selection_is_a_real_part_of_the_hk_tests():
    names = {f.__name__ for f in SHARED}
    assert len(SHARED) >= 100, len(SHARED)
    assert "test_a_hold_goes_to_the_bound_lights_as_a_move_and_its_end" in names
    assert "test_remote_a_double_press_sends_full_and_a_triple_its_action" in names
    assert "test_identify_blinks_the_channel_dark_and_full_then_it_is_as_it_was" in names
    assert "test_the_boost_fades_down_to_the_level_in_its_fade_time" in names
    assert "test_the_module_button_switches_both_channels" not in names
    assert "test_boot_sends_the_range_and_both_channels_twice" not in names


@pytest.mark.parametrize("test", SHARED, ids=lambda f: f.__name__)
def test_channel_1_on_the_one_channel_build(one_stub, monkeypatch, test):
    """With this board's config; the wall switch's bound lights are named by the two-channel
    board's endpoint 3 in those tests, which is 2 here
    (test_the_wall_switchs_bound_lights_get_its_commands_from_endpoint_2)."""
    import test_dimmer_bindings
    sent = test_dimmer_bindings.sent
    monkeypatch.setenv("STUB_DEVICE", one_stub)
    monkeypatch.setattr(test_hk_dimmer, "TS110E", ONE)
    monkeypatch.setattr(test_hk_dimmer.start, "__defaults__", (ONE_DP_CONFIG,))
    monkeypatch.setattr(test_dimmer_bindings, "sent",
                        lambda device: [(3, *c[1:]) for c in sent(device, eps=(2,))])
    test()
