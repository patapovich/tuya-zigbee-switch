"""Publish a build's OTA images as GitHub release assets and point the OTA index files at them.

patapovich fork, home-dimmer_build only (build.yml runs it after the firmware commit). GitHub
counts the downloads of release assets (download_count) but not those of raw files, which the
index named until now.

Zigbee2MQTT (zigbee-herdsman fetchFirmware) downloads an image with a plain fetch(), which
follows the 302 of github.com/<repo>/releases/download/<tag>/<file> to the asset host. The
asset is the same file, so the sha512 of the index entry still matches. Only the url fields
change: the index files stay where they are (users' Zigbee2MQTT settings name them).

Steps; each can be run again, nothing is overwritten:
1. the entries of the index files whose image is a raw link into this repo's bin/ (entries of
   other repos are left alone), each matched to its file in this checkout by name and sha512;
   with --bin-dir only those of that board's directory (every board names its files
   tlc_switch-<build>[-to1m[-<type>]][-from_tuya|-forced].zigbee: one run per release, each
   with its own --tag-prefix). A --bin-dir per board puts the images of more than one board
   into one release: each asset is then named <board>-<file name>
   (e.g. MODULE_AVATTO_ZDMS16_1-tlc_switch-1.2.0-12345678-from_tuya.zigbee); a release of one
   board keeps the plain file names;
2. one release per build, tag <prefix>-<build> at the commit the raw links pin (else --commit);
3. the files the release lacks are uploaded, then every asset's size and sha256 digest is
   checked against the file (GitHub's digest, so the check downloads nothing and counts nothing);
4. the url fields become the release download links (of the entries with the file's name and
   sha512 only: another board's file of the same name keeps its link);
5. with --keep N, releases of this prefix older than the N newest that nobody downloaded are
   deleted; their tags stay, so the commits (and old raw links) stay too. A release that an
   entry of the index files or of the --pinned files links to is never deleted.

Pinned entries (--pinned zigbee2mqtt/ota/pinned_router.json ...; make_z2m_ota_index.py) are
images of an earlier build that stay in the index for good: the 1 MB flash map's transition
build of the ZDMS16-2 (board.mk TRANSITION=1, -to1m files), which every unit still on the
512 KB map must find. A build's run leaves them alone (they are not its images, and their files
are no longer in the checkout) and keeps their release. The transition itself is published once
(only with the owner's word), in a clone whose origin is the fork (board.mk counts the version's
depth from origin/main, as CI does), on a local branch at the home-dimmer commit to freeze, never
home-dimmer_build: py32-bump makes that branch again at every build (home-dimmer + the fork-ci
commit), and a build of it is deeper than the next CI builds. A clean tree, a release build (no
MCU_DUMP=1 or DEBUG=1: file names with -debug, never published), no FILE_VERSION given:

1. the version: check-ota-versions (board.mk) wants it above every 512 KB build on a unit or in
   the index (KNOWN_OTA_VERSIONS states the units'). If the depth does not put it there, bump
   VERSION's minor in that commit (1.1.3 -> 1.2.0, decision 11 b of the 1 MB plan): it and every
   later build are then above every 1.1.x build. Never an explicit FILE_VERSION: every later CI
   build (its depth version, no FILE_VERSION) would be below it, and check-ota-versions would
   fail them all; update-indexes refuses it. Push the commit to home-dimmer (the release is
   tagged at it). If units run explicitly versioned 1 MB builds (47123 bench builds, above the
   depth), the bump must come earlier, in the first commit that brings the 1 MB map to
   home-dimmer: CI's check knows no such version (no KNOWN_OTA_VERSIONS, an emptied index), so
   CI's normal builds would pass it and be older than those units' builds;
2. build it and write its entries into the pinned files (update-indexes refuses each of the
   above, and links at the commit: OTA_REPO):

    BOARD=MODULE_AVATTO_ZDMS16_2 TRANSITION=1 KNOWN_OTA_VERSIONS="<versions on units> | none" \
        OTA_REPO=<owner/repo> make board/build-firmware board/generate-ota-files board/update-indexes

3. its release, with the pinned files as the index files (tag <prefix>-<build> at that commit,
   its files uploaded from bin/ and checked; the links move there):

    python3 helper_scripts/ota_release_assets.py --repo <owner/repo> --tag-prefix zdms16-2 \
        --name "AVATTO ZDMS16-2" --bin-dir bin/router/MODULE_AVATTO_ZDMS16_2 \
        --commit "$(git rev-parse HEAD)" \
        zigbee2mqtt/ota/pinned_router.json zigbee2mqtt/ota/pinned_router-FORCE.json

4. commit only the two pinned files, to home-dimmer (on top of that commit), and push. Pinned
   files committed on home-dimmer_build would be gone at its next build. From then on every
   build must be above the transition's file version (board.mk check-ota-versions reads them):
   CI's next build is (home-dimmer one deeper, + fork-ci).

The fork-ci commit (build.yml's build step of the build branch) must still cherry-pick onto
home-dimmer's build.yml: build.yml keeps the pinned merge away from that step.
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import shutil
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_dimmer_changelog as hdc  # noqa: E402

RAW = re.compile(
    r"^https://(?:github\.com/(?P<o1>[^/]+)/(?P<r1>[^/]+)/raw/"
    r"|raw\.githubusercontent\.com/(?P<o2>[^/]+)/(?P<r2>[^/]+)/)"
    r"(?P<ref>[0-9a-f]{40}|refs/heads/.+?)/(?P<path>bin/.+)$")
# <name>-<build>[-to1m[-<image type>]][-from_tuya|-forced].zigbee (board.mk): kind "", "forced",
# "from_tuya", "to1m", "to1m-forced", "to1m-from_tuya", "to1m-<type>", "to1m-<type>-forced"
FILE = re.compile(r"^.+-(?P<build>[0-9]+\.[0-9]+\.[0-9]+-[0-9a-f]{7,16})"
                  r"(?:-(?P<kind>(?:to1m(?:-[0-9]+)?(?:-forced|-from_tuya)?)|from_tuya|forced))?\.zigbee$")
CARRIES = re.compile(r"own MCU firmware: version ([0-9]+\.[0-9]+\.[0-9]+)")
KINDS = {
    None: "update from an earlier build of this firmware",
    "from_tuya": "conversion from the Tuya stock firmware",
    "forced": "the same firmware with OTA version 0xFFFFFFFF, for the force index",
}
FORCED_TEXT = ", with OTA version 0xFFFFFFFF, for the force index"
RELEASE_LINK = re.compile(r"^https://github\.com/(?P<repo>[^/]+/[^/]+)/releases/download/(?P<tag>[^/]+)/")


def kind_text(kind: str | None) -> str:
    """What a file of this kind is for, in the release text."""
    if kind is None or not kind.startswith("to1m"):
        return KINDS[kind]
    m = re.fullmatch(r"to1m(?:-(?P<type>[0-9]+))?(?:-(?P<what>forced|from_tuya))?", kind)
    if m["what"] == "from_tuya":
        return "conversion from the Tuya stock firmware to the transition build"
    text = ("update from the 512 KB flash map builds"
            + (f" of image type {m['type']}" if m["type"] else "") + " to the 1 MB map")
    return text + (FORCED_TEXT if m["what"] == "forced" else "")


def release_url(repo: str, tag: str, name: str) -> str:
    return f"https://github.com/{repo}/releases/download/{tag}/{name}"


@dataclass
class Entry:
    index: Path
    name: str
    sha512: str
    file: Path
    pinned: str | None  # the commit a frozen raw link names
    asset: str = ""  # the release asset's name: the file name, or <board>-<file name>
    released: bool = False  # the url is already a release link of this repo (a run again)


def repo_of(m: re.Match) -> str:
    return f"{m['o1'] or m['o2']}/{m['r1'] or m['r2']}"


def dirs_of(bin_dir: str | list[str] | None) -> list[str]:
    """The --bin-dir values as a list (none: empty)."""
    return [bin_dir] if isinstance(bin_dir, str) else list(bin_dir or [])


def under(rel: str, bin_dir: str | list[str] | None) -> bool:
    """rel (a path in the checkout) is in one of the bin_dir directories (none: anywhere)."""
    dirs = dirs_of(bin_dir)
    return not dirs or any(rel.startswith(d.strip("/") + "/") for d in dirs)


def pinned_keys(pinned_files: list[Path]) -> tuple[set[tuple[str, str]], list[str]]:
    """((fileName, sha512) of the pinned entries, their urls); a pinned file that does not
    exist (nothing pinned yet) has none."""
    keys, urls = set(), []
    for f in pinned_files:
        if not f.exists():
            continue
        for meta in json.loads(f.read_text() or "[]"):
            keys.add((meta["fileName"], meta.get("sha512")))
            urls.append(meta.get("url", ""))
    return keys, urls


def linked_tags(urls: list[str], repo: str) -> set[str]:
    """The tags of this repo's releases that the links name."""
    tags = set()
    for url in urls:
        m = RELEASE_LINK.match(url)
        if m and m["repo"].lower() == repo.lower():
            tags.add(m["tag"])
    return tags


