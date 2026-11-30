"""The 1 MB flash map's start-up and the transition build's NV migration (plan
ZTU-1MB-PLAN-2026-11-26 section 6, tests T1..T25 of section 8.1):
- src/zigbee/nv_map_log.h, pure (built without the SDK): the record codec over every torn
  variant (T1), the fold (T2), the counter rule, the maps' geometry;
- src/telink/hal/nv_map.c and nv_migrate.c over the real NV code (tests/nv_migrate_host.py): the
  old firmware's NV read by its own readers must be what the new firmware's readers find after
  the migration (T3..T5), at a power cut at every flash op, clean or torn, once or twice (T6); the
  frame counter (T7), the factory-reset flag (T8, T9), FRESH and the W4c take (T10..T12), the
  security record (T13), the slots and the running image (T14), the give-up (T15), a 512 KB chip
  (T16), the log (T17), idempotency (T18), the later builds (T19), the debug re-run (T20), the
  log lost after the commit (T22), a 512 KB-map firmware run since (T23), the counter's module
  alone (T24); T25 (the i token) is tests/test_flash_map_1m.py's;
- the source (T21): the hook's place, the erase allow list, the debug parts only in debug
  objects, Basic 0xff60 / 0xff61 in the stub;
- mutations of the key rules, each caught by its check.
The SDK tests are skipped without the SDK checkout at telink_tools/sdk."""
import ctypes
import random
import re
import struct
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nv_migrate_host as h  # noqa: E402
from nv_migrate_host import (FC_FALLBACK, FC_MARGIN, FRESH, GAVE_APP, GAVE_EMPTY, MIGRATED,  # noqa: E402
                             NEW_NV, NEW_NV_END, NEW_RST, OLD_NV1, OLD_NV1_END, OLD_NV2,
                             OLD_NV2_END, OLD_RST, RECOVERED, LOG_ADDR, LOG_END, MAGIC, Rig)

ROOT = Path(__file__).resolve().parent.parent
TELINK_DIR = ROOT / "src" / "telink"
TC32_BIN = ROOT / "telink_tools" / "toolchain" / "tc32" / "bin"

TAGS = [h.T_ATTEMPT, h.T_DONE, h.T_CLEAN, h.T_RSTFLAG, h.T_EPOCH, h.T_REARM, h.T_FC_LO,
        h.T_FC_MID, h.T_FC_HI]


def need_sdk():
    if not h.DRV_NV_C.is_file():
        pytest.skip("no SDK checkout at telink_tools/sdk")


# --- nv_map_log.h, pure ------------------------------------------------------------------------

@pytest.fixture(scope="module")
def log_lib(tmp_path_factory):
    return h.build_log(tmp_path_factory.mktemp("nvmap_log"))


def test_t1_every_whole_record_decodes_and_no_torn_one_does(log_lib):
    """Each tag has exactly 4 ones; a record has 16 zero bits: every one of the 65535 ways a cut
    write leaves some of them set must fail to decode."""
    assert all(bin(t).count("1") == 4 for t in TAGS) and len(set(TAGS)) == len(TAGS)
    for tag in TAGS:
        for p in (0, 1, 2, 5, 0x7FF, 0x800, 0xAAA, 0xFFE, 0xFFF):
            w = log_lib.h_rec(tag, p)
            assert w == h.rec(tag, p)
            got = ctypes.c_uint16()
            assert log_lib.h_tag(w, ctypes.byref(got)) == tag and got.value == p
            assert f"{w:032b}".count("0") == 16
            assert log_lib.h_torn(w) == 0, (hex(tag), p)


def test_t1_blank_magic_fills_and_random_words(log_lib):
    """No fill of one byte or one halfword repeated is a record of ours (no tag has
    complementary nibbles), nor the blank word or the magic."""
    got = ctypes.c_uint16()
    s = h.LogState()
    fills = [b * 0x01010101 for b in range(256)] + [x * 0x00010001 for x in range(0x10000)]
    for w in [0xFFFFFFFF, 0, MAGIC, 0x00005A5A] + fills:
        assert log_lib.h_tag(w, ctypes.byref(got)) not in TAGS or w in (), hex(w)
        assert log_lib.h_fold(ctypes.byref(s), w, 1) == 0, hex(w)
    for tag in TAGS:
        assert (tag >> 4) != (~tag & 0xF), hex(tag)
    rnd = random.Random(1)
    for _ in range(20000):
        w = rnd.getrandbits(32)
        r = h.decode(w)
        assert log_lib.h_tag(w, ctypes.byref(got)) == (r[0] if r else 0)


def fold(log_lib, words, debug=False) -> h.LogState:
    s = h.LogState()
    for w in words:
        log_lib.h_fold(ctypes.byref(s), w, int(debug))
    return s


def torn(w: int) -> int:
    return w | 0x00100000          # one zero bit of p left set


@pytest.mark.parametrize("words, debug, want", [
    ([], False, (0, 0, 0)),
    ([h.rec(h.T_ATTEMPT, 1)], False, (0, 0, 1)),
    ([h.rec(h.T_ATTEMPT, 1), torn(h.rec(h.T_ATTEMPT, 2)), h.rec(h.T_ATTEMPT, 2)], False, (0, 0, 2)),
    ([h.rec(h.T_ATTEMPT, 1), h.rec(h.T_DONE, MIGRATED), h.rec(h.T_DONE, MIGRATED)], False,
     (MIGRATED, 0, 1)),
    # DONE twice, either word counts
    ([h.rec(h.T_ATTEMPT, 1), torn(h.rec(h.T_DONE, MIGRATED)), h.rec(h.T_DONE, MIGRATED)], False,
     (MIGRATED, 0, 1)),
    ([h.rec(h.T_ATTEMPT, 1), h.rec(h.T_DONE, MIGRATED), torn(h.rec(h.T_DONE, MIGRATED))], False,
     (MIGRATED, 0, 1)),
    # the first DONE of the epoch wins; an unknown kind is no DONE
    ([h.rec(h.T_DONE, FRESH), h.rec(h.T_DONE, MIGRATED)], False, (FRESH, 0, 0)),
    ([h.rec(h.T_DONE, 0), h.rec(h.T_DONE, 6), h.rec(h.T_DONE, 0xFFF)], False, (0, 0, 0)),
    # CLEAN implies DONE(MIGRATED): both DONE words lost
    ([h.rec(h.T_ATTEMPT, 1), torn(h.rec(h.T_DONE, 1)), torn(h.rec(h.T_DONE, 1)),
      h.rec(h.T_CLEAN, 0)], False, (MIGRATED, 1, 1)),
    ([h.rec(h.T_DONE, RECOVERED), h.rec(h.T_CLEAN, 0)], False, (RECOVERED, 1, 0)),
    # EPOCH: a new epoch, release and debug
    ([h.rec(h.T_ATTEMPT, 1), h.rec(h.T_DONE, 1), h.rec(h.T_DONE, 1), h.rec(h.T_CLEAN, 0),
      h.rec(h.T_EPOCH, 0)], False, (0, 0, 0)),
    ([h.rec(h.T_DONE, FRESH), h.rec(h.T_DONE, FRESH), h.rec(h.T_EPOCH, 0),
      h.rec(h.T_ATTEMPT, 1), h.rec(h.T_DONE, 1), h.rec(h.T_DONE, 1)], False, (MIGRATED, 0, 1)),
    # REARM: debug builds only
    ([h.rec(h.T_ATTEMPT, 1), h.rec(h.T_DONE, 1), h.rec(h.T_REARM, 7)], False, (MIGRATED, 0, 1)),
    ([h.rec(h.T_ATTEMPT, 1), h.rec(h.T_DONE, 1), h.rec(h.T_REARM, 7)], True, (0, 0, 0)),
    ([h.rec(h.T_RSTFLAG, 0x5A)], False, (0, 0, 0)),
])
def test_t2_the_fold(log_lib, words, debug, want):
    s = fold(log_lib, words, debug)
    assert (s.done, s.clean, s.attempts) == want


def test_t2_the_fold_says_which_words_are_records(log_lib):
    s = h.LogState()
    for w, is_rec in ((h.rec(h.T_RSTFLAG, 0), 1), (h.rec(h.T_ATTEMPT, 3), 1),
                      (h.rec(0x1B, 3), 0), (torn(h.rec(h.T_DONE, 1)), 0), (0x12345678, 0),
                      (MAGIC, 0)):
        assert log_lib.h_fold(ctypes.byref(s), w, 0) == is_rec, hex(w)


def test_t2_rearm_carries_the_counter_in_debug_builds_only(log_lib):
    fc = 0x1234ABCD
    parts = [h.rec(h.T_FC_LO, fc & 0xFFF), h.rec(h.T_FC_MID, (fc >> 12) & 0xFFF),
             h.rec(h.T_FC_HI, fc >> 24)]
    s = fold(log_lib, [h.rec(h.T_DONE, 1)] + parts + [h.rec(h.T_REARM, 9)], True)
    assert (s.done, s.fault, s.fc_ok, s.fc) == (0, 9, 1, fc)
    s = fold(log_lib, [h.rec(h.T_DONE, 1)] + parts[:2] + [h.rec(h.T_REARM, 9)], True)
    assert (s.fault, s.fc_ok) == (9, 0)                     # a part missing: no counter
    s = fold(log_lib, [h.rec(h.T_DONE, 1)] + parts + [h.rec(h.T_REARM, 9)], False)
    assert (s.done, s.fault, s.fc_ok) == (MIGRATED, 0, 0)
    s = fold(log_lib, parts + [h.rec(h.T_REARM, 9), h.rec(h.T_EPOCH, 0)], True)
    assert s.fault == 0                                     # an EPOCH ends the re-run's fault


@pytest.mark.parametrize("n, prev, last, want", [
    (1, 0, 5000, 5000), (2, 100, 99999, 99999), (3, 100, 1124, 1124), (3, 100, 1125, 1124),
    (5, 0x10000400, 0x10000300, 0x10000800), (1023, 7, 7, 7)])
def test_the_old_counter_load_rule(log_lib, n, prev, last, want):
    assert log_lib.h_fc_value(n, prev, last) == want


def test_the_maps_geometry_and_the_diag(log_lib):
    """drv_nv.h's maps (plan section 3): module bases, sector sizes, info areas; Basic 0xff60 is
    12 bytes, its length byte 11."""
    for m in range(8):
        old_base = 0x34000 + m * 0x2000 if m < 6 else 0x7A000 + (m - 6) * 0x2000
        assert log_lib.h_geo(1, m, 0) == old_base and log_lib.h_geo(0, m, 0) == 0x80000 + m * 0x2000
        assert log_lib.h_geo(1, m, 1) == (0x2000 if m == 7 else 0x1000)
        assert log_lib.h_geo(0, m, 1) == (0x4000 if m == 7 else 0x1000)
        assert log_lib.h_geo(1, m, 2) == (0x400 if m in (1, 5, 7) else 0x200)
        assert log_lib.h_geo(0, m, 2) == (0xC00 if m == 7 else 0x400 if m in (1, 5) else 0x200)
    assert log_lib.h_geo(0, 7, 0) + 2 * log_lib.h_geo(0, 7, 1) == NEW_NV_END
    assert log_lib.h_diag_size() == 12


# --- the rigs ---------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def build_dir(tmp_path_factory):
    need_sdk()
    return tmp_path_factory.mktemp("nvmig")


@pytest.fixture(scope="module")
def rig(build_dir):
    return Rig(h.build(build_dir, transition=True))


@pytest.fixture(scope="module")
def rig_debug(build_dir):
    return Rig(h.build(build_dir, transition=True, debug=True))


@pytest.fixture(scope="module")
def rig_later(build_dir):
    return Rig(h.build(build_dir, transition=False))


@pytest.fixture(scope="module")
def rig_take(build_dir):
    return Rig(h.build(build_dir, transition=True, take=True))


@pytest.fixture(scope="module")
def rig_later_take(build_dir):
    return Rig(h.build(build_dir, transition=False, take=True))


@pytest.fixture(scope="module")
def rig_take_debug(build_dir):
    return Rig(h.build(build_dir, transition=True, debug=True, take=True))


def diff(got: dict, want: dict) -> list:
    return [k for k in want if got.get(k) != want[k]]


