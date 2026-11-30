"""The Basic cluster's dateCode from the build (src/zigbee/build_date.h, src/telink/Makefile
BUILD_DATE).

With BUILD_DATE_STR the digits are read from one constant at run time: the code is the same on
every day, so a rebuild of the same source on another day differs in the 8 date bytes only. From
__DATE__ the compiler folds the digits into the code, whose size then changes with the date and
moves everything linked after it (an image rebuilt on another day was not the image tested).
"""
import ctypes
import datetime
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TC32 = ROOT / "telink_tools" / "toolchain" / "tc32" / "bin"
# as src/zigbee/basic_cluster.c calls it: into the header's static buffer (with a destination
# the compiler knows, tc32-gcc folds a constant source into the code)
SOURCE = ('#include "build_date.h"\n'
          'char *h_date(void) { zb_build_date_init(ZB_BUILD_DATE_YYYYMMDD);'
          ' return ZB_BUILD_DATE_YYYYMMDD; }\n')
FLAGS = ["-Wall", "-Werror", "-I", str(ROOT / "src" / "zigbee")]
DATES = ("20261129", "20270103", "20261231", "20260101")


def date_define(date):
    return [f'-DBUILD_DATE_STR="{date}"'] if date else []


def host_date(d: Path, date) -> bytes:
    (d / "d.c").write_text(SOURCE)
    so = d / f"d-{date}.so"
    subprocess.run(["cc", "-O2", "-shared", "-fPIC", *FLAGS, *date_define(date), str(d / "d.c"),
                    "-o", str(so)], check=True)
    lib = ctypes.CDLL(str(so))
    lib.h_date.restype = ctypes.c_void_p
    return ctypes.string_at(lib.h_date(), 9)


@pytest.mark.parametrize("date", DATES)
def test_the_date_code_is_the_builds_date(tmp_path, date):
    assert host_date(tmp_path, date) == b"\x08" + date.encode()


def test_without_a_given_date_the_compilers_date(tmp_path):
    got = host_date(tmp_path, None)
    assert got[0] == 8 and datetime.datetime.strptime(got[1:].decode(), "%Y%m%d")


def tc32_text(d: Path, date: str, opt: str) -> bytes:
    (d / "d.c").write_text(SOURCE)
    obj, text = d / f"d-{date}{opt}.o", d / f"d-{date}{opt}.text"
    subprocess.run([str(TC32 / "tc32-elf-gcc"), opt, "-ffunction-sections", *FLAGS,
                    *date_define(date), "-c", str(d / "d.c"), "-o", str(obj)], check=True)
    subprocess.run([str(TC32 / "tc32-elf-objcopy"), "-O", "binary", "-j", ".text.h_date",
                    str(obj), str(text)], check=True)
    return text.read_bytes()


@pytest.mark.parametrize("opt", ["-Os", "-O2"])
def test_the_firmwares_code_does_not_depend_on_the_date(tmp_path, opt):
    """tc32-gcc, the image's compiler. From a constant it can see through (a const array, also a
    const volatile one, or a pointer that is not volatile) each of these dates gives other code,
    the last one a shorter one (which digits repeat decides how many constants it loads)."""
    if not (TC32 / "tc32-elf-gcc").exists():
        pytest.skip("no tc32 toolchain at telink_tools/toolchain")
    code = {date: tc32_text(tmp_path, date, opt) for date in DATES}
    assert code[DATES[0]] and len(set(code.values())) == 1