def collect(index_files: list[Path], repo: str, root: Path, tag_prefix: str,
            bin_dir: str | list[str] | None = None,
            leave: set[tuple[str, str]] = frozenset()) -> list[Entry]:
    """The entries to publish: raw links into this repo (into the bin_dir directories only, when
    given), or (run again) its release links of this prefix, their file looked for in bin_dir
    (a <board>-<file name> asset: in that board's folder). The entries to leave (fileName,
    sha512: the pinned ones) are an earlier build's: left alone."""
    ours = f"https://github.com/{repo}/releases/download/{tag_prefix}-"
    where = [d.strip("/") for d in dirs_of(bin_dir)] or ["bin"]
    entries = []
    for index in index_files:
        for meta in json.loads(index.read_text()):
            url, name = meta.get("url", ""), meta["fileName"]
            if (name, meta.get("sha512")) in leave:
                continue
            m = RAW.match(url)
            if m and repo_of(m).lower() == repo.lower():
                if not under(m["path"], bin_dir):
                    continue  # another board's image
                pinned = m["ref"] if re.fullmatch(r"[0-9a-f]{40}", m["ref"]) else None
                rel = m["path"]
            elif url.startswith(ours):
                pinned, rel = None, None
            else:
                continue
            asset = url.rsplit("/", 1)[1] if rel is None else name
            found = sorted(f for w in where for f in root.glob(f"{w}/**/{name}"))
            if rel:
                files = [root / rel]
            elif asset == name:
                files = found
            elif asset.endswith("-" + name):  # <board>-<file name>: that board's file
                files = [f for f in found if f.parent.name == asset[:-len(name) - 1]]
            else:
                raise SystemExit(f"{index}: release asset {asset} is not the file {name}")
            files = [f for f in files if f.is_file()]
            if len(files) != 1 or files[0].name != name:
                raise SystemExit(f"{index}: no single file {name} in "
                                 + ", ".join(str(root / w) for w in where))
            if hashlib.sha512(files[0].read_bytes()).hexdigest() != meta["sha512"]:
                raise SystemExit(f"{index}: {files[0]} does not match the sha512 of {name}")
            entries.append(Entry(index, name, meta["sha512"], files[0], pinned, asset, rel is None))
    return entries


