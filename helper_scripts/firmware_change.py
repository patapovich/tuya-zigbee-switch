#!/usr/bin/env python3
"""Does a change of home-dimmer need a new module firmware build?

  firmware_change.py --base BASE [--head HEAD] --build-branch REF

BASE is the home-dimmer commit the build branch (home-dimmer_build) was cut from, HEAD the
home-dimmer to build now, REF the build branch as it is (its images and OTA index files). Prints
one line on stdout:

  keep <build>   No file that goes into an image or an OTA index changed from BASE to HEAD, and
                 REF holds a finished build <build>: its ZDMS16-2 image, and index entries at that
                 build's release. py32-bump cuts the build branch again with REF's images and
                 index files, the build workflow makes the converters, the quirk and the
                 supported devices list anew and builds no image: Zigbee2MQTT and ZHA are offered
                 nothing new.
  build          Anything else: a new build, with a new file version that every unit is offered.

The reasons go to stderr. py32-bump (on the fork's default branch) runs this.

Why: the file version grows with every commit (board.mk FILE_VERSION ends in the depth from
main), so a build for a change of the converter, the quirk or the docs alone offered every unit
an update to the same firmware (1.2.0-0db0bef9, -f91532a5 and -81b92b4c).

Only the paths below count as "no firmware": anything not listed (also a new file) builds.
Adding a path here says that neither an image nor an OTA index file depends on it."""
import argparse
import json
import re
import subprocess
import sys

# Directories (ending in "/") and files whose change needs no firmware build.
NO_FIRMWARE = (
    "docs/",
    "tests/",
    "readme.md",
    "LICENSE",
    ".github/workflows/test.yml",
    ".github/ci/",
    # the generated files the build branch makes anew (converters, quirk, HOMEd)
    "zigbee2mqtt/converters/",
    "zigbee2mqtt/converters_v1/",
    "zha/",
    "homed/",
    # their generators and templates, and the scripts of this workflow
    "helper_scripts/templates/",
    "helper_scripts/make_z2m_custom_converters.py",
    "helper_scripts/make_z2m_tuya_converters.py",
    "helper_scripts/make_zha_quirk.py",
    "helper_scripts/make_homed_extension.py",
    "helper_scripts/make_supported_devices.py",
    "helper_scripts/home_dimmer_changelog.py",
    "helper_scripts/firmware_change.py",
    "helper_scripts/decode_mcu_diag.py",
)

# The image whose build the build branch must hold, and the release its index entries point at.
KEPT_BOARD = "bin/router/MODULE_AVATTO_ZDMS16_2/"
KEPT_RELEASE = "zdms16-2"
IMAGE = re.compile(r"^tlc_switch-(\d+\.\d+\.\d+-[0-9a-f]{7,16})\.bin$")


def no_firmware(path: str) -> bool:
    return any(path.startswith(p) if p.endswith("/") else path == p for p in NO_FIRMWARE)


def git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def firmware_paths(base: str, head: str) -> list[str]:
    """The changed paths (both sides of a rename) that are not listed as no firmware."""
    out = git("diff", "--name-only", "--no-renames", "-z", base, head)
    return [p for p in out.split("\0") if p and not no_firmware(p)]


def finished_build(ref: str) -> tuple[str | None, str]:
    """The build REF holds, or None and why not."""
    names = [n.rsplit("/", 1)[-1] for n in git("ls-tree", "--name-only", ref, KEPT_BOARD).split()]
    builds = sorted({m.group(1) for n in names if (m := IMAGE.match(n))})
    if len(builds) != 1:
        return None, f"{ref} has {len(builds)} builds in {KEPT_BOARD} ({' '.join(builds) or 'none'})"
    build = builds[0]
    try:
        index = json.loads(git("show", f"{ref}:zigbee2mqtt/ota/index_router.json"))
    except (subprocess.CalledProcessError, json.JSONDecodeError) as e:
        return None, f"{ref}: no readable zigbee2mqtt/ota/index_router.json ({e.__class__.__name__})"
    at_release = f"/releases/download/{KEPT_RELEASE}-{build}/"
    if not any(at_release in str(e.get("url", "")) for e in index if isinstance(e, dict)):
        return None, f"{ref}: the index has no entry at the release {KEPT_RELEASE}-{build} (build not finished?)"
    return build, f"{ref} holds the finished build {build}"


def decide(base: str, head: str, ref: str) -> tuple[str, list[str]]:
    paths = firmware_paths(base, head)
    if paths:
        shown = paths[:20] + ([f"... and {len(paths) - 20} more"] if len(paths) > 20 else [])
        return "build", ["changed, and may go into an image or an OTA index:"] + shown
    build, why = finished_build(ref)
    if build is None:
        return "build", ["no firmware change, but " + why]
    return f"keep {build}", ["no firmware change; " + why]


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--base", required=True)
    ap.add_argument("--head", default="HEAD")
    ap.add_argument("--build-branch", required=True)
    a = ap.parse_args(argv)
    try:
        verdict, reasons = decide(a.base, a.head, a.build_branch)
    except subprocess.CalledProcessError as e:
        verdict, reasons = "build", [f"git failed ({' '.join(e.cmd[:3])} ...): {e.stderr.strip()}"]
    for line in reasons:
        print(line, file=sys.stderr)
    print(verdict)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
