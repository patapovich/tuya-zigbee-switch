"""Experimental boards (device_db `experimental: true`, with `untested`): the default OTA index
never offers them a conversion; helper_scripts/make_z2m_ota_index.py --experimental writes the
experimental index, the default one plus their entries. A user opts in by setting that file as
Zigbee2MQTT's OTA index.

Three kinds: names that get the tested TS110E's image (build no, that board's config_str); the
one-channel TS110E names, which have an image of their own that no unit has run (one of them is
built, experimental itself; the other two are its aliases); and the two names of the klt
firmware line, each with an image of its own (hk_frame: klt), its pins and frames read from the
public stock image."""
import json
import subprocess
import sys
from pathlib import Path

import yaml

from test_ota_index_twins import DB, SCRIPT, index_entries

EXPERIMENTAL = {"_TZ3210_tkkb1ym8": (64, 64), "_TZ3210_jl1jvahv": (64, 64), "_TZ3210_wdexaypg": (65, 65)}
BOARD = "MODULE_TUYA_TS110E_3MPWQZUU"
ONE_CHANNEL = {"_TZ3210_k1msuvg6": (64, 64), "_TZ3210_cyuyd5az": (64, 64), "_TZ3210_zxbtub8r": (65, 65)}
ONE_BOARD = "MODULE_TUYA_TS110E_1CH_K1MSUVG6"
ONE_TYPE = 47124
KLT = {"_TZ3210_pagajpog": (65, 69), "_TZ3210_ngqk6jia": (66, 70)}
KLT_BOARDS = {"_TZ3210_pagajpog": "MODULE_TUYA_TS110E_KLT_PAGAJPOG", "_TZ3210_ngqk6jia": "MODULE_TUYA_TS110E_KLT_1CH_NGQK6JIA"}
KLT_TYPES = {"_TZ3210_pagajpog": 47125, "_TZ3210_ngqk6jia": 47126}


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
    assert found == {**EXPERIMENTAL, **ONE_CHANNEL, **KLT}
    for name, b in db.items():
        if isinstance(b, dict) and b.get("experimental"):
            # the tested TS110E's image, the one-channel image (built by its one board only) or
            # a klt board's own image; marked untested too
            stock = b["stock_manufacturer_name"]
            ref = KLT_BOARDS.get(stock) or (ONE_BOARD if stock in ONE_CHANNEL else BOARD)
            assert b["config_str"] == db[ref]["config_str"] and b["untested"] is True
            assert b["build"] is (name == ref)
            assert b["firmware_image_type"] == db[ref]["firmware_image_type"]
            assert "EXPERIMENTAL" in b["info"]
            assert b.get("hk_channels") == (1 if ref in (ONE_BOARD, KLT_BOARDS["_TZ3210_ngqk6jia"]) else None)
            assert b.get("hk_frame") == ("klt" if stock in KLT else None)
    # the one-channel image: a type and names of its own, the tested board's link otherwise
    one, two = db[ONE_BOARD], db[BOARD]
    assert one["firmware_image_type"] == ONE_TYPE
    assert [n for n, b in db.items() if isinstance(b, dict) and b.get("firmware_image_type") == ONE_TYPE] == \
        [n for n, b in db.items() if isinstance(b, dict) and b.get("hk_channels") and not b.get("hk_frame")]
    assert one["config_str"] == "k1msuvg6;TS110E-HK-1CH;DM1;WB1B7;Y9600;HKB4C3C2;"
    assert two["config_str"] == "3mpwqzuu;TS110E-ZH-Z06;DM2;WB1B7;Y9600;HKB4C0C3C2;" and "hk_channels" not in two
    for key in ("stock_image_type", "stock_manufacturer_id", "tuya_module", "mcu", "dimmer_only", "hk_dimmer"):
        assert one[key] == two[key], key
    assert "flash_map" not in one and "flash_map" not in two
    assert "never run on a unit" in one["info"] and "guesses" in one["info"]
    # the klt images: a type, names, pins and a module of their own; the rest as the tested board
    for stock, board in KLT_BOARDS.items():
        klt = db[board]
        assert klt["firmware_image_type"] == KLT_TYPES[stock] and klt["tuya_module"] == "ZTU"
        assert [n for n, b in db.items() if isinstance(b, dict) and b.get("firmware_image_type") == KLT_TYPES[stock]] == [board]
        for key in ("stock_image_type", "stock_manufacturer_id", "mcu", "dimmer_only", "hk_dimmer", "stock_model_name"):
            assert klt[key] == two[key], key
        assert "flash_map" not in klt
        assert "never run on a unit" in klt["info"] and "read from" in klt["info"] and "guesses" not in klt["info"]
    assert db[KLT_BOARDS["_TZ3210_pagajpog"]]["config_str"] == "pagajpog;TS110E-KLT-2CH;DM2;WB1B7;Y9600;HKB5B4C2C3;"
    assert db[KLT_BOARDS["_TZ3210_ngqk6jia"]]["config_str"] == "ngqk6jia;TS110E-KLT-1CH;DM1;WB1B7;Y9600;HKB5C2C3;"
    assert [b["stock_converter_model"] for b in map(db.get, KLT_BOARDS.values())] == ["TS110E_2gang_2", "TS110E_1gang_2"]