def name_assets(entries: list[Entry]) -> list[tuple[str, Path]]:
    """(asset name, file) of every image, one per asset. Images of more than one board get
    <board>-<file name> (the board's bin/ folder): their files all share the name of the build.
    Links already moved to a release keep the asset they name."""
    boards = {e.file.parent.name for e in entries}
    for e in entries:
        if len(boards) > 1 and not e.released:
            e.asset = f"{e.file.parent.name}-{e.name}"
    assets: dict[str, Path] = {}
    for e in entries:
        if assets.setdefault(e.asset, e.file) != e.file:
            raise SystemExit(f"two different files for the release asset {e.asset}")
    return sorted(assets.items())


def build_of(entries: list[Entry]) -> str:
    builds = set()
    for e in entries:
        m = FILE.match(e.name)
        if not m:
            raise SystemExit(f"{e.index}: {e.name} is not "
                             "<name>-<build>[-to1m[-<type>]][-from_tuya|-forced].zigbee")
        builds.add(m["build"])
    if len(builds) != 1:
        raise SystemExit(f"the index files name more than one build: {sorted(builds)}")
    return builds.pop()


def pinned_of(entries: list[Entry]) -> str | None:
    pinned = {e.pinned for e in entries if e.pinned}
    if len(pinned) > 1:
        raise SystemExit(f"the raw links pin more than one commit: {sorted(pinned)}")
    return pinned.pop() if pinned else None


