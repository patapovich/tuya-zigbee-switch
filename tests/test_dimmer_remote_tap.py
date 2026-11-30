"""The remote double tap (DIMMER_REMOTE_HOLD builds: bit 1 of Level Control 0xff13 per dimmer, NV
items 74..77, next to the remote hold's bit 0, test_dimmer_remote_hold.py; src/zigbee/
dimmer_cluster.c, dimmer_remote_hold.h): the ZDMS16-2's normal build on the 1 MB map and the
TS110E's build (on its virtual MCU: test_hk_remote.py). Off (the default): a Toggle acts at
once, as before. On, for the Toggles from the network:
- a Toggle that would switch the light off waits 500 ms: a second Toggle in that window takes
  the light to full (MoveToLevelWithOnOff 254 in 0.4 s, as the wall switch's double tap goes
  there for the lights bound to it) and the off never happens; else the off comes at the end;
- a Toggle that switches the light on acts at once; a second one within 500 ms: full, not off;
- after a double tap the next Toggle starts again (a third tap is a first one);
- On, Off and the level commands (not Stop) drop a waiting off; they leave the window of a
  Toggle's on open (a hub that adapts the light as it comes on must not break a double tap from
  off); any off of the light and the wall switch (with Open Dimmer any gesture in the normal
  mode) end either window.

Here: the bits and their NV; the windows in the stub (built with every feature, so with it), on
two channels at once and with both bits on one channel; the module's writes to Open Dimmer (the
full's fade, the late off); the wall switch; the converter's two keys on the one attribute."""
import json
from pathlib import Path

import pytest

from tests.client import StubProc
from tests.conftest import Device

LEVEL, ONOFF = 0x0008, 0x0006
ATTR = 0xFF13
HOLD_BIT, TAP_BIT = 0x01, 0x02
WINDOW_MS = 500                                # DIMMER_REMOTE_TAP_MS
OFF, ON, TOGGLE = 0x00, 0x01, 0x02
MOVE_TO_LEVEL, MOVE, STEP, STOP = 0x00, 0x01, 0x02, 0x03
MOVE_TO_LEVEL_WITH_ONOFF, MOVE_WITH_ONOFF = 0x04, 0x05
OFF_WITH_EFFECT, ON_WITH_RECALL_GLOBAL_SCENE, ON_WITH_TIMED_OFF = 0x40, 0x41, 0x42
UP, DOWN = 0x00, 0x01
RAMP_STEP_MS = 310                             # a ramp step every 300 ms (dimmer_cluster.c)
NV_DIR = Path("stub_nvm_data")
NV_ITEM = 74                                   # NV_ITEM_DIMMER_REMOTE_LOCAL(0)
DIMMER_CFG = "A;B;DM2;P00O01L02S04M03X05;P01O07L08S0AM09X0B;U0E;M;"


def bits(dev, ep: int = 1) -> int:
    return int(dev.read_zigbee_attr(ep, LEVEL, ATTR))


def state(dev, ep: int = 1) -> tuple[int, int]:
    return (int(dev.read_zigbee_attr(ep, ONOFF, 0x0000)),
            int(dev.read_zigbee_attr(ep, LEVEL, 0x0000)))


def toggle(dev, ep: int = 1) -> None:
    dev.call_zigbee_cmd(ep, ONOFF, TOGGLE)


def lit_at(dev, lvl: int, ep: int = 1) -> None:
    dev.call_zigbee_cmd(ep, LEVEL, MOVE_TO_LEVEL_WITH_ONOFF, bytes([lvl, 0, 0]))


def onoff_changes(dev, ep: int = 1) -> int:
    """The on/off changes of that light since the last clear_events()."""
    return len([e for e in dev._events if e.kind == "zcl_attr_change" and
                int(e.payload["ep"]) == ep and e.payload["cluster"] == "0x0006" and
                e.payload["attr"] == "0x0000"])


@pytest.fixture
def dev():
    with StubProc(device_config=DIMMER_CFG) as proc:
        device = Device(proc)
        device.step_time(5000)                 # away from the clock's start
        yield device


@pytest.fixture
def tap(dev):
    dev.write_zigbee_attr(1, LEVEL, ATTR, TAP_BIT)
    return dev


@pytest.fixture
def lit(tap):
    lit_at(tap, 100)
    tap.step_time(1000)
    return tap


# --- the bits ----------------------------------------------------------------------------------

def test_off_by_default_a_toggle_acts_at_once(dev):
    """Today's behaviour: no window, two quick Toggles are off and on again, never full."""
    assert bits(dev) == bits(dev, 2) == 0
    lit_at(dev, 100)
    toggle(dev)
    assert state(dev) == (0, 100)
    toggle(dev)
    assert state(dev) == (1, 100)
    dev.step_time(100)
    toggle(dev)
    dev.step_time(100)
    toggle(dev)
    assert state(dev) == (1, 100)


