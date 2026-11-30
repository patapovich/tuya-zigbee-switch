"""The TS110E's start boost level and fade (the virtual MCU's own, src/zigbee/hk_dimmer.c DPs
182..185, lightingBallastCfg 0xff13 / 0xff14 of the dimmer endpoints): the boost from dark goes to
that % of the channel's output from its min to its max (whatever the curve) instead of its max,
and after it fades down to the level in the fade time instead of jumping there. 100 % and no fade (the
defaults, also of a unit that has no such item yet) are the boost as before. Kept
in NV item 73 of their own, so item 67 stays the layout 5 item a build before them reads.
tests/test_hk_dimmer_ts110e_build.py runs these again on a stub built with the TS110E's flags."""
import os
import struct

from test_hk_dimmer import (ATTR_CURVE, ATTR_FADE_ON, CURVE_LED, LED_SOFT, LINEAR, MIN, S1,
                            SWITCH_MOMENTARY, V1, dim_curve, falling, frames, hk, hk_out, level,
                            move, nv_item, onoff, planned_restart, rising, run_t, set_setting,
                            set_switch_type, start, write_nv_item, zcl_value)
from test_hk_dimmer_od_features import ATTR_DARK_HOLD, BALLAST, FULL, ON_OFF, SWITCH_CFG, attr, put

from tests.zcl_consts import ZCL_CMD_ONOFF_OFF

ATTR_MIN_LEVEL, ATTR_MAX_LEVEL = 0x0010, 0x0011
ATTR_BOOST, ATTR_LAMP_COMP = 0xFF10, 0xFF11
ATTR_BOOST_LEVEL, ATTR_BOOST_FADE = 0xFF13, 0xFF14
BOOST_FILE = "./stub_nvm_data/item_49.bin"           # NV_ITEM_HK_BOOST = 73
HOLD_AFTER = 400


def boost(proc, device, ms: int, pct: int | None = None, fade: int | None = None,
          ep: int = 1) -> None:
    put(proc, device, ep, BALLAST, ATTR_BOOST, ms)
    if pct is not None:
        put(proc, device, ep, BALLAST, ATTR_BOOST_LEVEL, pct)
    if fade is not None:
        put(proc, device, ep, BALLAST, ATTR_BOOST_FADE, fade)


def settings(device) -> list[int]:
    return [attr(device, ep, BALLAST, a) for ep in (1, 2)
            for a in (ATTR_BOOST_LEVEL, ATTR_BOOST_FADE)]


