"""The flash size check before the update to 1.2.0, as a field of the device's page.

The 1.2.0 builds of the AVATTO ZDMS16 boards use a flash layout that needs a Zigbee module
with 1 MB of flash; on a 512 KB module that firmware hangs at its first start-up. The module
tells its flash chip's size in Basic 0xff55 (from build 1.1.3-d903f5ea), which is an attribute
Zigbee2MQTT has no name for: its Dev console cannot read it, and an MQTT message by hand is
not something to ask of a user. So the converter shows it as flash_size: read when
Zigbee2MQTT starts with the new converter file, at an announce, at configure and with the
refresh button, and shown only while the module's build is before 1.2.0.
"""

import json
import re
from pathlib import Path

from generated_converter import run_node

ROOT = Path(__file__).resolve().parent.parent

OLD = "1.1.3-d903f5ea"         # a build with the update to 1.2.0 ahead, which has the attribute

ZDMS = """
const def = definitions.find((d) => d.model === "ZDMS16-2");
const model = {endpoint: () => ({l1: 1, l2: 2})};
const flash = def.extend.find((x) => x.toZigbee?.some((t) => t.key?.includes("flash_size")));
const exposes = (dev) => def.extend.filter((x) => !x.fake).flatMap((x) => x.exposes ?? [])
    .flatMap((x) => (typeof x === "function" ? x(dev, {}) : [x])).filter((x) => x.name === "flash_size");
const fz = (dev, data, ep = 1) => flash.fromZigbee[0].convert(model, {device: dev, endpoint: {ID: ep}, data}) ?? null;
const reads = () => h.log.filter((l) => l[0] === "read").map((l) => `${l[1]}:${l[2]}:${l[3].join("+")}`);
const tick = () => new Promise((resolve) => setImmediate(resolve));
"""


def node(script: str, z2m_v1: bool = False):
    return json.loads(run_node(ZDMS + script, z2m_v1))


def test_the_field_is_there_while_the_build_is_before_1_2_0():
    """Also for a build Zigbee2MQTT does not know (the check must not go missing); not on the
    transition build (1.2.0-ebfc1d3d: the move is done by then) or on any later one."""
    out = node("""
const builds = ["1.1.3-d903f5ea", "1.1.3-d983b68a", "1.1.2-0a0a0a0a", "0.9.0-0a0a0a0a", null, "", "?",
                "1.2.0-ebfc1d3d", "1.2.0-7005a5d0", "1.2.1-0a0a0a0a", "1.10.0-0a0a0a0a", "2.0.0-0a0a0a0a"];
console.log(JSON.stringify({
    shown: builds.map((build) => exposes(h.device({build})).length),
    dummy: exposes({isDummyDevice: true}).length,
    expose: exposes(h.device({build: "1.1.3-d903f5ea"}))[0],
}));
""")
    assert out["shown"] == [1, 1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 0]
    assert out["dummy"] == 1
    expose = out["expose"]
    assert (expose["type"], expose["label"], expose["category"]) == ("text", "Flash size", "diagnostic")
    assert "needs 1 MB" in expose["description"] and "With 512 KB do not update" in expose["description"]


def test_the_size_comes_in_words_from_the_modules_answer():
    """The third byte of the answer (both formats of the attribute: 1 in the builds the check
    is for, 2 later), from endpoint 1 only; a size under 1 MB comes with the verdict (the field
    is the check); an answer too short for it says nothing; nothing is published for a module
    on a current build (it has no such field)."""
    out = node(f"""
const old = h.device({{build: "{OLD}"}});
console.log(JSON.stringify([
    fz(old, {{[0xff55]: [1, 0, 20, 0, 0, 1, 11, 0x34, 0x12, 0, 0, 1, 2, 3, 4, 5, 6, 7, 8]}}),
    fz(old, {{[0xff55]: Buffer.from([1, 0, 19, 0, 0])}}),
    fz(old, {{[0xff55]: [2, 5, 21, 0, 7]}}),
    fz(old, {{[0xff55]: [1, 0, 0]}}),
    fz(old, {{[0xff55]: [1, 0, 20]}}, 2),
    fz(old, {{[0xff55]: [1, 0]}}),
    fz(old, {{[0xff5d]: 1}}),
    fz(h.device(), {{[0xff55]: [2, 0, 20, 0, 0]}}),
    fz(h.device({{build: null}}), {{[0xff55]: [1, 0, 20]}}),
]));
""")
    assert out == [{"flash_size": "1 MB"}, {"flash_size": "512 KB: do not update to 1.2.0"}, {"flash_size": "2 MB"},
                   {"flash_size": "unknown (code 0)"}, None, None, None, None, {"flash_size": "1 MB"}]


def test_the_third_byte_is_the_flash_capacity_in_the_firmware():
    """stock_nv_diag_t (src/zigbee/stock_nv.h): after the octet string's length byte come the
    format, the result and the flash capacity code, 0x14 for 1 MB and 0x13 for 512 KB."""
    header = (ROOT / "src" / "zigbee" / "stock_nv.h").read_text()
    struct = header[header.index("typedef struct __attribute__((packed)) {\n    uint8_t len;"):]
    struct = struct[:struct.index("} stock_nv_diag_t;")]
    fields = re.findall(r"^\s+uint\d+_t\s+(\w+)", struct, re.M)
    assert fields[:4] == ["len", "format", "result", "flash_cap"]
    assert "0x13 = 512 KB, 0x14 = 1 MB" in struct