def check_migrated(r: Rig, want: dict, efc, fallback=False, pending=False, clean=True):
    """The new firmware's readers find what the old one's found (the OTA module not), the
    counter is the old load + 1024 (or the fallback), the log has DONE(MIGRATED) and, in release
    builds, CLEAN with the old areas blank; the flag as carried; no op outside the allow list."""
    assert r.counters()["violations"] == 0
    s = r.log()
    assert s["done"] == MIGRATED, s
    if clean:
        assert s["clean"] and r.blank_at(OLD_NV1, OLD_NV1_END - OLD_NV1) and \
            r.blank_at(OLD_NV2, OLD_NV2_END - OLD_NV2)
    got = r.contents(False)
    assert got == want, diff(got, want)
    fc = r.fc(False)
    if fallback:
        assert fc == FC_FALLBACK
    else:
        assert fc == (None if efc is None else efc + FC_MARGIN), (fc, efc)
    assert (r.get(NEW_RST, 1) != b"\xff") == pending


def migrate_once(r: Rig, **unit) -> tuple[dict, int | None, bytes]:
    h.old_unit(r, **unit)
    content, efc, img = h.expected(r)
    assert r.boot() == 0
    return h.without_ota(content), efc, img


# --- T3: the content ---------------------------------------------------------------------------

def key_pair_found(pairs: list[bytes], address: bytes) -> bytes | None:
    """ss_devKeyPairFind's rule (libzb_router, zbr372.dis): slots by index, the first pair of the
    address."""
    return next((p for p in pairs if p[:8] == address), None)


def check_t3_content(r: Rig):
    for seed, tc, slot in ((11, "first", 0x40000), (12, "between", 0), (13, "last", 0x40000)):
        want, efc, img = migrate_once(r, seed=seed, tc=tc, slot=slot, pairs=80, neighbours=90)
        assert r.diag()["result"] == h.R_MIGRATED and r.diag()["bad"] == 0
        check_migrated(r, want, efc)
        pairs_old, pairs_new = want[(7, 8, 1)], r.contents(False)[(7, 8, 1)]
        assert len(pairs_new) > 63                      # past a 512 B index
        for address in {p[:8] for p in pairs_old}:
            assert key_pair_found(pairs_new, address) == key_pair_found(pairs_old, address)
        assert r.contents(False)[(5, 9, 0)] is None     # the OTA module not copied


def test_t3_the_new_readers_find_what_the_old_ones_did(rig):
    check_t3_content(rig)


def test_t3_every_app_item_and_both_tables_past_their_index(rig):
    want, efc, _ = migrate_once(rig, seed=21, pairs=110, neighbours=100, steps=600, cut=False)
    for _, i, _, _ in h.APP_ITEMS:
        assert want[(6, i, 0)] is not None, i
    assert len(want[(1, 2, 1)]) > 63 and len(want[(7, 8, 1)]) > 63
    check_migrated(rig, want, efc)


def test_t3_the_remote_hold_items_none_and_an_item_it_does_not_know_as_it_is(rig):
    """The remote hold like the wall switch (NV items 74..77, DIMMER_REMOTE_HOLD: the normal
    builds on the 1 MB map only): no 512 KB-map build writes them, so a migrated unit has none
    and its normal build starts with the setting off (test_dimmer_remote_hold.py). The copy goes
    entry by entry through whole modules and knows no item id: an app item it does not know
    (74 here, as if a unit had one) reaches the new map as it is, everything else as before."""
    hold = [(6, 74 + k, 0, 1) for k in range(4)]
    want, efc, _ = migrate_once(rig, seed=31)
    check_migrated(rig, want, efc)
    assert rig.contents(False, hold) == {(6, 74 + k, 0): None for k in range(4)}
    h.old_unit(rig, seed=32)
    rig.old_write(1, 6, 74, b"\x01")
    rig.lib.h_zero()
    content, efc, _ = h.expected(rig)
    assert rig.boot() == 0
    check_migrated(rig, h.without_ota(content), efc)
    assert rig.contents(False, hold) == {(6, 74, 0): b"\x01",
                                         **{(6, 75 + k, 0): None for k in range(3)}}


# --- T4 / T5: torn and corrupt old states -------------------------------------------------------

def writes_with_ops(r: Rig, img: bytes, rnd: random.Random, item, need_sector_change: bool):
    """From img on, the first write of item that changes the module's sector (or does not):
    its data, its op count, the image before it and after it."""
    m, i, multi, n = item
    for _ in range(400):
        data = h.payload(rnd, n)
        r.restore(img)
        r.lib.h_cut(1 << 40, 0)
        r.old_write(0 if multi else 1, m, i, data)
        ops = r.lib.h_ops_now()
        r.lib.h_cut(0, 0)
        if (ops > 10) == need_sector_change:
            return data, ops, img, r.image()
        img = r.image()          # on: the next write
    raise AssertionError("no such write")


@pytest.mark.parametrize("item", [(6, 60, 0, 128), (7, 8, 1, 36), (1, 2, 1, 12)],
                         ids=["app_single", "key_pair_multi", "neighbour_multi"])
def test_t4_a_cut_in_an_old_sector_change(rig, item):
    """The old firmware cut at every op of a sector change (two in a row: 0->1 and 1->0), clean
    and torn: the migration takes what its readers would."""
    rnd = random.Random(31)
    h.old_unit(rig, seed=31, cut=False, steps=300)
    img = rig.image()
    for _ in range(2):
        data, ops, img, after = writes_with_ops(rig, img, rnd, item, need_sector_change=True)
        m, i, multi, _ = item
        for c in range(1, ops + 1):
            for tear in (0, 1):
                rig.restore(img)
                rig.lib.h_cut(c, tear)
                rig.old_write(0 if multi else 1, m, i, data)
                rig.lib.h_cut(0, 0)
                want, efc, _ = h.expected(rig)
                assert rig.boot() == 0, (c, tear)
                check_migrated(rig, h.without_ota(want), efc)
        img = after


def test_t4_a_torn_counter_word(rig):
    h.old_unit(rig, seed=32, cut=False, steps=200)
    img = rig.image()
    for tear in (0, 1):
        rig.restore(img)
        rig.lib.h_cut(1, tear)
        rig.old_fc(0x10200000)
        rig.lib.h_cut(0, 0)
        want, efc, _ = h.expected(rig)
        assert rig.boot() == 0
        check_migrated(rig, h.without_ota(want), efc)


def old_entries(r: Rig, m: int) -> tuple[int, list[tuple[int, int, int, int, int]]]:
    """The old live sector of module m and its index: (slot, offset, size, id, state) each."""
    base = h.nvmap_old_base(m)
    sect_bytes = 0x2000 if m == 7 else 0x1000
    for s in (0, 1):
        used, idn, op = struct.unpack("<HBB", r.get(base + s * sect_bytes, 4))
        if used in (0x5A5A, 0x7A7A, 0xFAFA) and idn == m:
            sect = base + s * sect_bytes
            break
    else:
        raise AssertionError("no live sector")
    n = ((0x400 if m in (1, 5, 7) else 0x200) - 4) // 8
    out = []
    for k in range(n):
        off, size, iid, state = struct.unpack("<IHBB", r.get(sect + 4 + 8 * k, 8))
        out.append((k, off, size, iid, state))
    return sect, out


def newest(entries, item_id):
    return [e for e in entries if e[3] == item_id and e[4] in (0x5A, 0x7A)][-1]


def mark_invalid(r: Rig, sect: int, slot: int):
    r.put(sect + 4 + 8 * slot + 7, b"\x50")


def flip(r: Rig, at: int):
    r.put(at, bytes([r.get(at, 1)[0] ^ 0x01]))


def two_copies(r: Rig, seed: int, item) -> bytes:
    """item written twice, cut before the first copy's invalidation: two valid copies."""
    m, i, _, n = item
    h.old_unit(r, seed=seed, cut=False, steps=100)
    rnd = random.Random(seed)
    data, ops, img, _ = writes_with_ops(r, r.image(), rnd, item, need_sector_change=False)
    r.restore(img)
    r.lib.h_cut(ops, 0)                       # the last op: the old copy's state
    r.old_write(1, m, i, data)
    r.lib.h_cut(0, 0)
    sect, entries = old_entries(r, m)
    assert len([e for e in entries if e[3] == i and e[4] == 0x7A]) >= 2
    return data


@pytest.mark.parametrize("case", ["newest_bad_older_ok", "only_copy_bad", "index_crc",
                                  "offset_out", "header_id", "header_size", "sect_no_2",
                                  "sect_no_3"])
def test_t5_corruption(rig, case):
    """Each as the old reader after it dropped the bad entry, as its next sector change would
    (an index CRC, a bound); a sector header pointing past the module: the module absent (the SDK
    would read past it: a deviation, documented)."""
    item = (6, 35, 0, 40)
    if case == "newest_bad_older_ok":
        two_copies(rig, 41, item)
    else:
        h.old_unit(rig, seed=42, cut=False, steps=200)
    sect, entries = old_entries(rig, 6)
    e = newest(entries, 35)
    _, off, size, iid, _ = e
    drop = None
    if case in ("newest_bad_older_ok", "only_copy_bad"):
        if case == "only_copy_bad":
            for other in entries:
                if other[3] == 35 and other is not e and other[4] in (0x5A, 0x7A):
                    mark_invalid(rig, sect, other[0])
        flip(rig, off + 8 + 3)
    elif case == "index_crc":
        flip(rig, off + 2)                    # the header's high half: the index entry's CRC
        drop = e
    elif case == "offset_out":
        rig.put(sect + 4 + 8 * e[0], struct.pack("<I", sect + 0x1000 - 4))
        drop = e
    elif case == "header_id":
        rig.put(off + 6, bytes([iid ^ 0x40]))
    elif case == "header_size":
        rig.put(off + 4, struct.pack("<H", (size - 8) - 1))
    else:
        sect_no = 2 if case == "sect_no_2" else 3
        crc6 = h.sect_crc6(6, sect_no)
        rig.put(sect, struct.pack("<HBB", 0x7A7A, 6, crc6 << 2 | sect_no))
    img = rig.image()
    if drop is not None:                      # the old firmware's next sector change drops it
        mark_invalid(rig, sect, drop[0])
    want, efc, _ = h.expected(rig)
    rig.restore(img)
    if case.startswith("sect_no"):
        want = {k: (([] if k[2] else None) if k[0] == 6 else v) for k, v in want.items()}
    assert rig.boot() == 0
    check_migrated(rig, h.without_ota(want), efc)
    if case not in ("newest_bad_older_ok",) and not case.startswith("sect_no"):
        assert rig.contents(False)[(6, 35, 0)] == want[(6, 35, 0)]
    if case == "newest_bad_older_ok":
        assert rig.diag()["bad"] == 1 and want[(6, 35, 0)] is not None


def corrupt_a_multi(r: Rig, seed: int, item, case: str):
    """old_unit, then one valid multi entry of item (module, id) made bad by case. Returns the
    flash image and what the old readers find after the old firmware's next sector change, which
    drops an entry that fails its index CRC or bound (the payload and header cases: its reader
    already skips it)."""
    m, iid = item
    h.old_unit(r, seed=seed, cut=False, steps=200)
    sect, entries = old_entries(r, m)
    k, off, size, _, _ = [e for e in entries if e[3] == iid and e[4] == 0x5A][3]
    drop = case in ("index_crc", "offset_out")
    if case == "payload":
        flip(r, off + 8 + 5)                  # the copy's own check: NV_DATA_CHECK_ERROR
    elif case == "index_crc":
        flip(r, off + 2)                      # the header's high half: the index entry's CRC
    elif case == "offset_out":
        r.put(sect + 4 + 8 * k, struct.pack("<I", sect + (0x2000 if m == 7 else 0x1000) - 4))
    elif case == "header_id":
        r.put(off + 6, bytes([iid ^ 0x40]))
    else:
        r.put(off + 4, struct.pack("<H", (size - 8) - 1))
    img = r.image()
    if drop:
        mark_invalid(r, sect, k)
    want, efc, _ = h.expected(r)
    r.restore(img)
    return h.without_ota(want), efc


@pytest.mark.parametrize("case", ["payload", "index_crc", "offset_out", "header_id", "header_size"])
@pytest.mark.parametrize("item", [(7, 8), (1, 2)], ids=["key_pair", "neighbour"])
def test_t5_corruption_of_a_multi_entry(rig, item, case):
    """A multi entry (a key pair, a neighbour) that fails a check is left out (bad 1), the rest
    copied as the old reader finds it; never the whole migration failed for it."""
    want, efc = corrupt_a_multi(rig, 46, item, case)
    assert rig.boot() == 0
    d = rig.diag()
    assert d["result"] == h.R_MIGRATED and d["bad"] == 1 and rig.log()["attempts"] == 1, d
    check_migrated(rig, want, efc)


