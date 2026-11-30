"""Bound remotes like the wall switch on the TS110E (DIMMER_REMOTE_HOLD in the HK builds from
1.2.0, src/telink/Makefile): the remote hold (bit 0 of Level Control 0xff13 per channel) and the
remote double tap (bit 1), NV items 74 / 75. The cluster's code is the ZDMS16-2's: its rule and
every case are in test_dimmer_remote_hold.py and test_dimmer_remote_tap.py.

Here, on a stub built with the TS110E's flags (as test_hk_dimmer_ts110e_build.py; the stub of the
other tests leaves the attribute off the virtual MCU's channels, test_zcl_tables.py), what the
virtual MCU adds:
- the attribute on both channels, its bits and its NV, a unit that comes from a build before it;
- a remote hold in the frames to the dimming MCU: the way the module picks, the other way soon
  after, the stop at the minimum with the light on, from dark, the sender's way without it;
- a double tap in those frames: nothing in a waiting off's window, the late off's fade-out, the
  full, from dark with a level command between (a hub that adapts the light);
- the TS110E's own wall switch against the windows: its toggle, a hold in the normal mode and in
  the detached mode;
- the converter: both keys' gets and configure's read of the attribute, per channel (shown
  always: test_dimmer_remote_hold.py, test_dimmer_remote_tap.py)."""
import subprocess
from pathlib import Path

import pytest
from test_hk_dimmer import (MIN, S1, SWITCH_MOMENTARY, falling, frames, hk, level, move, onoff,
                            rising, run_t, set_switch_type, start)
from test_hk_dimmer_ts110e_build import FLAGS

from tests.zcl_consts import (
    ZCL_CLUSTER_LEVEL_CONTROL,
    ZCL_CLUSTER_ON_OFF,
    ZCL_CLUSTER_ON_OFF_SWITCH_CONFIG,
    ZCL_CMD_LEVEL_MOVE,
    ZCL_CMD_LEVEL_MOVE_WITH_ON_OFF,
    ZCL_CMD_LEVEL_STOP_WITH_ON_OFF,
    ZCL_CMD_ONOFF_OFF,
    ZCL_CMD_ONOFF_TOGGLE,
    ZCL_LEVEL_MOVE_DOWN,
    ZCL_LEVEL_MOVE_UP,
)

ROOT = Path(__file__).resolve().parent.parent
LEVEL, ONOFF = ZCL_CLUSTER_LEVEL_CONTROL, ZCL_CLUSTER_ON_OFF
ATTR = 0xFF13
HOLD_BIT, TAP_BIT = 0x01, 0x02
NV_DIR = Path("stub_nvm_data")
NV_ITEM = 74                                   # NV_ITEM_DIMMER_REMOTE_LOCAL(0)
ATTR_INPUT_MODE, DETACHED = 0xFF10, 1          # genOnOffSwitchCfg: the wall switch's mode
UP, DOWN = ZCL_LEVEL_MOVE_UP, ZCL_LEVEL_MOVE_DOWN
WINDOW_MS = 500                                # DIMMER_REMOTE_TAP_MS
FULL = 255                                     # the dimming MCU's level of 254


@pytest.fixture(scope="module")
def ts110e_stub(tmp_path_factory) -> str:
    binary = tmp_path_factory.mktemp("ts110e_remote") / "stub_device"
    subprocess.run(["make", "-s", "-C", str(ROOT / "src/stub"), "build", f"BINARY={binary}", FLAGS],
                   check=True, capture_output=True)
    return str(binary)


@pytest.fixture
def unit(ts110e_stub, monkeypatch):
    """The TS110E after its start, both channels dark."""
    monkeypatch.setenv("STUB_DEVICE", ts110e_stub)
    proc, device, _ = start()
    yield proc, device
    proc.stop()


def bits(device, ep: int = 1) -> int:
    return int(device.read_zigbee_attr(ep, LEVEL, ATTR))


def lit(proc, device, lvl: int, ep: int = 1) -> None:
    move(device, lvl, ep)
    frames(proc, device, 1500)


def remote_hold(proc, device, way: int, ms: int, rate: int = 10) -> list[int]:
    """A bound remote's hold (Move with On/Off) for that long and its release: the levels that
    went to the dimming MCU for channel 1."""
    device.call_zigbee_cmd(1, LEVEL, ZCL_CMD_LEVEL_MOVE_WITH_ON_OFF, bytes([way, rate]))
    sent = hk(frames(proc, device, ms))
    device.call_zigbee_cmd(1, LEVEL, ZCL_CMD_LEVEL_STOP_WITH_ON_OFF, b"")
    return sent + hk(frames(proc, device, 400))