def test_the_refresh_button_reads_it():
    out = node(f"""
(async () => {{
    const dev = h.device({{build: "{OLD}"}});
    h.log.length = 0;
    await flash.toZigbee[0].convertGet(dev.getEndpoint(2), "flash_size", {{device: dev}});
    console.log(JSON.stringify({{reads: reads(), access: exposes(dev)[0].access}}));
}})();
""")
    assert out["reads"] == ["1:genBasic:65365"]             # endpoint 1's, whatever endpoint asks
    assert out["access"] & 0b101 == 0b101                   # state + get: the page's refresh button


def test_it_is_read_when_zigbee2mqtt_starts_and_when_the_module_announces_itself():
    """With the new converter file and a restart the page shows the size: no read by hand.
    Both onEvent signatures (Zigbee2MQTT 2.x: an event, 1.x: type, data, device). Not on a
    current build, and not at other events; the announce still reads OnLevel on both
    channels."""
    for v1 in (False, True):
        out = node(f"""
const call = (type, dev) => {json.dumps(v1)} ? def.onEvent(type, {{}}, dev) : def.onEvent({{type, data: {{device: dev}}}});
const at = async (type, build) => {{
    const dev = h.device({{build}});
    h.log.length = 0;
    await call(type, dev);
    await tick();
    return reads();
}};
(async () => console.log(JSON.stringify({{
    start: await at("start", "{OLD}"),
    announce: await at("deviceAnnounce", "{OLD}"),
    stop: await at("stop", "{OLD}"),
    current: [await at("start", "1.2.0-7005a5d0"), await at("deviceAnnounce", "1.2.0-7005a5d0")],
}})))();
""", v1)
        assert out["start"] == ["1:genBasic:65365"], v1
        assert sorted(out["announce"]) == ["1:genBasic:65365", "1:genLevelCtrl:onLevel", "2:genLevelCtrl:onLevel"]
        assert out["stop"] == []
        assert out["current"] == [[], ["1:genLevelCtrl:onLevel", "2:genLevelCtrl:onLevel"]]


def test_a_module_that_does_not_answer_does_not_hold_zigbee2mqtts_start():
    """Zigbee2MQTT calls the devices' onEvent one after another at its start: the read is not
    waited for (an offline module would cost a read's timeout each), and its failure (a build
    before 1.1.3-d903f5ea has no such attribute) is nobody's error."""
    out = node(f"""
(async () => {{
    const results = [];
    for (const answer of [() => new Promise(() => {{}}), () => Promise.reject(new Error("UNSUPPORTED_ATTRIBUTE")),
                          () => {{ throw new Error("no endpoint"); }}]) {{
        const dev = h.device({{build: "{OLD}"}});
        dev.getEndpoint(1).read = answer;
        let rejected = null;
        process.once("unhandledRejection", (error) => {{ rejected = String(error); }});
        await def.onEvent({{type: "start", data: {{device: dev}}}});
        await tick();
        results.push(rejected);
    }}
    console.log(JSON.stringify(results));
}})();
""")
    assert out == [None, None, None]


def test_configure_reads_it_once_on_a_build_before_1_2_0():
    """From a module that answered; a read that fails (a build without the attribute) does not
    stop configure; a current build is not asked."""
    out = node(f"""
const configure = async (build, versions, failing = false) => {{
    const dev = h.device({{versions, build}});
    if (failing) {{
        const read = dev.getEndpoint(1).read;
        dev.getEndpoint(1).read = async (cluster, attrs, ...rest) => {{
            if (cluster === "genBasic" && attrs.includes(0xff55)) {{
                h.log.push(["read", 1, cluster, attrs]);
                throw new Error("UNSUPPORTED_ATTRIBUTE");
            }}
            return read(cluster, attrs, ...rest);
        }};
    }}
    h.log.length = 0;
    await def.configure(dev, {{ID: 1}}, def);
    const all = h.log.filter((l) => l[0] === "read");
    return [all.filter((l) => l[2] === "genBasic" && l[3][0] === 0xff55).length, all.filter((l) => l[2] !== "genBasic").length];
}};
(async () => console.log(JSON.stringify({{
    old: await configure("{OLD}", ["1.0.7"]),
    oldOpenDimmer: await configure("{OLD}", ["2.2.8 own"]),
    failing: await configure("{OLD}", ["1.0.7"], true),
    offline: await configure("{OLD}", [new Error("timeout")]),
    current: await configure("1.2.0-7005a5d0", ["1.0.7"]),
}})))();
""")
    assert out["old"][0] == 1 and out["oldOpenDimmer"][0] == 1
    assert out["failing"] == [1, out["old"][1]] and out["old"][1] > 0      # the dimmers' reads all done
    assert out["offline"][0] == 0
    assert out["current"] == [0, out["old"][1]]


def test_the_boards_that_have_the_update_ahead_have_it_and_the_ts110e_does_not():
    """The AVATTO ZDMS16 boards (the ones with a dimming MCU image, whose builds before 1.2.0
    used the 512 KB layout); the TS110E's builds began with the 1 MB layout."""
    out = json.loads(run_node("""
const has = (d) => (d.extend ?? []).some((x) => x.toZigbee?.some((t) => t.key?.includes("flash_size")));
const flasher = (d) => (d.extend ?? []).some((x) => x.toZigbee?.some((t) => t.key?.includes("mcu_flasher")));
console.log(JSON.stringify(definitions.filter((d) => d.extend).map((d) => [d.model, has(d), flasher(d)])));
"""))
    with_it = {model for model, has, _ in out if has}
    assert with_it and all(model.startswith("ZDMS16") for model in with_it)
    assert [model for model, has, flasher in out if has != flasher] == []
    assert not any(has for model, has, _ in out if model.startswith("TS110E"))
