"""The conversion of a stock AVATTO ZDMS16-2 with the fork's converter alone: the stock
definition gets OTA for the fork's boards' stock manufacturer names (so Zigbee2MQTT offers the
-from_tuya image without tuya_with_ota.js), and configure interviews the converted module first
when Zigbee2MQTT still holds the stock firmware's endpoints."""
import json

from generated_converter import run_node

STOCK = """
const stock = definitions.filter((d) => d.model === "ZDMS16-2" && d.description === "Zigbee Module 2 channels Dimmer");
"""


def test_the_stock_module_gets_ota_for_the_boards_stock_names_only():
    out = json.loads(run_node(STOCK + """
console.log(JSON.stringify(stock.map((d) => ({vendor: d.vendor, ota: d.ota, fingerprint: d.fingerprint,
    zigbeeModel: d.zigbeeModel ?? null, exposes: d.exposes, fromZigbee: d.fromZigbee}))));
"""))
    assert out == [{
        "vendor": "AVATTO", "ota": True, "zigbeeModel": None,
        # the five ZDMS16-2 boards (device_db stock_manufacturer_name); not the other dimmers
        # the stock definition matches
        "fingerprint": [{"modelID": "TS0601", "manufacturerName": "_TZE284_jtbgusdc"},
                        {"modelID": "TS0601", "manufacturerName": "_TZE204_jtbgusdc"},
                        {"modelID": "TS0601", "manufacturerName": "_TZE204_o9gyszw2"},
                        {"modelID": "TS0601", "manufacturerName": "_TZE204_fjms2pi9"},
                        {"modelID": "TS0601", "manufacturerName": "_TZE284_fjms2pi9"}],
        # everything else as the stock definition has it
        "exposes": ["stock exposes"], "fromZigbee": ["stock fz"],
    }]


def test_the_stock_ts110e_gets_ota_for_its_board_only():
    out = json.loads(run_node("""
const stock = definitions.filter((d) => d.model === "TS110E_2gang_2" && d.description === "2 channel dimmer");
console.log(JSON.stringify(stock.map((d) => ({vendor: d.vendor, ota: d.ota, fingerprint: d.fingerprint,
    zigbeeModel: d.zigbeeModel ?? null, exposes: d.exposes}))));
"""))
    assert out == [{
        "vendor": "Tuya", "ota": True, "zigbeeModel": None,
        # the boards' stock names only (device_db); not the other TS110E the stock definition
        # has. _TZ3210_jl1jvahv: an experimental board that zigbee-herdsman-converters has no
        # definition of, so this one stands in for it. _TZ3210_pagajpog: the two-channel klt
        # board (experimental, an image of its own: test_converter_hk_klt.py)
        "fingerprint": [{"modelID": "TS110E", "manufacturerName": "_TZ3210_3mpwqzuu"},
                        {"modelID": "TS110E", "manufacturerName": "_TZ3210_jl1jvahv"},
                        {"modelID": "TS110E", "manufacturerName": "_TZ3210_pagajpog"}],
        "exposes": ["stock exposes"],
    }]


def test_the_experimental_boards_get_ota_on_their_stock_definitions_and_no_definition_of_their_own():
    """The experimental TS110E names (device_db experimental: true): their stock definitions get
    OTA for their one name each (the conversion is offered by the experimental index only);
    converted, they report the tested board's names, so there is one converted definition."""
    out = json.loads(run_node("""
const pick = (model) => definitions.filter((d) => d.model === model && !d.extend)
    .map((d) => ({vendor: d.vendor, ota: d.ota, exposes: d.exposes, zigbeeModel: d.zigbeeModel ?? null,
                  names: d.fingerprint.map((f) => [f.modelID, f.manufacturerName])}));
console.log(JSON.stringify({
    g1: pick("TS110E_2gang_1"), qa: pick("QADZ2"),
    converted: definitions.filter((d) => d.extend && (d.zigbeeModel ?? []).includes("TS110E-ZH-Z06"))
        .map((d) => [d.vendor, d.model]),
}));
"""))
    assert out["g1"] == [{"vendor": "Tuya", "ota": True, "exposes": ["stock exposes g1"], "zigbeeModel": None,
                          "names": [["TS110E", "_TZ3210_wdexaypg"]]}]    # not the definition's other name
    assert out["qa"] == [{"vendor": "QA", "ota": True, "exposes": ["stock exposes qa"], "zigbeeModel": None,
                          "names": [["TS110E", "_TZ3210_tkkb1ym8"]]}]
    assert out["converted"] == [["Tuya-custom", "TS110E_2gang_2"]]


