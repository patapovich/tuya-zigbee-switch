"""The 1 MB flash map's start-up (src/telink/hal/nv_map.c, its migration of the 512 KB map's NV
src/telink/hal/nv_migrate.c, the log src/zigbee/nv_map_log.h) built for the host over the real NV
code: the SDK's drv_nv.c with the patch the image takes it with, twice (the 512 KB map, every
global renamed old_*: the old firmware; the 1 MB map), each with the fork's nv_resetToFactoryNew
(src/telink/patch_sdk/drv_nv.c), and the harness tests/nv_migrate_harness.c: one 1 MB NOR flash
with an op counter and power cuts (clean or torn), the boot, the old firmware's life and the
readers of both maps.

Built per variant: the transition build (NVMIG_FROM_512K) or a later 1 MB build, release or debug
(MCU_FLASHER_DUMP), optionally with the W4c take (src/telink/hal/zigbee_network.c, cut out as
tests/stock_nv_take_host.py does) on the same flash, and with mutations (text replacements in
the sources, each checked to be there once). Needs the SDK checkout at telink_tools/sdk; the
pure log (nv_map_log.h) builds without it (build_log)."""
import ctypes
import hashlib
import random
import re
import struct
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
SDK = ROOT / "telink_tools" / "sdk"
DRV_NV_C = SDK / "proj" / "drivers" / "drv_nv.c"
DRV_NV_PATCH = SRC / "telink" / "patch_sdk" / "proj" / "drivers" / "drv_nv.c.patch"
FORK_DRV_NV = SRC / "telink" / "patch_sdk" / "drv_nv.c"
NV_MAP_C = SRC / "telink" / "hal" / "nv_map.c"
NV_MIGRATE_C = SRC / "telink" / "hal" / "nv_migrate.c"
NV_MAP_LOG_H = SRC / "zigbee" / "nv_map_log.h"
NETWORK_C = SRC / "telink" / "hal" / "zigbee_network.c"
HARNESS_C = Path(__file__).resolve().parent / "nv_migrate_harness.c"

# the log (nv_map_log.h)
LOG_SECTOR, LOG_ADDR, LOG_END, MAGIC = 0xFD000, 0xFD800, 0xFE000, 0x314D564E
T_ATTEMPT, T_DONE, T_CLEAN, T_RSTFLAG, T_EPOCH, T_REARM = 0x17, 0x33, 0x55, 0x66, 0x99, 0x2B
T_FC_LO, T_FC_MID, T_FC_HI = 0x4D, 0x8E, 0xB2
MIGRATED, FRESH, GAVE_APP, GAVE_EMPTY, RECOVERED = 1, 2, 3, 4, 5
R_TRUSTED, R_MIGRATED, R_FRESH, R_GAVE_UP, R_CLEANED, R_RECOVERED = range(6)
F_COUNTER, F_RESET, F_CLEAN, F_FALLBACK, F_EPOCH, F_LOG_ERASED, F_OLD_LIVE = 1, 2, 4, 8, 16, 32, 64
FC_MARGIN, FC_FALLBACK, FC_MAX = 1024, 0x18000000, 0xF0000000

OLD_NV1, OLD_NV1_END, OLD_NV2, OLD_NV2_END = 0x34000, 0x40000, 0x7A000, 0x80000
OLD_RST, NEW_NV, NEW_NV_END, NEW_RST = 0x79000, 0x80000, 0x96000, 0xFC000
STOCK_NV = 0xD8000
FLASH = 0x100000
# a 1 MB chip's calibration (F_CFG_Info 0xFE000, right after the log) and MAC (0xFF000): never
# blank on a unit, never written here
CALIBRATION, MAC = 0xFE000, 0xFF000
CALIBRATION_BYTES = bytes([0x5A, 0x3C, 0x00, 0x1F, 0x91, 0x07, 0x00, 0x00] * 4)
MAC_BYTES = bytes([0x11, 0x22, 0x33, 0xFE, 0xFF, 0x38, 0xC1, 0xA4])


def rec(tag: int, p: int) -> int:
    return (tag << 24) | ((p & 0xFFF) << 12) | (~p & 0xFFF)


