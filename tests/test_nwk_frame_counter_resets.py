"""The outgoing NWK frame counter over every path that empties the network NV or restarts the
module: the stack's own leave (a reset by the module button, the wall switch presses or the MCU,
the coordinator's remove), a reset of a factory-new unit, reset_all() (its leave never goes out),
the restarts on a network (an OTA's end, a config write, a stack exception, a power cut) and the
debug builds' wipes of Basic 0xff58 (0xA5..0xA8, MCU_FLASHER_DUMP), with power cuts at every
flash operation in them, and the periodic save they all rest on.

The counter is what the module's routers check every NWK frame against: a counter at or below
the last one seen from a neighbour is a replay and the frame is dropped. So after every one of
these the counter must be above every counter already sent. How the SDK keeps it:
- RAM's counter goes 1 on with every frame secured (ss_nwkSecureFrame), and is saved by the
  periodic save at the end of each main loop pass (tl_zbTaskProcedure's zdo_ssInfoUpdate) in
  its own NV module, which nv_resetToFactoryNew() keeps;
- every start-up loads the last saved one (ss_zdoInit), factory new or not; a start-up on a
  network adds 1024 and saves that (bdb_outgoingFrameCountUpdate). A factory-new start-up adds
  nothing. The load takes a last entry more than 1024 above the one before it for a bad write
  and goes back to that one + 1024; two equal entries it takes as they are;
- so the counters sent must stay within 1024 of the last save, and whatever empties the network
  NV must save RAM's counter first (no more than 1024 above the last save, or twice) and send
  nothing after: the stack's own leave does (zdo_selfLeaveProcessCb saves it before its
  nv_resetToFactoryNew; the bench: the first frame seen after a reset came at the leave's
  counter + 1, after a remove at + 4). The debug wipe did not (the bench: back to the last
  periodic save, below counters already sent, after a 0xA5) and now does it, twice;
- the library's periodic save looks for a counter exactly on a multiple of 1024 (it goes 1 on
  and is saved), but a pass can secure more than one frame (an APS data request and a forward
  from tl_zbNwkTaskProc, timers' frames): a pass that goes over the multiple skipped that
  block's save, and the restarts and the leave then came up below counters already sent. The
  image's own (zigbee_network.c __wrap_zdo_ssInfoUpdate, ld --wrap) saves once the counter is
  1024 - 16 above its last save, twice.

Here the SDK's own NV driver (drv_nv.c with the image's patch, as tests/test_nwk_frame_counter.py
builds it) and the image's nv_resetToFactoryNew (patch_sdk/drv_nv.c) run over a RAM flash, with
the code under test cut out of zigbee_network.c: the floor, the periodic save and the debug wipe
(built as in a debug build). Every test of the rig runs on both flash maps, each built as its
boards build it (MAPS): the 1 MB map of every ZDMS16-2 build, both steps (FLASH_CAP_SIZE_1M: the
counter's module at 0x88000, the SDK's factory-reset flag at 0xFC000), and the 512 KB map of
the TS110E and every other board (0x3C000, 0x79000). `Stack` plays the library's part
(libzb_router 3.7.2.0, the offsets below are its functions'), with 1 to 3 frames a main loop
pass, on the image's periodic save or the library's own. A power cut is a jump out of any flash
write or erase; the start-up after it runs from what the flash holds."""
import ctypes
import random
import re
import subprocess
from pathlib import Path

import pytest
from test_nwk_frame_counter import DRV_NV_C, DRV_NV_PATCH, FLOOR, SDK, SHIM, THRES, function_text
from test_tclk_check import ZDMS16_2_BUILDS, make_vars

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
NETWORK_C = SRC / "telink" / "hal" / "zigbee_network.c"
NV_OVERRIDE_C = SRC / "telink" / "patch_sdk" / "drv_nv.c"
M = 0xFFFFFFFF
WIPE_MS = 500
KINDS = {0: "0xA5", 1: "0xA6 (+ the SDK's flag)", 2: "0xA7 (forced)", 3: "0xA8 (forced + flag)"}

