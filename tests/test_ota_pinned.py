"""The pinned OTA entries: the 1 MB flash map's transition build of the ZDMS16-2, published once
and kept in the Zigbee2MQTT index for good, while CI empties the index at every run.

- helper_scripts/make_z2m_ota_index.py --pinned: a pinned entry file merged into an index file;
  an entry of the index that offers an image to the same units (same image type and
  manufacturer code, a manufacturer name in common) wins; a run again adds nothing; links that
  name a branch, entries without their fields and two pinned entries for the same units are
  refused.
- tools.mk merge_pinned_ota_index and build.yml: the merge after the builds, the release step
  told about the pinned files.
- The whole way, GitHub faked: a TRANSITION=1 build's entries into the pinned files, its release
  (ota_release_assets.py with the pinned files as index files), then a later normal build's CI
  run: index emptied, built, pinned entries merged, its own release only, the transition's
  release never pruned, and the version order check against the pinned file."""
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from test_flash_map_1m import ZDMS16_2, TYPE_1M, TRANSITION_FILES, PIN, PIN_RAW, fake_ota_file, run_board_mk
from test_flash_map_1m import board_dir  # noqa: F401  (fixture)
from test_ota_release_assets import FakeGitHub

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "helper_scripts" / "make_z2m_ota_index.py"

spec = importlib.util.spec_from_file_location("make_z2m_ota_index", SCRIPT)
idx = importlib.util.module_from_spec(spec)
spec.loader.exec_module(idx)
spec = importlib.util.spec_from_file_location("ota_release_assets_p",
                                              ROOT / "helper_scripts" / "ota_release_assets.py")
ora = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ora)

REPO = "someone/tuya-zigbee-switch"
NAMES = ["_TZE284_jtbgusdc", "_TZE204_jtbgusdc", "_TZE204_o9gyszw2", "jtbgusdc"]
REL = f"https://github.com/{REPO}/releases/download/zdms16-2-1.1.3-aaaaaaa1"


def entry(name: str, image_type: int, version: int = 0x11033110, code: int = 4417,
          names: list[str] | None = NAMES, url: str | None = None) -> dict:
    e = {"fileName": name, "fileVersion": version, "fileSize": 100,
         "url": url or f"{REL}/{name}", "imageType": image_type, "manufacturerCode": code,
         "sha512": hashlib.sha512(name.encode()).hexdigest(), "otaHeaderString": "Telink OTA Image"}
    if names is not None:
        e["manufacturerName"] = list(names)
    return e


PINNED = [entry("t-to1m.zigbee", 47120), entry("t-to1m-47121.zigbee", 47121),
          entry("t-to1m-from_tuya.zigbee", 54179, 0xFFFFFFFF)]
NORMAL = [entry("n.zigbee", TYPE_1M, 0x11033111), entry("n-from_tuya.zigbee", 54179, 0xFFFFFFFF),
          entry("o.zigbee", 47122, 0x11033111, names=["_TZ3210_3mpwqzuu", "3mpwqzuu"])]


# --- merge_pinned ---------------------------------------------------------------------------

def test_the_transition_entries_are_added_the_builds_own_from_tuya_wins():
    merged, added, left = idx.merge_pinned(NORMAL, PINNED)
    assert merged == NORMAL + PINNED[:2]
    assert added == ["t-to1m.zigbee", "t-to1m-47121.zigbee"] and left == ["t-to1m-from_tuya.zigbee"]


def test_the_transitions_from_tuya_is_the_conversion_when_the_build_has_none():
    """Decision 13 of the 1 MB plan: once the normal build makes no from_tuya file (over its
    0x37000 limit), the pinned transition's is the stock conversion."""
    without = [e for e in NORMAL if e["imageType"] != 54179]
    merged, added, _ = idx.merge_pinned(without, PINNED)
    assert merged == without + PINNED and len(added) == 3


