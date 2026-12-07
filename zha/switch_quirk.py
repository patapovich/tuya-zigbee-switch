import re
import time
from decimal import ROUND_HALF_UP, Decimal
from enum import IntEnum
from typing import Final

from zhaquirks import CustomCluster
try:
    # zha-quirks 2 (Home Assistant 2026.11 has it): the quirk builder is zha-quirks' own,
    # and zigpy.quirks.v2 only passes the old names on, with a deprecation warning.
    from zhaquirks.builder import QuirkBuilder
    from zhaquirks.builder.metadata import ReportingConfig
    from zha.application import EntityType
    from zha.application.platforms.sensor.device_class import SensorDeviceClass
except ImportError:
    from zigpy.quirks.v2 import QuirkBuilder, ReportingConfig, SensorDeviceClass, EntityType
from zhaquirks.const import (
    ALT_SHORT_PRESS, BUTTON_1, BUTTON_2, COMMAND, DOUBLE_PRESS, ENDPOINT_ID, LONG_PRESS,
    LONG_RELEASE, SHORT_PRESS, TRIPLE_PRESS, ZHA_SEND_EVENT,
)
from zigpy.zcl import ClusterType, foundation
from zigpy.zcl.clusters.general import OnOffConfiguration, SwitchType, MultistateInput, OnOff, Basic, LevelControl
from zigpy.zcl.clusters.closures import WindowCovering
from zigpy.zcl.clusters.lighting import Ballast
from zigpy.zcl.foundation import ZCLAttributeDef
import zigpy.types as t

class RelayMode(t.enum8):
    Detached = 0x00
    PressStart = 0x01
    LongPress = 0x02
    ShortPress = 0x03

class BindedMode(t.enum8):
    PressStart = 0x01
    LongPress = 0x02
    ShortPress = 0x03

class SwitchActions(t.enum8):
    OnOff = 0x00
    OffOn = 0x01
    ToggleSimple = 0x02
    ToggleSmartSync = 0x03
    ToggleSmartOpposite = 0x04


class SwitchType(t.enum8):
    Toggle = 0x00
    Momentary = 0x01
    Momentary_NC = 0x02


class DimmerSwitchType(t.enum8):
    """OnOffConfiguration switch_type of a dimmer endpoint (not SwitchType:
    1 is a latching state switch here, 2 a push button)."""
    Toggle = 0x00
    State = 0x01
    Momentary = 0x02


class CoverSwitchType(t.enum8):
    Toggle = 0x00
    Momentary = 0x01


class CoverSwitchMode(t.enum8):
    Immediate = 0x00
    ShortPress = 0x01
    LongPress = 0x02
    Hybrid = 0x03


class CustomOnOffConfigurationCluster(CustomCluster, OnOffConfiguration):

    class AttributeDefs(OnOffConfiguration.AttributeDefs):
        """Attribute Definitions."""

        switch_mode = ZCLAttributeDef(
            id=0xff00,
            type=SwitchType,
            access="rw",
            is_manufacturer_specific=False,
        )

        relay_mode = ZCLAttributeDef(
            id=0xff01,
            type=RelayMode,
            access="rw",
            is_manufacturer_specific=False,
        )

        relay_index = ZCLAttributeDef(
            id=0xff02,
            type=t.uint8_t,
            access="rw",
            is_manufacturer_specific=False,
        )

        long_press_duration = ZCLAttributeDef(
            id=0xff03,
            type=t.uint16_t,
            access="rw",
            is_manufacturer_specific=False,
        )

        level_move_rate = ZCLAttributeDef(
            id=0xff04,
            type=t.uint8_t,
            access="rw",
            is_manufacturer_specific=False,
        )

        binded_mode = ZCLAttributeDef(
            id=0xff05,
            type=BindedMode,
            access="rw",
            is_manufacturer_specific=False,
        )


class CustomMultistateInputCluster(CustomCluster, MultistateInput):

    class AttributeDefs(foundation.BaseAttributeDefs):
        present_value: Final = ZCLAttributeDef(
            id=0x0055, type=t.uint16_t, access="r*w", mandatory=True
        )
        cluster_revision: Final = foundation.ZCL_CLUSTER_REVISION_ATTR
        reporting_status: Final = foundation.ZCL_REPORTING_STATUS_ATTR


class CustomBasicCluster(CustomCluster, Basic):

    class AttributeDefs(foundation.BaseAttributeDefs):

        networkIndicator = ZCLAttributeDef(
            id=0xff01,
            type=t.Bool,
            access="rw",  
            is_manufacturer_specific=False,
        )

        multi_press_reset_count = ZCLAttributeDef(
            id=0xff02,
            type=t.uint8_t,
            access="rw",
            is_manufacturer_specific=False,
        )


class RelayIndicatorMode(t.enum8):
    Same = 0x00
    Opposite = 0x01
    Manual = 0x02


class OnOffWithIndicatorCluster(CustomCluster, OnOff):

    class AttributeDefs(OnOff.AttributeDefs):
        led_mode: Final = ZCLAttributeDef(
            id=0xff01,
            type=RelayIndicatorMode,
            access="rw",
            is_manufacturer_specific=False,
        )
        led_state: Final = ZCLAttributeDef(
            id=0xff02,
            type=t.Bool,
            access="rw",
            is_manufacturer_specific=False,
        )


class CoverMoving(t.enum8):
    Stopped = 0x00
    Opening = 0x01
    Closing = 0x02


class CustomCoverSwitchCluster(CustomCluster):
    cluster_id = 0xFC01
    
    class AttributeDefs(foundation.BaseAttributeDefs):
        switch_type = ZCLAttributeDef(
            id=0x0000,
            type=CoverSwitchType,
            access="rw",
            is_manufacturer_specific=True,
        )
        
        cover_index = ZCLAttributeDef(
            id=0x0001,
            type=t.uint8_t,
            access="rw",
            is_manufacturer_specific=True,
        )
        
        reversal = ZCLAttributeDef(
            id=0x0002,
            type=t.Bool,
            access="rw",
            is_manufacturer_specific=True,
        )
        
        local_mode = ZCLAttributeDef(
            id=0x0003,
            type=CoverSwitchMode,
            access="rw",
            is_manufacturer_specific=True,
        )
        
        binded_mode = ZCLAttributeDef(
            id=0x0004,
            type=CoverSwitchMode,
            access="rw",
            is_manufacturer_specific=True,
        )
        
        long_press_duration = ZCLAttributeDef(
            id=0x0005,
            type=t.uint16_t,
            access="rw",
            is_manufacturer_specific=True,
        )
        
        cluster_revision: Final = foundation.ZCL_CLUSTER_REVISION_ATTR
        reporting_status: Final = foundation.ZCL_REPORTING_STATUS_ATTR


class CustomWindowCoveringCluster(CustomCluster, WindowCovering):

    class AttributeDefs(WindowCovering.AttributeDefs):
        moving = ZCLAttributeDef(
            id=0xff00,
            type=CoverMoving,
            access="r",
            is_manufacturer_specific=False,
        )

        motor_reversal = ZCLAttributeDef(
            id=0xff01,
            type=t.Bool,
            access="rw",
            is_manufacturer_specific=False,
        )


class DimmerSwitchMode(t.enum8):
    Normal = 0x00
    Detached = 0x01
    Off = 0x02


class DimmerBindMode(t.enum8):
    Auto = 0x00
    Off = 0x01
    Mirror = 0x02
    Remote = 0x03


class DimmerPressAction(t.enum8):
    No_action = 0x00
    Full = 0x01
    Off = 0x02
    Scene_1 = 0x03
    Scene_2 = 0x04


class DimmerFollow(t.enum8):
    """The channel whose wall switch a channel goes along with: its number, 0 none."""
    Off = 0x00
    Channel_1 = 0x01
    Channel_2 = 0x02


class DimmerRemote(t.enum8):
    """Bound remotes like the wall switch: bit 0 the hold, bit 1 the double tap. A bitmap8 in
    the firmware; one list here, so a change of one cannot lose the other."""
    Off = 0x00
    Hold = 0x01
    Double_tap = 0x02
    Hold_and_double_tap = 0x03


class DimmerStartUp(t.enum8):
    """What a channel does when the power comes back. No toggle: a dimmer keeps Previous for
    it, so ZHA's own list (which has it) is replaced by this one."""
    Off = 0x00
    On = 0x01
    Previous = 0xFF


class DimmingCurve(t.enum8):
    Linear = 0
    Led = 1
    Led_soft = 2
    Incandescent = 3
    Led_deep = 4
    Led_deeper = 5
    Custom = 6


def dimmer_attr(attr_id, attr_type, zcl_type=None):
    """A read-write attribute of the firmware's own. zcl_type: its type in the firmware when
    that is not attr_type's own (a zigpy without that argument sends attr_type's, and the
    firmware refuses the write)."""
    if zcl_type is not None:
        try:
            return ZCLAttributeDef(id=attr_id, type=attr_type, zcl_type=zcl_type, access="rw",
                                   is_manufacturer_specific=False)
        except TypeError:
            pass
    return ZCLAttributeDef(id=attr_id, type=attr_type, access="rw", is_manufacturer_specific=False)


BITMAP8 = getattr(getattr(foundation, "DataTypeId", None), "map8", None)


class CustomOnOffSwitchCfgCluster(CustomCluster, OnOffConfiguration):

    class AttributeDefs(OnOffConfiguration.AttributeDefs):
        # Standard ZCL defines switch_type as read-only; our firmware makes it
        # writable so the physical dimmer type can be configured.
        switch_type: Final = ZCLAttributeDef(
            id=0x0000, type=DimmerSwitchType, access="rw", is_manufacturer_specific=False
        )
        # The wall switch of a dimmer channel (Open Dimmer, or the TS110E's module).
        wall_switch_mode: Final = dimmer_attr(0xff10, DimmerSwitchMode)
        fast_press: Final = dimmer_attr(0xff11, t.Bool)
        bind_mode: Final = dimmer_attr(0xff12, DimmerBindMode)
        double_press_action: Final = dimmer_attr(0xff13, DimmerPressAction)
        triple_press_action: Final = dimmer_attr(0xff14, DimmerPressAction)
        long_press_from_off: Final = dimmer_attr(0xff15, t.Bool)
        double_tap_full: Final = dimmer_attr(0xff16, t.Bool)
        follow: Final = dimmer_attr(0xff17, DimmerFollow)
        follow_on_level: Final = dimmer_attr(0xff18, t.uint8_t)
        follow_off_level: Final = dimmer_attr(0xff19, t.uint8_t)


class DimmerOnOffCluster(CustomCluster, OnOff):

    class AttributeDefs(OnOff.AttributeDefs):
        countdown: Final = dimmer_attr(0xff10, t.uint32_t)


class DimmerLevelControlCluster(CustomCluster, LevelControl):

    class AttributeDefs(LevelControl.AttributeDefs):
        on_level_local: Final = dimmer_attr(0xff11, t.uint8_t)
        brightness_fade_time: Final = dimmer_attr(0xff12, t.uint16_t)
        remote_like_wall_switch: Final = dimmer_attr(0xff13, DimmerRemote, BITMAP8)

    def _update_attribute(self, attrid, value):
        # The fade time unset (0xFFFF) is the module's own rate, the whole range in 2 s:
        # shown as that.
        if getattr(attrid, "id", attrid) == 0xff12 and value == 0xFFFF:
            value = 20
        super()._update_attribute(attrid, value)


class DimmerBallastCluster(CustomCluster, Ballast):

    class AttributeDefs(Ballast.AttributeDefs):
        start_boost: Final = dimmer_attr(0xff10, t.uint16_t)
        lamp_compensation: Final = dimmer_attr(0xff11, t.uint8_t)
        start_boost_level: Final = dimmer_attr(0xff13, t.uint8_t)
        start_boost_fade: Final = dimmer_attr(0xff14, t.uint16_t)


# The wall switch's gestures of a dimmer channel, from 1, and what ZHA calls each as a device
# trigger (press: the fast press, at once and with no single / double / triple after it).
DIMMER_GESTURES = ("single", "double", "triple", "hold", "release", "press")
DIMMER_GESTURE_TRIGGERS = (SHORT_PRESS, DOUBLE_PRESS, TRIPLE_PRESS, LONG_PRESS, LONG_RELEASE, ALT_SHORT_PRESS)


def dimmer_gesture(value):
    """The gesture in a present_value (a 4-bit counter << 4 | the gesture), "none" before any."""
    gesture = int(value) & 0x0F
    return DIMMER_GESTURES[gesture - 1] if 1 <= gesture <= len(DIMMER_GESTURES) else "none"


