"""Download counts of the fork's module firmware releases, as a page of this fork.

patapovich fork only (.github/workflows/ota-downloads.yml). build.yml on home-dimmer_build makes
releases per module firmware build (tags zdms16-2-<build>, ts110e-3mpwqzuu-<build>,
ts110e-1ch-<build>, ts110e-klt-<build>) and points the public Zigbee2MQTT OTA index files at
their assets, so GitHub's download_count of an asset = the downloads of that image, and one
more: every asset of every release is downloaded once soon after it is published, by something
automated (not this repository's CI: helper_scripts/ota_release_assets.py checks the assets by
GitHub's digest). The page leaves that first download of each asset out (counted()).
This writes, into the checkout of the ota-downloads branch:

- README.md: totals (a row per board), a table per build of the AVATTO ZDMS16 and one of the
  TS110E (a row per board of a build);
- history.csv: one row (UTC time, GitHub's own totals, each asset's first download included, as
  since the start) whenever a total changed: the ZDMS16-2's in the first
  columns (as since the start), then the other boards' in the order of BOARDS (a new board's
  columns go last; older rows get 0 there).

A release of more than one board names its assets <board>-<file name>
(helper_scripts/ota_release_assets.py on home-dimmer); a plain name is the release's first board's
(the zdms16-2 releases before the ZDMS16-1, the one-board TS110E releases).

The 1 MB flash map's transition build of the ZDMS16-2 (files -to1m…, release
zdms16-2-1.2.0-ebfc1d3d, kept for good) is a row of its own in the ZDMS16 table: a module on an
older build downloads it first and the normal build after it.

Nothing is rewritten when no count changed, so the branch gets a commit only on a change.

    ota_downloads.py <releases.json> <out dir> --repo owner/repo [--now "2026-11-20 18:00"]

<releases.json>: the releases as GitHub's API lists them (a JSON list).
"""
import argparse
import csv
import datetime
import io
import json
import re
import sys
from pathlib import Path

KINDS = ("updates", "conversions", "forced")
ZDMS = "zdms16-2-"
# board: (release tag prefix, asset name prefix in a release of more than one board, page heading)
BOARDS = {
    "zdms16_2": (ZDMS, "MODULE_AVATTO_ZDMS16_2-", "ZDMS16-2"),
    "zdms16_1": (ZDMS, "MODULE_AVATTO_ZDMS16_1-", "ZDMS16-1 (untested board)"),
    "ts110e": ("ts110e-3mpwqzuu-", "MODULE_TUYA_TS110E_3MPWQZUU-", "TS110E 2-gang"),
    "ts110e_1ch": ("ts110e-1ch-", "MODULE_TUYA_TS110E_1CH_K1MSUVG6-", "TS110E 1-gang (experimental)"),
    "ts110e_klt_2ch": ("ts110e-klt-", "MODULE_TUYA_TS110E_KLT_PAGAJPOG-", "TS110E klt 2-gang (experimental)"),
    "ts110e_klt_1ch": ("ts110e-klt-", "MODULE_TUYA_TS110E_KLT_1CH_NGQK6JIA-", "TS110E klt 1-gang (experimental)"),
}
PREFIXES = list(dict.fromkeys(p for p, _, _ in BOARDS.values()))
TS110E = [b for b, (p, _, _) in BOARDS.items() if p != ZDMS]


def cols(b: str) -> list[str]:
    """A board's columns; the ZDMS16-2's are the plain kinds (the history's first columns)."""
    return list(KINDS) if b == "zdms16_2" else [f"{b}_{k}" for k in KINDS]


COLS = [c for b in BOARDS for c in cols(b)]
HISTORY_HEAD = ["time_utc", *COLS]
CARRIES = re.compile(r"\(Open Dimmer ([0-9]+\.[0-9]+\.[0-9]+)\)")
# Downloads that were not Zigbee2MQTT installs by others.
NOTES = [
    "2026-11-20: the one update of 1.1.3-2b74dd50 counted here was a test.",
]


def counted(download_count: int) -> int:
    """An asset's downloads less its first one, which every asset gets from an automated fetch
    soon after it is published (every asset of every release had at least that one)."""
    return max(int(download_count) - 1, 0)