def check_multi_payload(r: Rig):
    want, efc = corrupt_a_multi(r, 47, (7, 8), "payload")
    assert r.boot() == 0 and r.diag()["bad"] == 1
    check_migrated(r, want, efc)


def check_multi_entry(r: Rig):
    want, efc = corrupt_a_multi(r, 47, (1, 2), "index_crc")
    assert r.boot() == 0 and r.diag()["bad"] == 1
    check_migrated(r, want, efc)


# --- V1..V3: the verify -------------------------------------------------------------------------

# A byte of the copy and the bits that go back to one: a module's sector header (V1), the state
# of a copied entry (V2: the address map's first one), the counter's second word (V3: its top bit,
# 0 in every counter taken)
VERIFY_FAULTS = {"v1_header": (0x84000, 0x80), "v2_entry_state": (0x82000 + 4 + 7, 0x80),
                 "v3_counter": (0x88008 + 3, 0x80)}
LAST_COPY_WRITE = 0x88008                    # the counter's second word: the copy's last write


def check_verify(r: Rig, what: str = "v2_entry_state"):
    """A weak cell: a byte of the copy read back right by its write's check, then lost before
    the verify reads it (its first read after the copy's last write): the attempt resets, the
    next one makes it."""
    h.old_unit(r, seed=48, cut=False, steps=200)
    content, efc, img = h.expected(r)
    addr, bits = VERIFY_FAULTS[what]
    r.lib.h_watch(LAST_COPY_WRITE)
    r.lib.h_cut(1 << 40, 0)                  # ops counted
    assert r.boot() == 0
    after = r.lib.h_watch_op()
    r.lib.h_cut(0, 0)
    assert after > 0
    r.restore(img)
    r.lib.h_decay(addr, bits, after)
    try:
        r.lib.h_cut(1 << 40, 0)
        assert r.boot() == 2                 # the verify failed: SYSTEM_RESET
        r.lib.h_cut(0, 0)
        assert r.boot() == 0
    finally:
        r.lib.h_cut(0, 0)
        r.lib.h_faults_off()
    assert r.log()["attempts"] == 2
    check_migrated(r, h.without_ota(content), efc)


@pytest.mark.parametrize("what", sorted(VERIFY_FAULTS))
def test_the_verify_catches_a_byte_lost_after_its_write_check(rig, what):
    check_verify(rig, what)


# --- T6: a power cut at every flash op ----------------------------------------------------------

CUT_UNITS = [
    dict(seed=1, slot=0x40000, tc="first"),
    dict(seed=2, slot=0, tc="between", fc_gone=True),
    dict(seed=3, slot=0x40000, tc="last", tuya_flag=True),
    dict(seed=4, slot=0, pending=True),
]


@pytest.mark.parametrize("unit", CUT_UNITS, ids=lambda u: f"seed{u['seed']}")
def test_t6_a_cut_at_every_op_clean_torn_and_twice(rig, unit):
    h.old_unit(rig, **unit)
    content, efc, img = h.expected(rig)
    want = h.without_ota(content)
    ops = rig.ops_of_a_run()
    assert ops > 500
    rnd = random.Random(unit["seed"])
    for mode in ("clean", "torn", "twice"):
        for c in range(1, ops + 3):
            rig.restore(img)
            rig.lib.h_cut(c, mode != "clean")
            # twice: the second cut anywhere in the start-up after the first one (as long as
            # a whole run: its copies, the counter, DONE and the clean-up too)
            boots = rig.boot_until_done(12, 1 + rnd.randrange(ops + 2) if mode == "twice" else 0)
            assert boots > 0, (mode, c)
            check_migrated(rig, want, efc, fallback=unit.get("fc_gone", False),
                           pending=unit.get("pending", False))


# --- T7: the frame counter ----------------------------------------------------------------------

def counter_unit(r: Rig, words: list[int] | None, network: bool = True, saves: int = 0):
    """A small old map: the settings, the network information if network, the counter's module
    as these words (None: no module) or after `saves` saves."""
    r.blank()
    r.running(0x40000)
    rnd = random.Random(5)
    r.old_write(1, 6, 2, h.payload(rnd, 76))
    if network:
        r.old_write(1, 0, 1, h.payload(rnd, 192))
    for k in range(saves):
        r.old_fc(0x10000000 + 1024 * k)
    if words is not None and not saves:
        r.old_fc(words[0])
        for k, w in enumerate(words[1:]):          # appended raw, as the SDK appends them
            r.put(0x3C004 + 4 * (k + 1), struct.pack("<I", w))
    r.lib.h_zero()


@pytest.mark.parametrize("words, network, want", [
    (None, True, FC_FALLBACK),                            # no counter, the network copied
    (None, False, None),                                  # no counter, no network: none
    ([0x10000005], True, 0x10000005 + 1024),
    ([0x10000005, 0x10009005], True, 0x10009005 + 1024),  # two words: no back-off
    ([0x10000005, 0x10000405, 0x10000806], True, 0x10000405 + 2048),    # backed off
    ([0x10000005, 0x10000405, 0x10000300], True, 0x10000405 + 2048),    # below the one before
    ([0x10000005, 0x10000405, 0x10000805], True, 0x10000805 + 1024),
    # the image's periodic save (zigbee_network.c __wrap_zdo_ssInfoUpdate): each save twice, 1008
    # apart; two equal last words are taken as they are
    ([0x10000005, 0x100003F5, 0x100003F5], True, 0x100003F5 + 1024),
    ([0x10000005, 0x10000005, 0x100003F5, 0x100003F5, 0x100007E5, 0x100007E5], True,
     0x100007E5 + 1024),
    ([0xF0000000], True, FC_FALLBACK),                    # not a counter in use
    ([0xFFFFFC00], True, FC_FALLBACK),                    # + 1024 would wrap
    ([0xEFFFFFFF], False, 0xEFFFFFFF + 1024),
    ([0xF0000000], False, None),
])
def test_t7_the_migrated_counter(rig, words, network, want):
    counter_unit(rig, words, network)
    old = rig.fc(True) if words else None
    rig.restore(rig.image())
    assert rig.boot() == 0
    assert rig.fc(False) == want
    if want is not None and want != FC_FALLBACK:
        assert want == old + FC_MARGIN
        assert rig.diag()["flags"] & h.F_COUNTER
    if want == FC_FALLBACK:
        assert rig.diag()["flags"] & h.F_FALLBACK


def check_counter_cases(r: Rig):
    for words, network, want in ((None, True, FC_FALLBACK), ([0x10000005], True, 0x10000405)):
        counter_unit(r, words, network)
        assert r.boot() == 0
        assert r.fc(False) == want, (words, r.fc(False))


@pytest.mark.parametrize("saves", [1022, 1023, 1024, 1100])
def test_t7_a_full_sector_and_the_word_carried_over(rig, saves):
    counter_unit(rig, None, saves=saves)
    old = rig.fc(True)
    rig.restore(rig.image())
    assert rig.boot() == 0
    assert rig.fc(False) == old + FC_MARGIN


@pytest.mark.parametrize("order", ["f0", "sb"])
def test_t7_the_stack_and_the_floor_after_the_migration(rig, order):
    """F0's boot (the floor after the load: written below 0x10000000 only) and the old SB order
    (0x10000000 once before the load): on the migrated counter neither steps back."""
    counter_unit(rig, [0x10012345, 0x10012745])
    old = rig.fc(True)
    rig.restore(rig.image())
    assert rig.boot() == 0
    m = rig.fc(False)
    assert m == old + FC_MARGIN
    if order == "sb":
        rig.lib.h_fc_save(0x10000000)
    loaded = rig.fc(False)
    assert loaded >= m
    c = loaded + 1024                        # on a network: + 1024, saved
    rig.lib.h_fc_save(c)
    if c < 0x10000000:                       # the floor (F0): only below it
        rig.lib.h_fc_save(0x10000001)
        rig.lib.h_fc_save(0x10000001)
    assert rig.fc(False) >= old + 1024


# --- T8 / T9: the factory-reset flag ------------------------------------------------------------

def test_t8_a_pending_old_reset_cut_at_each_op(rig):
    """The old firmware's reset (the fork's: modules 4 and 6 kept) cut at each of its ops; the
    migration carries the flag and the new zb_init() finishes it: the state the old firmware
    would have come to finishing it itself."""
    h.old_unit(rig, seed=51, cut=False, steps=400)
    img = rig.image()
    rig.lib.h_cut(1 << 40, 0)
    assert rig.lib.h_old_reset() == 0
    ops = rig.lib.h_ops_now()
    rig.lib.h_cut(0, 0)
    assert ops >= 16                         # the flag, 14 erases, the clear
    for c in range(1, ops + 1):
        for tear in (0, 1):
            rig.restore(img)
            rig.lib.h_cut(c, tear)
            assert rig.lib.h_old_reset() < 0
            rig.lib.h_cut(0, 0)
            cut = rig.image()
            pending = rig.lib.h_rst_flag(1)
            if pending:
                rig.lib.h_old_reset()        # the old firmware's next start-up finishes it
            want, efc, _ = h.expected(rig)
            rig.restore(cut)
            assert rig.boot() == 0
            assert (rig.get(NEW_RST, 1) != b"\xff") == bool(pending)
            rig.lib.h_zb_init()
            assert not rig.lib.h_rst_flag(0)
            assert rig.lib.h_left(False) == (1 if pending else 0)
            got = rig.contents(False)
            assert got == h.without_ota(want), (c, tear, diff(got, h.without_ota(want)))
            if pending:
                assert rig.diag()["flags"] & h.F_RESET
                assert [p for tag, p in h.log_records(rig.flash) if tag == h.T_RSTFLAG] == \
                    [rig.get(OLD_RST, 1)[0]]


def test_t9_a_factory_firmwares_byte_at_the_new_flag_is_cleared(rig):
    want, efc, _ = migrate_once(rig, seed=52, cut=False, steps=300, tuya_flag=True)
    check_migrated(rig, want, efc)
    rig.lib.h_zb_init()
    assert rig.contents(False) == want and rig.lib.h_left(False) == 0


# --- T10..T12: FRESH and the W4c take -----------------------------------------------------------

def stock_unit(r: Rig, seed: int, plant: bool = True):
    """A stock unit converted straight to the transition build: Tuya's code and data in the old
    areas, its staging of the conversion image in the new area (planted headers, the log's magic
    and records in it), a byte at both factory-reset flags."""
    rnd = random.Random(seed)
    r.blank()
    r.put(0, h.payload(rnd, 0x80000))
    r.put(NEW_NV, h.payload(rnd, 0xAB000 - NEW_NV))
    if plant:
        r.put(0x82000, struct.pack("<I", 0x00005A5A))
        r.put(0x80000, struct.pack("<HBB", 0x7A7A, 0, h.sect_crc6(0, 0) << 2))
        r.put(0x8C000, struct.pack("<HBB", 0x5A5A, 6, 0))
        r.put(0x8D000, struct.pack("<II", MAGIC, h.rec(h.T_DONE, MIGRATED)))
        r.put(0x84000, struct.pack("<HBB", 0x7A7A, 0, 0) * 4)
    r.put(OLD_RST, bytes([rnd.randrange(255)]))
    r.put(NEW_RST, b"\x00")
    r.running(0x40000, size=0x33000, fill=0x22)
    r.lib.h_zero()


def check_fresh(r: Rig, img: bytes):
    s = r.log()
    assert s["done"] == FRESH and r.counters()["violations"] == 0
    assert r.blank_at(NEW_NV, NEW_NV_END - NEW_NV) and r.get(NEW_RST, 1) == b"\xff"
    assert r.get(0, 0x80000) == img[:0x80000]              # the old areas left as they were
    assert r.get(0xAB000, 0x1000) == img[0xAB000:0xAC000] and r.get(0x96000, 0x100) == img[0x96000:0x96100]