def test_the_untested_names_entries_leave_the_pinned_merge_as_it_was():
    """A board with untested names (device_db untested: the fjms2pi9 ZDMS16-2 names, the
    ZDMS16-1) has a from_tuya entry of their own (make_z2m_ota_index.py from_tuya_entries). The
    tested names' entry still stands for the pinned transition's from_tuya; an untested names'
    entry does not (other units), so without the tested one the pinned conversion comes back."""
    untested = [{**entry("n-from_tuya.zigbee", 54179, 0xFFFFFFFF,
                         names=["_TZE204_fjms2pi9", "_TZE284_fjms2pi9"]),
                 "minFileVersion": 74, "maxFileVersion": 78, "releaseNotes": "UNTESTED"},
                {**entry("m-from_tuya.zigbee", 54179, 0xFFFFFFFF, names=["_TZE284_nqqylykc"]),
                 "minFileVersion": 74, "maxFileVersion": 78, "releaseNotes": "UNTESTED"}]
    merged, added, left = idx.merge_pinned(NORMAL + untested, PINNED)
    assert merged == NORMAL + untested + PINNED[:2] and left == ["t-to1m-from_tuya.zigbee"]
    without = [e for e in NORMAL if e["imageType"] != 54179] + untested
    merged, added, left = idx.merge_pinned(without, PINNED)
    assert merged == without + PINNED and left == []


def test_the_pinned_files_offer_nothing_to_an_untested_name():
    """The transition files are a ZDMS16-2 image for units on its 512 KB-map builds: no pinned
    entry names an untested board's stock name (no such unit runs this firmware; its
    conversion is the normal build's from_tuya entry, with the warning and the version bounds)."""
    db = yaml.safe_load((ROOT / "device_db.yaml").read_text())
    untested = {b["stock_manufacturer_name"] for b in db.values() if b.get("untested")}
    assert len(untested) == 16     # 8 ZDMS16 names, 8 experimental TS110E names (3 one-channel, 2 klt)
    for name in ("pinned_router.json", "pinned_router-FORCE.json"):
        f = ROOT / "zigbee2mqtt" / "ota" / name
        if not f.exists():
            continue
        for e in json.loads(f.read_text() or "[]"):
            assert not untested & set(e.get("manufacturerName") or []), e["fileName"]


def test_a_run_again_adds_nothing():
    once, _, _ = idx.merge_pinned(NORMAL, PINNED)
    twice, added, left = idx.merge_pinned(once, PINNED)
    assert twice == once and added == [] and len(left) == 3


@pytest.mark.parametrize("names, stands", [
    (NAMES, True),
    (["jtbgusdc", "_TZE204_new"], True),       # a name in common: the same units
    (["_TZE204_other"], False),                # other units
    (None, False),                             # one names units, the other none
])
def test_stands_for_needs_type_code_and_a_name_in_common(names, stands):
    p = entry("t-to1m-from_tuya.zigbee", 54179, 0xFFFFFFFF)
    assert idx.stands_for(entry("x", 54179, names=names), p) == stands
    assert not idx.stands_for(entry("x", 54180, names=names), p)          # another type
    assert not idx.stands_for(entry("x", 54179, code=4418, names=names), p)  # another code
    assert idx.stands_for(entry("x", 1, names=None), entry("y", 1, names=None))


@pytest.mark.parametrize("bad, message", [
    ({"url": "https://github.com/o/r/raw/refs/heads/home-dimmer_build/bin/x/t-to1m.zigbee"},
     "names no release or commit"),
    ({"url": "https://raw.githubusercontent.com/o/r/home-dimmer/bin/x/t-to1m.zigbee"},
     "names no release or commit"),
    ({"url": f"{REL}/other.zigbee"}, "is not of t-to1m.zigbee"),
    ({"sha512": None}, "no sha512"),
    ({"imageType": None}, "no imageType"),
])
def test_bad_pinned_entries_are_refused(bad, message):
    e = entry("t-to1m.zigbee", 47120)
    for k, v in bad.items():
        if v is None:
            del e[k]
        else:
            e[k] = v
    assert any(message in p for p in idx.pinned_problems([e]))


@pytest.mark.parametrize("url", [
    f"{REL}/t-to1m.zigbee",
    "https://github.com/o/r/raw/" + "a" * 40 + "/bin/router/B/t-to1m.zigbee",
    "https://raw.githubusercontent.com/o/r/" + "b" * 40 + "/bin/router/B/t-to1m.zigbee",
])
def test_release_and_commit_links_are_taken(url):
    assert idx.pinned_problems([entry("t-to1m.zigbee", 47120, url=url)]) == []