HARNESS = r"""
#include <setjmp.h>
#include <stdlib.h>
#include "tl_common.h"
#define HAL_STUB
#include "hal/tasks.h"
#include "zigbee/stock_nv.h"

/* the map's flash (NOR: a write only clears bits), 1 MB with the SDK's 1 MB map, 512 KB without; a
 * power cut before the flash operation that would make the budget negative: a jump back to h_run */
#if FLASH_CAP_SIZE_1M
static u8      flash[0x100000];
#else
static u8      flash[0x80000];
#endif
static int     cut_budget = -1, ops;
static jmp_buf cut_at;
static void flash_op(void) {
    if (cut_budget == 0) {
        longjmp(cut_at, 1);
    }
    if (cut_budget > 0) {
        cut_budget--;
    }
    ops++;
}
void flash_write(u32 addr, u32 len, u8 *buf) {
    flash_op();
    for (u32 i = 0; i < len; i++) {
        flash[addr + i] &= buf[i];
    }
}
bool flash_writeWithCheck(u32 addr, u32 len, u8 *buf) {
    flash_write(addr, len, buf);
    return memcmp(flash + addr, buf, len) == 0;
}
void flash_read(u32 addr, u32 len, u8 *buf) { memcpy(buf, flash + addr, len); }
void flash_erase(u32 addr) { flash_op(); memset(flash + (addr & ~0xFFFu), 0xFF, 4096); }
void flash_write_page(u32 addr, u32 len, u8 *buf) { flash_write(addr, len, buf); }
u8 *ev_buf_allocate(u16 size) { return malloc(size); }
int ev_buf_free(u8 *buf) { free(buf); return 0; }

/* the stack's security record: the counter only; what the periodic save looks at besides */
static struct { u32 outgoingFrameCounter; } ss_ib;
static struct { u8 nodeIsOnANetwork; } g_bdbAttrs;
static struct { u8 state; } g_bdbCtx;
#define BDB_STATE_IDLE  0
#define BDB_STATE_GET() g_bdbCtx.state

/* patch_sdk/drv_nv.c's hooks in a ZDMS16-2 or TS110E build (LEAVE_RESTART, DIMMER_SCENES): no flash */
void telink_zigbee_nv_reset(void) {}
void telink_zigbee_network_left(void) {}

/* the wipe's task and the restart it ends in (reset.c's reboot_handler), recorded */
static hal_task_t *task;
static u32         task_ms;
static int         reboots;
void hal_tasks_schedule(hal_task_t *t, uint32_t delay_ms) { task = t; task_ms = delay_ms; }
void reboot_handler(void *arg) { reboots++; }
#define stock_nv_log(kind, a, b) ((void)0)

NETWORK_SOURCE

/* The library's own periodic save (libzb_router 3.7.2.0 zdo_ssInfoUpdate +0x00..0x48), which the
 * image's __wrap_zdo_ssInfoUpdate replaces: a counter exactly on a multiple of 1024 goes 1 on and
 * is saved, once. */
static void library_ssInfoUpdate(void) {
    if ((ss_ib.outgoingFrameCounter & 0x3FFu) == 0 && g_bdbAttrs.nodeIsOnANetwork &&
        BDB_STATE_GET() == BDB_STATE_IDLE) {
        ss_ib.outgoingFrameCounter++;
        nv_nwkFrameCountSaveToFlash(ss_ib.outgoingFrameCounter);
    }
}

static int library_save;      /* 1: the library's periodic save, 0: the image's */
static u32 last_sent;

/* The end of a main loop pass: tl_zbTaskProcedure's call of zdo_ssInfoUpdate. */
static void pass_end(void) {
    if (library_save) {
        library_ssInfoUpdate();
    } else {
        __wrap_zdo_ssInfoUpdate();
    }
}

/* `frames` secured (ss_nwkSecureFrame: the counter, then RAM's 1 on), `per_pass` of them in each
 * main loop pass, the passes before them (with none) and each one ended by the periodic save;
 * returns the last counter sent. */
u32 h_send(u32 frames, u32 per_pass) {
    if (frames) {
        pass_end();
    }
    while (frames) {
        u32 n = frames < per_pass ? frames : per_pass;

        frames -= n;
        while (n--) {
            last_sent = ss_ib.outgoingFrameCounter++;
        }
        pass_end();
    }
    return last_sent;
}
void h_library_save(int on) { library_save = on; }
void h_on_network_set(int on) { g_bdbAttrs.nodeIsOnANetwork = (u8)on; }
void h_bdb_idle(int idle) { g_bdbCtx.state = idle ? BDB_STATE_IDLE : 1; }

static u8 info[192];          /* the network information (NV_ITEM_ZB_INFO), made up */

void h_blank(void) {
    memset(flash, 0xFF, sizeof(flash));
    task = NULL;
    reboots = ops = 0;
    cut_budget = -1;
    ss_ib.outgoingFrameCounter = 0;
    s_nwk_frame_counter_saved = 0;
    g_bdbAttrs.nodeIsOnANetwork = 0;
    g_bdbCtx.state = BDB_STATE_IDLE;
}
u32  h_counter(void) { return ss_ib.outgoingFrameCounter; }
void h_counter_set(u32 c) { ss_ib.outgoingFrameCounter = c; }
int  h_load(u32 *value) { return nv_nwkFrameCountFromFlash(value) == NV_SUCC; }
void h_floor(void) { nwk_frame_counter_apply_floor(); }
int  h_rst_flag(void) { return nv_facrotyNewRstFlagCheck(); }
int  h_on_network(void) {
    return nv_flashReadNew(1, NV_MODULE_ZB_INFO, NV_ITEM_ZB_INFO, sizeof(info), info) == NV_SUCC;
}
void h_wipe_write(int kind) { stock_nv_wipe((u8)kind); }
int  h_task_ms(void) { return task ? (int)task_ms : -1; }
void h_restart(void) { task = NULL; s_nwk_frame_counter_saved = 0; }   /* RAM starts over */
int  h_reboots(void) { return reboots; }
int  h_ops(void) { return ops; }
/* where the map puts the counter's module and the SDK's factory-reset flag, and a byte of flash */
u32  h_fc_module_at(void) { return MODULE_SECT_START(NV_MODULE_NWK_FRAME_COUNT, 0); }
u32  h_rst_flag_at(void) { return CFG_FACTORY_RST_CNT; }
u32  h_flash_size(void) { return sizeof(flash); }
const u8 *h_flash(void) { return flash; }

/* What the stack (or the wipe's task) does to the flash, with a power cut after `budget` flash
 * operations (-1: none); 1 if the power went. */
enum { RUN_WIPE_TASK, RUN_LEAVE, RUN_NV_RESET, RUN_JOIN_SAVE, RUN_SAVE };
int h_run(int what, u32 arg, int budget) {
    ops = 0;
    cut_budget = budget;
    if (setjmp(cut_at)) {
        cut_budget = -1;
        return 1;
    }
    switch (what) {
    case RUN_WIPE_TASK: {
        hal_task_t *t = task;
        task = NULL;
        if (t) {
            t->handler(t->arg);
        }
        break;
    }
    case RUN_LEAVE:          /* zdo_selfLeaveProcessCb +0x38..0x52, rejoin 0 */
        nv_nwkFrameCountSaveToFlash(ss_ib.outgoingFrameCounter);
        nv_resetToFactoryNew();
        break;
    case RUN_NV_RESET:       /* zb_factoryReset +0x2e (factory new), zb_init +0x4c (the flag) */
        nv_resetToFactoryNew();
        break;
    case RUN_JOIN_SAVE:      /* bdb_commissioningInfoSave, bdb.c:184-196 (the counter first) */
        nv_nwkFrameCountSaveToFlash(ss_ib.outgoingFrameCounter);
        memset(info, 0x11, sizeof(info));
        nv_flashWriteNew(1, NV_MODULE_ZB_INFO, NV_ITEM_ZB_INFO, sizeof(info), info);
        break;
    case RUN_SAVE:
        nv_nwkFrameCountSaveToFlash(arg);
        break;
    }
    cut_budget = -1;
    return 0;
}
"""
RUN_WIPE_TASK, RUN_LEAVE, RUN_NV_RESET, RUN_JOIN_SAVE, RUN_SAVE = range(5)


# The flash maps the rig is built for, each with the defines of a debug build of its boards
# (src/telink/Makefile DEVICE_DEFS, MCU_DUMP=1; FLASH_MAP=1M adds FLASH_CAP_SIZE_1M, which the
# SDK's drv_nv.h reads, and NV_MAP_1M): (flash size, the counter's module, the factory-reset flag).
MAPS = {
    "1m-zdms16_2": {"defs": ["-DFLASH_CAP_SIZE_1M=1", "-DNV_MAP_1M", "-DSECONDARY_MCU_IMAGE",
                             "-DDIMMER_ONLY", "-DDIMMER_SCENES", "-DMCU_FLASHER_DUMP"],
                    "flash": 0x100000, "zb_info": 0x80000, "counter": 0x88000, "rst_flag": 0xFC000},
    "512k-ts110e": {"defs": ["-DHK_DIMMER", "-DDIMMER_ONLY", "-DDIMMER_SCENES", "-DMCU_FLASHER_DUMP"],
                    "flash": 0x80000, "zb_info": 0x34000, "counter": 0x3C000, "rst_flag": 0x79000},
}