def rewrite(text: str, urls: dict[tuple[str, str], str]) -> str:
    """The index text with the url of each file (name, sha512) replaced, written as the generator
    does. By the sha512 too: every board's files have the same names."""
    data = json.loads(text)
    for meta in data:
        key = (meta["fileName"], meta.get("sha512"))
        if key in urls:
            meta["url"] = urls[key]
    out = json.dumps(data, indent=2)
    return out + "\n" if text.endswith("\n") else out


def to_prune(releases: list[dict], tag_prefix: str, keep: int, current: str,
             spare: set[str] = frozenset()) -> list[str]:
    """Tags of the releases to delete: beyond the `keep` newest of the prefix, never downloaded,
    none that a link still names (spare: the pinned transition's, e.g.)."""
    mine = [r for r in releases if r["tag_name"].startswith(tag_prefix + "-") and not r.get("draft")]
    mine.sort(key=lambda r: r["created_at"], reverse=True)
    return [r["tag_name"] for r in mine[keep:]
            if r["tag_name"] != current and r["tag_name"] not in spare
            and sum(a["download_count"] for a in r["assets"]) == 0]


def notes(build: str, name: str, carries: str | None, files: list[str], changes: list[str],
          index_url: str | None, links: list[str],
          boards: dict[str, list[str]] | None = None, labels: dict[str, str] | None = None) -> str:
    """The release text. With `boards` (board -> its asset names; more than one board) the
    files are listed per board, under the board's label (--board-label) or its name."""
    what = f"Module firmware build {build} for the {name}"
    what += f", carrying Open Dimmer {carries} for its dimming MCU." if carries else "."
    out = [what, ""]
    if is_transition(files):
        out += ["The 1 MB flash map's transition build, kept for good: a module on a 512 KB map build",
                "takes it as an update, moves its settings and network to the 1 MB map at its first",
                "start-up, and takes the normal builds after it as a second update. Only for Zigbee",
                "modules with 1 MB of flash (a 512 KB one would hang at its start-up).", ""]
    if index_url:
        out += ["Zigbee2MQTT downloads these files through the OTA index", f"<{index_url}>,",
                "so there is no need to download them by hand.", ""]
        if boards:
            out += ["It offers each board's files only to that board's Tuya manufacturer names.", ""]

    def listing(names: list[str]) -> list[str]:
        return [f"- `{f}`: {kind_text(FILE.match(f)['kind'])}"
                for f in sorted(names, key=lambda f: (FILE.match(f)["kind"] or "", f))]

    if boards:
        for board, names in sorted(boards.items()):
            out += [f"{(labels or {}).get(board, board)}:", ""] + listing(names) + [""]
        out.pop()
    else:
        out += listing(files)
    if changes:
        out += ["", "Changes in this build:", ""] + changes
    if links:
        out += [""] + [f"- {link}" for link in links]
    return "\n".join(out) + "\n"


def is_transition(names: list[str]) -> bool:
    """Every file is a transition file (-to1m...): the release of the transition build."""
    kinds = [FILE.match(n)["kind"] or "" for n in names]
    return bool(kinds) and all(k.startswith("to1m") for k in kinds)


def changes_of(changelog: Path | None, build: str) -> list[str]:
    """The build's changelog section, or "Next" (the build branch is cut before the stamp)."""
    if not changelog or not changelog.is_file():
        return []
    text = changelog.read_text()
    sec = hdc.section(text, build)
    if sec is not None:
        return hdc.bullets(sec.splitlines()[1:])
    for heading, body in hdc.split(text)[1]:
        if heading == hdc.NEXT:
            return hdc.bullets(body)
    return []


def carries_of(image_c: Path | None) -> str | None:
    if not image_c or not image_c.is_file():
        return None
    m = CARRIES.search(image_c.read_text(errors="replace")[:4000])
    return m.group(1) if m else None