def decode(w: int) -> tuple[int, int] | None:
    """(tag, p) of a whole record (a tag of exactly 4 ones, p and ~p complements), else None."""
    tag = w >> 24
    if bin(tag).count("1") != 4 or ((w ^ (w >> 12)) & 0xFFF) != 0xFFF:
        return None
    return tag, (w >> 12) & 0xFFF


def log_words(flash) -> list[int]:
    raw = bytes(flash[LOG_ADDR:LOG_END])
    return list(struct.unpack(f"<{len(raw) // 4}I", raw))


def log_records(flash) -> list[tuple[int, int]]:
    """The records after the magic word: with the magic every word (a blank one passed over),
    without it (a weak magic word) up to the first blank word; torn words passed over."""
    words = log_words(flash)
    out = []
    for w in words[1:]:
        if w == 0xFFFFFFFF:
            if words[0] == MAGIC:
                continue
            break
        r = decode(w)
        if r:
            out.append(r)
    return out


def log_state(flash, debug: bool = False) -> dict:
    """The log as the plan (section 6.2) defines it: the current epoch's first DONE, CLEAN (which
    implies DONE(MIGRATED)), the ATTEMPT count; EPOCH (and, debug, REARM) start a new epoch."""
    s = {"done": 0, "clean": 0, "attempts": 0}
    for tag, p in log_records(flash):
        if tag == T_ATTEMPT:
            s["attempts"] += 1
        elif tag == T_DONE and not s["done"] and 1 <= p <= 5:
            s["done"] = p
        elif tag == T_CLEAN:
            s["clean"] = 1
            s["done"] = s["done"] or MIGRATED
        elif tag == T_EPOCH or (tag == T_REARM and debug):
            s = {"done": 0, "clean": 0, "attempts": 0}
    return s


def raw_crc32(data: bytes) -> int:
    """The SDK's xcrc32(data, len, 0xffffffff): CRC-32 without the final inversion."""
    import binascii
    return binascii.crc32(data) ^ 0xFFFFFFFF


def sect_crc6(module: int, sect_no: int) -> int:
    """A sector header's 6-bit check (drv_nv.c nv_sectInfoCrcCheck)."""
    return raw_crc32(bytes([module, sect_no])) & 0x3F


def nvmap_old_base(m: int) -> int:
    return 0x34000 + m * 0x2000 if m < 6 else 0x7A000 + (m - 6) * 0x2000


def function_text(text: str, name: str) -> str:
    """The definition of C function `name` in `text`, from its head to its closing brace."""
    m = re.search(r"^[A-Za-z][^\n;]*\b" + name + r"\([^)]*\)\s*\{", text, re.M)
    assert m, name
    i, depth = m.end(), 1
    while depth:
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        i += 1
    return text[m.start():i]


# What drv_nv.c, the fork's override, nv_map.c and nv_migrate.c need of the SDK's tl_common.h.
SHIM = r"""
#pragma once
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef int8_t s8;
typedef int16_t s16;
typedef int32_t s32;
#define _attribute_packed_ __attribute__((packed))
#define TRUE 1
#define FALSE 0
#define MCU_CORE_8258 1
#define NV_ENABLE 1
#define APP_IMAGE_ADDR 0
#define min2(a, b) ((a) < (b) ? (a) : (b))
#define foreach(i, n) for (int i = 0; i < (n); ++i)
#define OFFSETOF(s, m) __builtin_offsetof(s, m)
#define ZB_EXCEPTION_POST(e) ((void)0)
#include "proj/drivers/drv_nv.h"
void flash_write(u32 addr, u32 len, u8 *buf);
bool flash_writeWithCheck(u32 addr, u32 len, u8 *buf);
void flash_read(u32 addr, u32 len, u8 *buf);
void flash_erase(u32 addr);
u32 flash_read_mid(void);
unsigned int xcrc32(const unsigned char *buf, int len, unsigned int init);
u8 *ev_buf_allocate(u16 size);
int ev_buf_free(u8 *buf);
#define FLASH_SIZE_1M 0x14
void host_reset(void) __attribute__((noreturn));
#define SYSTEM_RESET() host_reset()
void drv_wd_setInterval(u32 ms);
void drv_wd_start(void);
void drv_wd_clear(void);
void wd_stop(void);
"""

