"""A remote's hold like the wall switch's (DIMMER_REMOTE_HOLD, src/zigbee/dimmer_remote_hold.h and
dimmer_cluster.c; bit 0 of Level Control 0xff13 per dimmer, NV items 74..77, which bit 1 shares
with the remote double tap, test_dimmer_remote_tap.py): the ZDMS16-2's normal build on the 1 MB
map and the TS110E's build (on its virtual MCU: test_hk_remote.py). Off (the default): a
network Move goes the sender's way and a Move with
On/Off down turns the light off at the bottom, as ZCL says and as before. On: the dimmer picks
the way as Open Dimmer picks its wall switch hold's (open-dimmer src/dimmer.c
dimmer_hold_begin(), without its learnt level bands) and a move down stops at the minimum with
the light on; a Stop ends it, the rate is the sender's, a Move with On/Off from off still turns
the light on at the minimum and goes up.

Here:
- the rule (dimmer_remote_hold_up(), pure) on the host: every branch and its bounds;
- the stub (built with every feature, so with it): the default, each way, the stop at the
  minimum, Stop, the rate, from off, a Move without On/Off while off (ExecuteIfOff: no hold), a
  timed move, a hold soon after the last one, a copy of a hold's Move, an off between, per
  channel, NV across a restart, a unit without the item (as the 1 MB map's transition leaves it:
  it copies the NV as it is and no build before writes the item);
- the build: the flag in the ZDMS16-2's normal build and the TS110E's only, every use of it
  behind the flag;
- the converter: shown where the attribute is (the ZDMS16-2, as its Open Dimmer settings; the
  TS110E, always), its write, its report and its read at configure."""
import ctypes
import json
import re
import subprocess
from pathlib import Path

import pytest

from tests.client import StubProc
from tests.conftest import Device
from tests.zcl_consts import (
    ZCL_CLUSTER_LEVEL_CONTROL,
    ZCL_CLUSTER_ON_OFF,
    ZCL_CMD_LEVEL_MOVE,
    ZCL_CMD_LEVEL_MOVE_TO_LEVEL_WITH_ON_OFF,
    ZCL_CMD_LEVEL_MOVE_WITH_ON_OFF,
    ZCL_CMD_LEVEL_STOP,
    ZCL_CMD_LEVEL_STOP_WITH_ON_OFF,
    ZCL_LEVEL_MOVE_DOWN,
    ZCL_LEVEL_MOVE_UP,
)

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
TELINK_DIR = SRC / "telink"

LEVEL, ONOFF = ZCL_CLUSTER_LEVEL_CONTROL, ZCL_CLUSTER_ON_OFF
REMOTE_HOLD = 0xFF13
NV_DIR = Path("stub_nvm_data")
NV_ITEM = 74                                   # NV_ITEM_DIMMER_REMOTE_LOCAL(0)

DIMMER_CFG = "A;B;DM2;P00O01L02S04M03X05;P01O07L08S0AM09X0B;U0E;M;"
RAMP_PERIOD_MS = 300                           # a step every 300 ms (dimmer_cluster.c)
UP, DOWN = ZCL_LEVEL_MOVE_UP, ZCL_LEVEL_MOVE_DOWN
NONE, LAST_UP, LAST_DOWN = 0, 1, 2             # DIMMER_REMOTE_HOLD_*
SEQ_MS = 2000                                  # DIMMER_REMOTE_HOLD_SEQ_MS
SAME_MS = 500                                  # DIMMER_REMOTE_HOLD_SAME_MS
EXECUTE_IF_OFF = bytes([0x01, 0x01])           # a command's options: mask, override


# --- the rule ----------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def rule(tmp_path_factory):
    d = tmp_path_factory.mktemp("remote_hold")
    (d / "rule.c").write_text('#include "zigbee/dimmer_remote_hold.h"\n'
                              "uint8_t h_up(uint8_t on, uint8_t level, uint8_t last, uint32_t since) {\n"
                              "    return dimmer_remote_hold_up(on, level, last, since);\n}\n")
    subprocess.run(["cc", "-shared", "-fPIC", "-Wall", "-Wextra", "-Werror", "-I", str(SRC),
                    str(d / "rule.c"), "-o", str(d / "rule.so")], check=True)
    lib = ctypes.CDLL(str(d / "rule.so"))
    lib.h_up.argtypes = [ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint32]
    lib.h_up.restype = ctypes.c_uint8
    return lambda on, level, last=NONE, since=0: lib.h_up(on, level, last, since)


