"""The SDK's flash_list as a plain list of flash chip MIDs (patch_sdk/platform/chip_8258/flash/
flash_common.c.patch), in the 1 MB flash map's builds only (sdk.mk, FLASH_MAP=1M: the ZDMS16-2).

The SDK's table also holds each chip's lock functions. Nothing in the firmware calls them, but
their pointers kept the nine chips' lock drivers in the image (~1.4 KB). The only reader,
flash_read_mid_uid_with_check(), compares the MID alone.

- sdk.mk: the patch only with FLASH_MAP=1M (every other board's image stays as it is);
- the patch: the SDK table's MIDs, in its order;
- the SDK's flash_common.c and the patched one built for the host over stand-ins of the flash
  driver: the same answer (and the same UID read) for every MID of the table and unknown ones;
- the patched file compiled with tc32-gcc by the Makefile's own command: no reference to a lock
  driver (the SDK's object has them)."""
import ctypes
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TELINK_DIR = ROOT / "src" / "telink"
SDK = ROOT / "telink_tools" / "sdk"
SDK_FILE = SDK / "platform" / "chip_8258" / "flash" / "flash_common.c"
PATCH = TELINK_DIR / "patch_sdk" / "platform" / "chip_8258" / "flash" / "flash_common.c.patch"
TC32_BIN = ROOT / "telink_tools" / "toolchain" / "tc32" / "bin"
REL = "platform/chip_8258/flash/flash_common.c"


def need_sdk():
    if not SDK_FILE.is_file():
        pytest.skip("no SDK checkout at telink_tools/sdk")


def sdk_text() -> str:
    return SDK_FILE.read_bytes().replace(b"\r", b"").decode()


def patched_text(d: Path) -> str:
    """The SDK's file, its CRs dropped and the patch applied, as sdk.mk does."""
    orig = d / "flash_common.c.orig"
    orig.write_text(sdk_text())
    out = subprocess.run(["patch", "-s", "-o", "-", str(orig)], stdin=PATCH.open("rb"),
                         capture_output=True, check=True).stdout.decode()
    orig.unlink()
    return out


def sdk_table() -> list[tuple[int, list[str]]]:
    """The SDK's flash_list rows: (MID, the names in the row after it)."""
    body = re.search(r"const flash_hal_handler_t flash_list\[\] = \{(.*?)\n\};", sdk_text(),
                     re.S).group(1)
    rows = re.findall(r"\{(0x[0-9A-Fa-f]+),([^}]*)\}", body)
    return [(int(mid, 16), [n.strip() for n in rest.split(",")]) for mid, rest in rows]


def sdk_patched(**overrides) -> list[str]:
    args = [f"{k}={v}" for k, v in overrides.items()]
    out = subprocess.run(["make", "-s", "-C", str(TELINK_DIR), "-pn", "help", *args],
                         capture_output=True, text=True, timeout=60).stdout
    return re.search(r"^SDK_PATCHED :?= (.*)$", out, re.M).group(1).split()


@pytest.mark.parametrize("flash_map, patched", [("1M", True), ("512K", False), ("", False)])
@pytest.mark.parametrize("board", [{}, {"DIMMER_ONLY": "1", "HK_DIMMER": "1"},
                                   {"DIMMER_ONLY": "1", "SECONDARY_MCU_IMAGE": "1"}],
                         ids=["plain", "ts110e", "zdms16_2"])
def test_only_the_1m_map_builds_take_the_patch(flash_map, patched, board):
    got = sdk_patched(FLASH_MAP=flash_map, **board)
    assert (REL in got) == patched
    # the other patched SDK files in every build
    assert {"proj/drivers/drv_nv.c", "zigbee/zdo/zdp.c"} <= set(got)
    assert sdk_patched(**board).count(REL) == 0       # the Makefile's default map: 512K


def test_the_patch_keeps_the_sdks_mids_in_order(tmp_path):
    need_sdk()
    text = patched_text(tmp_path)
    mids = [int(m, 16) for m in re.findall(
        r"^\t(0x[0-9A-Fa-f]+),$",
        re.search(r"static const unsigned int flash_list_mid\[\] = \{(.*?)\n\};", text,
                  re.S).group(1), re.M)]
    table = sdk_table()
    assert len(table) == 9
    assert mids == [mid for mid, _ in table]
    assert "flash_hal_handler_t flash_list[]" not in text
    assert "if(flash_list_mid[i] == *flash_mid){" in text
    assert "FLASH_CNT = sizeof(flash_list_mid)/sizeof(flash_list_mid[0]);" in text


HARNESS = r"""
#include <string.h>
#include "flash_common.h"
static unsigned int mid_now;
static int uid_reads;
static unsigned char uid_cmd;
static const unsigned char *uid_now;
unsigned int flash_read_mid(void) { return mid_now; }
void flash_read_uid(unsigned char idcmd, unsigned char *buf) {
    uid_reads++;
    uid_cmd = idcmd;
    memcpy(buf, uid_now, 16);
}
int h_check(unsigned int mid, const unsigned char *uid, int *reads, int *cmd, unsigned int *mid_out) {
    unsigned char out[16];
    memset(out, 0xEE, sizeof(out));
    mid_now = mid;
    uid_now = uid;
    uid_reads = 0;
    uid_cmd = 0;
    int r = flash_read_mid_uid_with_check(mid_out, out);
    *reads = uid_reads;
    *cmd = uid_cmd;
    return r;
}
"""


