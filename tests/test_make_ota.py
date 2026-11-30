"""make_ota.py: the checks of a Telink OTA file before it is written.

- --max-size: a file that is not below the device's OTA client limit is not written. The Telink
  SDK refuses a QueryNextImageResponse whose image size (the whole .zigbee file) is over
  FLASH_OTA_IMAGE_MAX_SIZE, and its client erases size / 4096 + 1 sectors, so a file of exactly
  the limit would erase the sector after the slot: the check is strict. src/telink/Makefile
  passes the limit of each file kind (OTA_KIND): the map's FLASH_OTA_IMAGE_MAX_SIZE (0x34000 in
  the 512 KB map, 0x40000 in the 1 MB map), the 512 KB map's for a transition file, at most
  0x37000 for from_tuya. The files make_ota.py writes are 16 k + 66 bytes (padding to 16, CRC,
  headers): never a multiple of 4 KB.
- every file: no Telink start-up flag "KNLT" at image offsets 0x8008 / 0x20008 (main.c and
  ensure_ota_scheme.c read it there at every start-up from either slot).
- --from-tuya: below 0x37000 whatever --max-size says, no start-up flag at offset 0x18008 (the
  copy at 0x8000 that stays in slot 0x0) and no NV sector header where the conversion leaves the
  image (0x70000, 0x77000, 0x8000, 0x40000) at a sector start of a map the firmware reads."""
import ctypes
import importlib.util
import random
import re
import struct
import subprocess
from pathlib import Path

import pytest

click_testing = pytest.importorskip("click.testing")

ROOT = Path(__file__).resolve().parent.parent
LIMIT_512K = 0x34000
LIMIT_1M = 0x40000
FROM_TUYA_MAX = 0x37000
# Zigbee OTA header + sub-element header + the CRC make_ota.py appends.
OVERHEAD = 56 + 6 + 4
HEADERS = 56 + 6