def test_the_stock_zdms16_1_gets_ota_for_its_own_names_only():
    """The 1-channel module (untested boards): its stock definition gets OTA for the six
    ZDMS16-1 names of device_db, never for a ZDMS16-2 name or the US wall dimmer
    (_TZE204_tgdnh7pw) that zigbee-herdsman-converters lists under the same model; the
    ZDMS16-2 names keep their own definition (the 2-channel image)."""
    out = json.loads(run_node("""
const stock1 = definitions.filter((d) => d.model === "ZDMS16-1" && d.description === "Zigbee Module 1 channel Dimmer");
const stock2 = definitions.filter((d) => d.model === "ZDMS16-2" && d.description === "Zigbee Module 2 channels Dimmer");
console.log(JSON.stringify({
    one: stock1.map((d) => ({vendor: d.vendor, ota: d.ota, zigbeeModel: d.zigbeeModel ?? null,
        names: d.fingerprint.map((f) => [f.modelID, f.manufacturerName]), exposes: d.exposes})),
    two: stock2.flatMap((d) => d.fingerprint.map((f) => f.manufacturerName)),
}));
"""))
    names = ["_TZE284_nqqylykc", "_TZE204_2cyb66xl", "_TZE204_5cuocqty", "_TZE204_huu3td85",
             "_TZE204_nqqylykc", "_TZE284_huu3td85"]
    assert out["one"] == [{"vendor": "AVATTO", "ota": True, "zigbeeModel": None,
                           "names": [["TS0601", n] for n in names], "exposes": ["stock exposes 1"]}]
    assert not set(names) & set(out["two"])


def test_the_converted_module_is_still_the_forks_definition():
    """The fork's own definition comes first: a converted module (modelID TS0601-ZDMS16-2)
    never matches the stock one."""
    out = json.loads(run_node(STOCK + """
const own = definitions.find((d) => d.model === "ZDMS16-2");
console.log(JSON.stringify({ownFirst: own !== stock[0], ownZigbeeModel: own.zigbeeModel,
    index: [definitions.indexOf(own), definitions.indexOf(stock[0])]}));
"""))
    assert out["ownFirst"] and "TS0601-ZDMS16-2" in out["ownZigbeeModel"]
    assert out["index"][0] < out["index"][1]


CONFIGURE_FRESH = """
const def = definitions.find((d) => d.model === "ZDMS16-2");
const run = async (missing) => {
    h.log.length = 0;
    const dev = h.device({versions: ["2.2.3 own"], missing});
    await def.configure(dev, {ID: 1}, console);
    const first = (kind) => h.log.findIndex((e) => e[0] === kind);
    return {interview: h.log.filter((e) => e[0] === "interview"), firstInterview: first("interview"),
            firstRead: first("read"), binds2: h.log.filter((e) => e[0] === "bind" && e[1] === 2).length};
};
"""


def test_configure_interviews_first_when_only_the_stock_endpoints_are_known():
    """Right after the conversion Zigbee2MQTT's database can still have endpoints 1 and 242:
    configure interviews the module before it reads or binds anything, then binds endpoint 2."""
    out = json.loads(run_node(CONFIGURE_FRESH + """
(async () => console.log(JSON.stringify(await run([2]))))();
"""))
    assert out["interview"] == [["interview", True]]
    assert out["firstInterview"] < out["firstRead"]
    assert out["binds2"] >= 1