class GitHub:
    """The few gh calls this needs (gh reads GH_TOKEN)."""

    def __init__(self, repo: str, dry_run: bool = False):
        self.repo, self.dry_run = repo, dry_run

    def _gh(self, *args: str, write: bool = False) -> str:
        if write and self.dry_run:
            print("dry run: gh " + " ".join(args))
            return ""
        r = subprocess.run(["gh", *args], capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(f"gh {' '.join(args)}: {r.stderr.strip()}")
        return r.stdout

    def release(self, tag: str) -> dict | None:
        try:
            return json.loads(self._gh("api", f"repos/{self.repo}/releases/tags/{tag}"))
        except RuntimeError as e:
            if "HTTP 404" in str(e):
                return None
            raise

    def tag_commit(self, tag: str) -> str | None:
        try:
            ref = json.loads(self._gh("api", f"repos/{self.repo}/git/ref/tags/{tag}"))
        except RuntimeError as e:
            if "HTTP 404" in str(e):
                return None
            raise
        obj = ref["object"]
        if obj["type"] == "tag":  # annotated
            obj = json.loads(self._gh("api", f"repos/{self.repo}/git/tags/{obj['sha']}"))["object"]
        return obj["sha"]

    def create(self, tag: str, target: str, title: str, body: str, files: list[Path]) -> None:
        with tempfile.NamedTemporaryFile("w", suffix=".md") as f:
            f.write(body)
            f.flush()
            self._gh("release", "create", tag, "--repo", self.repo, "--target", target,
                     "--title", title, "--notes-file", f.name, *map(str, files), write=True)

    def upload(self, tag: str, files: list[Path]) -> None:
        self._gh("release", "upload", tag, "--repo", self.repo, *map(str, files), write=True)

    def releases(self) -> list[dict]:
        out = self._gh("api", "--paginate", f"repos/{self.repo}/releases?per_page=100", "--jq",
                       ".[] | {tag_name, created_at, draft, assets: [.assets[] | {download_count}]}")
        return [json.loads(line) for line in out.splitlines() if line.strip()]

    def delete(self, tag: str) -> None:
        # the tag stays: its commit (and raw links into it) are kept
        self._gh("release", "delete", tag, "--repo", self.repo, "--yes", write=True)


def check_assets(release: dict, files: list[tuple[str, Path]]) -> list[str]:
    """What is wrong with the release's copies (asset name, file) of the files (empty: all match)."""
    assets = {a["name"]: a for a in release.get("assets", [])}
    bad = []
    for name, f in files:
        a = assets.get(name)
        data = f.read_bytes()
        if a is None:
            bad.append(f"{name}: missing")
        elif a.get("state", "uploaded") != "uploaded" or a["size"] != len(data):
            bad.append(f"{name}: size {a['size']} ({a.get('state')}), file {len(data)}")
        elif not a.get("digest"):
            bad.append(f"{name}: no digest yet")
        elif a["digest"] != "sha256:" + hashlib.sha256(data).hexdigest():
            bad.append(f"{name}: digest {a['digest']} differs from the file")
    return bad


def main(argv: list[str], gh: GitHub | None = None, root: Path = Path(".")) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("index_files", nargs="+", type=Path)
    ap.add_argument("--repo", required=True, help="owner/repo of the releases and raw links")
    ap.add_argument("--tag-prefix", required=True, help="the release tags are <prefix>-<build>")
    ap.add_argument("--name", required=True, help="the device, for the release text")
    ap.add_argument("--commit", help="tag target when the links pin no commit")
    ap.add_argument("--keep", type=int, help="prune undownloaded releases beyond the N newest")
    ap.add_argument("--index-url", help="the index users point Zigbee2MQTT at, for the text")
    ap.add_argument("--link", action="append", default=[], help="extra line for the text")
    ap.add_argument("--board-label", action="append", default=[], metavar="BOARD=TEXT",
                    help="the heading of a board's files in the text (releases of more than one board)")
    ap.add_argument("--changelog", type=Path, default=Path("docs/changelog_home_dimmer.md"))
    ap.add_argument("--carried-image", default="src/zigbee/secondary_mcu_image.c",
                    help="the MCU image the firmware carries, for the text (\"\": none, e.g. the TS110E)")
    ap.add_argument("--bin-dir", action="append",
                    help="only the images of this board's directory (given once per board of the "
                         "release: more than one board's images get <board>-<file name> assets), e.g. "
                                      "bin/router/MODULE_TUYA_TS110E_3MPWQZUU")
    ap.add_argument("--pinned", action="append", default=[], type=Path,
                    help="a pinned entry file (zigbee2mqtt/ota/pinned_router.json): its entries in "
                         "the index files are left alone and their releases kept")
    ap.add_argument("--dry-run", action="store_true", help="change nothing, print the gh writes")
    args = ap.parse_args(argv)
    gh = gh or GitHub(args.repo, args.dry_run)

    kept, kept_urls = pinned_keys(args.pinned)
    entries = collect(args.index_files, args.repo, root, args.tag_prefix, args.bin_dir, kept)
    if not entries:
        print("no image of this repo in the index files: nothing to publish")
        return 0
    build = build_of(entries)
    tag = f"{args.tag_prefix}-{build}"
    if not args.bin_dir and len({e.file.parent for e in entries}) > 1:
        # every board's files share their names: one release for more than one board only for
        # the boards named (a --bin-dir each), never for whatever the index files happen to hold
        raise SystemExit("two different files of the same name: the images of more than one "
                         "board (give a --bin-dir per board of this release)")
    files = name_assets(entries)
    labels = dict(b.split("=", 1) for b in args.board_label)
    boards: dict[str, list[str]] = {}
    for asset, f in files:
        boards.setdefault(f.parent.name, []).append(asset)
    # a labelled board without images: the build missed a board (e.g. an old fork-ci tip); fail
    # instead of publishing a release whose title and text name it
    if [b for b in labels if b not in boards]:
        raise SystemExit(f"--board-label for {', '.join(b for b in labels if b not in boards)}: "
                         f"no image of that board in the index files (boards: {', '.join(sorted(boards))})")

    # the commit the raw links pin; links already moved to the release (a run again) keep its tag
    pinned, have = pinned_of(entries), gh.tag_commit(tag)
    if pinned and have and have != pinned:
        raise SystemExit(f"tag {tag} is at {have}, the images are from {pinned}")
    target = pinned or have or args.commit
    if not target:
        raise SystemExit("the links pin no commit: give --commit")
    release = gh.release(tag)
    with tempfile.TemporaryDirectory() as staging:
        def staged(pairs: list[tuple[str, Path]]) -> list[Path]:
            """The files under their asset names (gh names an asset after its file)."""
            out = []
            for asset, f in pairs:
                if asset != f.name:
                    shutil.copyfile(f, Path(staging) / asset)
                    f = Path(staging) / asset
                out.append(f)
            return out

        if release is None:
            carries = carries_of(root / args.carried_image if args.carried_image else None)
            title = f"{args.name} {build}" + (f" (Open Dimmer {carries})" if carries else "")
            if is_transition([a for a, _ in files]):
                title += ", 1 MB flash map transition"
            body = notes(build, args.name, carries, [a for a, _ in files],
                         changes_of(root / args.changelog, build), args.index_url, args.link,
                         boards if len(boards) > 1 else None, labels)
            print(f"release {tag} at {target[:12]}: {', '.join(a for a, _ in files)}")
            gh.create(tag, target, title, body, staged(files))
        else:
            names = {a["name"] for a in release.get("assets", [])}
            missing = [(a, f) for a, f in files if a not in names]
            if missing:
                print(f"release {tag}: uploading {', '.join(a for a, _ in missing)}")
                gh.upload(tag, staged(missing))
            else:
                print(f"release {tag}: has every file")
    if args.dry_run:
        return 0

    bad = ["not found"]
    for _ in range(10):
        release = gh.release(tag)
        bad = check_assets(release, files) if release else ["release not found"]
        if not bad or not all(b.endswith("no digest yet") for b in bad):
            break
        time.sleep(3)
    if bad:
        raise SystemExit(f"release {tag} does not match the files: {'; '.join(bad)}")
    print(f"release {tag}: {len(files)} asset(s) match the files (size, sha256)")

    urls = {(e.name, e.sha512): release_url(args.repo, tag, e.asset) for e in entries}
    for index in args.index_files:
        text = index.read_text()
        new = rewrite(text, urls)
        if new != text:
            index.write_text(new)
            print(f"{index}: links now point at release {tag}")

    if args.keep is not None:
        # every release a link of the index files or of the pinned files names stays
        linked = kept_urls + [meta.get("url", "") for index in args.index_files
                                for meta in json.loads(index.read_text())]
        spare = linked_tags(linked, args.repo)
        for old in to_prune(gh.releases(), args.tag_prefix, args.keep, tag, spare):
            print(f"release {old}: never downloaded, beyond the {args.keep} newest: deleted (tag kept)")
            gh.delete(old)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