def toggle(device, ep: int = 1) -> None:
    device.call_zigbee_cmd(ep, ONOFF, ZCL_CMD_ONOFF_TOGGLE, b"")


# --- the attribute -----------------------------------------------------------------------------

def test_both_channels_have_it_off_by_default(unit):
    _, device = unit
    assert (bits(device), bits(device, 2)) == (0, 0)
    assert not list(NV_DIR.glob("item_4[a-d].bin"))            # 74..77: nothing written


@pytest.mark.parametrize("written, kept", [(1, 1), (2, 2), (3, 3), (6, 2), (0xFF, 3)])
def test_a_write_keeps_the_two_bits(unit, written, kept):
    _, device = unit
    device.write_zigbee_attr(2, LEVEL, ATTR, written)
    assert (bits(device), bits(device, 2)) == (0, kept)
    assert (NV_DIR / f"item_{NV_ITEM + 1:02x}.bin").read_bytes() == bytes([kept])
    assert not (NV_DIR / f"item_{NV_ITEM:02x}.bin").exists()


def test_it_is_kept_across_a_restart_per_channel(ts110e_stub, monkeypatch):
    monkeypatch.setenv("STUB_DEVICE", ts110e_stub)
    proc, device, _ = start()
    device.write_zigbee_attr(1, LEVEL, ATTR, HOLD_BIT | TAP_BIT)
    device.write_zigbee_attr(2, LEVEL, ATTR, TAP_BIT)
    proc.stop()
    proc, device, _ = start()
    try:
        assert (bits(device), bits(device, 2)) == (3, 2)
        lit(proc, device, 200)
        assert falling(remote_hold(proc, device, UP, 620))     # the hold bit acts after it
    finally:
        proc.stop()


def test_a_unit_from_a_build_before_it_starts_with_both_off(ts110e_stub, monkeypatch):
    """Its NV has the other settings and no item 74 / 75 (an update keeps the NV as it is)."""
    monkeypatch.setenv("STUB_DEVICE", ts110e_stub)
    proc, device, _ = start()
    lit(proc, device, 120)
    proc.stop()
    assert list(NV_DIR.glob("item_*.bin"))
    assert not list(NV_DIR.glob("item_4[a-d].bin"))
    proc, device, _ = start()
    try:
        assert (bits(device), bits(device, 2)) == (0, 0)
        lit(proc, device, 200)
        assert rising(remote_hold(proc, device, UP, 620))      # the sender's way
    finally:
        proc.stop()


# --- the remote hold ---------------------------------------------------------------------------

def test_without_it_a_move_goes_the_senders_way_and_off_at_the_bottom(unit):
    proc, device = unit
    lit(proc, device, 200)
    up = remote_hold(proc, device, UP, 620)
    assert rising(up) and len(up) >= 2 and level(device) > 200
    lit(proc, device, 60)
    device.call_zigbee_cmd(1, LEVEL, ZCL_CMD_LEVEL_MOVE_WITH_ON_OFF, bytes([DOWN, 254]))
    sent = hk(frames(proc, device, 2500))
    assert sent[-1] == 0 and onoff(device) == 0     # ZCL: Move with On/Off down goes off there


@pytest.mark.parametrize("start_at, sender, down", [
    (200, UP, True),       # the upper half: down, whatever the remote sends
    (200, DOWN, True),
    (60, DOWN, False),     # the lower half: up
    (60, UP, False),
])
@pytest.mark.parametrize("with_onoff", [True, False])
def test_the_module_picks_the_way_of_a_remote_hold(unit, start_at, sender, down, with_onoff):
    proc, device = unit
    device.write_zigbee_attr(1, LEVEL, ATTR, HOLD_BIT)
    lit(proc, device, start_at)
    device.call_zigbee_cmd(1, LEVEL, ZCL_CMD_LEVEL_MOVE_WITH_ON_OFF if with_onoff
                           else ZCL_CMD_LEVEL_MOVE, bytes([sender, 20]))
    sent = hk(frames(proc, device, 920))
    assert len(sent) >= 3 and (falling(sent) if down else rising(sent)), sent
    assert onoff(device) == 1
    assert (level(device) < start_at) if down else (level(device) > start_at)