@pytest.mark.parametrize("seed", [61, 62, 63])
def test_t10_fresh_on_a_stock_unit_at_every_cut(rig, seed):
    stock_unit(rig, seed)
    img = rig.image()
    assert rig.boot() == 0 and rig.diag()["result"] == h.R_FRESH
    check_fresh(rig, img)
    rig.restore(img)
    ops = rig.ops_of_a_run()
    for c in range(1, ops + 2):
        for tear in (0, 1):
            rig.restore(img)
            rig.lib.h_cut(c, tear)
            assert rig.boot_until_done(6) > 0
            check_fresh(rig, img)


def factory_nv(r: Rig, nwk_addr: int = 0x3C4D):
    """The factory firmware's NV at 0xD8000 with a network (tests/stock_nv_take_host.py's)."""
    import stock_nv_take_host as t
    info = bytearray(r.lib.h_take_sizes(0))
    info[0], info[2] = 1, 15
    info[3:7] = struct.pack("<HH", t.PAN_ID, nwk_addr)
    info[7:15] = bytes(range(1, 9))
    t.put_item(r.flash, 0, 1, bytes(info))
    rec = bytearray(r.lib.h_take_sizes(1))
    rec[:t.SS_BYTES] = t.factory_ss()
    t.put_item(r.flash, 2, 4, bytes(rec))
    t.put_item(r.flash, 7, 8, t.factory_pair())
    return bytes(info)


def test_t11_fresh_then_the_take_on_the_new_map(rig_take):
    import stock_nv_take_host as t
    r = rig_take
    stock_unit(r, 64)
    info = factory_nv(r)
    factory = r.get(0xD8000, 0x18000)
    assert r.boot() == 0 and r.log()["done"] == FRESH
    assert r.lib.h_take().contents.result == t.TAKEN
    assert r.read(False, 0, 1, len(info)) == info           # in the 1 MB map's NV
    assert r.get(t.MARKER_ADDR, 4) == struct.pack("<I", t.MARKER_MAGIC)
    assert r.get(0xD8000, 0x18000) == factory               # the factory NV never written
    r.lib.h_zb_init()
    assert r.read(False, 0, 1, len(info)) == info           # no reset at zb_init
    r.lib.h_zero()
    assert r.boot() == 0 and r.diag()["result"] == h.R_TRUSTED
    assert r.lib.h_take().contents.result == t.OWN_NETWORK
    assert r.counters()["writes"] == 0 and r.counters()["erases"] == 0


def take_unit(r: Rig, seed: int, nwk_addr: int, marker: bool):
    """A converted unit on the 512 KB-map firmware that took the factory network (its NV has its
    own ZB_INFO in the stand-in's size), the factory NV still there."""
    import stock_nv_take_host as t
    h.old_unit(r, seed=seed, cut=False, steps=200, remnants=True)
    info = bytearray(r.lib.h_take_sizes(0))
    info[0], info[2] = 1, 15
    info[3:7] = struct.pack("<HH", t.PAN_ID, nwk_addr)
    info[7:15] = bytes(range(1, 9))
    r.old_write(1, 0, 1, bytes(info))
    factory_nv(r)
    if marker:
        r.put(t.MARKER_ADDR, struct.pack("<I", t.MARKER_MAGIC))
    r.lib.h_zero()
    return bytes(info)


@pytest.mark.parametrize("marker", [False, True])
def test_t12_migrated_then_the_take_sees_its_own_network(rig_take, marker):
    import stock_nv_take_host as t
    r = rig_take
    info = take_unit(r, 65, t.NWK_ADDR, marker)
    head = r.get(t.MARKER_ADDR, 32)
    assert r.boot() == 0 and r.log()["done"] == MIGRATED
    assert r.read(False, 0, 1, len(info)) == info
    d = r.lib.h_take().contents
    assert d.result == t.OWN_NETWORK
    if marker:
        assert r.get(t.MARKER_ADDR, 32) == head
    else:                                    # 3b: converted before the marker came, joined since
        assert r.get(t.MARKER_ADDR, 4) == struct.pack("<I", t.MARKER_MAGIC)


def test_t12_debug_a_migrated_network_of_its_own_is_stale_for_the_take(rig_take_debug):
    import stock_nv_take_host as t
    r = rig_take_debug
    take_unit(r, 66, t.NWK_ADDR ^ 0x0101, marker=True)
    assert r.boot() == 0 and r.log()["done"] == MIGRATED
    assert r.lib.h_take().contents.result == t.OWN_NETWORK
    recs = [rec for rec in t.log_records(r.lib) if rec[1] == t.LOG_JOIN]
    assert recs and recs[0][2] == 2


@pytest.mark.parametrize("flash_map", ["512K", "1M"])
def test_t12_the_take_hosts_flag_follows_the_map(tmp_path, flash_map):
    """tests/stock_nv_take_host.py builds the take with the factory-reset flag of a map: the
    TS110E's 0x79000, the ZDMS16-2's 0xFC000 (the debug wipe's flag write lands there)."""
    import stock_nv_take_host as t
    lib = t.build_take(tmp_path, debug=True, flash_map=flash_map)
    flash = lib.h_flash().contents
    lib.h_own(1)
    lib.h_boot()                                           # the take hooks the wipe in
    lib.h_wipe(1)                                          # 0xA6: the flag left set
    at = t.RST_FLAG[flash_map]
    assert flash[at] == 0x00
    assert flash[0x79000 if flash_map == "1M" else 0xFC000] == 0xFF
    assert t.RST_FLAG == {"512K": OLD_RST, "1M": NEW_RST}


# --- T13: the security record -------------------------------------------------------------------

@pytest.mark.parametrize("b62", [0x15, 0x35, 0x5D], ids=["field_fault", "raw_factory", "good"])
def test_t13_the_security_record_is_copied_raw(rig, b62):
    """Copied as it is; F1 (nwk_sec_check after bdb_init) then repairs a fault as at any start-up:
    0xff5d 2 for the two faults, 1 for a good record (tests/test_nwk_sec.py's rule)."""
    import test_nwk_sec as ns
    h.old_unit(rig, seed=71, cut=False, steps=100)
    ssib = bytearray(h.payload(random.Random(71), 81))
    ssib[62] = b62
    rig.old_write(1, 2, 4, bytes(ssib))
    want, efc, _ = h.expected(rig)
    assert rig.boot() == 0
    check_migrated(rig, h.without_ota(want), efc)
    got = rig.read(False, 2, 4, 81)
    assert got == bytes(ssib)
    state = ns.REPAIRED_AT_START if ns.repaired_byte(got[62]) is not None else ns.SECURED
    assert state == (ns.SECURED if b62 == 0x5D else ns.REPAIRED_AT_START)


# --- T14: the slots and the running image -------------------------------------------------------

@pytest.mark.parametrize("slot, size, skipped", [
    (0, 0x36000, [0x34000, 0x35000]),               # an image past 0x34000 in slot 0
    (0, 0x35800, [0x34000, 0x35000]),               # its last sector only in part
    (0x40000, 0x3C000, [0x7A000, 0x7B000]),         # past 0x7A000 in slot 0x40000
    (0x40000, 0x30000, []),
    (0, 0x33FF0, []),
])
def test_t14_the_running_image_is_never_erased(rig, slot, size, skipped):
    check_t14(rig, slot, size, skipped)


def check_t14(r: Rig, slot: int, size: int, skipped: list[int]):
    h.old_unit(r, seed=81, cut=False, steps=300, slot=slot)
    r.running(slot, size=size, fill=0x33)
    img = r.image()
    want, efc, _ = h.expected(r)
    r.restore(img)
    assert r.boot() == 0
    assert r.counters()["violations"] == 0
    assert r.get(slot, size) == img[slot:slot + size]
    s = r.log()
    assert s["done"] == MIGRATED and s["clean"]
    for a in range(OLD_NV1, OLD_NV1_END, 0x1000):
        assert a in skipped or r.blank_at(a, 0x1000)
    for a in range(OLD_NV2, OLD_NV2_END, 0x1000):
        assert a in skipped or r.blank_at(a, 0x1000)
    assert r.contents(False) == h.without_ota(want)


def check_partial_image_sector(r: Rig):
    check_t14(r, 0, 0x35800, [0x34000, 0x35000])


def check_image_guard(r: Rig):
    h.old_unit(r, seed=82, cut=False, steps=100, slot=0)
    r.running(0, size=0x36000, fill=0x33)
    img = r.image()
    assert r.boot() == 0
    assert r.counters()["violations"] == 0 and r.get(0, 0x36000) == img[:0x36000]


def test_t14_where_the_image_runs_not_known_nothing_old_is_erased(rig):
    h.old_unit(rig, seed=83, cut=False, steps=200)
    rig.lib.h_boot_at(0xFFFFFFFF)
    img = rig.image()
    want, efc, _ = h.expected(rig)
    rig.restore(img)
    for _ in range(3):
        assert rig.boot() == 0
        s = rig.log()
        assert s["done"] == MIGRATED and not s["clean"] and rig.counters()["violations"] == 0
        assert rig.get(OLD_NV1, 0xC000) == img[OLD_NV1:OLD_NV1_END]
        assert rig.contents(False) == h.without_ota(want)


# --- T15: the give-up ---------------------------------------------------------------------------

def test_t15_gave_app_at_attempt_8_with_the_settings_and_the_counter(rig):
    want_all, efc, img = migrate_once(rig, seed=91, cut=False, steps=300)
    rig.restore(img)
    rig.lib.h_bad(0x80000)                   # module 0's first sector takes no write
    try:
        for k in range(1, 9):
            assert rig.boot() == 2, k        # SYSTEM_RESET: the next start-up tries again
            assert rig.log()["attempts"] == k
        assert rig.boot() == 0
    finally:
        rig.lib.h_bad(0xFFFFFFFF)
    s, d = rig.log(), rig.diag()
    assert s["done"] == GAVE_APP and s["attempts"] == 9 and d["result"] == h.R_GAVE_UP
    assert rig.get(OLD_NV1, 0xC000) == img[OLD_NV1:OLD_NV1_END]     # kept for a read-out
    assert rig.get(NEW_RST, 1) != b"\xff"                           # the network goes at zb_init
    assert rig.fc(False) == efc + FC_MARGIN
    rig.lib.h_zb_init()
    got = rig.contents(False)
    for k, v in want_all.items():
        assert got[k] == (v if k[0] in (4, 6) else [] if k[2] else None), k
    rig.lib.h_zero()
    assert rig.boot() == 0 and rig.diag()["result"] == h.R_TRUSTED
    assert rig.counters()["writes"] == 0 and rig.counters()["erases"] == 0


COUNTER_MODULE = (0x88000, 0x8A000)


def empty_but_the_counter(r: Rig, efc: int | None) -> bool:
    """The new NV empty but for the counter's module (efc: the old load, its + 1024 there; None:
    that module blank too)."""
    a, b = COUNTER_MODULE
    return (r.blank_at(NEW_NV, a - NEW_NV) and r.blank_at(b, NEW_NV_END - b) and
            (r.fc(False) == efc + FC_MARGIN if efc is not None else r.blank_at(a, b - a)))


def check_gave_empty_counter(r: Rig):
    """GAVE_EMPTY after the settings could not be copied either: an empty NV, the old counter
    carried (+ 1024; the floor alone would go back below what the neighbours saw)."""
    h.old_unit(r, seed=92, cut=False, steps=300)
    _, efc, img = h.expected(r)
    r.lib.h_bad(0x8C000)                     # module 6's first sector
    try:
        boots = [r.boot() for _ in range(9)]
    finally:
        r.lib.h_bad(0xFFFFFFFF)
    assert boots == [2] * 8 + [0]
    s, d = r.log(), r.diag()
    assert s["done"] == GAVE_EMPTY and s["attempts"] == 9
    assert d["flags"] & h.F_COUNTER and not d["flags"] & h.F_FALLBACK and d["modules"] == 0
    assert empty_but_the_counter(r, efc) and r.get(NEW_RST, 1) == b"\xff"
    assert r.get(OLD_NV2, 0x6000) == img[OLD_NV2:OLD_NV2_END]


def test_t15_gave_empty_when_the_settings_cannot_be_copied_either(rig):
    check_gave_empty_counter(rig)


def gave_empty_at_10(r: Rig, seed: int) -> tuple[int, bytes]:
    """A hang in the give-up's copy (the watchdog: a cut) twice: the unit before its 10th
    start-up. Returns the old counter's load and that image."""
    h.old_unit(r, seed=seed, cut=False, steps=300)
    _, efc, _ = h.expected(r)
    r.lib.h_bad(0x80000)
    for _ in range(8):
        assert r.boot() == 2
    for _ in range(2):
        r.lib.h_cut(6, 0)                    # into the give-up's copy
        assert r.boot() == 1
    assert r.log()["attempts"] == 10
    return efc, r.image()


