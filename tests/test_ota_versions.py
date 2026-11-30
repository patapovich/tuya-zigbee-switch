"""The file version order of a 1 MB map board (helper_scripts/check_ota_versions.py; board.mk
check-ota-versions, tests in test_flash_map_1m.py): a build must be above every known version
of the board's transition types, and a normal build above every known one of the board's own
type too, so that the units on them are offered it (the 1 MB plan, section 5.3 and decision
11)."""
import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
CHECK = ROOT / "helper_scripts" / "check_ota_versions.py"


def run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-I", str(CHECK), *args], capture_output=True,
                          text=True)


def index(tmp_path: Path, name: str, entries: list[tuple[int, int]]) -> str:
    p = tmp_path / name
    p.write_text(json.dumps([{"fileName": f"f{i}.zigbee", "imageType": t, "fileVersion": v}
                             for i, (t, v) in enumerate(entries)]))
    return str(p)


def test_above_every_entry_of_the_types_in_every_index(tmp_path):
    a = index(tmp_path, "a.json", [(47120, 0x11033105), (47123, 0x11040000)])
    b = index(tmp_path, "b.json", [(47121, 0x11033110), (47120, 0xFFFFFFFF)])
    res = run("--file-version", "0x11033111", "--types", "47120", "47121", "--index", a, b)
    assert res.returncode == 0, res.stderr
    assert "highest 0x11033110, b.json: f0.zigbee" in res.stdout
    res = run("--file-version", "0x11033110", "--types", "47120", "47121", "--index", a, b)
    assert res.returncode == 1 and "not above 0x11033110 (b.json: f0.zigbee)" in res.stderr


def test_every_offending_version_is_told(tmp_path):
    res = run("--file-version", "0x11033105", "--types", "47120",
              "--known", "0x11033105", "0x11033112", "0x11033100")
    assert res.returncode == 1
    assert res.stderr.count("is not above") == 2


def test_a_missing_or_empty_index_is_no_entry(tmp_path):
    (tmp_path / "empty.json").write_text("")
    res = run("--file-version", "0x11033105", "--types", "47120",
              "--index", str(tmp_path / "none.json"), str(tmp_path / "empty.json"))
    assert res.returncode == 0 and "no earlier 47120 build known" in res.stdout


@pytest.mark.parametrize("known, ok", [(None, False), ([], False), (["none"], True),
                                       (["0x11033100"], True)])
def test_need_known_wants_a_statement(known, ok):
    args = ["--file-version", "0x11033105", "--types", "47120", "--need-known"]
    if known is not None:
        args += ["--known", *known]
    res = run(*args)
    assert (res.returncode == 0) == ok, res.stderr
    if not ok:
        assert "KNOWN_OTA_VERSIONS=none" in res.stderr


@pytest.mark.parametrize("value", ["0xFFFFFFFF", "0"])
def test_a_forced_or_zero_version_is_no_builds_version(value):
    res = run("--file-version", value, "--types", "47120")
    assert res.returncode == 1 and "is not a build's version" in res.stderr


@pytest.mark.parametrize("args", [["--file-version", "0x100000000", "--types", "47120"],
                                  ["--file-version", "x", "--types", "47120"],
                                  ["--file-version", "0x1", "--types", "47120", "--known",
                                   "none", "0x2"]])
def test_bad_values_are_usage_errors(args):
    assert run(*args).returncode == 2


def test_the_own_type_counts_only_when_given(tmp_path):
    """--own-type (a normal build): its index entries count; one above fails, the same version
    passes (the build's own entry); without it (the transition) they do not count."""
    a = index(tmp_path, "a.json", [(47120, 0x11033105), (47123, 0x11033122)])
    base = ["--types", "47120", "47121", "--index", a]
    assert run("--file-version", "0x11033121", *base).returncode == 0
    res = run("--file-version", "0x11033121", *base, "--own-type", "47123")
    assert res.returncode == 1
    assert "is below 0x11033122 (a.json: f1.zigbee)" in res.stderr and "VERSION minor bump" in res.stderr
    res = run("--file-version", "0x11033122", *base, "--own-type", "47123")
    assert res.returncode == 0, res.stderr
    assert "above every known 47120/47121/47123 build (highest 0x11033122, a.json: f1.zigbee)" in \
        res.stdout
    assert run("--file-version", "0x11033123", *base, "--own-type", "47123").returncode == 0


def test_known_versions_of_the_own_type_are_strict(tmp_path):
    """A version stated on a unit (a bench build of the own type): strictly above it."""
    args = ["--types", "47120", "47121", "--own-type", "47123", "--known", "0x11033122"]
    res = run("--file-version", "0x11033122", *args)
    assert res.returncode == 1 and "is not above 0x11033122 (KNOWN_OTA_VERSIONS)" in res.stderr
    assert run("--file-version", "0x11033123", *args).returncode == 0


# --- the VERSION floor of a tree with a 1 MB map board ----------------------------------------

def test_a_tree_with_a_1m_map_board_is_version_1_2_0_or_above():
    """Bench builds of the 1 MB map with VERSION 1.1.3 file versions (0x1103312x) are on units.
    A build's default file version is VERSION + the depth from main (board.mk), and CI states no
    known versions before the transition is pinned: only VERSION >= 1.2.0 keeps every build of
    this tree above them. A merge that takes a lower VERSION from elsewhere must fail here."""
    db = yaml.safe_load((ROOT / "device_db.yaml").read_text())
    boards = sorted(name for name, dev in db.items()
                    if isinstance(dev, dict) and dev.get("flash_map") == "1M")
    assert boards, "no flash_map 1M board: drop this test with the map"
    version = tuple(int(x) for x in (ROOT / "VERSION").read_text().strip().split("."))
    assert version >= (1, 2, 0), f"VERSION {version} with 1 MB map boards {boards}"