def test_the_default_index_never_offers_them_the_conversion(tmp_path):
    (entry,) = index_entries(tmp_path, BOARD, DB)
    assert entry["manufacturerName"] == ["_TZ3210_3mpwqzuu", "3mpwqzuu"]
    assert not {"releaseNotes", "minFileVersion", "maxFileVersion"} & set(entry)


def one_channel_entries(tmp_path) -> tuple[dict, dict]:
    """(the one-channel board's normal entry, its -from_tuya entry) as a build writes them; the
    -from_tuya one as a file of its own (the fake files here are all the same bytes)."""
    (from_tuya,) = index_entries(tmp_path, ONE_BOARD, DB)
    (normal,) = index_entries(tmp_path, ONE_BOARD, DB, image_type=ONE_TYPE, version=0x12003126)
    return normal, {**from_tuya, "sha512": "one", "fileName": "one-from_tuya.zigbee",
                    "url": "https://example.invalid/one-from_tuya.zigbee"}


def test_the_default_index_offers_the_one_channel_names_nothing(tmp_path):
    """The image is built, so its entries are in the default index: the conversion entry names
    only the converted module's own name (no stock module has it), the update entry is of the
    image's own type (no stock module asks for it)."""
    normal, from_tuya = one_channel_entries(tmp_path)
    assert from_tuya["manufacturerName"] == ["k1msuvg6"]
    assert (from_tuya["imageType"], from_tuya["fileVersion"]) == (54179, 0xFFFFFFFF)
    assert not {"releaseNotes", "minFileVersion", "maxFileVersion"} & set(from_tuya)
    assert normal["imageType"] == ONE_TYPE and "k1msuvg6" in normal["manufacturerName"]
    # nothing of the stock image type names a one-channel stock name, in any entry a build of
    # either TS110E board writes
    (two,) = index_entries(tmp_path, BOARD, DB)
    for entry in (from_tuya, two):
        assert not set(ONE_CHANNEL) & set(entry["manufacturerName"])


