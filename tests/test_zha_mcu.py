"""The ZHA quirk's dimming MCU readings say what the Zigbee2MQTT converter says.

The quirk (helper_scripts/templates/zha_quirk.py.jinja) shows the AVATTO ZDMS16's dimming MCU
as the converter does: mcu_version, mcu_firmware, mcu_build, the health report and the
status of the two-wire link's jobs (mcu_flasher). Its functions for them are Python ports of
the converter's JavaScript; here both read the same bytes and must give the same text, so a
change to one of them that the other does not get fails. Two texts differ on purpose: the
quirk names its own control where the converter names its own (FLASHER_ERROR_7, the install
note of a failed install).

No ZHA is needed: the functions are taken out of the generated quirk file alone. Their use in
ZHA, against the firmware, is tests/test_zha_dimmers.py's.
"""

import ast
import json
import random
import re
import subprocess
import sys
from decimal import ROUND_HALF_UP, Decimal

import pytest

from generated_converter import ROOT, run_node

NAMES = ("STATE_MAX", "FLASHER_JOB_NAMES", "FLASHER_STATES", "FLASHER_ERRORS", "seconds_text",
         "flasher_status_text", "flasher_status", "shown_mcu_version", "MCU_INSTALL_NOTES",
         "mcu_install_note", "mcu_firmware", "MCU_RESET_CAUSES", "mcu_health", "mcu_health_reading",
         "mcu_build")

# The converter's text of error 7 and of a failed install, and the quirk's.
FLASHER_ERROR_7 = ("write the job's name to mcu_flasher_confirm first",
                   "choose the job in MCU flasher confirm first")
INSTALL_FAILED = ("(device option mcu_flasher: show tells why)", "(the MCU flasher status tells why)")


@pytest.fixture(scope="module")
def quirk():
    """The quirk file's functions for the dimming MCU, without the rest of it (which needs ZHA)."""
    source = subprocess.run([sys.executable, "helper_scripts/make_zha_quirk.py", "device_db.yaml"],
                            cwd=ROOT, check=True, capture_output=True, text=True).stdout
    tree = ast.parse(source)
    wanted = [node for node in tree.body
              if (isinstance(node, ast.FunctionDef) and node.name in NAMES)
              or (isinstance(node, ast.Assign) and any(getattr(target, "id", None) in NAMES
                                                       for target in node.targets))]
    namespace = {"re": re, "Decimal": Decimal, "ROUND_HALF_UP": ROUND_HALF_UP}
    exec(compile(ast.Module(body=wanted, type_ignores=[]), "zha_quirk", "exec"), namespace)
    assert set(NAMES) <= set(namespace)
    return namespace


def statuses() -> list[bytes]:
    """Flasher status buffers (mcu_flasher_status_t, 47 bytes): every state and job (and ones
    the module does not have), every error, the steps and pages with a text of their own, each
    optional field alone, and random ones; plus some that are not a status at all."""
    out = []
    for state in range(7):
        for job in (0, 1, 2, 3, 4, 5, 6, 7, 0xFF):
            b = bytearray(47)
            b[0], b[1], b[2] = 2, state, job
            out.append(bytes(b))
    for error in range(19):
        for swd in (0, 3):
            b = bytearray(47)
            b[0:6] = bytes([2, 3, 5, 4, error, swd])
            out.append(bytes(b))
    for state, job, step, page, error in ((1, 3, 11, 0, 0), (1, 3, 11, 7, 0), (1, 6, 21, 0, 0), (1, 5, 21, 0, 0),
                                          (5, 5, 4, 3, 0), (5, 5, 4, 255, 0), (5, 5, 4, 3, 2), (5, 5, 4, 3, 16)):
        b = bytearray(47)
        b[0:5] = bytes([2, state, job, step, error])
        b[46] = page
        out.append(bytes(b))
    fields = {8: 4, 12: 4, 16: 4, 20: 4, 24: 4, 28: 2, 32: 4, 36: 4, 40: 4, 30: 2, 44: 2}
    for offset, size in fields.items():
        for job in (2, 5, 6):
            b = bytearray(47)
            b[0:3] = bytes([2, 2, job])
            b[offset:offset + size] = (0x8A5C3E17).to_bytes(4, "little")[:size]
            out.append(bytes(b))
    for rdp in (0xAA, 0xCC, 0x55):
        b = bytearray(47)
        b[0:3], b[24:28] = bytes([2, 2, 2]), bytes([rdp, 0xFE, 0xFF, 0xFF])
        out.append(bytes(b))
    for bootloader, app in ((2, 0), (3, 0x88), (3, 0xBF)):
        b = bytearray(47)
        b[0:3], b[6], b[7], b[30:32] = bytes([2, 2, 2]), bootloader, app, (1300).to_bytes(2, "little")
        out.append(bytes(b))
    for ms in list(range(0, 3000, 1)) + [65535, 12345, 250, 1150, 2050]:
        b = bytearray(47)
        b[0:3], b[44:46] = bytes([2, 2, 1]), ms.to_bytes(2, "little")
        out.append(bytes(b))
    rng = random.Random(1300)
    for _ in range(400):
        b = bytearray(rng.randrange(256) for _ in range(47))
        b[0], b[1], b[2] = 2, rng.randrange(7), rng.choice((1, 2, 3, 4, 5, 6, 0xFF, 9))
        b[4] = rng.choice((0, 0, rng.randrange(20)))
        out.append(bytes(b))
    out += [b"", bytes(46), bytes([1]) + bytes(46), bytes([2]) + bytes(45)]
    return out


