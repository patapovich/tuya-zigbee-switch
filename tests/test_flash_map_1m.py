"""The SDK's 1 MB flash map for the ZDMS16-2 boards: the build plumbing.

- device_db: the three ZDMS16-2 boards are one image (one config_str) of image type 47123 with
  flash_map 1M; the two aliases build: no; the 47121 duplicate is gone; the transition types
  (47120, 47121) are no board's type; an image type goes with one flash map. The converters, the
  ZHA quirk and the supported devices list keep the aliases (helper_scripts/db_twins.py).
  The untested sibling boards (six ZDMS16-1 names, two fjms2pi9 ZDMS16-2 names) are on the 1 MB
  map from their first build: no transition types, their own type numbers 47131..47138, one
  build per image (MODULE_AVATTO_ZDMS16_1; the fjms2pi9 names take the ZDMS16-2's image), the
  other names build: no.
- src/telink/Makefile: FLASH_MAP=1M -> -DFLASH_CAP_SIZE_1M=1 -DNV_MAP_1M; TRANSITION=1 (1M only)
  -> -DNVMIG_FROM_512K -DNO_MCU_FLASHER; wrong values stop make; the OTA file kinds and their
  checks (ota-checks); each kind's size limit (ota-max-size).
- src/telink/hal/zigbee_ota.c: the 1 MB map's image types (47123, 47131..47138) <=> the 1 MB
  map, at compile time.
- board.mk: the files of a 1M board, of its TRANSITION=1 build (-to1m, one per transition type)
  and of a 512 KB board; build-firmware and every OTA file get the same variant variables
  (OTA_LINK_VARS); the transition files' entries go into the pinned files (zigbee2mqtt/ota/
  pinned_router[-FORCE].json), never into the index, with links at the commit, and only from a
  clean tree, a release build (a debug build's files say -debug), board.mk's own version, a
  commit of home-dimmer (not of its build branch) and a clone of the fork; the version order
  check reads the pinned file too; the yq expressions in jq's form (CI's yq).
- src/device_config/config_parser.c: a 1 MB-map build ignores the i<n> token (its image type
  stays), in the stub built with -DNV_MAP_1M."""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
TELINK_DIR = ROOT / "src" / "telink"
TC32_BIN = ROOT / "telink_tools" / "toolchain" / "tc32" / "bin"
SDK = ROOT / "telink_tools" / "sdk"
DB = yaml.safe_load((ROOT / "device_db.yaml").read_text())

ZDMS16_2 = ["MODULE_AVATTO_ZDMS16_2", "MODULE_AVATTO_ZDMS16_2_TZE204",
            "MODULE_AVATTO_ZDMS16_2_O9GYSZW2"]
TS110E = "MODULE_TUYA_TS110E_3MPWQZUU"
TYPE_1M = 47123
# The untested sibling boards: on the 1 MB map from their first build (no transition types).
ZDMS16_1 = ["MODULE_AVATTO_ZDMS16_1", "MODULE_AVATTO_ZDMS16_1_2CYB66XL",
            "MODULE_AVATTO_ZDMS16_1_5CUOCQTY", "MODULE_AVATTO_ZDMS16_1_HUU3TD85",
            "MODULE_AVATTO_ZDMS16_1_TZE204", "MODULE_AVATTO_ZDMS16_1_TZE284_HUU3TD85"]
FJMS2PI9 = ["MODULE_AVATTO_ZDMS16_2_FJMS2PI9", "MODULE_AVATTO_ZDMS16_2_TZE284_FJMS2PI9"]
SIBLING_TYPES = list(range(47131, 47139))
TRANSITION_TYPES = [47120, 47121]
VARIANT_VARS = ("SECONDARY_MCU_IMAGE", "DIMMER_ONLY", "HK_DIMMER", "HK_CHANNELS", "FLASH_MAP", "TRANSITION")


def flash_map(board: dict) -> str:
    return board.get("flash_map", "512K")


# --- device_db -------------------------------------------------------------------------------

def test_the_zdms16_2_boards_are_one_1m_image():
    boards = [DB[n] for n in ZDMS16_2]
    assert {b["config_str"] for b in boards} == {DB[ZDMS16_2[0]]["config_str"]}
    for b in boards:
        assert b["firmware_image_type"] == TYPE_1M
        assert b["flash_map"] == "1M"
        assert b["transition_image_types"] == TRANSITION_TYPES
    # CI builds the image once, as the first board
    assert [bool(b["build"]) for b in boards] == [True, False, False]


def test_flash_map_values():
    for name, b in DB.items():
        assert flash_map(b) in ("512K", "1M"), name
        if flash_map(b) == "1M":
            assert b["mcu_family"] == "Telink", name
            # the transition types: the boards with 512 KB-map builds on units (the ZDMS16-2);
            # none for a board on the 1 MB map from its first build
            assert bool(b.get("transition_image_types")) == (name in ZDMS16_2), name
        else:
            assert "transition_image_types" not in b, name


def test_the_sibling_boards_start_on_the_1m_map():
    """The ZDMS16-1 names and the fjms2pi9 ZDMS16-2 names: flash_map 1M, no transition types
    (no unit runs a 512 KB-map build of theirs: a stock module takes the -from_tuya file), each
    its own type number in 47131..47138, and one build per image: MODULE_AVATTO_ZDMS16_1 for the
    six ZDMS16-1 names, MODULE_AVATTO_ZDMS16_2 (47123) for the fjms2pi9 names."""
    boards = [DB[n] for n in ZDMS16_1 + FJMS2PI9]
    assert [b["firmware_image_type"] for b in boards] == SIBLING_TYPES
    for b in boards:
        assert b["flash_map"] == "1M" and "transition_image_types" not in b
        assert b["untested"] is True
    assert [bool(DB[n]["build"]) for n in ZDMS16_1] == [True] + [False] * 5
    assert {DB[n]["config_str"] for n in ZDMS16_1} == {DB[ZDMS16_1[0]]["config_str"]}
    assert [bool(DB[n]["build"]) for n in FJMS2PI9] == [False, False]
    assert {DB[n]["config_str"] for n in FJMS2PI9} == {DB[ZDMS16_2[0]]["config_str"]}
    assert DB[ZDMS16_1[0]]["config_str"] != DB[ZDMS16_2[0]]["config_str"]


def test_an_image_type_goes_with_one_flash_map():
    by_type: dict[int, set[str]] = {}
    for b in DB.values():
        by_type.setdefault(b["firmware_image_type"], set()).add(flash_map(b))
    assert all(len(maps) == 1 for maps in by_type.values()), \
        {t: m for t, m in by_type.items() if len(m) > 1}


