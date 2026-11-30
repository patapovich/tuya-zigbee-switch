#!/usr/bin/env python3
"""The file version order of a 1 MB flash map board's OTA files (board.mk check-ota-versions).

A unit takes an OTA file only if its version differs from the one it runs, and Zigbee2MQTT
offers only a newer one unless the file is forced. The board's earlier images carry its
transition types (device_db transition_image_types, the 512 KB map's 47120 and 47121), and so
does the transition build's file, which they take. A migrated unit runs (and asks for) the
board's own type (firmware_image_type, 47123). So three rules:
  1. the transition build is newer than every build of those types (on a unit or published);
  2. every later 1 MB-map build is newer than the transition;
  3. every 1 MB-map build of the board's own type (--own-type: the normal builds, not the
     transition) is newer than every build of that type on a unit, and not older than one in
     the index (the same version there is this build's own entry, which update-indexes
     replaces).
Rules 1 and 2: the build's file version is above every known version of the transition types;
rule 3 adds the own type's. Known versions are the index entries of those types (forced ones,
0xFFFFFFFF, left out) and the versions given with --known (units, published builds the index no
longer lists: of the transition types, and with --own-type of the own type too).

The version's low bytes are the depth from the fork's main (board.mk FILE_VERSION), which can
drop (e.g. after upstream merges fork commits), and builds on units can be above it (explicitly
versioned ones, FILE_VERSION given: bench builds): then this check fails, and the way out is the
VERSION bump of the plan's decision 11 (b): 1.1.3 -> 1.2.0 puts the build and every later one
above every 1.1.x build. Not an explicit FILE_VERSION: every later CI build (its depth version)
would be below it and fail this check. The check fails only where those versions are known:
explicitly versioned builds are in no index, and CI states no --known and empties its index
before its builds. So with such builds on units of the own type (1 MB bench builds), the bump
goes into the first commit that brings the 1 MB map to the branch CI builds, not later with the
transition: else CI's normal builds pass here and the units on the bench builds see them as
older (no update offered).

    check_ota_versions.py --file-version V --types T [T ...] [--own-type T] [--index FILE ...]
                          [--known V ...] [--need-known]

--need-known: the versions on units must be stated (the transition build, built once): with
no --known value at all the check fails; "--known none" states that there are none.
Exit status 1 when a rule is broken.
"""
import argparse
import json
import sys
from pathlib import Path

FORCED = 0xFFFFFFFF


def version(text: str) -> int:
    v = int(text, 0)
    if not 0 <= v <= FORCED:
        raise ValueError(f"{text}: not a 32-bit file version")
    return v


def indexed_versions(paths: list[str], types: set[int]) -> list[tuple[int, str]]:
    """(version, where) of the index entries of the given image types, forced ones left out."""
    out = []
    for path in paths:
        p = Path(path)
        if not p.exists():
            continue
        for entry in json.loads(p.read_text() or "[]"):
            if entry.get("imageType") in types and entry.get("fileVersion") != FORCED:
                out.append((int(entry["fileVersion"]),
                            f"{p.name}: {entry.get('fileName', entry.get('url', '?'))}"))
    return out


def problems(file_version: int, known: list[tuple[int, str]], need_known: bool,
             stated: bool, own: list[tuple[int, str]] = ()) -> list[str]:
    """known: versions the build must be above; own: the own type's index entries, which it must
    not be below."""
    out = []
    if file_version in (0, FORCED):
        out.append(f"file version 0x{file_version:08X} is not a build's version")
    if need_known and not stated:
        out.append("the versions on units are not stated: KNOWN_OTA_VERSIONS=<versions> "
                   "(or KNOWN_OTA_VERSIONS=none)")
    for v, where in known:
        if v >= file_version:
            out.append(f"file version 0x{file_version:08X} is not above 0x{v:08X} ({where}): "
                       f"a unit on it would not be offered this build")
    for v, where in own:
        if v > file_version:
            out.append(f"file version 0x{file_version:08X} is below 0x{v:08X} ({where}): "
                       f"a unit on that build would not be offered this one")
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--file-version", required=True, type=version,
                        help="the build's file version (board.mk FILE_VERSION)")
    parser.add_argument("--types", required=True, nargs="+", type=int,
                        help="the board's transition image types")
    parser.add_argument("--own-type", type=int, default=None,
                        help="the board's own image type, for a build of it (not the transition)")
    parser.add_argument("--index", nargs="*", default=[], help="Zigbee2MQTT index files")
    parser.add_argument("--known", nargs="*", default=None,
                        help="other known versions of those types (and of --own-type), or: none")
    parser.add_argument("--need-known", action="store_true",
                        help="fail unless --known states the versions on units")
    args = parser.parse_args()

    types = set(args.types)
    stated = args.known is not None and len(args.known) > 0
    given = [] if not stated or args.known == ["none"] else args.known
    try:
        known = [(version(v), "KNOWN_OTA_VERSIONS") for v in given]
    except ValueError as e:
        parser.error(str(e))
    known += indexed_versions(args.index, types)
    own = [] if args.own_type is None else indexed_versions(args.index, {args.own_type} - types)
    found = problems(args.file_version, known, args.need_known, stated, own)
    names = "/".join(str(t) for t in sorted(types | ({args.own_type} - {None})))
    if found:
        for problem in found:
            print(f"ERROR: check-ota-versions: {problem}", file=sys.stderr)
        if any(v >= args.file_version for v, _ in known) or \
                any(v > args.file_version for v, _ in own):
            print("check-ota-versions: the way out is a VERSION minor bump in the transition's commit "
                  "(1.1.3 -> 1.2.0, decision 11 b), not an explicit FILE_VERSION: every later CI build "
                  "(its depth version) would be below that one", file=sys.stderr)
        return 1
    known += own
    if known:
        top = max(known)
        print(f"check-ota-versions: 0x{args.file_version:08X} is above every known {names} "
              f"build (highest 0x{top[0]:08X}, {top[1]})")
    else:
        print(f"check-ota-versions: 0x{args.file_version:08X}: no earlier {names} build known")
    return 0


if __name__ == "__main__":
    sys.exit(main())