def test_the_experimental_index_adds_the_one_channel_names_with_their_own_image_and_warning(tmp_path):
    (two_from_tuya,) = index_entries(tmp_path, BOARD, DB)
    normal, from_tuya = one_channel_entries(tmp_path)
    default = [two_from_tuya, normal, from_tuya]
    out, said = experimental(tmp_path, default)
    assert out[:3] == default
    added = {tuple(e["manufacturerName"]): e for e in out[3:]}
    assert {k: (e["minFileVersion"], e["maxFileVersion"]) for k, e in added.items()} == {
        ("_TZ3210_tkkb1ym8", "_TZ3210_jl1jvahv"): (64, 64), ("_TZ3210_wdexaypg",): (65, 65),
        ("_TZ3210_k1msuvg6", "_TZ3210_cyuyd5az"): (64, 64), ("_TZ3210_zxbtub8r",): (65, 65)}
    for names, e in added.items():
        own = names[0] in ONE_CHANNEL
        source = from_tuya if own else two_from_tuya
        # each kind its own file and its own warning: never the other board's image
        assert {k: v for k, v in e.items() if k not in ("manufacturerName", "minFileVersion", "maxFileVersion", "releaseNotes")} == \
            {k: v for k, v in source.items() if k != "manufacturerName"}
        assert e["releaseNotes"].startswith("EXPERIMENTAL and UNTESTED")
        assert ("never run on a unit" in e["releaseNotes"]) is own
        assert ("ts110e.md#one-channel-names-experimental" in e["releaseNotes"]) is own
        assert ("ts110e.md#other-names-experimental" in e["releaseNotes"]) is not own
    assert said.count("->") == 6
    # without the one-channel image in the index (not built in this run): its three names get
    # nothing, and never the two-channel image
    out, said = experimental(tmp_path, [two_from_tuya])
    assert len(out) == 3 and said.count("left out") == 3 + 2      # (and the two klt images)
    assert not set(ONE_CHANNEL) & {n for e in out for n in e["manufacturerName"]}


def klt_entries(tmp_path, stock: str) -> tuple[dict, dict]:
    """(a klt board's normal entry, its -from_tuya entry) as a build writes them, the -from_tuya
    one as a file of its own."""
    board, key = KLT_BOARDS[stock], stock.split("_")[-1]
    (from_tuya,) = index_entries(tmp_path, board, DB)
    (normal,) = index_entries(tmp_path, board, DB, image_type=KLT_TYPES[stock], version=0x12003129)
    return normal, {**from_tuya, "sha512": key, "fileName": f"{key}-from_tuya.zigbee",
                    "url": f"https://example.invalid/{key}-from_tuya.zigbee"}


def test_the_default_index_offers_the_klt_names_nothing(tmp_path):
    for stock in KLT:
        normal, from_tuya = klt_entries(tmp_path, stock)
        key = stock.split("_")[-1]
        assert from_tuya["manufacturerName"] == [key]             # the converted module's name alone
        assert (from_tuya["imageType"], from_tuya["fileVersion"]) == (54179, 0xFFFFFFFF)
        assert not {"releaseNotes", "minFileVersion", "maxFileVersion"} & set(from_tuya)
        # the update entry is of the image's own type: no stock module asks for it
        assert normal["imageType"] == KLT_TYPES[stock] and key in normal["manufacturerName"]
        assert not set(KLT) & set(from_tuya["manufacturerName"])
    # nor does any conversion entry of the other TS110E builds name them
    for board in (BOARD, ONE_BOARD):
        (entry,) = index_entries(tmp_path, board, DB)
        assert not set(KLT) & set(entry["manufacturerName"])


def test_the_experimental_index_adds_each_klt_name_with_its_own_image_and_warning(tmp_path):
    (two_from_tuya,) = index_entries(tmp_path, BOARD, DB)
    default, sources = [two_from_tuya], {}
    for stock in KLT:
        normal, from_tuya = klt_entries(tmp_path, stock)
        default += [normal, from_tuya]
        sources[stock] = from_tuya
    out, said = experimental(tmp_path, default)
    assert out[:5] == default
    added = {tuple(e["manufacturerName"]): e for e in out[5:]}
    assert {k: (e["minFileVersion"], e["maxFileVersion"]) for k, e in added.items()} == {
        ("_TZ3210_tkkb1ym8", "_TZ3210_jl1jvahv"): (64, 64), ("_TZ3210_wdexaypg",): (65, 65),
        ("_TZ3210_pagajpog",): (65, 69), ("_TZ3210_ngqk6jia",): (66, 70)}
    for stock, source in sources.items():
        e = added[(stock,)]
        # its own file, never the other klt image's nor the tested board's
        assert {k: v for k, v in e.items() if k not in ("manufacturerName", "minFileVersion", "maxFileVersion", "releaseNotes")} == \
            {k: v for k, v in source.items() if k != "manufacturerName"}
        notes = e["releaseNotes"]
        assert notes.startswith("EXPERIMENTAL and UNTESTED") and "never run on a unit" in notes
        assert "read from this model's public stock firmware" in notes and "guesses" not in notes
        assert "ts110e.md#klt-names-experimental" in notes
    assert said.count("->") == 5 and said.count("left out") == 3      # (the one-channel image: not here)
    # one klt image alone in the index: only its own name gets it
    out, said = experimental(tmp_path, [two_from_tuya, sources["_TZ3210_ngqk6jia"]])
    assert {tuple(e["manufacturerName"]) for e in out[2:]} == {
        ("_TZ3210_tkkb1ym8", "_TZ3210_jl1jvahv"), ("_TZ3210_wdexaypg",), ("_TZ3210_ngqk6jia",)}
    assert "MODULE_TUYA_TS110E_KLT_PAGAJPOG: no -from_tuya entry" in said


