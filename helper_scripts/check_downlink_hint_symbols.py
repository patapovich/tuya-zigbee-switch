#!/usr/bin/env python3
"""Check a firmware ELF for the downlink hint (src/zigbee/downlink_hint.h, the Telink side
src/telink/hal/downlink_hint.c) and its bench aid, against its board.

Every router has the hint, the ZDMS16-2 in its normal build on the 1 MB map too, but the
ZDMS16-2's transition build (ROOM_512K): left out there for room below the 512 KB map's OTA
limit, as in its 512 KB-map builds, so src/telink/Makefile sets NO_DOWNLINK_HINT there and
neither compiles the sources nor wraps the stack's NWK frame decryption. An end device has no
children to watch. The bench aid (Basic 0xff62, a black hole for one address) is for debug
builds (MCU_DUMP=1) only: no release image carries it. The flags come from the board's
Makefile wiring, which no host test sees; this check reads the symbols of the linked ELF.

    check_downlink_hint_symbols.py --nm <nm> (--hint | --no-hint) (--debug | --release) <elf>

Exit status 1 on a mismatch.
"""
import argparse
import subprocess
import sys

# The wrap (kept by the linker's --wrap reference only) and the portable part's entry and send.
HINT = ("__wrap_ss_nwkDecryptFrame", "downlink_hint_nwk_frame", "downlink_hint_send")
# The bench aid (MCU_FLASHER_DUMP).
BENCH = ("g_downlink_hint_bench", "downlink_hint_bench_drop", "downlink_hint_bench_on_write")


def symbols(nm: str, elf: str) -> set[str]:
    out = subprocess.run([nm, elf], check=True, capture_output=True, text=True).stdout
    return {line.split()[-1] for line in out.splitlines() if line.split()}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--nm", required=True, help="the toolchain's nm")
    hint = parser.add_mutually_exclusive_group(required=True)
    hint.add_argument("--hint", action="store_true",
                      help="a router build with the hint (all but the ZDMS16-2's transition)")
    hint.add_argument("--no-hint", action="store_true",
                      help="the ZDMS16-2's transition (NO_DOWNLINK_HINT) or an end device")
    kind = parser.add_mutually_exclusive_group(required=True)
    kind.add_argument("--debug", action="store_true", help="MCU_DUMP=1")
    kind.add_argument("--release", action="store_true")
    parser.add_argument("elf")
    args = parser.parse_args()
    have = symbols(args.nm, args.elf)
    errors = []
    for name in HINT:
        if (name in have) != args.hint:
            errors.append(f"{name} {'missing' if args.hint else 'present'}")
    for name in BENCH:
        want = args.hint and args.debug
        if (name in have) != want:
            errors.append(f"{name} {'missing' if want else 'present'} (bench aid)")
    if errors:
        for e in errors:
            print(f"ERROR: {args.elf}: downlink hint: {e}", file=sys.stderr)
        return 1
    print(f"Downlink hint as expected: {'in' if args.hint else 'not in'} the build"
          f"{', with the bench aid' if args.hint and args.debug else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