def test_the_hold_bit_alone_leaves_toggles_as_they_are(dev):
    dev.write_zigbee_attr(1, LEVEL, ATTR, HOLD_BIT)
    lit_at(dev, 100)
    toggle(dev)
    assert state(dev) == (0, 100)
    toggle(dev)
    dev.step_time(100)
    toggle(dev)
    assert state(dev) == (0, 100)


@pytest.mark.parametrize("written, kept",
                         [(0, 0), (1, 1), (2, 2), (3, 3), (5, 1), (6, 2), (0xFF, 3)])
def test_a_write_keeps_the_two_bits_and_drops_any_other(dev, written, kept):
    dev.write_zigbee_attr(1, LEVEL, ATTR, written)
    assert bits(dev) == kept
    item = NV_DIR / f"item_{NV_ITEM:02x}.bin"
    assert (item.read_bytes() == bytes([kept])) if kept else not item.exists()


def test_both_bits_are_kept_in_nv_across_a_restart_per_channel():
    with StubProc(device_config=DIMMER_CFG) as proc:
        dev = Device(proc)
        dev.write_zigbee_attr(1, LEVEL, ATTR, HOLD_BIT | TAP_BIT)
        dev.write_zigbee_attr(2, LEVEL, ATTR, TAP_BIT)
        assert (NV_DIR / f"item_{NV_ITEM:02x}.bin").read_bytes() == b"\x03"
        assert (NV_DIR / f"item_{NV_ITEM + 1:02x}.bin").read_bytes() == b"\x02"
    with StubProc(device_config=DIMMER_CFG) as proc:
        dev = Device(proc)
        dev.step_time(5000)
        assert (bits(dev), bits(dev, 2)) == (3, 2)
        lit_at(dev, 100, ep=2)
        toggle(dev, ep=2)
        assert state(dev, 2) == (1, 100)       # the double tap there: the off waits
        dev.write_zigbee_attr(1, LEVEL, ATTR, HOLD_BIT)
        assert (NV_DIR / f"item_{NV_ITEM:02x}.bin").read_bytes() == b"\x01"
    with StubProc(device_config=DIMMER_CFG) as proc:
        dev = Device(proc)
        assert (bits(dev), bits(dev, 2)) == (1, 2)


@pytest.mark.parametrize("stored, loaded", [(b"\x02", 2), (b"\x03", 3), (b"\x04", 0), (b"\xff", 0)])
def test_a_stored_value_with_a_bit_it_does_not_have_is_both_off(stored, loaded):
    """(No build writes one; none stored at all: test_dimmer_remote_hold.py.)"""
    NV_DIR.mkdir(exist_ok=True)
    (NV_DIR / f"item_{NV_ITEM:02x}.bin").write_bytes(stored)
    with StubProc(device_config=DIMMER_CFG) as proc:
        assert bits(Device(proc)) == loaded


# --- the windows -------------------------------------------------------------------------------

def test_a_single_toggle_switches_off_at_the_windows_end(lit):
    toggle(lit)
    assert state(lit) == (1, 100)
    lit.step_time(WINDOW_MS - 1)
    assert state(lit) == (1, 100)
    lit.step_time(1)
    assert state(lit) == (0, 100)
    lit.step_time(2000)
    toggle(lit)                                # from off: on at once, as ever
    assert state(lit) == (1, 100)


def test_a_double_tap_from_on_goes_to_full_and_never_off(lit):
    toggle(lit)
    lit.step_time(200)
    toggle(lit)
    assert state(lit) == (1, 254)
    lit.step_time(2000)
    assert state(lit) == (1, 254)


def test_a_double_tap_from_off_goes_to_full_instead_of_off(tap):
    lit_at(tap, 100)
    tap.call_zigbee_cmd(1, ONOFF, OFF)
    tap.step_time(1000)
    toggle(tap)
    assert state(tap) == (1, 100)              # the on acts at once
    tap.step_time(300)
    toggle(tap)
    assert state(tap) == (1, 254)
    tap.step_time(2000)
    assert state(tap) == (1, 254)


@pytest.mark.parametrize("after, before, after_tap", [
    (WINDOW_MS - 1, (1, 100), (1, 254)),       # in the window: full
    (WINDOW_MS, (0, 100), (1, 100)),           # its end: the off came, this Toggle is a first one
])
def test_the_edge_of_the_window_from_on(lit, after, before, after_tap):
    toggle(lit)
    lit.step_time(after)
    assert state(lit) == before
    toggle(lit)
    assert state(lit) == after_tap
    lit.step_time(2000)
    assert state(lit) == after_tap             # (an on: nothing waits)