class DimmerMultistateInputCluster(CustomMultistateInputCluster):
    """The wall switch's gestures of a dimmer channel (momentary switch type, or any type in
    the detached wall switch mode). present_value is a 4-bit counter << 4 | the gesture, so the
    same gesture twice is two reports. Each new one is a ZHA event with the gesture as its
    command: single, double, triple, hold, release or press."""

    _last_gesture = None        # (present_value, when)

    def handle_cluster_general_request(self, hdr, args, *rest, **kwargs):
        super().handle_cluster_general_request(hdr, args, *rest, **kwargs)
        if hdr.command_id != foundation.GeneralCommand.Report_Attributes:
            return                                      # (a read is no gesture)
        for report in args.attribute_reports:
            if report.attrid == 0x0055:
                self.gesture_reported(int(report.value.value))

    def gesture_reported(self, value):
        name, now = dimmer_gesture(value), time.monotonic()
        if name == "none":
            return
        # The module sends a gesture again when no APS ACK came (up to ~7 s later). The same
        # value again, or one whose counter is 1..7 behind the last one taken, within 10 s of
        # it, is no new gesture (as in the Zigbee2MQTT converter).
        last = self._last_gesture
        if last is not None and now - last[1] < 10:
            behind = ((last[0] >> 4) - (value >> 4)) & 0x0F
            if value == last[0] or 1 <= behind <= 7:
                return
        self._last_gesture = (value, now)
        self.listener_event(ZHA_SEND_EVENT, name, {"value": value})


# --- The dimming MCU of an AVATTO ZDMS16: its readings and the two-wire link ----------------
# As the Zigbee2MQTT converter's mcu_version, mcu_firmware, mcu_build, the health report and
# mcu_flasher (helper_scripts/templates/switch_custom.js.jinja); tests/test_zha_mcu.py holds
# the two to the same texts.

MCU_VERSION, MCU_HEALTH, MCU_FLASHER_STATUS = 0xff12, 0xff48, 0xff50
MCU_FLASHER, MCU_FLASHER_CONFIRM, MCU_BUILD = 0xff51, 0xff52, 0xff5f
# The quirk's own: kept in ZHA's attribute cache, never read from or written to the module
# (OpenDimmerBasicCluster answers them itself).
MCU_FIRMWARE, MCU_FLASHER_CONFIRM_JOB = 0xffa0, 0xffa1
UINT8 = getattr(getattr(foundation, "DataTypeId", None), "uint8", None)


def mcu_attr(attr_id, attr_type):
    """A read-only attribute the module reports to the Basic cluster's bindings."""
    return ZCLAttributeDef(id=attr_id, type=attr_type, access="rp", is_manufacturer_specific=False)


class DimmerFlasherJob(t.enum8):
    """A job of the module's two-wire (SWD) link to the dimming MCU (Basic 0xff51, a uint8 in
    the firmware: src/zigbee/mcu_flasher.h). The ones that write run only when their name was
    chosen in DimmerFlasherConfirm within the last 60 s."""
    Survey_dp = 0x01
    Survey_full = 0x02
    Update_bootloader = 0x03
    Update_bootloader_force = 0x04
    Install = 0x05
    Abort = 0xFF


class DimmerFlasherConfirm(t.enum8):
    """The jobs that write, for their confirmation: Basic 0xff52 takes the job's name."""
    Update_bootloader = 0x03
    Update_bootloader_force = 0x04
    Install = 0x05


FLASHER_JOB_NAMES = {0x01: "survey_dp", 0x02: "survey_full", 0x03: "update_bootloader",
                     0x04: "update_bootloader_force", 0x05: "install", 0x06: "dump", 0xFF: "abort"}
FLASHER_STATES = ("idle", "running", "done", "failed", "aborted", "armed")
FLASHER_ERRORS = (
    "", "SWCLK held low (power-cycle the module, then try again)", "no answer (wires? power?)",
    "not the expected PY32F002A", "SWD transfer failed", "busy", "unknown job",
    "not confirmed: choose the job in MCU flasher confirm first (valid 60 s)",
    "read-protected, unexpected option bytes or the bootloader write-protected",
    "the MCU did not stop", "flash error (unlock, write protection or timeout)",
    "the bootloader's checksum was wrong after writing it twice: the MCU stays stopped, its outputs off",
    "Open Dimmer is there already (install takes a factory MCU: any without Open Dimmer's bootloader or app)",
    "the option bytes did not read back as written (not loaded; try again)",
    "no attach in the armed power-ups",
    "after the option reload not unprotected and erased",
    "kept: the MCU may be without firmware, so its install stays armed (it goes on at the next power-up; abort drops it once the MCU answers)",
)
STATE_MAX = 255     # Home Assistant refuses a longer state