def test_t15_gave_empty_at_attempt_10(rig):
    """The 10th start-up empties the NV, the counter carried (its attempt counted: the 11th)."""
    try:
        efc, _ = gave_empty_at_10(rig, 93)
        assert rig.boot() == 0
    finally:
        rig.lib.h_bad(0xFFFFFFFF)
    assert rig.log()["done"] == GAVE_EMPTY and rig.log()["attempts"] == 11
    assert empty_but_the_counter(rig, efc) and rig.diag()["flags"] & h.F_COUNTER


def test_t15_a_hang_in_the_counters_carry_ends_at_attempt_11_without_it(rig):
    try:
        efc, img = gave_empty_at_10(rig, 94)
        ops = rig.ops_of_a_run()
        rig.restore(img)
        rig.lib.h_cut(ops - 2, 0)            # the counter's last word (then the two DONE words)
        assert rig.boot() == 1
        assert rig.log()["attempts"] == 11 and not rig.log()["done"]
        rig.lib.h_zero()
        assert rig.boot() == 0
    finally:
        rig.lib.h_bad(0xFFFFFFFF)
    s = rig.log()
    assert s["done"] == GAVE_EMPTY and s["attempts"] == 11
    assert empty_but_the_counter(rig, None) and not rig.diag()["flags"] & h.F_COUNTER


# --- T16: a 512 KB chip -------------------------------------------------------------------------

def check_512k_chip(r: Rig):
    h.old_unit(r, seed=94, cut=False, steps=50)
    img = r.image()
    r.lib.h_mid(0x136085)
    try:
        assert r.boot() == 3                  # halted
    finally:
        r.lib.h_mid(0x146085)
    c = r.counters()
    assert (c["writes"], c["erases"], c["wd_starts"]) == (0, 0, 0) and r.image() == img


def test_t16_a_512k_chip_halts_before_any_flash_op(rig, rig_later):
    check_512k_chip(rig)
    check_512k_chip(rig_later)


# --- T17: the log -------------------------------------------------------------------------------

def test_t17_foreign_data_in_the_logs_place_is_erased_at_its_first_use(rig):
    want, efc, img = migrate_once(rig, seed=101, cut=False, steps=200)
    rig.restore(img)
    rig.put(0xFD000, h.payload(random.Random(3), 0x1000))
    assert rig.boot() == 0
    assert rig.diag()["flags"] & h.F_LOG_ERASED
    assert struct.unpack("<I", rig.get(LOG_ADDR, 4))[0] == MAGIC
    check_migrated(rig, want, efc)


def test_t17_a_torn_magic_is_rewritten(rig):
    h.old_unit(rig, seed=102, cut=False, steps=100)
    img = rig.image()
    rig.lib.h_cut(1, 1)                       # the first op: the magic
    assert rig.boot() == 1
    assert rig.boot() == 0
    assert struct.unpack("<I", rig.get(LOG_ADDR, 4))[0] == MAGIC
    assert rig.log()["done"] == MIGRATED and rig.image() != img


def check_weak_magic(r: Rig):
    """Records without the magic (a weak magic word): still the log, never erased."""
    want, efc, img = migrate_once(r, seed=103, cut=False, steps=200)
    r.put(LOG_ADDR, struct.pack("<I", MAGIC | 1))
    log = r.get(0xFD000, 0x1000)
    r.lib.h_zero()
    assert r.boot() == 0
    assert r.diag()["result"] == h.R_TRUSTED and r.get(0xFD000, 0x1000) == log
    assert r.counters()["writes"] == 0 and r.counters()["erases"] == 0
    check_migrated(r, want, efc)


def test_t17_records_after_a_weak_magic_count(rig):
    check_weak_magic(rig)


@pytest.mark.parametrize("extra", range(9))
def test_t17_a_weak_magic_at_any_log_length(rig, extra):
    """The log's length does not matter (the blank words after it up to the calibration at
    0xFE000, which is never blank on a unit, are read word by word)."""
    want, efc, img = migrate_once(rig, seed=103, cut=False, steps=200)
    words = len(h.log_records(rig.flash)) + 1
    rig.put(LOG_ADDR + 4 * words, struct.pack("<I", h.rec(h.T_RSTFLAG, 0)) * extra)
    rig.put(LOG_ADDR, struct.pack("<I", MAGIC | 1))
    log = rig.get(0xFD000, 0x1000)
    rig.lib.h_zero()
    assert rig.boot() == 0
    assert rig.diag()["result"] == h.R_TRUSTED and rig.get(0xFD000, 0x1000) == log
    check_migrated(rig, want, efc)


def foreign_log(seed: int, plant: dict[int, int]) -> bytes:
    """Foreign data in the log's place: no magic, no blank word, no record but the ones planted
    (word index: record), as by chance."""
    rnd = random.Random(seed)
    words = []
    while len(words) < (LOG_END - LOG_ADDR) // 4:
        w = rnd.getrandbits(32)
        if w not in (0xFFFFFFFF, MAGIC) and h.decode(w) is None:
            words.append(w)
    for k, w in plant.items():
        words[k] = w
    return struct.pack(f"<{len(words)}I", *words)


CHANCE_RECORDS = {"rstflag": {300: h.rec(h.T_RSTFLAG, 0x123)}, "attempt": {5: h.rec(h.T_ATTEMPT, 1)},
                  "done": {1: h.rec(h.T_DONE, MIGRATED)},
                  "done_clean": {7: h.rec(h.T_DONE, MIGRATED), 8: h.rec(h.T_CLEAN, 0)}}


def check_foreign_log(r: Rig, chance: str = "done"):
    """Foreign data with a record by chance and no blank word is not the log (taken, it would be
    full: every start-up halted at its first record; with a DONE by chance the old areas erased
    without a migration): erased at its first use, then the migration."""
    h.old_unit(r, seed=107, cut=False, steps=200)
    r.put(LOG_ADDR, foreign_log(7, CHANCE_RECORDS[chance]))
    content, efc, img = h.expected(r)
    assert r.boot() == 0
    d = r.diag()
    assert d["flags"] & h.F_LOG_ERASED and d["result"] == h.R_MIGRATED, d
    check_migrated(r, h.without_ota(content), efc)


@pytest.mark.parametrize("chance", sorted(CHANCE_RECORDS))
def test_t17_foreign_data_with_a_record_by_chance_and_no_blank_word(rig, chance):
    check_foreign_log(rig, chance)


@pytest.mark.parametrize("chance", ["rstflag", "done"])
def test_t17_later_builds_foreign_data_with_a_record_by_chance(rig_later, chance):
    """The same in a later build on a stock unit: erased, then FRESH (not halted, and the staged
    bytes in the new area not taken for its NV)."""
    r = rig_later
    stock_unit(r, 108)
    r.put(LOG_ADDR, foreign_log(8, CHANCE_RECORDS[chance]))
    img = r.image()
    assert r.boot() == 0
    assert r.diag()["result"] == h.R_FRESH and r.diag()["flags"] & h.F_LOG_ERASED
    check_fresh(r, img)


def done_words(r: Rig) -> list[int]:
    return [k for k, w in enumerate(h.log_words(r.flash)) if (h.decode(w) or (0,))[0] == h.T_DONE]


def a_word_that_takes_nothing(r: Rig, seed: int, stuck: bool) -> tuple[dict, int, bytes, int, int]:
    """An old unit whose start-up's first DONE word takes nothing (a write fault: it reads blank
    after the write; stuck: every write to it). Returns what the old readers find, the old
    counter's load, the image, the ops of that start-up and the word (the drop to be armed again
    each time)."""
    h.old_unit(r, seed=seed, cut=False, steps=300)
    content, efc, img = h.expected(r)
    assert r.boot() == 0
    word = LOG_ADDR + 4 * done_words(r)[0]
    r.restore(img)
    r.lib.h_drop(word, -1 if stuck else 1)
    ops = r.ops_of_a_run()
    assert r.get(word, 4) == (b"\xff" * 4 if stuck else b"\x00" * 4)
    r.restore(img)
    return h.without_ota(content), efc, img, ops, word


@pytest.mark.parametrize("stuck", [False, True], ids=["dropped", "stuck"])
def test_t17_a_log_word_that_took_nothing_hides_no_record(rig, stuck):
    """DONE's first word takes nothing, its second one is taken, then a cut at every op of the
    clean-up (old module 0 erased, module 6 not yet: the old map still live), clean or torn: the
    next start-up still finds DONE(MIGRATED) (the word made 0, no record; one stuck blank is read
    past) and finishes the clean-up, never a migration again from the half-erased old map."""
    want, efc, img, ops, word = a_word_that_takes_nothing(rig, 109, stuck)
    half = 0
    try:
        for c in range(ops - 40, ops + 2):
            for tear in (0, 1):
                rig.restore(img)
                rig.lib.h_drop(word, -1 if stuck else 1)
                rig.lib.h_cut(c, tear)
                first = rig.boot()
                half += first == 1 and half_cleaned(rig)
                if first == 1:
                    assert rig.boot_until_done(4) > 0, (c, tear)
                check_migrated(rig, want, efc)
    finally:
        rig.lib.h_faults_off()
    assert half > 0                             # the cuts reached the dangerous state


def half_cleaned(r: Rig) -> bool:
    """The clean-up cut short with old module 0 erased and module 6 not: the old map still live."""
    return r.blank_at(OLD_NV1, 0x2000) and not r.blank_at(OLD_NV2, 0x2000)


def check_stuck_word(r: Rig):
    want, efc, img, ops, word = a_word_that_takes_nothing(r, 110, True)
    try:
        for c in range(ops, ops - 40, -1):     # the clean-up's last cut that leaves it half done
            r.restore(img)
            r.lib.h_cut(c, 0)
            if r.boot() == 1 and half_cleaned(r):
                break
        else:
            raise AssertionError("no cut in the clean-up")
        assert r.boot() == 0 and r.log()["attempts"] == 1
    finally:
        r.lib.h_faults_off()
    check_migrated(r, want, efc)


def check_hole_weak_magic(r: Rig):
    """A word that took nothing (made 0), then the magic weak: still the log (no blank word in
    it), nothing done again."""
    want, efc, img, ops, word = a_word_that_takes_nothing(r, 111, False)
    try:
        assert r.boot() == 0
    finally:
        r.lib.h_faults_off()
    r.put(LOG_ADDR, struct.pack("<I", MAGIC | 1))
    r.lib.h_zero()
    assert r.boot() == 0
    assert r.diag()["result"] == h.R_TRUSTED and r.counters()["writes"] == 0
    check_migrated(r, want, efc)


def test_t17_a_word_that_took_nothing_and_a_weak_magic(rig):
    check_hole_weak_magic(rig)


def test_t17_the_log_never_fills_in_release_builds(rig):
    """At most 10 attempts, a RSTFLAG, 2 DONE and a CLEAN per epoch."""
    h.old_unit(rig, seed=104, cut=False, steps=200, pending=True)
    rig.lib.h_bad(0x80000)
    try:
        for _ in range(9):
            rig.boot()
    finally:
        rig.lib.h_bad(0xFFFFFFFF)
    assert len(h.log_records(rig.flash)) <= 14


def test_t17_no_epoch_or_rearm_in_a_nearly_full_log(rig, rig_debug):
    # transition release: a 512 KB-map firmware ran since, but no room for an EPOCH
    want, efc, img = migrate_once(rig, seed=105, cut=False, steps=200)
    words = len(h.log_records(rig.flash)) + 1
    free = (LOG_END - LOG_ADDR) // 4 - words
    filler = h.rec(h.T_RSTFLAG, 0)
    rig.put(LOG_ADDR + 4 * words, struct.pack("<I", filler) * (free - 15))
    rig.old_write(1, 6, 2, b"\x42" * 76)                   # the 512 KB map live again
    assert rig.boot() == 0
    assert not rig.diag()["flags"] & h.F_EPOCH and rig.log()["done"] == MIGRATED
    # debug: REARM refused with fewer than 16 words left
    r = rig_debug
    h.old_unit(r, seed=106, cut=False, steps=100)
    assert r.boot() == 0 and r.log()["done"] == MIGRATED and not r.log()["clean"]
    words = len(h.log_records(r.flash)) + 1
    free = (LOG_END - LOG_ADDR) // 4 - words
    r.put(LOG_ADDR + 4 * words, struct.pack("<I", filler) * (free - 15))
    assert r.boot() == 0
    assert r.lib.nvmap_rearm(5) == 0
    r.put(LOG_ADDR + 4 * (words + free - 16), b"\xff" * 4)  # 16 words left
    assert r.boot() == 0
    assert r.lib.nvmap_rearm(5) == 1