@pytest.mark.parametrize("after, after_tap, later", [
    (WINDOW_MS - 1, (1, 254), (1, 254)),       # in the window: full instead of off
    (WINDOW_MS, (1, 100), (0, 100)),           # after it: a first Toggle, its off waits
])
def test_the_edge_of_the_window_from_off(tap, after, after_tap, later):
    lit_at(tap, 100)
    tap.call_zigbee_cmd(1, ONOFF, OFF)
    tap.step_time(1000)
    toggle(tap)
    tap.step_time(after)
    toggle(tap)
    assert state(tap) == after_tap
    tap.step_time(WINDOW_MS)
    assert state(tap) == later


def test_a_toggle_that_comes_before_the_windows_task_ran_takes_the_off_itself(lit):
    """The window's end and the next Toggle in one main loop pass, the Toggle first: the off is
    carried out (as its task would have), then this Toggle is a first one: on, at once. The task
    does not run late on top of it."""
    toggle(lit)
    proc = lit.p
    lit.clear_events()
    proc.exec("hold_polls 1")
    try:
        lit.step_time(WINDOW_MS)
        toggle(lit)
    finally:
        proc.exec("hold_polls 0")
    assert state(lit) == (1, 100)
    assert onoff_changes(lit) == 2             # off, on
    lit.step_time(2000)
    assert state(lit) == (1, 100)              # an on: no off waits (none dropped, none late)


def test_a_third_tap_starts_again_from_on(lit):
    toggle(lit)
    lit.step_time(100)
    toggle(lit)
    assert state(lit) == (1, 254)
    lit.step_time(100)
    toggle(lit)                                # a first Toggle again: its off waits
    assert state(lit) == (1, 254)
    lit.step_time(WINDOW_MS - 1)
    assert state(lit) == (1, 254)
    lit.step_time(1)
    assert state(lit) == (0, 254)


def test_a_third_tap_starts_again_from_off(tap):
    lit_at(tap, 100)
    tap.call_zigbee_cmd(1, ONOFF, OFF)
    tap.step_time(1000)
    for _ in range(2):
        toggle(tap)
        tap.step_time(100)
    assert state(tap) == (1, 254)
    toggle(tap)
    tap.step_time(100)
    toggle(tap)                                # a fourth: the third's second, full again
    assert state(tap) == (1, 254)
    tap.step_time(2000)
    assert state(tap) == (1, 254)


def test_per_channel(lit):
    lit_at(lit, 100, ep=2)
    toggle(lit, ep=2)
    assert state(lit, 2) == (0, 100)           # channel 2: at once


def test_both_bits_on_one_channel_each_works_as_alone(dev):
    """3 on channel 1: a Move goes the remote hold's way and stops at the minimum, a Toggle pair
    goes to full, a single Toggle's off waits, and from off the hold comes on at the minimum."""
    dev.write_zigbee_attr(1, LEVEL, ATTR, HOLD_BIT | TAP_BIT)
    lit_at(dev, 200)
    dev.step_time(1000)
    dev.call_zigbee_cmd(1, LEVEL, MOVE_WITH_ONOFF, bytes([UP, 254]))   # up, says the sender
    for _ in range(4):
        dev.step_time(RAMP_STEP_MS)
    assert state(dev) == (1, 1)                # the dimmer's way, down, and no off at the bottom
    dev.call_zigbee_cmd(1, LEVEL, STOP)
    toggle(dev)
    dev.step_time(200)
    toggle(dev)
    assert state(dev) == (1, 254)              # the double tap
    dev.step_time(1000)
    toggle(dev)
    dev.step_time(WINDOW_MS - 1)
    assert state(dev) == (1, 254)              # a single one: its off waits
    dev.step_time(1)
    assert state(dev) == (0, 254)
    dev.step_time(1000)
    dev.call_zigbee_cmd(1, LEVEL, MOVE_WITH_ONOFF, bytes([DOWN, 10]))  # down, says the sender
    for _ in range(2):
        dev.step_time(RAMP_STEP_MS)
    dev.call_zigbee_cmd(1, LEVEL, STOP)
    assert state(dev) == (1, 1 + 2 * 3)        # from off: on at the minimum and up


@pytest.fixture
def both_lit(dev):
    """The double tap on both channels, both lit at 100."""
    for ep in (1, 2):
        dev.write_zigbee_attr(ep, LEVEL, ATTR, TAP_BIT)
        lit_at(dev, 100, ep=ep)
    dev.step_time(1000)
    return dev