HALT_BODY = "    wd_stop();\n    for (;;) {\n    }\n"


def nv_map_source(text: str) -> str:
    """nv_map.c with its halt (a loop, SWS only) made the harness's: the start-up ends there."""
    body = function_text(text, "nvmap_halt")
    assert body.endswith("{\n" + HALT_BODY + "}"), body
    return text.replace(body, "void harness_halt(void) __attribute__((noreturn));\n"
                              "void nvmap_halt(void) {\n    harness_halt();\n}")


def mutate(text: str, mutations) -> str:
    for old, new in mutations:
        assert text.count(old) == 1, f"mutation target not found once: {old!r}"
        text = text.replace(old, new)
    return text


_BUILT: dict[str, Path] = {}


def run(*cmd):
    subprocess.run([str(c) for c in cmd], check=True)


def _drivers(d: Path) -> list[Path]:
    """The two maps' drv_nv.c + the fork's override: old (512 KB, renamed old_*) and new (1 MB)."""
    objs = d / "drv.ok"
    old, new = d / "old_r.o", d / "new.o"
    if objs.exists():
        return [old, new]
    (d / "proj" / "drivers").mkdir(parents=True, exist_ok=True)
    (d / "drv_nv.c.orig").write_bytes(DRV_NV_C.read_bytes().replace(b"\r", b""))
    with DRV_NV_PATCH.open("rb") as p, (d / "proj" / "drivers" / "drv_nv.c").open("wb") as out:
        subprocess.run(["patch", "-s", "-o", "-", str(d / "drv_nv.c.orig")], stdin=p, stdout=out,
                       check=True)
    (d / "proj" / "tl_common.h").write_text(SHIM)
    inc = ["-I", d / "proj", "-I", d, "-I", SDK.resolve(), "-I", SRC]
    fork = ["-DSECONDARY_MCU_IMAGE", "-DDIMMER_SCENES"]       # the ZDMS16-2's override
    for name, flags in (("old", []), ("new", ["-DFLASH_CAP_SIZE_1M=1"])):
        run("cc", "-O1", "-fPIC", "-w", *flags, "-Dnv_resetToFactoryNew=nv_resetToFactoryNew__sdk",
            *inc, "-c", d / "proj" / "drivers" / "drv_nv.c", "-o", d / f"{name}_drv.o")
        run("cc", "-O1", "-fPIC", "-w", *flags, *fork, *inc, "-c", FORK_DRV_NV,
            "-o", d / f"{name}_fork.o")
        run("ld", "-r", d / f"{name}_drv.o", d / f"{name}_fork.o", "-o", d / f"{name}.o")
    nm = subprocess.run(["nm", str(d / "old.o")], check=True, capture_output=True, text=True).stdout
    syms = sorted({line.split()[2] for line in nm.splitlines()
                   if len(line.split()) == 3 and line.split()[1] in "TDBCR"})
    syms += ["telink_zigbee_network_left", "telink_zigbee_nv_reset"]
    (d / "old.syms").write_text("".join(f"{s} old_{s}\n" for s in syms))
    run("objcopy", f"--redefine-syms={d / 'old.syms'}", d / "old.o", old)
    objs.write_text("")
    return [old, new]