def prefix_of(tag: str) -> str | None:
    return next((p for p in PREFIXES if tag.startswith(p)), None)


def board(prefix: str, asset_name: str) -> str:
    """The board an asset of a release (by its tag prefix) belongs to."""
    mine = [b for b, (p, _, _) in BOARDS.items() if p == prefix]
    for b in mine:
        if asset_name.startswith(BOARDS[b][1]):
            return b
    return mine[0]


def kind(asset_name: str) -> str | None:
    if not asset_name.endswith(".zigbee"):
        return None
    if asset_name.endswith("-from_tuya.zigbee"):
        return "conversions"
    if asset_name.endswith("-forced.zigbee"):
        return "forced"
    return "updates"


def builds(releases: list[dict]) -> list[dict]:
    """One row per module firmware release, newest first."""
    rows = []
    for r in releases:
        tag = r.get("tag_name") or ""
        prefix = prefix_of(tag)
        if prefix is None or r.get("draft"):
            continue
        created = r.get("created_at") or ""
        row = {"build": tag[len(prefix):], "tag": tag, "prefix": prefix, "created": created,
               "date": created[:10], "carries": "", "boards": set(), "transition": False,
               "raw": {c: 0 for c in COLS}, **{c: 0 for c in COLS}}
        m = CARRIES.search(r.get("name") or "")
        if m:
            row["carries"] = m.group(1)
        for a in r.get("assets", []):
            name = a.get("name", "")
            k = kind(name)
            if k:
                b = board(prefix, name)
                col = cols(b)[KINDS.index(k)]
                row[col] += counted(a.get("download_count", 0))
                row["raw"][col] += int(a.get("download_count", 0))
                row["boards"].add(b)
                row["transition"] = row["transition"] or "-to1m" in name
        rows.append(row)
    rows.sort(key=lambda row: (row["created"], row["tag"]), reverse=True)
    return rows


def totals(rows: list[dict], raw: bool = False) -> dict[str, int]:
    """The counts of the page; raw: GitHub's own (each asset's first download included)."""
    return {c: sum(row["raw"][c] if raw else row[c] for row in rows) for c in COLS}


def read_history(path: Path) -> list[list[str]]:
    if not path.is_file():
        return []
    # rows from before a board's columns: its counts were 0
    return [r + ["0"] * (len(HISTORY_HEAD) - len(r)) for r in csv.reader(io.StringIO(path.read_text())) if r][1:]


def history_text(rows: list[list[str]]) -> str:
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(HISTORY_HEAD)
    w.writerows(rows)
    return out.getvalue()


def counts(row: dict, b: str) -> str:
    """A board's updates / conversions / forced of a release."""
    return " / ".join(str(row[c]) for c in cols(b))