def test_two_channels_keep_their_own_windows(both_lit):
    """Interleaved: channel 1's double tap goes to full; channel 2's single Toggle in between
    switches it off 500 ms after its own Toggle."""
    dev = both_lit
    toggle(dev, ep=1)
    dev.step_time(200)
    toggle(dev, ep=2)
    dev.step_time(200)
    toggle(dev, ep=1)
    assert (state(dev, 1), state(dev, 2)) == ((1, 254), (1, 100))
    dev.step_time(WINDOW_MS - 200 - 1)
    assert (state(dev, 1), state(dev, 2)) == ((1, 254), (1, 100))
    dev.step_time(1)
    assert (state(dev, 1), state(dev, 2)) == ((1, 254), (0, 100))


def test_a_toggle_on_one_channel_is_no_second_tap_for_the_other(both_lit):
    """Channel 1 on by a Toggle (its window open); channel 2's Toggle later: channel 1's next
    Toggle, 600 ms after its own, is a first one (its off waits), however soon after channel 2's."""
    dev = both_lit
    dev.call_zigbee_cmd(1, ONOFF, OFF)
    dev.step_time(1000)
    toggle(dev, ep=1)                          # on, at once
    dev.step_time(400)
    toggle(dev, ep=2)                          # its off waits
    dev.step_time(200)
    toggle(dev, ep=1)
    assert (state(dev, 1), state(dev, 2)) == ((1, 100), (1, 100))
    dev.step_time(300)
    assert (state(dev, 1), state(dev, 2)) == ((1, 100), (0, 100))
    dev.step_time(200)
    assert state(dev, 1) == (0, 100)


def test_a_group_toggle_pair_takes_both_channels_to_full(both_lit):
    """A switch bound to a group of both lights: each channel counts the group's Toggles."""
    dev = both_lit
    for ep in (1, 2):
        assert dev.p.exec(f"zcl_group add {ep} 7").ok

    def group_toggle():
        assert dev.p.exec(f"zcl_group_cmd 7 0x{ONOFF:04x} 0x{TOGGLE:02x}").ok

    group_toggle()
    dev.step_time(WINDOW_MS - 1)
    assert (state(dev, 1), state(dev, 2)) == ((1, 100), (1, 100))
    dev.step_time(1)
    assert (state(dev, 1), state(dev, 2)) == ((0, 100), (0, 100))
    dev.step_time(1000)
    group_toggle()
    dev.step_time(300)
    group_toggle()
    assert (state(dev, 1), state(dev, 2)) == ((1, 254), (1, 254))


# --- what ends a window ------------------------------------------------------------------------

@pytest.mark.parametrize("cluster, cmd, payload, now, later", [
    (ONOFF, OFF, b"", (0, 100), (0, 100)),                          # the off now, none later
    (ONOFF, ON, b"", (1, 100), (1, 100)),                           # the off dropped
    (ONOFF, ON_WITH_TIMED_OFF, bytes([0]) + (300).to_bytes(2, "little") + bytes(2),
     (1, 100), (1, 100)),
    (ONOFF, ON_WITH_RECALL_GLOBAL_SCENE, b"", (1, 100), (1, 100)),
    (ONOFF, OFF_WITH_EFFECT, bytes([0, 0]), (0, 100), (0, 100)),
    (LEVEL, MOVE_TO_LEVEL, bytes([150, 0, 0]), (1, 150), (1, 150)),
    (LEVEL, MOVE_TO_LEVEL_WITH_ONOFF, bytes([0, 0, 0]), (0, 100), (0, 100)),
    (LEVEL, MOVE_TO_LEVEL_WITH_ONOFF, bytes([180, 0, 0]), (1, 180), (1, 180)),
    (LEVEL, STEP, bytes([0, 20, 0, 0]), (1, 120), (1, 120)),
    (LEVEL, MOVE, bytes([0, 10]), (1, 100), (1, 106)),               # 2 ramp steps of 3 below
    (LEVEL, STOP, b"", (1, 100), (0, 100)),                          # Stop: the off still comes
], ids=["off", "on", "on_with_timed_off", "on_with_recall_global_scene", "off_with_effect",
        "move_to_level", "move_to_level_with_onoff_0", "move_to_level_with_onoff", "step", "move",
        "stop"])
def test_a_command_in_a_waiting_offs_window(lit, cluster, cmd, payload, now, later):
    toggle(lit)
    lit.step_time(100)
    lit.call_zigbee_cmd(1, cluster, cmd, payload)
    assert state(lit) == now
    for _ in range(2):
        lit.step_time(310)
    if cmd == MOVE:
        lit.call_zigbee_cmd(1, LEVEL, STOP)
    assert state(lit) == later
    lit.step_time(2000)
    assert state(lit) == later


def from_off(tap) -> None:
    lit_at(tap, 100)
    tap.call_zigbee_cmd(1, ONOFF, OFF)
    tap.step_time(1000)