def converter_flasher(buffers: list[bytes], tmp_path) -> list:
    data = tmp_path / "statuses.json"            # (too long for node's command line)
    data.write_text(json.dumps([b.hex() for b in buffers]))
    return json.loads(run_node(f"""
const x = c.romasku.mcuFlasher();
const out = JSON.parse(require("fs").readFileSync({json.dumps(str(data))}, "utf8")).map((hex) => {{
    const r = x.fromZigbee[0].convert({{}}, {{endpoint: {{ID: 1}}, data: {{[0xff50]: Buffer.from(hex, "hex")}}}},
                                       () => {{}}, {{mcu_flasher: "show"}});
    return r ? r.mcu_flasher_status : null;
}});
console.log(JSON.stringify(out));
"""))


def test_the_flasher_status_reads_as_in_zigbee2mqtt(quirk, tmp_path):
    buffers = statuses()
    theirs_all = converter_flasher(buffers, tmp_path)
    assert len(theirs_all) == len(buffers)
    for buffer, ours, theirs in zip(buffers, map(quirk["flasher_status_text"], buffers), theirs_all):
        if theirs is not None:
            theirs = theirs.replace(*FLASHER_ERROR_7)
        assert ours == theirs, buffer.hex()


def test_a_flasher_status_is_short_enough_for_home_assistant(quirk):
    """Home Assistant refuses a state over 255 characters: a longer text is cut, with an
    ellipsis; a shorter one is as it is."""
    longest = max(statuses(), key=lambda b: len(quirk["flasher_status_text"](b) or ""))
    text = quirk["flasher_status_text"](longest)
    assert len(text) > 255
    assert quirk["flasher_status"](longest) == text[:254] + "…"
    short = bytes([2, 3, 3, 4, 2]) + bytes(42)
    assert quirk["flasher_status"](short) == quirk["flasher_status_text"](short)
    assert quirk["flasher_status"](b"") is None


def test_the_seconds_round_as_javascript(quirk):
    """toFixed(1) rounds the binary value half up: 0.25 to 0.3, 1.15 (1.1499..) to 1.1, 2.05
    (2.0499..) to 2.0 (node's own answers)."""
    assert [quirk["seconds_text"](ms) for ms in (0, 250, 1150, 1250, 2050, 65535)] == \
        ["0.0", "0.3", "1.1", "1.3", "2.0", "65.5"]


def healths() -> list[bytes]:
    out = [b"", bytes(16), bytes([2]) + bytes(20)]
    rng = random.Random(48)
    for reset in range(256):
        b = bytearray([1]) + bytearray(rng.randrange(256) for _ in range(20))
        b[13] = reset
        out.append(bytes(b))
    for temperature in (-32768, -40, -1, 0, 31, 125):
        b = bytearray([1]) + bytearray(20)
        b[15:17] = temperature.to_bytes(2, "little", signed=True)
        out.append(bytes(b))
    for flags in (0, 2, 0xFD, 0xFF):
        b = bytearray([1]) + bytearray(16)
        b[14] = flags
        out.append(bytes(b))
    return out