@pytest.mark.parametrize("level, up", [
    (1, 1), (2, 1), (3, 1),          # at or near the minimum (within 2 levels): up
    (4, 1), (127, 1),                # the lower half: towards the far end, up
    (128, 0), (251, 0),              # the upper half: down
    (252, 0), (253, 0), (254, 0),    # at or near the maximum: down
])
def test_the_rule_without_a_hold_before(rule, level, up):
    assert rule(1, level) == up
    assert rule(1, level, LAST_UP, SEQ_MS + 1) == up      # one that ended long enough ago
    assert rule(1, level, LAST_DOWN, 0xFFFFFFFF) == up


@pytest.mark.parametrize("level", [1, 2, 3, 100, 200, 254])
@pytest.mark.parametrize("last", [NONE, LAST_UP, LAST_DOWN])
def test_from_off_always_up(rule, level, last):
    assert rule(0, level, last, 0) == 1


@pytest.mark.parametrize("level", [4, 50, 127, 128, 200, 251])
def test_soon_after_the_last_hold_the_other_way(rule, level):
    for since in (0, 1, SEQ_MS):
        assert rule(1, level, LAST_UP, since) == 0
        assert rule(1, level, LAST_DOWN, since) == 1
    assert rule(1, level, LAST_UP, SEQ_MS + 1) == (level < 128)
    assert rule(1, level, NONE, 0) == (level < 128)     # none since the light came on


@pytest.mark.parametrize("level, up", [(1, 1), (3, 1), (252, 0), (254, 0)])
def test_an_end_wins_over_the_other_way(rule, level, up):
    """As in Open Dimmer: at an end the way is the only one there is."""
    for last in (LAST_UP, LAST_DOWN):
        assert rule(1, level, last, 0) == up


# --- the stub ----------------------------------------------------------------------------------

def level(dev, ep: int = 1) -> int:
    return int(dev.read_zigbee_attr(ep, LEVEL, 0x0000))


def onoff(dev, ep: int = 1) -> int:
    return int(dev.read_zigbee_attr(ep, ONOFF, 0x0000))


def setting(dev, ep: int = 1) -> int:
    return int(dev.read_zigbee_attr(ep, LEVEL, REMOTE_HOLD))


def lit_at(dev, lvl: int, ep: int = 1) -> None:
    dev.call_zigbee_cmd(ep, LEVEL, ZCL_CMD_LEVEL_MOVE_TO_LEVEL_WITH_ON_OFF, bytes([lvl, 0, 0]))


def hold(dev, way: int, rate: int = 10, steps: int = 2, with_onoff: bool = True, ep: int = 1):
    """A hold of `steps` ramp steps (rate 10/s: 3 levels a step), then its release (Stop)."""
    cmd = ZCL_CMD_LEVEL_MOVE_WITH_ON_OFF if with_onoff else ZCL_CMD_LEVEL_MOVE
    dev.call_zigbee_cmd(ep, LEVEL, cmd, bytes([way, rate]))
    for _ in range(steps):
        dev.step_time(RAMP_PERIOD_MS + 10)
    dev.call_zigbee_cmd(ep, LEVEL, ZCL_CMD_LEVEL_STOP_WITH_ON_OFF if with_onoff else ZCL_CMD_LEVEL_STOP)


@pytest.fixture
def dev():
    with StubProc(device_config=DIMMER_CFG) as proc:
        device = Device(proc)
        device.step_time(5000)                 # away from the clock's start
        yield device


@pytest.fixture
def local(dev):
    dev.write_zigbee_attr(1, LEVEL, REMOTE_HOLD, 1)
    return dev