# --- T18: idempotency ---------------------------------------------------------------------------

def test_t18_start_ups_after_done_and_clean_change_nothing(rig):
    want, efc, _ = migrate_once(rig, seed=111, cut=False, steps=300)
    for _ in range(2):
        rig.lib.h_zero()
        assert rig.boot() == 0
        c, d = rig.counters(), rig.diag()
        assert (c["writes"], c["erases"], d["result"], d["steps"]) == (0, 0, h.R_TRUSTED, 0)
        assert d["done"] == MIGRATED and d["flags"] & h.F_CLEAN
        assert c["wd_starts"] == 1 and c["wd_stops"] == 1
    check_migrated(rig, want, efc)


def test_t18_a_cut_clean_up_is_finished_at_the_next_start_up(rig):
    h.old_unit(rig, seed=112, cut=False, steps=300)
    img = rig.image()
    ops = rig.ops_of_a_run()
    rig.restore(img)
    rig.lib.h_cut(ops - 3, 0)               # in the clean-up, after DONE
    assert rig.boot() == 1
    assert rig.log()["done"] == MIGRATED and not rig.log()["clean"]
    assert rig.boot() == 0 and rig.diag()["result"] == h.R_CLEANED
    assert rig.log()["clean"]


# --- T19: the later builds ----------------------------------------------------------------------

def test_t19_later_builds_fresh_without_done_and_the_old_areas_only_looked_at(rig_later):
    """FRESH on a stock unit: the old areas are read (is a 512 KB-map NV left? Tuya's bytes are
    none), never changed; after it nothing reads them."""
    r = rig_later
    stock_unit(r, 121)
    img = r.image()
    assert r.boot() == 0 and r.diag()["result"] == h.R_FRESH
    assert not r.diag()["flags"] & h.F_OLD_LIVE and r.counters()["violations"] == 0
    check_fresh(r, img)
    r.lib.h_zero()
    assert r.boot() == 0 and r.diag()["result"] == h.R_TRUSTED
    assert r.counters()["writes"] == 0 and r.counters()["erases"] == 0
    assert r.counters()["old_reads"] == 0


def test_t19_a_stock_unit_straight_to_a_later_build_fresh_then_the_take(rig_later_take):
    """The conversion from the factory firmware with the normal 1 MB build (its from_tuya file),
    the whole chain on one flash: FRESH (the factory firmware's staging of the conversion image
    lies over the new area), the W4c take writes the factory network into the blank 1 MB-map NV,
    zb_init keeps it, and the second start-up trusts the map and writes nothing. T10/T11 run the
    same on the transition build."""
    import stock_nv_take_host as t
    r = rig_later_take
    stock_unit(r, 124)
    info = factory_nv(r)
    factory = r.get(0xD8000, 0x18000)
    img = r.image()
    assert r.boot() == 0 and r.diag()["result"] == h.R_FRESH
    assert not r.diag()["flags"] & h.F_OLD_LIVE and r.counters()["violations"] == 0
    check_fresh(r, img)
    assert r.lib.h_take().contents.result == t.TAKEN
    assert r.read(False, 0, 1, len(info)) == info           # in the 1 MB map's NV
    assert r.get(t.MARKER_ADDR, 4) == struct.pack("<I", t.MARKER_MAGIC)
    assert r.get(0xD8000, 0x18000) == factory               # the factory NV never written
    assert r.get(0, 0x80000) == img[:0x80000]               # nor the old areas
    r.lib.h_zb_init()
    assert r.read(False, 0, 1, len(info)) == info           # no reset at zb_init
    r.lib.h_zero()
    assert r.boot() == 0 and r.diag()["result"] == h.R_TRUSTED
    assert r.counters()["old_reads"] == 0
    assert r.lib.h_take().contents.result == t.OWN_NETWORK
    assert r.counters()["writes"] == 0 and r.counters()["erases"] == 0


def test_t19_a_later_build_on_a_512k_map_unit_keeps_its_nv_and_says_so(rig, rig_later):
    """The wrong file taken (a unit on the 512 KB map given a normal 1 MB build: an i47123 token
    in its config): FRESH, its 512 KB-map NV left as it is and shown (0xff60 flag 0x40); the
    transition (an SWS flash on the bench) still moves it."""
    r = rig_later
    h.old_unit(r, seed=123, cut=False, steps=200)
    content, efc, img = h.expected(r)
    assert r.boot() == 0 and r.diag()["result"] == h.R_FRESH
    assert r.diag()["flags"] & h.F_OLD_LIVE and r.counters()["violations"] == 0
    assert r.get(0, 0x80000) == img[:0x80000]
    rig.restore(r.image())
    assert rig.boot() == 0
    assert rig.diag()["result"] == h.R_MIGRATED and rig.diag()["flags"] & h.F_EPOCH
    check_migrated(rig, h.without_ota(content), efc)


def test_t19_later_builds_recover_an_intact_nv_without_done(rig_later):
    r = rig_later
    r.blank()
    r.running(0x40000)
    r.write(1, 6, 2, b"\x42" * 76)
    r.write(1, 0, 1, b"\x24" * 192)
    nv = r.get(NEW_NV, NEW_NV_END - NEW_NV)
    r.lib.h_zero()
    assert r.boot() == 0 and r.diag()["result"] == h.R_RECOVERED
    assert r.log()["done"] == RECOVERED and r.get(NEW_NV, NEW_NV_END - NEW_NV) == nv
    assert r.counters()["old_reads"] == 0 and r.counters()["erases"] == 0


def check_recovered_settings_only(r: Rig, later: Rig | None = None):
    """A unit with settings but no network (never joined, or it left): migrated, then its log
    lost. Its module 6 alone makes the new NV intact: RECOVERED (in the transition build, and in
    a later build if given), the settings kept."""
    r.blank()
    r.running(0x40000)
    r.old_write(1, 6, 2, b"\x42" * 76)
    r.old_write(1, 6, 3, b"\x01")
    r.lib.h_zero()
    assert r.boot() == 0 and r.log()["done"] == MIGRATED and r.diag()["modules"] == 1 << 6
    img = r.image()
    for x in [r] + ([later] if later else []):
        x.restore(img)
        x.put(LOG_ADDR, b"\x00" * 64)
        x.lib.h_zero()
        assert x.boot() == 0
        assert x.diag()["result"] == h.R_RECOVERED
        assert x.get(NEW_NV, NEW_NV_END - NEW_NV) == img[NEW_NV:NEW_NV_END]
        assert x.read(False, 6, 2, 76) == b"\x42" * 76 and x.read(False, 6, 3, 1) == b"\x01"


def test_t19_the_settings_alone_are_recovered(rig, rig_later):
    check_recovered_settings_only(rig, rig_later)


def test_the_network_alone_is_migrated(rig):
    """Old NV with the network information and no settings: the old map is live."""
    rig.blank()
    rig.running(0x40000)
    rig.old_write(1, 0, 1, b"\x24" * 192)
    rig.old_fc(0x10001000)
    rig.lib.h_zero()
    assert rig.boot() == 0 and rig.log()["done"] == MIGRATED
    assert rig.read(False, 0, 1, 192) == b"\x24" * 192 and rig.fc(False) == 0x10001000 + FC_MARGIN


def test_t19_later_builds_ignore_the_old_map_with_a_done(rig, rig_later):
    """A unit migrated by the transition build, then the later build: nothing, also with a
    512 KB-map NV there (the bench rule: an SWS erase-all before a map change)."""
    want, efc, img = migrate_once(rig, seed=122, cut=False, steps=200)
    rig_later.restore(rig.image())
    rig_later.lib.h_boot_at(0)
    rig_later.old_write(1, 6, 2, b"\x42" * 76)
    rig_later.lib.h_zero()
    assert rig_later.boot() == 0 and rig_later.diag()["result"] == h.R_TRUSTED
    c = rig_later.counters()
    assert (c["writes"], c["erases"], c["old_reads"]) == (0, 0, 0)
    assert rig_later.contents(False) == want


# --- T20: the debug re-run (REARM) ---------------------------------------------------------------

def test_t20_rearm_over_the_whole_step_range(rig_debug):
    r = rig_debug
    h.old_unit(r, seed=131, cut=False, steps=300)
    content, efc, img = h.expected(r)
    want = h.without_ota(content)
    assert r.boot() == 0
    s = r.log()
    assert s["done"] == MIGRATED and not s["clean"]         # debug: the old map kept
    assert r.get(OLD_NV1, 0xC000) == img[OLD_NV1:OLD_NV1_END]
    steps = r.diag()["steps"]
    after = r.image()
    resets = 0
    for n in range(1, steps + 2):
        r.restore(after)
        assert r.boot() == 0 and r.diag()["result"] == h.R_TRUSTED   # the module running
        r.lib.h_ram_fc(efc + 5000)                        # the stack's counter now
        assert r.lib.nvmap_rearm(n) == 1
        first = r.boot()                                  # the re-run, reset at its n-th step
        assert first in (0, 2), (n, first)
        if first == 2:
            assert r.boot() == 0, n
        s = r.log()
        assert s["done"] == MIGRATED and s["attempts"] in ((1, 2) if first == 2 else (1,)), (n, s)
        resets += s["attempts"] == 2              # reset before its commit: a second attempt
        assert r.contents(False) == want, n
        assert r.fc(False) == efc + 5000 + FC_MARGIN, n   # never below the run before
        assert r.counters()["violations"] == 0
    assert resets >= steps - 40


def test_t20_rearm_is_refused_unless_migrated_with_the_old_map_kept(rig_debug):
    r = rig_debug
    stock_unit(r, 132)
    assert r.boot() == 0 and r.log()["done"] == FRESH
    assert r.lib.nvmap_rearm(3) == 0
    h.old_unit(r, seed=133, cut=False, steps=50)
    assert r.boot() == 0
    assert r.lib.nvmap_rearm(0) == 0 and r.lib.nvmap_rearm(0x1000) == 0


def test_t20_release_builds_pass_a_rearm_over(rig):
    want, efc, img = migrate_once(rig, seed=134, cut=False, steps=100)
    words = len(h.log_records(rig.flash)) + 1
    rig.put(LOG_ADDR + 4 * words, struct.pack("<I", h.rec(h.T_REARM, 3)))
    rig.lib.h_zero()
    assert rig.boot() == 0 and rig.diag()["result"] == h.R_TRUSTED
    assert rig.counters()["writes"] == 0


# --- T22: the log lost after the commit ----------------------------------------------------------

def weaken(r: Rig, tag: int):
    """Every record of this tag read as torn (its lowest zero bit back to one)."""
    for k, w in enumerate(h.log_words(r.flash)):
        d = h.decode(w)
        if d and d[0] == tag:
            bit = next(b for b in range(32) if not w >> b & 1)
            r.put(LOG_ADDR + 4 * k, struct.pack("<I", w | 1 << bit))
            assert h.decode(w | 1 << bit) is None


def check_clean_implies_done(r: Rig):
    want, efc, img = migrate_once(r, seed=141, cut=False, steps=200)
    weaken(r, h.T_DONE)
    r.lib.h_zero()
    assert r.boot() == 0
    assert r.diag()["result"] == h.R_TRUSTED and r.counters()["writes"] == 0
    check_migrated(r, want, efc)


def test_t22_both_done_words_lost_after_clean(rig):
    check_clean_implies_done(rig)


def check_recovered(r: Rig):
    """The whole log lost after DONE + CLEAN (the magic and every record): the new NV is intact,
    so it is kept (RECOVERED), nothing erased."""
    want, efc, img = migrate_once(r, seed=142, cut=False, steps=200)
    r.put(LOG_ADDR, b"\x00" * 64)
    nv = r.get(NEW_NV, NEW_NV_END - NEW_NV)
    r.lib.h_zero()
    assert r.boot() == 0
    assert r.diag()["result"] == h.R_RECOVERED and r.log()["done"] == RECOVERED
    assert r.get(NEW_NV, NEW_NV_END - NEW_NV) == nv
    assert r.contents(False) == want


