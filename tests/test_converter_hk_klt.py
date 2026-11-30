"""The converter for the two names of the klt TS110E line (device_db `hk_frame: klt`, EXPERIMENTAL:
docs/ts110e.md "klt names"): their stock definitions get OTA for these names too (the conversion
is offered by the experimental index only), and each converted module has a definition of its
own: the tested board's face with two channels, the one-channel board's with one. The dimming
MCU of these boards has not been seen, so nothing names the tested board's chip."""
import json
from pathlib import Path

import yaml

from generated_converter import run_node

KLT2 = "pagajpog;TS110E-KLT-2CH;DM2;WB1B7;Y9600;HKB5B4C2C3;"
KLT1 = "ngqk6jia;TS110E-KLT-1CH;DM1;WB1B7;Y9600;HKB5C2C3;"
DEFS = """
const byModel = (m) => definitions.filter((d) => d.extend && (d.zigbeeModel ?? []).includes(m));
const klt2 = byModel("TS110E-KLT-2CH")[0], klt1 = byModel("TS110E-KLT-1CH")[0];
const ref2 = byModel("TS110E-ZH-Z06")[0], ref1 = byModel("TS110E-HK-1CH")[0];
const names = (d) => {
    const dev = h.device();
    return d.extend.filter((x) => !x.fake).flatMap((x) => x.exposes ?? [])
        .flatMap((x) => (typeof x === "function" ? x(dev, {}) : [x])).map((x) => `${x.name}_${x.endpoint ?? "-"}`);
};
const fakes = (d) => h.fakeExtends(d).map((x) => [x.fake, x.args?.name ?? null, x.args?.endpointName ?? null]);
"""


def test_the_boards_are_in_the_db_as_these_tests_take_them():
    db = yaml.safe_load((Path(__file__).resolve().parent.parent / "device_db.yaml").read_text())
    boards = [b for b in db.values() if isinstance(b, dict) and b.get("hk_frame")]
    assert [(b["stock_manufacturer_name"], b["stock_converter_model"], b["config_str"], b.get("hk_channels"), b["hk_frame"])
            for b in boards] == [("_TZ3210_pagajpog", "TS110E_2gang_2", KLT2, None, "klt"),
                                 ("_TZ3210_ngqk6jia", "TS110E_1gang_2", KLT1, 1, "klt")]
    assert {b.get("stock_converter_manufacturer") for b in boards} == {"Tuya"}
    # the settings' DPs and attributes: the tested board's (two channels), the one-channel board's
    two, one = db["MODULE_TUYA_TS110E_3MPWQZUU"], db["MODULE_TUYA_TS110E_1CH_K1MSUVG6"]
    brief = lambda b: [(r["dp"], r["type"], r["attr"], r["name"], r["dimmer"]) for r in b["dp_attributes"]]
    assert brief(boards[0]) == brief(two) and brief(boards[1]) == brief(one)


def test_the_stock_definitions_get_ota_for_the_klt_names_too():
    out = json.loads(run_node("""
const pick = (model) => definitions.filter((d) => d.model === model && !d.extend)
    .map((d) => ({vendor: d.vendor, ota: d.ota, exposes: d.exposes, zigbeeModel: d.zigbeeModel ?? null,
                  names: d.fingerprint.map((f) => f.manufacturerName)}));
console.log(JSON.stringify({g2: pick("TS110E_2gang_2"), g1: pick("TS110E_1gang_2")}));
"""))
    # not the stock definitions' other names (_TZ3210_vfwhhldz, _TZ3210_zzzzzzzz: no board here)
    assert out["g2"] == [{"vendor": "Tuya", "ota": True, "exposes": ["stock exposes"], "zigbeeModel": None,
                          "names": ["_TZ3210_3mpwqzuu", "_TZ3210_jl1jvahv", "_TZ3210_pagajpog"]}]
    assert out["g1"] == [{"vendor": "Tuya", "ota": True, "exposes": ["stock exposes 1g2"], "zigbeeModel": None,
                          "names": ["_TZ3210_k1msuvg6", "_TZ3210_ngqk6jia"]}]