def test_off_by_default_the_senders_way_and_off_at_the_bottom(dev):
    """Today's ZCL behaviour, unchanged."""
    assert setting(dev) == 0 and setting(dev, 2) == 0
    lit_at(dev, 200)
    hold(dev, UP)
    assert level(dev) == 206                   # up from the upper half: the sender's way
    lit_at(dev, 50)
    hold(dev, DOWN)
    assert level(dev) == 44
    hold(dev, UP)                              # right after: the sender's way again
    assert level(dev) == 50
    dev.call_zigbee_cmd(1, LEVEL, ZCL_CMD_LEVEL_MOVE_WITH_ON_OFF, bytes([DOWN, 254]))
    for _ in range(3):
        dev.step_time(RAMP_PERIOD_MS + 10)
    assert onoff(dev) == 0                     # ZCL: Move with On/Off down goes off at the bottom


def test_off_by_default_nothing_moves_from_off_down(dev):
    dev.call_zigbee_cmd(1, LEVEL, ZCL_CMD_LEVEL_MOVE_WITH_ON_OFF, bytes([DOWN, 10]))
    dev.step_time(2 * RAMP_PERIOD_MS)
    assert onoff(dev) == 0


@pytest.mark.parametrize("start, way, want", [
    (200, UP, 194),        # the upper half: down, whatever the sender says
    (200, DOWN, 194),
    (50, DOWN, 56),        # the lower half: up
    (50, UP, 56),
    (1, DOWN, 7),          # at the minimum: up
    (254, UP, 248),        # at the maximum: down
])
@pytest.mark.parametrize("with_onoff", [True, False])
def test_the_dimmer_picks_the_way(local, start, way, want, with_onoff):
    lit_at(local, start)
    hold(local, way, with_onoff=with_onoff)
    assert (level(local), onoff(local)) == (want, 1)


def test_down_it_stops_at_the_minimum_and_the_light_stays_on(local):
    lit_at(local, 200)
    local.call_zigbee_cmd(1, LEVEL, ZCL_CMD_LEVEL_MOVE_WITH_ON_OFF, bytes([DOWN, 254]))
    for _ in range(4):
        local.step_time(RAMP_PERIOD_MS + 10)
    assert (level(local), onoff(local)) == (1, 1)
    local.call_zigbee_cmd(1, LEVEL, ZCL_CMD_LEVEL_STOP_WITH_ON_OFF)
    assert (level(local), onoff(local)) == (1, 1)


def test_stop_ends_it_and_the_rate_is_the_senders(local):
    lit_at(local, 50)
    local.call_zigbee_cmd(1, LEVEL, ZCL_CMD_LEVEL_MOVE_WITH_ON_OFF, bytes([DOWN, 100]))
    for _ in range(2):
        local.step_time(RAMP_PERIOD_MS + 10)
    assert level(local) == 50 + 2 * 30         # 100 levels/s: 30 a step, up
    local.call_zigbee_cmd(1, LEVEL, ZCL_CMD_LEVEL_STOP_WITH_ON_OFF)
    for _ in range(3):
        local.step_time(RAMP_PERIOD_MS + 10)
    assert level(local) == 110


@pytest.mark.parametrize("way", [UP, DOWN])
def test_from_off_it_comes_on_at_the_minimum_and_goes_up(local, way):
    assert onoff(local) == 0
    hold(local, way)
    assert (level(local), onoff(local)) == (1 + 2 * 3, 1)


def test_a_move_without_onoff_from_off_still_moves_nothing(local):
    local.call_zigbee_cmd(1, LEVEL, ZCL_CMD_LEVEL_MOVE, bytes([UP, 10]))
    local.step_time(2 * RAMP_PERIOD_MS)
    assert onoff(local) == 0


def test_a_move_without_onoff_while_off_with_execute_if_off_is_no_hold(local):
    """ExecuteIfOff (here the command's options): the level the light comes on at moves and the
    light stays off. That is no hold: the sender's way (down too), and nothing is kept for the
    next hold."""
    lit_at(local, 200)
    local.call_zigbee_cmd(1, ONOFF, 0x00)      # Off
    for way, want in ((DOWN, 194), (UP, 200), (DOWN, 194)):
        local.call_zigbee_cmd(1, LEVEL, ZCL_CMD_LEVEL_MOVE, bytes([way, 10]) + EXECUTE_IF_OFF)
        for _ in range(2):
            local.step_time(RAMP_PERIOD_MS + 10)
        local.call_zigbee_cmd(1, LEVEL, ZCL_CMD_LEVEL_STOP)
        assert (level(local), onoff(local)) == (want, 0)
    local.call_zigbee_cmd(1, ONOFF, 0x01)      # On: at 194, right after the last move's Stop
    assert (level(local), onoff(local)) == (194, 1)
    hold(local, UP)
    assert level(local) == 188                 # the upper half: down (a kept "down" would
    #                                            have sent it the other way, up)