def test_t22_the_log_lost_after_clean_transition_build(rig):
    check_recovered(rig)


def test_t22_the_log_lost_after_clean_later_build(rig, rig_later):
    want, efc, img = migrate_once(rig, seed=143, cut=False, steps=200)
    rig_later.restore(rig.image())
    rig_later.put(LOG_ADDR, b"\x00" * 4)
    weaken(rig_later, h.T_DONE)
    weaken(rig_later, h.T_CLEAN)
    rig_later.lib.h_zero()
    assert rig_later.boot() == 0 and rig_later.diag()["result"] == h.R_RECOVERED
    assert rig_later.contents(False) == want and rig_later.counters()["erases"] == 0


@pytest.mark.parametrize("variant", ["debug", "slot_not_known"])
def test_t22_both_done_words_lost_without_clean_migrates_again(rig, rig_debug, variant):
    """Accepted, documented (nv_migrate.c): without CLEAN the old map is kept (a debug build keeps
    it for REARM; a release unit whose clean-up cannot finish: an erase fault, or where it runs
    not known). Both DONE words lost there (a double fault) run the migration again from that
    old map, over what the unit wrote since (here a setting, and the counter goes back to the old
    load + 1024). With CLEAN, every release unit after its first start-up, nothing is lost
    (test_t22_both_done_words_lost_after_clean)."""
    r = rig_debug if variant == "debug" else rig
    h.old_unit(r, seed=145, cut=False, steps=200)
    if variant == "slot_not_known":
        r.lib.h_boot_at(0xFFFFFFFF)
    content, efc, img = h.expected(r)
    assert r.boot() == 0 and r.log()["done"] == MIGRATED and not r.log()["clean"]
    r.write(1, 6, 2, b"\x77" * 76)                    # the unit ran on: a setting changed,
    r.lib.h_fc_save(efc + 50000)                      # its counter moved on
    weaken(r, h.T_DONE)
    r.lib.h_zero()
    assert r.boot() == 0
    assert r.diag()["result"] == h.R_MIGRATED and r.log()["attempts"] == 2
    assert r.read(False, 6, 2, 76) == content[(6, 2, 0)]
    assert r.fc(False) == efc + FC_MARGIN


def check_fresh_done_twice(r: Rig):
    """A FRESH whose first DONE word went weak: the second one counts, nothing again."""
    stock_unit(r, 144)
    assert r.boot() == 0 and r.log()["done"] == FRESH
    w = h.log_words(r.flash)
    k = next(i for i, x in enumerate(w) if h.decode(x) == (h.T_DONE, FRESH))
    r.put(LOG_ADDR + 4 * k, struct.pack("<I", w[k] | 0x00100000))
    r.lib.h_zero()
    assert r.boot() == 0
    assert r.diag()["result"] == h.R_TRUSTED and r.counters()["erases"] == 0


def test_t22_done_twice(rig, rig_later):
    check_fresh_done_twice(rig)
    check_fresh_done_twice(rig_later)


# --- T23: a 512 KB-map firmware has run since -----------------------------------------------------

def check_epoch(r: Rig):
    """After DONE + CLEAN (and after FRESH) a 512 KB-map firmware wrote the old map again: the
    transition build migrates again from it (a new epoch)."""
    want, efc, img = migrate_once(r, seed=151, cut=False, steps=200)
    r.write(1, 6, 2, b"\x11" * 76)           # the 1 MB NV changed since the migration
    r.old_write(1, 6, 2, b"\x42" * 76)       # then a 512 KB-map firmware ran (a bench flash)
    r.old_write(1, 0, 1, b"\x24" * 192)
    r.old_fc(0x10300000)
    content, efc2, _ = h.expected(r)
    r.lib.h_zero()
    assert r.boot() == 0
    assert r.diag()["flags"] & h.F_EPOCH and r.diag()["result"] == h.R_MIGRATED
    check_migrated(r, h.without_ota(content), efc2)
    assert r.read(False, 6, 2, 76) == b"\x42" * 76
    # FRESH, then a 512 KB-map firmware
    stock_unit(r, 152)
    r.running(0x40000)
    assert r.boot() == 0 and r.log()["done"] == FRESH
    r.put(OLD_NV1, b"\xff" * 0xC000)
    r.put(OLD_NV2, b"\xff" * 0x6000)
    r.put(OLD_RST, b"\xff")
    r.old_write(1, 6, 2, b"\x43" * 76)
    content, efc3, _ = h.expected(r)
    r.lib.h_zero()
    assert r.boot() == 0 and r.diag()["flags"] & h.F_EPOCH
    check_migrated(r, h.without_ota(content), efc3)


def test_t23_a_512k_firmware_ran_since_done(rig):
    check_epoch(rig)


@pytest.mark.parametrize("kind", ["app", "empty"])
def test_t23_after_a_give_up_nothing(rig, kind):
    h.old_unit(rig, seed=153, cut=False, steps=200)
    rig.lib.h_bad(0x80000 if kind == "app" else 0x8C000)
    try:
        for _ in range(9):
            rig.boot()
    finally:
        rig.lib.h_bad(0xFFFFFFFF)
    assert rig.log()["done"] == (GAVE_APP if kind == "app" else GAVE_EMPTY)
    rig.old_write(1, 6, 2, b"\x42" * 76)
    rig.lib.h_zero()
    assert rig.boot() == 0 and rig.diag()["result"] == h.R_TRUSTED
    assert rig.counters()["writes"] == 0 and rig.counters()["erases"] == 0


# --- T24: the counter's module alone --------------------------------------------------------------

def check_module4_alone(r: Rig):
    """A stock unit whose old areas hold a live-looking counter module (remnants) and nothing
    else of ours: not this firmware's NV: FRESH."""
    stock_unit(r, 161)
    r.put(OLD_NV1, b"\xff" * 0xC000)
    r.put(OLD_NV2, b"\xff" * 0x6000)
    r.lib.h_old_fc_save(0x12345678)
    img = r.image()
    r.lib.h_zero()
    assert r.boot() == 0 and r.diag()["result"] == h.R_FRESH
    check_fresh(r, img)


def test_t24_the_counters_module_alone_is_no_old_nv(rig):
    check_module4_alone(rig)


def test_t24_a_live_header_without_an_intact_entry_is_no_old_nv(rig):
    stock_unit(rig, 162)
    rig.put(OLD_NV2, struct.pack("<HBB", 0x7A7A, 6, h.sect_crc6(6, 0) << 2) + b"\x00" * 60)
    rig.put(OLD_NV1, struct.pack("<HBB", 0x5A5A, 0, 0) + struct.pack("<IHBB", 0x34200, 200, 1, 0x7A))
    img = rig.image()
    rig.lib.h_zero()
    assert rig.boot() == 0 and rig.diag()["result"] == h.R_FRESH
    check_fresh(rig, img)


def check_payload_sane(r: Rig, later: Rig | None = None):
    """A live sector whose one entry has its index and its header right but a payload that fails
    its CRC is no NV of this firmware: in the old map (the transition build: FRESH, not a
    migration) and in the new area (a later build: FRESH, not RECOVERED)."""
    stock_unit(r, 163)
    r.put(OLD_NV1, b"\xff" * 0xC000)
    r.put(OLD_NV2, b"\xff" * 0x6000)
    r.old_write(1, 6, 2, b"\x42" * 76)
    _, entries = old_entries(r, 6)
    flip(r, newest(entries, 2)[1] + 8 + 10)
    img = r.image()
    r.lib.h_zero()
    assert r.boot() == 0 and r.diag()["result"] == h.R_FRESH
    check_fresh(r, img)
    if later is None:
        return
    later.blank()
    later.running(0x40000)
    later.write(1, 6, 2, b"\x42" * 76)
    off = struct.unpack("<I", later.get(0x8C000 + 4, 4))[0]       # module 6's first entry
    flip(later, off + 8 + 10)
    later.lib.h_zero()
    assert later.boot() == 0 and later.diag()["result"] == h.R_FRESH
    assert later.blank_at(NEW_NV, NEW_NV_END - NEW_NV)


def test_t24_an_entry_with_a_bad_payload_is_no_nv(rig, rig_later):
    check_payload_sane(rig, rig_later)


# --- the diag (Basic 0xff60) ---------------------------------------------------------------------

def test_the_diag_of_a_migration(rig):
    h.old_unit(rig, seed=171, cut=False, steps=300, pending=True)
    assert rig.boot() == 0
    d = rig.diag()
    assert (d["len"], d["format"], d["result"], d["done"], d["attempts"], d["bad"]) == \
        (11, 1, h.R_MIGRATED, MIGRATED, 1, 0)
    assert d["modules"] == 0b11001111 and d["copied"] > 100
    assert d["flags"] == h.F_COUNTER | h.F_RESET | h.F_CLEAN
    assert d["steps"] > 100


# --- T21: the source ------------------------------------------------------------------------------

def test_t21_the_hook_runs_after_os_init_before_irq_enable_and_app_init():
    text = (TELINK_DIR / "main.c").read_text()
    body = h.function_text(text, "real_main")
    i = body.index("telink_nv_map_init();")
    assert body.index("os_init(isRetention);") < i < body.index("irq_enable();") < \
        body.index("app_init();")
    block = body[body.rindex("#ifdef NV_MAP_1M", 0, i):body.index("#endif", i)]
    assert "if (!isRetention) {" in block


def test_t21_the_erase_allow_list():
    text = h.NV_MAP_C.read_text()
    body = h.function_text(text, "nvmap_erase")
    assert re.sub(r"\s+", " ", body).count("allowed") >= 3
    flat = re.sub(r"\s+", " ", body)
    assert "(a >= NVMAP_NEW_NV && a < NVMAP_NEW_NV_END) || a == NVMAP_NEW_RST_FLAG || a == " \
           "NVMAP_LOG_SECTOR" in flat
    old = flat[flat.index("#ifdef NVMIG_FROM_512K"):flat.index("#endif")]
    assert "NVMAP_OLD_NV1" in old and "NVMAP_OLD_NV2" in old
    assert "nvmap_in_image(a)" in flat
    # every erase of the step goes through it
    for f in (h.NV_MAP_C, h.NV_MIGRATE_C):
        src = f.read_text()
        assert src.count("flash_erase(") == (1 if f == h.NV_MAP_C else 0)
        assert "nv_resetModule(" not in src and "nv_resetToFactoryNew(" not in src


def need_tc32():
    if not ((TC32_BIN / "tc32-elf-gcc").is_file() and h.DRV_NV_C.is_file()):
        pytest.skip("no tc32 toolchain or SDK at telink_tools")


def tc32_object(tmp: Path, source: str, **overrides) -> Path:
    """source compiled with the Makefile's own command for the ZDMS16-2 (1 MB map)."""
    obj = f"../../build/telink/telink/hal/{source}.o"
    out = subprocess.run(["make", "-s", "-n", "-B", "-C", str(TELINK_DIR), obj, "DEVICE_TYPE=router",
                          "DIMMER_ONLY=1", "SECONDARY_MCU_IMAGE=1", "FLASH_MAP=1M",
                          *[f"{k}={v}" for k, v in overrides.items()]],
                         capture_output=True, text=True).stdout
    cmd = [line for line in out.splitlines() if "tc32-elf-gcc" in line and " -c " in line]
    assert len(cmd) == 1, out
    o = tmp / f"{source}_{'_'.join(f'{k}{v}' for k, v in overrides.items())}.o"
    subprocess.run(cmd[0].replace(f"-o {obj}", f"-o {o}"), shell=True, cwd=TELINK_DIR, check=True,
                   capture_output=True)
    return o


def symbols(o: Path) -> set[str]:
    out = subprocess.run([str(TC32_BIN / "tc32-elf-nm"), str(o)], check=True, capture_output=True,
                         text=True).stdout
    return {line.split()[-1] for line in out.splitlines()}


@pytest.mark.parametrize("transition", ["0", "1"])
def test_t21_release_objects_have_no_debug_part(tmp_path, transition):
    need_tc32()
    debug_only = {"nvmap_rearm", "g_nvmap_fault", "g_nvmap_rearm_cmd", "telink_nwk_frame_counter"}
    release = symbols(tc32_object(tmp_path, "nv_map", TRANSITION=transition))
    assert not release & debug_only
    assert "telink_nv_map_init" in release
    debug = symbols(tc32_object(tmp_path, "nv_map", TRANSITION=transition, MCU_DUMP="1"))
    assert (debug & debug_only) == (debug_only if transition == "1" else set())
    if transition == "1":
        mig = symbols(tc32_object(tmp_path, "nv_migrate", TRANSITION="1"))
        assert "nvmig_start" in mig and "nv_write_item" in mig and not mig & debug_only