@pytest.fixture(scope="module", params=sorted(MAPS))
def lib(tmp_path_factory, request):
    if not DRV_NV_C.is_file():
        pytest.skip("no SDK checkout at telink_tools/sdk")
    d = tmp_path_factory.mktemp("fcr-" + request.param)
    (d / "drivers").mkdir()
    (d / "drv_nv.c.orig").write_bytes(DRV_NV_C.read_bytes().replace(b"\r", b""))
    with DRV_NV_PATCH.open("rb") as p, (d / "drivers" / "drv_nv.c").open("wb") as out:
        subprocess.run(["patch", "-s", "-o", "-", str(d / "drv_nv.c.orig")], stdin=p, stdout=out,
                       check=True)
    (d / "tl_common.h").write_text(SHIM)
    text = NETWORK_C.read_text()
    lines = [re.search(pattern, text, re.M).group(0) for pattern in (
        r"^#define NWK_FRAME_COUNTER_FLOOR\s+\S+$", r"^#define NWK_FRAME_COUNTER_SAVE_AT\s+.+$",
        r"^static u32 s_nwk_frame_counter_saved;$")]
    source = "\n".join(lines + [function_text(text, name) for name in (
        "nwk_frame_counter_apply_floor", "__wrap_zdo_ssInfoUpdate", "stock_nv_wipe_restart",
        "stock_nv_wipe")])
    (d / "harness.c").write_text(HARNESS.replace("NETWORK_SOURCE", source))
    inc = ["-I", str(d), "-I", str(SDK.resolve()), "-I", str(SRC)]
    build = MAPS[request.param]["defs"]
    objs = []
    # the SDK's driver with its nv_resetToFactoryNew renamed away and the image's override, as
    # sdk.mk and src/telink/Makefile build them (all three with the map's defines: sdk.mk
    # compiles drv_nv.c with DEVICE_DEFS too)
    for name, src, flags in (("sdk_nv", d / "drivers" / "drv_nv.c",
                              ["-w", "-Dnv_resetToFactoryNew=nv_resetToFactoryNew__sdk", *build]),
                             ("nv_override", NV_OVERRIDE_C, ["-Wall", "-Werror", *build]),
                             ("harness", d / "harness.c", ["-Wall", "-Werror", *build])):
        obj = d / (name + ".o")
        subprocess.run(["cc", "-O1", "-fPIC", *flags, *inc, "-c", str(src), "-o", str(obj)],
                       check=True)
        objs.append(str(obj))
    so = d / "fcr.so"
    subprocess.run(["cc", "-shared", *objs, str(SRC / "zigbee" / "crc32_nibble.c"),
                    "-I", str(SRC), "-fPIC", "-o", str(so)], check=True)
    lib = ctypes.CDLL(str(so))
    lib.h_counter.restype = ctypes.c_uint32
    lib.h_counter_set.argtypes = [ctypes.c_uint32]
    lib.h_load.argtypes = [ctypes.POINTER(ctypes.c_uint32)]
    lib.h_wipe_write.argtypes = [ctypes.c_int]
    lib.h_run.argtypes = [ctypes.c_int, ctypes.c_uint32, ctypes.c_int]
    lib.h_send.argtypes = [ctypes.c_uint32, ctypes.c_uint32]
    lib.h_send.restype = ctypes.c_uint32
    for f in (lib.h_fc_module_at, lib.h_rst_flag_at, lib.h_flash_size):
        f.restype = ctypes.c_uint32
    lib.h_flash.restype = ctypes.c_void_p
    lib.flash_map = request.param
    return lib


class Stack:
    """The library's part (libzb_router 3.7.2.0) in the counter's life, over the harness.

    `counter` is RAM's (the next value to send), `sent` the highest one sent; `joined` whether the
    stack in RAM is on a network (what the periodic save looks at): after a wipe it still is until
    the restart, though its NV is empty. `per_pass`: the frames secured in one main loop pass
    (more than one: tl_zbNwkTaskProc takes an APS data request and a MAC indication to forward in
    the same pass, ev_main's timers send too); `library`: the library's own periodic save (a
    counter exactly on a multiple of 1024 at the end of a pass) in place of the image's
    __wrap_zdo_ssInfoUpdate, as the bench unit and every image before it ran."""

    def __init__(self, lib, per_pass: int = 1, library: bool = False):
        self.lib = lib
        lib.h_blank()
        lib.h_library_save(int(library))
        self.per_pass, self.library = per_pass, library
        self.joined = False
        self.sent: int | None = None

    @property
    def joined(self) -> bool:
        return self._joined

    @joined.setter
    def joined(self, value: bool) -> None:
        self._joined = value
        self.lib.h_on_network_set(int(value))

    @property
    def counter(self) -> int:
        return self.lib.h_counter()

    @counter.setter
    def counter(self, value: int) -> None:
        self.lib.h_counter_set(value & M)

    def run(self, what: int, arg: int = 0, cut: int = -1) -> bool:
        """True if the power went in it (then the caller boots)."""
        return bool(self.lib.h_run(what, arg & M, cut))

    def load(self) -> int | None:
        v = ctypes.c_uint32()
        return v.value if self.lib.h_load(ctypes.byref(v)) else None

    def on_network(self) -> bool:
        return bool(self.lib.h_on_network())

    def seed(self, block_start: int) -> "Stack":
        """A unit that has run on a network up to the start of a block (its periodic saves 1024
        apart, the last one `block_start`, which is a multiple of 1024 + 1)."""
        assert block_start % THRES == 1
        for i in range(40, 0, -1):
            self.run(RUN_SAVE, block_start - THRES * i)
        self.counter = block_start
        self.run(RUN_JOIN_SAVE)
        self.joined = True
        self.sent = block_start - 1
        return self

    def boot(self, init_done: bool = True) -> int:
        """A power-up or a restart: RAM starts over."""
        self.lib.h_restart()
        if self.lib.h_rst_flag():                      # zb_init +0x02..0x4c: a reset cut short
            assert not self.run(RUN_NV_RESET)
        joined = self.on_network()
        loaded = self.load()                           # bdb_init -> ss_zdoInit (+0x22..0x90),
        c = 0 if loaded is None else loaded            # factory new or not
        if joined:                                     # bdb_outgoingFrameCountUpdate(1)
            c = (c + THRES) & M
            self.run(RUN_SAVE, c)
        self.counter = c
        self.lib.h_floor()                             # telink_zigbee_hal_bdb_init
        if joined and init_done:                       # bdb_task BDB_EVT_INIT_DONE, bdb.c:1094
            self.run(RUN_SAVE, self.counter)
        self.lib.h_bdb_idle(1)
        self.joined = joined
        return self.counter

    def send(self, frames: int) -> None:
        """Frames on the air (while the stack in RAM is on a network), `per_pass` in each main
        loop pass, the periodic save (tl_zbTaskProcedure's zdo_ssInfoUpdate) after each pass."""
        if frames and self.joined:
            self.sent = max(self.sent or 0, self.lib.h_send(frames, self.per_pass))

    def leave(self, cut: int = -1) -> bool:
        """The stack's own leave (a reset, the coordinator's remove): the leave goes out, then
        zdo_selfLeaveProcessCb saves RAM's counter and empties the NV; zb_reset() (+0x00..0x3e)
        clears the trust centre address in the record, not the counter. True if cut."""
        self.send(1)
        cut_short = self.run(RUN_LEAVE, cut=cut)
        self.joined = False
        return cut_short

    def factory_reset(self) -> None:
        """zb_factoryReset (+0x00..0x3a): on a network the leave, else the NV emptied."""
        if self.joined:
            self.leave()
        else:
            assert not self.run(RUN_NV_RESET)

    def join(self, frames: int = 5, cut: int = -1) -> bool:
        """Association, keys, announce (BDB commissioning: no periodic save), then
        bdb_commissioningInfoSave."""
        self.joined = True
        self.lib.h_bdb_idle(0)
        self.send(frames)
        self.lib.h_bdb_idle(1)
        return self.run(RUN_JOIN_SAVE, cut=cut)

    def wipe_write(self, kind: int) -> None:
        """The debug write of Basic 0xff58 (0xA5 + kind): its answer goes out after it."""
        self.lib.h_wipe_write(kind)
        self.send(1)

    def wipe_task(self, cut: int = -1) -> bool:
        """The wipe's task, 500 ms after the write. True if cut (no restart then)."""
        return self.run(RUN_WIPE_TASK, cut=cut)

    def stepped_back(self) -> bool:
        return self.sent is not None and self.counter <= self.sent

    def next_one(self) -> int:
        """The counter right after the last one sent (the library's periodic save takes a
        counter on a multiple of 1024 at the end of a pass 1 on)."""
        n = self.sent + 1
        return n + 1 if self.library and n % THRES == 0 else n