def make_ota():
    spec = importlib.util.spec_from_file_location(
        "make_ota", ROOT / "src" / "telink" / "make_ota.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


M = make_ota()


def run_data(tmp_path, data: bytes, max_size: int | None = None, from_tuya: str | None = None,
             slots: bool = False):
    src = tmp_path / "fw.bin"
    out = tmp_path / "fw.zigbee"
    if out.exists():
        out.unlink()
    src.write_bytes(data)
    args = ["create-ota", "--image-type", "0xb810", "--file-version", "0x01130300"]
    if max_size is not None:
        args += ["--max-size", hex(max_size)]
    if from_tuya is not None:
        args += ["--from-tuya", from_tuya]
    if slots:
        args += ["--slots-over-512k"]
    result = click_testing.CliRunner().invoke(M.cli, [*args, str(src), str(out)])
    return result, out


def run(tmp_path, bin_size, max_size, from_tuya=None):
    return run_data(tmp_path, b"\x00" * bin_size, max_size, from_tuya)


def ready(size: int) -> bytes:
    """A bin that already has the Telink OTA magic: make_ota.py takes it as it is (no padding,
    no CRC), so the file is exactly size + 62 bytes."""
    data = bytearray(size)
    data[6:8] = M.TELINK_OTA_MAGIC
    return bytes(data)


# --- the size limit ------------------------------------------------------------------------

def test_a_file_one_byte_below_the_limit_is_written(tmp_path):
    result, out = run_data(tmp_path, ready(LIMIT_512K - HEADERS - 1), LIMIT_512K)
    assert result.exit_code == 0, result.output
    assert out.stat().st_size == LIMIT_512K - 1
    assert "1 left" in result.output


@pytest.mark.parametrize("limit", [LIMIT_512K, LIMIT_1M, FROM_TUYA_MAX])
def test_a_file_of_exactly_the_limit_is_refused(tmp_path, limit):
    # the client would erase limit / 4096 + 1 sectors: one past the slot
    result, out = run_data(tmp_path, ready(limit - HEADERS), limit)
    assert result.exit_code != 0
    assert f"{limit} bytes, exactly the {limit} byte" in result.output
    assert not out.exists()


def test_padding_and_crc_count_against_the_limit(tmp_path):
    # The raw bin + headers would be exactly 0x34000, but make_ota.py pads the
    # bin to 16 B (2 more) before the CRC: 2 bytes over, nothing written.
    result, out = run(tmp_path, LIMIT_512K - OVERHEAD, LIMIT_512K)
    assert result.exit_code != 0
    assert "212994 bytes, 2 over" in result.output
    assert not out.exists()


def test_old_from_tuya_bound_is_refused(tmp_path):
    # 0x38000 was once taken as the limit; the SDK client takes 16 KB less.
    result, out = run(tmp_path, 0x38000, LIMIT_512K)
    assert result.exit_code != 0
    assert not out.exists()


def test_low_margin_warns(tmp_path):
    # The ZDMS16-2 image of this branch: 211677 B bin -> 211746 B file.
    result, out = run(tmp_path, 211677, LIMIT_512K)
    assert result.exit_code == 0, result.output
    assert out.stat().st_size == 211746
    assert "WARNING" in result.output and "1246 left" in result.output

    result, _ = run(tmp_path, 100000, LIMIT_512K)
    assert result.exit_code == 0 and "WARNING" not in result.output


def test_every_written_file_is_16k_plus_66_bytes():
    """So no file is a multiple of 4 KB: the strict check never refuses a file the client would
    take whole, and the largest file erases only sectors of its slot."""
    # (a firmware image is at least its 0x20 byte header)
    sizes = list(range(0x20, 0x60)) + list(range(0x33F00, 0x34000)) + \
        random.Random(1).sample(range(0x60, 0x40000), 400)
    for size in sizes:
        data = M.make_ota_image(b"\x00" * size, 0x1141, 0xB810, 1, "x")
        assert len(data) % 16 == 2, size
        assert len(data) % 4096 != 0
        assert len(data) == HEADERS + (size + 15) // 16 * 16 + 4


# --- start-up flags --------------------------------------------------------------------------

def with_bytes(size: int, offset: int, value: bytes) -> bytes:
    assert offset + len(value) <= size
    data = bytearray(size)
    data[offset:offset + len(value)] = value
    return bytes(data)


@pytest.mark.parametrize("offset", [0x8008, 0x20008])
def test_the_start_up_flag_at_a_slot_offset_is_refused(tmp_path, offset):
    result, out = run_data(tmp_path, with_bytes(0x30000, offset, b"KNLT"), LIMIT_512K)
    assert result.exit_code != 0
    assert f"\"KNLT\" at offset 0x{offset:X}" in result.output
    assert not out.exists()


@pytest.mark.parametrize("offset, value", [(0x8008, b"KNLS"), (0x8009, b"KNLT"), (0x20004, b"KNLT"),
                                           (0x18008, b"KNLT"), (0x8, b"KNLT")])
def test_other_bytes_are_no_start_up_flag(tmp_path, offset, value):
    # 0x18008 matters for from_tuya only; offset 8 is the image's own flag (set by the linker)
    result, out = run_data(tmp_path, with_bytes(0x30000, offset, value), LIMIT_512K)
    assert result.exit_code == 0, result.output


def test_a_short_image_is_not_read_past_its_end(tmp_path):
    # the flag's last bytes would be past the image: nothing to refuse
    result, _ = run_data(tmp_path, with_bytes(0x800A, 0x8008, b"KN"), LIMIT_512K)
    assert result.exit_code == 0, result.output


def test_from_tuya_also_refuses_the_flag_the_copy_at_0x8000_leaves_at_0x20008(tmp_path):
    data = with_bytes(0x30000, 0x18008, b"KNLT")
    result, out = run_data(tmp_path, data, LIMIT_512K, from_tuya="512K")
    assert result.exit_code != 0 and "offset 0x18008" in result.output
    assert not out.exists()


# --- from_tuya: its own limit ----------------------------------------------------------------

@pytest.mark.parametrize("max_size", [LIMIT_1M, None])
def test_from_tuya_stays_below_0x37000(tmp_path, max_size):
    result, out = run_data(tmp_path, ready(FROM_TUYA_MAX - HEADERS - 1), max_size, from_tuya="1M")
    assert result.exit_code == 0, result.output
    assert "1 left below the 225280 byte (0x37000)" in result.output
    result, out = run_data(tmp_path, ready(FROM_TUYA_MAX - HEADERS), max_size, from_tuya="1M")
    assert result.exit_code != 0 and not out.exists()
    result, out = run_data(tmp_path, ready(0x3F000), max_size, from_tuya="1M")
    assert result.exit_code != 0 and "over the 225280 byte (0x37000)" in result.output


def test_from_tuya_keeps_a_lower_limit(tmp_path):
    # the 512 KB map's 0x34000 stays the limit of a 512 KB-map board's from_tuya file
    result, out = run_data(tmp_path, ready(LIMIT_512K - HEADERS), LIMIT_512K, from_tuya="512K")
    assert result.exit_code != 0 and "exactly the 212992 byte" in result.output


def test_the_from_tuya_limit_is_the_makefiles():
    makefile = (ROOT / "src" / "telink" / "Makefile").read_text()
    assert int(re.search(r"^FROM_TUYA_OTA_MAX := (0x[0-9A-F]+)$", makefile, re.M).group(1), 16) \
        == M.FROM_TUYA_MAX == FROM_TUYA_MAX


# --- from_tuya: NV sector headers where the conversion leaves the image ---------------------

@pytest.fixture(scope="module")
def xcrc32(tmp_path_factory):
    """src/zigbee/crc32_nibble.c (the SDK's xcrc32 in the firmware) for the host."""
    so = tmp_path_factory.mktemp("crc") / "crc.so"
    subprocess.run(["cc", "-O1", "-shared", "-fPIC", "-I", str(ROOT / "src"),
                    str(ROOT / "src" / "zigbee" / "crc32_nibble.c"), "-o", str(so)], check=True)
    lib = ctypes.CDLL(str(so))
    lib.xcrc32.restype = ctypes.c_uint
    lib.xcrc32.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_uint]
    return lambda data: lib.xcrc32(data, len(data), 0xFFFFFFFF)