@pytest.mark.parametrize("at_ms, sender, way", [
    (5000, UP, -3),        # 5 s in: the light is in the upper half, down (the move's end: up)
    (25000, DOWN, +3),     # 25 s in: the lower half, up
])
def test_during_a_timed_move_the_way_is_from_where_the_light_is(at_ms, sender, way):
    """During a timed move CurrentLevel is the move's end (test_brightness_fade_time.py): the
    way comes from where the light is. Open Dimmer's timed move 254 -> 10 in 30 s."""
    from test_brightness_fade_time import DP_LEVEL, DP_TIME, MN, MX, slow_at, slow_move, uptime
    from test_dimmer_mcu import scaled_to_tuya
    proc, device, mcu, t0 = slow_move()
    try:
        device.write_zigbee_attr(1, LEVEL, REMOTE_HOLD, 1)
        device.step_time(t0 + at_ms - uptime(device))
        mcu.writes.clear()
        device.call_zigbee_cmd(1, LEVEL, ZCL_CMD_LEVEL_MOVE, bytes([sender, 10]))  # 3 a step
        device.step_time(RAMP_PERIOD_MS)                                         # its first
        mcu.serve()
        to = slow_at(at_ms + RAMP_PERIOD_MS) + way
        assert mcu.writes[:2] == [(DP_TIME, RAMP_PERIOD_MS), (DP_LEVEL, scaled_to_tuya(to, MN, MX))]
    finally:
        proc.stop()


def test_a_hold_soon_after_the_last_one_goes_the_other_way(local):
    """Within 2 s of the last one's release (the bound included); later the far end's way."""
    lit_at(local, 200)
    hold(local, UP)
    assert level(local) == 194                 # the upper half: down
    local.step_time(SEQ_MS)
    hold(local, DOWN)
    assert level(local) == 200                 # 2 s after the release: the other way, up
    local.step_time(1000)
    hold(local, UP)
    assert level(local) == 194                 # 1 s later: the other way again, down
    local.step_time(SEQ_MS + 1)
    hold(local, UP)
    assert level(local) == 188                 # just past 2 s: towards the far end, down


def test_a_hold_that_ran_to_the_end_ends_at_its_release(local):
    """The end of the range is not its end: the release is (2 s from there)."""
    lit_at(local, 240)
    hold(local, DOWN, rate=254, steps=1)       # the upper half: down, 76 a step
    assert level(local) == 164
    local.step_time(500)
    local.call_zigbee_cmd(1, LEVEL, ZCL_CMD_LEVEL_MOVE_WITH_ON_OFF, bytes([UP, 254]))
    for _ in range(4):
        local.step_time(RAMP_PERIOD_MS + 10)   # the other way, up: at 254 after 2 steps
    assert level(local) == 254
    local.step_time(3000)                      # held on at the top for 3 s, then let go
    local.call_zigbee_cmd(1, LEVEL, ZCL_CMD_LEVEL_STOP_WITH_ON_OFF)
    local.step_time(1500)
    lit_at(local, 100)                         # (a level set between: still 1.5 s after it)
    hold(local, UP)
    assert level(local) == 94                  # the other way from up: down (from the end of
    #                                            the range, 4.5 s, the lower half's way: up)


def test_an_off_between_starts_over(local):
    """No correction across an off (Open Dimmer's rule)."""
    lit_at(local, 100)
    hold(local, DOWN)
    assert level(local) == 106
    local.call_zigbee_cmd(1, ONOFF, 0x00)      # Off
    local.call_zigbee_cmd(1, ONOFF, 0x01)      # On: back at 106
    hold(local, DOWN)
    assert level(local) == 112                 # the lower half: up, not the other way