def test_a_1m_type_is_one_image():
    """Boards of a 1 MB-map type share their config_str and transition types: one image, one
    index entry. (Upstream's 512 KB boards share some types across configs; not these.) A type
    that no board builds is the number of an alias board (build: no): no image carries it."""
    types_1m = {b["firmware_image_type"] for b in DB.values() if flash_map(b) == "1M"}
    assert types_1m == {TYPE_1M, *SIBLING_TYPES}
    for t in types_1m:
        boards = [b for b in DB.values() if b["firmware_image_type"] == t]
        assert len({b["config_str"] for b in boards}) == 1
        assert len({tuple(b.get("transition_image_types", [])) for b in boards}) == 1
        assert sum(bool(b["build"]) for b in boards) <= 1
    assert {t for t in types_1m if any(b["build"] for b in DB.values() if b["firmware_image_type"] == t)} \
        == {TYPE_1M, SIBLING_TYPES[0]}


def test_a_1m_image_is_built_once():
    """Every config_str of the 1 MB-map boards is built as one board (CI's board loop builds an
    image once; the other boards of the config are its aliases, db_twins.py), and no 512 KB-map
    board has such a config: the image would be offered to its stock name too
    (make_z2m_ota_index.py goes by the config_str)."""
    configs = {b["config_str"] for b in DB.values() if flash_map(b) == "1M"}
    assert len(configs) == 2
    for config in configs:
        boards = [b for b in DB.values() if b["config_str"] == config]
        assert all(flash_map(b) == "1M" for b in boards)
        assert sum(bool(b["build"]) for b in boards) == 1
        assert all(is_built(DB, b) for b in boards)


def test_the_transition_types_are_no_boards_type():
    """A transition file (a ZDMS16-2 image) goes only to units still on the 512 KB map's
    ZDMS16-2 types: never to another board (47122 is the TS110E's) or a migrated unit."""
    types = {b["firmware_image_type"] for b in DB.values()}
    for name, b in DB.items():
        if flash_map(b) == "1M":
            assert not set(b.get("transition_image_types", [])) & types, name
    assert 47121 not in types      # the alias boards' duplicate


def test_the_compile_time_types_are_device_dbs():
    text = (TELINK_DIR / "hal" / "zigbee_ota.c").read_text()

    def define(name: str) -> int:
        return int(re.search(rf"^#define {name}\s+(\d+)$", text, re.M).group(1))
    in_c = {define("IMAGE_TYPE_FLASH_MAP_1M"),
            *range(define("IMAGE_TYPE_FLASH_MAP_1M_FIRST"), define("IMAGE_TYPE_FLASH_MAP_1M_LAST") + 1)}
    assert in_c == {TYPE_1M, *SIBLING_TYPES}
    # device_db's flash_map 1M boards have exactly these types, and no other board has one
    assert in_c == {b["firmware_image_type"] for b in DB.values() if flash_map(b) == "1M"}
    assert not in_c & {b["firmware_image_type"] for b in DB.values() if flash_map(b) != "1M"}


def test_the_schema_has_the_fields():
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((ROOT / "device_db.schema.json").read_text())
    board_schema = schema["patternProperties"]["^[A-Z][A-Z0-9_]*$"]
    for name in ZDMS16_2 + [TS110E] + ZDMS16_1 + FJMS2PI9:
        entry = {**DB[name], "build": "yes" if DB[name]["build"] else "no"}  # YAML 1.2 strings
        jsonschema.validate(entry, board_schema)
        for bad in ({"flash_map": "2M"}, {"transition_image_types": []},
                    {"transition_image_types": [47120, 47120]}):
            with pytest.raises(jsonschema.ValidationError):
                jsonschema.validate({**entry, **bad}, board_schema)


# --- the generated files keep the alias boards (db_twins.py) --------------------------------

sys.path.insert(0, str(ROOT / "helper_scripts"))
from db_twins import is_built  # noqa: E402


def test_is_built():
    db = {"A": {"config_str": "a;A;", "build": True}, "A2": {"config_str": "a;A;", "build": False},
          "B": {"config_str": "b;B;", "build": False}, "C": {"config_str": "c;C;"}}
    assert [is_built(db, db[n]) for n in "A A2 B C".split()] == [True, True, False, True]
    assert all(is_built(DB, DB[n]) for n in ZDMS16_2 + ZDMS16_1 + FJMS2PI9)


def generated(script: str) -> str:
    return subprocess.run([sys.executable, f"helper_scripts/{script}", "device_db.yaml"], cwd=ROOT,
                          check=True, capture_output=True, text=True).stdout


def test_the_zha_quirk_and_the_device_list_keep_the_aliases():
    quirk = generated("make_zha_quirk.py")
    # (its list of configs: the dimmers' settings after it name each config once more)
    configs = quirk[quirk.index("CONFIGS = ["):quirk.index("DIMMER_KINDS = [")]
    assert configs.count(f'"{DB[ZDMS16_2[0]]["config_str"]}"') == len(ZDMS16_2 + FJMS2PI9)
    assert configs.count(f'"{DB[ZDMS16_1[0]]["config_str"]}"') == len(ZDMS16_1)
    for board in (ZDMS16_2[0], ZDMS16_1[0]):
        assert quirk.count(f'"{DB[board]["config_str"]}": DIMMER_KINDS[') == 1
    rows = [r for r in generated("make_supported_devices.py").splitlines() if "ZDMS16-" in r]
    for name in ZDMS16_2 + ZDMS16_1 + FJMS2PI9:
        row = [r for r in rows if f"`{DB[name]['stock_manufacturer_name']}`" in r]
        assert len(row) == 1 and row[0].split("|")[2].strip() == "✔️", name


# --- src/telink/Makefile ---------------------------------------------------------------------

BOARD_KINDS = {
    "plain": {"DEVICE_TYPE": "router"},
    "ts110e": {"DEVICE_TYPE": "router", "DIMMER_ONLY": "1", "HK_DIMMER": "1"},
    "zdms16_2": {"DEVICE_TYPE": "router", "DIMMER_ONLY": "1", "SECONDARY_MCU_IMAGE": "1"},
}


def telink_make(*args: str, **overrides) -> subprocess.CompletedProcess:
    return subprocess.run(["make", "-s", "-C", str(TELINK_DIR), *args,
                           *[f"{k}={v}" for k, v in overrides.items()]],
                          capture_output=True, text=True, timeout=120)


def device_defs(**overrides) -> list[str]:
    out = telink_make("-pn", "help", **overrides)
    assert out.returncode == 0, out.stderr
    return re.search(r"^DEVICE_DEFS := (.*)$", out.stdout, re.M).group(1).split()


MAP_DEFS = ["-DFLASH_CAP_SIZE_1M=1", "-DNV_MAP_1M"]
TRANSITION_DEFS = ["-DNVMIG_FROM_512K", "-DNO_MCU_FLASHER"]