def build(d: Path, transition: bool = True, debug: bool = False, take: bool = False,
          mutations: dict | None = None) -> ctypes.CDLL:
    """The harness library of a variant, in d (the drivers built once per d)."""
    mutations = mutations or {}
    key = hashlib.sha1(repr((transition, debug, take, sorted(
        (k, tuple(v)) for k, v in mutations.items()))).encode()).hexdigest()[:12]
    if key in _BUILT and _BUILT[key].exists():
        return load(_BUILT[key], transition, debug, take)
    drivers = _drivers(d)
    v = d / key
    v.mkdir(exist_ok=True)
    defs = ["-DFLASH_CAP_SIZE_1M=1", "-DNV_MAP_1M", f"-DTRANSITION_BUILD={int(transition)}"]
    defs += ["-DNVMIG_FROM_512K"] if transition else []
    defs += ["-DMCU_FLASHER_DUMP"] if debug else []
    inc = ["-I", d / "proj", "-I", SDK.resolve(), "-I", SRC / "telink", "-I", SRC]
    (v / "nv_map.c").write_text(mutate(nv_map_source(NV_MAP_C.read_text()),
                                       mutations.get("nv_map.c", [])))
    sources = [v / "nv_map.c"]
    if transition:
        (v / "nv_migrate.c").write_text(mutate(NV_MIGRATE_C.read_text(),
                                               mutations.get("nv_migrate.c", [])))
        sources.append(v / "nv_migrate.c")
    if mutations.get("nv_map_log.h"):
        (v / "zigbee").mkdir(exist_ok=True)
        (v / "zigbee" / "nv_map_log.h").write_text(mutate(NV_MAP_LOG_H.read_text(),
                                                          mutations["nv_map_log.h"]))
        inc = ["-I", v] + inc
    objs = []
    for s in sources + [HARNESS_C]:
        o = v / (Path(s).stem + ".o")
        run("cc", "-O1", "-g", "-fPIC", "-Wall", "-Werror", "-Wno-unused-function", *defs, *inc,
            "-c", s, "-o", o)
        objs.append(o)
    if take:
        (v / "take.c").write_text(take_source())
        run("cc", "-O1", "-g", "-fPIC", "-Wall", "-Werror", "-Wno-unused-function", *defs,
            *(["-DMCU_FLASHER_DUMP"] if debug else []), *inc, "-c", v / "take.c", "-o", v / "take.o")
        objs += [v / "take.o"]
        for s in ("stock_nv.c",):
            run("cc", "-O1", "-fPIC", "-Wall", "-Werror", *(["-DMCU_FLASHER_DUMP"] if debug else []),
                "-I", SRC, "-c", SRC / "zigbee" / s, "-o", v / "stock_nv.o")
        objs += [v / "stock_nv.o"]
    run("cc", "-O1", "-fPIC", "-I", SRC, "-c", SRC / "zigbee" / "crc32_nibble.c", "-o",
        v / "crc.o")
    so = v / "rig.so"
    run("cc", "-shared", *objs, *drivers, v / "crc.o", "-o", so)
    _BUILT[key] = so
    return load(so, transition, debug, take)


class Diag(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("len", ctypes.c_uint8), ("format", ctypes.c_uint8), ("result", ctypes.c_uint8),
                ("done", ctypes.c_uint8), ("attempts", ctypes.c_uint8),
                ("modules", ctypes.c_uint8), ("copied", ctypes.c_uint16),
                ("bad", ctypes.c_uint8), ("flags", ctypes.c_uint8), ("steps", ctypes.c_uint16)]


class LogState(ctypes.Structure):
    _fields_ = [("next", ctypes.c_uint32), ("done", ctypes.c_uint8), ("clean", ctypes.c_uint8),
                ("attempts", ctypes.c_uint8), ("fc_parts", ctypes.c_uint8),
                ("fault", ctypes.c_uint16), ("fc_ok", ctypes.c_uint8), ("fc", ctypes.c_uint32),
                ("fc_acc", ctypes.c_uint32)]


def load(so: Path, transition: bool, debug: bool, take: bool) -> ctypes.CDLL:
    lib = ctypes.CDLL(str(so))
    lib.h_flash.restype = ctypes.POINTER(ctypes.c_uint8 * FLASH)
    lib.h_diag.restype = ctypes.POINTER(Diag)
    lib.h_log.restype = ctypes.POINTER(LogState)
    lib.h_boot_at.argtypes = [ctypes.c_uint32]
    lib.h_mid.argtypes = [ctypes.c_uint32]
    lib.h_ram_fc.argtypes = [ctypes.c_uint32]
    lib.h_cut.argtypes = [ctypes.c_long, ctypes.c_int]
    lib.h_ops_now.restype = ctypes.c_long
    lib.h_boot_until_done.argtypes = [ctypes.c_int, ctypes.c_long]
    lib.h_old_fc_save.argtypes = [ctypes.c_uint32]
    lib.h_fc_save.argtypes = [ctypes.c_uint32]
    lib.h_srand.argtypes = [ctypes.c_uint]
    lib.h_bad.argtypes = [ctypes.c_uint32]
    lib.h_drop.argtypes = [ctypes.c_uint32, ctypes.c_int]
    lib.h_decay.argtypes = [ctypes.c_uint32, ctypes.c_uint8, ctypes.c_long]
    lib.h_watch.argtypes = [ctypes.c_uint32]
    lib.h_watch_op.restype = ctypes.c_long
    lib.h_rand.restype = ctypes.c_uint
    lib.transition, lib.debug, lib.take = transition, debug, take
    if take:
        lib.h_take.restype = ctypes.POINTER(TakeDiag)
        lib.h_take_sizes.argtypes = [ctypes.c_int]
    if transition and debug:
        lib.nvmap_rearm.argtypes = [ctypes.c_uint16]
        lib.nvmap_rearm.restype = ctypes.c_uint8
    return lib