def test_a_remote_hold_soon_after_the_last_one_goes_the_other_way(unit):
    proc, device = unit
    device.write_zigbee_attr(1, LEVEL, ATTR, HOLD_BIT)
    lit(proc, device, 200)
    first = remote_hold(proc, device, UP, 620)
    after_first = level(device)
    frames(proc, device, 600)                       # within 2 s of its release
    second = remote_hold(proc, device, UP, 620)
    assert falling(first) and rising(second) and after_first < 200 < level(device) + 6
    frames(proc, device, 3000)                      # long after: towards the far end again
    assert falling(remote_hold(proc, device, DOWN, 620))


def test_a_remote_hold_down_stops_at_the_minimum_and_the_light_stays_on(unit):
    proc, device = unit
    device.write_zigbee_attr(1, LEVEL, ATTR, HOLD_BIT)
    lit(proc, device, 200)
    device.call_zigbee_cmd(1, LEVEL, ZCL_CMD_LEVEL_MOVE_WITH_ON_OFF, bytes([UP, 254]))
    sent = hk(frames(proc, device, 2000))
    assert falling(sent) and sent[-1] == MIN and 0 not in sent
    assert (onoff(device), level(device)) == (1, 1)
    device.call_zigbee_cmd(1, LEVEL, ZCL_CMD_LEVEL_STOP_WITH_ON_OFF, b"")
    assert hk(frames(proc, device, 1000)) == []
    assert (onoff(device), level(device)) == (1, 1)


@pytest.mark.parametrize("sender", [UP, DOWN])
def test_a_remote_hold_from_dark_comes_on_at_the_minimum_and_goes_up(unit, sender):
    proc, device = unit
    device.write_zigbee_attr(1, LEVEL, ATTR, HOLD_BIT)
    assert onoff(device) == 0
    device.call_zigbee_cmd(1, LEVEL, ZCL_CMD_LEVEL_MOVE_WITH_ON_OFF, bytes([sender, 50]))
    sent = hk(frames(proc, device, 1520))
    assert sent[0] == MIN and rising(sent) and sent[-1] > MIN, sent
    assert onoff(device) == 1 and 1 < level(device) < 120


def test_the_remote_hold_is_per_channel(unit):
    proc, device = unit
    device.write_zigbee_attr(1, LEVEL, ATTR, HOLD_BIT)
    lit(proc, device, 200, ep=2)
    device.call_zigbee_cmd(2, LEVEL, ZCL_CMD_LEVEL_MOVE_WITH_ON_OFF, bytes([UP, 20]))
    sent = hk(frames(proc, device, 920), 2)
    assert rising(sent) and len(sent) >= 3          # channel 2: the sender's way
    assert level(device, 2) > 200


# --- the remote double tap ---------------------------------------------------------------------

def test_without_it_a_toggle_acts_at_once(unit):
    proc, device = unit
    lit(proc, device, 100)
    toggle(device)
    assert onoff(device) == 0
    assert hk(frames(proc, device, 300))            # the fade-out began at once


def test_a_single_toggle_switches_off_at_the_windows_end(unit):
    proc, device = unit
    device.write_zigbee_attr(1, LEVEL, ATTR, TAP_BIT)
    lit(proc, device, 100)
    toggle(device)
    assert hk(frames(proc, device, WINDOW_MS - 50)) == [] and onoff(device) == 1
    sent = hk(frames(proc, device, 2500))
    assert falling(sent) and sent[-1] == 0          # the off, with its fade-out
    assert (onoff(device), level(device)) == (0, 100)


def test_a_double_tap_goes_to_full_and_never_off(unit):
    proc, device = unit
    device.write_zigbee_attr(1, LEVEL, ATTR, TAP_BIT)
    lit(proc, device, 100)
    toggle(device)
    assert hk(frames(proc, device, 200)) == []
    toggle(device)
    sent = run_t(proc, device, 2000)
    levels = hk([f for _, f in sent])
    assert rising(levels) and levels[-1] == FULL and 0 not in levels
    full_at = next(t for t, f in sent if f[4] == 1 and f[5] == FULL)
    assert 300 <= full_at <= 500, full_at           # in the double tap's fade, 0.4 s
    assert (onoff(device), level(device)) == (1, 254)