def test_zdms16_2_configure_does_not_interview_a_build_without_the_wall_switch_endpoints():
    """ZDMS16-2 builds before the wall switch endpoints (3, 4) have the light endpoints 1 and 2
    only: the guard stays on endpoint 2, so their configure does not interview every time."""
    out = json.loads(run_node(CONFIGURE_FRESH + """
(async () => console.log(JSON.stringify(await run([3, 4]))))();
"""))
    assert out["interview"] == []


def test_zdms16_1_configure_interviews_first_when_only_the_stock_endpoints_are_known():
    """The ZDMS16-1's light is endpoint 1, which the stock module has too: the guard looks at
    endpoint 2 (the wall switch's, only the converted module has it)."""
    out = json.loads(run_node(CONFIGURE_FRESH.replace('d.model === "ZDMS16-2"', 'd.model === "ZDMS16-1"') + """
(async () => console.log(JSON.stringify([await run([2]), await run([])])))();
"""))
    stock, known = out
    assert stock["interview"] == [["interview", True]] and stock["firstInterview"] < stock["firstRead"]
    assert known["interview"] == []


def test_configure_does_not_interview_a_known_module():
    out = json.loads(run_node(CONFIGURE_FRESH + """
(async () => console.log(JSON.stringify(await run([]))))();
"""))
    assert out["interview"] == [] and out["binds2"] >= 1


CONFIGURE_TS110E = """
// the fork's TS110E definition (the stock one has the same model name: no extend)
const def = definitions.find((d) => d.extend && d.model === "TS110E_2gang_2");
const run = async (missing, interviewFails = false) => {
    h.log.length = 0;
    const dev = h.device({versions: ["1.0.0"], missing});
    if (interviewFails) dev.interview = async () => { h.log.push(["interview failed"]); throw new Error("timeout"); };
    await def.configure(dev, {ID: 1}, console);
    const first = (kind) => h.log.findIndex((e) => e[0] === kind);
    return {interview: h.log.filter((e) => e[0].startsWith("interview")), firstInterview: first("interview"),
            firstRead: first("read"), binds2: h.log.filter((e) => e[0] === "bind" && e[1] === 2).length};
};
"""


def test_the_ts110e_is_interviewed_first_when_its_wall_switch_endpoints_are_missing():
    """The stock TS110E has endpoints 1, 2 and 242: right after the conversion Zigbee2MQTT can
    still hold that record, which has no wall switch endpoints 3 / 4 (their Bind source) nor
    the new clusters. Configure interviews it first (the last wall switch endpoint, 4)."""
    out = json.loads(run_node(CONFIGURE_TS110E + """
(async () => console.log(JSON.stringify(await run([3, 4]))))();
"""))
    assert out["interview"] == [["interview", True]]
    assert out["firstInterview"] < out["firstRead"]
    assert out["binds2"] >= 1


def test_a_known_ts110e_is_not_interviewed():
    out = json.loads(run_node(CONFIGURE_TS110E + """
(async () => console.log(JSON.stringify(await run([]))))();
"""))
    assert out["interview"] == [] and out["binds2"] >= 1


def test_a_ts110e_interview_that_fails_does_not_stop_configure():
    out = json.loads(run_node(CONFIGURE_TS110E + """
(async () => console.log(JSON.stringify(await run([3, 4], true))))();
"""))
    assert out["interview"] == [["interview failed"]]
    assert out["binds2"] >= 1


def test_the_zdms16_2_guard_is_still_on_its_endpoint_2_only():
    """The ZDMS16-2's guard stays as it was: an older own build without the wall switch
    endpoints 3 / 4 is not interviewed at every configure."""
    out = json.loads(run_node(CONFIGURE_FRESH + """
(async () => console.log(JSON.stringify(await run([3, 4]))))();
"""))
    assert out["interview"] == []