# --- the W4c take on the same flash (as tests/stock_nv_take_host.py, over the real 1 MB NV) ----

class TakeDiag(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("len", ctypes.c_uint8), ("format", ctypes.c_uint8), ("result", ctypes.c_uint8),
                ("flash_cap", ctypes.c_uint8), ("area", ctypes.c_uint8), ("found", ctypes.c_uint8),
                ("on_network", ctypes.c_uint8), ("channel", ctypes.c_uint8),
                ("pan_id", ctypes.c_uint16), ("nwk_addr", ctypes.c_uint16),
                ("ext_pan_id", ctypes.c_uint8 * 8)]


def take_source() -> str:
    import stock_nv_take_host as t
    text = NETWORK_C.read_text()
    first = "\n".join(function_text(text, n) for n in t.TAKE_FUNCTIONS[:-1])
    debug = "#ifdef MCU_FLASHER_DUMP\n" + "\n".join(
        function_text(text, n) for n in t.DEBUG_FUNCTIONS) + "\n#endif\n"
    last = function_text(text, t.TAKE_FUNCTIONS[-1])
    return TAKE_GLUE.replace("TAKE_TYPES", t.TAKE_TYPES).replace(
        "TAKE_SOURCE", "\n".join([t.log_vars_block(text), first, debug, last]))


TAKE_GLUE = r"""
#include "tl_common.h"
#include "zigbee/stock_nv.h"
TAKE_TYPES
void flash_write_page(u32 addr, u32 len, u8 *buf);
static u32 millis;
static int reboots;
u32  hal_millis(void) { return millis; }
void schedule_reboot(u32 ms) { (void)ms; reboots++; }
#ifdef MCU_FLASHER_DUMP
static void stock_nv_log(uint8_t kind, uint8_t a, uint8_t b);
/* the debug wipe's world (stock_nv_wipe schedules stock_nv_wipe_restart, which saves the stack's
 * outgoing NWK frame counter and ends in reset.c's reboot_handler): stand-ins; the task is
 * never run here (tests/stock_nv_take_host.py runs the wipe) */
#define HAL_STUB
#include "hal/tasks.h"
static struct { u32 outgoingFrameCounter; } ss_ib;
void hal_tasks_schedule(hal_task_t *t, uint32_t delay_ms) { (void)t; (void)delay_ms; }
void reboot_handler(void *arg) { (void)arg; reboots++; }
#else
#define stock_nv_log(kind, a, b) ((void)0)
#endif

TAKE_SOURCE

stock_nv_diag_t *h_take(void) {
    memset(&g_stock_nv_diag.result, 0, sizeof(g_stock_nv_diag) - 2);
    stock_nv_take_network();
    return &g_stock_nv_diag;
}
int h_take_sizes(int which) { return which == 0 ? sizeof(zb_info_t) : which == 1 ?
                              sizeof(ss_info_base_t) : sizeof(ss_dev_pair_set_t); }
"""


# --- what the old firmware holds --------------------------------------------------------------