@pytest.mark.parametrize("cluster, cmd, payload", [
    (ONOFF, ON, b""),
    (ONOFF, ON_WITH_RECALL_GLOBAL_SCENE, b""),
    (ONOFF, ON_WITH_TIMED_OFF, bytes([0]) + (300).to_bytes(2, "little") + bytes(2)),
    (LEVEL, MOVE_TO_LEVEL, bytes([150, 0, 0])),
    (LEVEL, MOVE_TO_LEVEL_WITH_ONOFF, bytes([180, 5, 0])),          # as a hub adapts a light
    (LEVEL, STEP, bytes([0, 20, 0, 0])),
    (LEVEL, MOVE, bytes([0, 10])),
], ids=["on", "on_with_recall_global_scene", "on_with_timed_off", "move_to_level",
        "move_to_level_with_onoff", "step", "move"])
def test_a_command_that_leaves_the_light_on_keeps_an_ons_window_open(tap, cluster, cmd, payload):
    """A hub that sets the light right after it came on (Adaptive Lighting's adapt on turn-on):
    the second tap, within 500 ms of the first, still goes to full, and no off follows."""
    from_off(tap)
    toggle(tap)
    tap.step_time(100)
    tap.call_zigbee_cmd(1, cluster, cmd, payload)
    tap.step_time(100)
    toggle(tap)
    assert state(tap) == (1, 254)
    tap.step_time(2000)
    assert state(tap) == (1, 254)


def test_a_command_does_not_make_an_ons_window_longer(tap):
    """The window is counted from the Toggle: 500 ms after it the next Toggle is a first one,
    whose off waits, whatever came in between."""
    from_off(tap)
    toggle(tap)
    tap.step_time(WINDOW_MS - 100)
    tap.call_zigbee_cmd(1, LEVEL, MOVE_TO_LEVEL_WITH_ONOFF, bytes([180, 0, 0]))
    tap.step_time(100)
    toggle(tap)
    assert state(tap) == (1, 180)
    tap.step_time(WINDOW_MS)
    assert state(tap) == (0, 180)


@pytest.mark.parametrize("cluster, cmd, payload", [
    (ONOFF, OFF, b""),
    (ONOFF, OFF_WITH_EFFECT, bytes([0, 0])),
    (LEVEL, MOVE_TO_LEVEL_WITH_ONOFF, bytes([0, 0, 0])),
], ids=["off", "off_with_effect", "move_to_level_with_onoff_0"])
def test_an_off_in_an_ons_window_ends_it(tap, cluster, cmd, payload):
    """The next Toggle, still within 500 ms of the first, is a first one from off: on at once at
    the level as ever, not full. That on opens a window of its own."""
    from_off(tap)
    toggle(tap)
    tap.step_time(100)
    tap.call_zigbee_cmd(1, cluster, cmd, payload)
    assert state(tap) == (0, 100)
    tap.step_time(100)
    toggle(tap)
    assert state(tap) == (1, 100)
    tap.step_time(100)
    toggle(tap)
    assert state(tap) == (1, 254)


def test_a_toggle_after_an_off_command_starts_again(lit):
    toggle(lit)
    lit.step_time(100)
    lit.call_zigbee_cmd(1, ONOFF, OFF)
    lit.step_time(100)
    toggle(lit)                                # from off: on, at once, not full
    assert state(lit) == (1, 100)


def test_clearing_the_bit_in_a_window_the_next_toggle_acts_at_once(lit):
    """The waiting off is carried out first, then this Toggle acts as ever: two Toggles, two
    changes (off, on), as when the second one comes after the window."""
    toggle(lit)
    lit.step_time(100)
    lit.write_zigbee_attr(1, LEVEL, ATTR, 0)
    lit.clear_events()
    toggle(lit)
    assert state(lit) == (1, 100)
    assert onoff_changes(lit) == 2             # off, on
    lit.step_time(2000)
    assert state(lit) == (1, 100)


def test_clearing_the_bit_in_a_window_the_off_still_comes_at_its_end(lit):
    toggle(lit)
    lit.step_time(100)
    lit.write_zigbee_attr(1, LEVEL, ATTR, HOLD_BIT)
    lit.step_time(WINDOW_MS - 101)
    assert state(lit) == (1, 100)
    lit.step_time(1)
    assert state(lit) == (0, 100)


# --- the module's writes to the MCU ------------------------------------------------------------