def test_the_sector_check_bits_are_the_sdks(xcrc32):
    for id_name in range(256):
        for sect in range(4):
            data = bytes([id_name, sect])
            assert M.raw_crc32(data) == xcrc32(data)


def header(used: int, id_name: int, sect: int = 0, good_check: bool = True) -> bytes:
    check = M.raw_crc32(bytes([id_name, sect])) & 0x3F
    if not good_check:
        check ^= 1
    return struct.pack("<HBB", used, id_name, (check << 2) | sect)


@pytest.mark.parametrize("hdr, module, taken", [
    (header(0xFAFA, 0), 0, True),                 # ready to be checked: the check bits decide
    (header(0xFAFA, 3, 1), 0, True),              # (nv_sector_read() does not compare the id then)
    (header(0xFAFA, 0, good_check=False), 0, False),
    (header(0x5A5A, 6, good_check=False), 6, True),   # valid: no check bits read
    (header(0x5A5A, 5), 6, False),                # another module's
    (header(0x7A7A, 7, 1), 7, True),
    (header(0x7A7A, 7, 1, good_check=False), 7, False),
    (header(0x5050, 0), 0, False),                # invalid
    (b"\xff\xff\xff\xff", 0, False),              # erased
])
def test_sdk_takes_nv_sector(hdr, module, taken):
    assert M.sdk_takes_nv_sector(hdr, module) == taken


# (image offset, the address it lands at, module there, maps whose firmware reads it)
PLACES = [
    (0x34000 - 0x8000, 0x34000, 0, ("512K", "1M")),   # 512 KB map ZB_INFO, the copy at 0x8000
    (0x3E000 - 0x8000, 0x3E000, 5, ("512K", "1M")),   # its OTA module (the last one below 0x37000)
    (0x7A000 - 0x77000, 0x7A000, 6, ("512K", "1M")),  # 512 KB map APP, the staging at 0x77000
    (0x7E000 - 0x77000, 0x7E000, 7, ("512K", "1M")),  # its key pairs' 2nd (8 KB) sector
    (0x80000 - 0x77000, 0x80000, 0, ("1M",)),         # 1 MB map ZB_INFO
    (0x8C000 - 0x77000, 0x8C000, 6, ("1M",)),         # 1 MB map APP
    (0x92000 - 0x77000, 0x92000, 7, ("1M",)),         # its key pairs' 2nd (16 KB) sector
    (0x7A000 - 0x70000, 0x7A000, 6, ("512K", "1M")),  # the same sectors, the factory firmware's
    (0x7E000 - 0x70000, 0x7E000, 7, ("512K", "1M")),  # real staging at 0x70000 (ZDMS16-2, TS110E)
    (0x80000 - 0x70000, 0x80000, 0, ("1M",)),
    (0x8C000 - 0x70000, 0x8C000, 6, ("1M",)),
    (0x92000 - 0x70000, 0x92000, 7, ("1M",)),
]


@pytest.mark.parametrize("offset, addr, module, maps", PLACES,
                         ids=[f"0x{p[1]:X}-from-0x{p[1] - p[0]:X}" for p in PLACES])
@pytest.mark.parametrize("flash_map", ["512K", "1M"])
def test_from_tuya_refuses_a_sector_header_where_the_firmware_reads_one(tmp_path, offset, addr,
                                                                        module, maps, flash_map):
    data = with_bytes(0x36800, offset, header(0x5A5A, module))
    result, out = run_data(tmp_path, data, LIMIT_1M, from_tuya=flash_map)
    if flash_map in maps:
        assert result.exit_code != 0
        assert f"offset 0x{offset:X} at 0x{addr:X}, a sector start of NV module {module}" in \
            result.output
        assert not out.exists()
    else:
        assert result.exit_code == 0, result.output
    # a normal file: the conversion's copies are no concern
    result, out = run_data(tmp_path, data, LIMIT_1M)
    assert result.exit_code == 0, result.output