def page(repo: str, rows: list[dict], tot: dict[str, int], as_of: str) -> str:
    base = f"https://github.com/{repo}"
    zdms = [row for row in rows if row["prefix"] == ZDMS]
    out = [
        "# Module firmware downloads",
        "",
        "How often Zigbee2MQTT has downloaded the dimmer module firmware of this fork: the AVATTO",
        "ZDMS16-2 and ZDMS16-1 builds (they carry [Open Dimmer](https://github.com/patapovich/open-dimmer)",
        "for the dimming MCU) and the Tuya TS110E builds. Every build is a set of",
        f"[releases]({base}/releases) (tags " + ", ".join(f"`{p}<build>`" for p in PREFIXES) + "),",
        "and the OTA index files point at their files, so these are GitHub's download counts of those",
        "files, less one each: every file is downloaded once soon after it is published, by something",
        "automated (every file of every release has that one, the experimental ones too). A file",
        "downloaded once in all shows 0.",
        "",
        "- **Updates**: the normal image, an update from an earlier build of this firmware.",
        "- **Conversions**: the `-from_tuya` image, a module converted from the Tuya stock firmware.",
        "- **Forced**: the `-forced` image of the force index.",
        "",
        "| Board | " + " | ".join(k.capitalize() for k in KINDS) + " |",
        "|---|" + "---:|" * len(KINDS),
    ] + [
        f"| {BOARDS[b][2]} | " + " | ".join(str(tot[c]) for c in cols(b)) + " |" for b in BOARDS
    ] + [
        "",
        "The TS110E 2-gang image is also the one the experimental 2-gang names get. A ZDMS16-2 on a",
        "build older than 1.2.0 downloads two images on its way to 1.2.0: the 1 MB flash map's",
        "transition build (a row of its own below), then the normal build.",
        "",
        f"Counts as of {as_of} UTC (the last change). `.github/workflows/ota-downloads.yml` on `main`",
        "looks every 15 minutes, as far as GitHub runs it (it skips scheduled runs when busy, so",
        "a count can wait a few hours), and GitHub's counts lag a few minutes. History, in GitHub's own",
        "totals (each file's first download included): [history.csv](history.csv).",
        "",
        "## Per build",
        "",
        "Newest first. A build beyond the 10 newest is deleted when none of its files was ever",
        "downloaded (by GitHub's own count, the first download included).",
        "",
        "ZDMS16-1: updates / conversions / forced, `-` for a build without its images.",
        "",
        "| Build | Released | Open Dimmer | Updates | Conversions | Forced | ZDMS16-1 |",
        "|---|---|---|---:|---:|---:|---:|",
    ]
    for row in zdms:
        one = "-" if "zdms16_1" not in row["boards"] else counts(row, "zdms16_1")
        what = " (1 MB transition)" if row["transition"] else ""
        out.append(f"| [{row['build']}]({base}/releases/tag/{row['tag']}){what} | {row['date']} | "
                   f"{row['carries'] or '-'} | {row['updates']} | {row['conversions']} | {row['forced']} | {one} |")
    # the TS110E releases of one build: a row per board, the build and its date in the first one
    ts: dict[str, dict] = {}
    for row in rows:
        if row["prefix"] != ZDMS:
            t = ts.setdefault(row["build"], {"date": row["date"], "boards": {}})
            t["date"] = min(t["date"], row["date"])
            for b in row["boards"]:
                t["boards"][b] = row
    if ts:
        out += [
            "",
            "## TS110E builds",
            "",
            "A row per board of a build (its name links to the release); a board without an image",
            "in a build has no row. The TS110E keeps its factory dimming MCU: no Open Dimmer in",
            "these.",
            "",
            "| Build | Released | Board | " + " | ".join(k.capitalize() for k in KINDS) + " |",
            "|---|---|---|" + "---:|" * len(KINDS),
        ]
        for build, t in ts.items():   # rows are newest first, so are the builds
            head = f"| {build} | {t['date']} |"
            for b in TS110E:
                row = t["boards"].get(b)
                if row is None:
                    continue
                out.append(f"{head} [{BOARDS[b][2]}]({base}/releases/tag/{row['tag']}) | "
                           + " | ".join(str(row[c]) for c in cols(b)) + " |")
                head = "| | |"
    if NOTES:
        out += ["", "## Notes", ""] + [f"- {n}" for n in NOTES]
    return "\n".join(out) + "\n"


def update(releases: list[dict], out: Path, repo: str, now: str) -> bool:
    """Write the page and history; True when anything changed."""
    rows = builds(releases)
    tot, raw = totals(rows), totals(rows, raw=True)
    hist_path, page_path = out / "history.csv", out / "README.md"
    hist = read_history(hist_path)
    last = [int(x) for x in hist[-1][1:]] if hist else None
    changed_totals = last != [raw[c] for c in COLS]
    if changed_totals:
        hist.append([now, *(str(raw[c]) for c in COLS)])
    as_of = hist[-1][0] if hist else now
    new_page = page(repo, rows, tot, as_of)
    old_page = page_path.read_text() if page_path.is_file() else None
    if not changed_totals and new_page == old_page:
        return False
    out.mkdir(parents=True, exist_ok=True)
    hist_path.write_text(history_text(hist))
    page_path.write_text(new_page)
    return True


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("releases", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--now", default=datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M"),
                    help="UTC time for a history row")
    args = ap.parse_args(argv)
    releases = json.loads(args.releases.read_text())
    changed = update(releases, args.out, args.repo, args.now)
    tot, raw = totals(builds(releases)), totals(builds(releases), raw=True)
    print(("changed: " if changed else "unchanged: ") + ", ".join(f"{c} {tot[c]} ({raw[c]})" for c in COLS))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