def test_the_full_goes_out_as_the_wall_switchs_double_tap_and_the_off_as_a_toggles():
    """Open Dimmer (the transition time DP): the full is MoveToLevelWithOnOff 254 in 0.4 s
    (DIMMER_BIND_FADE: a binding's double tap); a waiting off goes out at the window's end, with
    the fade settings, as the Toggle's own off would."""
    from test_brightness_fade_time import DP_ON, DP_LEVEL, DP_TIME, MX, lit_at as od_lit_at
    from test_brightness_fade_time import od, tt
    from tuya_mcu import take_tx
    proc, device, mcu = od()
    try:
        device.write_zigbee_attr(1, LEVEL, ATTR, TAP_BIT)
        od_lit_at(device, mcu, 100)
        mcu.writes.clear()
        toggle(device)
        device.step_time(200)
        toggle(device)
        mcu.serve(1000)
        assert mcu.writes == [(DP_TIME, 400), (DP_ON, 1), (DP_LEVEL, MX)]
        device.step_time(2000)
        mcu.writes.clear()
        toggle(device)
        device.step_time(WINDOW_MS - 50)
        assert take_tx(proc) == b""            # nothing yet
        mcu.serve(200)
        assert mcu.writes == [(DP_ON, 0)]
        # in the time of a command just before: taken back at once, as for any Toggle
        od_lit_at(device, mcu, 100)
        device.call_zigbee_cmd(1, LEVEL, MOVE_TO_LEVEL, bytes([120]) + tt(20))
        mcu.serve()
        mcu.writes.clear()
        toggle(device)
        mcu.serve(1000)
        assert mcu.writes == [(DP_TIME, 0), (DP_ON, 0)]
    finally:
        proc.stop()


def test_a_move_that_runs_goes_on_until_the_waiting_off():
    """A Toggle during a Move's ramp: the ramp goes on in the window, and the off at its end stops
    it, as the Toggle's own off would; the ramp's step time (0.3 s) is taken back first, so the
    off has the fade settings. A Move down with On/Off that reaches the bottom in the window
    turns the light off there (ZCL): no second off at the window's end."""
    from test_brightness_fade_time import DP_ON, DP_LEVEL, DP_TIME, lit_at as od_lit_at, od
    proc, device, mcu = od()
    try:
        device.write_zigbee_attr(1, LEVEL, ATTR, TAP_BIT)
        od_lit_at(device, mcu, 100)
        mcu.writes.clear()
        device.call_zigbee_cmd(1, LEVEL, MOVE, bytes([0, 10]))       # up, 3 levels a step
        toggle(device)
        mcu.serve(1500)
        assert [dp for dp, _ in mcu.writes] == [DP_TIME, DP_LEVEL, DP_TIME, DP_ON]
        assert mcu.writes[0][1] == 300 and mcu.writes[2:] == [(DP_TIME, 0), (DP_ON, 0)]
        assert state(device) == (0, 103)
        od_lit_at(device, mcu, 10)
        mcu.writes.clear()
        device.call_zigbee_cmd(1, LEVEL, MOVE_WITH_ONOFF, bytes([1, 100]))   # down, 30 a step
        toggle(device)
        mcu.serve(1500)
        assert [w for w in mcu.writes if w[0] == DP_ON] == [(DP_ON, 0)]     # one off: the Move's
        assert state(device)[0] == 0
    finally:
        proc.stop()


# --- the wall switch ---------------------------------------------------------------------------

@pytest.fixture
def stock():
    """The stock MCU (the module does it with any MCU), channel 1 lit at 100, the double tap on."""
    from test_dimmer_mcu import known_off, set_level, start
    proc, device = start()
    known_off(proc)
    set_level(proc, device, 100)               # (the first contact too)
    device.write_zigbee_attr(1, LEVEL, ATTR, TAP_BIT)
    yield proc, device
    proc.stop()


