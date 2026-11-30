"""The symbol check every Telink board build runs on its ELF
(helper_scripts/check_open_dimmer_symbols.py, src/telink/Makefile
check-open-dimmer): Open Dimmer support exactly in the boards whose device_db
entry has secondary_mcu_image (open-dimmer docs/BOOTLOADER.md section 15, rule
6), there with the SWD master and the bootloader it writes, or in the 1 MB
map's transition build (NO_MCU_FLASHER, --no-mcu-flasher) with neither. Here on
host builds of the stub, with and without SECONDARY_MCU_IMAGE and with
NO_MCU_FLASHER, and on nm listings of the edge cases."""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CHECK = ROOT / "helper_scripts" / "check_open_dimmer_symbols.py"
NM = shutil.which("nm")


def check(nm: str, elf: Path, with_image: bool, no_mcu_flasher: bool = False
          ) -> subprocess.CompletedProcess:
    args = [sys.executable, "-I", str(CHECK), "--nm", nm] + (["--with-image"] if with_image else [])
    args += ["--no-mcu-flasher"] if no_mcu_flasher else []
    return subprocess.run(args + [str(elf)], capture_output=True, text=True)


@pytest.fixture(scope="module")
def stubs(tmp_path_factory) -> dict[str, Path]:
    """The stub as built for the tests (it carries the image), the same sources
    without SECONDARY_MCU_IMAGE (the stubs of tuya_mcu_ota.c, the one-byte image
    of secondary_mcu_image.c), as a touch switch builds them, and the transition
    build's shape (NO_MCU_FLASHER=1: no SWD master, no carried bootloader)."""
    without = tmp_path_factory.mktemp("noimg") / "stub_device"
    subprocess.run(["make", "-s", "-C", str(ROOT / "src/stub"), "build", f"BINARY={without}",
                    "EXTRA_CFLAGS=-USECONDARY_MCU_IMAGE"], check=True, capture_output=True)
    no_flasher = tmp_path_factory.mktemp("noflasher") / "stub_device"
    subprocess.run(["make", "-s", "-C", str(ROOT / "src/stub"), "build", f"BINARY={no_flasher}",
                    "NO_MCU_FLASHER=1"], check=True, capture_output=True)
    return {"image": ROOT / "build/stub/stub_device", "none": without, "no_flasher": no_flasher}


# what each build is, as the board's flags say it: (with_image, no_mcu_flasher)
BUILT_AS = {"image": (True, False), "none": (False, False), "no_flasher": (True, True)}


@pytest.mark.skipif(NM is None, reason="no host nm")
@pytest.mark.parametrize("built", BUILT_AS)
@pytest.mark.parametrize("board", BUILT_AS)
def test_the_check_passes_only_when_the_build_matches_the_board(stubs, built, board):
    res = check(NM, stubs[built], *BUILT_AS[board])
    assert (res.returncode == 0) == (built == board), res.stdout + res.stderr


def test_no_mcu_flasher_goes_with_an_image(tmp_path):
    res = check(fake_nm(tmp_path, ZDMS16), tmp_path / "fw.elf", False, True)
    assert res.returncode == 2 and "--no-mcu-flasher goes with --with-image" in res.stderr


def fake_nm(tmp_path: Path, listing: str) -> str:
    """An nm that prints `listing` whatever it is asked."""
    out = tmp_path / "listing.txt"
    out.write_text(listing)
    nm = tmp_path / "nm"
    nm.write_text(f"#!/bin/sh\ncat '{out}'\n")
    nm.chmod(0o755)
    return str(nm)