def test_a_lost_release_the_next_hold_goes_the_other_way(local):
    lit_at(local, 100)
    local.call_zigbee_cmd(1, LEVEL, ZCL_CMD_LEVEL_MOVE_WITH_ON_OFF, bytes([UP, 10]))
    for _ in range(2):
        local.step_time(RAMP_PERIOD_MS + 10)
    assert level(local) == 106                 # up; its Stop does not come
    hold(local, UP)
    assert level(local) == 100                 # the next press: the other way


@pytest.mark.parametrize("after_ms, want", [
    (SAME_MS - 1, 194),    # a copy of the hold's Move: its way, down
    (SAME_MS, 200),        # the next hold after a lost Stop: the other way, up
])
def test_a_copy_of_a_holds_move_keeps_its_way(local, after_ms, want):
    """A switch bound to the light and to a group of it: each hold's Move and Stop come twice.
    A Move within 0.5 s of the start of a hold whose Stop has not come is a copy and keeps the
    way; a later one is the next hold (test_a_lost_release_the_next_hold_goes_the_other_way)."""
    lit_at(local, 200)
    local.call_zigbee_cmd(1, LEVEL, ZCL_CMD_LEVEL_MOVE_WITH_ON_OFF, bytes([UP, 10]))
    local.step_time(after_ms)                  # its first step: down, 197
    local.call_zigbee_cmd(1, LEVEL, ZCL_CMD_LEVEL_MOVE_WITH_ON_OFF, bytes([UP, 10]))
    local.step_time(RAMP_PERIOD_MS + 10)
    local.call_zigbee_cmd(1, LEVEL, ZCL_CMD_LEVEL_STOP_WITH_ON_OFF)
    local.call_zigbee_cmd(1, LEVEL, ZCL_CMD_LEVEL_STOP_WITH_ON_OFF)
    assert (level(local), onoff(local)) == (want, 1)


def test_per_channel(local):
    lit_at(local, 200, ep=2)
    hold(local, UP, ep=2)
    assert level(local, 2) == 206              # channel 2: the sender's way
    assert setting(local, 2) == 0


def test_it_is_kept_in_nv_across_a_restart_per_channel(tmp_path):
    with StubProc(device_config=DIMMER_CFG) as proc:
        dev = Device(proc)
        dev.write_zigbee_attr(1, LEVEL, REMOTE_HOLD, 1)
        assert (NV_DIR / f"item_{NV_ITEM:02x}.bin").read_bytes() == b"\x01"
        assert not (NV_DIR / f"item_{NV_ITEM + 1:02x}.bin").exists()
    with StubProc(device_config=DIMMER_CFG) as proc:
        dev = Device(proc)
        dev.step_time(5000)
        assert (setting(dev), setting(dev, 2)) == (1, 0)
        lit_at(dev, 200)
        hold(dev, UP)
        assert level(dev) == 194
        dev.write_zigbee_attr(1, LEVEL, REMOTE_HOLD, 0)
        assert (NV_DIR / f"item_{NV_ITEM:02x}.bin").read_bytes() == b"\x00"
    with StubProc(device_config=DIMMER_CFG) as proc:
        assert setting(Device(proc)) == 0


def test_a_bit_it_does_not_have_is_dropped(dev):
    """Bit 0 with bit 2, which is none (test_dimmer_remote_tap.py: the two bits)."""
    dev.write_zigbee_attr(1, LEVEL, REMOTE_HOLD, 5)
    assert setting(dev) == 1
    assert (NV_DIR / f"item_{NV_ITEM:02x}.bin").read_bytes() == b"\x01"


def test_a_unit_without_the_item_starts_with_it_off():
    """As after the 1 MB map's transition: it copies the NV as it is (whole modules), and no
    build before writes items 74..77; the unit's other dimmer settings are there."""
    with StubProc(device_config=DIMMER_CFG) as proc:
        dev = Device(proc)
        dev.write_zigbee_attr(1, LEVEL, 0x0011, 120)          # OnLevel (NV item 38)
        dev.write_zigbee_attr(1, LEVEL, 0x0014, 80)           # DefaultMoveRate (NV item 42)
    assert sorted(p.name for p in NV_DIR.glob("item_4[a-d].bin")) == []
    with StubProc(device_config=DIMMER_CFG) as proc:
        dev = Device(proc)
        assert int(dev.read_zigbee_attr(1, LEVEL, 0x0011)) == 120
        assert (setting(dev), setting(dev, 2)) == (0, 0)
    for k in range(4):                         # a stored byte with a bit it does not have: off
        (NV_DIR / f"item_{NV_ITEM + k:02x}.bin").write_bytes(b"\xff")
    with StubProc(device_config=DIMMER_CFG) as proc:
        assert setting(Device(proc)) == 0