BLOCK = FLOOR + 1 + 100 * THRES          # the bench unit's last periodic save (268537857)
PER_PASS = [1, 2, 3]                     # frames secured in one main loop pass


@pytest.fixture(params=PER_PASS, ids=lambda n: f"{n}-a-pass")
def stack(lib, request):
    """The image's stack, with 1, 2 or 3 frames a main loop pass."""
    return Stack(lib, per_pass=request.param)


def written_sectors(lib) -> set[int]:
    m = MAPS[lib.flash_map]
    flash = ctypes.string_at(lib.h_flash(), m["flash"])
    return {at for at in range(0, m["flash"], 0x1000) if flash[at:at + 0x1000] != b"\xff" * 0x1000}


def test_each_build_of_the_rig_has_its_maps_layout(lib):
    """The SDK's own layout of the map (drv_nv.h, as the map's builds compile it): the counter's
    saves go to its module, the join's network information to the first module and nothing
    elsewhere; the wipe 0xA6 empties the network NV, keeps the counter's module and sets the
    map's factory-reset flag."""
    m = MAPS[lib.flash_map]
    assert (lib.h_flash_size(), lib.h_fc_module_at(), lib.h_rst_flag_at()) == \
        (m["flash"], m["counter"], m["rst_flag"])
    counter = {m["counter"], m["counter"] + 0x1000}
    s = Stack(lib).seed(BLOCK)
    s.boot()
    s.send(3000)
    got = written_sectors(lib)
    assert got & counter and m["zb_info"] in got
    assert got <= counter | {m["zb_info"], m["zb_info"] + 0x1000}, sorted(map(hex, got))
    s.wipe_write(1)
    assert not s.wipe_task() and lib.h_reboots() == 1
    flash = ctypes.string_at(lib.h_flash(), m["flash"])
    assert flash[m["rst_flag"]] == 0x00 and lib.h_rst_flag()
    got = written_sectors(lib)
    assert got & counter and got <= counter | {m["rst_flag"]}, sorted(map(hex, got))
    assert s.boot() == s.next_one() and not s.on_network()


# --- the stack's own leave (release) ---------------------------------------------------------

@pytest.mark.parametrize("frames", [0, 1, 67, 500, 1021, 1022, 1023, 3000])
def test_the_stacks_leave_goes_on_at_the_next_counter(stack, frames):
    """A reset (the module button, the wall switch presses, the MCU's request) or the
    coordinator's remove, then the restart (LEAVE_RESTART, factory new): the first counter after
    it is the next one after the leave's, as on the bench."""
    stack.seed(BLOCK).boot()
    stack.send(frames)
    stack.leave()
    assert stack.counter == stack.next_one()
    at_leave = stack.counter
    assert stack.boot() == at_leave and not stack.on_network()
    stack.join(36)
    assert not stack.stepped_back()
    assert stack.boot() > stack.sent                 # and on the network after it


def test_a_leave_in_place_goes_on_in_ram(stack):
    """Boards without the restart, and the debug hook 0xA3 (the leave in place): the stack goes
    on in RAM with the counter (zb_reset() keeps it) and joins again; a start-up after such a
    leave, before a join, takes the leave's save."""
    stack.seed(BLOCK).boot()
    stack.send(700)
    stack.leave()
    stack.join(36)
    assert not stack.stepped_back()
    stack.send(500)
    stack.leave()
    assert stack.boot() == stack.next_one()


@pytest.mark.parametrize("per_pass", PER_PASS)
@pytest.mark.parametrize("frames", [0, 400, 1022])
def test_a_power_cut_anywhere_in_the_leave(lib, frames, per_pass):
    """In the save or in the erases after it: the NV as it was (a start-up on the network) or
    the SDK's flag set (finished at the start-up: factory new, the counter saved)."""
    cut = 0
    while True:
        s = Stack(lib, per_pass).seed(BLOCK)
        s.boot()
        s.send(frames)
        cut_short = s.leave(cut=cut)
        s.boot()
        assert not s.stepped_back(), cut
        if not cut_short:
            assert s.counter == s.next_one() and not s.on_network()
            break
        cut += 1
    assert cut > 10                                  # the save and the erases, each cut


def test_a_factory_reset_off_the_network_keeps_the_counter(stack):
    """zb_factoryReset of a factory-new unit (and reset_all off the network): the NV emptied,
    nothing sent since the last save, the start-up loads it as it was."""
    stack.seed(BLOCK).boot()
    stack.send(300)
    stack.leave()
    stack.boot()
    before = stack.counter
    for _ in range(3):
        stack.factory_reset()
        assert stack.boot() == before


# --- restarts on a network (release) ---------------------------------------------------------

@pytest.mark.parametrize("frames", [0, 1, 500, 1022, 1023, 1024, 2500])
def test_a_restart_on_the_network_goes_to_the_next_block(stack, frames):
    """An OTA's end, a config write, a stack exception, a power cut, and reset_all() (it asks for
    the leave and restarts before it goes out: the network NV stays): the start-up adds 1024 to
    the block's save: past RAM's counter, at most one block on."""
    stack.seed(BLOCK).boot()
    stack.send(frames)
    ram, last = stack.counter, stack.load()
    assert ram - THRES < last <= ram
    assert stack.boot() == last + THRES and ram < stack.counter <= ram + THRES
    assert stack.on_network() and not stack.stepped_back()


@pytest.mark.parametrize("leave_first", [True, False])
@pytest.mark.parametrize("frames", [0, 700, 1023])
def test_a_reset_asked_at_the_start_up_never_steps_back(stack, leave_first, frames):
    """The resets asked by a start-up itself: reset_all() from parse_config() (a config with
    names too long), before zb_init(), with the restart at once; and the device type change
    (app.c process_device_type_change, an image of another type after an OTA), after
    bdb_init(), with the restart 2 s on. Before zb_init() the stack's state in RAM is still zero
    (g_zbNwkCtx, common: not factory new), after bdb_init() a unit on a network is not factory
    new either, so zb_factoryReset() only queues its leave (zdo_nlmeLeaveReq posts it;
    test_the_librarys_reset_paths): it goes out after the start-up on the network (1024 on) and
    saves the counter, or never, the restart first (the network NV stays: 1024 on again). Never
    one of the counters before. A factory-new unit's NV is emptied at once: nothing was sent
    since its start-up loaded the counter
    (test_a_factory_reset_off_the_network_keeps_the_counter)."""
    stack.seed(BLOCK).boot()
    stack.send(frames)                               # the image (or start-up) before
    stack.boot()                                     # the start-up that asks for the reset
    if leave_first:
        stack.leave()
    stack.boot()                                     # the restart
    assert not stack.stepped_back() and stack.on_network() != leave_first
    if leave_first:
        stack.join(36)
        assert not stack.stepped_back()


# --- a block's periodic save skipped -----------------------------------------------------------

