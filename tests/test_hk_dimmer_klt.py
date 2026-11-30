"""The boards of Tuya's "klt" TS110E firmware line (device_db `hk_frame: klt`, built with -DHK_KLT;
EXPERIMENTAL: no unit has run these images, docs/ts110e.md "klt names"): `_TZ3210_pagajpog` (two
channels) and, with -DHK_ONE_CHANNEL, `_TZ3210_ngqk6jia` (one). Their pins and frames are read
from the two names' public stock images (docs/ts110e_hk_protocol.md "klt boards").

On stubs built with the boards' flags:
- the wire, byte for byte: only the stock firmware's level frame (`FF 55 ch L1 L2 ramp 0A`, one
  channel `FF 55 L ramp 0A`), no `00 00` around it, no range command, nothing else;
- the same script on the tested board's build and on these: the same levels and ramps at the
  same places, only the frame around them differs;
- the boards' pins (S1 B5, S2 B4, button C2, LED C3) and the wall inputs' default, momentary;
- the tests of the tested board (and of its one-channel build) again on these builds, their
  frames read back into the tested board's form.

The tested boards' builds are not touched by any of it (no HK_KLT there): their tests run as
before, and their images are compared byte for byte when this build changes."""
import inspect
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import test_hk_dimmer
import test_hk_dimmer_od_features
import test_hk_dimmer_one_channel as one_channel
import test_hk_dimmer_ts110e_build as two_channel
import yaml
from client import StubProc
from conftest import Device
from test_hk_dimmer import (ATTR_FADE_ON, MIN, SWITCH_MOMENTARY, TS110E, TS110E_DP_CONFIG,
                            ZCL_ATTR_SWITCH_TYPE, ZCL_CLUSTER_ON_OFF_SWITCH_CONFIG, hk_out, level, move, onoff,
                            zcl_value)
from test_hk_dimmer_one_channel import ONE, ONE_DP_CONFIG
from test_hk_dimmer_ts110e_build import FLAGS
from tuya_mcu import pump, take_tx

from tests.zcl_consts import (
    ZCL_CLUSTER_BASIC,
    ZCL_CLUSTER_ON_OFF,
    ZCL_CMD_ONOFF_OFF,
    ZCL_CMD_ONOFF_ON,
)

ROOT = Path(__file__).resolve().parent.parent
BOARD_2, BOARD_1 = "MODULE_TUYA_TS110E_KLT_PAGAJPOG", "MODULE_TUYA_TS110E_KLT_1CH_NGQK6JIA"
KLT2 = "pagajpog;TS110E-KLT-2CH;DM2;WB1B7;Y9600;HKB5B4C2C3;"
KLT1 = "ngqk6jia;TS110E-KLT-1CH;DM1;WB1B7;Y9600;HKB5C2C3;"
S1, S2, BUTTON, LED = "B5", "B4", "C2", "C3"       # (the tested board: B4, C0, C3, C2)
SWITCH_TOGGLE = 0
KLT2_FLAGS = FLAGS + " -DHK_KLT"
KLT1_FLAGS = FLAGS + " -DHK_KLT -DHK_ONE_CHANNEL"
# For the tested board's tests, which take its default (a toggle switch): the same builds with
# that default. Nothing else differs (hk_dimmer.c HK_DEFAULT_SWITCH).
AS_TESTED = " -DHK_DEFAULT_SWITCH=0"


def build(tmp_path_factory, name: str, flags: str) -> str:
    binary = tmp_path_factory.mktemp(name) / "stub_device"
    subprocess.run(["make", "-s", "-C", str(ROOT / "src/stub"), "build", f"BINARY={binary}", flags],
                   check=True, capture_output=True)
    return str(binary)


@pytest.fixture(scope="module")
def klt2_stub(tmp_path_factory) -> str:
    return build(tmp_path_factory, "klt2", KLT2_FLAGS)


@pytest.fixture(scope="module")
def klt1_stub(tmp_path_factory) -> str:
    return build(tmp_path_factory, "klt1", KLT1_FLAGS)


@pytest.fixture(scope="module")
def klt2_as_tested_stub(tmp_path_factory) -> str:
    return build(tmp_path_factory, "klt2_toggle", KLT2_FLAGS + AS_TESTED)