def onoff_writes(proc, device, ms: int) -> list[int]:
    """The on / off writes to channel 1 in that time (each answered as the MCU does)."""
    from test_dimmer_mcu import DP_ON_L1, ack_writes
    out = []
    for _ in range(ms // 100):
        device.step_time(100)
        out += [v for dp, v in ack_writes(proc, device) if dp == DP_ON_L1]
    return out


def test_without_the_wall_switch_the_off_goes_out_at_the_windows_end(stock):
    proc, device = stock
    toggle(device)
    assert onoff_writes(proc, device, 1000) == [0]


def test_the_wall_switch_drops_a_waiting_off(stock):
    """Its off (the MCU's own): the light is off already, nothing more goes out."""
    from test_dimmer_mcu import DP_ON_L1
    from tuya_mcu import bool_dp, mcu_report
    proc, device = stock
    toggle(device)
    device.step_time(100)
    mcu_report(proc, bool_dp(DP_ON_L1, 0))
    assert state(device)[0] == 0
    assert onoff_writes(proc, device, 1000) == []


def test_the_wall_switch_ends_the_window_of_an_on(stock):
    from test_dimmer_mcu import DP_ON_L1, ack_writes
    from tuya_mcu import bool_dp, mcu_report
    proc, device = stock
    device.call_zigbee_cmd(1, ONOFF, OFF)
    ack_writes(proc, device)
    device.step_time(2000)
    toggle(device)                             # on, at once
    ack_writes(proc, device)
    assert state(device)[0] == 1
    mcu_report(proc, bool_dp(DP_ON_L1, 0))     # the wall switch: off
    device.step_time(100)
    toggle(device)                             # within 500 ms of the on: a first one, on
    assert state(device) == (1, 100)


@pytest.mark.parametrize("mode, gesture_, later", [
    (0, 4, 1),     # the normal mode, a hold: the wall switch acts on the light, the off dropped
    (0, 1, 1),     # the normal mode, any gesture
    (1, 1, 0),     # detached: a gesture leaves the light to the bindings, the off comes
])
def test_an_open_dimmer_gesture_in_the_normal_mode_drops_a_waiting_off(mode, gesture_, later):
    from test_dimmer_bindings import gesture, od
    proc, device, mcu = od(mode)
    try:
        device.write_zigbee_attr(1, LEVEL, ATTR, TAP_BIT)
        device.call_zigbee_cmd(1, LEVEL, MOVE_TO_LEVEL_WITH_ONOFF, bytes([100, 0, 0]))
        mcu.serve(3500)
        toggle(device)
        gesture(proc, device, gesture_)
        mcu.serve(1000)
        assert state(device)[0] == later
    finally:
        proc.stop()


# --- the converter -----------------------------------------------------------------------------

# The ZDMS16-2 with Open Dimmer 2.2.0 (test_converter_open_dimmer_22.SET) whose endpoints answer a
# read of genLevelCtrl 0xff13 with bits[ep] (undefined: no answer) and keep what is written there;
# rmw(key, value, ep): a set, with its reads and writes; fzc(ep, data): every genLevelCtrl report
# converter's output, merged. Imported by test_dimmer_remote_hold.py (its converter test).
_BITS = """
const bits = {1: 0, 2: 0};
for (const id of [1, 2]) {
    const ep = dev.getEndpoint(id);
    const read = ep.read, write = ep.write;
    ep.read = async (cluster, attrs) => {
        if (cluster !== "genLevelCtrl" || attrs.length !== 1 || attrs[0] !== 0xff13) return read(cluster, attrs);
        h.log.push(["read", id, cluster, attrs]);
        return bits[id] === undefined ? {} : {[0xff13]: bits[id]};
    };
    ep.write = async (cluster, payload) => {
        if (cluster === "genLevelCtrl" && payload[0xff13]) bits[id] = payload[0xff13].value;
        return write(cluster, payload);
    };
}
const rmw = async (key, value, ep = 1) => {
    h.log.length = 0;
    try {
        const r = await tz(key).convertSet(dev.getEndpoint(ep), key, value, {device: dev, mapped: model, options: {}});
        return [h.log.filter((l) => ["read", "write", "command"].includes(l[0])), r?.state ?? null];
    } catch (error) {
        return error.message;
    }
};
const fzc = (ep, data) => Object.assign({}, ...def.extend.filter((x) => !x.fake).flatMap((x) => x.fromZigbee ?? [])
    .filter((f) => f.cluster === "genLevelCtrl")
    .map((f) => f.convert(model, {device: dev, endpoint: {ID: ep}, data}, () => {}, {}, {device: dev}))
    .filter((r) => r !== undefined));
"""


def _bits_set() -> str:
    from test_converter_open_dimmer_22 import SET
    return SET + _BITS


BITS_SET = _bits_set()


def test_the_converter_shows_both_keys_on_the_zdms16_2_and_the_ts110e():
    from generated_converter import run_node
    from test_converter_own_mcu import ZDMS
    out = json.loads(run_node(ZDMS + """
const ver = (v) => { const d = h.device(); d.getEndpoint(1).clusters.genBasic.attributes[0xff12] = v; return d; };
const ts = definitions.find((d) => d.model === "TS110E_2gang_2");
const names = (d, dev) => d.extend.filter((x) => !x.fake).flatMap((x) => x.exposes ?? [])
    .flatMap((x) => (typeof x === "function" ? x(dev, {}) : [x]))
    .map((x) => `${x.name}${x.endpoint ? "_" + x.endpoint : ""}`);
const ex = def.extend.filter((x) => !x.fake).flatMap((x) => x.exposes ?? [])
    .flatMap((x) => (typeof x === "function" ? x(ver("2.2.8 own"), {}) : [x]))
    .filter((x) => x.name === "remote_double_tap");
const remote = (n) => n.startsWith("remote_");
console.log(JSON.stringify({
    od: shown(ver("2.2.8 own")).filter(remote),
    stock: shown(ver("1.0.7")).filter(remote),
    show: shown(ver("1.0.7"), {open_dimmer_settings: "show"}).filter(remote),
    ts110e: names(ts, ver("1.0.0")).filter(remote),
    tsText: ts.extend.filter((x) => !x.fake).flatMap((x) => x.exposes ?? [])
        .flatMap((x) => (typeof x === "function" ? x(ver("1.0.0"), {}) : [x]))
        .filter((x) => x.name === "remote_double_tap").map((x) => x.description),
    expose: ex.map((x) => ({type: x.type, access: x.access, label: x.label, category: x.category,
                            on: x.value_on, off: x.value_off, description: x.description})),
}));
"""))
    assert out["od"] == out["show"] == ["remote_hold_like_wall_switch_l1", "remote_double_tap_l1",
                                        "remote_hold_like_wall_switch_l2", "remote_double_tap_l2"]
    assert out["stock"] == []
    assert out["ts110e"] == out["od"]          # the TS110E: always
    assert len(out["tsText"]) == 2
    for text in out["tsText"]:                 # its wall switch is the module's own, no Open Dimmer
        assert "or a wall switch gesture in the normal mode within the 0.5 s" in text
        assert "Open Dimmer" not in text and "1 MB flash map" not in text
        assert "Firmware 1.2.0 and newer; an older build refuses it" in text
    assert len(out["expose"]) == 2
    x = out["expose"][0]
    assert (x["type"], x["access"], x["category"], x["on"], x["off"]) == \
        ("binary", 7, "config", True, False)
    assert x["label"] == "Remote double tap to full"
    for words in ("sends a toggle per tap", "takes the light to full", "waits 0.5 s",
                  "acts at once", "After a double tap the next toggle starts again",
                  "every toggle that switches the light off acts 0.5 s later, also one from Home "
                  "Assistant or Zigbee2MQTT", "action mode toggle_simple",
                  "any off of the light (also the wall switch's) or an Open Dimmer wall switch "
                  "gesture in the normal mode within the 0.5 s drops a waiting off",
                  "leaves the window of a toggle's on open", "Off (default)",
                  "Module builds on the 1 MB flash map"):
        assert words in x["description"], words


def test_the_converter_writes_each_key_and_keeps_the_other_bit():
    from generated_converter import run_node
    out = json.loads(run_node(BITS_SET + """
(async () => {
    const steps = [];
    bits[1] = 1;
    steps.push(await rmw("remote_double_tap", true));             // 1 -> 3
    steps.push(await rmw("remote_hold_like_wall_switch", false));  // 3 -> 2
    steps.push(await rmw("remote_double_tap", "OFF"));             // 2 -> 0
    steps.push(await rmw("remote_hold_like_wall_switch", "ON"));   // 0 -> 1
    bits[2] = 0xff;
    steps.push(await rmw("remote_double_tap", false, 2));          // bit 7..2: dropped
    bits[1] = undefined;
    steps.push(await rmw("remote_double_tap", true));              // no answer: nothing written
    steps.push(await rmw("remote_double_tap", "maybe"));
    console.log(JSON.stringify({steps, bits}));
})();
"""))
    w = lambda ep, v: ["write", ep, "genLevelCtrl", {str(ATTR): {"value": v, "type": 0x18}}]
    r = lambda ep: ["read", ep, "genLevelCtrl", [ATTR]]
    s = out["steps"]
    assert s[0] == [[r(1), w(1, 3)], {"remote_double_tap": True}]
    assert s[1] == [[r(1), w(1, 2)], {"remote_hold_like_wall_switch": False}]
    assert s[2] == [[r(1), w(1, 0)], {"remote_double_tap": False}]
    assert s[3] == [[r(1), w(1, 1)], {"remote_hold_like_wall_switch": True}]
    assert s[4] == [[r(2), w(2, 1)], {"remote_double_tap": False}]
    assert "no answer to the read" in s[5] and "nothing written" in s[5]
    assert "true or false" in s[6]
    assert out["bits"] == {"2": 1}             # (1: undefined, not in JSON)


def test_the_converter_publishes_both_keys_from_one_report():
    from generated_converter import run_node
    out = json.loads(run_node(BITS_SET + """
console.log(JSON.stringify([0, 1, 2, 3].map((v) => fzc(1 + (v & 1), {[0xff13]: v}))));
"""))
    assert out == [
        {"remote_hold_like_wall_switch_l1": False, "remote_double_tap_l1": False},
        {"remote_hold_like_wall_switch_l2": True, "remote_double_tap_l2": False},
        {"remote_hold_like_wall_switch_l1": False, "remote_double_tap_l1": True},
        {"remote_hold_like_wall_switch_l2": True, "remote_double_tap_l2": True},
    ]


def test_the_level_move_rate_is_in_levels_per_second():
    """The switch's level_move_rate is its Move's ZCL rate (switch_cluster.c), levels per second."""
    from generated_converter import custom_converter_js
    js = custom_converter_js()
    assert "steps per ms" not in js
    assert 'description: "Level (dim) move rate of a hold, in levels per second"' in js