@pytest.mark.parametrize("kind", BOARD_KINDS)
@pytest.mark.parametrize("value, is_1m", [(None, False), ("", False), ("512K", False),
                                          ("1M", True)])
def test_the_1m_map_flags(kind, value, is_1m):
    extra = {} if value is None else {"FLASH_MAP": value}
    defs = device_defs(**BOARD_KINDS[kind], **extra)
    assert [d for d in defs if d in MAP_DEFS] == (MAP_DEFS if is_1m else [])
    assert not [d for d in defs if d in TRANSITION_DEFS]
    assert not [d for d in defs if "FLASH_CAP_SIZE" in d and d not in MAP_DEFS]


@pytest.mark.parametrize("value", ["1", "0", ""])
def test_the_transition_flags(value):
    defs = device_defs(**BOARD_KINDS["zdms16_2"], FLASH_MAP="1M", TRANSITION=value)
    assert [d for d in defs if d in TRANSITION_DEFS] == (TRANSITION_DEFS if value == "1" else [])
    assert [d for d in defs if d in MAP_DEFS] == MAP_DEFS


@pytest.mark.parametrize("overrides, message", [
    ({"FLASH_MAP": "2M"}, "FLASH_MAP=2M: 512K or 1M"),
    ({"FLASH_MAP": "1m"}, "FLASH_MAP=1m: 512K or 1M"),
    ({"TRANSITION": "1"}, "TRANSITION=1 is the 1 MB map's transition build: FLASH_MAP=1M only"),
    ({"TRANSITION": "1", "FLASH_MAP": "512K"}, "FLASH_MAP=1M only"),
    ({"TRANSITION": "yes", "FLASH_MAP": "1M"}, "TRANSITION=yes: 0 or 1"),
])
def test_wrong_values_stop_make(overrides, message):
    out = telink_make("-pn", "help", **BOARD_KINDS["zdms16_2"], **overrides)
    assert out.returncode != 0 and message in out.stderr


@pytest.mark.parametrize("kind, transition, ok", [
    ("normal", "0", True), ("from_tuya", "0", True), ("transition", "0", False),
    ("transition", "1", True), ("from_tuya", "1", True), ("normal", "1", False),
    ("forced", "0", False), ("", "0", False)])
def test_the_ota_file_kinds(kind, transition, ok):
    out = telink_make("ota-checks", OTA_KIND=kind, TRANSITION=transition, FLASH_MAP="1M")
    assert (out.returncode == 0) == ok, out.stdout + out.stderr


def test_the_ota_target_checks_first():
    text = (TELINK_DIR / "Makefile").read_text()
    deps = re.search(r"^ota: (.*)$", text, re.M).group(1).split()
    assert deps[:1] == ["ota-checks"]
    assert "ota-1m-guard" not in text          # gone with the NV migration (hal/nv_migrate.c)


def need_tc32():
    if not ((TC32_BIN / "tc32-elf-gcc").is_file() and (SDK / "proj" / "drivers" / "drv_nv.h").is_file()):
        pytest.skip("no tc32 toolchain or SDK at telink_tools")


@pytest.mark.parametrize("overrides, limit", [
    ({"OTA_KIND": "normal"}, 0x34000),
    ({"OTA_KIND": "from_tuya"}, 0x34000),
    ({"OTA_KIND": "normal", "FLASH_MAP": "1M"}, 0x40000),
    ({"OTA_KIND": "from_tuya", "FLASH_MAP": "1M"}, 0x37000),
    ({"OTA_KIND": "transition", "FLASH_MAP": "1M", "TRANSITION": "1"}, 0x34000),
    ({"OTA_KIND": "from_tuya", "FLASH_MAP": "1M", "TRANSITION": "1"}, 0x37000),
])
def test_the_size_limit_of_each_kind(overrides, limit):
    need_tc32()
    out = telink_make("ota-max-size", **BOARD_KINDS["zdms16_2"], **overrides)
    assert out.returncode == 0, out.stderr
    assert int(out.stdout.strip()) == limit


@pytest.mark.parametrize("overrides, arg", [
    ({"OTA_KIND": "from_tuya", "FLASH_MAP": "1M"}, "--from-tuya 1M"),
    ({"OTA_KIND": "from_tuya"}, "--from-tuya 512K"),
    ({"OTA_KIND": "normal", "FLASH_MAP": "1M"}, "--slots-over-512k"),
    ({"OTA_KIND": "normal"}, None),
    ({"OTA_KIND": "transition", "FLASH_MAP": "1M", "TRANSITION": "1"}, None),
])
def test_the_from_tuya_file_gets_its_checks(overrides, arg):
    """from_tuya: the conversion's places; a normal 1 MB-map file: where it is staged over the
    512 KB map's NV (make_ota.py --slots-over-512k)."""
    need_tc32()     # the dry run stops at the SDK's objects without the SDK (CI's test jobs)
    out = telink_make("-n", "ota", **BOARD_KINDS["zdms16_2"], OTA_FILE="x.zigbee",
                      OTA_IMAGE_TYPE="1", **overrides)
    line = " ".join(out.stdout[out.stdout.index("make_ota.py create-ota"):].split())
    line = line[:line.index("x.zigbee")]
    for other in ("--from-tuya", "--slots-over-512k"):
        if arg and arg.startswith(other):
            assert f" {arg} " in line
        else:
            assert other not in line


# --- zigbee_ota.c: the image type goes with the map -----------------------------------------

@pytest.mark.parametrize("image_type, map_, ok", [
    (TYPE_1M, "1M", True), (47120, "512K", True), (47122, "512K", True),
    (TYPE_1M, "512K", False), (47120, "1M", False),
    # the sibling boards' types: the 1 MB map only; their neighbours: the 512 KB map only
    (47131, "1M", True), (47138, "1M", True), (47131, "512K", False), (47138, "512K", False),
    (47130, "512K", True), (47139, "512K", True), (47130, "1M", False), (47139, "1M", False)])
def test_tc32_the_1m_type_goes_with_the_map(tmp_path, image_type, map_, ok):
    need_tc32()
    obj = "../../build/telink/telink/hal/zigbee_ota.o"
    out = telink_make("-n", "-B", obj, **BOARD_KINDS["zdms16_2"], IMAGE_TYPE=str(image_type),
                      FLASH_MAP=map_).stdout
    cmd = [line for line in out.splitlines() if "tc32-elf-gcc" in line and " -c " in line]
    assert len(cmd) == 1, out
    res = subprocess.run(cmd[0].replace(f"-o {obj}", f"-o {tmp_path / 'z.o'}"), shell=True,
                         cwd=TELINK_DIR, capture_output=True, text=True)
    assert (res.returncode == 0) == ok, res.stderr
    if not ok:
        assert "#error" in res.stderr and "47123" in res.stderr