def seconds_text(ms):
    """ms as seconds with one decimal, rounded as JavaScript's toFixed(1) does."""
    return str(Decimal(ms / 1000).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def flasher_status_text(raw):
    """Basic 0xff50 (mcu_flasher_status_t, format 2: 47 bytes) in words; None for anything else."""
    b = bytes(raw or b"")
    if len(b) < 47 or b[0] != 2:
        return None
    u16 = lambda i: int.from_bytes(b[i:i + 2], "little")
    u32 = lambda i: int.from_bytes(b[i:i + 4], "little")
    hx = lambda v: f"0x{v:08X}"
    state = FLASHER_STATES[b[1]] if b[1] < len(FLASHER_STATES) else f"state {b[1]}"
    parts = [f"{state} {FLASHER_JOB_NAMES.get(b[2], f'job {b[2]}')}"]
    if b[1] == 1:
        parts.append(f"writing page {b[46] or 32}/32" if b[3] == 11 else
                     "serving reads (abort ends the dump and restarts the MCU)" if b[2] == 6 and b[3] == 21
                     else f"step {b[3]}")
    if b[1] == 5:       # page 255: an install past its option bytes, taken up at every power-up
        left = "the install goes on at every power-up" if b[46] == 255 else f"{b[46]} power-ups left"
        parts.append(f"power-cycle the module now ({left})"
                     + (f"; last attach stopped at step {b[3]}" if b[4] and b[4] != 16 else ""))
    if b[4]:
        error = FLASHER_ERRORS[b[4]] if b[4] < len(FLASHER_ERRORS) else str(b[4])
        parts.append(f"error: {error}" + (f" (SWD {b[5]})" if b[5] else ""))
    if u32(8):
        parts.append(f"DPIDR {hx(u32(8))}")
    if u32(16):
        parts.append(f"CPUID {hx(u32(16))}, IDCODE {hx(u32(20))}, AP {hx(u32(12))}")
    if u32(24):
        rdp = 0 if b[24] == 0xAA else 2 if b[24] == 0xCC else 1
        parts.append(f"OPTR {hx(u32(24))} (RDP {rdp}), WRPR {hx(u16(28))}, option bytes CRC {hx(u32(32))}")
    if u32(36):
        parts.append(f"ROM CRC {hx(u32(36))}")
    if u32(40):
        parts.append(f"{'flash (32 KB) CRC' if b[2] == 6 else 'sector 0 CRC'} {hx(u32(40))}")
    if b[6]:
        parts.append(f"bootloader v{b[6]}")
    if b[7]:
        parts.append(f"app {b[7] >> 6}.{(b[7] >> 4) & 3}.{b[7] & 15} build {u16(30)}")
    elif b[2] in (5, 6) and u16(30):
        parts.append(f"attached {u16(30)} ms after the module's start")
    if b[1] >= 2:
        parts.append(f"{seconds_text(u16(44))} s")
    return "; ".join(parts)


def flasher_status(raw):
    """flasher_status_text, cut to what Home Assistant takes as a state."""
    text = flasher_status_text(raw)
    return text if text is None or len(text) <= STATE_MAX else text[:STATE_MAX - 1] + "\u2026"


def shown_mcu_version(value):
    """Basic 0xff12 as mcu_version shows it: "x.y.z" ("x.y.z own" is the module's mark of Open
    Dimmer); None for the "" or "0.0.0" it answers before the dimming MCU has told it."""
    text = str(value)
    if not re.fullmatch(r"\d+\.\d+\.\d+( own)?", text) or text.startswith("0.0.0"):
        return None
    return text[:-4] if text.endswith(" own") else text


MCU_INSTALL_NOTES = {1: "installing Open Dimmer",
                     3: "Open Dimmer install failed (the MCU flasher status tells why)",
                     5: "power-cycle the module to install Open Dimmer"}


def mcu_install_note(status):
    """An Open Dimmer install that runs, failed or waits for a power cycle, from Basic 0xff50."""
    b = bytes(status or b"")
    if len(b) < 47 or b[0] != 2 or b[2] != 5:
        return None
    return MCU_INSTALL_NOTES.get(b[1])


def mcu_firmware(version, status, kept):
    """Which firmware the dimming MCU runs, as mcu_firmware of the converter: Open Dimmer when
    the module has identified it, else the factory one; while not Open Dimmer also an install
    that runs, failed or waits for a power cycle. Open Dimmer is sticky: a bare 2.x or later
    (a lost identity answer) does not undo it. kept: what was shown before. None: no change."""
    note = mcu_install_note(status)
    shown = shown_mcu_version(version)
    if shown is not None:
        own = str(version).endswith(" own") or (int(shown.split(".")[0]) >= 2 and kept == "Open Dimmer")
    elif kept == "Open Dimmer":
        return kept
    elif kept is None or not kept.startswith("Tuya (stock)"):
        return note                 # nothing known of the MCU yet: the install's note, if any
    else:
        own = False
    if own:
        return "Open Dimmer"
    return f"Tuya (stock): {note}" if note else "Tuya (stock)"


MCU_RESET_CAUSES = ((7, "low_power"), (6, "window_watchdog"), (5, "watchdog"), (4, "software"),
                    (3, "power"), (2, "pin"), (1, "option_bytes"))


def mcu_health(raw):
    """Basic 0xff48, Open Dimmer's health report (from 2.2.0); None before its first report."""
    b = bytes(raw or b"")
    if len(b) < 17 or b[0] != 1:
        return None
    temperature = int.from_bytes(b[15:17], "little", signed=True)
    return {
        "uptime": int.from_bytes(b[1:5], "little"),
        "zero_cross_losses": int.from_bytes(b[5:9], "little"),
        "uart_rx_losses": int.from_bytes(b[9:13], "little"),
        "reset_cause": ",".join(name for bit, name in MCU_RESET_CAUSES if b[13] & (1 << bit)) or "none",
        "settings_ring_moved": bool(b[14] & 0x02),
        "temperature": None if temperature == -32768 else temperature,
    }


def mcu_health_reading(key):
    def reading(raw):
        health = mcu_health(raw)
        return None if health is None else health[key]
    return reading


def mcu_build(value):
    """Basic 0xff5f: the build Open Dimmer told in its identity answer; 0 is none."""
    return int(value) or None


def attribute_id(attribute):
    return attribute.id if isinstance(attribute, ZCLAttributeDef) else attribute


class OpenDimmerBasicCluster(CustomBasicCluster):
    """Basic of a module with Open Dimmer's dimming MCU behind it: its readings and the
    two-wire link's controls. mcu_firmware and mcu_flasher_confirm_job are the quirk's own
    (MCU_FIRMWARE, MCU_FLASHER_CONFIRM_JOB): they live in ZHA's cache only. mcu_flasher is
    written, never read: the module takes the job and sets the attribute back to 0 at once,
    so a read would only show "no job" in the list."""

    class AttributeDefs(CustomBasicCluster.AttributeDefs):
        mcu_version = mcu_attr(MCU_VERSION, t.CharacterString)
        mcu_health = mcu_attr(MCU_HEALTH, t.LVBytes)
        mcu_flasher_status = mcu_attr(MCU_FLASHER_STATUS, t.LVBytes)
        mcu_flasher = dimmer_attr(MCU_FLASHER, DimmerFlasherJob, UINT8)
        mcu_flasher_confirm = dimmer_attr(MCU_FLASHER_CONFIRM, t.CharacterString)
        mcu_build = mcu_attr(MCU_BUILD, t.uint16_t)
        mcu_firmware = mcu_attr(MCU_FIRMWARE, t.CharacterString)
        mcu_flasher_confirm_job = dimmer_attr(MCU_FLASHER_CONFIRM_JOB, DimmerFlasherConfirm)

    QUIRKS_OWN = frozenset((MCU_FIRMWARE, MCU_FLASHER_CONFIRM_JOB))
    FROM_THE_CACHE = QUIRKS_OWN | {MCU_FLASHER}

    def _in(self, attribute, ids):
        try:
            return self.find_attribute(attribute).id in ids
        except KeyError:
            return False

    def _update_attribute(self, attrid, value):
        super()._update_attribute(attrid, value)
        if attribute_id(attrid) in (MCU_VERSION, MCU_FLASHER_STATUS):
            kept = self.get("mcu_firmware")
            firmware = mcu_firmware(self.get("mcu_version"), self.get("mcu_flasher_status"), kept)
            if firmware is not None and firmware != kept:
                super()._update_attribute(MCU_FIRMWARE, firmware)

    async def read_attributes(self, attributes, *args, **kwargs):
        """The quirk's own attributes and mcu_flasher from the cache, the others from the module."""
        own = [attribute for attribute in attributes if self._in(attribute, self.FROM_THE_CACHE)]
        rest = [attribute for attribute in attributes if not self._in(attribute, self.FROM_THE_CACHE)]
        success, failure = await super().read_attributes(rest, *args, **kwargs) if rest else ({}, {})
        for attribute in own:
            value = self.get(self.find_attribute(attribute).name)
            if value is not None:
                success[attribute] = value
        return success, failure

    async def write_attributes(self, attributes, *args, **kwargs):
        """A job chosen in mcu_flasher_confirm_job goes to the module as its name (0xff52).
        Afterwards both flasher lists are empty again: Home Assistant does not send an option
        that is already selected, so a step (a confirmation that ran out, a job to start
        again) could not be repeated without choosing another entry first."""
        attributes, job = dict(attributes), None
        for attribute in [attribute for attribute in attributes if self._in(attribute, self.QUIRKS_OWN)]:
            job = DimmerFlasherConfirm(attributes.pop(attribute))
        if job is not None:
            attributes["mcu_flasher_confirm"] = job.name.lower()
        flasher_step = job is not None or any(self._in(attribute, {MCU_FLASHER}) for attribute in attributes)
        result = await super().write_attributes(attributes, *args, **kwargs)
        if flasher_step:
            for attr_id in (MCU_FLASHER, MCU_FLASHER_CONFIRM_JOB):
                if self.get(self.find_attribute(attr_id).name) is not None:
                    super()._update_attribute(attr_id, None)
        return result


def open_dimmer_module(builder, flasher):
    """The dimming MCU's readings on the module (Basic, endpoint 1), and with the two-wire
    link the controls of mcu_flasher: hidden at first (Home Assistant: enable them on the
    device's page), as the converter's device option mcu_flasher hides them."""
    basic = Basic.cluster_id
    diagnostic = dict(endpoint_id=1, entity_type=EntityType.DIAGNOSTIC)
    builder = (
        builder
        # Its reporting is what binds the Basic cluster: the module sends the dimming MCU's
        # version and build, the health report and the flasher's status to its bindings.
        # Changes only: the version changes rarely.
        .sensor("mcu_version", basic, attribute_converter=shown_mcu_version,
                reporting_config=ReportingConfig(min_interval=0, max_interval=0, reportable_change=1),
                translation_key="mcu_version", fallback_name="MCU version", **diagnostic)
        .sensor("mcu_firmware", basic, translation_key="mcu_firmware", fallback_name="MCU firmware",
                **diagnostic)
        .sensor("mcu_build", basic, attribute_converter=mcu_build, attribute_initialized_from_cache=False,
                translation_key="mcu_build", fallback_name="MCU build", **diagnostic)
        .sensor("mcu_health", basic, attribute_converter=mcu_health_reading("uptime"),
                attribute_initialized_from_cache=False, device_class=SensorDeviceClass.DURATION,
                unit="min", unique_id_suffix="mcu_uptime",
                translation_key="mcu_uptime", fallback_name="MCU uptime", **diagnostic)
        .sensor("mcu_health", basic, attribute_converter=mcu_health_reading("reset_cause"),
                unique_id_suffix="mcu_reset_cause",
                translation_key="mcu_reset_cause", fallback_name="MCU reset cause", **diagnostic)
        .sensor("mcu_health", basic, attribute_converter=mcu_health_reading("zero_cross_losses"),
                unique_id_suffix="mcu_zero_cross_losses",
                translation_key="mcu_zero_cross_losses", fallback_name="MCU zero-cross losses",
                **diagnostic)
        .sensor("mcu_health", basic, attribute_converter=mcu_health_reading("uart_rx_losses"),
                unique_id_suffix="mcu_uart_rx_losses",
                translation_key="mcu_uart_rx_losses", fallback_name="MCU UART receive losses",
                **diagnostic)
        .sensor("mcu_health", basic, attribute_converter=mcu_health_reading("temperature"),
                device_class=SensorDeviceClass.TEMPERATURE, unit="\u00b0C",
                unique_id_suffix="mcu_temperature",
                translation_key="mcu_temperature", fallback_name="MCU temperature", **diagnostic)
        .binary_sensor("mcu_health", basic, attribute_converter=mcu_health_reading("settings_ring_moved"),
                       unique_id_suffix="mcu_settings_ring_moved",
                       translation_key="mcu_settings_ring_moved", fallback_name="MCU settings relocated",
                       **diagnostic)
    )
    if not flasher:
        return builder
    return (
        builder
        .sensor("mcu_flasher_status", basic, attribute_converter=flasher_status,
                attribute_initialized_from_cache=False, initially_disabled=True,
                translation_key="mcu_flasher_status", fallback_name="MCU flasher status", **diagnostic)
        .enum("mcu_flasher", DimmerFlasherJob, basic, initially_disabled=True,
              translation_key="mcu_flasher", fallback_name="MCU flasher",
              endpoint_id=1, entity_type=EntityType.CONFIG)
        .enum("mcu_flasher_confirm_job", DimmerFlasherConfirm, basic, initially_disabled=True,
              translation_key="mcu_flasher_confirm", fallback_name="MCU flasher confirm",
              endpoint_id=1, entity_type=EntityType.CONFIG)
    )


def dimmer_basic_cluster(settings):
    """The Basic cluster of a dimmer board: with the board's own attributes for the settings
    that are kept per channel there (DIMMERS), and on an Open Dimmer board those of its
    dimming MCU (OpenDimmerBasicCluster)."""
    base = OpenDimmerBasicCluster if settings["mcu"] else CustomBasicCluster
    attributes = {
        f"{dp['name']}_{dp['dimmer']}": dimmer_attr(dp["attr"], DimmingCurve if dp.get("curve") else t.uint32_t)
        for dp in settings["datapoints"]
    }
    attribute_defs = type("AttributeDefs", (base.AttributeDefs,), attributes)
    return type("DimmerBasicCluster", (base,), {"AttributeDefs": attribute_defs})


# What a dimmer board's per-channel settings on its Basic cluster are called.
DIMMER_DATAPOINT_LABELS = {
    "dimming_curve": "Dimming curve",
    "fade_on_time": "Fade on time",
    "fade_off_time": "Fade off time",
    "fade_off_slow_zone": "Fade off slow zone",
    "hold_time": "Hold time",
    "hold_slow_zone": "Hold slow zone",
    "mcu_ramp": "Dimming MCU ramp",
}


def dimmer_channel_settings(builder, endpoint_id, dimmer, channels, settings):
    """The settings of one dimmer channel beyond ZHA's own: Open Dimmer's on the AVATTO
    ZDMS16, the module's on the TS110E. Their names (dimmer_<name>_<endpoint>) are the
    Zigbee2MQTT converter's; what each does is in Open Dimmer's docs/FEATURES.md and in
    docs/ts110e.md. A time the firmware keeps in ms is in ms here."""

    def named(name, label, on_endpoint=endpoint_id):
        return dict(
            translation_key=f"dimmer_{name}_{endpoint_id}",
            fallback_name=f"{label} {endpoint_id}",
            endpoint_id=on_endpoint,
            entity_type=EntityType.CONFIG,
        )

    switch_cfg, on_off = OnOffConfiguration.cluster_id, OnOff.cluster_id
    level, ballast = LevelControl.cluster_id, Ballast.cluster_id
    button = (BUTTON_1, BUTTON_2)[dimmer - 1] if dimmer <= 2 else f"button_{dimmer}"
    builder = (
        builder
        .adds(DimmerOnOffCluster, endpoint_id=endpoint_id)
        .adds(DimmerLevelControlCluster, endpoint_id=endpoint_id)
        .adds(DimmerBallastCluster, endpoint_id=endpoint_id)
        .adds(DimmerMultistateInputCluster, endpoint_id=endpoint_id)
        # The last gesture, for a look; an automation takes the event (the triggers below):
        # the same gesture twice does not change this. Its reporting is what binds the
        # cluster: changes only (no maximum interval), else the module repeats the last
        # gesture every interval.
        .sensor("present_value", MultistateInput.cluster_id,
                reporting_config=ReportingConfig(min_interval=0, max_interval=0, reportable_change=1),
                device_class=SensorDeviceClass.ENUM, attribute_converter=dimmer_gesture,
                translation_key=f"dimmer_action_{endpoint_id}",
                fallback_name=f"Wall switch action {endpoint_id}", endpoint_id=endpoint_id)
        .device_automation_triggers({
            (trigger, button): {COMMAND: gesture, ENDPOINT_ID: endpoint_id}
            for gesture, trigger in zip(DIMMER_GESTURES, DIMMER_GESTURE_TRIGGERS)})
        .enum("wall_switch_mode", DimmerSwitchMode, switch_cfg, **named("switch_mode", "Wall switch mode"))
        .switch("fast_press", switch_cfg, **named("fast_press", "Wall switch fast press"))
        .switch("long_press_from_off", switch_cfg,
                **named("long_press_from_off", "Long press from off rises from the minimum"))
        .switch("double_tap_full", switch_cfg, **named("double_tap_full", "Double tap to full brightness"))
        .number("countdown", on_off, min_value=0, max_value=86400, step=1, unit="s",
                **named("countdown", "Auto-off countdown"))
        .switch("options", level, **named("execute_if_off", "Set brightness while off"))
        .number("on_level_local", level, min_value=1, max_value=255, step=1,
                **named("on_level_local", "On level from the wall switch"))
        .number("brightness_fade_time", level, min_value=0, max_value=60, step=0.1, unit="s",
                multiplier=0.1, **named("brightness_fade_time", "Brightness fade time"))
        .number("start_boost", ballast, min_value=0, max_value=750, step=50, unit="ms",
                **named("start_boost", "Start boost"))
        .number("lamp_compensation", ballast, min_value=0, max_value=63, step=1,
                **named("lamp_compensation", "Lamp compensation"))
    )
    if settings["hk"]:
        builder = (
            builder
            .number("start_boost_level", ballast, min_value=1, max_value=100, step=1, unit="%",
                    **named("start_boost_level", "Start boost level"))
            .number("start_boost_fade", ballast, min_value=0, max_value=1000, step=50, unit="ms",
                    **named("start_boost_fade", "Start boost fade"))
        )
    if settings["remote"]:
        builder = builder.enum("remote_like_wall_switch", DimmerRemote, level,
                               **named("remote_like_wall_switch", "Bound remote like the wall switch"))
    if settings["bindings"]:
        builder = (
            builder
            .enum("bind_mode", DimmerBindMode, switch_cfg, **named("bind_mode", "Bound lights"))
            .enum("double_press_action", DimmerPressAction, switch_cfg,
                  **named("double_press_action", "Double press to bound lights"))
            .enum("triple_press_action", DimmerPressAction, switch_cfg,
                  **named("triple_press_action", "Triple press to bound lights"))
        )
        if channels > 1:
            # The other channels only: a channel does not follow itself.
            others = IntEnum(f"DimmerFollowOf{dimmer}", {
                member.name: member.value for member in DimmerFollow
                if member.value != dimmer and member.value <= channels})
            builder = (
                builder
                .enum("follow", others, switch_cfg, **named("follow", "Follows the wall switch of"))
                .number("follow_on_level", switch_cfg, min_value=1, max_value=254, step=1,
                        **named("follow_on_level", "Follow on level"))
                .number("follow_off_level", switch_cfg, min_value=0, max_value=254, step=1,
                        **named("follow_off_level", "Follow off level"))
            )
    for dp in settings["datapoints"]:
        if dp["dimmer"] != dimmer:
            continue
        attribute = f"{dp['name']}_{dp['dimmer']}"
        naming = named(dp["name"], DIMMER_DATAPOINT_LABELS[dp["name"]], on_endpoint=1)
        if dp.get("curve"):
            builder = builder.enum(attribute, DimmingCurve, Basic.cluster_id, **naming)
        else:
            builder = builder.number(attribute, Basic.cluster_id, min_value=dp["min"], max_value=dp["max"],
                                     step=dp["step"], unit=dp["unit"], **naming)
    return builder



'''``````````````````````````````````````````````````````````````````
  This file (`zha_quirk.py`) is generated. 
  
  You can edit it for testing, but for PRs please use:
  - `device_db.yaml`                - add or edit devices
  - `switch_quirk.md.jinja`         - update the template
  - `make_zha_quirk.py`             - update generation script

  Generate with: `make tools/update_zha_quirk`
``````````````````````````````````````````````````````````````````'''

CONFIGS = [
    "imaccztn;TS0004-MC;LC3i;SD7u;RD4;SC0u;RA0;SB5u;RD2;SB7u;RC2;M;",
    "imaccztn1;TS0004-MC1;LC3i;SD7u;RD4;SC0u;RA0;SB5u;RD2;SB7u;RC2;M;",
    "u3oupgdy;TS0004-MC2;LC3i;SD7u;RD4;SC0u;RA0;SB5u;RD2;SB7u;RC2;M;",
    "imaccztn2;TS0004-MC3;LC3i;SD7u;RD4;SC0u;RA0;SB5u;RD2;SB7u;RC2;M;",
    "g8n1n7lg;Tuya-ZG-001;LC3i;SD7u;RD4;M;",
    "nuenzetq;TS0002-SC;LC3i;SD7u;RD4;SC0u;RA0;M;",
    "nuenzetq1;TS0002-SC;LC3i;SD7u;RD4;SC0u;RA0;M;",
    "TUYA;DEV-ZTU2;LD7;SA0u;RC1;IB6;M;",
    "vbfp8eyv;TS011F-TD;LC4i;SC1u;RD4;IB6i;M;",
    "46t1rvdu;WHD02-Aubess;BC4u;LD2i;SB4u;RB5;",
    "46t1rvdu;WHD02-Aubess-ED;BC4u;LD2i;SB4u;RB5;",
    "WHD02-Aubess;WHD02-Aubess;BC4u;LD2i;SB4u;RB5;",
    "WHD02-Aubess;WHD02-Aubess-ED;BC4u;LD2i;SB4u;RB5;",
    "lmlsduws;TS0002-AUB;BC4u;LB1;SC2u;RB7;SC3u;RB4;",
    "lvhy15ix;TS0003-AUB;BC4u;LB1;SC2u;RB7;SC3u;RB4;SD2u;RB5;",
    "mmkbptmx;TS0004-custom;BB6u;LB1;SC1u;RB7;SC2u;RB5;SC3u;RB4;SD2u;RC4;",
    "Tuya-TS0004-custom;TS0004-custom;BB6u;LB1;SC1u;RB7;SC2u;RB5;SC3u;RB4;SD2u;RC4;",
    "4rbqgcuv;TS0001-AVB;BC2u;LD2i;SD3u;RC0;",
    "4rbqgcuv;TS0001-Avatto-custom;BC2u;LD2i;SD3u;RC0;",
    "4rbqgcuv;TS0001-AV-CUS;BC2u;LD2i;SD3u;RC0;",
    "Tuya-TS0001-Avatto-custom;TS0001-AVB;BC2u;LD2i;SD3u;RC0;",
    "Tuya-TS0001-Avatto-custom;TS0001-Avatto-custom;BC2u;LD2i;SD3u;RC0;",
    "Tuya-TS0001-Avatto-custom;TS0001-AV-CUS;BC2u;LD2i;SD3u;RC0;",
    "TS0001-AV-CUS;TS0001-AVB;BC2u;LD2i;SD3u;RC0;",
    "TS0001-AV-CUS;TS0001-Avatto-custom;BC2u;LD2i;SD3u;RC0;",
    "TS0001-AV-CUS;TS0001-AV-CUS;BC2u;LD2i;SD3u;RC0;",
    "TS0001-AVB;TS0001-AVB;BC2u;LD2i;SD3u;RC0;",
    "TS0001-AVB;TS0001-Avatto-custom;BC2u;LD2i;SD3u;RC0;",
    "TS0001-AVB;TS0001-AV-CUS;BC2u;LD2i;SD3u;RC0;",
    "mtnpt6ws;TS0002-AVB;BC2u;LD2i;SD3u;RC0;SD7u;RD4;",
    "mtnpt6ws;TS0002-Avatto-custom;BC2u;LD2i;SD3u;RC0;SD7u;RD4;",
    "mtnpt6ws;TS0002-AV-CUS;BC2u;LD2i;SD3u;RC0;SD7u;RD4;",
    "Tuya-TS0002-Avatto-custom;TS0002-AVB;BC2u;LD2i;SD3u;RC0;SD7u;RD4;",
    "Tuya-TS0002-Avatto-custom;TS0002-Avatto-custom;BC2u;LD2i;SD3u;RC0;SD7u;RD4;",
    "Tuya-TS0002-Avatto-custom;TS0002-AV-CUS;BC2u;LD2i;SD3u;RC0;SD7u;RD4;",
    "TS0002-AV-CUS;TS0002-AVB;BC2u;LD2i;SD3u;RC0;SD7u;RD4;",
    "TS0002-AV-CUS;TS0002-Avatto-custom;BC2u;LD2i;SD3u;RC0;SD7u;RD4;",
    "TS0002-AV-CUS;TS0002-AV-CUS;BC2u;LD2i;SD3u;RC0;SD7u;RD4;",
    "TS0002-AVB;TS0002-AVB;BC2u;LD2i;SD3u;RC0;SD7u;RD4;",
    "TS0002-AVB;TS0002-Avatto-custom;BC2u;LD2i;SD3u;RC0;SD7u;RD4;",
    "TS0002-AVB;TS0002-AV-CUS;BC2u;LD2i;SD3u;RC0;SD7u;RD4;",
    "hbic3ka3;TS0003-AVB;BC2u;LD2i;SD3u;RC0;SD7u;RD4;SB6u;RC1;",
    "hbic3ka3;TS0003-Avatto-custom;BC2u;LD2i;SD3u;RC0;SD7u;RD4;SB6u;RC1;",
    "hbic3ka3;TS0003-AV-CUS;BC2u;LD2i;SD3u;RC0;SD7u;RD4;SB6u;RC1;",
    "Tuya-TS0003-Avatto-custom;TS0003-AVB;BC2u;LD2i;SD3u;RC0;SD7u;RD4;SB6u;RC1;",
    "Tuya-TS0003-Avatto-custom;TS0003-Avatto-custom;BC2u;LD2i;SD3u;RC0;SD7u;RD4;SB6u;RC1;",
    "Tuya-TS0003-Avatto-custom;TS0003-AV-CUS;BC2u;LD2i;SD3u;RC0;SD7u;RD4;SB6u;RC1;",
    "TS0003-AV-CUS;TS0003-AVB;BC2u;LD2i;SD3u;RC0;SD7u;RD4;SB6u;RC1;",
    "TS0003-AV-CUS;TS0003-Avatto-custom;BC2u;LD2i;SD3u;RC0;SD7u;RD4;SB6u;RC1;",
    "TS0003-AV-CUS;TS0003-AV-CUS;BC2u;LD2i;SD3u;RC0;SD7u;RD4;SB6u;RC1;",
    "TS0003-AVB;TS0003-AVB;BC2u;LD2i;SD3u;RC0;SD7u;RD4;SB6u;RC1;",
    "TS0003-AVB;TS0003-Avatto-custom;BC2u;LD2i;SD3u;RC0;SD7u;RD4;SB6u;RC1;",
    "TS0003-AVB;TS0003-AV-CUS;BC2u;LD2i;SD3u;RC0;SD7u;RD4;SB6u;RC1;",
    "nqqylykc;TS0601-ZDMS16-1;DM1;M;SWD3D7;",
    "nqqylykc;TS0601-ZDMS16-1;DM1;M;SWD3D7;",
    "nqqylykc;TS0601-ZDMS16-1;DM1;M;SWD3D7;",
    "nqqylykc;TS0601-ZDMS16-1;DM1;M;SWD3D7;",
    "nqqylykc;TS0601-ZDMS16-1;DM1;M;SWD3D7;",
    "nqqylykc;TS0601-ZDMS16-1;DM1;M;SWD3D7;",
    "jtbgusdc;TS0601-ZDMS16-2;DM2;M;SWD3D7;",
    "jtbgusdc;TS0601-ZDMS16-2;DM2;M;SWD3D7;",
    "jtbgusdc;TS0601-ZDMS16-2;DM2;M;SWD3D7;",
    "jtbgusdc;TS0601-ZDMS16-2;DM2;M;SWD3D7;",
    "jtbgusdc;TS0601-ZDMS16-2;DM2;M;SWD3D7;",
    "3mpwqzuu;TS110E-ZH-Z06;DM2;WB1B7;Y9600;HKB4C0C3C2;",
    "3mpwqzuu;TS110E-ZH-Z06;DM2;WB1B7;Y9600;HKB4C0C3C2;",
    "3mpwqzuu;TS110E-ZH-Z06;DM2;WB1B7;Y9600;HKB4C0C3C2;",
    "3mpwqzuu;TS110E-ZH-Z06;DM2;WB1B7;Y9600;HKB4C0C3C2;",
    "k1msuvg6;TS110E-HK-1CH;DM1;WB1B7;Y9600;HKB4C3C2;",
    "k1msuvg6;TS110E-HK-1CH;DM1;WB1B7;Y9600;HKB4C3C2;",
    "k1msuvg6;TS110E-HK-1CH;DM1;WB1B7;Y9600;HKB4C3C2;",
    "pagajpog;TS110E-KLT-2CH;DM2;WB1B7;Y9600;HKB5B4C2C3;",
    "ngqk6jia;TS110E-KLT-1CH;DM1;WB1B7;Y9600;HKB5C2C3;",
    "5ajpkyq6;TS0004-AVB;BC2u;LD2i;SD3u;RC0;SD7u;RD4;SB6u;RC1;SA0u;RC4;",
    "5ajpkyq6;TS0004-Avatto-custom;BC2u;LD2i;SD3u;RC0;SD7u;RD4;SB6u;RC1;SA0u;RC4;",
    "5ajpkyq6;TS0004-AV-CUS;BC2u;LD2i;SD3u;RC0;SD7u;RD4;SB6u;RC1;SA0u;RC4;",
    "Tuya-TS0004-Avatto-custom;TS0004-AVB;BC2u;LD2i;SD3u;RC0;SD7u;RD4;SB6u;RC1;SA0u;RC4;",
    "Tuya-TS0004-Avatto-custom;TS0004-Avatto-custom;BC2u;LD2i;SD3u;RC0;SD7u;RD4;SB6u;RC1;SA0u;RC4;",
    "Tuya-TS0004-Avatto-custom;TS0004-AV-CUS;BC2u;LD2i;SD3u;RC0;SD7u;RD4;SB6u;RC1;SA0u;RC4;",
    "TS0004-AV-CUS;TS0004-AVB;BC2u;LD2i;SD3u;RC0;SD7u;RD4;SB6u;RC1;SA0u;RC4;",
    "TS0004-AV-CUS;TS0004-Avatto-custom;BC2u;LD2i;SD3u;RC0;SD7u;RD4;SB6u;RC1;SA0u;RC4;",
    "TS0004-AV-CUS;TS0004-AV-CUS;BC2u;LD2i;SD3u;RC0;SD7u;RD4;SB6u;RC1;SA0u;RC4;",
    "TS0004-AVB;TS0004-AVB;BC2u;LD2i;SD3u;RC0;SD7u;RD4;SB6u;RC1;SA0u;RC4;",
    "TS0004-AVB;TS0004-Avatto-custom;BC2u;LD2i;SD3u;RC0;SD7u;RD4;SB6u;RC1;SA0u;RC4;",
    "TS0004-AVB;TS0004-AV-CUS;BC2u;LD2i;SD3u;RC0;SD7u;RD4;SB6u;RC1;SA0u;RC4;",
    "iv4eq7eh;TS0003-AVB2;BC2u;LD2i;SD3u;RC0;SD7u;RD4;SB6u;RC1;",
    "3n2minvf;TS0004-AVB2;BC2u;LD2i;SD3u;RC0;SD7u;RD4;SB6u;RC1;SB4u;RC4;",
    "gzggw2ia;TS0001-AV-DRY;BC2u;LD2i;SD3u;RC0;",
    "hbxsdd6k;TS0011-avatto;BB4u;LB5;SC0u;RC2;",
    "hbxsdd6k;TS0011-avatto-ED;BB4u;LB5;SC0u;RC2;",
    "TS0011-Avatto;TS0011-avatto;BB4u;LB5;SC0u;RC2;",
    "TS0011-Avatto;TS0011-avatto-ED;BB4u;LB5;SC0u;RC2;",
    "ljhbw1c9;TS0012-avatto;BB4u;LB5;SC0u;RC2;SC3u;RC4;",
    "ljhbw1c9;TS0012-avatto-ED;BB4u;LB5;SC0u;RC2;SC3u;RC4;",
    "TS0012-Avatto;TS0012-avatto;BB4u;LB5;SC0u;RC2;SC3u;RC4;",
    "TS0012-Avatto;TS0012-avatto-ED;BB4u;LB5;SC0u;RC2;SC3u;RC4;",
    "kpatq5pq;TS0012-AVB1;BB4u;LB5;SC0u;RC2;SC3u;RC4;",
    "avotanj3;TS0013-AVB;BB4u;LB5;SA1u;RC2;SC3u;RC4;SC0u;RD2;",
    "hznzbl0x;EKAC-T3092Z-CUSTOM;BD2u;LC0;SB4u;RC2;SB5u;RC3;",
    "num4zd6s;TS0012-EKF;BA0u;LD7;SC2u;RC0;SC3u;RB4;",
    "hyziup76;TS0001-GS;BA0u;LC0;SB4u;RC2;",
    "wxtmgjbd;TS0002-GS;BA0u;LC0;SB4u;RC2;SB5u;RC3;",
    "ruxexjfz;TS0002-NS;BB5u;LB4;SB7u;RC2;SB1u;RC3;",
    "qlhs2kqr;TS0001-FL;BB7u;LB1;SC4u;RC2;",
    "qlhs2kqr;TS0002-FL;BB7u;LB1;SC4u;RC2;",
    "odzoiovu;TS0003-GRA;BB1u;LD7;SC2u;RC0;SC3u;RB4;SD2u;RB5;",
    "odzoiovu;TS0003-GR;BB1u;LD7;SC2u;RC0;SC3u;RB4;SD2u;RB5;",
    "9hbau615;TS0001-GRA;BD2u;LC0;SB4u;RC2;",
    "5sssic9d;TS0012-C;BA0f;LD7;SC2f;RC0;SC3f;RB4;",
    "tqlv4ug42;TS0001-GD;BD2u;LC0;SB4u;RC2;",
    "zw7yf6yk;TS0001-GIR;BB1u;LC3i;SB5u;RD2;",
    "zmy4lslw;TS0002-GIR;BD2u;LC2;SB5u;RC4;SB4u;RC3;",
    "zmy4lslw;TS0002-custom;BD2u;LC2;SB5u;RC4;SB4u;RC3;",
    "Tuya-TS0002-custom;TS0002-GIR;BD2u;LC2;SB5u;RC4;SB4u;RC3;",
    "Tuya-TS0002-custom;TS0002-custom;BD2u;LC2;SB5u;RC4;SB4u;RC3;",
    "dwytrmda;TS130F-GIR;BD2u;LC2;XB5B4f;CC3C4;",
    "j1xl73iw;TS130F-GIR-DUAL;LC1;XB4D2u;CC0C4;XC3C2u;CD4D7;",
    "6axxqqi2;TS0001-GIR-1;BC2u;LB5i;SB4u;RD2;",
    "ZG-301Z;TS0001-HOBM;BD7u;LD4i;SB6u;RA1;",
    "ZG-301Z-2;TS0002-HOBM;BD3u;LD4i;SB4u;RA0;SB5u;RD7;",
    "ZG-301Z-3;TS0003-HOBM;BD3u;LD4i;SB4u;RA0;SB5u;RD7;SB6u;RA1;",
    "q6a3tepg;TS0001-HOB1;BB1u;LD4i;SB6u;RA1;",
    "ZG-301Z;TS0001-HOB;BB1u;LD4i;SB6u;RA1;",
    "5gey1ohx;Hommyn-RLZBN02;BA0u;LC0;SB4u;RC2;SB5u;RC3;",
    "tw4ztbp4;TS0011-HOMMYN;BA0u;LD7;SC2u;RB5;",
    "0e6uvexf;Hommyn-2;BA0f;LD7;SC2f;RB5;SC3f;RB4;M;",
    "pgq7ormg;TS0001-IHS;BC3u;LC2i;SB5u;RD2;",
    "eei0ubpy;TS0002-IHS;BC3u;LC2i;SB5u;RD2;SB4u;RD3;",
    "mhhxxjrs;TS0003-IHS;BC3u;LC2i;SD7u;RD2;SB4u;RD3;SB5u;RC0;",
    "mhhxxjrs;TS0003-3CH-cus;BC3u;LC2i;SD7u;RD2;SB4u;RD3;SB5u;RC0;",
    "TS0003-3CH-cus;TS0003-IHS;BC3u;LC2i;SD7u;RD2;SB4u;RD3;SB5u;RC0;",
    "TS0003-3CH-cus;TS0003-3CH-cus;BC3u;LC2i;SD7u;RD2;SB4u;RD3;SB5u;RC0;",
    "TS0003-IHS;TS0003-IHS;BC3u;LC2i;SD7u;RD2;SB4u;RD3;SB5u;RC0;",
    "TS0003-IHS;TS0003-3CH-cus;BC3u;LC2i;SD7u;RD2;SB4u;RD3;SB5u;RC0;",
    "knoj8lpk;TS0004-IHS;BC3u;LC2i;SB5u;RD2;SB4u;RD3;SD7u;RC0;SD4u;RC1;",
    "TS0004-IHS;TS0004-IHS;BC3u;LC2i;SB5u;RD2;SB4u;RD3;SD7u;RC0;SD4u;RC1;",
    "kycczpw8;TS0001-IHA;BC3u;LC2;SB5u;RD2;",
    "rmjr4ufz;iHSW02-MiniSmartSw;BC3u;LC2i;SB5u;RD2;",
    "q8r0bbvy;TS0001-PWR;BB1u;LD2i;SC4u;RB5;",
    "qaa59zqd;TS0002-MSB;BB1u;LC3;SB5u;RD2;SB4u;RC2;",
    "pfc7i3kt;TS0003-custom;BD3u;SC1u;RB5;SD7u;RD4;SC3u;RB4;",
    "Tuya-TS0003-custom;TS0003-custom;BD3u;SC1u;RB5;SD7u;RD4;SC3u;RB4;",
    "zzoangmc;TS0011-MS;LA3;SB1u;RA4;M;",
    "criiahcg;TS0002-MS;BB1u;LC3;SB5u;RD2;SB4u;RC2;",
    "mzcp0of6;TS0003-MS;BC3u;LC2i;SD4u;RD2;SC1u;RC0;SC4u;RD7;",
    "tyg4yiat;TS0004-MS;BC3u;LC2i;SD4u;RD2;SC1u;RC0;SC4u;RD7;SB7u;RD3;",
    "ctftgjwb;TS0001-nous;BB4u;LB6i;SC2f;RD2;",
    "c8wtsv3p;MS105-ZB-CUSTOM;BC2u;LD2i;SD3u;RD7;",
    "sonoff;ZBMINIL2-custom;BA0u;LC5i;SA6u;RA5A4;",
    "npzfdcof;TS0001-TLED;BD2u;LC3i;SB5u;RB4;",
    "n1j44rth;TS0002-N1J44RTH;BB4u;LD2i;SC2u;RC4;SC3u;RB5;",
    "uwhjgngj;TS0003-UWHJGNGJ;BB1u;LB7i;SC2u;RB4;SC3u;RB5;SD2u;RC4;",
    "2wp3tnwa;TS0004-B;LC2i;SD7u;RB5;SD2u;RB4;SC3u;RC0;SD4u;RA0;M;",
    "rfexs4vs;TS0001-C;BA0u;LC0;SB4u;RC2;",
    "khmapq4n;TS0001-SB;BA0u;LC0;SB4u;RC2;",
    "zbfya6h0;TS0002-C;BA0u;LC0;SB4u;RC2;SB5u;RC3;",
    "zbfya6h0;TS0002-SB;BA0u;LC0;SB4u;RC2;SB5u;RC3;",
    "liygxtcq;TS0004-SB;BC0u;LA0;SD7u;RC4;SD2u;RD4;SC3u;RB4;SC2u;RB5;",
    "pf7swkqp;TS0003-SB;BA0u;LD7;SC2u;RC0;SC3u;RB4;SD2u;RB5;",
    "skueekg3;WHD02-custom;BB1u;LB4i;SD2u;RD3;",
    "Tuya-WHD02-custom;WHD02-custom;BB1u;LB4i;SD2u;RD3;",
    "skueekg3;WHD02-custom;BB1u;LB4i;SD2u;RD3;",
    "Tuya-WHD02-custom;WHD02-custom;BB1u;LB4i;SD2u;RD3;",
    "skueekg3;WHD02-custom;BB4u;LD3;SB5u;RB1;",
    "Tuya-WHD02-custom;WHD02-custom;BB4u;LD3;SB5u;RB1;",
    "skueekg3C;TS0001-CC;BD2u;LC3i;SB5u;RB4;",
    "ji4araar;TS0011-custom;BA0f;LD7;SC2f;RC0;",
    "Tuya-TS0011-custom;TS0011-custom;BA0f;LD7;SC2f;RC0;",
    "ji4araar;TS0011-CUS-2;BA0u;LD7;SC2u;RC0;",
    "jl7qyupf;TS0012-custom;BA0f;LD7;SC2f;RC0;SC3f;RB4;",
    "jl7qyupf;TS0042-CUSTOM;BA0f;LD7;SC2f;RC0;SC3f;RB4;",
    "jl7qyupf;TS0012-custom-end-device;BA0f;LD7;SC2f;RC0;SC3f;RB4;",
    "Tuya-CUSTOM;TS0012-custom;BA0f;LD7;SC2f;RC0;SC3f;RB4;",
    "Tuya-CUSTOM;TS0042-CUSTOM;BA0f;LD7;SC2f;RC0;SC3f;RB4;",
    "Tuya-CUSTOM;TS0012-custom-end-device;BA0f;LD7;SC2f;RC0;SC3f;RB4;",
    "Tuya-TS0012-custom;TS0012-custom;BA0f;LD7;SC2f;RC0;SC3f;RB4;",
    "Tuya-TS0012-custom;TS0042-CUSTOM;BA0f;LD7;SC2f;RC0;SC3f;RB4;",
    "Tuya-TS0012-custom;TS0012-custom-end-device;BA0f;LD7;SC2f;RC0;SC3f;RB4;",
    "ypgri8yz;ZB08-custom;BA0u;LD7;SC2u;RC0;SC3u;RB4;SD2u;RB5;",
    "ypgri8yz;ZB08-custom-ED;BA0u;LD7;SC2u;RC0;SC3u;RB4;SD2u;RB5;",
    "Girier-ZB08-custom;ZB08-custom;BA0u;LD7;SC2u;RC0;SC3u;RB4;SD2u;RB5;",
    "Girier-ZB08-custom;ZB08-custom-ED;BA0u;LD7;SC2u;RC0;SC3u;RB4;SD2u;RB5;",
    "Girier-ZB08-custom-ED;ZB08-custom;BA0u;LD7;SC2u;RC0;SC3u;RB4;SD2u;RB5;",
    "Girier-ZB08-custom-ED;ZB08-custom-ED;BA0u;LD7;SC2u;RC0;SC3u;RB4;SD2u;RB5;",
    "yl3zuyaw;TS0001-QS-custom;LB4;SC3f;RC2;",
    "qmi1cfuq;TS0011-S05;BB5f;LC3;SD2u;RD7;",
    "fisb3ajo;TS0002-QS;BC2u;LC3;SB5u;RC1;SB4u;RD4;",
    "ly9apzky;TS0003-Avv;BC2u;LD3i;SB5u;RC1;SB4u;RD2;SC3u;RD4;",
    "hdc8bbha;NovatoZRM01;BB4u;LC2;SC4f;RD2;",
    "m8f3z8ju;NovatoZRM02;BC3u;LC4;SC2f;RB5;SB4f;RD2;",
    "30jqysvd;NovatoZNR01;BB7u;LB1;SC2u;RB5;",
    "c4muk4ys;TS0012-QS;BB4u;LC2;SD2u;RA0B6;SC3u;RC0D7;SLP;",
    "ol1uhvza;TS130F-NOV;BC3u;LC4;XC2B4f;CB5D2;",
    "aksyshpw;TS0003-C;BB1u;LD7;SC2u;RC0;SC3u;RB4;SD2u;RB5;",
    "tqlv4ug4;TS0001-custom;BD2u;LC0;SB4u;RC2;",
    "Tuya-TS0001-custom;TS0001-custom;BD2u;LC0;SB4u;RC2;",
    "bvrlqyj7;TS0002-OXT-CUS;BD2u;LC0;SB4u;RC2;SB5u;RC3;",
    "TS0002-OXT-CUS;TS0002-OXT-CUS;BD2u;LC0;SB4u;RC2;SB5u;RC3;",
    "01gpyda5;TS0002-custom;BD2u;LC2;SB5u;RC4;SB4u;RC3;",
    "Tuya-TS0002-custom;TS0002-custom;BD2u;LC2;SB5u;RC4;SB4u;RC3;",
    "i9oy2rdq;TS011F-TUYA;BB5u;LB4;SD2u;RC3;",
    "hktqahrq;TS0001-TS;BA4u;LA3i;SB1u;RB0;",
    "gjrubzje;TS0001-ZTU;BB5u;LB4i;SD2u;RC3;",
    "ltt60asa;TS0004-Avv;BB5u;LC1;SB4u;RC0;SD2u;RC4;SC3u;RD4;SC2u;RD7;",
    "TS0004-Avv;TS0004-Avv;BB5u;LC1;SB4u;RC0;SD2u;RC4;SC3u;RD4;SC2u;RD7;",
    "ruxexjfz;TS0002-NS1;BD2u;LD3i;SA0u;SD7u;RB5;RB4;",
    "olo5jhjk;TS0001-YNTDQ;BB4u;LC4i;SB5u;RD2;",
    "Zbeacon2;TS0002-ZB;BD2u;LD3i;SB4u;RA0;SB5u;RD7;",
    "zifx0xoj;TS011F-BD-PM;LC3i;SB7u;RC2;M;",
    "zifx0xoj;TS011F-BORUIDAPLS-PM;LC3i;SB7u;RC2;M;",
    "b28wrpvx;TS011F-BS-PM;LC3;SB5u;RD2;IB4;M;",
    "ko6v90pg;TS011F-BS-PM-1;LC4i;SB4u;RB5;IB1i;M;",
    "4ux0ondb;TS011F-BS-PM-2;LB4;SB5u;RD2;IC3;M;",
    "o1jzcxou;TS011F-BS;LC2;SB4u;RC3;ID2;M;",
    "bep7ccew;TS011F-MG;LB4;SC3u;RD7;IC4;SD4u;RD2;IC0;M;",
    "ss98ec5d;TS011F-MOES;SB7d;RD2;IB1;M;",
    "vddauzhn;TS011F-TPM;SB4U;RB5;IC4i;M;",
    "gvn91tmx;TS011F-AB-PM;SC4u;RB5;ID2i;M;",
    "LELLKI;TS0001-LK;SB7u;RC2;IC3i;M;",
    "ynmowqk2;TS011F-LIDL-PM;SB4u;RB5;IC4i;M;",
    "bgtzm4ny;TS0044-HOB;SC4u;IC3i;SD3u;ID4i;SB5u;IB6i;SD7u;IA0i;BTC5;M;",
    "ZG-101ZL;TS0001-HB;IC4i;SC2u;BTB5;M;",
    "fa9mlvja;TS0041-IH;SC2u;IC4;BTB5;M;",
    "mh9px7cq;TS0044-CUS;LC0;SD2u;SC2u;SC3u;SB4u;BTD2;M;",
    "nrfkrgf4;TS0046-IH;SB5u;IC4;SA0u;IC4;SC2u;IC4;SD2u;IC4;BTC5;M;",
    "rco1yzb1;TS004F-LIDL;BA0u;SB0u;ID0;BTC1;M;",
    "axpdxqgu;TS0041-MA;SA4u;IC1i;BTA0;M;",
    "5e235jpa;TS0042-MA;SA0u;ID0i;SA3u;IC0i;BTA0;M;",
    "gbm10jnj;TS0043-MA;SA0u;ID0i;SA4u;IC1i;SA3u;IC0i;BTA0;M;",
    "a4xycprs;TS0044-MA;SA0u;ID0i;SA4u;IC1i;SA3u;IC0i;SB0u;ID1i;BTA0;M;",
    "zgyzgdua;TS0044-MOES;SD2d;IC4i;SC3d;IA0i;SC2d;ID7i;SB4d;ID4i;BTC5;M;",
    "mrpevh8p;TS0041-TB;BB4d;SB5u;ID2;BTB5;M;",
    "yj6k7vfo;TS0041-TB2;SC3u;IB4i;BTB5;M;",
    "itb0omhv;TS0041-MOES;SC2u;IC4;BTC2;M;",
    "tzvbimpq;TS0042-MOES;SD2u;ID4;SC3u;ID7;BTD2;M;",
    "pkeqinnt;TS0043-MOES;SD2u;ID4;SC2u;IC4;SC3u;ID7;BTD4;M;",
    "sj7jbgks;TS0043-MB;SD2u;ID4;SC2u;IC4;SC3u;ID7;BTD4;M;",
    "wkai4ga5;TS0044-TUYA;SA0d;IC1i;SA3d;IC2i;SA4d;IC0i;SB0d;ID0i;BTA0;M;",
    "TELINK;TLSR82xx-2G;SC0u;IB4;SD7u;IB4;BTB5;M;",
    "ja5osu5g;TS004F-Loginovo;BB6u;SC2u;IC4i;BTB5;M;",
    "xabckq1v;TS004F-TUYA;SA0d;IC1i;SA3d;IC2i;SA4d;IC0i;SB0d;ID0i;BTA0;M;",
    "w1tcofu8;TS0001-AVT;LB5;SD7u;RC3;M;",
    "ogpla3lh;TS0002-AVT;LB5;SD3u;RC2;SD4u;RD2;M;",
    "avky2mvc;TS0003-AVT;LB5;SD3u;RC2;SD7u;RC3;SD4u;RD2;M;",
    "avky2mvc;Avatto-3-touch;LB5;SD3u;RC2;SD7u;RC3;SD4u;RD2;M;",
    "Avatto-3-touch;TS0003-AVT;LB5;SD3u;RC2;SD7u;RC3;SD4u;RD2;M;",
    "Avatto-3-touch;Avatto-3-touch;LB5;SD3u;RC2;SD7u;RC3;SD4u;RD2;M;",
    "eeswvvtm;TS0004-AVT;LB5;SD3u;RC2;SD7u;RC3;SD4u;RD2;SC1u;RB4;M;",
    "blhvsaqf;TS0001-BSDB;LC4;SC1u;RC3;IC2;M;",
    "blhvsaqf;TS0001-BS-T;LC4;SC1u;RC3;IC2;M;",
    "l9brjwau;TS0002-BSDB;LD4i;SB5u;RC3;IC1;SD3u;RC2;ID7;M;",
    "l9brjwau;TS0002-BS-1;LD4i;SB5u;RC3;IC1;SD3u;RC2;ID7;M;",
    "qkixdnon;TS0003-BSDB;LC4i;SB5u;RC3;SC1u;RC2;SD3u;RD7;M;",
    "qkixdnon;TS0003-BSEED;LC4i;SB5u;RC3;SC1u;RC2;SD3u;RD7;M;",
    "aetquff4;BSLR1;LC3;SB4u;RC0B6;IC2;M;SLP;",
    "xk5udnd6;BSLR2;LC3;SB5u;RC0B6;ID2;SD4u;RA1D7;ID3;M;SLP;",
    "xk5udnd6;Bseed-2-gang-2;LC3;SB5u;RC0B6;ID2;SD4u;RA1D7;ID3;M;SLP;",
    "xk5udnd6;Bseed-2-gang-2-ED;LC3;SB5u;RC0B6;ID2;SD4u;RA1D7;ID3;M;SLP;",
    "Bseed-2-gang-2;BSLR2;LC3;SB5u;RC0B6;ID2;SD4u;RA1D7;ID3;M;SLP;",
    "Bseed-2-gang-2;Bseed-2-gang-2;LC3;SB5u;RC0B6;ID2;SD4u;RA1D7;ID3;M;SLP;",
    "Bseed-2-gang-2;Bseed-2-gang-2-ED;LC3;SB5u;RC0B6;ID2;SD4u;RA1D7;ID3;M;SLP;",
    "kfwhmnvc;BSLR3;LC3;SB5u;RC0B6;ID2;SB4u;RA1D7;IC2;SD4u;RA0C1;ID3;M;SLP;",
    "kfwhmnvc;TS0013-2-BS;LC3;SB5u;RC0B6;ID2;SB4u;RA1D7;IC2;SD4u;RA0C1;ID3;M;SLP;",
    "ysdv91bk;TS0001-BSMN;LA0i;SC3u;RC2;M;",
    "mklgayek;TS0002-BSMN;LA0i;SC3u;RC2;SB7u;RB4;M;",
    "7aqaupa9;TS0003-BSMN;LA0i;SC3u;RC2;SB7u;RB4;SB5u;RC0;M;",
    "7aqaupa9;TS0003-BS;LA0i;SC3u;RC2;SB7u;RB4;SB5u;RC0;M;",
    "s6ma1nh4;TS0004-BSMN;LA0i;SC3u;RC2;SB7u;RB4;SB5u;RC0;SD7u;RD2;M;",
    "s6ma1nh4;TS0004-BS;LA0i;SC3u;RC2;SB7u;RB4;SB5u;RC0;SD7u;RD2;M;",
    "9akmi5ly;TS0001-CUS-T;LB4i;SC2u;RC3;ID2i;M;",
    "wijoqjk1;TS0001-BS12;LB4i;SC2u;RC3;ID2i;M;",
    "cauq1okq;TS0002-CUS-T;LC4;SB5u;RC2;IB4i;SD2u;RC3;M;",
    "w5xztuy7;TS0002-BS22;LC4;SB5u;RC2;IB4i;SD2u;RC3;M;",
    "hafsqare;TS0011-BS-T;LC2;SA0u;RD3;IB4;M;",
    "f2slq5pj;Bseed-2-gang;LC3;SB6u;RD3;IC2;SA1u;RC0;IB4;M;",
    "f2slq5pj;Bseed-2-gang-ED;LC3;SB6u;RD3;IC2;SA1u;RC0;IB4;M;",
    "Bseed-2-gang;Bseed-2-gang;LC3;SB6u;RD3;IC2;SA1u;RC0;IB4;M;",
    "Bseed-2-gang;Bseed-2-gang-ED;LC3;SB6u;RD3;IC2;SA1u;RC0;IB4;M;",
    "e98krvvk;Bseed-2-gang-3;LC3;SB6u;RD3;IC2;SA1u;RC0;IB4;M;",
    "5e5ptb24;TS0013-BS;LD2;SB6u;RD3;IC3;SA0u;RD7;IC2;SA1u;RC0;IB5;M;",
    "jn2x20tg;TS0726-1-BS;LC4;SB1u;RC2;IC0;M;",
    "zjuvw9zf;TS0726-2-BS;LC4;SB1u;RC2;IC0;SB7u;RC3;ID7;M;",
    "iedhxgyi;TS0726-3-BS;LC4;SB1u;RC2;IC0;SB7u;RC3;ID7;SB4u;RD2;IB5;M;",
    "pzao9ls1;BS4;LC1;SD3u;RA0;ID2;SD7u;RA1;IB4;SD4u;RC2;IB5;SB6u;RC3;IC4;M;",
    "pzao9ls1;TS0726-4-BS;LC1;SD3u;RA0;ID2;SD7u;RA1;IB4;SD4u;RC2;IB5;SB6u;RC3;IC4;M;",
    "xkxgfxsg;TS0726-1-BSL;LC3;SB5u;RC1;ID2;M;",
    "tlsvxhxc;TS0726-2-BSL;LB4;SC2u;RC0;ID2;SC3u;RB6;IA1;M;",
    "r2fgo9ks;TS0726-3-BS;LD4;SA1u;RB4;IC1;SC2u;RD2;IB5;SA0u;RC3;IB6;M;",
    "p1h4zuvh;Girier-4-gang;SA0u;RC0;IC2;SA3u;RD1;IA6;SA4u;RB0;IA5;SB1u;RC1;ID0;M;",
    "ZG-302Z1;TS0001-HBS;IC1i;SC2u;RB5B4;M;",
    "bmqxalil;TS0001-HMT;LC2i;SA0u;RD2;M;",
    "in5qxhtt;TS0002-HMT;LC2i;SB4u;RD7;SD4u;RC3;M;",
    "pv4puuxi;TS0003-HMT;LC2i;SB4u;RD7;SA0u;RD2;SD4u;RC3;M;",
    "qq9ahj6z;TS0001-IHS-T;LC4i;SB4U;RC3;M;",
    "zxrfobzw;TS0002-IHS-T;LC4i;SC0U;RC2;SB5U;RD2;M;",
    "ju82pu2b;TS0003-IHS-T;LC4i;SC0u;RC2;SB4u;RC3;SB5u;RD2;M;",
    "dlp6yvs8;LerLink-2-gang;SA0u;RB4;ID7;SB7u;RB5;ID2;M;",
    "qp7x8u3a;LerLink-3-gang;SA0u;RB4;ID7;SC2u;RC3;IB1;SB7u;RB5;ID2;M;",
    "sovlwiix;LerLink-4-gang;SB0u;RC2;IA5;SA0u;RC1;IA6;SA4u;RB1;ID0;SA3u;RC0;ID1;M;",
    "qa8s8vca;TS130F-LT;BD2u;LA0;XB5C3f;CC0C2;M;",
    "kea5qgnd;TS0011-MH;SC4u;RB4A0;ID2;M;",
    "toaaawnr;TS0012-MH;SC4u;RB4A0;ID2;SD7u;RD4B5;IC3;M;",
    "tqwydnqn;TS0013-MH;SC4u;RB4A0;ID2;SD7u;RD4B5;IC3;SB7u;RC0C2;IB1;M;",
    "bmzfjnbp;TS0011-MHB;SA4u;RD1D0;IA6i;M;",
    "ugaem1nb;TS0012-MHB;SA3u;RD1D0;IB1i;SB0u;RC2A0;IA5i;M;",
    "snq47izk;TS0013-MHB;SA3u;RD1D0;IB1i;SA4u;RC2A0;IA6i;SB0u;RC0C1;IA5i;M;",
    "gsqxcwqr;TS0001-MIL;BC0u;LA0i;SC0u;RB4;IC4i;",
    "ybjqjsuz;TS0002-YBJ;LA0i;SB6u;RB4;IA1i;SD3u;RD2;ID4i;",
    "ybjqjsuz;TS0003-YBJ;LA0i;SB6u;RB4;IA1i;SC0u;RD2;IC4i;SD3u;RC3;ID4i;",
    "ybjqjsuz;TS0003-YBJ;LA0i;SB6u;RB4;IA1i;SC0u;RD2;IC4i;SD3u;RC3;ID4i;",
    "03vs3ks5;TS0004-MIL;LA0i;SB6u;RC2;IA1i;SC0u;RC3;IC4i;SD7u;RD2;IC1i;SD3u;RB4;ID4i;",
    "hhiodade;Moes-1-gang;SC1u;RB5;ID7;M;",
    "hhiodade;Moes-1-gang-ED;SC1u;RB5;ID7;M;",
    "Moes-1-gang;Moes-1-gang;SC1u;RB5;ID7;M;",
    "Moes-1-gang;Moes-1-gang-ED;SC1u;RB5;ID7;M;",
    "18ejxno0;Moes-2-gang;SB6u;RB5;ID3;SC4u;RB4;IC0;M;",
    "18ejxno0;Moes-2-gang-ED;SB6u;RB5;ID3;SC4u;RB4;IC0;M;",
    "Moes-2-gang;Moes-2-gang;SB6u;RB5;ID3;SC4u;RB4;IC0;M;",
    "Moes-2-gang;Moes-2-gang-ED;SB6u;RB5;ID3;SC4u;RB4;IC0;M;",
    "qewo8dlz;Moes-3-gang;SB6u;RB5;ID3;SC1u;RB4;ID7;SC4u;RD2;IC0;M;",
    "qewo8dlz;Moes-3-gang-ED;SB6u;RB5;ID3;SC1u;RB4;ID7;SC4u;RD2;IC0;M;",
    "Moes-3-gang;Moes-3-gang;SB6u;RB5;ID3;SC1u;RB4;ID7;SC4u;RD2;IC0;M;",
    "Moes-3-gang;Moes-3-gang-ED;SB6u;RB5;ID3;SC1u;RB4;ID7;SC4u;RD2;IC0;M;",
    "mrduubod;MS4;SB1u;RA4;ID0;SB0u;RC0;IC2;SA3u;RC1;IA5;SA0u;RD1;IA6;M;",
    "vaq2bfcu;MS33;SB6u;RB5;ID3i;SC1u;RB4;ID7i;SC4u;RD2;IC0i;SB7u;RC3;IA0i;M;",
    "785olaiq;ZTS-3W-CUSTOM;SB6u;RB5;ID3i;SC1u;RB4;ID7i;SC4u;RD2;IC0i;M;",
    "l67wb0p1;TS0001-PST;LB1;SB7u;RB4;ID2;M;",
    "cmgs1zkr;TS0002-PST;LB1;SC3u;RC2;ID7;SB5u;RC0;IC4;M;",
    "myaaknbq;TS0001-PS;LC2;SA6u;RB0;IA0;M;",
    "myaaknbq;T441;LC2;SA6u;RB0;IA0;M;",
    "mufwv0ry;TS0002-PS;LC2;SA3u;RA4;IC0;SB1u;RD1;IC1;M;",
    "mufwv0ry;T442;LC2;SA3u;RA4;IC0;SB1u;RD1;IC1;M;",
    "lsunm46z;TS0003-PS;LC2;SA3u;RA4;IC0;SA6u;RB0;IA0;SB1u;RD1;IC1;M;",
    "ns91oqaa;TS0011-RSH;SC3u;RC2D4;IB7;M;",
    "uprzndgg;TS0012-RSH;SC3u;RC2D4;IB7;SD2u;RB5C4;ID7;M;",
    "b7s7xsow;TS0001-TA;SC2u;RC3;IB1;M;",
    "ehgouyvu;TS0001-TA1;SC2u;RC3;IB1;M;",
    "ehgouyvu;TS0001-LS;SC2u;RC3;IB1;M;",
    "aa5t61rh;TS0002-TA;SA0u;RB4;ID7;SB7u;RB5;ID2;M;",
    "rhkfbfcv;TS0003-TA;SA0u;RB4;ID7;SC2u;RC3;IB1;SB7u;RB5;ID2;M;",
    "zcbpj2t6;TS0003-TA1;SA0u;RB4;ID7;SC2u;RC3;IB1;SB7u;RB5;ID2;M;",
    "vit9k2nb;TS0004-TA;SA0u;RB4;IB1;SC4u;RD2;IB7;SC2u;RB5;ID4;SC3u;RD7;IC0;M;",
    "jjdkhueq;TS0002-TB;SB6u;RB5;ID3i;SC4u;RB4;IC0i;M;",
    "u6ocpapf;TS0001-CUS;LB1;SC3u;RD2;M;",
    "gbdxbmwz;TS0004-CUS;LB1;SC3u;RD2;SD7u;RB5;SC2u;RB4;SB7u;RC0;M;",
    "nrdwow8a;TS0003-TB;LC4i;SD3u;RC2;SD7u;RC3;SD4u;RD2;M;",
    "zmlunnhy;Zemi-2-gang;SC3u;RC2D4;IB7;SD2u;RB5C4;ID7;LP50;M;",
    "zmlunnhy;Zemi-2-gang-ED;SC3u;RC2D4;IB7;SD2u;RB5C4;ID7;LP50;M;",
    "Zemi-2-gang;Zemi-2-gang;SC3u;RC2D4;IB7;SD2u;RB5C4;ID7;LP50;M;",
    "Zemi-2-gang;Zemi-2-gang-ED;SC3u;RC2D4;IB7;SD2u;RB5C4;ID7;LP50;M;",
    "ilauzyjm;TS0011-ZS;SB0u;RD1A4;IA6;M;",
    "rbl8c85w;TS0012-ZS;SA0u;RD1A4;IC1;SB1u;RC0C2;IA5;M;",
    "tdhnhhiy;TS0601-6G;WB1B7;Y9600;RT01;RT02;RT03;RT04;RT05;RT06;PT0E;M;",
    "hktk6hze;TS0601-TPZ2;Y9600;ST18;ST19;RT181E;RT191F;PT26;M;",
]

# The dimmer boards with settings of their own, by config. A kind: the TS110E's virtual MCU
# (hk) or Open Dimmer, whether the build has the bound remotes' settings (remote) and the wall
# switch's bindings, and the settings kept per channel on the Basic cluster (attribute, name,
# channel, then the dimming curve's list or a number's range, step and unit).
DIMMER_KINDS = [
    {"hk": False, "remote": True, "bindings": True, "mcu": True, "flasher": True, "datapoints": [
        {"attr": 0xff30, "name": "dimming_curve", "dimmer": 1, "curve": True},
        {"attr": 0xff32, "name": "fade_on_time", "dimmer": 1, "min": 0, "max": 10000, "step": 50, "unit": "ms"},
        {"attr": 0xff33, "name": "fade_off_time", "dimmer": 1, "min": 0, "max": 10000, "step": 50, "unit": "ms"},
        {"attr": 0xff34, "name": "fade_off_slow_zone", "dimmer": 1, "min": 0, "max": 100, "step": 1, "unit": "%"},
        {"attr": 0xff35, "name": "hold_time", "dimmer": 1, "min": 100, "max": 10000, "step": 50, "unit": "ms"},
        {"attr": 0xff36, "name": "hold_slow_zone", "dimmer": 1, "min": 0, "max": 100, "step": 1, "unit": "%"},
    ]},
    {"hk": False, "remote": True, "bindings": True, "mcu": True, "flasher": True, "datapoints": [
        {"attr": 0xff30, "name": "dimming_curve", "dimmer": 1, "curve": True},
        {"attr": 0xff31, "name": "dimming_curve", "dimmer": 2, "curve": True},
        {"attr": 0xff32, "name": "fade_on_time", "dimmer": 1, "min": 0, "max": 10000, "step": 50, "unit": "ms"},
        {"attr": 0xff33, "name": "fade_off_time", "dimmer": 1, "min": 0, "max": 10000, "step": 50, "unit": "ms"},
        {"attr": 0xff34, "name": "fade_off_slow_zone", "dimmer": 1, "min": 0, "max": 100, "step": 1, "unit": "%"},
        {"attr": 0xff35, "name": "hold_time", "dimmer": 1, "min": 100, "max": 10000, "step": 50, "unit": "ms"},
        {"attr": 0xff36, "name": "hold_slow_zone", "dimmer": 1, "min": 0, "max": 100, "step": 1, "unit": "%"},
        {"attr": 0xff37, "name": "fade_on_time", "dimmer": 2, "min": 0, "max": 10000, "step": 50, "unit": "ms"},
        {"attr": 0xff38, "name": "fade_off_time", "dimmer": 2, "min": 0, "max": 10000, "step": 50, "unit": "ms"},
        {"attr": 0xff39, "name": "fade_off_slow_zone", "dimmer": 2, "min": 0, "max": 100, "step": 1, "unit": "%"},
        {"attr": 0xff3a, "name": "hold_time", "dimmer": 2, "min": 100, "max": 10000, "step": 50, "unit": "ms"},
        {"attr": 0xff3b, "name": "hold_slow_zone", "dimmer": 2, "min": 0, "max": 100, "step": 1, "unit": "%"},
    ]},
    {"hk": True, "remote": True, "bindings": True, "mcu": False, "flasher": False, "datapoints": [
        {"attr": 0xff30, "name": "mcu_ramp", "dimmer": 1, "min": 0, "max": 65535, "step": 1, "unit": None},
        {"attr": 0xff31, "name": "mcu_ramp", "dimmer": 2, "min": 0, "max": 65535, "step": 1, "unit": None},
        {"attr": 0xff32, "name": "fade_on_time", "dimmer": 1, "min": 0, "max": 60000, "step": 50, "unit": "ms"},
        {"attr": 0xff33, "name": "fade_on_time", "dimmer": 2, "min": 0, "max": 60000, "step": 50, "unit": "ms"},
        {"attr": 0xff34, "name": "fade_off_time", "dimmer": 1, "min": 0, "max": 60000, "step": 50, "unit": "ms"},
        {"attr": 0xff35, "name": "fade_off_time", "dimmer": 2, "min": 0, "max": 60000, "step": 50, "unit": "ms"},
        {"attr": 0xff36, "name": "hold_time", "dimmer": 1, "min": 100, "max": 60000, "step": 50, "unit": "ms"},
        {"attr": 0xff37, "name": "hold_time", "dimmer": 2, "min": 100, "max": 60000, "step": 50, "unit": "ms"},
        {"attr": 0xff38, "name": "dimming_curve", "dimmer": 1, "curve": True},
        {"attr": 0xff39, "name": "dimming_curve", "dimmer": 2, "curve": True},
        {"attr": 0xff3c, "name": "fade_off_slow_zone", "dimmer": 1, "min": 0, "max": 100, "step": 1, "unit": "%"},
        {"attr": 0xff3e, "name": "hold_slow_zone", "dimmer": 1, "min": 0, "max": 100, "step": 1, "unit": "%"},
        {"attr": 0xff3d, "name": "fade_off_slow_zone", "dimmer": 2, "min": 0, "max": 100, "step": 1, "unit": "%"},
        {"attr": 0xff3f, "name": "hold_slow_zone", "dimmer": 2, "min": 0, "max": 100, "step": 1, "unit": "%"},
    ]},
    {"hk": True, "remote": True, "bindings": True, "mcu": False, "flasher": False, "datapoints": [
        {"attr": 0xff30, "name": "mcu_ramp", "dimmer": 1, "min": 0, "max": 65535, "step": 1, "unit": None},
        {"attr": 0xff32, "name": "fade_on_time", "dimmer": 1, "min": 0, "max": 60000, "step": 50, "unit": "ms"},
        {"attr": 0xff34, "name": "fade_off_time", "dimmer": 1, "min": 0, "max": 60000, "step": 50, "unit": "ms"},
        {"attr": 0xff36, "name": "hold_time", "dimmer": 1, "min": 100, "max": 60000, "step": 50, "unit": "ms"},
        {"attr": 0xff38, "name": "dimming_curve", "dimmer": 1, "curve": True},
        {"attr": 0xff3c, "name": "fade_off_slow_zone", "dimmer": 1, "min": 0, "max": 100, "step": 1, "unit": "%"},
        {"attr": 0xff3e, "name": "hold_slow_zone", "dimmer": 1, "min": 0, "max": 100, "step": 1, "unit": "%"},
    ]},
]

DIMMERS = {
    "nqqylykc;TS0601-ZDMS16-1;DM1;M;SWD3D7;": DIMMER_KINDS[0],
    "jtbgusdc;TS0601-ZDMS16-2;DM2;M;SWD3D7;": DIMMER_KINDS[1],
    "3mpwqzuu;TS110E-ZH-Z06;DM2;WB1B7;Y9600;HKB4C0C3C2;": DIMMER_KINDS[2],
    "k1msuvg6;TS110E-HK-1CH;DM1;WB1B7;Y9600;HKB4C3C2;": DIMMER_KINDS[3],
    "pagajpog;TS110E-KLT-2CH;DM2;WB1B7;Y9600;HKB5B4C2C3;": DIMMER_KINDS[2],
    "ngqk6jia;TS110E-KLT-1CH;DM1;WB1B7;Y9600;HKB5C2C3;": DIMMER_KINDS[3],
}

for config in CONFIGS:
    zb_manufacturer, zb_model, *peripherals = config.rstrip(";").split(";")

    relay_cnt = 0
    switch_cnt = 0
    indicators_cnt = 0
    cover_switch_cnt = 0
    cover_cnt = 0
    dimmer_cnt = 0
    has_dedicated_net_led = False
    for peripheral in peripherals:
        if peripheral == "SLP":
            continue
        if peripheral[:2] == "SW":
            continue  # SW<clk><dio>: the SWD master's pins, not a switch
        if peripheral[0] == "R":
            relay_cnt += 1
        if peripheral[0] == 'S':
            switch_cnt += 1
        if peripheral[0] == 'X':
            cover_switch_cnt += 1
        if peripheral[0] == 'C':
            cover_cnt += 1
        if peripheral[0] == 'I':
            indicators_cnt += 1
        if peripheral[:2] == "DM":
            dimmer_cnt = max(dimmer_cnt, int(peripheral[2:]))
        if peripheral[0] == 'L':
            has_dedicated_net_led = True

    builder =  QuirkBuilder(zb_manufacturer, zb_model)

    for endpoint_id in range(1, switch_cnt + 1):
        builder = (
            builder
            .removes(OnOffConfiguration.cluster_id, cluster_type=ClusterType.Client, endpoint_id=endpoint_id)
            .adds(CustomOnOffConfigurationCluster, endpoint_id=endpoint_id)
            .removes(MultistateInput.cluster_id, cluster_type=ClusterType.Client, endpoint_id=endpoint_id)
            .adds(CustomMultistateInputCluster, endpoint_id=endpoint_id)
            .enum(
                CustomOnOffConfigurationCluster.AttributeDefs.switch_actions.name,
                SwitchActions,
                CustomOnOffConfigurationCluster.cluster_id,
                translation_key="switch_actions_"+str(endpoint_id),
                fallback_name="Switch actions "+str(endpoint_id),
                endpoint_id=endpoint_id,
                # Next is hack to force binding to make all attrs values visible.
                # TODO: find a better approach
                reporting_config=ReportingConfig(min_interval=0, max_interval=300, reportable_change=1),
            )
            .enum(
                CustomOnOffConfigurationCluster.AttributeDefs.switch_mode.name,
                SwitchType,
                CustomOnOffConfigurationCluster.cluster_id,
                translation_key="switch_mode_"+str(endpoint_id),
                fallback_name="Switch mode "+str(endpoint_id),
                endpoint_id=endpoint_id,
            )
            .enum(
                CustomOnOffConfigurationCluster.AttributeDefs.relay_mode.name,
                RelayMode,
                CustomOnOffConfigurationCluster.cluster_id,
                translation_key="relay_mode_"+str(endpoint_id),
                fallback_name="Relay mode "+str(endpoint_id),
                endpoint_id=endpoint_id,
            )
            .number(
                CustomOnOffConfigurationCluster.AttributeDefs.relay_index.name,
                CustomOnOffConfigurationCluster.cluster_id,
                translation_key="relay_index_"+str(endpoint_id),
                fallback_name="Relay index "+str(endpoint_id),
                min_value=1,
                max_value=relay_cnt,
                step=1,
                endpoint_id=endpoint_id,
            )
            .enum(
                CustomOnOffConfigurationCluster.AttributeDefs.binded_mode.name,
                BindedMode,
                CustomOnOffConfigurationCluster.cluster_id,
                translation_key="binded_mode_"+str(endpoint_id),
                fallback_name="Binded mode "+str(endpoint_id),
                endpoint_id=endpoint_id,
            )
            .number(
                CustomOnOffConfigurationCluster.AttributeDefs.long_press_duration.name,
                CustomOnOffConfigurationCluster.cluster_id,
                translation_key="long_press_duration_"+str(endpoint_id),
                fallback_name="Long press mode "+str(endpoint_id),
                min_value=0,
                max_value=5000,
                step=1,
                endpoint_id=endpoint_id,
            )
            .number(
                CustomOnOffConfigurationCluster.AttributeDefs.level_move_rate.name,
                CustomOnOffConfigurationCluster.cluster_id,
                translation_key="level_move_rate_"+str(endpoint_id),
                fallback_name="Level move rate "+str(endpoint_id),
                min_value=1,
                max_value=255,
                step=1,
                endpoint_id=endpoint_id,
            )
            .sensor(
                MultistateInput.AttributeDefs.present_value.name,
                MultistateInput.cluster_id,
                translation_key="press_action_"+str(endpoint_id),
                fallback_name="Press action "+str(endpoint_id),
                endpoint_id=endpoint_id,
                reporting_config=ReportingConfig(min_interval=0, max_interval=300, reportable_change=1),
                device_class=SensorDeviceClass.ENUM,
                attribute_converter = lambda x: {0: "released", 1: "press", 2: "long_press", 3: "position_on", 4: "position_off"}[int(x)]
            )
        )
    for endpoint_id in range(switch_cnt + 1, switch_cnt + min(relay_cnt, indicators_cnt) + 1):
        builder = (
            builder
            .removes(OnOff.cluster_id, cluster_type=ClusterType.Client, endpoint_id=endpoint_id)
            .adds(OnOffWithIndicatorCluster, endpoint_id=endpoint_id)
            .enum(
                OnOffWithIndicatorCluster.AttributeDefs.led_mode.name,
                RelayIndicatorMode,
                OnOffWithIndicatorCluster.cluster_id,
                translation_key="relay_led_mode_"+str(endpoint_id),
                fallback_name="Relay Led mode "+str(endpoint_id),
                endpoint_id=endpoint_id
            )
            .switch(
                OnOffWithIndicatorCluster.AttributeDefs.led_state.name,
                OnOffWithIndicatorCluster.cluster_id,
                translation_key="relay_led_state_"+str(endpoint_id),
                fallback_name="Relay led state "+str(endpoint_id),
                endpoint_id=endpoint_id,
                reporting_config=ReportingConfig(
                    min_interval=0, max_interval=300, reportable_change=1
                ),
            )
        )

    for endpoint_id in range(switch_cnt + relay_cnt + 1, switch_cnt + relay_cnt + cover_switch_cnt + 1):
        builder = (
            builder
            .adds(CustomCoverSwitchCluster, endpoint_id=endpoint_id)
            .removes(MultistateInput.cluster_id, cluster_type=ClusterType.Client, endpoint_id=endpoint_id)
            .adds(CustomMultistateInputCluster, endpoint_id=endpoint_id)
            .enum(
                CustomCoverSwitchCluster.AttributeDefs.switch_type.name,
                CoverSwitchType,
                CustomCoverSwitchCluster.cluster_id,
                translation_key="cover_switch_type_"+str(endpoint_id),
                fallback_name="Cover switch type "+str(endpoint_id),
                endpoint_id=endpoint_id,
                entity_type=EntityType.CONFIG,
            )
            .number(
                CustomCoverSwitchCluster.AttributeDefs.cover_index.name,
                CustomCoverSwitchCluster.cluster_id,
                translation_key="cover_switch_cover_index_"+str(endpoint_id),
                fallback_name="Cover switch cover index "+str(endpoint_id),
                min_value=0,
                max_value=cover_cnt,
                step=1,
                endpoint_id=endpoint_id,
                entity_type=EntityType.CONFIG,
            )
            .switch(
                CustomCoverSwitchCluster.AttributeDefs.reversal.name,
                CustomCoverSwitchCluster.cluster_id,
                translation_key="cover_switch_reversal_"+str(endpoint_id),
                fallback_name="Cover switch reversal "+str(endpoint_id),
                endpoint_id=endpoint_id,
                entity_type=EntityType.CONFIG,
            )
            .enum(
                CustomCoverSwitchCluster.AttributeDefs.local_mode.name,
                CoverSwitchMode,
                CustomCoverSwitchCluster.cluster_id,
                translation_key="cover_switch_local_mode_"+str(endpoint_id),
                fallback_name="Cover switch local mode "+str(endpoint_id),
                endpoint_id=endpoint_id,
                entity_type=EntityType.CONFIG,
            )
            .enum(
                CustomCoverSwitchCluster.AttributeDefs.binded_mode.name,
                CoverSwitchMode,
                CustomCoverSwitchCluster.cluster_id,
                translation_key="cover_switch_binded_mode_"+str(endpoint_id),
                fallback_name="Cover switch binded mode "+str(endpoint_id),
                endpoint_id=endpoint_id,
                entity_type=EntityType.CONFIG,
            )
            .number(
                CustomCoverSwitchCluster.AttributeDefs.long_press_duration.name,
                CustomCoverSwitchCluster.cluster_id,
                translation_key="cover_switch_long_press_duration_"+str(endpoint_id),
                fallback_name="Cover switch long press duration "+str(endpoint_id),
                min_value=0,
                max_value=5000,
                step=1,
                endpoint_id=endpoint_id,
                entity_type=EntityType.CONFIG,
            )
            .sensor(
                MultistateInput.AttributeDefs.present_value.name,
                MultistateInput.cluster_id,
                translation_key="cover_switch_press_action_"+str(endpoint_id),
                fallback_name="Cover switch press action "+str(endpoint_id),
                endpoint_id=endpoint_id,
                reporting_config=ReportingConfig(min_interval=0, max_interval=300, reportable_change=1),
                device_class=SensorDeviceClass.ENUM,
                attribute_converter = lambda x: {0: "released", 1: "open", 2: "close", 3: "stop", 4: "long_open", 5: "long_close"}[int(x)],
                entity_type=EntityType.DIAGNOSTIC,
            )
        )

    for endpoint_id in range(switch_cnt + relay_cnt + cover_switch_cnt + 1, switch_cnt + relay_cnt + cover_switch_cnt + cover_cnt + 1):
        builder = (
            builder
            .removes(WindowCovering.cluster_id, cluster_type=ClusterType.Client, endpoint_id=endpoint_id)
            .adds(CustomWindowCoveringCluster, endpoint_id=endpoint_id)
            .sensor(
                CustomWindowCoveringCluster.AttributeDefs.moving.name,
                CustomWindowCoveringCluster.cluster_id,
                translation_key="cover_moving_"+str(endpoint_id),
                fallback_name="Cover moving "+str(endpoint_id),
                endpoint_id=endpoint_id,
                reporting_config=ReportingConfig(min_interval=0, max_interval=300, reportable_change=1),
                device_class=SensorDeviceClass.ENUM,
                attribute_converter = lambda x: {0: "stopped", 1: "opening", 2: "closing"}[int(x)],
                entity_type=EntityType.DIAGNOSTIC,
            )
            .switch(
                CustomWindowCoveringCluster.AttributeDefs.motor_reversal.name,
                CustomWindowCoveringCluster.cluster_id,
                translation_key="cover_motor_reversal_"+str(endpoint_id),
                fallback_name="Cover motor reversal "+str(endpoint_id),
                endpoint_id=endpoint_id,
                entity_type=EntityType.CONFIG,
            )
        )

    # A dimmer channel. Its light, its minimum and maximum dimming level (the Ballast
    # cluster's min_level and max_level, 1-254), on level, start-up level and start-up
    # behaviour are ZHA's own entities (the levels since zha 1.0.0, Home Assistant
    # 2026.3): a number for them here would show each twice.
    dimmer_settings = DIMMERS.get(config)
    for endpoint_id in range(switch_cnt + relay_cnt + cover_switch_cnt + cover_cnt + 1, switch_cnt + relay_cnt + cover_switch_cnt + cover_cnt + dimmer_cnt + 1):
        builder = (
            builder
            .removes(OnOffConfiguration.cluster_id, cluster_type=ClusterType.Client, endpoint_id=endpoint_id)
            .adds(CustomOnOffSwitchCfgCluster, endpoint_id=endpoint_id)
            .enum(
                CustomOnOffSwitchCfgCluster.AttributeDefs.switch_type.name,
                DimmerSwitchType,
                CustomOnOffSwitchCfgCluster.cluster_id,
                translation_key="dimmer_switch_type_"+str(endpoint_id),
                fallback_name="Dimmer switch type "+str(endpoint_id),
                endpoint_id=endpoint_id,
                entity_type=EntityType.CONFIG,
            )
        )
        if hasattr(builder, "prevent_default_entity_creation"):
            builder = (
                builder
                .prevent_default_entity_creation(endpoint_id=endpoint_id, cluster_id=OnOff.cluster_id,
                                                 unique_id_suffix="StartUpOnOff")
                .enum(
                    OnOff.AttributeDefs.start_up_on_off.name,
                    DimmerStartUp,
                    OnOff.cluster_id,
                    translation_key="dimmer_start_up_"+str(endpoint_id),
                    fallback_name="Start-up behavior "+str(endpoint_id),
                    endpoint_id=endpoint_id,
                    entity_type=EntityType.CONFIG,
                )
            )
        if dimmer_settings:
            builder = dimmer_channel_settings(
                builder, endpoint_id,
                endpoint_id - (switch_cnt + relay_cnt + cover_switch_cnt + cover_cnt),
                dimmer_cnt, dimmer_settings)

    builder = (
        builder
        .removes(Basic.cluster_id, cluster_type=ClusterType.Client, endpoint_id=1)
        .adds(dimmer_basic_cluster(dimmer_settings) if dimmer_settings else CustomBasicCluster, endpoint_id=1)
        .number(
            CustomBasicCluster.AttributeDefs.multi_press_reset_count.name,
            CustomBasicCluster.cluster_id,
            translation_key="multi_press_reset_count",
            fallback_name="Multi press reset count",
            min_value=0,
            max_value=255,
            step=1,
            endpoint_id=1,
            entity_type=EntityType.CONFIG,
        )
    )

    if dimmer_settings and dimmer_settings["mcu"]:
        builder = open_dimmer_module(builder, dimmer_settings["flasher"])

    if has_dedicated_net_led:
        builder = (
            builder
            .switch(
                CustomBasicCluster.AttributeDefs.networkIndicator.name,
                CustomBasicCluster.cluster_id,
                translation_key="network_indicator",
                fallback_name="Network indicator",
                endpoint_id=1,
                entity_type=EntityType.CONFIG,
            )
        )

    builder.add_to_registry()
