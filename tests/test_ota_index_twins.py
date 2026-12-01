"""helper_scripts/make_z2m_ota_index.py: an image of one board is also offered to the stock
names of the boards with the same config_str (the same image), as CI builds one ZDMS16-2
board for all three."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "helper_scripts" / "make_z2m_ota_index.py"


def ota_file(path: Path, image_type: int = 54179, version: int = 0xFFFFFFFF) -> Path:
    """An OTA file header: by default the -from_tuya image (stock image type, 0xFFFFFFFF)."""
    head = bytearray(64)
    head[10:12] = (4417).to_bytes(2, "little")      # manufacturer code
    head[12:14] = image_type.to_bytes(2, "little")
    head[14:18] = version.to_bytes(4, "little")
    head[20:52] = b"x" * 32
    path.write_bytes(bytes(head))
    return path


def index_entries(tmp_path: Path, board: str, db_file: Path, **header) -> list[dict]:
    index = tmp_path / f"index-{board}.json"
    index.unlink(missing_ok=True)
    subprocess.run([sys.executable, str(SCRIPT), "--db_file", str(db_file), str(ota_file(tmp_path / "a.zigbee", **header)),
                    str(index), "--board", board, "--base-url", "https://example.invalid"], check=True)
    return json.loads(index.read_text())


def index_names(tmp_path: Path, board: str, db_file: Path) -> list[str]:
    (entry,) = index_entries(tmp_path, board, db_file)
    return entry["manufacturerName"]


DB = ROOT / "device_db.yaml"
ZDMS16_1_NAMES = ["_TZE284_nqqylykc", "_TZE204_2cyb66xl", "_TZE204_5cuocqty", "_TZE204_huu3td85",
                  "_TZE204_nqqylykc", "_TZE284_huu3td85"]


def test_the_zdms16_2_conversion_keeps_its_entry_and_the_untested_names_get_their_own(tmp_path):
    """The tested ZDMS16-2 names keep the entry they had (no warning, no version bound); the
    untested fjms2pi9 names get the same file in an entry of their own, with the warning that
    Zigbee2MQTT shows as release notes and only up to TL_common_link 1.0.14 (78)."""
    tested, untested = index_entries(tmp_path, "MODULE_AVATTO_ZDMS16_2", DB)
    assert tested["manufacturerName"] == ["_TZE284_jtbgusdc", "_TZE204_jtbgusdc", "_TZE204_o9gyszw2", "jtbgusdc"]
    assert not {"releaseNotes", "minFileVersion", "maxFileVersion"} & set(tested)
    assert untested["manufacturerName"] == ["_TZE204_fjms2pi9", "_TZE284_fjms2pi9"]
    assert (untested["minFileVersion"], untested["maxFileVersion"]) == (74, 78)
    assert untested["releaseNotes"].startswith("UNTESTED")
    assert "INSTALL-ZDMS16-UNTESTED.md" in untested["releaseNotes"]
    assert {k: v for k, v in tested.items() if k != "manufacturerName"} == \
        {k: v for k, v in untested.items() if k not in ("manufacturerName", "minFileVersion", "maxFileVersion", "releaseNotes")}


def test_the_zdms16_1_conversion_goes_to_the_1_channel_names_only_with_the_warning(tmp_path):
    """DM1 and DM2 builds have other config strings: a 1-channel name never gets the
    2-channel image (a phantom second light) and a 2-channel name never the 1-channel one."""
    (one,) = index_entries(tmp_path, "MODULE_AVATTO_ZDMS16_1", DB)
    assert one["manufacturerName"] == ZDMS16_1_NAMES
    assert (one["minFileVersion"], one["maxFileVersion"]) == (74, 78) and one["releaseNotes"].startswith("UNTESTED")
    two = [n for e in index_entries(tmp_path, "MODULE_AVATTO_ZDMS16_2", DB) for n in e["manufacturerName"]]
    assert not set(one["manufacturerName"]) & set(two)


def test_updates_of_converted_modules_keep_one_entry_without_a_warning(tmp_path):
    """The normal and forced images (the board's own image type) are not the conversion: one
    entry, every name, the custom name the converted module reports included."""
    (entry,) = index_entries(tmp_path, "MODULE_AVATTO_ZDMS16_1", DB, image_type=47131, version=0x1103310C)
    assert entry["manufacturerName"] == ZDMS16_1_NAMES + ["nqqylykc"]
    assert "releaseNotes" not in entry and "maxFileVersion" not in entry
    (forced,) = index_entries(tmp_path, "MODULE_AVATTO_ZDMS16_1", DB, image_type=47131)
    assert "releaseNotes" not in forced


def test_untested_needs_a_stock_max_file_version(tmp_path):
    import yaml, jsonschema
    db = yaml.safe_load(DB.read_text())
    board = dict(db["MODULE_AVATTO_ZDMS16_1"], build="yes")
    schema = json.loads((ROOT / "device_db.schema.json").read_text())
    jsonschema.validate({"X": board}, schema)
    import pytest
    for key in ("stock_min_file_version", "stock_max_file_version"):
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate({"X": {k: v for k, v in board.items() if k != key}}, schema)


def test_a_board_without_a_twin_keeps_its_own_names(tmp_path):
    db = tmp_path / "db.yaml"
    db.write_text("A:\n  config_str: a;X;\n  stock_manufacturer_name: _TZ_a\n"
                  "B:\n  config_str: b;Y;\n  stock_manufacturer_name: _TZ_b\n"
                  "C:\n  config_str: a;X;\n  stock_manufacturer_name: _TZ_a\n")
    assert index_names(tmp_path, "A", db) == ["_TZ_a", "a"]
    assert index_names(tmp_path, "B", db) == ["_TZ_b", "b"]


def test_the_ts110e_conversion_is_offered_to_its_stock_name_only(tmp_path):
    """The TS110E's image (stock image type 54179, like the ZDMS16-2's: the names keep them
    apart) goes to _TZ3210_3mpwqzuu and its own firmware's name, no other TS110E."""
    assert index_names(tmp_path, "MODULE_TUYA_TS110E_3MPWQZUU", ROOT / "device_db.yaml") == \
        ["_TZ3210_3mpwqzuu", "3mpwqzuu"]