def test_the_health_report_reads_as_in_zigbee2mqtt(quirk, tmp_path):
    buffers = healths()
    data = tmp_path / "healths.json"
    data.write_text(json.dumps([b.hex() for b in buffers]))
    theirs = json.loads(run_node(f"""
const x = c.romasku.mcuHealth();
const out = JSON.parse(require("fs").readFileSync({json.dumps(str(data))}, "utf8")).map((hex) =>
    x.fromZigbee[0].convert({{}}, {{endpoint: {{ID: 1}}, data: {{[0xff48]: Buffer.from(hex, "hex")}}}},
                            () => {{}}, {{open_dimmer_settings: "show"}}) ?? null);
console.log(JSON.stringify(out));
"""))
    keys = {"uptime": "mcu_uptime", "zero_cross_losses": "mcu_zero_cross_losses",
            "uart_rx_losses": "mcu_uart_rx_losses", "reset_cause": "mcu_reset_cause",
            "settings_ring_moved": "mcu_settings_ring_moved", "temperature": "mcu_temperature"}
    for buffer, z2m in zip(buffers, theirs):
        ours = quirk["mcu_health"](buffer)
        assert (None if ours is None else {keys[k]: v for k, v in ours.items()}) == z2m, buffer.hex()
        for key in keys:
            assert quirk["mcu_health_reading"](key)(buffer) == (None if ours is None else ours[key])


VERSIONS = ["", "0.0.0", "0.0.0 own", "1.0.7", "2.2.8", "2.2.8 own", "2.10.14 own", "10.0.0", "2.2", "x.y.z",
            "2.2.8 own ", " 2.2.8", "1.0.7 own"]


def test_the_version_reads_as_in_zigbee2mqtt(quirk):
    theirs = json.loads(run_node(f"""
console.log(JSON.stringify({json.dumps(VERSIONS)}.map((v) => (c.realMcuVersion(v) ? c.shownMcuVersion(v) : null))));
"""))
    assert [quirk["shown_mcu_version"](v) for v in VERSIONS] == theirs


# Messages as the module sends them (0xff12 the version, 0xff50 the flasher's status), one
# story each: what mcu_firmware shows after every message.
def status(state: int, job: int = 5) -> str:
    return (bytes([2, state, job]) + bytes(44)).hex()


STORIES = [
    [{0xff12: "1.0.7"}],
    [{0xff12: "2.2.8 own"}],
    [{0xff12: ""}, {0xff12: "2.2.8 own"}, {0xff12: ""}, {0xff12: "2.2.8"}, {0xff12: "1.0.7"}],
    [{0xff12: "2.2.8"}],
    [{0xff12: "1.0.7"}, {0xff50: status(5)}, {0xff50: status(1)}, {0xff50: status(3)}, {0xff12: "1.0.7"},
     {0xff50: status(2)}, {0xff12: ""}, {0xff12: "2.2.8 own"}],
    [{0xff50: status(5)}, {0xff50: status(1)}, {0xff12: "2.2.8 own"}],
    [{0xff50: status(1, job=2)}, {0xff12: "1.0.7"}, {0xff50: status(3, job=3)}],
]


@pytest.mark.parametrize("story", range(len(STORIES)))
def test_the_firmware_name_follows_the_messages_as_in_zigbee2mqtt(quirk, story):
    """The converter keeps what it needs in device.meta (the last real version, an install's
    note); the quirk keeps the attributes' last values and what it showed. Both show the same
    after every message."""
    messages = STORIES[story]
    theirs = json.loads(run_node(f"""
const meta = c.romasku.mcuVersionMeta().fromZigbee[0];
const fw = c.romasku.mcuFirmware().fromZigbee[0];
const device = {{meta: {{}}, save() {{}}}};
let shown = null;
const out = [];
for (const m of {json.dumps([{str(k): v for k, v in m.items()} for m in messages])}) {{
    const data = {{}};
    if (m["65298"] !== undefined) data[0xff12] = m["65298"];
    if (m["65360"] !== undefined) data[0xff50] = Buffer.from(m["65360"], "hex");
    const msg = {{device, endpoint: {{ID: 1}}, data}};
    meta.convert({{}}, msg);
    const r = fw.convert({{}}, msg);
    if (r && r.mcu_firmware !== undefined) shown = r.mcu_firmware;
    out.push(shown);
}}
console.log(JSON.stringify(out));
"""))
    version = flasher = shown = None
    ours = []
    for message in messages:
        version = message.get(0xff12, version)
        flasher = bytes.fromhex(message[0xff50]) if 0xff50 in message else flasher
        firmware = quirk["mcu_firmware"](version, flasher, shown)
        if firmware is not None:
            shown = firmware
        ours.append(shown)
    assert ours == [None if text is None else text.replace(*INSTALL_FAILED) for text in theirs]


def test_the_build_shows_only_when_there_is_one(quirk):
    assert [quirk["mcu_build"](v) for v in (0, 1, 1300, 65535)] == [None, 1, 1300, 65535]