ZDMS16 = """\
00843db0 0000000c b g_ident_timer
00006708 00000058 t ident_ask
00007120 00000180 T mcu_flasher_task
0000dafc 00000408 T mcu_flasher_early
0000cee0 0000003c T swd_begin
0002f988 00002cd0 R secondary_mcu_image
00032658 00000004 R secondary_mcu_image_size
00032e64 00000e2c R secondary_mcu_boot
00033c92 00000002 R secondary_mcu_boot_size
000067ac 00000018 T tuya_mcu_ota_may_be_own
"""
# the transition build (NO_MCU_FLASHER): the identity question and the image, no SWD master
TRANSITION = "".join(line + "\n" for line in ZDMS16.splitlines()
                     if not any(n in line for n in ("mcu_flasher", "swd_begin",
                                                    "secondary_mcu_boot")))
TOUCH_SWITCH = """\
0002f988 00000001 R secondary_mcu_image
00032658 00000004 R secondary_mcu_image_size
000067ac 00000004 T tuya_mcu_ota_may_be_own
"""


@pytest.mark.parametrize("listing, with_image, ok", [
    (ZDMS16, True, True),
    (ZDMS16, False, False),
    (TOUCH_SWITCH, False, True),
    (TOUCH_SWITCH, True, False),
    # the linker dropped the unused one-byte image
    ("000067ac 00000004 T tuya_mcu_ota_may_be_own\n", False, True),
    # Open Dimmer code without an image, and an image without the code
    (TOUCH_SWITCH + "00843db0 0000000c b g_ident_timer\n", False, False),
    (ZDMS16.replace("00006708 00000058 t ident_ask\n", ""), True, False),
    # the SWD master in a board without an image, or missing in one with it
    (TOUCH_SWITCH + "00007120 00000180 T mcu_flasher_task\n", False, False),
    (ZDMS16.replace("00007120 00000180 T mcu_flasher_task\n", ""), True, False),
    (ZDMS16.replace("00002cd0 R secondary_mcu_image\n", "00000010 R secondary_mcu_image\n"),
     True, False),
    # the SWD master without the bootloader it writes (an emptied or missing array)
    (ZDMS16.replace("00000e2c R secondary_mcu_boot\n", "00000000 R secondary_mcu_boot\n"),
     True, False),
    (ZDMS16.replace("00000e2c R secondary_mcu_boot\n", "000003ff R secondary_mcu_boot\n"),
     True, False),
    (ZDMS16.replace("00000e2c R secondary_mcu_boot\n", "00000400 R secondary_mcu_boot\n"),
     True, True),
    (ZDMS16.replace("00032e64 00000e2c R secondary_mcu_boot\n", ""), True, False),
])
def test_the_check_reads_the_listing(tmp_path, listing, with_image, ok):
    res = check(fake_nm(tmp_path, listing), tmp_path / "fw.elf", with_image)
    assert (res.returncode == 0) == ok, res.stdout + res.stderr


@pytest.mark.parametrize("listing, ok", [
    (TRANSITION, True),
    (ZDMS16, False),                                   # the full build is no transition build
    # any part of the SWD master left in
    (TRANSITION + "00007120 00000180 T mcu_flasher_task\n", False),
    (TRANSITION + "0000dafc 00000408 T mcu_flasher_early\n", False),
    (TRANSITION + "0000cee0 0000003c T swd_begin\n", False),
    (TRANSITION + "00032e64 00000e2c R secondary_mcu_boot\n", False),
    # Open Dimmer support is still needed: identity question and image
    (TRANSITION.replace("00006708 00000058 t ident_ask\n", ""), False),
    (TRANSITION.replace("00843db0 0000000c b g_ident_timer\n", ""), False),
    (TRANSITION.replace("00002cd0 R secondary_mcu_image\n", "00000001 R secondary_mcu_image\n"),
     False),
    (TOUCH_SWITCH, False),
])
def test_the_transition_mode_reads_the_listing(tmp_path, listing, ok):
    res = check(fake_nm(tmp_path, listing), tmp_path / "fw.elf", True, True)
    assert (res.returncode == 0) == ok, res.stdout + res.stderr
    if ok:
        assert "with an image and no SWD master" in res.stdout