def test_t21_the_sources_by_map_and_transition():
    def sources(**v):
        out = subprocess.run(["make", "-s", "-pn", "-C", str(TELINK_DIR), "help", "DEVICE_TYPE=router",
                              *[f"{k}={x}" for k, x in v.items()]], capture_output=True, text=True)
        return re.search(r"^TELINK_SOURCES := (.*)$", out.stdout, re.M).group(1).split()
    assert not {"hal/nv_map.c", "hal/nv_migrate.c"} & set(sources())
    assert not {"hal/nv_map.c", "hal/nv_migrate.c"} & set(sources(HK_DIMMER="1", DIMMER_ONLY="1"))
    assert "hal/nv_map.c" in sources(FLASH_MAP="1M") and "hal/nv_migrate.c" not in \
        sources(FLASH_MAP="1M")
    assert {"hal/nv_map.c", "hal/nv_migrate.c"} <= set(sources(FLASH_MAP="1M", TRANSITION="1"))


def test_t21_nv_migrate_needs_the_1m_map():
    text = h.NV_MIGRATE_C.read_text()
    assert '#ifndef NV_MAP_1M\n#error' in text


@pytest.mark.parametrize("flags, ids", [
    ("-DNV_MAP_1M", {0xff60}), ("-DNV_MAP_1M -DNVMIG_FROM_512K", {0xff60, 0xff61}), ("", set())])
def test_t21_basic_0xff60_and_0xff61_in_the_stub(tmp_path, flags, ids):
    """Basic 0xff60 (read only, the 12-byte octet string) in a 1 MB-map build; 0xff61 (uint16,
    writable: the re-run, then a restart) in a debug transition build (the stub is one)."""
    from client import StubProc
    from conftest import Device
    from zcl_consts import ZCL_CLUSTER_BASIC
    binary = tmp_path / "stub"
    subprocess.run(["make", "-s", "-C", str(ROOT / "src/stub"), "build", f"BINARY={binary}",
                    f"EXTRA_CFLAGS={flags}"], check=True, capture_output=True)
    with StubProc(cmd=[str(binary)], device_config="A;B;SA0u;RB0;") as proc:
        device = Device(proc)
        for attr in (0xff60, 0xff61):
            assert proc.exec(f"zcl_read 1 0x0000 0x{attr:04X}").ok == (attr in ids), hex(attr)
        if 0xff60 in ids:
            v = bytes.fromhex(device.read_zigbee_attr(1, ZCL_CLUSTER_BASIC, 0xff60))
            assert len(v) == 11 and v[0] == 1
        if 0xff61 in ids:
            device.write_zigbee_attr(1, ZCL_CLUSTER_BASIC, 0xff61, 7)
            device.step_time(600)
            assert proc.wait_for_exit(1.0)


def test_t21_the_zdms16_2_zcl_tables_take_the_two(tmp_path, monkeypatch):
    """0xff60 (and the debug transition build's 0xff61) fit the Telink HAL's attribute table
    with the ZDMS16-2's config (tests/test_zcl_tables.py pins the counts of the 512 KB stub)."""
    import test_zcl_tables as z
    board = z.boards()["MODULE_AVATTO_ZDMS16_2"]
    (tmp_path / "base").mkdir()
    base = z.counts(tmp_path / "base", board["config_str"], z.dp_config_of(board))
    binary = tmp_path / "stub"
    subprocess.run(["make", "-s", "-C", str(ROOT / "src/stub"), "build", f"BINARY={binary}",
                    "EXTRA_CFLAGS=-DNV_MAP_1M -DNVMIG_FROM_512K"], check=True, capture_output=True)
    monkeypatch.setenv("STUB_DEVICE", str(binary))
    (tmp_path / "1m").mkdir()
    got = z.counts(tmp_path / "1m", board["config_str"], z.dp_config_of(board))
    used, limit = got["attributes"]
    assert used == base["attributes"][0] + 2 and used <= limit
    assert {k: v for k, v in got.items() if k != "attributes"} == \
        {k: v for k, v in base.items() if k != "attributes"}


# --- mutations of the key rules ------------------------------------------------------------------

MUTATIONS = {
    "counter_margin_0": ({"nv_map_log.h": [("#define NVMAP_FC_MARGIN      1024u",
                                            "#define NVMAP_FC_MARGIN      0u")]}, "counter"),
    "no_counter_fallback": ({"nv_migrate.c": [("        v = NVMAP_FC_FALLBACK;\n",
                                               "        return 1;\n")]}, "counter"),
    "singles_not_copied": ({"nv_migrate.c": [("if (single ? !(keep[i >> 3] & (1u << (i & 7u))) :",
                                              "if (single ? 1 :")]}, "content"),
    "copy_order_reversed": ({"nv_migrate.c": [("    for (uint16_t i = 0; i < n; i++) {\n        flash_read",
                                               "    for (uint16_t i = n; i-- > 0;) {\n        flash_read")]},
                            "content"),
    "old_keypair_index_512": ({"nv_map_log.h": [("m == 7u ? (old ? 0x400u : 0xC00u)",
                                                 "m == 7u ? (old ? 0x200u : 0xC00u)")]}, "content"),
    "no_new_area_erase": ({"nv_migrate.c": [(
        "if (!nvmap_erase_range(NVMAP_NEW_NV, NVMAP_NEW_NV_END, 0) || !nvmig_copy(sc, NVMIG_ALL) ||",
        "if (!nvmig_copy(sc, NVMIG_ALL) ||")]}, "content"),
    "done_once": ({"nv_map.c": [("    if (!(nvmap_log_append(NVMAP_T_DONE, kind) | ok)) {",
                                 "    if (!ok) {")]}, "done_twice"),
    "clean_not_done": ({"nv_map_log.h": [("            s->done = NVMAP_DONE_MIGRATED;   /* only",
                                          "            s->done = 0;   /* only")]}, "clean_implies_done"),
    "no_recovered": ({"nv_map.c": [("if (nvmap_has_entry(0, NV_MODULE_ZB_INFO) || nvmap_has_entry(0, NV_MODULE_APP)) {",
                                    "if (0) {")]}, "recovered"),
    "no_epoch": ({"nv_migrate.c": [("!nvmig_old_live() || NVMAP_LOG_END", "1 || NVMAP_LOG_END")]},
                 "epoch"),
    "module4_counts": ({"nv_migrate.c": [(
        "return nvmap_has_entry(1, NV_MODULE_ZB_INFO) || nvmap_has_entry(1, NV_MODULE_APP);",
        "return nvmap_has_entry(1, NV_MODULE_ZB_INFO) || nvmap_has_entry(1, NV_MODULE_APP) ||\n"
        "           nvmap_live(1, NV_MODULE_NWK_FRAME_COUNT);")]}, "module4_alone"),
    "no_chip_check": ({"nv_map.c": [("if ((uint8_t)(flash_read_mid() >> 16) < FLASH_SIZE_1M) {",
                                     "if (0) {")]}, "512k_chip"),
    "weak_magic_erased": ({"nv_map.c": [("(records && gap && g_nvmap_log.next <= gap)", "0")]},
                          "weak_magic"),
    "foreign_log_without_a_blank_word_ours": ({"nv_map.c": [(
        "(records && gap && g_nvmap_log.next <= gap)",
        "(records && (!gap || g_nvmap_log.next <= gap))")]}, "foreign_log"),
    "log_read_stops_at_a_blank_word": ({"nv_map.c": [("            gap = gap ? gap : a;\n            continue;",
                                                       "            gap = gap ? gap : a;\n            break;")]},
                                       "stuck_word"),
    "a_word_that_took_nothing_left_blank": ({"nv_map.c": [("            nvmap_word(a, 0);\n", "")]},
                                            "hole_weak_magic"),
    "gave_empty_without_the_counter": ({"nv_migrate.c": [(
        "            nvmig_copy(sc, 1u << NV_MODULE_NWK_FRAME_COUNT);", "")]}, "gave_empty_counter"),
    "multi_data_check_aborts": ({"nv_migrate.c": [(
        "            g_nvmap_diag.bad++;   /* its slot stays unfinished (0xFA): no reader takes it */\n"
        "            continue;", "            return 0;")]}, "multi_payload"),
    "no_multi_entry_check": ({"nv_migrate.c": [("        if (!single && !nvmap_entry_ok(&e, sect, 1, m)) {",
                                                "        if (0) {")]}, "multi_entry"),
    "verify_always_ok": ({"nv_migrate.c": [("static uint8_t nvmig_verify(nvmig_scan_t *sc) {\n",
                                            "static uint8_t nvmig_verify(nvmig_scan_t *sc) {\n"
                                            "    if (sc) {\n        return 1;\n    }\n")]}, "verify"),
    "counter_not_read_back": ({"nv_migrate.c": [(
        "if (nv_nwkFrameCountFromFlash(&back) != NV_SUCC || back != v) {",
        "if (nv_nwkFrameCountFromFlash(&back) != NV_SUCC && back != v) {")]},
        "verify_counter"),
    "sane_without_payload_check": ({"nv_map.c": [(
        "            nvmap_entry_ok(&e, sect, old, m) == ITEM_HDR_FIELD_VALID_CHECKCRC &&\n"
        "            nvmap_payload_ok(&e)) {",
        "            nvmap_entry_ok(&e, sect, old, m) == ITEM_HDR_FIELD_VALID_CHECKCRC) {")]},
        "payload_sane"),
    "recovered_needs_the_network": ({"nv_map.c": [(
        "    if (nvmap_has_entry(0, NV_MODULE_ZB_INFO) || nvmap_has_entry(0, NV_MODULE_APP)) {\n"
        "        nvmap_done(NVMAP_DONE_RECOVERED);",
        "    if (nvmap_has_entry(0, NV_MODULE_ZB_INFO)) {\n        nvmap_done(NVMAP_DONE_RECOVERED);")]},
        "recovered_settings_only"),
    "image_guard_whole_sectors_only": ({"nv_map.c": [(
        "    return a < r + size && a + FLASH_SECTOR_SIZE > r;",
        "    return a >= r && a + FLASH_SECTOR_SIZE <= r + size;")]}, "partial_image_sector"),
    "no_image_guard": ({"nv_map.c": [("if (!allowed || (a & (FLASH_SECTOR_SIZE - 1u)) || nvmap_in_image(a)) {",
                                      "if (!allowed || (a & (FLASH_SECTOR_SIZE - 1u))) {")],
                        "nv_migrate.c": [("nvmap_erase_range(NVMAP_OLD_NV1, NVMAP_OLD_NV1_END, 1)",
                                          "nvmap_erase_range(NVMAP_OLD_NV1, NVMAP_OLD_NV1_END, 0)")]},
                       "image_guard"),
}

CHECKS = {
    "counter": check_counter_cases, "content": check_t3_content, "done_twice": check_fresh_done_twice,
    "clean_implies_done": check_clean_implies_done, "recovered": check_recovered,
    "epoch": check_epoch, "module4_alone": check_module4_alone, "512k_chip": check_512k_chip,
    "weak_magic": check_weak_magic, "image_guard": check_image_guard,
    "foreign_log": check_foreign_log, "stuck_word": check_stuck_word,
    "hole_weak_magic": check_hole_weak_magic, "gave_empty_counter": check_gave_empty_counter,
    "multi_payload": check_multi_payload, "multi_entry": check_multi_entry,
    "verify": check_verify, "verify_counter": lambda r: check_verify(r, "v3_counter"),
    "payload_sane": check_payload_sane, "recovered_settings_only": check_recovered_settings_only,
    "partial_image_sector": check_partial_image_sector,
}


@pytest.mark.parametrize("name", sorted(MUTATIONS))
def test_a_mutation_of_a_key_rule_is_caught(build_dir, name):
    mutations, check = MUTATIONS[name]
    r = Rig(h.build(build_dir, transition=True, mutations=mutations))
    with pytest.raises(AssertionError):
        CHECKS[check](r)


@pytest.mark.parametrize("check", sorted(CHECKS))
def test_each_mutation_check_passes_unmutated(rig, check):
    CHECKS[check](rig)