def duty(value: int, curve: int = LED_SOFT, mn: int = 10, mx: int = 1000) -> int:
    """A value's conduction time, 0..10000 (hk_dimmer.c hk_duty)."""
    value = min(max(value, mn), mx)
    if curve == LINEAR or mx == mn:
        return value * 10
    span = mx - mn
    pos = ((value - mn) * 1000 + span // 2) // span
    return max(1, mn * 10 + ((dim_curve(curve, pos) if pos else 0) * span + 500) // 1000)


def boost_value(pct: int, mn: int = 10, mx: int = 1000, curve: int = LED_SOFT) -> int:
    """The fader's value of a boost at pct (hk_dimmer.c boost_value): the lowest whose output is
    pct of the way from the min's output to the max's."""
    if pct >= 100:
        return 1000
    lo, hi = duty(mn, curve, mn, mx), duty(mx, curve, mn, mx)
    want = lo + ((hi - lo) * pct + 50) // 100
    return next(v for v in range(mn, mx + 1) if duty(v, curve, mn, mx) >= want)


def ballast_value(lvl: int) -> int:
    """min_level / max_level as the module writes them (1..254 -> 10..1000)."""
    return max(10, (lvl * 1000 + 127) // 254)


def ch1(sent) -> list[tuple[int, int]]:
    return [(t, f[5]) for t, f in sent if f[4] == 1]


def off(proc, device, ms: int = 3000) -> None:
    device.call_zigbee_cmd(1, ON_OFF, ZCL_CMD_ONOFF_OFF)
    frames(proc, device, ms)


# ---- the defaults: the boost as before -----------------------------------------------------


def test_by_default_the_boost_is_full_then_straight_to_the_level():
    """A new unit has 100 % and no fade on both channels; with them written (and nothing saved for
    them) the boost is as before (test_hk_dimmer_od_features.py has it with the defaults): from
    dark at full, then straight at the level; a hold from dark at full, then the minimum and its
    rise; a transition from dark at full, then where the move is by then, ending at its time."""
    proc, device, _ = start()
    assert settings(device) == [100, 0, 100, 0]
    set_switch_type(proc, device, 1, SWITCH_MOMENTARY)
    boost(proc, device, 200, 100, 0)
    assert settings(device) == [100, 0, 100, 0]
    move(device, 120)
    raw = [(t, f) for t, f in run_t(proc, device, 1500) if f[4] == 1]
    sent = ch1(raw)
    assert [v for _, v in sent] == [FULL, hk_out(zcl_value(120))], sent
    assert 180 <= sent[1][0] - sent[0][0] <= 230, sent
    assert all(f[7:9] == b"\x00\x00" for _, f in raw)
    off(proc, device)
    device.press_button(S1)
    held = hk(frames(proc, device, 200 + 700 + 1500))
    device.release_button(S1)
    frames(proc, device, 500)
    assert held[0] == FULL and held[1] == MIN and rising(held[1:]), held
    off(proc, device)
    move(device, 254, tenths=20)                                      # 2 s from dark
    sent = ch1(run_t(proc, device, 3000))
    assert sent[0][1] == FULL and rising([v for _, v in sent[1:]]), sent
    assert sent[1][0] - sent[0][0] >= 190 and sent[1][1] >= hk_out(10 + 990 * 150 // 2000), sent
    top = next(t for t, v in sent[1:] if v == FULL)
    assert 1940 <= top - sent[0][0] <= 2100, (top, sent[0])
    assert not os.path.exists(BOOST_FILE)


# ---- the level ------------------------------------------------------------------------------


def test_the_boost_level_is_that_far_up_the_output_from_min_to_max_whatever_the_curve():
    """30 % of min_level 40 .. max_level 200 (the outputs 40 .. 201): about 88, 30 % of the way
    from the min's output to the max's, with any curve (not 30 % of the values sent through the
    curve: 63 with led_soft); then straight at the level (no fade set). 50 %: about 120."""
    for curve in (LED_SOFT, LINEAR, CURVE_LED):
        proc, device, _ = start()
        set_setting(proc, device, ATTR_CURVE, curve)
        put(proc, device, 1, BALLAST, ATTR_MIN_LEVEL, 40)
        put(proc, device, 1, BALLAST, ATTR_MAX_LEVEL, 200)
        mn, mx = ballast_value(40), ballast_value(200)
        lo, hi = hk_out(mn, curve, mn, mx), hk_out(mx, curve, mn, mx)
        assert (lo, hi) == (40, 201)
        for pct, about in ((30, 88), (50, 120)):
            boost(proc, device, 100, pct)
            assert attr(device, 1, BALLAST, ATTR_BOOST_LEVEL) == pct
            move(device, 20)
            sent = ch1(run_t(proc, device, 1000))
            at = hk_out(boost_value(pct, mn, mx, curve), curve, mn, mx)
            assert sent[0][1] == at and abs(at - about) <= 1, (curve, pct, sent, at)
            assert abs(at - (lo + (hi - lo) * pct / 100)) <= 1.5, (curve, pct, at)
            assert [v for _, v in sent[1:]] == [hk_out(zcl_value(20, mn, mx), curve, mn, mx)], sent
            assert 80 <= sent[1][0] - sent[0][0] <= 130, sent
            off(proc, device)
        proc.stop()


def test_a_level_above_the_boost_level_has_no_boost_frame():
    """The level is kick enough: from dark straight at it, at ramp 0 (no fade from the minimum,
    as after any boost)."""
    proc, device, _ = start()
    boost(proc, device, 300, 20, 400)
    move(device, 200)
    sent = [f for _, f in run_t(proc, device, 1500) if f[4] == 1]
    assert hk(sent) == [hk_out(zcl_value(200))], hk(sent)
    assert all(f[7:9] == b"\x00\x00" for f in sent)


def test_each_channel_has_its_own_boost_level_and_fade():
    """L2's level (DP 183) leaves L1's boost at full."""
    proc, device, _ = start()
    boost(proc, device, 100, 30, ep=2)
    boost(proc, device, 100, ep=1)
    assert settings(device) == [100, 0, 30, 0]
    move(device, 40, ep=1)
    move(device, 40, ep=2)
    sent = frames(proc, device, 1500)
    assert hk(sent, 1) == [FULL, hk_out(zcl_value(40))], sent
    assert hk(sent, 2) == [hk_out(boost_value(30)), hk_out(zcl_value(40))], sent


# ---- the fade -------------------------------------------------------------------------------


def test_the_boost_fades_down_to_the_level_in_its_fade_time():
    """At the boost level for the boost, then frame by frame down to the level, which it reaches
    at the end of the fade; all at ramp 0."""
    proc, device, _ = start()
    boost(proc, device, 100, 60, 300)
    assert [attr(device, 1, BALLAST, a) for a in (ATTR_BOOST_LEVEL, ATTR_BOOST_FADE)] == [60, 300]
    move(device, 60)
    raw = [(t, f) for t, f in run_t(proc, device, 1500) if f[4] == 1]
    sent = ch1(raw)
    levels = [v for _, v in sent]
    assert levels[0] == hk_out(boost_value(60)) and levels[-1] == hk_out(zcl_value(60)), levels
    assert falling(levels) and len(levels) > 8, levels
    assert 90 <= sent[1][0] - sent[0][0] <= 140, sent                 # the boost, then the fade
    assert 370 <= sent[-1][0] - sent[0][0] <= 430, sent               # boost + fade
    assert all(f[7:9] == b"\x00\x00" for _, f in raw)


def test_the_fade_is_in_steps_of_50_ms_and_both_settings_refuse_what_is_out_of_range():
    """level 1..100, fade 0..1 s in steps of 50 ms (the virtual MCU's answer tells what it took)."""
    proc, device, _ = start()
    for value, kept in ((0, 100), (101, 100), (1, 1), (100, 100)):
        put(proc, device, 1, BALLAST, ATTR_BOOST_LEVEL, value)
        assert attr(device, 1, BALLAST, ATTR_BOOST_LEVEL) == kept, value
    for value, kept in ((130, 100), (1000, 1000), (1050, 1000), (0, 0)):
        put(proc, device, 2, BALLAST, ATTR_BOOST_FADE, value)
        assert attr(device, 2, BALLAST, ATTR_BOOST_FADE) == kept, value


def test_a_new_level_during_the_boost_or_its_fade_is_where_it_ends_with_no_jump():
    """The module's next level while the boost runs (a slider, an automation): at the boost level
    still, then its fade to the new level; in the fade on from where the light is to it, in the
    time the fade has left. The first level never shows."""
    proc, device, _ = start()
    boost(proc, device, 200, 80, 300)
    move(device, 60)
    first = ch1(run_t(proc, device, 50))                              # at the boost level
    move(device, 100)
    after = ch1(run_t(proc, device, 1500))
    levels = [v for _, v in first + after]
    assert levels[0] == hk_out(boost_value(80)) and levels[-1] == hk_out(zcl_value(100)), levels
    assert falling(levels) and hk_out(zcl_value(60)) not in levels, levels
    assert 400 <= after[-1][0] + 50 <= 560, after                     # boost + fade from the on
    proc.stop()
    proc, device, _ = start()
    boost(proc, device, 100, 80, 600)
    move(device, 60)
    first = ch1(run_t(proc, device, 300))                             # into the fade
    move(device, 100)
    after = ch1(run_t(proc, device, 1500))
    levels = [v for _, v in first + after]
    assert levels[0] == hk_out(boost_value(80)) and levels[-1] == hk_out(zcl_value(100)), levels
    assert levels == sorted(levels, reverse=True), levels             # down all the way, no jump
    assert hk_out(zcl_value(60)) not in levels
    assert 350 <= after[-1][0] <= 450, after                          # the fade's last 0.4 s


def test_an_off_during_the_boost_or_its_fade_goes_out_from_the_minimum():
    """As an off during a boost at full: its 80 ms at the minimum, then dark, at ramp 0."""
    for wait in (40, 250):                                            # at its level, in its fade
        proc, device, _ = start()
        boost(proc, device, 200, 60, 400)
        move(device, 60)
        on = hk(frames(proc, device, wait))
        device.call_zigbee_cmd(1, ON_OFF, ZCL_CMD_ONOFF_OFF)
        after = run_t(proc, device, 1500)
        assert on[0] == hk_out(boost_value(60)) and (wait < 200) == (len(on) == 1), on
        assert hk([f for _, f in after]) == [MIN, 0], (wait, after)
        assert 70 <= after[1][0] <= 110, after                        # dark 80 ms after the off
        assert after[0][0] <= 40, after                               # the next frame: the min
        assert all(f[7:9] == b"\x00\x00" for _, f in after)
        proc.stop()


def test_the_boost_and_its_fade_take_the_place_of_the_fade_on():
    """From dark with a boost the light goes the boost's way whatever fade_on_time is (0: not at
    once with the MCU's own ramp; 3 s: no fade from the minimum after it): at the level when the
    boost's fade ends."""
    for fade_on in (0, 3000):
        proc, device, _ = start()
        set_setting(proc, device, ATTR_FADE_ON, fade_on)
        boost(proc, device, 100, 60, 200)
        move(device, 120)
        raw = [(t, f) for t, f in run_t(proc, device, 4000) if f[4] == 1]
        sent = ch1(raw)
        levels = [v for _, v in sent]
        assert levels[0] == hk_out(boost_value(60)) and levels[-1] == hk_out(zcl_value(120)), levels
        assert falling(levels), (fade_on, levels)
        assert sent[-1][0] - sent[0][0] <= 330, (fade_on, sent)
        assert all(f[7:9] == b"\x00\x00" for _, f in raw), fade_on
        proc.stop()


def test_a_transition_time_keeps_its_end_through_the_boost_and_its_fade():
    """A timed on from dark: the boost at its level, its fade meets the move (never down to the
    minimum), the move ends at its time."""
    proc, device, _ = start()
    boost(proc, device, 200, 50, 300)
    move(device, 254, tenths=20)                                      # 2 s from dark
    sent = ch1(run_t(proc, device, 3000))
    levels = [v for _, v in sent]
    low = levels.index(min(levels))
    assert levels[0] == hk_out(boost_value(50)), levels
    assert falling(levels[:low + 1]) and rising(levels[low:]), levels
    assert min(levels) > hk_out(10 + 990 * 200 // 2000), levels         # the move at 0.2 s
    top = next(t for t, v in sent if v == FULL)
    assert 1940 <= top - sent[0][0] <= 2100, (top, sent[0])


# ---- with a hold from dark, the lamp compensation ------------------------------------------


def test_a_hold_from_dark_boosts_at_its_level_fades_to_the_minimum_then_rises():
    """From the press: the boost at its level (never full), its fade down to the minimum, the
    minimum's 0.7 s wait, then the rise."""
    proc, device, _ = start()
    set_switch_type(proc, device, 1, SWITCH_MOMENTARY)
    boost(proc, device, 200, 50, 200)
    device.press_button(S1)
    held = hk(frames(proc, device, 200 + 200 + 700 + 1500))
    device.release_button(S1)
    frames(proc, device, 500)
    assert held[0] == hk_out(boost_value(50)), held
    bottom = held.index(MIN)
    assert falling(held[:bottom + 1]) and rising(held[bottom:]), held
    assert FULL not in held[:bottom], held


def test_a_hold_from_dark_let_go_in_the_fade_fades_on_to_the_minimum_and_keeps_it():
    """Let go past the hold time while the boost still fades: the fade goes on from where the light
    is to the minimum (no jump there), which is the level it keeps."""
    proc, device, _ = start()
    set_switch_type(proc, device, 1, SWITCH_MOMENTARY)
    boost(proc, device, 300, 60, 600)                                 # its fade: 0.3 .. 0.9 s
    device.press_button(S1)
    held = hk(frames(proc, device, HOLD_AFTER + 150))                 # a hold, in the fade
    device.release_button(S1)
    out = hk(frames(proc, device, 1500))
    assert held[0] == hk_out(boost_value(60)) and MIN not in held, held
    assert out[-1] == MIN and falling([held[-1]] + out), (held, out)
    assert onoff(device) == 1 and level(device) == 1


def test_a_hold_from_dark_reports_its_minimum_through_the_boost_and_its_fade():
    """The hold's level reports from its hold time (every 0.5 s from 0.9 s after the press) while
    the boost (0.3 s) still fades (1 s): the minimum it goes to (as its release would take), not
    the boost's level on the way down (Home Assistant, a bound light's extra move down); the rise
    after it is reported."""
    proc, device, _ = start()
    set_switch_type(proc, device, 1, SWITCH_MOMENTARY)
    boost(proc, device, 300, 80, 1000)
    before = level(device)
    device.press_button(S1)
    seen = []
    for _ in range(19):                                               # to 1.9 s: boost, fade, wait
        frames(proc, device, 100)
        seen.append(level(device))
    sent = hk(frames(proc, device, 1500))
    device.release_button(S1)
    frames(proc, device, 500)
    assert 1 in seen and set(seen) <= {before, 1}, seen
    assert seen.index(1) <= 10 and before not in seen[seen.index(1):], seen
    assert rising(sent) and level(device) > 1, (sent, level(device))


def test_a_lit_hold_during_the_boosts_fade_starts_where_the_boost_goes():
    """A hold that begins while the boost still fades (long_press_from_off off: at the hold time
    from the level the light comes on to; a press right after an on from dark) goes from where the
    boost goes and picks its way there, as one after a boost with no fade: the same level in the
    end, not one from the boost's level on the way down."""
    def press_from_dark(fade: int) -> tuple[int, int]:
        proc, device, _ = start()
        set_switch_type(proc, device, 1, SWITCH_MOMENTARY)
        put(proc, device, 1, SWITCH_CFG, ATTR_DARK_HOLD, 0)
        move(device, 60, tenths=0)
        frames(proc, device, 3000)
        off(proc, device)
        boost(proc, device, 100, 80, fade)
        device.press_button(S1)
        held = hk(frames(proc, device, HOLD_AFTER + 400))
        device.release_button(S1)
        frames(proc, device, 500)
        out = (held[-1], level(device))
        proc.stop()
        return out

    def hold_after_an_on(fade: int) -> tuple[int, int]:
        proc, device, _ = start()
        set_switch_type(proc, device, 1, SWITCH_MOMENTARY)
        boost(proc, device, 100, 80, fade)
        move(device, 60)
        frames(proc, device, 50)
        device.press_button(S1)
        held = hk(frames(proc, device, HOLD_AFTER + 400))
        device.release_button(S1)
        frames(proc, device, 500)
        out = (held[-1], level(device))
        proc.stop()
        return out

    for case in (press_from_dark, hold_after_an_on):
        plain, faded = case(0), case(600)
        assert faded == plain, (case.__name__, plain, faded)
        assert plain[0] < hk_out(boost_value(80)) and plain[1] > 60, (case.__name__, plain)


def test_the_lamp_compensation_after_a_boost_follows_the_boosts_level():
    """Its peak follows the duty the boost drove: right after a full boost of 750 ms the low level
    goes out lowered (its peak far above the level's); right after one at 30 % as it is (that
    peak stays below the level's duty)."""
    out = {}
    for pct in (100, 30):
        proc, device, _ = start()
        put(proc, device, 1, BALLAST, ATTR_MIN_LEVEL, 60)
        put(proc, device, 1, BALLAST, ATTR_LAMP_COMP, 20)
        boost(proc, device, 750, pct)
        move(device, 2)
        out[pct] = hk(frames(proc, device, 1000))
        proc.stop()
    mn = ballast_value(60)
    at = hk_out(zcl_value(2, mn), mn=mn)
    assert out[100][0] == FULL and out[100][1] < at, out
    assert out[30][0] == hk_out(boost_value(30, mn), mn=mn) and out[30][1] == at, out


# ---- NV -------------------------------------------------------------------------------------


def boost_item() -> bytes:
    with open(BOOST_FILE, "rb") as f:
        return f.read()


def test_the_boost_level_and_fade_are_an_nv_item_of_their_own():
    """Item 73 (version 1, the levels, the fades / 50 ms); item 67 stays as it was, the layout 5
    item a build before them reads; a restart keeps them."""
    proc, device, _ = start()
    put(proc, device, 1, BALLAST, ATTR_BOOST, 150)
    frames(proc, device, 6000)
    state = nv_item()
    assert len(state) == 54 and state[0] == 5 and not os.path.exists(BOOST_FILE)
    put(proc, device, 1, BALLAST, ATTR_BOOST_LEVEL, 30)
    put(proc, device, 2, BALLAST, ATTR_BOOST_FADE, 250)
    frames(proc, device, 6000)
    assert boost_item() == bytes([1, 30, 100, 0, 5, 0, 0, 0])
    assert nv_item() == state
    planned_restart(proc, device)
    proc, device, _ = start()
    assert settings(device) == [30, 0, 100, 250]
    assert attr(device, 1, BALLAST, ATTR_BOOST) == 150


def test_a_unit_without_the_item_boosts_as_before_and_writes_none():
    """A unit updated from a build before them (its layout 5 item, no item 73): 100 % and no fade,
    and no item 73 written for its other settings."""
    base = bytes([5, 0]) + V1[2:] + struct.pack("<HHHHHHHHBB", 1500, 1500, 1000, 1000, 1500, 1500,
                                                 4000, 4000, 2, 2)
    # power-on L2, modes, power-cut levels, boosts / 50 (L1 200 ms), fast press, the slow zones,
    # the lamp compensations, the switch options, the ways learnt, spare
    write_nv_item(base + bytes([0, 0, 0, 0, 0, 4, 0, 0, 0, 15, 15, 25, 25, 0, 0, 0, 0, 0]))
    proc, device, _ = start()
    assert settings(device) == [100, 0, 100, 0]
    assert attr(device, 1, BALLAST, ATTR_BOOST) == 200
    put(proc, device, 2, BALLAST, ATTR_BOOST, 100)
    frames(proc, device, 6000)
    assert nv_item()[42] == 2 and not os.path.exists(BOOST_FILE)
    move(device, 120)
    assert hk(frames(proc, device, 1500))[0] == FULL


def test_a_boost_item_of_another_version_or_out_of_range_is_taken_as_none():
    """A later version's item, one too short or with values out of range: as none (100 %, no
    fade), each value on its own."""
    for item in (bytes([2, 30, 30, 4, 4, 0, 0, 0]),                    # a later version
                 bytes([1, 0, 120, 21, 200, 0, 0, 0]),                 # out of range
                 bytes([1, 30, 40])):                                  # too short
        os.makedirs("./stub_nvm_data", exist_ok=True)
        with open(BOOST_FILE, "wb") as f:
            f.write(item)
        proc, device, _ = start()
        assert settings(device) == [100, 0, 100, 0], item.hex()
        proc.stop()
    with open(BOOST_FILE, "wb") as f:
        f.write(bytes([1, 0, 55, 20, 3, 0, 0, 0]))                    # each one on its own
    proc, device, _ = start()
    assert settings(device) == [100, 1000, 55, 150]