# (module, item id, multi, payload bytes): the stack's items and every app item of the ZDMS16-2
# (src/device_config/nvm_items.h; 67/68 and 73 are the TS110E's), sizes like theirs.
STACK_ITEMS = [
    (0, 1, 0, 192),            # ZB_INFO
    (1, 2, 1, 12),             # address map: neighbours (multi)
    (1, 3, 1, 10),             # address map: bind addresses (multi)
    (1, 11, 1, 6),             # end-device timeouts (multi)
    (2, 4, 0, 81),             # the security record (SSIB)
    (2, 5, 0, 224),            # group table
    (2, 0x80, 0, 180),         # binding table
    (3, 0x20, 0, 120),         # reporting
    (5, 9, 0, 60),             # OTA: server information (not copied)
    (7, 8, 1, 36),             # key pairs (multi; the take's trust centre pair a single)
]
APP_SIZES = {1: 1, 2: 76, 3: 1, **{i: 8 for i in range(4, 9)}, **{i: 4 for i in range(9, 17)},
             **{i: 6 for i in range(17, 20)}, 32: 1, 33: 1, 34: 6, 35: 40, 36: 40, 37: 4,
             **{i: 2 for i in range(38, 42)}, **{i: 1 for i in range(42, 54)},
             **{i: 2 for i in range(54, 58)}, 58: 4, 59: 1, 60: 128,
             **{i: 3 for i in range(61, 65)}, 65: 1, 66: 24, **{i: 3 for i in range(69, 73)}}
APP_ITEMS = [(6, i, 0, n) for i, n in sorted(APP_SIZES.items())]
ITEMS = STACK_ITEMS + APP_ITEMS
# what the readers are asked: every item; the key pair also as the single (the take's) read
READ_ITEMS = ITEMS + [(7, 8, 0, 36)]


def item_table(items) -> bytes:
    return b"".join(bytes([m, i, multi, n & 0xFF, n >> 8]) for m, i, multi, n in items)


def payload(rnd: random.Random, n: int) -> bytes:
    return bytes(rnd.randrange(256) for _ in range(n))


