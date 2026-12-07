"""helper_scripts/firmware_change.py: py32-bump builds new module firmware only for a change
that can reach an image or an OTA index; otherwise the build branch keeps the build it holds,
and no unit is offered an update to the same firmware."""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "helper_scripts" / "firmware_change.py"

spec = importlib.util.spec_from_file_location("firmware_change", SCRIPT)
fc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fc)

BUILD = "1.2.0-81b92b4c"
RELEASE_URL = f"https://github.com/o/r/releases/download/zdms16-2-{BUILD}/MODULE_AVATTO_ZDMS16_2-tlc_switch-{BUILD}.zigbee"


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True,
                          text=True).stdout.strip()


def write(repo: Path, path: str, text: str = "x\n") -> None:
    f = repo / path
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text, encoding="utf-8")


def commit(repo: Path, message: str) -> str:
    git(repo, "add", "-A")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", message)
    return git(repo, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path):
    """home-dimmer (base), and a build branch cut from it that holds a finished build."""
    r = tmp_path / "r"
    r.mkdir()
    git(r, "init", "-q", "-b", "home-dimmer")
    write(r, "src/main.c")
    write(r, "docs/updating.md")
    write(r, "zigbee2mqtt/ota/index_router.json", "[]\n")
    base = commit(r, "base")
    git(r, "checkout", "-qb", "build")
    for suffix in (".bin", ".zigbee", "-from_tuya.zigbee"):
        write(r, f"bin/router/MODULE_AVATTO_ZDMS16_2/tlc_switch-{BUILD}{suffix}")
    write(r, "zigbee2mqtt/ota/index_router.json", json.dumps([{"url": RELEASE_URL}]))
    commit(r, "the build")
    git(r, "checkout", "-q", "home-dimmer")
    return r, base


def decide(r: Path, base: str, ref: str = "build") -> tuple[str, str]:
    p = subprocess.run([sys.executable, "-I", str(SCRIPT), "--base", base, "--build-branch", ref],
                       capture_output=True, text=True, cwd=r)
    assert p.returncode == 0, p.stderr
    return p.stdout.strip(), p.stderr


@pytest.mark.parametrize("path", [
    "docs/updating.md", "docs/new_page.md", "tests/test_x.py", "readme.md",
    "helper_scripts/templates/zha_quirk.py.jinja", "helper_scripts/make_zha_quirk.py",
    "helper_scripts/make_z2m_custom_converters.py", "zha/switch_quirk.py",
    "zigbee2mqtt/converters/switch_custom.js", ".github/workflows/test.yml",
    "helper_scripts/home_dimmer_changelog.py",
])
def test_a_change_of_docs_converter_or_quirk_keeps_the_build(repo, path):
    r, base = repo
    write(r, path, "changed\n")
    commit(r, "no firmware")
    verdict, why = decide(r, base)
    assert verdict == f"keep {BUILD}", why


@pytest.mark.parametrize("path", [
    "src/main.c", "src/zigbee/secondary_mcu_image.c", "device_db.yaml", "board.mk", "VERSION",
    "NVM_MIGRATIONS_VERSION", "Makefile", "tools.mk", "zigbee2mqtt/ota/pinned_router.json",
    "helper_scripts/make_z2m_ota_index.py", "helper_scripts/ota_release_assets.py",
    "requirements.txt", "a_new_top_level_file",
    "docsx/not_docs.md",  # a prefix match needs the whole directory name
])
def test_a_change_that_can_reach_an_image_or_an_index_builds(repo, path):
    r, base = repo
    write(r, path, "changed\n")
    commit(r, "firmware")
    verdict, why = decide(r, base)
    assert verdict == "build" and path in why


def test_a_file_moved_out_of_the_docs_builds(repo):
    r, base = repo
    git(r, "mv", "docs/updating.md", "src/updating.md")
    commit(r, "moved")
    assert decide(r, base)[0] == "build"


def test_nothing_changed_keeps_the_build(repo):
    r, base = repo
    assert decide(r, base)[0] == f"keep {BUILD}"


def test_a_build_branch_without_a_finished_build_builds(repo):
    r, base = repo
    write(r, "docs/updating.md", "changed\n")
    commit(r, "docs")
    # the build branch as a failed build leaves it: cut, no images
    git(r, "branch", "cut", base)
    verdict, why = decide(r, "HEAD~1", "cut")
    assert verdict == "build" and "0 builds" in why
    # images, but the index never moved to their release (the publish did not finish)
    git(r, "checkout", "-q", "build")
    write(r, "zigbee2mqtt/ota/index_router.json", json.dumps(
        [{"url": f"https://raw.githubusercontent.com/o/r/abc/bin/tlc_switch-{BUILD}.zigbee"}]))
    commit(r, "frozen links only")
    git(r, "checkout", "-q", "home-dimmer")
    verdict, why = decide(r, "HEAD~1", "build")
    assert verdict == "build" and "release zdms16-2-" in why


def test_two_builds_in_the_image_folder_build(repo):
    r, base = repo
    git(r, "checkout", "-q", "build")
    write(r, "bin/router/MODULE_AVATTO_ZDMS16_2/tlc_switch-1.2.0-0db0bef9.bin")
    commit(r, "two")
    git(r, "checkout", "-q", "home-dimmer")
    verdict, why = decide(r, base)
    assert verdict == "build" and "2 builds" in why


def test_a_git_failure_builds(repo):
    r, _ = repo
    verdict, why = decide(r, "not-a-commit")
    assert verdict == "build" and "git failed" in why


def test_the_no_firmware_list_is_well_formed():
    assert len(set(fc.NO_FIRMWARE)) == len(fc.NO_FIRMWARE)
    for p in fc.NO_FIRMWARE:
        assert not p.startswith("/") and p.strip() == p
        listed = ROOT / p.rstrip("/")
        assert listed.exists(), f"{p} is listed but does not exist"
    # nothing that goes into an image is listed (board.mk's own list of image inputs)
    for path in ("src/x.c", "device_db.yaml", "board.mk", "VERSION", "NVM_MIGRATIONS_VERSION",
                 "zigbee2mqtt/ota/index_router.json", "zigbee2mqtt/ota/pinned_router.json",
                 "bin/router/MODULE_AVATTO_ZDMS16_2/x.bin"):
        assert not fc.no_firmware(path), path