def stand_in_header(names: set[str]) -> str:
    """flash_common.h for the host: the flash driver's two functions and, for the SDK's table,
    its types and stand-ins of the lock drivers it names."""
    funcs = sorted(n for n in names if n.startswith("flash_"))
    consts = sorted(n for n in names if n.startswith("FLASH_LOCK_"))
    return "\n".join([
        "typedef unsigned char (*flash_lock_fp)(unsigned int);",
        "typedef unsigned char (*flash_unlock_fp)(void);",
        "typedef unsigned int (*flash_get_lock_block_fp)(void);",
        "typedef struct { unsigned int mid; flash_get_lock_block_fp get_lock;",
        "    flash_unlock_fp unlock; flash_lock_fp lock_func; unsigned int lock_size; }",
        "    flash_hal_handler_t;",
        "#define FLASH_READ_UID_CMD_GD_PUYA_ZB_TH 0x4B",
        "unsigned int flash_read_mid(void);",
        "void flash_read_uid(unsigned char idcmd, unsigned char *buf);",
        "int flash_read_mid_uid_with_check(unsigned int *flash_mid, unsigned char *flash_uid);",
        *[f"#define {c} 0" for c in consts],
        *[f"static inline unsigned int {f}_stand_in(void) {{ return 0; }}" for f in funcs],
        *[f"#define {f} ((void *){f}_stand_in)" for f in funcs],
        "",
    ])


def host_lib(d: Path, source: str) -> ctypes.CDLL:
    d.mkdir()
    names = {n for _, row in sdk_table() for n in row}
    (d / "flash_common.h").write_text(stand_in_header(names))
    (d / "flash_common.c").write_text(source)
    (d / "harness.c").write_text(HARNESS)
    so = d / "fc.so"
    subprocess.run(["cc", "-O1", "-fPIC", "-shared", "-w", "-I", str(d), str(d / "flash_common.c"),
                    str(d / "harness.c"), "-o", str(so)], check=True)
    lib = ctypes.CDLL(str(so))
    lib.h_check.argtypes = [ctypes.c_uint, ctypes.c_char_p, ctypes.POINTER(ctypes.c_int),
                            ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_uint)]
    return lib


NO_UID = bytes([0x51, 0x01] * 8)       # what a flash without a UID answers (flash_common.c)
A_UID = bytes(range(0x10, 0x20))


def answers(lib: ctypes.CDLL, mid: int, uid: bytes) -> tuple[int, int, int, int]:
    reads, cmd, mid_out = ctypes.c_int(), ctypes.c_int(), ctypes.c_uint()
    r = lib.h_check(mid, uid, ctypes.byref(reads), ctypes.byref(cmd), ctypes.byref(mid_out))
    return r, reads.value, cmd.value, mid_out.value


def test_the_patched_check_answers_as_the_sdks(tmp_path):
    need_sdk()
    sdk = host_lib(tmp_path / "sdk", sdk_text())
    patched = host_lib(tmp_path / "patched", patched_text(tmp_path))
    known = [mid for mid, _ in sdk_table()]
    unknown = [0, 0xFFFFFFFF, 0x1460C9, 0x011460C9, 0x021460C8, 0x1360C7, 0x13325F]
    for mid in known + unknown:
        for uid in (NO_UID, A_UID):
            want = answers(sdk, mid, uid)
            assert answers(patched, mid, uid) == want, hex(mid)
            if mid in known:   # read with the GD/PUYA/ZB/TH command; 1 with a UID, 0 without
                assert want == (int(uid == A_UID), 1, 0x4B, mid)
            else:
                assert want == (0, 0, 0, mid)


def tc32_object(tmp_path: Path, flash_map: str) -> Path:
    """flash_common.c compiled by the Makefile's own command for a ZDMS16-2 build of this map:
    the patched file for 1M, the SDK's for 512K."""
    if not ((TC32_BIN / "tc32-elf-gcc").is_file() and SDK_FILE.is_file()):
        pytest.skip("no tc32 toolchain or SDK at telink_tools")
    obj = f"../../build/telink/sdk/{REL[:-2]}.o"
    out = subprocess.run(["make", "-s", "-C", str(TELINK_DIR), "-n", "-B", obj,
                          f"FLASH_MAP={flash_map}", "DIMMER_ONLY=1", "SECONDARY_MCU_IMAGE=1"],
                         capture_output=True, text=True, timeout=60).stdout
    cmd = [line for line in out.splitlines() if "tc32-elf-gcc" in line and " -c " in line]
    assert len(cmd) == 1, out
    d = tmp_path / flash_map
    d.mkdir()
    o = d / "flash_common.o"
    line = cmd[0].replace(f"-o {obj}", f"-o {o}")
    if flash_map == "1M":
        src = f"../../build/telink/sdk_patched/{REL}"
        assert line.endswith(f" {src}") and "-fpack-struct" in line
        (d / "flash_common.c").write_text(patched_text(d))
        line = line[:-len(src)] + str(d / "flash_common.c")
    else:
        assert line.endswith(f" ../../telink_tools/sdk/{REL}")
    subprocess.run(line, shell=True, cwd=TELINK_DIR, check=True, capture_output=True)
    return o


@pytest.mark.parametrize("flash_map", ["1M", "512K"])
def test_tc32_the_lock_drivers_are_referenced_only_by_the_sdks_table(tmp_path, flash_map):
    obj = tc32_object(tmp_path, flash_map)
    undefined = subprocess.run([str(TC32_BIN / "tc32-elf-nm"), "-u", str(obj)],
                               capture_output=True, text=True, check=True).stdout.split()
    lock = sorted(s for s in undefined if re.match(r"flash_(get_lock_block_|unlock_|lock_)mid", s))
    names = sorted({n for _, row in sdk_table() for n in row if n.startswith("flash_")})
    assert lock == ([] if flash_map == "1M" else names)
    assert {"flash_read_mid", "flash_read_uid"} <= set(undefined)