def test_not_on_the_virtual_mcus_channels_of_the_every_feature_stub():
    """The TS110E's build has it (test_hk_remote.py, on a stub built as that build). This stub,
    built with every feature (the virtual MCU and the carried MCU image, which no board has
    together), leaves it off the virtual MCU's channels: the TS110E's config would count 129
    attributes of 128 here (test_zcl_tables.py)."""
    from test_zcl_tables import boards, dp_config_of
    board = boards()["MODULE_TUYA_TS110E_3MPWQZUU"]
    with StubProc(device_config=board["config_str"], dp_config=dp_config_of(board)) as proc:
        assert proc.exec("zcl_read 1 0x0008 0x0011").ok                  # OnLevel is there
        assert not proc.exec(f"zcl_read 1 0x0008 0x{REMOTE_HOLD:04X}").ok


# --- the build ---------------------------------------------------------------------------------

BUILDS = {   # board.mk's variables of each kind of build (test_mgmt_rtg_rsp.py's)
    "plain": {"DEVICE_TYPE": "router"},
    "ts110e": {"DEVICE_TYPE": "router", "DIMMER_ONLY": "1", "HK_DIMMER": "1"},
    "zdms16_2": {"DEVICE_TYPE": "router", "DIMMER_ONLY": "1", "SECONDARY_MCU_IMAGE": "1",
                 "FLASH_MAP": "1M"},
    "zdms16_2_transition": {"DEVICE_TYPE": "router", "DIMMER_ONLY": "1", "SECONDARY_MCU_IMAGE": "1",
                            "FLASH_MAP": "1M", "TRANSITION": "1"},
    # no board, the 512 KB map's room: as the transition
    "image_512k": {"DEVICE_TYPE": "router", "DIMMER_ONLY": "1", "SECONDARY_MCU_IMAGE": "1"},
}


@pytest.mark.parametrize("board", BUILDS)
@pytest.mark.parametrize("mcu_dump", ["0", "1"])
def test_the_flag_in_the_zdms16_2_normal_build_and_the_ts110e_only(board, mcu_dump):
    from test_tclk_check import make_vars
    v = make_vars(**BUILDS[board], MCU_DUMP=mcu_dump)
    assert v["DEVICE_DEFS"].count("-DDIMMER_REMOTE_HOLD") == (board in ("zdms16_2", "ts110e"))


FLAG_NAMES = re.compile(r"\b(remote_hold_\w+|remote_local\w*|remote_tap\w*|"
                        r"NV_ITEM_DIMMER_REMOTE_LOCAL|ZCL_ATTR_LEVEL_REMOTE_LOCAL|"
                        r"dimmer_remote_(?:hold|tap)\w*|DIMMER_REMOTE_BITS|"
                        r"DIMMER_REMOTE_TAP_\w+|DIMMER_REMOTE_HOLD_(?!ATTRS\b)\w+)\b")


def outside_the_flag(text: str) -> list[tuple[int, str]]:
    """The lines of C `text` that use the flag's names outside `#ifdef DIMMER_REMOTE_HOLD` (its
    #if branch; an #else is outside, an #elif only when it is defined(DIMMER_REMOTE_HOLD)).
    Comments do not count, block comments over several lines too."""
    text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    stack, opener, outside = [], [], []
    for n, line in enumerate(text.splitlines(), 1):
        line = re.sub(r"//.*", "", line)
        s = re.sub(r"^#\s+", "#", line.strip())
        if s.startswith("#if"):
            stack.append(s in ("#ifdef DIMMER_REMOTE_HOLD", "#if defined(DIMMER_REMOTE_HOLD)"))
            opener.append(s)
        elif s.startswith("#elif"):
            stack[-1] = s == "#elif defined(DIMMER_REMOTE_HOLD)"
        elif s.startswith("#else"):
            stack[-1] = opener[-1] == "#ifndef DIMMER_REMOTE_HOLD"
        elif s.startswith("#endif"):
            stack.pop()
            opener.pop()
        elif FLAG_NAMES.search(line) and not any(stack):
            outside.append((n, s))
    assert stack == [], "unbalanced #if"
    return outside