def test_each_converted_module_has_one_definition_with_its_reference_boards_face():
    out = json.loads(run_node(DEFS + """
console.log(JSON.stringify({
    count: [byModel("TS110E-KLT-2CH").length, byModel("TS110E-KLT-1CH").length],
    ids: [klt2, klt1].map((d) => [d.vendor, d.model, d.zigbeeModel, d.description, d.ota]),
    same2: JSON.stringify(names(klt2)) === JSON.stringify(names(ref2)),
    same1: JSON.stringify(names(klt1)) === JSON.stringify(names(ref1)),
    fakes2: JSON.stringify(fakes(klt2)) === JSON.stringify(fakes(ref2)),
    fakes1: JSON.stringify(fakes(klt1)) === JSON.stringify(fakes(ref1)),
    n: [names(klt2).length, names(klt1).length],
    endpoints: [klt2, klt1].map((d) => h.fakeExtends(d).find((x) => x.fake === "deviceEndpoints").args.endpoints),
    configure: [klt2, klt1, ref2, ref1].map((d) => d.configure.toString()),
}));
"""))
    assert out["count"] == [1, 1]
    assert out["ids"] == [
        ["Tuya-custom", "TS110E_2gang_2", ["TS110E-KLT-2CH"], "Custom dimmer (https://github.com/romasku/tuya-zigbee-switch)", True],
        ["Tuya-custom", "TS110E_1gang_2", ["TS110E-KLT-1CH"], "Custom dimmer (https://github.com/romasku/tuya-zigbee-switch)", True]]
    # every exposed setting and every extend of the board it is built as, in the same order
    assert out["same2"] and out["same1"] and out["fakes2"] and out["fakes1"]
    assert out["n"][0] > out["n"][1] > 30
    assert out["endpoints"] == [{"l1": 1, "l2": 2}, {"dimmer": 1}]
    assert out["configure"][0] == out["configure"][2] and out["configure"][1] == out["configure"][3]


def test_their_device_config_keeps_the_hk_token_with_the_boards_pins():
    out = json.loads(run_node(DEFS + """
const cfg = (d) => d.extend.find((x) => x.fake === "text" && x.args.name === "device_config").args;
const check = (d, v) => { try { cfg(d).validate(v); return "ok"; } catch (e) { return e.message; } };
const two = "pagajpog;TS110E-KLT-2CH;DM2;WB1B7;Y9600;", one = "ngqk6jia;TS110E-KLT-1CH;DM1;WB1B7;Y9600;";
console.log(JSON.stringify({
    two: check(klt2, two + "HKB5B4C2C3;"), twoSwapped: check(klt2, two + "HKB4B5C2C3;"),
    twoThree: check(klt2, two + "HKB5C2C3;"), twoWithout: check(klt2, two),
    one: check(klt1, one + "HKB5C2C3;"), oneMoved: check(klt1, one + "HKB4C2C3;"),
    oneFour: check(klt1, one + "HKB5B4C2C3;"), oneWithout: check(klt1, one),
}));
"""))
    assert out["two"] == "ok" and out["twoSwapped"] == "ok"
    assert "Use HK<s1><s2><button><led>" in out["twoThree"] and "Keep the HK token" in out["twoWithout"]
    assert out["one"] == "ok" and out["oneMoved"] == "ok"
    assert "one-channel board uses HK<s1><button><led>" in out["oneFour"] and "Keep the HK token" in out["oneWithout"]


def test_the_mcu_version_text_names_no_chip_on_the_klt_boards():
    """The tested board's dimming MCU is an HK32F030M; what a klt board has is not known."""
    out = json.loads(run_node(DEFS + """
const text = (d) => h.fakeExtends(d).find((x) => x.fake === "text" && x.args.name === "mcu_version").args.description;
console.log(JSON.stringify([klt2, klt1, ref2, ref1].map(text)));
"""))
    for klt in out[:2]:
        assert "virtual MCU" in klt and "The dimming MCU runs its factory firmware" in klt and "HK32" not in klt
    for ref in out[2:]:
        assert "The dimming MCU (HK32F030M) runs its factory firmware" in ref