def test_two_pinned_entries_for_the_same_units_are_refused():
    problems = idx.pinned_problems([entry("a-to1m.zigbee", 47120), entry("b-to1m.zigbee", 47120)])
    assert any("stands for the same units as a-to1m.zigbee" in p for p in problems)
    assert idx.pinned_problems({"x": 1}) == ["not a list of index entries"]
    assert idx.pinned_problems(PINNED) == []


# --- the script ---------------------------------------------------------------------------

def merge(pinned: Path, index: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), "--pinned", str(pinned), str(index)],
                          capture_output=True, text=True)


def test_cli_merges_in_the_generators_format(tmp_path):
    index, pinned = tmp_path / "index_router.json", tmp_path / "pinned_router.json"
    index.write_text(json.dumps(NORMAL, indent=2))
    pinned.write_text(json.dumps(PINNED, indent=2))
    res = merge(pinned, index)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "added: t-to1m.zigbee, t-to1m-47121.zigbee; left out" in res.stdout
    assert index.read_text() == json.dumps(NORMAL + PINNED[:2], indent=2)   # as make_z2m_ota_index writes
    text = index.read_text()
    assert merge(pinned, index).returncode == 0 and index.read_text() == text


def test_cli_without_a_pinned_file_changes_nothing(tmp_path):
    index = tmp_path / "index_router.json"
    res = merge(tmp_path / "pinned_router.json", index)
    assert res.returncode == 0 and "no pinned entries" in res.stdout
    assert not index.exists()


def test_cli_refuses_a_bad_pinned_file_and_leaves_the_index(tmp_path):
    index, pinned = tmp_path / "index_router.json", tmp_path / "pinned_router.json"
    index.write_text("[]")
    pinned.write_text(json.dumps([entry("t-to1m.zigbee", 47120,
                                        url="https://github.com/o/r/raw/refs/heads/x/bin/t-to1m.zigbee")]))
    res = merge(pinned, index)
    assert res.returncode == 1 and "names no release or commit" in res.stdout
    assert index.read_text() == "[]"


def test_the_committed_pinned_files_are_sound():
    for f in sorted((ROOT / "zigbee2mqtt" / "ota").glob("pinned_*.json")):
        assert idx.pinned_problems(json.loads(f.read_text())) == [], f


def test_tools_mk_merges_all_four_index_files(tmp_path):
    d = tmp_path / "tree"
    (d / "helper_scripts").mkdir(parents=True)
    (d / "zigbee2mqtt" / "ota").mkdir(parents=True)
    shutil.copy(ROOT / "tools.mk", d)
    shutil.copy(SCRIPT, d / "helper_scripts")
    ota = d / "zigbee2mqtt" / "ota"
    for name in ("router", "router-FORCE", "end_device", "end_device-FORCE"):
        (ota / f"index_{name}.json").write_text("[]")
    (ota / "pinned_router.json").write_text(json.dumps(PINNED, indent=2))
    (ota / "pinned_end_device-FORCE.json").write_text(json.dumps([entry("e-forced.zigbee", 9)], indent=2))
    res = subprocess.run(["make", "-s", "-f", "tools.mk", "merge_pinned_ota_index"], cwd=d,
                         capture_output=True, text=True)
    assert res.returncode == 0, res.stdout + res.stderr
    assert [e["fileName"] for e in json.loads((ota / "index_router.json").read_text())] == \
        [e["fileName"] for e in PINNED]
    assert [e["fileName"] for e in json.loads((ota / "index_end_device-FORCE.json").read_text())] == \
        ["e-forced.zigbee"]
    for name in ("router-FORCE", "end_device"):
        assert (ota / f"index_{name}.json").read_text() == "[]"
    (ota / "pinned_router-FORCE.json").write_text("{}")             # a broken pinned file stops CI
    res = subprocess.run(["make", "-s", "-f", "tools.mk", "merge_pinned_ota_index"], cwd=d,
                         capture_output=True, text=True)
    assert res.returncode != 0