@pytest.fixture(scope="module")
def klt1_as_tested_stub(tmp_path_factory) -> str:
    return build(tmp_path_factory, "klt1_toggle", KLT1_FLAGS + AS_TESTED)


@pytest.fixture(scope="module")
def tested_stub(tmp_path_factory) -> str:
    return build(tmp_path_factory, "tested2", FLAGS)


@pytest.fixture(scope="module")
def tested_one_stub(tmp_path_factory) -> str:
    return build(tmp_path_factory, "tested1", one_channel.ONE_FLAGS)


# ---- the wire, read strictly ----------------------------------------------------------------


def klt2_frames(raw: bytes) -> list[tuple[int, int, int, int]]:
    """Every byte the module wrote as (channel, level 1, level 2, ramp): nothing but whole
    8-byte frames FF 55 <ch> <L1> <L2> <ramp, 2 bytes> 0A."""
    assert len(raw) % 8 == 0, f"not whole frames: {raw.hex()}"
    out = []
    for i in range(0, len(raw), 8):
        f = raw[i:i + 8]
        assert f[:2] == b"\xFF\x55" and f[7] == 0x0A and f[2] in (1, 2), f"at {i}: {f.hex()}"
        out.append((f[2], f[3], f[4], int.from_bytes(f[5:7], "big")))
    return out


def klt1_frames(raw: bytes) -> list[tuple[int, int]]:
    """As (level, ramp): nothing but whole 6-byte frames FF 55 <L> <ramp, 2 bytes> 0A."""
    assert len(raw) % 6 == 0, f"not whole frames: {raw.hex()}"
    out = []
    for i in range(0, len(raw), 6):
        f = raw[i:i + 6]
        assert f[:2] == b"\xFF\x55" and f[5] == 0x0A, f"at {i}: {f.hex()}"
        out.append((f[2], int.from_bytes(f[3:5], "big")))
    return out


def as_tested_2(raw: bytes) -> list[bytes]:
    """The two-channel klt frames in the tested board's 12 bytes (for its tests' helpers)."""
    klt2_frames(raw)
    return [b"\x00\x00" + raw[i:i + 8] + b"\x00\x00" for i in range(0, len(raw), 8)]


def as_tested_1(raw: bytes) -> list[bytes]:
    """The one-channel klt frames as the one-channel build of the tested board sends them."""
    return [bytes([0, 0, 0xFF, 0x55, 1, lvl, 0, ramp >> 8, ramp & 0xFF, 0x0A, 0, 0]) for lvl, ramp in klt1_frames(raw)]