def test_the_flag_scan_itself():
    """An #else branch is outside the flag, comments are not code."""
    text = ("#ifdef DIMMER_REMOTE_HOLD\n"
            "#ifdef HK_DIMMER\n x = remote_hold_open;\n#endif\n"
            " y = remote_hold_last;\n"
            "#else\n"
            " z = remote_hold_local;\n"
            "#endif\n"
            "/* remote_hold_open\n   remote_hold_last */\n"
            "#ifndef DIMMER_REMOTE_HOLD\n w = 0;\n#else\n v = remote_hold_end_at;\n#endif\n"
            "#if defined(X)\n#elif defined(DIMMER_REMOTE_HOLD)\n u = remote_hold_open;\n#endif\n"
            " t = remote_hold_local; // remote_hold_open\n")
    assert outside_the_flag(text) == [(7, "z = remote_hold_local;"),
                                      (20, "t = remote_hold_local;")]


def test_every_use_is_behind_the_flag():
    """The struct, the attribute table, the NV item and the code (the remote double tap's too): a
    build without the flag (the transition, every board that is no dimmer of these two) compiles
    as before and never writes items 74..77."""
    # (DIMMER_REMOTE_HOLD_ATTRS is 0 without the flag: the level table's count, as before)
    for path in (SRC / "zigbee" / "dimmer_cluster.c", SRC / "zigbee" / "dimmer_cluster.h"):
        assert outside_the_flag(path.read_text()) == [], path.name
    uses = [p for p in SRC.rglob("*.[ch]") if "NV_ITEM_DIMMER_REMOTE_LOCAL" in p.read_text()]
    assert sorted(p.relative_to(SRC).as_posix() for p in uses) == [
        "device_config/nvm_items.h", "zigbee/dimmer_cluster.c"]


def test_the_transitions_copy_knows_no_item_id():
    """The transition copies the old map's NV modules entry by entry, whatever their items: no
    list of app items to keep up (hal/nv_migrate.c), so the new item changes nothing there."""
    text = (TELINK_DIR / "hal" / "nv_migrate.c").read_text()
    assert "NV_ITEM_DIMMER" not in text and "nvm_items.h" not in text


# --- the converter -----------------------------------------------------------------------------

def test_the_converter_shows_it_on_the_zdms16_boards_and_the_ts110e_only():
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
    .filter((x) => x.name === "remote_hold_like_wall_switch");
