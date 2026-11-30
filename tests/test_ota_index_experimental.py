"""Experimental boards (device_db `experimental: true`, with `untested`): the default OTA index
never offers them a conversion; helper_scripts/make_z2m_ota_index.py --experimental writes the
experimental index, the default one plus their entries. A user opts in by setting that file as
Zigbee2MQTT's OTA index."""
import json
import subprocess
import sys
from pathlib import Path

import yaml

from test_ota_index_twins import DB, SCRIPT, index_entries

EXPERIMENTAL = {"_TZ3210_tkkb1ym8": (64, 64), "_TZ3210_jl1jvahv": (64, 64), "_TZ3210_wdexaypg": (65, 65)}
BOARD = "MODULE_TUYA_TS110E_3MPWQZUU"


def experimental(tmp_path: Path, index: list[dict], db_file: Path = DB) -> tuple[list[dict], str]:
    src, out = tmp_path / "index.json", tmp_path / "index-EXPERIMENTAL.json"
    src.write_text(json.dumps(index, indent=2))
    run = subprocess.run([sys.executable, str(SCRIPT), "--experimental", "--db_file", str(db_file), str(src), str(out)],
                         check=True, capture_output=True, text=True)
    assert json.loads(src.read_text()) == index          # the default index is only read
    return json.loads(out.read_text()), run.stdout


def test_the_boards_are_what_the_research_named():
    db = yaml.safe_load(DB.read_text())
    found = {b["stock_manufacturer_name"]: (b["stock_min_file_version"], b["stock_max_file_version"])
             for b in db.values() if isinstance(b, dict) and b.get("experimental")}
    assert found == EXPERIMENTAL
    for b in db.values():
        if isinstance(b, dict) and b.get("experimental"):
            # the tested TS110E's image, never one of their own, and marked untested too
            assert b["config_str"] == db[BOARD]["config_str"] and b["build"] is False and b["untested"] is True
            assert b["firmware_image_type"] == db[BOARD]["firmware_image_type"]
            assert "EXPERIMENTAL" in b["info"]


def test_the_default_index_never_offers_them_the_conversion(tmp_path):
    (entry,) = index_entries(tmp_path, BOARD, DB)
    assert entry["manufacturerName"] == ["_TZ3210_3mpwqzuu", "3mpwqzuu"]
    assert not {"releaseNotes", "minFileVersion", "maxFileVersion"} & set(entry)


def test_the_experimental_index_is_the_default_one_plus_their_entries(tmp_path):
    (from_tuya,) = index_entries(tmp_path, BOARD, DB)
    (normal,) = index_entries(tmp_path, BOARD, DB, image_type=47122, version=0x12003124)
    other = {"fileName": "other.zigbee", "fileVersion": 1, "imageType": 1, "manufacturerCode": 4417,
             "sha512": "0", "url": "https://example.invalid/other.zigbee", "manufacturerName": ["x"]}
    default = [other, normal, from_tuya]
    out, said = experimental(tmp_path, default)
    assert out[:3] == default                             # every default entry, unchanged, first
    added = out[3:]
    assert {tuple(e["manufacturerName"]): (e["minFileVersion"], e["maxFileVersion"]) for e in added} == \
        {("_TZ3210_tkkb1ym8", "_TZ3210_jl1jvahv"): (64, 64), ("_TZ3210_wdexaypg",): (65, 65)}
    for e in added:
        assert e["releaseNotes"].startswith("EXPERIMENTAL and UNTESTED")
        assert "ts110e.md#other-names-experimental" in e["releaseNotes"]
        # the tested board's -from_tuya file itself: the same link, size, checksum, header
        assert {k: v for k, v in e.items() if k not in ("manufacturerName", "minFileVersion", "maxFileVersion", "releaseNotes")} == \
            {k: v for k, v in from_tuya.items() if k != "manufacturerName"}
    assert said.count("->") == 3


def test_a_run_again_and_a_run_without_the_image_add_nothing_wrong(tmp_path):
    (from_tuya,) = index_entries(tmp_path, BOARD, DB)
    once, _ = experimental(tmp_path, [from_tuya])
    # the default index is the input every time: a second run gives the same file
    again, _ = experimental(tmp_path, [from_tuya])
    assert again == once and len(once) == 3
    # the TS110E was not built in this run: nothing to copy, the boards are named
    out, said = experimental(tmp_path, [])
    assert out == [] and said.count("left out") == 3


def test_only_the_tested_boards_own_entry_is_copied(tmp_path):
    """Not an entry that already has a version window (another untested board's), not a forced or
    normal image, not another manufacturer's."""
    (from_tuya,) = index_entries(tmp_path, BOARD, DB)
    decoys = [{**from_tuya, "minFileVersion": 1, "maxFileVersion": 2, "manufacturerName": ["_TZ3210_3mpwqzuu"], "sha512": "a"},
              {**from_tuya, "imageType": 47122, "sha512": "b"},
              {**from_tuya, "manufacturerCode": 1, "sha512": "c"},
              {**from_tuya, "manufacturerName": ["_TZ3210_other"], "sha512": "d"}]
    out, said = experimental(tmp_path, decoys)
    assert out == decoys and said.count("left out") == 3
    out, _ = experimental(tmp_path, decoys + [from_tuya])
    assert {e["sha512"] for e in out[5:]} == {from_tuya["sha512"]}


def test_experimental_needs_untested(tmp_path):
    """(The whole schema, as for `untested`: its draft has `dependencies`.)"""
    import jsonschema
    import pytest
    schema = json.loads((DB.parent / "device_db.schema.json").read_text())
    db = yaml.safe_load(DB.read_text())
    board = dict(db["MODULE_TUYA_TS110E_WDEXAYPG"], build="no")   # (YAML reads a bare no as False)
    jsonschema.validate({"X": board}, schema)
    plain = {k: v for k, v in board.items() if k not in ("untested", "stock_min_file_version", "stock_max_file_version")}
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({"X": plain}, schema)