class Rig:
    """One variant's library and its flash."""

    def __init__(self, lib):
        self.lib = lib
        self.flash = lib.h_flash().contents
        self.read_items = READ_ITEMS
        self._table = item_table(self.read_items)
        self._out = ctypes.create_string_buffer(1 << 20)

    # flash
    def blank(self):
        """A chip with nothing of ours on it: blank but for its calibration and MAC."""
        ctypes.memset(self.flash, 0xFF, FLASH)
        self.put(CALIBRATION, CALIBRATION_BYTES)
        self.put(MAC, MAC_BYTES)
        self.lib.h_boot_at(0x40000)
        self.lib.h_faults_off()
        self.lib.h_zero()

    def image(self) -> bytes:
        return bytes(self.flash)

    def restore(self, img: bytes):
        ctypes.memmove(self.flash, img, FLASH)
        self.lib.h_zero()

    def put(self, at: int, data: bytes):
        ctypes.memmove(ctypes.byref(self.flash, at), data, len(data))

    def get(self, at: int, n: int) -> bytes:
        return bytes(self.flash[at:at + n])

    def blank_at(self, at: int, n: int) -> bool:
        return self.get(at, n) == b"\xff" * n

    def running(self, slot: int, size: int = 0x30000, fill: int = 0x11):
        """The running image (the transition build) in a slot: its bytes and its size word."""
        self.lib.h_boot_at(slot)
        if slot in (0, 0x40000):
            self.put(slot, bytes([fill]) * size)
            self.put(slot + 0x18, struct.pack("<I", size))

    # the start-up
    def boot(self) -> int:
        return self.lib.h_boot()

    def boot_until_done(self, max_boots: int = 12, second: int = 0) -> int:
        return self.lib.h_boot_until_done(max_boots, second)

    def diag(self) -> dict:
        d = self.lib.h_diag().contents
        return {f: getattr(d, f) for f, _ in Diag._fields_}

    def counters(self) -> dict:
        out = (ctypes.c_long * 8)()
        self.lib.h_counters(out)
        return dict(zip(("ops", "writes", "erases", "old_reads", "violations", "wd_starts",
                         "wd_stops", "halts"), out))

    def ops_of_a_run(self) -> int:
        """The flash ops of one uncut start-up from the current flash (the flash is changed)."""
        self.lib.h_cut(1 << 40, 0)
        assert self.boot() == 0
        n = self.lib.h_ops_now()
        self.lib.h_cut(0, 0)
        return n

    def log(self) -> dict:
        return log_state(self.flash, self.lib.debug)

    # the old firmware
    def old_write(self, single: int, m: int, i: int, data: bytes) -> int:
        return self.lib.h_old_write(single, m, i, len(data), data)

    def old_fc(self, v: int) -> int:
        return self.lib.h_old_fc_save(v & 0xFFFFFFFF)

    def write(self, single: int, m: int, i: int, data: bytes) -> int:
        return self.lib.h_write(single, m, i, len(data), data)

    # the readers
    def digest(self, old: bool, items=None) -> bytes:
        table = self._table if items is None else item_table(items)
        n = self.lib.h_digest(int(old), table, len(table) // 5, self._out, len(self._out))
        assert n >= 0
        return self._out.raw[:n]

    def contents(self, old: bool, items=None) -> dict:
        """Per item: the single's payload (or None) / the multi list, as the readers get them."""
        items = self.read_items if items is None else items
        raw, at, out = self.digest(old, items), 0, {}
        for m, i, multi, n in items:
            count = raw[at] | raw[at + 1] << 8
            data = [raw[at + 2 + k * n:at + 2 + (k + 1) * n] for k in range(count)]
            at += 2 + count * n
            out[(m, i, multi)] = data if multi else (data[0] if data else None)
        return out

    def read(self, old: bool, m: int, i: int, n: int) -> bytes | None:
        buf = ctypes.create_string_buffer(n)
        return buf.raw if self.lib.h_read(int(old), m, i, n, buf) else None

    def read_list(self, old: bool, m: int, i: int, n: int) -> list[bytes]:
        buf = ctypes.create_string_buffer(n * 400)
        k = self.lib.h_read_list(int(old), m, i, n, buf, 400)
        return [buf.raw[j * n:(j + 1) * n] for j in range(k)]

    def fc(self, old: bool) -> int | None:
        v = ctypes.c_uint32()
        return v.value if self.lib.h_fc(int(old), ctypes.byref(v)) else None


def old_life(rig: Rig, rnd: random.Random, steps: int, fc: list[int], items=ITEMS,
             delete_every: int = 4) -> None:
    """The old firmware's NV traffic: items written (the stack's multi entries also removed),
    the counter saved now and then (fc[0] the last one)."""
    for _ in range(steps):
        m, i, multi, n = items[rnd.randrange(len(items))]
        if multi and rnd.randrange(delete_every) == 0:
            rig.lib.h_old_delete(m, i, rnd.randrange(1 << 16))
        else:
            rig.old_write(0 if multi else 1, m, i, payload(rnd, n))
        if rnd.randrange(3) == 0:
            fc[0] += 1024 + rnd.randrange(3)
            rig.old_fc(fc[0])


def old_unit(rig: Rig, seed: int, slot: int = 0x40000, tc: str = "first", pairs: int = 70,
             neighbours: int = 70, steps: int = 1500, cut: bool = True, remnants: bool = True,
             pending: bool = False, tuya_flag: bool = False, fc_gone: bool = False,
             fc: int | None = None) -> None:
    """A unit on the 512 KB-map firmware, as the transition build finds it: its NV after a life
    (key pairs and neighbours past a sector's index, a power cut in it: torn entries, duplicates),
    the running transition image in `slot`, stock OTA remnants in the new area (a converted unit).
    tc: where the take's single trust centre pair sits among the stack's multi pairs."""
    rnd = random.Random(seed)
    rig.blank()
    rig.lib.h_srand(seed)
    if remnants:
        rig.put(NEW_NV, payload(rnd, NEW_NV_END - NEW_NV))
    rig.running(slot)
    f = [0x10000001 + seed * 4096 if fc is None else fc]
    rig.old_fc(f[0])
    tc_pair = b"\x11" * 8 + payload(rnd, 28)
    split = {"first": 0, "between": pairs // 2, "last": pairs}[tc]
    for k in range(pairs + 1):
        if k == split:
            rig.old_write(1, 7, 8, tc_pair)
        if k < pairs:
            rig.old_write(0, 7, 8, bytes([k]) * 8 + payload(rnd, 28))
    for k in range(neighbours):
        rig.old_write(0, 1, 2, payload(rnd, 12))
    for m, i, multi, n in ITEMS:
        if not multi:
            rig.old_write(1, m, i, payload(rnd, n))
    old_life(rig, rnd, steps, f)
    if cut:
        rig.lib.h_cut(50 + seed % 200, 1)
        old_life(rig, rnd, 400, f)
        rig.lib.h_cut(0, 0)
        old_life(rig, rnd, 300, f)
    if fc_gone:
        rig.put(0x3C000, b"\xff" * 0x2000)
    if pending:
        rig.put(OLD_RST, b"\x5a")
    if tuya_flag:
        rig.put(NEW_RST, b"\x5a")
    rig.lib.h_zero()


def expected(rig: Rig) -> tuple[dict, int | None, bytes]:
    """What the old firmware reads (on a copy: its readers change the flash), and the image."""
    img = rig.image()
    content, fc = rig.contents(True), rig.fc(True)
    rig.restore(img)
    return content, fc, img


def without_ota(content: dict) -> dict:
    """The new map's readers find no OTA state (module 5 is not copied)."""
    return {k: ([] if k[2] else None) if k[0] == 5 else v for k, v in content.items()}


def build_log(d: Path) -> ctypes.CDLL:
    """nv_map_log.h alone (no SDK): the record codec and the fold."""
    (d / "log.c").write_text(
        '#include "zigbee/nv_map_log.h"\n'
        "uint8_t h_tag(uint32_t w, uint16_t *p) { return nvmap_rec_tag(w, p); }\n"
        "uint32_t h_rec(uint8_t tag, uint16_t p) { return NVMAP_REC(tag, p); }\n"
        "uint8_t h_fold(nvmap_state_t *s, uint32_t w, uint8_t debug) {\n"
        "    return nvmap_fold(s, w, debug);\n}\n"
        "uint32_t h_fc_value(uint32_t n, uint32_t prev, uint32_t last) {\n"
        "    return nvmap_fc_value(n, prev, last);\n}\n"
        "uint32_t h_geo(uint8_t old, uint8_t m, uint8_t what) {\n"
        "    return what == 0 ? nvmap_mod_base(old, m) : what == 1 ? nvmap_sect_bytes(old, m)\n"
        "                     : nvmap_info_bytes(old, m);\n}\n"
        "uint32_t h_torn(uint32_t w) {   /* torn variants (zero bits left set) that decode */\n"
        "    uint32_t n = 0;\n    uint16_t p;\n"
        "    for (uint32_t s = ~w; s; s = (s - 1) & ~w) {\n"
        "        n += nvmap_rec_tag(w | s, &p) != 0;\n    }\n    return n;\n}\n"
        "nvmap_diag_t g_nvmap_diag;\n"
        "unsigned h_diag_size(void) { return sizeof(nvmap_diag_t); }\n")
    so = d / "log.so"
    run("cc", "-shared", "-fPIC", "-Wall", "-Werror", "-Wextra", "-Wno-unused-parameter",
        "-I", SRC, d / "log.c", "-o", so)
    lib = ctypes.CDLL(str(so))
    lib.h_tag.argtypes = [ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint16)]
    lib.h_tag.restype = ctypes.c_uint8
    lib.h_rec.argtypes = [ctypes.c_uint8, ctypes.c_uint16]
    lib.h_rec.restype = ctypes.c_uint32
    lib.h_fold.argtypes = [ctypes.POINTER(LogState), ctypes.c_uint32, ctypes.c_uint8]
    lib.h_fold.restype = ctypes.c_uint8
    lib.h_fc_value.argtypes = [ctypes.c_uint32] * 3
    lib.h_fc_value.restype = ctypes.c_uint32
    lib.h_geo.argtypes = [ctypes.c_uint8] * 3
    lib.h_geo.restype = ctypes.c_uint32
    lib.h_torn.argtypes = [ctypes.c_uint32]
    lib.h_torn.restype = ctypes.c_uint32
    return lib