# --- board.mk --------------------------------------------------------------------------------

FAKE_MAKE = """#!/usr/bin/env python3
import json, os, sys
with open(os.environ["FAKE_MAKE_LOG"], "a") as f:
    f.write(json.dumps(sys.argv[1:]) + "\\n")
"""


def board_vars(name: str) -> dict[str, str]:
    """board.mk's device_db variables of a board, as yq gives them (the tests run without yq),
    and a fixed build id (no git)."""
    b = DB[name]

    def flag(v):
        return "true" if v else ""
    return {
        "DEVICE_TYPE": b["device_type"], "MCU": b["mcu"], "MCU_FAMILY": b["mcu_family"],
        "CONFIG_STR": b["config_str"],
        "DP_CONFIG_STR": "".join(a["dp"] + a["type"] + a["attr"] + ";"
                                 for a in b.get("dp_attributes") or []),
        "SECONDARY_MCU_IMAGE": flag(b.get("secondary_mcu_image")),
        "DIMMER_ONLY": flag(b.get("dimmer_only")), "HK_DIMMER": flag(b.get("hk_dimmer")),
        "FROM_STOCK_MANUFACTURER_ID": str(b["stock_manufacturer_id"]),
        "FROM_STOCK_IMAGE_TYPE": str(b["stock_image_type"]),
        "FIRMWARE_IMAGE_TYPE": str(b["firmware_image_type"]),
        "FLASH_MAP": flash_map(b),
        "TRANSITION_IMAGE_TYPES": " ".join(map(str, b.get("transition_image_types") or [])),
        "VERSION_STR": "1.1.3-abcdef0", "GIT_HASH": "abcdef0", "GIT_DIRTY": "",
        "STACK_BUILD": "5",
    }


@pytest.fixture
def board_dir(tmp_path) -> Path:
    """board.mk, the device database and the index script in a directory of their own (no git,
    no files of the tree written)."""
    d = tmp_path / "tree"
    (d / "helper_scripts").mkdir(parents=True)
    (d / "zigbee2mqtt" / "ota").mkdir(parents=True)
    for f in ("board.mk", "device_db.yaml", "helper_scripts/make_z2m_ota_index.py",
              "helper_scripts/check_ota_versions.py"):
        shutil.copy(ROOT / f, d / f)
    return d


def run_board_mk(d: Path, goals: list[str], board: str, **extra) -> tuple[subprocess.CompletedProcess,
                                                                        list[dict[str, str]]]:
    """board.mk with a stand-in for its sub-makes: their arguments, one dict per call."""
    fake = d / "fake_make"
    fake.write_text(FAKE_MAKE)
    fake.chmod(0o755)
    log = d / "fake_make.log"
    log.unlink(missing_ok=True)
    variables = {**board_vars(board), **extra}
    env = {k: v for k, v in os.environ.items() if k not in ("MCU_DUMP", "DEBUG", "UPDDEV_PLAIN_COPY")}
    env.update({"FAKE_MAKE_LOG": str(log), "GIT_DIR": str(d / "no-git")})
    res = subprocess.run(["make", "-s", "-f", "board.mk", *goals, f"BOARD={board}", f"MAKE={fake}",
                          *[f"{k}={v}" for k, v in variables.items()]],
                         cwd=d, capture_output=True, text=True, timeout=120, env=env)
    calls = []
    for line in (log.read_text().splitlines() if log.exists() else []):
        args = json.loads(line)
        call = {"_args": " ".join(a for a in args if "=" not in a)}
        call.update(a.split("=", 1) for a in args if "=" in a)
        calls.append(call)
    return res, calls


def ota_files(calls: list[dict[str, str]]) -> list[tuple]:
    return [(Path(c["OTA_FILE"]).name, c["OTA_KIND"], int(c["OTA_IMAGE_TYPE"]),
             c.get("OTA_VERSION"), c.get("OTA_MANUFACTURER_ID"))
            for c in calls if c["_args"] == "telink/ota"]


def test_a_1m_board_makes_the_three_files_of_its_own_type(board_dir):
    res, calls = run_board_mk(board_dir, ["generate-ota-files"], ZDMS16_2[0])
    assert res.returncode == 0, res.stderr
    assert ota_files(calls) == [
        ("tlc_switch-1.1.3-abcdef0.zigbee", "normal", TYPE_1M, None, None),
        ("tlc_switch-1.1.3-abcdef0-from_tuya.zigbee", "from_tuya", 54179, "0xFFFFFFFF", "4417"),
        ("tlc_switch-1.1.3-abcdef0-forced.zigbee", "normal", TYPE_1M, "0xFFFFFFFF", None),
    ]


def test_the_transition_build_makes_the_to1m_files(board_dir):
    """Per transition type a normal and a forced file with that type in the header (the first
    type -to1m, every other -to1m-<type>), and the from_tuya file; none with 47123."""
    res, calls = run_board_mk(board_dir, ["generate-ota-files"], ZDMS16_2[0], TRANSITION="1",
                              KNOWN_OTA_VERSIONS="none")
    assert res.returncode == 0, res.stderr
    assert ota_files(calls) == [
        ("tlc_switch-1.1.3-abcdef0-to1m.zigbee", "transition", 47120, None, None),
        ("tlc_switch-1.1.3-abcdef0-to1m-forced.zigbee", "transition", 47120, "0xFFFFFFFF", None),
        ("tlc_switch-1.1.3-abcdef0-to1m-47121.zigbee", "transition", 47121, None, None),
        ("tlc_switch-1.1.3-abcdef0-to1m-47121-forced.zigbee", "transition", 47121, "0xFFFFFFFF",
         None),
        ("tlc_switch-1.1.3-abcdef0-to1m-from_tuya.zigbee", "from_tuya", 54179, "0xFFFFFFFF",
         "4417"),
    ]


def test_a_board_without_transition_types_makes_no_transition_files(board_dir):
    res, calls = run_board_mk(board_dir, ["generate-transition-ota"], ZDMS16_2[0], TRANSITION="1",
                              TRANSITION_IMAGE_TYPES="")
    assert res.returncode != 0 and "has no transition_image_types" in res.stdout
    assert not calls