class Unit:
    """A started stub; run() gives everything it wrote to the UART meanwhile. new: a module
    with nothing in NV (within a test a stub started again is the same module after a power
    cut: conftest clears its NV between the tests only)."""

    def __init__(self, config: str, dp_config: str, new: bool = False):
        if new:
            shutil.rmtree("./stub_nvm_data", ignore_errors=True)
        self.proc = StubProc(device_config=config, dp_config=dp_config).start()
        self.device = Device(self.proc)

    def run(self, ms: int) -> bytes:
        raw = b""
        for _ in range(max(1, ms // 10)):
            self.device.step_time(10)
            pump(self.proc, 2)
            raw += take_tx(self.proc)
        return raw

    def stop(self) -> None:
        self.proc.stop()


@pytest.fixture
def klt2(klt2_stub, monkeypatch):
    monkeypatch.setenv("STUB_DEVICE", klt2_stub)
    unit = Unit(KLT2, TS110E_DP_CONFIG)
    yield unit
    unit.stop()


@pytest.fixture
def klt1(klt1_stub, monkeypatch):
    monkeypatch.setenv("STUB_DEVICE", klt1_stub)
    unit = Unit(KLT1, ONE_DP_CONFIG)
    yield unit
    unit.stop()


def test_the_boards_are_the_ones_these_tests_run():
    db = yaml.safe_load((ROOT / "device_db.yaml").read_text())
    two, one = db[BOARD_2], db[BOARD_1]
    assert two["config_str"] == KLT2 and one["config_str"] == KLT1
    assert two["hk_frame"] == one["hk_frame"] == "klt" and two["hk_dimmer"] is one["hk_dimmer"] is True
    assert "hk_channels" not in two and one["hk_channels"] == 1

    def dps(board):
        return "".join(a["dp"] + a["type"] + a["attr"] + ";" for a in board["dp_attributes"])
    assert dps(two) == TS110E_DP_CONFIG and dps(one) == ONE_DP_CONFIG
    # the builds' flag comes from the db key (board.mk HK_FRAME, src/telink/Makefile)
    assert "HK_FRAME := $(shell yq -r '.$(BOARD).hk_frame // \"\"' $(DEVICE_DB_FILE))" in (ROOT / "board.mk").read_text()
    assert "$(if $(filter klt,$(HK_FRAME)),-DHK_KLT)" in (ROOT / "src/telink/Makefile").read_text()


# ---- two channels: the wire ------------------------------------------------------------------


def test_the_start_sends_the_two_levels_twice_and_no_range_command(klt2):
    """The stock firmware has no range command (55 AA 00 FE ..): none goes, at a power-up either.
    Power-on default off: both channels dark, 1.5 s and 4 s after the start."""
    raw = klt2.run(5000)
    assert raw.hex() == ("ff55010000" "0000" "0a" "ff55020000" "0000" "0a") * 2
    assert klt2_frames(raw) == [(1, 0, 0, 0), (2, 0, 0, 0)] * 2


def test_the_level_frames_are_the_stock_firmwares_bytes(klt2):
    """`FF 55 01 80 40 05 DC 0A`: channel 1 to 0x80 with the MCU's ramp 1500 while channel 2 is
    at 0x40 (the stock image's on frame, docs/ts110e_hk_protocol.md)."""
    device = klt2.device
    klt2.run(5000)
    for ep in (1, 2):                                # fade times 0: a change goes at once
        device.write_zigbee_attr(1, ZCL_CLUSTER_BASIC, ATTR_FADE_ON + ep - 1, 0)
    klt2.run(300)
    move(device, 60, ep=2)
    lit2 = hk_out(zcl_value(60))
    # from dark the minimum first at ramp 0 (an LED lamp stays dark below it), then the level
    assert klt2_frames(klt2.run(1500)) == [(2, 0, MIN, 0), (2, 0, lit2, 1500)]
    move(device, 128)
    lit1 = hk_out(zcl_value(128))
    raw = klt2.run(1500)
    assert raw == bytes([0xFF, 0x55, 0x01, MIN, lit2, 0x00, 0x00, 0x0A]) + bytes([0xFF, 0x55, 0x01, lit1, lit2, 0x05, 0xDC, 0x0A])
    # off: the channel's level 0, the other channel's as it is
    device.call_zigbee_cmd(2, ZCL_CLUSTER_ON_OFF, ZCL_CMD_ONOFF_OFF)
    assert klt2_frames(klt2.run(2500))[-1][:3] == (2, lit1, 0)
    assert onoff(device, 1) == 1 and onoff(device, 2) == 0


def test_nothing_but_level_frames_ever_goes_to_the_mcu(klt2):
    """Through fades, a hold, the module button, a setting written and the level sent again
    after a minute: every byte is a part of a whole level frame (klt2_frames checks each)."""
    device, raw = klt2.device, b""
    raw += klt2.run(5000)
    device.call_zigbee_cmd(1, ZCL_CLUSTER_ON_OFF, ZCL_CMD_ONOFF_ON)
    raw += klt2.run(1500)
    move(device, 90, ep=2, tenths=20)                # a transition of 2 s
    raw += klt2.run(2500)
    device.press_button(S1)                          # a push button held: dims
    raw += klt2.run(2500)
    device.release_button(S1)
    raw += klt2.run(500)
    device.click_button(BUTTON)                      # the module button: all off
    raw += klt2.run(2500)
    device.write_zigbee_attr(1, ZCL_CLUSTER_BASIC, ATTR_FADE_ON, 700)
    raw += klt2.run(300)
    raw += klt2.run(65000)                           # both levels again (60 s without a frame)
    sent = klt2_frames(raw)
    assert len(sent) > 150 and {f[0] for f in sent} == {1, 2}
    # steps of a fade or a hold go at ramp 0; the stock firmware's ramps are not in use here
    assert {f[3] for f in sent} == {0}
    assert sent[-2:] == [(2, 0, 0, 0), (1, 0, 0, 0)] or sent[-2:] == [(1, 0, 0, 0), (2, 0, 0, 0)]
    assert onoff(device, 1) == 0 and onoff(device, 2) == 0


def script(unit: Unit, s1: str, button: str, second: bool) -> bytes:
    """The same use on any of the builds; everything written to the UART."""
    device = unit.device
    raw = unit.run(5000)
    device.write_zigbee_attr(1, ZCL_CLUSTER_ON_OFF_SWITCH_CONFIG, ZCL_ATTR_SWITCH_TYPE, SWITCH_MOMENTARY)
    raw += unit.run(300)
    device.call_zigbee_cmd(1, ZCL_CLUSTER_ON_OFF, ZCL_CMD_ONOFF_ON)         # fades in
    raw += unit.run(1500)
    move(device, 90, tenths=15)
    raw += unit.run(2000)
    if second:
        move(device, 200, ep=2)
        raw += unit.run(1500)
    device.press_button(s1)                                                # a hold
    raw += unit.run(2000)
    device.release_button(s1)
    raw += unit.run(500)
    device.click_button(s1)                                                # a press: off
    raw += unit.run(2500)
    device.click_button(button)                                            # the module button
    raw += unit.run(2500)
    device.write_zigbee_attr(1, ZCL_CLUSTER_BASIC, ATTR_FADE_ON, 0)
    raw += unit.run(300)
    device.call_zigbee_cmd(1, ZCL_CLUSTER_ON_OFF, ZCL_CMD_ONOFF_OFF)
    raw += unit.run(2500)
    device.call_zigbee_cmd(1, ZCL_CLUSTER_ON_OFF, ZCL_CMD_ONOFF_ON)         # at once, the MCU's ramp
    raw += unit.run(2000)
    raw += unit.run(62000)                                                 # the level again
    return raw


def same_frames(got: list, want: list) -> None:
    """With the place of the first difference and the frames around it."""
    at = next((i for i, (a, b) in enumerate(zip(got, want)) if a != b), min(len(got), len(want)))
    assert got == want, (at, len(got), len(want), got[max(0, at - 4):at + 6], want[max(0, at - 4):at + 6])


def levels_of_tested(raw: bytes) -> list[bytes]:
    """The tested build's 12-byte frames without its range commands."""
    assert len(raw) % 12 == 0
    sent = [raw[i:i + 12] for i in range(0, len(raw), 12)]
    levels = [f for f in sent if f[:4] != bytes.fromhex("55AA00FE")]
    assert len(sent) - len(levels) in (2, 4)         # the range of the start, twice (one channel: two forms)
    assert {f[:4] + f[9:] for f in levels} == {bytes.fromhex("0000FF55" "0A0000")}
    return levels


def test_the_same_use_gives_the_tested_boards_frames_without_their_ends(klt2_stub, tested_stub, monkeypatch):
    """Frame for frame what the tested board's build sends, minus the `00 00` before and after
    (and minus the range command): the same levels, ramps and order."""
    monkeypatch.setenv("STUB_DEVICE", tested_stub)
    unit = Unit(TS110E, TS110E_DP_CONFIG)
    tested = levels_of_tested(script(unit, "B4", "C3", True))
    unit.stop()
    monkeypatch.setenv("STUB_DEVICE", klt2_stub)
    unit = Unit(KLT2, TS110E_DP_CONFIG, new=True)
    raw = script(unit, S1, BUTTON, True)
    unit.stop()
    same_frames(klt2_frames(raw), [(f[4], f[5], f[6], int.from_bytes(f[7:9], "big")) for f in tested])
    assert len(tested) > 200 and raw == b"".join(f[2:10] for f in tested)
    ramps = {f[3] for f in klt2_frames(raw)}
    assert ramps == {0, 1500}


# ---- two channels: pins, the wall inputs ------------------------------------------------------


def test_the_wall_inputs_are_push_buttons_by_default(klt2):
    """The stock firmware knows push buttons only: both channels' switch type starts as
    momentary (the tested board: toggle). A press switches once, on its release nothing more."""
    device = klt2.device
    klt2.run(5000)
    for ep in (1, 2):
        assert int(device.read_zigbee_attr(ep, ZCL_CLUSTER_ON_OFF_SWITCH_CONFIG, ZCL_ATTR_SWITCH_TYPE)) == SWITCH_MOMENTARY
    device.press_button(S1)
    klt2.run(200)
    device.release_button(S1)
    assert klt2_frames(klt2.run(1500))[-1][:2] == (1, 255) and (onoff(device, 1), onoff(device, 2)) == (1, 0)
    device.click_button(S1)
    klt2.run(2500)
    assert (onoff(device, 1), onoff(device, 2)) == (0, 0)


def test_s1_is_b5_and_s2_is_b4(klt2):
    device = klt2.device
    klt2.run(5000)
    device.click_button(S2)                          # B4: the second channel (the tested board's S1)
    sent = klt2_frames(klt2.run(1500))
    assert {f[0] for f in sent} == {2} and sent[-1][:3] == (2, 0, 255)
    assert (onoff(device, 1), onoff(device, 2)) == (0, 1)
    device.click_button(S1)                          # B5: the first
    sent = klt2_frames(klt2.run(1500))
    assert {f[0] for f in sent} == {1} and sent[-1][:3] == (1, 255, 255)
    assert (onoff(device, 1), onoff(device, 2)) == (1, 1)
    device.click_button("C0")                        # the tested board's S2: no input here
    assert klt2.run(1500) == b""


def test_a_hold_of_a_wall_button_dims_its_channel(klt2):
    device = klt2.device
    klt2.run(5000)
    move(device, 60)
    klt2.run(1500)
    device.press_button(S1)
    held = [f[1] for f in klt2_frames(klt2.run(2500)) if f[0] == 1]
    device.release_button(S1)
    klt2.run(500)
    assert len(set(held)) > 5 and (held == sorted(held) or held == sorted(held, reverse=True))
    assert onoff(device, 1) == 1 and level(device, 1) != 60 and onoff(device, 2) == 0


def test_the_button_is_c2_and_the_led_is_c3(klt2):
    """The module button switches both channels; held and let go it resets the device, with the
    LED (C3, lit with the pin high) on while it is held long enough."""
    device = klt2.device
    klt2.run(5000)
    device.click_button(BUTTON)                      # none on: all on
    klt2.run(1500)
    assert (onoff(device, 1), onoff(device, 2)) == (1, 1)
    device.click_button(BUTTON)                      # any on: all off
    klt2.run(2500)
    assert (onoff(device, 1), onoff(device, 2)) == (0, 0)
    assert device.is_joined() and not device.get_gpio(LED, refresh=True)     # on a network: dark
    device.press_button(BUTTON)
    assert klt2.run(3500) == b""
    assert device.is_joined() and device.get_gpio(LED, refresh=True)
    device.release_button(BUTTON)
    klt2.run(300)
    assert not device.is_joined()


def test_a_switch_type_the_user_set_stays_over_a_power_cut(klt2_stub, monkeypatch):
    """Momentary is only the default of a module without the setting in NV."""
    monkeypatch.setenv("STUB_DEVICE", klt2_stub)
    unit = Unit(KLT2, TS110E_DP_CONFIG)
    unit.run(5000)
    unit.device.write_zigbee_attr(1, ZCL_CLUSTER_ON_OFF_SWITCH_CONFIG, ZCL_ATTR_SWITCH_TYPE, SWITCH_TOGGLE)
    unit.run(6000)                                   # kept in NV 5 s after the change
    unit.stop()                                      # a power cut
    unit = Unit(KLT2, TS110E_DP_CONFIG)
    unit.run(5000)
    types = [int(unit.device.read_zigbee_attr(ep, ZCL_CLUSTER_ON_OFF_SWITCH_CONFIG, ZCL_ATTR_SWITCH_TYPE)) for ep in (1, 2)]
    unit.device.press_button(S1)                     # a toggle switch: every change toggles
    unit.run(1500)
    lit = onoff(unit.device, 1)
    unit.device.release_button(S1)
    unit.run(2500)
    dark = onoff(unit.device, 1)
    unit.stop()
    assert types == [SWITCH_TOGGLE, SWITCH_MOMENTARY] and (lit, dark) == (1, 0)


# ---- one channel ----------------------------------------------------------------------------


def test_one_channel_the_start_sends_the_level_twice_and_no_range_command(klt1):
    raw = klt1.run(5000)
    assert raw.hex() == ("ff5500" "0000" "0a") * 2 and klt1_frames(raw) == [(0, 0)] * 2


def test_one_channel_the_level_frame_is_the_stock_firmwares_six_bytes(klt1):
    """`FF 55 80 05 DC 0A`: to 0x80 with the MCU's ramp 1500; no channel byte, no second level."""
    device = klt1.device
    klt1.run(5000)
    device.write_zigbee_attr(1, ZCL_CLUSTER_BASIC, ATTR_FADE_ON, 0)
    klt1.run(300)
    move(device, 128)
    lit = hk_out(zcl_value(128))
    assert klt1.run(1500) == bytes([0xFF, 0x55, MIN, 0x00, 0x00, 0x0A]) + bytes([0xFF, 0x55, lit, 0x05, 0xDC, 0x0A])
    device.call_zigbee_cmd(1, ZCL_CLUSTER_ON_OFF, ZCL_CMD_ONOFF_OFF)
    sent = klt1_frames(klt1.run(2500))
    assert sent[-1][0] == 0 and onoff(device) == 0


def test_one_channel_the_same_use_gives_the_tested_frames_levels_and_ramps(klt1_stub, tested_one_stub, monkeypatch):
    """Against the one-channel build of the tested board (itself experimental; its frame is the
    tested board's with channel 01 and the second level 0): the same levels and ramps in the
    same order, in the six bytes."""
    monkeypatch.setenv("STUB_DEVICE", tested_one_stub)
    unit = Unit(ONE, ONE_DP_CONFIG)
    tested = levels_of_tested(script(unit, "B4", "C3", False))
    unit.stop()
    assert {(f[4], f[6]) for f in tested} == {(1, 0)}
    monkeypatch.setenv("STUB_DEVICE", klt1_stub)
    unit = Unit(KLT1, ONE_DP_CONFIG, new=True)
    raw = script(unit, S1, BUTTON, False)
    unit.stop()
    same_frames(klt1_frames(raw), [(f[5], int.from_bytes(f[7:9], "big")) for f in tested])
    assert len(tested) > 150 and raw == b"".join(f[2:4] + f[5:6] + f[7:10] for f in tested)
    # (no search for 55 AA here: a level of 0xAA follows the 55 in this frame, as in the stock one)
    assert {ramp for _, ramp in klt1_frames(raw)} == {0, 1500}


def test_one_channel_pins_and_the_default_switch_type(klt1):
    """S1 B5, the button C2, the LED C3; one light endpoint (1), one wall switch endpoint (2),
    momentary by default. B4 (S2 of the two-channel board) is no input."""
    device = klt1.device
    klt1.run(5000)
    assert int(device.read_zigbee_attr(1, ZCL_CLUSTER_ON_OFF_SWITCH_CONFIG, ZCL_ATTR_SWITCH_TYPE)) == SWITCH_MOMENTARY
    for ep in (2, 3):                                # 2: the wall switch's (clients only)
        with pytest.raises(Exception):
            device.read_zigbee_attr(ep, ZCL_CLUSTER_ON_OFF, 0)
    device.click_button(S1)
    assert klt1_frames(klt1.run(1500))[-1][0] == 255 and onoff(device) == 1
    device.click_button(S2)
    assert klt1.run(1500) == b"" and onoff(device) == 1
    device.click_button(BUTTON)                      # any on: off
    assert klt1_frames(klt1.run(2500))[-1][0] == 0 and onoff(device) == 0
    assert not device.get_gpio(LED, refresh=True)
    device.press_button(BUTTON)
    assert klt1.run(3500) == b"" and device.get_gpio(LED, refresh=True)
    device.release_button(BUTTON)
    klt1.run(300)
    assert not device.is_joined()


# ---- the token -------------------------------------------------------------------------------


def whole_klt_frames(raw: bytes, parse) -> bool:
    try:
        return len(parse(raw)) > 0
    except AssertionError:
        return False


def test_each_build_takes_its_own_token_only(klt2_stub, klt1_stub, monkeypatch):
    """Four pins on the two-channel build, three on the one-channel build: with the other one
    the virtual MCU does not start, so no level frame goes (the module then takes the UART for
    a Tuya MCU's, as any build without the token)."""
    def first(config: str, dp_config: str) -> bytes:
        unit = Unit(config, dp_config, new=True)
        raw = unit.run(5000)
        unit.stop()
        return raw
    monkeypatch.setenv("STUB_DEVICE", klt2_stub)
    assert whole_klt_frames(first(KLT2, TS110E_DP_CONFIG), klt2_frames)
    wrong = first(KLT2.replace("HKB5B4C2C3", "HKB5C2C3"), TS110E_DP_CONFIG)
    assert not whole_klt_frames(wrong, klt2_frames) and not wrong.startswith(b"\xFF\x55")
    monkeypatch.setenv("STUB_DEVICE", klt1_stub)
    assert whole_klt_frames(first(KLT1, ONE_DP_CONFIG), klt1_frames)
    wrong = first(KLT1.replace("HKB5C2C3", "HKB5B4C2C3"), ONE_DP_CONFIG)
    assert not whole_klt_frames(wrong, klt1_frames) and not wrong.startswith(b"\xFF\x55")


# ---- the tested boards' tests on these builds -----------------------------------------------

# Not the ones that name the range command or a place among the start's frames (the start of
# these builds: above). The rest runs with the tested board's own config (the pins are config:
# above for the klt boards') on the klt build with the tested board's default switch type, its
# frames read back into the tested board's 12 bytes.
OWN_START = re.compile(r"RANGE|\bboot\[\d")
TWO_CHANNEL = [f for f in two_channel.TESTS if not OWN_START.search(inspect.getsource(f))]
ONE_CHANNEL = list(one_channel.SHARED)             # (already without them)


def test_the_selections_are_nearly_all_of_the_tested_boards_tests():
    names = {f.__name__ for f in TWO_CHANNEL}
    assert len(TWO_CHANNEL) > 150 and len(two_channel.TESTS) - len(TWO_CHANNEL) <= 8, (len(TWO_CHANNEL), len(two_channel.TESTS))
    assert len(ONE_CHANNEL) >= 100
    for name in ("test_every_frame_carries_the_other_channels_level",
                 "test_a_quiet_channel_gets_its_level_again_every_minute",
                 "test_the_keep_alive_never_cuts_the_mcus_own_ramp_short",
                 "test_a_fade_time_of_0_changes_at_once_with_the_mcus_ramp",
                 "test_remote_a_double_press_sends_full_and_a_triple_its_action",
                 "test_a_hold_goes_to_the_bound_lights_as_a_move_and_its_end",
                 "test_identify_blinks_the_channel_dark_and_full_then_it_is_as_it_was",
                 "test_the_boost_fades_down_to_the_level_in_its_fade_time",
                 "test_a_restart_of_the_module_alone_leaves_the_light_as_it_was",
                 "test_a_planned_restart_during_a_hold_keeps_the_light_where_the_hold_is",
                 "test_each_channel_has_its_own_power_on"):
        assert name in names, name
    assert "test_boot_sends_the_range_and_both_channels_twice" not in names


@pytest.mark.parametrize("test", TWO_CHANNEL, ids=lambda f: f.__name__)
def test_the_tested_boards_test_on_the_klt_build(klt2_as_tested_stub, monkeypatch, test):
    monkeypatch.setenv("STUB_DEVICE", klt2_as_tested_stub)
    monkeypatch.setattr(test_hk_dimmer, "split", as_tested_2)
    monkeypatch.setattr(test_hk_dimmer_od_features, "split", as_tested_2)
    test()


@pytest.mark.parametrize("test", ONE_CHANNEL, ids=lambda f: f.__name__)
def test_channel_1s_test_on_the_one_channel_klt_build(klt1_as_tested_stub, monkeypatch, test):
    """As test_hk_dimmer_one_channel.py runs them on the tested board's one-channel build."""
    import test_dimmer_bindings
    sent = test_dimmer_bindings.sent
    monkeypatch.setenv("STUB_DEVICE", klt1_as_tested_stub)
    monkeypatch.setattr(test_hk_dimmer, "split", as_tested_1)
    monkeypatch.setattr(test_hk_dimmer_od_features, "split", as_tested_1)
    monkeypatch.setattr(test_hk_dimmer, "TS110E", ONE)
    monkeypatch.setattr(test_hk_dimmer.start, "__defaults__", (ONE_DP_CONFIG,))
    monkeypatch.setattr(test_dimmer_bindings, "sent",
                        lambda device: [(3, *c[1:]) for c in sent(device, eps=(2,))])
    test()