def test_build_yml_merges_after_the_builds_and_tells_the_release_step():
    wf = yaml.safe_load((ROOT / ".github" / "workflows" / "build.yml").read_text())
    steps = wf["jobs"]["build"]["steps"]
    names = [s.get("name") for s in steps]
    merge_at = names.index("Merge the pinned OTA entries")
    # the build step: home-dimmer's, or on home-dimmer_build the one fork-ci puts in its place
    build_at = next(i for i, n in enumerate(names)
                    if n == "Build for all boards" or str(n).endswith("(fork build branch)"))
    assert names.index("Clear out index files") < build_at < merge_at
    assert merge_at < names.index("Commit changes") < names.index("Publish OTA images as release assets")
    assert "make tools/merge_pinned_ota_index" in steps[merge_at]["run"]
    # not next to the build step, which the fork-ci commit replaces on the build branch (its
    # cherry-pick would conflict): right before the commit
    assert merge_at > build_at + 1
    assert names[merge_at + 1] == "Commit changes"
    publish = steps[names.index("Publish OTA images as release assets")]["run"]
    assert ("PINNED=(--pinned zigbee2mqtt/ota/pinned_router.json "
            "--pinned zigbee2mqtt/ota/pinned_router-FORCE.json)") in publish
    calls = publish.split("python3 helper_scripts/ota_release_assets.py")[1:]
    # a release per image line: the ZDMS16's, the TS110E's, the one-channel TS110E's and the klt
    # TS110E names' (the last two experimental)
    assert len(calls) == 4 and all('"${PINNED[@]}"' in c for c in calls)
    assert [re.search(r"--tag-prefix (\S+)", c).group(1) for c in calls] == ["zdms16-2", "ts110e-3mpwqzuu",
                                                                           "ts110e-1ch", "ts110e-klt"]
    assert "--bin-dir bin/router/MODULE_TUYA_TS110E_1CH_K1MSUVG6 " in calls[2]
    # the two klt images in one release, each board labelled (so a build without one of them stops)
    for board in ("MODULE_TUYA_TS110E_KLT_PAGAJPOG", "MODULE_TUYA_TS110E_KLT_1CH_NGQK6JIA"):
        assert f"--bin-dir bin/router/{board} " in calls[3] and f'--board-label "{board}=' in calls[3]
    assert "ts110e.md#klt-names-experimental" in calls[3] and '--carried-image ""' in calls[3]
    # their release texts name the index that offers the conversion; that index is written again
    # after the last call, from the default one with its links at the release assets
    for call in calls[2:]:
        assert '--index-url "${INDEX_URL%.json}-EXPERIMENTAL.json"' in call
    assert publish.rindex("\nmake tools/experimental_ota_index\n") > publish.rindex("ota_release_assets.py")


@pytest.mark.parametrize("ref, commits", [("fork-ci", 1), ("fork-ci-siblings", 1), ("fork-ci-ts110e", 1),
                                          ("fork-ci-ts110e-1ch", 2)])
def test_the_fork_ci_commit_still_cherry_picks_onto_build_yml(ref, commits, tmp_path):
    """py32-bump cuts home-dimmer_build from home-dimmer and cherry-picks fork-ci (its build step
    of the build branch): a 3-way merge of that commit onto this build.yml has no conflict.
    Where the fork's branch is there (a clone of the fork). fork-ci-ts110e-1ch is two commits:
    fork-ci-ts110e's and the one-channel TS110E board in its loop."""
    def show(rev):
        r = subprocess.run(["git", "-C", str(ROOT), "show", f"{rev}:.github/workflows/build.yml"],
                           capture_output=True)
        return r.stdout if r.returncode == 0 else None
    base, theirs = show(f"{ref}~{commits}"), show(ref)
    if base is None or theirs is None:
        pytest.skip(f"no {ref} branch here")
    files = {}
    for name, data in (("ours", (ROOT / ".github" / "workflows" / "build.yml").read_bytes()),
                       ("base", base), ("theirs", theirs)):
        files[name] = tmp_path / f"{name}.yml"
        files[name].write_bytes(data)
    res = subprocess.run(["git", "merge-file", "-p", str(files["ours"]), str(files["base"]),
                          str(files["theirs"])], capture_output=True, text=True)
    assert res.returncode == 0, f"{res.returncode} conflict(s)"
    merged = yaml.safe_load(res.stdout)
    names = [s.get("name") for s in merged["jobs"]["build"]["steps"]]
    build = next(i for i, n in enumerate(names) if n and "(fork build branch)" in n)
    assert build < names.index("Merge the pinned OTA entries") < names.index("Commit changes")