def test_a_sibling_board_makes_its_three_files_on_the_1m_map(board_dir):
    """A flash_map 1M board without transition types (the ZDMS16-1): the normal build's three
    files with its own type, on the 1 MB map (so src/telink/Makefile gives it the whole feature
    set, as the ZDMS16-2's normal build: test_dimmer_remote_hold.py, test_tclk_check.py), and no
    version order to check (no earlier build of another type)."""
    res, calls = run_board_mk(board_dir, ["build-firmware", "generate-ota-files"], ZDMS16_1[0],
                              KNOWN_OTA_VERSIONS="0xFFFFFFFE")
    assert res.returncode == 0, res.stdout + res.stderr
    assert "has no transition image types: nothing to compare" in res.stdout
    assert ota_files(calls) == [
        ("tlc_switch-1.1.3-abcdef0.zigbee", "normal", SIBLING_TYPES[0], None, None),
        ("tlc_switch-1.1.3-abcdef0-from_tuya.zigbee", "from_tuya", 54179, "0xFFFFFFFF", "4417"),
        ("tlc_switch-1.1.3-abcdef0-forced.zigbee", "normal", SIBLING_TYPES[0], "0xFFFFFFFF", None),
    ]
    build = calls[1]
    assert build["_args"] == "-C src/telink build -j32"
    assert build["IMAGE_TYPE"] == str(SIBLING_TYPES[0])
    assert build["CONFIG_STR"] == "nqqylykc;TS0601-ZDMS16-1;DM1;M;SWD3D7;"
    for c in calls:
        assert (c["FLASH_MAP"], c["TRANSITION"]) == ("1M", "0")
        assert (c["SECONDARY_MCU_IMAGE"], c["DIMMER_ONLY"], c["HK_DIMMER"]) == ("true", "true", "")


@pytest.mark.parametrize("goals", [["generate-ota-files"], ["generate-transition-ota"]])
def test_a_sibling_board_has_no_transition_build(board_dir, goals):
    res, calls = run_board_mk(board_dir, goals, ZDMS16_1[0], TRANSITION="1",
                              KNOWN_OTA_VERSIONS="none")
    assert res.returncode != 0 and "has no transition_image_types" in res.stdout
    assert not calls


def test_a_512k_board_is_as_before(board_dir):
    res, calls = run_board_mk(board_dir, ["generate-ota-files"], TS110E)
    assert res.returncode == 0, res.stderr
    assert ota_files(calls) == [
        ("tlc_switch-1.1.3-abcdef0.zigbee", "normal", 47122, None, None),
        ("tlc_switch-1.1.3-abcdef0-from_tuya.zigbee", "from_tuya", 54179, "0xFFFFFFFF", "4417"),
        ("tlc_switch-1.1.3-abcdef0-forced.zigbee", "normal", 47122, "0xFFFFFFFF", None),
    ]
    assert all(c["FLASH_MAP"] == "512K" and c["TRANSITION"] == "0" for c in calls)


@pytest.mark.parametrize("board, extra", [(ZDMS16_2[0], {}),
                                          (ZDMS16_2[0], {"TRANSITION": "1",
                                                         "KNOWN_OTA_VERSIONS": "none"}),
                                          (TS110E, {}), ("MODULE_TUYA_ZTU_TS0001", {}),
                                          (ZDMS16_1[0], {})],
                         ids=["zdms16_2", "zdms16_2_transition", "ts110e", "plain", "zdms16_1"])
def test_the_firmware_and_every_ota_file_get_the_same_variant_variables(board_dir, board, extra):
    """The ota target links the ELF again: with other variant variables the OTA file would carry
    another link than the checked one, or get another map's limit (OTA_LINK_VARS)."""
    res, calls = run_board_mk(board_dir, ["build-firmware", "generate-ota-files"], board, **extra)
    assert res.returncode == 0, res.stderr
    assert [c["_args"] for c in calls[:2]] == ["-C src/telink clean", "-C src/telink build -j32"]
    otas = [c for c in calls if c["_args"] == "telink/ota"]
    assert len(calls) == 2 + len(otas) and len(otas) >= 3
    want = {k: calls[1][k] for k in VARIANT_VARS}
    assert want["FLASH_MAP"] == flash_map(DB[board])
    assert want["TRANSITION"] == extra.get("TRANSITION", "0")
    assert want["SECONDARY_MCU_IMAGE"] == ("true" if DB[board].get("secondary_mcu_image") else "")
    # the clean too: the Makefile refuses TRANSITION=1 (e.g. from the environment) without the map
    for c in [calls[0]] + otas:
        assert {k: c[k] for k in VARIANT_VARS} == want, c.get("OTA_FILE", c["_args"])