def skip_a_block(s: Stack) -> None:
    """From a start-up on the network: frames up to the counter just below a multiple of 1024,
    then one main loop pass with two (over the multiple: the library's periodic save, which looks
    for a counter exactly on it, skips that block's save)."""
    per_pass = s.per_pass
    s.per_pass = 1
    s.send(THRES - 1 - s.counter % THRES)
    s.per_pass = 2
    s.send(2)
    assert s.counter % THRES == 1
    s.per_pass = per_pass


@pytest.mark.parametrize("path", ["restart", "leave"])
def test_the_librarys_periodic_save_skipped_a_block_and_stepped_back(lib, path):
    """What every image before __wrap_zdo_ssInfoUpdate ran (documents the bug): the pass that
    went over a multiple of 1024 with two frames skipped that block's save, and 500 frames on, a
    restart on the network (1024 on the last save) or the stack's leave (its save more than 1024
    above the last one, which the factory-new start-up takes for a bad write: that one + 1024)
    came up at 268539905, 500 below counters already sent."""
    s = Stack(lib, library=True).seed(BLOCK)
    assert s.boot() == BLOCK + THRES
    skip_a_block(s)
    s.send(500)
    if path == "leave":
        s.leave()
    assert s.boot() == 268539905 and s.sent == 268540404 + (path == "leave")
    assert s.stepped_back()


@pytest.mark.parametrize("path", ["restart", "leave", "wipe"])
@pytest.mark.parametrize("frames", [0, 500, 1006, 1007, 1008, 1023, 2047, 5000])
def test_the_images_periodic_save_skips_no_block(stack, path, frames):
    """The same with the image's periodic save, and 1, 2 or 3 frames a pass after it: saved
    once the counter is 1024 - 16 above its last save, twice, so a restart on the network goes
    on above every counter sent, and the stack's leave and the wipe at the counter after the
    last one sent."""
    stack.seed(BLOCK).boot()
    skip_a_block(stack)
    stack.send(frames)
    if path == "leave":
        stack.leave()
    elif path == "wipe":
        stack.wipe_write(0)
        assert not stack.wipe_task()
    at = stack.counter
    stack.boot()
    assert not stack.stepped_back()
    if path == "restart":
        assert at < stack.counter <= at + THRES and stack.on_network()
    else:
        assert stack.counter == at == stack.next_one() and not stack.on_network()