def test_a_double_tap_from_dark_goes_to_full_with_a_level_command_between(unit):
    """The first tap switches on at once; a hub that adapts the light as it comes on (a level
    command in the window) does not make the second tap a first one."""
    proc, device = unit
    device.write_zigbee_attr(1, LEVEL, ATTR, TAP_BIT)
    lit(proc, device, 100)
    device.call_zigbee_cmd(1, ONOFF, ZCL_CMD_ONOFF_OFF, b"")
    frames(proc, device, 2500)
    toggle(device)
    first = hk(frames(proc, device, 200))
    assert first[0] == MIN and rising(first) and onoff(device) == 1
    move(device, 120, tenths=0)
    frames(proc, device, 100)
    toggle(device)
    levels = hk(frames(proc, device, 2000))
    assert levels[-1] == FULL and 0 not in levels
    assert (onoff(device), level(device)) == (1, 254)
    frames(proc, device, 2000)
    toggle(device)                                  # after a double tap: a first one again
    frames(proc, device, WINDOW_MS + 100)
    assert onoff(device) == 0


def test_both_bits_on_one_channel_and_the_other_channel_as_ever(unit):
    proc, device = unit
    device.write_zigbee_attr(1, LEVEL, ATTR, HOLD_BIT | TAP_BIT)
    lit(proc, device, 100)
    lit(proc, device, 100, ep=2)
    toggle(device, 2)
    assert onoff(device, 2) == 0                    # channel 2: at once
    assert rising(remote_hold(proc, device, DOWN, 620))        # the lower half: up
    toggle(device)
    frames(proc, device, 200)
    toggle(device)
    assert hk(frames(proc, device, 1500))[-1] == FULL
    assert (onoff(device), level(device)) == (1, 254)


# --- the TS110E's wall switch ------------------------------------------------------------------

def test_the_wall_switchs_toggle_drops_a_waiting_off_and_ends_an_ons_window(unit):
    proc, device = unit
    device.write_zigbee_attr(1, LEVEL, ATTR, TAP_BIT)
    lit(proc, device, 100)
    device.clear_events()
    toggle(device)                                  # the off waits
    frames(proc, device, 100)
    device.press_button(S1)                         # the wall switch (a toggle switch): off
    assert hk(frames(proc, device, 1500))[-1] == 0
    assert onoff(device) == 0
    changes = [e for e in device._events if e.kind == "zcl_attr_change" and
               int(e.payload["ep"]) == 1 and e.payload["cluster"] == "0x0006"]
    assert len(changes) == 1                        # one off: the wall switch's
    toggle(device)                                  # on, at once: its window opens
    frames(proc, device, 100)
    assert onoff(device) == 1
    device.release_button(S1)                       # the wall switch: off, the window ends
    frames(proc, device, 100)
    assert onoff(device) == 0
    toggle(device)                                  # within 0.5 s of that on: a first one
    frames(proc, device, 1500)
    assert (onoff(device), level(device)) == (1, 100)


@pytest.mark.parametrize("mode, stays_on", [(None, True), (DETACHED, False)])
def test_a_wall_switch_hold_in_the_window_of_a_waiting_off(unit, mode, stays_on):
    """The normal mode: the wall switch has the light, the waiting off is dropped and the hold
    dims. Detached: its gestures leave the light alone (they may be the very Toggles of a binding
    to it), the off comes at the window's end."""
    proc, device = unit
    set_switch_type(proc, device, 1, SWITCH_MOMENTARY)
    if mode is not None:
        device.write_zigbee_attr(1, ZCL_CLUSTER_ON_OFF_SWITCH_CONFIG, ATTR_INPUT_MODE, mode)
        frames(proc, device, 300)
    device.write_zigbee_attr(1, LEVEL, ATTR, TAP_BIT)
    lit(proc, device, 100)
    device.press_button(S1)
    frames(proc, device, 200)
    toggle(device)                                  # the hold's gesture comes in its window
    frames(proc, device, 950)
    device.release_button(S1)
    frames(proc, device, 1500)
    assert onoff(device) == (1 if stays_on else 0)
    if stays_on:
        assert level(device) > 100                  # the lower half: the hold went up


# --- the converter -----------------------------------------------------------------------------

def test_the_converter_reads_it_at_configure_and_with_each_keys_get():
    """(That the attribute is in this build's tables: test_hk_dimmer_ts110e_build.py.)"""
    from test_hk_dimmer_ts110e_build import uses
    got = [(what, ep) for what, ep, cluster, attr in uses() if (cluster, attr) == (LEVEL, ATTR)]
    assert sorted(got) == sorted(
        [(what, ep) for ep in (1, 2) for what in ("configure read", "get remote_double_tap",
                                                  "get remote_hold_like_wall_switch")])