def fake_ota_file(path: Path, image_type: int, version: int = 0x11033105) -> None:
    spec = importlib.util.spec_from_file_location("make_ota", TELINK_DIR / "make_ota.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(m.make_ota_image(b"\x00" * 0x100, 0x1141, image_type, version, "Telink OTA Image"))


TRANSITION_FILES = [("-to1m", 47120), ("-to1m-forced", 47120), ("-to1m-47121", 47121),
                    ("-to1m-47121-forced", 47121), ("-to1m-from_tuya", 54179)]
# what the transition's pinning needs (no git in these tests): the fork, its clone's origin, the
# commit its links name
PIN = {"OTA_REPO": "someone/tuya-zigbee-switch", "GIT_COMMIT": "a" * 40,
       "ORIGIN_URL": "https://github.com/someone/tuya-zigbee-switch.git"}
PIN_RAW = f"https://github.com/{PIN['OTA_REPO']}/raw/{PIN['GIT_COMMIT']}/"


def entries_of(path: Path) -> list[tuple[str, int]]:
    return sorted((e["fileName"], e["imageType"]) for e in json.loads(path.read_text()))


def test_the_transition_files_go_into_the_pinned_files(board_dir):
    """update-indexes of a TRANSITION=1 build: the -to1m files into pinned_router.json, the
    forced ones into pinned_router-FORCE.json, its from_tuya file too (a fallback, see
    make_z2m_ota_index.py --pinned), each with the three boards' stock names. The index files
    are not touched: the transition is published once and pinned (decision 13: the normal 1 MB
    build's from_tuya entry stays the conversion while there is one)."""
    bin_path = board_dir / "bin" / "router" / ZDMS16_2[0]
    base = "tlc_switch-1.1.3-abcdef0"
    for name, t in TRANSITION_FILES:
        fake_ota_file(bin_path / f"{base}{name}.zigbee", t)
    ota = board_dir / "zigbee2mqtt/ota"
    (ota / "index_router.json").write_text("[]")
    res, _ = run_board_mk(board_dir, ["update-indexes"], ZDMS16_2[0], TRANSITION="1", **PIN)
    assert res.returncode == 0, res.stdout + res.stderr
    assert (ota / "index_router.json").read_text() == "[]"
    assert not (ota / "index_router-FORCE.json").exists()
    pinned, force = ota / "pinned_router.json", ota / "pinned_router-FORCE.json"
    assert entries_of(pinned) == [(f"{base}-to1m-47121.zigbee", 47121),
                                  (f"{base}-to1m-from_tuya.zigbee", 54179),
                                  (f"{base}-to1m.zigbee", 47120)]
    assert entries_of(force) == [(f"{base}-to1m-47121-forced.zigbee", 47121),
                                 (f"{base}-to1m-forced.zigbee", 47120)]
    names = [DB[n]["stock_manufacturer_name"] for n in ZDMS16_2]
    for e in json.loads(pinned.read_text()) + json.loads(force.read_text()):
        assert e["manufacturerName"][:3] == names, e["fileName"]
        assert e["url"] == f"{PIN_RAW}bin/router/{ZDMS16_2[0]}/{e['fileName']}"   # at the commit


def test_the_normal_builds_index_is_not_touched_by_a_transition_build(board_dir):
    """The normal 1 MB build indexed, then a TRANSITION=1 build of the same board: the index
    files are as the normal build left them (its from_tuya entry, the stock names, 4417 / 54179,
    converts a stock unit in one step, the SWD install included)."""
    bin_path = board_dir / "bin" / "router" / ZDMS16_2[0]
    normal, transition = "tlc_switch-1.1.3-abcdef0", "tlc_switch-1.1.3-abcdef1"
    for name, t in [("", TYPE_1M), ("-forced", TYPE_1M), ("-from_tuya", 54179)]:
        fake_ota_file(bin_path / f"{normal}{name}.zigbee", t)
    res, _ = run_board_mk(board_dir, ["update-indexes"], ZDMS16_2[0], VERSION_STR="1.1.3-abcdef0")
    assert res.returncode == 0, res.stdout + res.stderr
    ota = board_dir / "zigbee2mqtt/ota"
    before = {n: (ota / n).read_text() for n in ("index_router.json", "index_router-FORCE.json")}
    assert entries_of(ota / "index_router.json") == [(f"{normal}-from_tuya.zigbee", 54179),
                                                     (f"{normal}.zigbee", TYPE_1M)]
    for name, t in TRANSITION_FILES:
        fake_ota_file(bin_path / f"{transition}{name}.zigbee", t)
    res, _ = run_board_mk(board_dir, ["update-indexes"], ZDMS16_2[0], TRANSITION="1",
                          VERSION_STR="1.1.3-abcdef1", **PIN)
    assert res.returncode == 0, res.stdout + res.stderr
    assert {n: (ota / n).read_text() for n in before} == before
    assert len(entries_of(ota / "pinned_router.json")) == 3


def test_the_transition_is_pinned_only_from_a_clean_tree(board_dir):
    """The pinned entries are the frozen transition's: its build id must be a commit's."""
    bin_path = board_dir / "bin" / "router" / ZDMS16_2[0]
    for name, t in TRANSITION_FILES:
        fake_ota_file(bin_path / f"tlc_switch-1.1.3-abcdef0+{name}.zigbee", t)
    res, _ = run_board_mk(board_dir, ["update-indexes"], ZDMS16_2[0], TRANSITION="1",
                          GIT_DIRTY="1", VERSION_STR="1.1.3-abcdef0+", **PIN)
    assert res.returncode != 0
    assert "only from a clean tree" in res.stdout and "1.1.3-abcdef0+" in res.stdout
    assert not list((board_dir / "zigbee2mqtt/ota").glob("pinned_*"))
    # a normal build from a dirty tree is indexed as before (a bench build)
    for name, t in [("", TYPE_1M), ("-forced", TYPE_1M), ("-from_tuya", 54179)]:
        fake_ota_file(bin_path / f"tlc_switch-1.1.3-abcdef0+{name}.zigbee", t)
    res, _ = run_board_mk(board_dir, ["update-indexes"], ZDMS16_2[0], GIT_DIRTY="1",
                          VERSION_STR="1.1.3-abcdef0+")
    assert res.returncode == 0, res.stdout + res.stderr


def transition_files(board_dir: Path, base: str = "tlc_switch-1.1.3-abcdef0") -> None:
    for name, t in TRANSITION_FILES:
        fake_ota_file(board_dir / "bin" / "router" / ZDMS16_2[0] / f"{base}{name}.zigbee", t)


def fake_nm(board_dir: Path, symbols: list[str]) -> None:
    """The linked ELF of the last build and a tc32 nm that lists these symbols for it."""
    elf = board_dir / "build" / "telink" / "tlc_switch.elf"
    elf.parent.mkdir(parents=True, exist_ok=True)
    elf.write_bytes(b"\x7fELF")
    nm = board_dir / "telink_tools" / "toolchain" / "tc32" / "bin" / "tc32-elf-nm"
    nm.parent.mkdir(parents=True, exist_ok=True)
    nm.write_text("#!/bin/sh\n" + "".join(f"echo '00001000 T {s}'\n" for s in symbols))
    nm.chmod(0o755)


@pytest.mark.parametrize("extra, message", [
    ({"MCU_DUMP": "1"}, "only from a release build"),
    ({"DEBUG": "1"}, "only from a release build"),
    ({"UPDDEV_PLAIN_COPY": "1", "MCU_DUMP": "1"}, "only from a release build"),
    ({"FILE_VERSION": "0x11033120"}, "only with board.mk's own version (FILE_VERSION=0x11033120 given)"),
    ({"OTA_REPO": ""}, "need OTA_REPO=<owner/repo>"),
    ({"GIT_COMMIT": ""}, "need OTA_REPO=<owner/repo> (the fork) and the commit"),
    ({"GIT_COMMIT": "abcdef0"}, "need OTA_REPO=<owner/repo> (the fork) and the commit"),
    ({"ORIGIN_URL": "https://github.com/upstream/tuya-zigbee-switch.git"}, "only in a clone whose origin is"),
    ({"ORIGIN_URL": ""}, "only in a clone whose origin is"),
])
def test_the_transition_is_pinned_only_from_a_release_build_of_the_fork(board_dir, extra, message):
    """A debug build (its REARM: Basic 0xff61 writable over the network, the old map never
    cleaned), an explicit FILE_VERSION (every later CI build would be below it), links that name
    no commit of the fork, a depth not counted from the fork's main: nothing pinned."""
    transition_files(board_dir)
    res, _ = run_board_mk(board_dir, ["update-indexes"], ZDMS16_2[0], TRANSITION="1", **{**PIN, **extra})
    assert res.returncode != 0
    assert message in res.stdout, res.stdout + res.stderr
    assert not list((board_dir / "zigbee2mqtt/ota").glob("pinned_*"))


def test_the_transition_is_pinned_only_from_home_dimmer_not_its_build_branch(board_dir):
    """home-dimmer_build (the fork-ci commit's build step in build.yml; CI's commits): refused."""
    transition_files(board_dir)
    wf = board_dir / ".github" / "workflows" / "build.yml"
    wf.parent.mkdir(parents=True)
    wf.write_text("    - name: Build ZDMS16-2 only (fork build branch)\n")
    res, _ = run_board_mk(board_dir, ["update-indexes"], ZDMS16_2[0], TRANSITION="1", **PIN)
    assert res.returncode != 0 and "only from a commit of home-dimmer" in res.stdout
    # home-dimmer's own build.yml passes. On home-dimmer_build this tree's is fork-ci's: with its
    # build step named as home-dimmer names it.
    real = (ROOT / ".github" / "workflows" / "build.yml").read_text()
    wf.write_text(re.sub(r"- name: .*\(fork build branch\)", "- name: Build for all boards", real))
    res, _ = run_board_mk(board_dir, ["update-indexes"], ZDMS16_2[0], TRANSITION="1", **PIN)
    assert res.returncode == 0, res.stdout + res.stderr


def test_the_transition_is_not_pinned_from_a_debug_elf(board_dir):
    transition_files(board_dir)
    fake_nm(board_dir, ["main", "nvmap_rearm", "g_nvmap_rearm_cmd"])
    res, _ = run_board_mk(board_dir, ["update-indexes"], ZDMS16_2[0], TRANSITION="1", **PIN)
    assert res.returncode != 0 and "is a debug transition (nvmap_rearm)" in res.stdout
    fake_nm(board_dir, ["main", "telink_nv_map_init", "nvmig_start"])
    res, _ = run_board_mk(board_dir, ["update-indexes"], ZDMS16_2[0], TRANSITION="1", **PIN)
    assert res.returncode == 0, res.stdout + res.stderr


@pytest.mark.parametrize("extra", [{"MCU_DUMP": "1"}, {"DEBUG": "1"}])
def test_a_debug_builds_files_say_debug(board_dir, extra):
    """Its file names carry -debug (ota_release_assets.py publishes none of them): the release
    transition's names are never a debug image's."""
    res, calls = run_board_mk(board_dir, ["generate-ota-files"], ZDMS16_2[0], **extra)
    assert res.returncode == 0, res.stderr
    assert [f[0] for f in ota_files(calls)] == ["tlc_switch-1.1.3-abcdef0-debug.zigbee",
                                                "tlc_switch-1.1.3-abcdef0-debug-from_tuya.zigbee",
                                                "tlc_switch-1.1.3-abcdef0-debug-forced.zigbee"]
    res, calls = run_board_mk(board_dir, ["generate-ota-files"], ZDMS16_2[0], TRANSITION="1",
                              KNOWN_OTA_VERSIONS="none", **extra)
    assert res.returncode == 0, res.stderr
    assert all("-debug-to1m" in f[0] for f in ota_files(calls)), ota_files(calls)


def test_board_mk_yq_expressions_in_jq(tmp_path):
    """The device_db reads of the 1 MB map (FLASH_MAP, TRANSITION_IMAGE_TYPES) in the form CI's yq
    runs them: jq over the database's JSON (the apt yq is a jq wrapper)."""
    jq = shutil.which("jq")
    if not jq:
        pytest.skip("no jq")
    text = (ROOT / "board.mk").read_text()
    exprs = {name: re.search(name + r" := \$\(shell yq -r '([^']+)' \$\(DEVICE_DB_FILE\)\)", text)[1]
             for name in ("FLASH_MAP", "TRANSITION_IMAGE_TYPES")}
    db = tmp_path / "db.json"
    db.write_text(json.dumps(DB))
    for board, want in ((ZDMS16_2[0], ("1M", "47120 47121")), (TS110E, ("512K", ""))):
        got = []
        for name in ("FLASH_MAP", "TRANSITION_IMAGE_TYPES"):
            out = subprocess.run([jq, "-r", exprs[name].replace("$(BOARD)", board), str(db)],
                                 capture_output=True, text=True, check=True).stdout
            got.append(" ".join(out.split()))                 # make's $(shell): lines joined by spaces
        assert tuple(got) == want, (board, got)


def test_a_512k_boards_index_entries_are_as_before(board_dir):
    """TS110E: its three files into the index and the force index (no pinned file)."""
    bin_path = board_dir / "bin" / "router" / TS110E
    for name, t in [("", 47122), ("-forced", 47122), ("-from_tuya", 54179)]:
        fake_ota_file(bin_path / f"tlc_switch-1.1.3-abcdef0{name}.zigbee", t)
    res, _ = run_board_mk(board_dir, ["update-indexes"], TS110E)
    assert res.returncode == 0, res.stdout + res.stderr
    ota = board_dir / "zigbee2mqtt/ota"
    assert entries_of(ota / "index_router.json") == [("tlc_switch-1.1.3-abcdef0-from_tuya.zigbee", 54179),
                                                     ("tlc_switch-1.1.3-abcdef0.zigbee", 47122)]
    assert entries_of(ota / "index_router-FORCE.json") == [("tlc_switch-1.1.3-abcdef0-forced.zigbee", 47122)]
    assert not list(ota.glob("pinned_*"))


# --- board.mk check-ota-versions (decision 11 of the 1 MB plan) -------------------------------

def index_entry(image_type: int, version: int, name: str = "x.zigbee") -> dict:
    return {"fileName": name, "imageType": image_type, "fileVersion": version,
            "manufacturerCode": 4417}


@pytest.mark.parametrize("extra, entries, ok", [
    # the transition build must state the versions on units
    ({"TRANSITION": "1"}, [], False),
    ({"TRANSITION": "1", "KNOWN_OTA_VERSIONS": "none"}, [], True),
    ({"TRANSITION": "1", "KNOWN_OTA_VERSIONS": "0x11033110 0x1103311F"}, [], True),
    ({"TRANSITION": "1", "KNOWN_OTA_VERSIONS": "0x11033120"}, [], False),          # equal
    ({"TRANSITION": "1", "KNOWN_OTA_VERSIONS": "0x11033200"}, [], False),          # above
    # an earlier 512 KB build in the index
    ({"TRANSITION": "1", "KNOWN_OTA_VERSIONS": "none"}, [(47120, 0x11033105)], True),
    ({"TRANSITION": "1", "KNOWN_OTA_VERSIONS": "none"}, [(47121, 0x11033120)], False),
    ({"TRANSITION": "1", "KNOWN_OTA_VERSIONS": "none"}, [(47120, 0xFFFFFFFF)], True),  # forced
    # a later normal build: above the transition (its 47120 entry); no statement needed
    ({}, [], True),
    ({}, [(47120, 0x1103311F)], True),
    ({}, [(47120, 0x11033120)], False),
    ({"KNOWN_OTA_VERSIONS": "0x11033121"}, [], False),
    # its own type (47123): a normal build above every one on a unit and not below the index's
    # (the same version there: its own entry, which update-indexes replaces)
    ({}, [(TYPE_1M, 0x11040000)], False),
    ({}, [(TYPE_1M, 0x11033121)], False),
    ({}, [(TYPE_1M, 0x11033120)], True),
    ({}, [(TYPE_1M, 0x1103311F)], True),
    ({}, [(TYPE_1M, 0xFFFFFFFF)], True),                                            # forced
    ({"KNOWN_OTA_VERSIONS": "0x11033120"}, [], False),          # on a unit: strictly above
    ({"KNOWN_OTA_VERSIONS": "0x1103311F"}, [(TYPE_1M, 0x11033120)], True),
    # the transition: units on its own type are not offered it (another type), so they do not count
    ({"TRANSITION": "1", "KNOWN_OTA_VERSIONS": "none"}, [(TYPE_1M, 0x11040000)], True),
    # other types do not count: the stock one, another board's
    ({}, [(54179, 0x11040000), (47122, 0x11040000)], True),
])
def test_a_1m_boards_files_need_the_version_order(board_dir, extra, entries, ok):
    """Rules 1-3 of check_ota_versions.py, at FILE_VERSION 0x11033120."""
    index = board_dir / "zigbee2mqtt/ota/index_router.json"
    index.write_text(json.dumps([index_entry(t, v) for t, v in entries]))
    res, calls = run_board_mk(board_dir, ["generate-ota-files"], ZDMS16_2[0],
                              FILE_VERSION="0x11033120", **extra)
    assert (res.returncode == 0) == ok, res.stdout + res.stderr
    assert bool(ota_files(calls)) == ok             # no file at all after a refusal
    if not ok:
        assert "check-ota-versions" in res.stderr


@pytest.mark.parametrize("pinned_version, ok", [(0x1103311F, True), (0x11033120, False),
                                                 (0xFFFFFFFF, True)])
def test_the_version_check_reads_the_pinned_file(board_dir, pinned_version, ok):
    """CI empties the index before its builds; the published transition's entries are in the
    pinned file, which the check reads as well (rule 2: a later build above the transition)."""
    (board_dir / "zigbee2mqtt/ota/index_router.json").write_text("[]")
    (board_dir / "zigbee2mqtt/ota/pinned_router.json").write_text(
        json.dumps([index_entry(47120, pinned_version, "t-to1m.zigbee")]))
    res, calls = run_board_mk(board_dir, ["generate-ota-files"], ZDMS16_2[0],
                              FILE_VERSION="0x11033120")
    assert (res.returncode == 0) == ok, res.stdout + res.stderr
    if not ok:
        assert "pinned_router.json: t-to1m.zigbee" in res.stderr and not ota_files(calls)


def test_a_512k_board_has_no_version_check(board_dir):
    res, calls = run_board_mk(board_dir, ["generate-ota-files"], TS110E, FILE_VERSION="0x11033120",
                              KNOWN_OTA_VERSIONS="0xFFFFFFFE")
    assert res.returncode == 0, res.stdout + res.stderr
    assert len(ota_files(calls)) == 3 and "check-ota-versions" not in res.stdout + res.stderr


def test_a_1m_board_without_transition_types_has_nothing_to_compare(board_dir):
    res, calls = run_board_mk(board_dir, ["generate-ota-files"], ZDMS16_2[0],
                              TRANSITION_IMAGE_TYPES="", KNOWN_OTA_VERSIONS="0xFFFFFFFE")
    assert res.returncode == 0, res.stdout + res.stderr
    assert "nothing to compare" in res.stdout and len(ota_files(calls)) == 3


def test_the_file_names_board_mk_and_the_tests_know():
    text = (ROOT / "board.mk").read_text()
    assert re.search(r"^TO1M_FILE_BASE := \$\(BIN_PATH\)/\$\(PROJECT_NAME\)-\$\(VERSION_STR\)\$\(FILE_TAG\)-to1m$",
                     text, re.M)
    assert re.search(r"^FILE_TAG := \$\(if \$\(DEBUG_BUILD\),-debug\)$", text, re.M)
    assert re.search(r"^OTA_LINK_VARS := .*\\\n\tFLASH_MAP=\"\$\(FLASH_MAP\)\" "
                     r"TRANSITION=\"\$\(TRANSITION\)\"$", text, re.M)
    recipe = text[text.index("\nbuild-firmware:\n"):text.index("\ndrop-old-files:\n")]
    assert "$(MAKE) -C src/$(PLATFORM_PREFIX) build" in recipe and "$(OTA_LINK_VARS)" in recipe


# --- the i<n> token in a 1 MB-map build -------------------------------------------------------

@pytest.fixture(scope="module")
def stub_1m(tmp_path_factory) -> str:
    binary = tmp_path_factory.mktemp("stub_1m") / "stub_device"
    subprocess.run(["make", "-s", "-C", str(ROOT / "src/stub"), "build", f"BINARY={binary}",
                    "EXTRA_CFLAGS=-DNV_MAP_1M"], check=True, capture_output=True)
    return str(binary)


CONFIG = "A;B;SA0u;RB0;"


def image_type(proc) -> int:
    res = proc.exec("s")
    assert res.ok
    return int(res.payload["image_type"])


def test_the_i_token_sets_the_type_in_a_512k_build():
    from client import StubProc
    with StubProc(device_config=CONFIG + "i47120;") as proc:
        assert image_type(proc) == 47120
    with StubProc(device_config=CONFIG) as proc:
        assert image_type(proc) == 0                       # the build's own


def test_a_1m_build_ignores_the_i_token(stub_1m):
    from client import StubProc
    from conftest import Device
    from zcl_consts import ZCL_ATTR_BASIC_DEVICE_CONFIG, ZCL_CLUSTER_BASIC
    with StubProc(cmd=[stub_1m], device_config=CONFIG + "i47120;") as proc:
        assert image_type(proc) == 0
    # a stored config (a ZCL write, parsed at the next start-up)
    with StubProc(cmd=[stub_1m], device_config=CONFIG) as proc:
        device = Device(proc)
        device.write_zigbee_attr(1, ZCL_CLUSTER_BASIC, ZCL_ATTR_BASIC_DEVICE_CONFIG,
                                 CONFIG + "i47121;")
        device.step_time(300)                              # the reset after a config write
        assert proc.wait_for_exit(1.0)
    with StubProc(cmd=[stub_1m]) as proc:
        device = Device(proc)
        assert device.read_zigbee_attr(1, ZCL_CLUSTER_BASIC, ZCL_ATTR_BASIC_DEVICE_CONFIG) == \
            CONFIG + "i47121;"
        assert image_type(proc) == 0