def test_the_images_periodic_save_keeps_within_1024_of_ram(stack):
    """At the end of every pass the last save is less than 1024 - 16 below RAM's counter, and the
    load takes it as it is: 20 blocks of frames, the store read after every 64."""
    stack.seed(BLOCK).boot()
    for _ in range(20 * THRES // 64):
        stack.send(64)
        assert 0 <= stack.counter - stack.load() < THRES - 16
    assert stack.boot() > stack.sent


@pytest.mark.parametrize("kind", sorted(KINDS))
def test_a_wipe_in_a_skipped_block_goes_on_at_the_next_counter(lib, kind):
    """The wipe's own two saves, whatever periodic save ran before it: on the library's, 500
    frames into a skipped block, 0xA5..0xA8 still go on at the counter after the write's answer
    (268540406). One save there would be more than 1024 above the last one, which the factory-new
    start-up takes for a bad write and goes back to that one + 1024: 268539905, 500 below the
    write's answer, as the second unit shows (the review's harness run)."""
    s = Stack(lib, library=True).seed(BLOCK)
    s.boot()
    skip_a_block(s)
    s.send(500)
    s.wipe_write(kind)
    assert not s.wipe_task()
    assert s.boot() == 268540406 == s.next_one() and not s.on_network()

    one = Stack(lib, library=True).seed(BLOCK)
    one.boot()
    skip_a_block(one)
    one.send(501)                                    # with the write's answer
    assert not one.run(RUN_SAVE, one.counter)        # one save, then the NV emptied
    assert not one.run(RUN_NV_RESET)
    assert one.boot() == 268539905 and one.sent == 268540405 and one.stepped_back()


# --- the debug wipes ---------------------------------------------------------------------------

@pytest.mark.parametrize("kind", sorted(KINDS))
@pytest.mark.parametrize("window", [0, 1, 3, 40])
@pytest.mark.parametrize("frames", [0, 68, 1021, 1022])
def test_a_wipe_goes_on_at_the_next_counter(stack, kind, window, frames):
    """0xA5..0xA8: the write's answer and whatever goes out in the 500 ms after it (reports, link
    status: `window` frames, some across a periodic save), then the wipe and its restart in one
    task: the counter saved first, as the stack's leave does, so the factory-new start-up goes on
    at the counter after the last one sent. The NV is emptied only there (the flag kinds: the
    SDK's flag left set, finished at the start-up)."""
    stack.seed(BLOCK).boot()
    stack.send(frames)
    stack.wipe_write(kind)
    assert stack.lib.h_task_ms() == WIPE_MS and stack.on_network() and stack.lib.h_reboots() == 0
    stack.send(window)
    assert not stack.wipe_task()
    assert stack.lib.h_reboots() == 1 and not stack.on_network()
    assert bool(stack.lib.h_rst_flag()) == bool(kind & 1)
    assert stack.boot() == stack.next_one()
    assert not stack.on_network() and not stack.lib.h_rst_flag()
    stack.join(36)
    assert not stack.stepped_back()


def test_the_write_itself_touches_no_flash(stack):
    """The write only schedules the task: the NV, the counter's module and the SDK's flag stay
    as they are until it runs."""
    stack.seed(BLOCK).boot()
    ops = stack.lib.h_ops()
    for kind in KINDS:
        stack.lib.h_wipe_write(kind)
    assert stack.lib.h_ops() == ops and stack.on_network() and not stack.lib.h_rst_flag()


def test_the_bench_numbers(stack):
    """The bench (0xA5 on a unit whose last periodic save was 268537857, last frame before the
    wipe 268537925): before, the restart came up at 268537857, the block's first counter, and
    every frame since came again (the frame seen after the rejoin, 268537893, was one of them);
    now it goes on after the write's answer (268537926), as after a leave. The old wipe here: the
    NV emptied at the write and the restart 500 ms later, no save (what the debug build did)."""
    old = Stack(stack.lib, library=True).seed(BLOCK)  # in the block saved as 268537857
    old.send(69)
    assert old.sent == 268537925
    assert not old.run(RUN_NV_RESET)                 # the write: the NV emptied at once
    old.send(1)                                      # its answer
    assert old.boot() == 268537857 and old.stepped_back()
    assert old.counter + 36 == 268537893 <= old.sent

    new = Stack(stack.lib).seed(BLOCK)
    new.send(69)
    new.wipe_write(0)                                # its answer: 268537926
    assert not new.wipe_task()
    assert new.boot() == 268537927 == new.next_one()


@pytest.mark.parametrize("per_pass", [1, 2])
@pytest.mark.parametrize("kind", sorted(KINDS))
def test_a_power_cut_anywhere_in_the_wipe(lib, kind, per_pass):
    """In the save (the NV as it was: a start-up on the network), in the erases (the SDK's flag
    set: finished at the start-up), in the flag write of 0xA6 / 0xA8, or before the task ran at
    all: never a counter already sent, then or after a join."""
    seen = set()
    cut = 0
    while True:
        s = Stack(lib, per_pass).seed(BLOCK)
        s.boot()
        s.send(700)
        s.wipe_write(kind)
        s.send(5)
        cut_short = s.wipe_task(cut=cut)
        if cut_short:
            seen.add(s.on_network())
        s.boot()
        assert not s.stepped_back(), cut
        if s.joined:
            s.send(10)
        else:
            s.join(10)
        assert not s.stepped_back(), cut
        if not cut_short:
            break
        cut += 1
    assert cut > 10 and seen == {True, False}
    s = Stack(lib, per_pass).seed(BLOCK)
    s.boot()
    s.send(700)
    s.wipe_write(kind)
    s.send(5)
    ram = s.counter
    assert ram < s.boot() <= ram + THRES and s.on_network()      # the cut before the task
    assert s.lib.h_task_ms() == -1


# --- everything mixed ----------------------------------------------------------------------

def random_ops(rnd: random.Random) -> list[tuple]:
    sends = [0, 1, 5, 300, 1022, 1023, 1024, 1025, 3000, THRES * 300]
    ops = []
    for _ in range(rnd.randint(1, 12)):
        r = rnd.random()
        if r < 0.25:
            ops.append(("boot", rnd.random() < 0.8))
        elif r < 0.5:
            ops.append(("send", rnd.choice(sends)))
        elif r < 0.62:
            ops.append(("leave", rnd.choice([-1, -1, rnd.randint(0, 40)]), rnd.random() < 0.7))
        elif r < 0.72:
            ops.append(("join", rnd.choice([1, 5, 36])))
        elif r < 0.78:
            ops.append(("factory_reset",))
        else:
            ops.append(("wipe", rnd.randint(0, 3), rnd.choice([0, 1, 3, 40, 1100]),
                        rnd.choice([-1, -1, -1, rnd.randint(0, 40)])))
    return ops


def play(s: Stack, ops: list[tuple], old_wipe: bool = False) -> list:
    """The ops; every step back after a start-up."""
    back = []

    def boot(init_done: bool = True) -> None:
        s.boot(init_done)
        if s.stepped_back():
            back.append((op, hex(s.sent), hex(s.counter)))
        assert s.counter >= FLOOR

    for op in ops:
        if op[0] == "boot":
            boot(op[1])
        elif op[0] == "send":
            s.send(op[1])
        elif op[0] == "leave" and s.joined:
            if s.leave(cut=op[1]) or op[2]:          # cut short, or the restart after it
                boot()
        elif op[0] == "join" and not s.joined:
            s.join(op[1])
        elif op[0] == "factory_reset":
            s.factory_reset()
            boot()
        elif op[0] == "wipe" and s.joined:
            _, kind, window, cut = op
            if old_wipe:                             # the NV emptied at the write, no save
                s.run(RUN_NV_RESET)
                s.send(1 + window)
            else:
                s.wipe_write(kind)
                s.send(window)
                s.wipe_task(cut=cut)
            boot()
    return back


def test_random_sequences_never_step_back(lib):
    """Start-ups (with and without the init's save), frames (1 to 3 a main loop pass), leaves
    (cut by a power cut, or with the restart after them), joins, factory resets and wipes (cut
    too) mixed at random, from a blank unit or one far into its counter: never a step back at a
    start-up. The same sequences with the old wipe (the NV emptied at the write, no save) do step
    back, and so do they on the library's periodic save with two frames a pass (blocks skipped)."""
    rnd = random.Random(26)
    old_back = library_back = 0

    def fresh(start: int | None, **kw) -> Stack:
        s = Stack(lib, **kw)
        (s.seed(start) if start else s).boot()
        return s

    for _ in range(300):
        ops = random_ops(rnd)
        start = rnd.choice([None, BLOCK, FLOOR + 1 + THRES * 5000])
        per_pass = rnd.choice(PER_PASS)
        assert not play(fresh(start, per_pass=per_pass), ops), (per_pass, ops)
        old_back += bool(play(fresh(start, per_pass=per_pass), ops, old_wipe=True))
        library_back += bool(play(fresh(start, per_pass=2, library=True), ops))
    assert old_back > 0 and library_back > 0         # both did (documents the bugs)


# --- the code ------------------------------------------------------------------------------

def test_the_wipe_saves_the_counter_first_and_restarts_in_the_same_task():
    """Nothing between the saves and the restart can send a frame: one function, the counter
    saved twice right before the NV is emptied, the restart called at its end (not scheduled),
    and the write only schedules it."""
    text = NETWORK_C.read_text()
    task = function_text(text, "stock_nv_wipe_restart")
    assert re.search(r"\{\s*uint8_t kind = [^;]*;\s*"
                     + r"nv_nwkFrameCountSaveToFlash\(ss_ib\.outgoingFrameCounter\);\s*" * 2
                     + r"nv_resetToFactoryNew\(\);", task)
    assert task.count("nv_nwkFrameCountSaveToFlash") == 2
    assert re.search(r"reboot_handler\(NULL\);[^;{}]*\}$", task.strip())
    assert "schedule_reboot" not in task
    write = function_text(text, "stock_nv_wipe")
    assert "hal_tasks_schedule(&w.task, 500);" in write
    assert not re.search(r"\b(nv_\w+|flash_\w+|reboot_handler|schedule_reboot)\(", write)


def test_every_nv_reset_of_ours_saves_the_counter_first():
    """The firmware's own calls of nv_resetToFactoryNew() (outside the override itself) save RAM's
    counter just before, as the stack's leave does, twice (the load never goes back from it);
    and none of the SDK's paths that empty the NV
    without that save and come up factory new in place (tl_bdbReset2FN via zb_resetDevice2FN, a
    full nv_resetAll / nv_init(1)) is called: those would start again from the block's save."""
    calls = 0
    for path in sorted((SRC).rglob("*.c")):
        if "stub" in path.parts or "silabs" in path.parts or path == NV_OVERRIDE_C:
            continue
        text = path.read_text()
        assert not re.search(r"\b(zb_resetDevice2FN|tl_bdbReset2FN|nv_resetAll)\s*\(", text), path
        assert not re.search(r"\bnv_init\s*\(\s*1", text), path
        for m in re.finditer(r"\bnv_resetToFactoryNew\(\);", text):
            calls += 1
            before = [line.strip() for line in text[:m.start()].rstrip().splitlines()[-2:]]
            assert before == ["nv_nwkFrameCountSaveToFlash(ss_ib.outgoingFrameCounter);"] * 2, path
    assert calls == 1


def test_the_release_resets_go_through_the_stacks_leave():
    """hal_factory_reset() (the reset button, the wall switch presses, the MCU's request, a device
    type change) is the stack's zb_factoryReset(): on a network its leave, which saves the counter;
    reset_all() restarts at once after asking for it (the leave never goes out, the network NV
    stays: a start-up on the network, 1024 on)."""
    system = function_text((SRC / "telink" / "hal" / "system.c").read_text(), "hal_factory_reset")
    assert re.sub(r"\s+", " ", system) == "void hal_factory_reset(void) { zb_factoryReset(); }"
    body = re.search(r"\bvoid reset_all\(\) \{(.*?)\n\}", (SRC / "device_config" / "reset.c")
                     .read_text(), re.S).group(1)
    calls = re.findall(r"\b(\w+)\(\);", body)
    assert calls == ["hal_nvm_clear_all", "hal_factory_reset", "hal_system_reset"]


def test_the_periodic_save_saves_twice_on_a_network_with_bdb_idle():
    """__wrap_zdo_ssInfoUpdate: RAM's counter once it is NWK_FRAME_COUNTER_SAVE_AT (1024 - 16)
    above its last save, under the library's own conditions (on a network, BDB idle: its
    g_zbInfo+0xb6 and g_bdbCtx+0x27), twice, and its last save noted first; nothing else."""
    text = NETWORK_C.read_text()
    assert re.search(r"^#define NWK_FRAME_COUNTER_SAVE_AT\s+\(1024u - 16u\)$", text, re.M)
    body = re.sub(r"\s+", " ", function_text(text, "__wrap_zdo_ssInfoUpdate"))
    assert body == (
        "void __wrap_zdo_ssInfoUpdate(void) { u32 counter = ss_ib.outgoingFrameCounter; "
        "if (counter - s_nwk_frame_counter_saved >= NWK_FRAME_COUNTER_SAVE_AT && "
        "g_bdbAttrs.nodeIsOnANetwork && BDB_STATE_GET() == BDB_STATE_IDLE) { "
        "s_nwk_frame_counter_saved = counter; nv_nwkFrameCountSaveToFlash(counter); "
        "nv_nwkFrameCountSaveToFlash(counter); } }")
    code = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    assert len(re.findall(r"\bs_nwk_frame_counter_saved\b", code)) == 3   # defined, read, set
    assert "#ifdef" not in text[text.index("#define NWK_FRAME_COUNTER_SAVE_AT"):
                                text.index("void __wrap_zdo_ssInfoUpdate")]


@pytest.mark.parametrize("device_type", ["router", "end_device"])
@pytest.mark.parametrize("extra", [{}, {"DIMMER_ONLY": "1", "HK_DIMMER": "1"}, *ZDMS16_2_BUILDS],
                         ids=["plain", "ts110e", "zdms16_2", "zdms16_2_transition"])
def test_every_build_links_the_images_periodic_save(device_type, extra):
    """ld --wrap=zdo_ssInfoUpdate in every Telink build (the ZDMS16-2's too: its image is 8 bytes
    smaller with it, the library's own left out by --gc-sections), and zigbee_network.c, which
    defines the wrapper, in every one."""
    v = make_vars(DEVICE_TYPE=device_type, **extra)
    assert v["LNK_FLAGS"].count("--wrap=zdo_ssInfoUpdate") == 1
    assert "hal/zigbee_network.c" in v["TELINK_SOURCES"]


def test_the_app_nv_clear_empties_the_app_module_only():
    """reset_all()'s hal_nvm_clear_all(): NV_MODULE_APP only, never the counter's module."""
    body = function_text((SRC / "telink" / "hal" / "nvm.c").read_text(), "hal_nvm_clear_all")
    assert re.findall(r"nv_resetModule\((\w+)\)", body) == ["NV_MODULE_APP"]
    override = NV_OVERRIDE_C.read_text()
    assert "i != NV_MODULE_NWK_FRAME_COUNT && i != NV_MODULE_APP" in override
    nvm = (SRC / "telink" / "hal" / "nvm.c").read_text()
    modules = re.findall(r"\bnv_\w+\((?:1, )?(NV_MODULE_\w+)", nvm)
    assert modules and set(modules) == {"NV_MODULE_APP"}       # every hal_nvm_* call


def enclosing_function(text: str, at: int) -> str:
    """The name of the C function whose body holds offset `at` of `text`."""
    heads = [m for m in re.finditer(r"^[A-Za-z_][^\n;]*?\b(\w+)\([^()]*\)\s*\{", text, re.M)
             if m.start() < at]
    return heads[-1].group(1)


# Every place that resets the stack's network, and the path each one is (the tests above):
RESET_CALLERS = {
    ("app.c", "process_device_type_change"),      # an image of another type, after bdb_init()
    ("device_config/config_parser.c", "on_reset_clicked"),       # the reset button (hold)
    ("device_config/config_parser.c", "on_multi_press_reset"),   # the wall switch presses
    ("device_config/reset.c", "reset_all"),       # a bad config, before zb_init()
    ("zigbee/tuya_mcu_app.c", "on_mcu_command"),  # the MCU's request (an HK dimmer's too)
    ("zigbee/nwk_sec.c", "nwk_sec_test_reset"),   # debug 0xA3: the leave in place
}


def test_every_reset_of_the_network_is_one_of_the_known_paths():
    """Every reset of the stack's network in the firmware is hal_factory_reset() from one of the
    places above (each one's path is tested above: on a network the stack's leave, which saves
    the counter; factory new the NV emptied, nothing sent since the last save; before zb_init()
    a leave only queued), the debug wipe aside (stock_nv_wipe_restart, which saves the counter
    first); hal_factory_reset() is the only call of zb_factoryReset(), and no other leave is
    asked (hal_zigbee_leave_network: the stack's leave, no caller). A new place is a new path:
    check it against the counter here first."""
    callers = set()
    for path in sorted(SRC.rglob("*.c")):
        if "stub" in path.parts or "silabs" in path.parts:
            continue
        text = path.read_text()
        rel = path.relative_to(SRC).as_posix()
        for m in re.finditer(r"\bhal_factory_reset\(\);", text):
            callers.add((rel, enclosing_function(text, m.start())))
        for m in re.finditer(r"\bzb_factoryReset\(\)", text):
            assert (rel, enclosing_function(text, m.start())) == \
                ("telink/hal/system.c", "hal_factory_reset")
        for m in re.finditer(r"\b(zb_nlmeLeaveReq|zdo_nlmeLeaveReq|hal_zigbee_leave_network)\(",
                             text):
            assert (rel, enclosing_function(text, m.start())) == \
                ("telink/hal/zigbee_network.c", "hal_zigbee_leave_network"), (rel, m.group(0))
    assert callers == RESET_CALLERS


def test_the_nv_reset_hooks_write_nothing_of_the_network():
    """The image's nv_resetToFactoryNew() calls two hooks before it empties the NV:
    telink_zigbee_nv_reset() (LEAVE_RESTART: whether a network was left) only notes it in RAM,
    and telink_zigbee_network_left() (DIMMER_SCENES) only tells the app, whose NV is
    NV_MODULE_APP (test_the_app_nv_clear_empties_the_app_module_only): neither saves, loads or
    empties anything of the stack's, the counter's module least of all."""
    hook = function_text(NETWORK_C.read_text(), "telink_zigbee_nv_reset")
    assert re.findall(r"\b(\w+)\(", hook)[1:] == ["zb_isDeviceFactoryNew"]
    assert re.search(r"g_nv_left_network = 1;", hook)
    left = function_text((SRC / "telink" / "hal" / "zigbee_zcl.c").read_text(),
                         "telink_zigbee_network_left")
    assert re.findall(r"\b(\w+)\(", left)[1:] == ["network_left_callback"]


TC32_OBJDUMP = ROOT / "telink_tools" / "toolchain" / "tc32" / "bin" / "tc32-elf-objdump"
LIBS = ("libzb_router.a", "libzb_ed.a")


def library_refs(lib: str) -> dict[str, list[tuple[str, str]]]:
    """What each function of the SDK's library `lib` refers to, in its order (its relocations):
    ("call", function) or ("data", symbol)."""
    out = subprocess.run([str(TC32_OBJDUMP), "-r", str(SDK / "zigbee" / "lib" / "tc32" / lib)],
                         capture_output=True, text=True, check=True).stdout
    refs: dict[str, list[tuple[str, str]]] = {}
    fn = None
    for line in out.splitlines():
        m = re.match(r"RELOCATION RECORDS FOR \[\.text\.(\w+)\]:", line)
        if m:
            fn = m.group(1)
            refs.setdefault(fn, [])
            continue
        m = re.match(r"[0-9a-f]{8} R_TC32_(CALL|ABS32)\s+(\w+)", line)
        if m and fn:
            refs[fn].append(("call" if m.group(1) == "CALL" else "data", m.group(2)))
    return refs


@pytest.mark.skipif(not (TC32_OBJDUMP.is_file() and (SDK / "zigbee" / "lib").is_dir()),
                    reason="no tc32 toolchain or SDK at telink_tools")
@pytest.mark.parametrize("lib", LIBS)
def test_the_librarys_reset_paths(lib):
    """What the model above takes from the library (3.7.2.0, router and end device):
    - its own leave (zdo_selfLeaveProcessCb, which the leave confirm posts on a timer) saves
      RAM's counter, then empties the NV, then zb_reset(), in that order and nothing between;
    - zb_factoryReset() either asks for that leave (zdo_nlmeLeaveReq, which only posts it) or,
      factory new by g_zbNwkCtx, empties the NV alone;
    - nothing else of it empties the NV but zb_init() (the SDK's flag of a reset cut short), and
      the counter is saved only by the leave, the start-up (bdb_outgoingFrameCountUpdate), the
      periodic save (zdo_ssInfoUpdate) and a network key switch."""
    refs = library_refs(lib)
    calls = {fn: [s for kind, s in r if kind == "call"] for fn, r in refs.items()}
    leave = calls["zdo_selfLeaveProcessCb"]
    i = leave.index("nv_nwkFrameCountSaveToFlash")
    assert leave[i:i + 3] == ["nv_nwkFrameCountSaveToFlash", "nv_resetToFactoryNew", "zb_reset"]
    # posted on a timer by the leave confirm: RAM's counter as it is then, frames between too
    assert ("data", "zdo_selfLeaveProcessCb") in refs["zdo_nlme_leave_confirm_cb"]
    assert "ev_timer_taskPost" in calls["zdo_nlme_leave_confirm_cb"]
    assert calls["zb_factoryReset"][:2] == ["zdo_nlmeLeaveReq", "nv_resetToFactoryNew"]
    # which by the factory-new bit of g_zbNwkCtx (zb_isDeviceFactoryNew's), a common symbol:
    # zero, so not factory new, until zb_init() sets the stack up (reset_all() before it)
    assert ("data", "g_zbNwkCtx") in refs["zb_factoryReset"]
    assert ("data", "g_zbNwkCtx") in refs["zb_isDeviceFactoryNew"]
    nm = subprocess.run([str(TC32_OBJDUMP.with_name("tc32-elf-nm")),
                         str(SDK / "zigbee" / "lib" / "tc32" / lib)],
                        capture_output=True, text=True, check=True).stdout
    assert re.findall(r"^[0-9a-f]{8} (\w) g_zbNwkCtx$", nm, re.M) == ["C"]
    assert calls["zdo_nlmeLeaveReq"] == ["zb_buf_allocate", "memcpy", "tl_zbPrimitivePost"]
    resets = {fn for fn, c in calls.items() if "nv_resetToFactoryNew" in c}
    assert resets == {"zdo_selfLeaveProcessCb", "zb_factoryReset", "zb_init"}
    saves = {fn for fn, c in calls.items() if "nv_nwkFrameCountSaveToFlash" in c}
    assert saves == {"zdo_selfLeaveProcessCb", "bdb_outgoingFrameCountUpdate", "zdo_ssInfoUpdate",
                     "ss_zdoNwkKeySwitch"}
    # and every start-up takes it from its own module: ss_zdoInit puts that one (or 0, then the
    # floor) over the security record's copy, which the debug hook 0xA2 and the repair save
    # (zigbee_network.c nwk_sec_check) write with the rest of the record
    assert "nv_nwkFrameCountFromFlash" in calls["ss_zdoInit"]
    assert not {fn for fn, c in calls.items() if {"nv_resetAll", "nv_resetModule"} & set(c)}


@pytest.mark.skipif(not (TC32_OBJDUMP.is_file() and (SDK / "zigbee" / "lib").is_dir()),
                    reason="no tc32 toolchain or SDK at telink_tools")
@pytest.mark.parametrize("lib", LIBS)
def test_the_librarys_periodic_save(lib):
    """What the model takes of the library's periodic save, and what makes the image's take its
    place (both libraries):
    - zdo_ssInfoUpdate saves only a counter exactly on a multiple of 1024 (bits 0..9 clear: a
      shift left by 22), on a network with BDB idle (g_zbInfo, g_bdbCtx), once;
    - its one call is tl_zbTaskProcedure's, at the end of each pass, from another object of the
      archive (zb_task_queue.o, the save in ss_zdoSecurityME.o): an undefined reference there,
      which ld --wrap sends to __wrap_zdo_ssInfoUpdate;
    - a pass can secure more than one frame: tl_zbNwkTaskProc takes a task off queue 3 (APS
      data requests) and one off queue 1 (MAC indications, forwarded) in the same pass."""
    refs = library_refs(lib)
    calls = {fn: [s for kind, s in r if kind == "call"] for fn, r in refs.items()}
    assert calls["zdo_ssInfoUpdate"] == ["nv_nwkFrameCountSaveToFlash"]
    assert [s for kind, s in refs["zdo_ssInfoUpdate"] if kind == "data"] == \
        ["ss_ib", "g_zbInfo", "g_bdbCtx"]
    dis = subprocess.run([str(TC32_OBJDUMP), "-d", "-j", ".text.zdo_ssInfoUpdate",
                          str(SDK / "zigbee" / "lib" / "tc32" / lib)],
                         capture_output=True, text=True, check=True).stdout
    assert re.search(r"tshftls\s+r2, r0, #22\s*\n.*tcmp\s+r2, #0\s*\n.*tjne", dis)
    assert {fn for fn, c in calls.items() if "zdo_ssInfoUpdate" in c} == {"tl_zbTaskProcedure"}
    assert calls["tl_zbTaskProcedure"][-1] == "zdo_ssInfoUpdate"
    nm = subprocess.run([str(TC32_OBJDUMP.with_name("tc32-elf-nm")), "-A",
                         str(SDK / "zigbee" / "lib" / "tc32" / lib)],
                        capture_output=True, text=True, check=True).stdout
    where = re.findall(r":(\w+\.o):\s*(?:[0-9a-f]{8} )?\s*(\w) zdo_ssInfoUpdate$", nm, re.M)
    assert sorted(where) == [("ss_zdoSecurityME.o", "T"), ("zb_task_queue.o", "U")]
    nwk = subprocess.run([str(TC32_OBJDUMP), "-dr", "-j", ".text.tl_zbNwkTaskProc",
                          str(SDK / "zigbee" / "lib" / "tc32" / lib)],
                         capture_output=True, text=True, check=True).stdout
    pops = re.findall(r"tmovs\s+r0, #(\d)\s*\n(?:[^\n]*\n){2}[^\n]*R_TC32_CALL\s+tl_zbTaskQPop",
                      nwk)
    assert pops == ["3", "1"]