# --- the whole way ------------------------------------------------------------------------

def test_publish_the_transition_then_a_later_ci_run(board_dir, tmp_path):  # noqa: F811
    d = board_dir
    shutil.copy(ROOT / "tools.mk", d)
    shutil.copy(ROOT / "helper_scripts" / "ota_release_assets.py", d / "helper_scripts")
    shutil.copy(ROOT / "helper_scripts" / "home_dimmer_changelog.py", d / "helper_scripts")
    ota = d / "zigbee2mqtt" / "ota"
    board = ZDMS16_2[0]
    bin_dir = f"bin/router/{board}"
    for name in ("router", "router-FORCE", "end_device", "end_device-FORCE"):
        (ota / f"index_{name}.json").write_text("[]")

    # 1. the frozen transition (TRANSITION=1, a clean tree): its entries into the pinned files
    t_build = "1.1.3-aaaaaaa1"
    for name, t in TRANSITION_FILES:
        fake_ota_file(d / bin_dir / f"tlc_switch-{t_build}{name}.zigbee", t, 0x11033110)
    res, _ = run_board_mk(d, ["update-indexes"], board, TRANSITION="1", VERSION_STR=t_build, **PIN)
    assert res.returncode == 0, res.stdout + res.stderr
    pinned, pinned_force = ota / "pinned_router.json", ota / "pinned_router-FORCE.json"
    urls = [e["url"] for e in json.loads(pinned.read_text())]
    assert all(u.startswith(PIN_RAW + bin_dir + "/") for u in urls), urls    # at the commit, of the fork
    assert idx.pinned_problems(json.loads(pinned.read_text())) == []        # permanent already
    repo = PIN["OTA_REPO"]

    # 2. its release, with the pinned files as the index files: links moved to it, the release
    # at the commit they name
    gh = FakeGitHub()
    commit = PIN["GIT_COMMIT"]
    assert ora.main([str(pinned), str(pinned_force), "--repo", repo, "--tag-prefix", "zdms16-2",
                     "--name", "AVATTO ZDMS16-2", "--bin-dir", bin_dir, "--commit", commit,
                     "--carried-image", ""], gh=gh, root=d) == 0
    t_tag = f"zdms16-2-{t_build}"
    assert gh.calls == [("create", t_tag, commit,
                         sorted(f"tlc_switch-{t_build}{n}.zigbee" for n, _ in TRANSITION_FILES))]
    rel = gh.releases_[t_tag]
    assert rel["title"].endswith(", 1 MB flash map transition")
    assert "The 1 MB flash map's transition build, kept for good" in rel["body"]
    assert f"- `tlc_switch-{t_build}-to1m-47121.zigbee`: update from the 512 KB flash map builds of " \
           "image type 47121 to the 1 MB map" in rel["body"]
    assert f"- `tlc_switch-{t_build}-to1m-from_tuya.zigbee`: conversion from the Tuya stock firmware" \
           in rel["body"]
    for f in (pinned, pinned_force):
        es = json.loads(f.read_text())
        assert all(e["url"] == ora.release_url(repo, t_tag, e["fileName"]) for e in es)
        assert idx.pinned_problems(es) == []
    # the pinned files are committed; the transition's bin files are gone at the next build
    shutil.rmtree(d / "bin")

    # 3. a later CI run: the index emptied, the normal build (above the transition), merged
    n_build = "1.1.3-bbbbbbb2"
    for name, t in [("", TYPE_1M), ("-forced", TYPE_1M), ("-from_tuya", 54179)]:
        fake_ota_file(d / bin_dir / f"tlc_switch-{n_build}{name}.zigbee", t, 0x11033112)
    res, calls = run_board_mk(d, ["generate-ota-files"], board, FILE_VERSION="0x11033110")
    assert res.returncode != 0 and "not above 0x11033110 (pinned_router.json" in res.stderr  # rule 2
    res, calls = run_board_mk(d, ["generate-ota-files", "update-indexes"], board,
                              FILE_VERSION="0x11033112", VERSION_STR=n_build)
    assert res.returncode == 0, res.stdout + res.stderr
    raw = f"https://github.com/{repo}/raw/" + "d" * 40
    for name in ("index_router.json", "index_router-FORCE.json"):      # CI froze the links
        f = ota / name
        f.write_text(json.dumps([{**e, "url": raw + e["url"][e["url"].index("/bin/"):]}
                                 for e in json.loads(f.read_text())], indent=2))
    res = subprocess.run(["make", "-s", "-f", "tools.mk", "merge_pinned_ota_index"], cwd=d,
                         capture_output=True, text=True)
    assert res.returncode == 0, res.stdout + res.stderr
    index = json.loads((ota / "index_router.json").read_text())
    force = json.loads((ota / "index_router-FORCE.json").read_text())
    assert sorted(e["fileName"] for e in index) == sorted([
        f"tlc_switch-{n_build}.zigbee", f"tlc_switch-{n_build}-from_tuya.zigbee",
        f"tlc_switch-{t_build}-to1m.zigbee", f"tlc_switch-{t_build}-to1m-47121.zigbee"])
    assert sorted(e["fileName"] for e in force) == sorted([
        f"tlc_switch-{n_build}-forced.zigbee", f"tlc_switch-{t_build}-to1m-forced.zigbee",
        f"tlc_switch-{t_build}-to1m-47121-forced.zigbee"])

    # 4. its release step: its own files only, the pinned entries as they are, the transition's
    # release kept by the prune (never downloaded, beyond the newest)
    gh.clock += 1
    for i in range(3):
        tag = f"zdms16-2-1.1.3-0000000{i}"
        gh.releases_[tag] = {"tag_name": tag, "draft": False, "created_at": f"2026-11-10T00:00:0{i}Z",
                             "assets": [{"download_count": 0}]}
    gh.calls.clear()
    before = {e["fileName"]: e for e in index if "-to1m" in e["fileName"]}
    args = [str(ota / "index_router.json"), str(ota / "index_router-FORCE.json"), "--repo", repo,
            "--tag-prefix", "zdms16-2", "--name", "AVATTO ZDMS16-2", "--bin-dir", bin_dir,
            "--commit", "e" * 40, "--carried-image", "", "--keep", "1"]
    with pytest.raises(SystemExit, match="no single file"):         # without --pinned: refused
        ora.main(args, gh=gh, root=d)
    assert gh.calls == []
    assert ora.main(args + ["--pinned", str(pinned), "--pinned", str(pinned_force)], gh=gh, root=d) == 0
    n_tag = f"zdms16-2-{n_build}"
    assert gh.calls[0] == ("create", n_tag, "d" * 40, sorted(
        f"tlc_switch-{n_build}{k}.zigbee" for k in ("", "-forced", "-from_tuya")))
    deleted = sorted(c[1] for c in gh.calls if c[0] == "delete")
    assert deleted == [f"zdms16-2-1.1.3-0000000{i}" for i in range(3)]
    assert t_tag in gh.releases_ and n_tag in gh.releases_
    after = json.loads((ota / "index_router.json").read_text())
    assert {e["fileName"]: e for e in after if "-to1m" in e["fileName"]} == before
    assert all(e["url"] == ora.release_url(repo, n_tag, e["fileName"]) for e in after
               if n_build in e["fileName"])


def test_prune_spares_every_release_a_link_names():
    def rel(tag, t):
        return {"tag_name": tag, "created_at": f"2026-11-{t:02d}T00:00:00Z", "draft": False,
                "assets": [{"download_count": 0}]}
    releases = [rel(f"zdms16-2-1.1.3-{i:08x}", i) for i in range(1, 6)]
    spare = ora.linked_tags([f"https://github.com/{REPO}/releases/download/zdms16-2-1.1.3-00000001/a",
                             f"https://github.com/other/repo/releases/download/zdms16-2-1.1.3-00000002/a",
                             "https://github.com/x/y/raw/" + "a" * 40 + "/bin/a"], REPO)
    assert spare == {"zdms16-2-1.1.3-00000001"}
    assert ora.to_prune(releases, "zdms16-2", 1, "zdms16-2-1.1.3-00000005", spare) == \
        [f"zdms16-2-1.1.3-{i:08x}" for i in (4, 3, 2)]