def test_the_same_file_under_both_warnings_stays_two_entries(tmp_path):
    """(Should two images ever have the same checksum: the fake files here do.) An entry never
    mixes names of the two kinds: each keeps its warning."""
    (two_from_tuya,) = index_entries(tmp_path, BOARD, DB)
    (one_from_tuya,) = index_entries(tmp_path, ONE_BOARD, DB)
    assert one_from_tuya["sha512"] == two_from_tuya["sha512"]
    out, _ = experimental(tmp_path, [two_from_tuya, one_from_tuya])
    for e in out[2:]:
        kinds = {n in ONE_CHANNEL for n in e["manufacturerName"]}
        assert len(kinds) == 1 and ("never run on a unit" in e["releaseNotes"]) is kinds.pop()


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
    assert said.count("->") == 3 and said.count("left out") == 3 + 2     # (the one-channel and klt images: not here)


def test_a_run_again_and_a_run_without_the_image_add_nothing_wrong(tmp_path):
    (from_tuya,) = index_entries(tmp_path, BOARD, DB)
    once, _ = experimental(tmp_path, [from_tuya])
    # the default index is the input every time: a second run gives the same file
    again, _ = experimental(tmp_path, [from_tuya])
    assert again == once and len(once) == 3
    # the TS110E was not built in this run: nothing to copy, the boards are named
    out, said = experimental(tmp_path, [])
    assert out == [] and said.count("left out") == 8


def test_only_the_tested_boards_own_entry_is_copied(tmp_path):
    """Not an entry that already has a version window (another untested board's), not a forced or
    normal image, not another manufacturer's."""
    (from_tuya,) = index_entries(tmp_path, BOARD, DB)
    decoys = [{**from_tuya, "minFileVersion": 1, "maxFileVersion": 2, "manufacturerName": ["_TZ3210_3mpwqzuu"], "sha512": "a"},
              {**from_tuya, "imageType": 47122, "sha512": "b"},
              {**from_tuya, "manufacturerCode": 1, "sha512": "c"},
              {**from_tuya, "manufacturerName": ["_TZ3210_other"], "sha512": "d"}]
    out, said = experimental(tmp_path, decoys)
    assert out == decoys and said.count("left out") == 8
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


def test_the_klt_boards_fit_the_schema_and_hk_frame_needs_hk_dimmer():
    import jsonschema
    import pytest
    schema = json.loads((DB.parent / "device_db.schema.json").read_text())
    db = yaml.safe_load(DB.read_text())
    for name in KLT_BOARDS.values():
        board = dict(db[name], build="yes")           # (YAML reads a bare yes as True)
        jsonschema.validate({"X": board}, schema)
        for bad in ({"hk_frame": "other"}, {"hk_frame": True}):
            with pytest.raises(jsonschema.ValidationError):
                jsonschema.validate({"X": {**board, **bad}}, schema)
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate({"X": {k: v for k, v in board.items() if k != "hk_dimmer"}}, schema)