console.log(JSON.stringify({
    od: shown(ver("2.2.8 own")).filter((n) => n.startsWith("remote_hold")),
    stock: shown(ver("1.0.7")).filter((n) => n.startsWith("remote_hold")),
    show: shown(ver("1.0.7"), {open_dimmer_settings: "show"}).filter((n) => n.startsWith("remote_hold")),
    ts110e: names(ts, ver("1.0.0")).filter((n) => n.startsWith("remote_hold")),
    one: definitions.filter((d) => d.extend && d.model === "ZDMS16-1")
        .map((d) => names(d, ver("2.2.8 own")).filter((n) => n.startsWith("remote_"))),
    tsOne: definitions.filter((d) => d.extend && d.model === "TS110E_1gang_2")
        .map((d) => names(d, ver("1.0.0")).filter((n) => n.startsWith("remote_"))),
    tsKlt: definitions.filter((d) => d.extend && d.model === ts.model && d !== ts)
        .map((d) => names(d, ver("1.0.0")).filter((n) => n.startsWith("remote_hold"))),
    others: definitions.filter((d) => d.extend && d.model !== def.model && d.model !== "ZDMS16-1"
                                      && d.model !== ts.model && d.model !== "TS110E_1gang_2")
        .flatMap((d) => names(d, ver("2.2.8 own"))).filter((n) => n.startsWith("remote_")),
    tsText: ts.extend.filter((x) => !x.fake).flatMap((x) => x.exposes ?? [])
        .flatMap((x) => (typeof x === "function" ? x(ver("1.0.0"), {}) : [x]))
        .filter((x) => x.name === "remote_hold_like_wall_switch").map((x) => x.description),
    expose: ex.map((x) => ({type: x.type, access: x.access, label: x.label, category: x.category,
                            on: x.value_on, off: x.value_off, description: x.description})),
}));
"""))
    assert out["od"] == out["show"] == ["remote_hold_like_wall_switch_l1",
                                        "remote_hold_like_wall_switch_l2"]
    assert out["stock"] == []                  # a stock MCU's entities stay as they were
    assert out["ts110e"] == out["od"]          # the TS110E: always (its virtual MCU's version)
    # the one-channel ZDMS16-1 boards (the same build with one dimmer): both keys, on its channel
    assert out["one"] and all(n == ["remote_hold_like_wall_switch_dimmer", "remote_double_tap_dimmer"]
                              for n in out["one"])
    # the one-channel TS110E (experimental; the TS110E's build with one channel): the same, and
    # so on the two klt boards (experimental; the same builds with their dimming MCU's frame)
    assert out["tsOne"] == [["remote_hold_like_wall_switch_dimmer", "remote_double_tap_dimmer"]] * 2
    assert out["tsKlt"] == [out["od"]]
    assert out["others"] == []                 # no other model's build has the attribute
    assert len(out["tsText"]) == 2
    for text in out["tsText"]:
        assert "Firmware 1.2.0 and newer; an older build refuses it" in text
        assert "1 MB flash map" not in text
    assert len(out["expose"]) == 2
    x = out["expose"][0]
    assert (x["type"], x["access"], x["category"], x["on"], x["off"]) == \
        ("binary", 7, "config", True, False)
    assert x["label"] == "Remote hold like the wall switch"
    for words in ("one button for both ways", "a hold with on/off from off comes on at the minimum",
                  "at or near the minimum up, at or near the maximum down", "within 2 s",
                  "stops at the minimum and stays on", "Off (default)",
                  "separate up and down buttons", "Module builds on the 1 MB flash map"):
        assert words in x["description"], words


def test_the_converter_writes_and_reads_it():
    """Its bit (bit 0, BITMAP8): a write reads the attribute first and keeps the remote double
    tap's bit (test_dimmer_remote_tap.py: both keys)."""
    from generated_converter import run_node
    from test_dimmer_remote_tap import BITS_SET
    out = json.loads(run_node(BITS_SET + """
(async () => console.log(JSON.stringify({
    on: await rmw("remote_hold_like_wall_switch", true, 2),
    off: await rmw("remote_hold_like_wall_switch", "OFF"),
    bad: await rmw("remote_hold_like_wall_switch", "maybe"),
    report: [fzc(1, {[0xff13]: 1}), fzc(2, {[0xff13]: 0})],
})))();
"""))
    assert out["on"] == [[["read", 2, "genLevelCtrl", [0xff13]],
                          ["write", 2, "genLevelCtrl", {str(0xff13): {"value": 1, "type": 0x18}}]],
                         {"remote_hold_like_wall_switch": True}]
    assert out["off"] == [[["read", 1, "genLevelCtrl", [0xff13]],
                           ["write", 1, "genLevelCtrl", {str(0xff13): {"value": 0, "type": 0x18}}]],
                          {"remote_hold_like_wall_switch": False}]
    assert "true or false" in out["bad"]
    assert out["report"] == [
        {"remote_hold_like_wall_switch_l1": True, "remote_double_tap_l1": False},
        {"remote_hold_like_wall_switch_l2": False, "remote_double_tap_l2": False}]


def test_configure_reads_it_on_its_own_for_open_dimmer_2_2():
    """A read of its own: a build before it refuses 0xff13, not the other settings' reads."""
    from generated_converter import run_node
    from test_converter_own_mcu import CONFIGURE
    out = json.loads(run_node(CONFIGURE + """
(async () => console.log(JSON.stringify({own: await configure(["2.2.0 own"]),
                                         stock: await configure(["1.0.7"])})))();
"""))
    assert [r for r in out["own"]["dimmerReads"] if "65299" in r and "genLevelCtrl" in r] == \
        ["1:genLevelCtrl:65299", "2:genLevelCtrl:65299"]
    assert not [r for r in out["stock"]["dimmerReads"] if r.endswith(":65299")]
