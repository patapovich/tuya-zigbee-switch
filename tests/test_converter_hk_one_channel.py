"""The converter for the one-channel TS110E names (device_db `hk_channels: 1`, EXPERIMENTAL:
docs/ts110e.md "One-channel names"): their stock definitions get OTA for exactly their three
names (the conversion is offered by the experimental index only), and the converted module has a
definition of its own: one light, the channel's settings, no follow, a three-pin HK token."""
import json

from generated_converter import run_node

ONE = "k1msuvg6;TS110E-HK-1CH;DM1;WB1B7;Y9600;HKB4C3C2;"
DEF = """
const def = definitions.find((d) => d.extend && (d.zigbeeModel ?? []).includes("TS110E-HK-1CH"));
"""


def test_the_stock_definitions_get_ota_for_the_three_names_only():
    out = json.loads(run_node("""
const pick = (model) => definitions.filter((d) => d.model === model && !d.extend)
    .map((d) => ({vendor: d.vendor, ota: d.ota, exposes: d.exposes, zigbeeModel: d.zigbeeModel ?? null,
                  names: d.fingerprint.map((f) => [f.modelID, f.manufacturerName])}));
console.log(JSON.stringify({g1: pick("TS110E_1gang_1"), g2: pick("TS110E_1gang_2")}));
"""))
    # not the definitions' other names (_TZ3210_yyyyyyyy, _TZ3210_zzzzzzzz: other boards);
    # _TZ3210_ngqk6jia is the one-channel klt board's (test_converter_hk_klt.py)
    assert out["g1"] == [{"vendor": "Tuya", "ota": True, "exposes": ["stock exposes 1g1"], "zigbeeModel": None,
                          "names": [["TS110E", "_TZ3210_cyuyd5az"], ["TS110E", "_TZ3210_zxbtub8r"]]}]
    assert out["g2"] == [{"vendor": "Tuya", "ota": True, "exposes": ["stock exposes 1g2"], "zigbeeModel": None,
                          "names": [["TS110E", "_TZ3210_k1msuvg6"], ["TS110E", "_TZ3210_ngqk6jia"]]}]


SET = DEF + """
const model = {endpoint: () => ({dimmer: 1})};
const dev = h.device();
dev.getEndpoint(1).clusters.genBasic.attributes[0xff12] = "1.0.0";
const tzs = def.extend.flatMap((x) => x.toZigbee ?? []);
const set = async (key, value) => {
    h.log.length = 0;
    const t = tzs.filter((x) => x.convertSet).find((x) => x.key?.includes(key));
    const r = await t.convertSet(dev.getEndpoint(1), key, value, {device: dev, mapped: model, options: {}});
    return [h.log.filter((l) => l[0] === "write").map((l) => [l[1], l[2], l[3]]), r?.state ?? null];
};
const exposes = def.extend.filter((x) => !x.fake).flatMap((x) => x.exposes ?? [])
    .flatMap((x) => (typeof x === "function" ? x(dev, {}) : [x]));
"""


def test_the_converted_module_has_one_definition_of_its_own():
    out = json.loads(run_node(SET + """
const mine = definitions.filter((d) => d.extend && (d.zigbeeModel ?? []).includes("TS110E-HK-1CH"));
const two = definitions.filter((d) => d.extend && (d.zigbeeModel ?? []).includes("TS110E-ZH-Z06"));
const ext = h.fakeExtends(def);
console.log(JSON.stringify({
    mine: mine.map((d) => [d.vendor, d.model, d.zigbeeModel, d.description]),
    two: two.map((d) => [d.vendor, d.model]),
    endpoints: ext.find((x) => x.fake === "deviceEndpoints").args.endpoints,
    light: ext.find((x) => x.fake === "light").args.endpointNames,
    fakes: ext.filter((x) => x.args?.name).map((x) => x.args.name),
    names: exposes.map((x) => `${x.name}_${x.endpoint ?? "-"}`),
    tzEndpoints: [...new Set(tzs.flatMap((t) => t.endpoints ?? []))],
}));
"""))
    assert out["mine"] == [["Tuya-custom", "TS110E_1gang_2", ["TS110E-HK-1CH"],
                            "Custom dimmer (https://github.com/romasku/tuya-zigbee-switch)"]]
    assert out["two"] == [["Tuya-custom", "TS110E_2gang_2"]]          # the tested board's: as before
    assert out["endpoints"] == {"dimmer": 1} and out["light"] == ["dimmer"]
    assert out["tzEndpoints"] == ["dimmer"]
    for name in ("min_level", "max_level", "on_level", "switch_type", "device_config"):
        assert name in out["fakes"], name
    names = out["names"]
    # every setting a channel of the two-channel board has (test_converter_hk_dimmer.HK_SETTINGS)
    for name in ("mcu_ramp", "fade_on_time", "fade_off_time", "hold_time", "dimming_curve", "custom_curve",
                 "fade_off_slow_zone", "hold_slow_zone", "countdown", "switch_mode", "fast_press",
                 "current_level_startup", "start_boost", "start_boost_level", "start_boost_fade",
                 "lamp_compensation", "long_press_from_off", "double_tap_full", "execute_if_off",
                 "on_level_local", "brightness_fade_time", "remote_hold_like_wall_switch", "remote_double_tap",
                 "bind_mode", "double_press_action", "triple_press_action", "power_on_behavior"):
        assert f"{name}_dimmer" in names, name
    assert "action_-" in names                                         # the wall switch's gestures
    # one channel: nothing follows another channel's wall switch
    assert not [n for n in names + out["fakes"] if "follow" in n]
    assert not [n for n in names if n.endswith(("_l1", "_l2"))]