@pytest.mark.parametrize("offset", [0x34000 - 0x8000 + 4, 0x34000 - 0x8000 + 0x800,
                                    0x80000 - 0x77000 - 0x1000 + 0x10,
                                    0x80000 - 0x70000 + 4, 0x7A000 - 0x70000 - 0x800])
def test_from_tuya_takes_a_header_pattern_away_from_a_sector_start(tmp_path, offset):
    data = with_bytes(0x36000, offset, header(0x5A5A, 0))
    result, out = run_data(tmp_path, data, LIMIT_1M, from_tuya="1M")
    assert result.exit_code == 0, result.output


def test_the_factory_staging_base_is_checked():
    # the factory firmware of the ZDMS16-2 and the TS110E stages at 0x70000; the SDK's default
    # 0x77000 stays checked as well
    assert {0x70000, 0x77000, 0x8000, 0x40000} == set(M.FROM_TUYA_COPIES)


# --- a normal 1 MB-map file: its bytes where it is staged, over the 512 KB map's NV ----------

# (image offset, the address it lands at, the module there)
SLOT_PLACES = [(0x34000, 0x34000, 0), (0x3F000, 0x3F000, 5),      # staged at 0x0
               (0x3A000, 0x7A000, 6), (0x3E000, 0x7E000, 7)]      # staged at 0x40000


@pytest.mark.parametrize("offset, addr, module", SLOT_PLACES, ids=[f"0x{p[1]:X}" for p in SLOT_PLACES])
def test_a_1m_file_hides_no_512k_sector_header_where_it_is_staged(tmp_path, offset, addr, module):
    data = with_bytes(0x3F800, offset, header(0x7A7A, module))
    result, out = run_data(tmp_path, data, LIMIT_1M, slots=True)
    assert result.exit_code != 0 and not out.exists()
    assert f"offset 0x{offset:X} at 0x{addr:X}, a sector start of NV module {module}" in result.output
    result, out = run_data(tmp_path, data, LIMIT_1M)       # a 512 KB-map firmware's file: no concern
    assert result.exit_code == 0, result.output


@pytest.mark.parametrize("offset", [0x34004, 0x3A800, 0x3F010])
def test_a_1m_file_with_a_header_pattern_elsewhere_is_written(tmp_path, offset):
    data = with_bytes(0x3F800, offset, header(0x7A7A, 0))
    result, out = run_data(tmp_path, data, LIMIT_1M, slots=True)
    assert result.exit_code == 0, result.output


def test_a_1m_file_below_0x34000_has_nothing_there(tmp_path):
    result, out = run_data(tmp_path, b"\x5a" * 0x33000, LIMIT_1M, slots=True)
    assert result.exit_code == 0, result.output


def test_the_checked_sector_starts_are_the_maps():
    # proj/drivers/drv_nv.h MODULES_START_ADDR / NV_SECTOR_SIZE, both maps
    old = M.NV_SECTORS["512K"]
    new = M.NV_SECTORS["1M"]
    assert old[:2] == [(0x34000, 0), (0x35000, 0)] and old[11] == (0x3F000, 5)
    assert old[12:] == [(0x7A000, 6), (0x7B000, 6), (0x7C000, 7), (0x7E000, 7)]
    assert new[:2] == [(0x80000, 0), (0x81000, 0)] and new[13] == (0x8D000, 6)
    assert new[14:] == [(0x8E000, 7), (0x92000, 7)]
    assert new[-1][0] + 0x4000 == 0x96000   # the 1 MB map's NV ends there


# --- the Makefile's ota target ---------------------------------------------------------------

def test_telink_ota_target_passes_the_sdk_limit():
    makefile = (ROOT / "src" / "telink" / "Makefile").read_text()
    recipe = re.search(r"^ota:.*?(?=^\S)", makefile, re.S | re.M).group(0)
    assert "FLASH_OTA_IMAGE_MAX_SIZE" in makefile
    assert "$(OTA_MAX_SIZE_SH)" in recipe
    assert "--max-size $$max_size" in recipe
    assert "--from-tuya" in recipe
    assert "$(if $(and $(filter normal,$(OTA_KIND)),$(filter 1M,$(FLASH_MAP))),--slots-over-512k)" \
        in recipe
    # A refused file must fail the build, not just print an error.
    assert re.search(r"\$\(OTA_FILE\) \|\| exit 1", recipe)
