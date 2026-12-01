import argparse
from jinja2 import Environment, FileSystemLoader, select_autoescape
from pathlib import Path
import yaml

from db_twins import is_built


env = Environment(
    loader=FileSystemLoader("helper_scripts/templates"),
    autoescape=select_autoescape(),
    trim_blocks=True,
    lstrip_blocks=True,
)

def dimmer_settings(device):
    """What the quirk needs to know of a dimmer board for its settings: the kind of its dimming
    MCU and its datapoint attributes (Basic 0xffXX on endpoint 1), as the Zigbee2MQTT converter
    takes them from the db. None: no dimmer, or one with a factory MCU only (no settings beyond
    ZHA's own)."""
    channels = max((int(f[2:]) for f in device["config_str"].rstrip(";").split(";")[2:]
                    if f[:2] == "DM"), default=0)
    own_mcu, hk = bool(device.get("secondary_mcu_image")), bool(device.get("hk_dimmer"))
    if not channels or not (own_mcu or hk):
        return None
    datapoints = []
    for dp in device.get("dp_attributes") or []:
        if not dp.get("dimmer"):
            continue
        entry = {"attr": int("ff" + dp["attr"], 16), "name": dp["name"], "dimmer": dp["dimmer"]}
        if dp["type"] == "E":
            assert dp["name"] == "dimming_curve", dp       # the one list the quirk has an enum for
            entry["curve"] = dict(sorted(dp["values"].items(), key=lambda item: item[1]))
        elif dp["type"] == "V":
            # The attribute's own unit: a time in ms (the converter shows s), else as it is.
            divisor = dp.get("divisor") or 1
            entry.update(min=dp["min"], max=dp["max"],
                         step=round((dp.get("step") or 1 / divisor) * divisor),
                         unit={("s", 1000): "ms"}.get((dp.get("unit"), divisor), dp.get("unit")))
            assert divisor in (1, 1000) and (divisor == 1 or dp.get("unit") == "s"), dp
        else:
            raise ValueError(f"dimmer datapoint of type {dp['type']}: {dp['name']}")
        datapoints.append(entry)
    if hk:
        # The virtual MCU's slow zones: Basic attributes of the module itself, per channel
        # (0xff3c / 0xff3d the fade off's, 0xff3e / 0xff3f the hold's).
        for dimmer in range(1, channels + 1):
            for name, first in (("fade_off_slow_zone", 0xff3c), ("hold_slow_zone", 0xff3e)):
                datapoints.append({"attr": first + dimmer - 1, "name": name, "dimmer": dimmer,
                                   "min": 0, "max": 100, "step": 1, "unit": "%"})
    return {
        "hk": hk,                                         # the TS110E's virtual MCU
        # Bound remotes like the wall switch: the builds with room (src/telink/Makefile).
        "remote": hk or device.get("flash_map") == "1M",
        "bindings": bool(device.get("dimmer_only")),      # the wall switch's own endpoints
        # Open Dimmer's dimming MCU behind the module (the AVATTO ZDMS16): its readings, and
        # with the two-wire link in the config (SW<clk><dio>) the controls of mcu_flasher.
        "mcu": own_mcu,
        "flasher": own_mcu and any(f[:2] == "SW" for f in device["config_str"].rstrip(";").split(";")[2:]),
        "datapoints": datapoints,
    }


def python_source(kinds, dimmers):
    """DIMMER_KINDS and DIMMERS of the quirk file: the distinct settings, and which one each
    config has."""
    lines = ["DIMMER_KINDS = ["]
    for kind in kinds:
        flags = ", ".join(f'"{key}": {kind[key]}' for key in ("hk", "remote", "bindings", "mcu", "flasher"))
        lines.append(f"    {{{flags}, \"datapoints\": [")
        for dp in kind["datapoints"]:
            fields = [f'"attr": 0x{dp["attr"]:04x}', f'"name": "{dp["name"]}"', f'"dimmer": {dp["dimmer"]}']
            fields += (['"curve": True'] if "curve" in dp else
                       [f'"min": {dp["min"]}', f'"max": {dp["max"]}', f'"step": {dp["step"]}',
                        f'"unit": {dp["unit"]!r}'.replace("'", '"')])
            lines.append(f"        {{{', '.join(fields)}}},")
        lines.append("    ]},")
    lines += ["]", "", "DIMMERS = {"]
    lines += [f'    "{config}": DIMMER_KINDS[{kind}],' for config, kind in dimmers.items()]
    return "\n".join(lines + ["}"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Create ZHA quirk for custom devices",
        epilog="Generates a py file that adds support of re-flashed devices to ZHA",
    )
    parser.add_argument(
        "db_file", metavar="INPUT", type=str, help="File with device db"
    )

    args = parser.parse_args()

    db_str = Path(args.db_file).read_text()
    db = yaml.safe_load(db_str)

    configs = []
    kinds, dimmers = [], {}

    for device in db.values():
        
        # Skip if build == no (defaults to yes), unless a built board with the same config_str
        # makes its image (db_twins.py)
        if not is_built(db, device):
            continue
        
        fields = device["config_str"].split(";")
        current_mf_name = fields[0]
        current_zb_model = fields[1]

        old_mf_names = device.get("old_manufacturer_names", [])
        old_zb_models = device.get("old_zb_models", [])

        all_mf_names = [current_mf_name] + (old_mf_names or [])
        all_zb_models = [current_zb_model] + (old_zb_models or [])

        # cross product of all_mf_names × all_zb_models
        for mf in all_mf_names:
            for zb in all_zb_models:
                new_fields = fields[:]  # copy
                new_fields[0] = mf
                new_fields[1] = zb
                configs.append(";".join(new_fields))
                settings = dimmer_settings(device)
                if settings:
                    if settings not in kinds:
                        kinds.append(settings)
                    dimmers[configs[-1]] = kinds.index(settings)

    # One dimming curve list for all boards: the quirk has one enum for it.
    curves = [dp["curve"] for kind in kinds for dp in kind["datapoints"] if "curve" in dp]
    assert all(curve == curves[0] for curve in curves), curves

    template = env.get_template("zha_quirk.py.jinja")

    print(template.render(
        configs=configs,
        dimmers=python_source(kinds, dimmers),
        dimming_curve=curves[0] if curves else {},
    ))

    exit(0)

    