def test_its_settings_are_channel_1s_attributes():
    """The settings' 0xff30.. in steps of 2, the slow zones 0xff3c / 0xff3e (and the custom
    curve 0xff3a): where the two-channel board has L1's. None of L2's."""
    out = json.loads(run_node(SET + """
(async () => console.log(JSON.stringify([
    await set("mcu_ramp", 1), await set("fade_on_time", 1.5), await set("fade_off_time", 2),
    await set("hold_time", 4), await set("dimming_curve", "linear"),
    await set("fade_off_slow_zone", 30), await set("hold_slow_zone", 20),
])))();
"""))
    def w(attr, value, kind=0x23):
        return [[1, "genBasic", {str(attr): {"value": value, "type": kind}}]]
    assert out == [
        [w(0xFF30, 1), {"mcu_ramp": 1}],
        [w(0xFF32, 1500), {"fade_on_time": 1.5}],
        [w(0xFF34, 2000), {"fade_off_time": 2}],
        [w(0xFF36, 4000), {"hold_time": 4}],
        [w(0xFF38, 0, 0x30), {"dimming_curve": "linear"}],
        [w(0xFF3C, 30), {"fade_off_slow_zone": 30}],
        [w(0xFF3E, 20), {"hold_slow_zone": 20}],
    ]
    text = run_node(DEF + "console.log(def.configure.toString());")
    assert "[0xff30, 0xff32, 0xff34, 0xff36, 0xff38], [0xff3a], [0xff3c, 0xff3e]]" in text
    for absent in ("0xff31", "0xff3b", "0xff3d", "0xff3f"):
        assert absent not in text, absent
    assert "device.getEndpoint(2)" in text and "device.getEndpoint(4)" not in text    # the wall switch's


def test_its_device_config_takes_the_three_pin_hk_token_only():
    """A wrong pin guess is corrected here after the conversion (S1, the button, the LED). The
    two-channel board's token (four pins) is refused: this build does not take it, and the light
    would stop working. The two-channel definition keeps its own rule."""
    out = json.loads(run_node(DEF + """
const two = definitions.find((d) => d.extend && (d.zigbeeModel ?? []).includes("TS110E-ZH-Z06"));
const cfg = (d) => d.extend.find((x) => x.fake === "text" && x.args.name === "device_config").args;
const check = (d, v) => { try { cfg(d).validate(v); return "ok"; } catch (e) { return e.message; } };
const one = "k1msuvg6;TS110E-HK-1CH;DM1;WB1B7;Y9600;";
console.log(JSON.stringify({
    keep: check(def, one + "HKB4C3C2;"),
    moved: check(def, one + "HKC0C3C2;"),
    four: check(def, one + "HKB4C0C3C2;"),
    short: check(def, one + "HKB4C3;"),
    without: check(def, one),
    badpin: check(def, one + "HKB4C3Z9;"),
    description: cfg(def).description,
    twoOwn: check(two, "3mpwqzuu;TS110E-ZH-Z06;DM2;WB1B7;Y9600;HKB4C0C3C2;"),
    twoThree: check(two, "3mpwqzuu;TS110E-ZH-Z06;DM2;WB1B7;Y9600;HKB4C3C2;"),
    twoWithout: check(two, "3mpwqzuu;TS110E-ZH-Z06;DM2;WB1B7;Y9600;"),
}));
"""))
    assert out["keep"] == "ok" and out["moved"] == "ok"
    for bad in ("four", "short"):
        assert "one-channel board uses HK<s1><button><led>, e.g. HKB4C3C2" in out[bad], out[bad]
    assert "Keep the HK token (e.g. HKB4C3C2)" in out["without"]
    assert "Pin Z9 is invalid" in out["badpin"]
    assert "Keep its HK token" in out["description"]
    assert out["twoOwn"] == "ok"
    assert "Use HK<s1><s2><button><led>, e.g. HKB4C0C3C2" in out["twoThree"]
    assert "Keep the HK token (e.g. HKB4C0C3C2)" in out["twoWithout"]


def test_the_board_is_in_the_db_as_these_tests_take_it():
    from pathlib import Path

    import yaml
    db = yaml.safe_load((Path(__file__).resolve().parent.parent / "device_db.yaml").read_text())
    boards = {n: b for n, b in db.items() if isinstance(b, dict) and b.get("hk_channels") and not b.get("hk_frame")}
    assert {b["stock_manufacturer_name"]: b["stock_converter_model"] for b in boards.values()} == {
        "_TZ3210_k1msuvg6": "TS110E_1gang_2", "_TZ3210_cyuyd5az": "TS110E_1gang_1",
        "_TZ3210_zxbtub8r": "TS110E_1gang_1"}
    assert {b["config_str"] for b in boards.values()} == {ONE}
    assert {b.get("stock_converter_manufacturer") for b in boards.values()} == {"Tuya"}
