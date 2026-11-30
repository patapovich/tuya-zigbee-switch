"""The downlink hint (src/zigbee/downlink_hint.h): a router whose end device child repeats an
APS-ACK-requested frame with nothing coming down, or asks for the coordinator's address, sends
one NWK Network Status 0x02 about the child to 0x0000, so that the coordinator drops its route to
the child and finds a new one (a Z-Stack coordinator does that for a status from any sender; an
upstream router that MAC-ACKs and drops every frame for the child leaves it no other signal).

Here:
- the portable part (downlink_hint.c) built for the host over stand-ins of its platform (the
  stack's second counter, neighbour table, trust centre address and send, the HAL's tasks): both
  triggers and every guard of them, live children only (their own frames, MAC-unicast to this
  router; also when the child leaves before the send), two tries retried in turn, the per-child
  gaps and how only time without a signal takes them back (also for a child that loses only some
  of its ACKs, or whose requests are answered), the router-wide budget, slots for more
  children than there are, no buffer, the clock (a 16-bit clock's wrap, and the 32-bit one's
  across 2^32), and invariants over random event sequences (the per-child long-run bound too);
- the bench aid of debug builds (MCU_FLASHER_DUMP): the black hole for one address, its count,
  time and APS-ACK-only mode, that the hint does not see what it drops, the hint sent at once;
- the stub (the dlhint command): the incident's timings with invented addresses, a healthy
  child, the bench, no buffer;
- the build: the hint, its wrap and sources in every router build but the ZDMS16-2's transition
  build (ROOM_512K: NO_DOWNLINK_HINT, as NO_MGMT_RTG_RSP), in no end device build; the ELF check
  each board build runs (helper_scripts/check_downlink_hint_symbols.py), also that no release
  build has the bench aid; the Telink glue compiled by tc32-gcc with the Makefile's own command;
  the library functions the glue declares itself, as libzb_router.a has them.

Addresses and IEEE addresses are invented; only the timings come from a recorded incident."""
import ctypes
import random
import re
import subprocess
import sys
from pathlib import Path

import pytest
from client import StubProc
from conftest import Device
from test_tclk_check import function_text

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
TELINK_DIR = SRC / "telink"
PORTABLE_C = SRC / "zigbee" / "downlink_hint.c"
HEADER = SRC / "zigbee" / "downlink_hint.h"
GLUE_C = TELINK_DIR / "hal" / "downlink_hint.c"
CHECK = ROOT / "helper_scripts" / "check_downlink_hint_symbols.py"
TC32_BIN = ROOT / "telink_tools" / "toolchain" / "tc32" / "bin"
SDK = ROOT / "telink_tools" / "sdk"
LIB_ROUTER = SDK / "zigbee" / "lib" / "tc32" / "libzb_router.a"

CHILD, CHILD2 = 0x4B21, 0x5C32
UPSTREAM = 0x7D10                       # the router the coordinator's frames for the child come from
COORD = 0x0000
TC_IEEE = bytes([0x01, 0, 0, 0, 0, 0x4B, 0x12, 0x00])       # 0x00124B0000000001, as on air
OTHER_IEEE = bytes([0x02, 0, 0, 0, 0, 0x4B, 0x12, 0x00])    # 0x00124B0000000002

GAP, GAP_MAX, RETRY_S = 60, 3600, 10
BUDGET, REFILL = 4, 600
SEND_TRIES, SEND_RETRY_MS = 4, 250
BENCH_ACK_ONLY, BENCH_SEND_NOW = 1 << 30, 1 << 31


def gap(level: int) -> int:
    """The gap after the level-th hint in a row (downlink_hint.h)."""
    return GAP_MAX if level >= 7 else GAP << (level - 1)


# --- frames (APS headers as on air) ----------------------------------------------------------

def aps_try(ctr: int, fc: int = 0x40, cluster: int = 0x0020, profile: int = 0x0104) -> bytes:
    """An APS data frame, unicast, APS ACK requested (fc 0x40), and a ZCL frame after it."""
    return bytes([fc, 0x01, cluster & 0xFF, cluster >> 8, profile & 0xFF, profile >> 8, 0x01,
                  ctr, 0x19, 0x10, 0x00])


def aps_no_ack(ctr: int) -> bytes:
    """A press: an APS data frame without an ACK request (ZCL default response enabled)."""
    return bytes([0x00, 0x01, 0x06, 0x00, 0x04, 0x01, 0x01, ctr, 0x01, 0x20, 0x01])


def aps_ack(ctr: int) -> bytes:
    """The coordinator's APS ACK for a data frame (frame type 2)."""
    return bytes([0x02, 0x01, 0x20, 0x00, 0x04, 0x01, 0x01, ctr])


def aps_addr_req(ieee: bytes = TC_IEEE, ctr: int = 0x92, fc: int = 0x08, cluster: int = 0x0000,
                 profile: int = 0x0000, endpoint: int = 0x00, tail: bytes = b"\x00\x00") -> bytes:
    """ZDO NWK_addr_req, broadcast (fc 0x08): TSN, IEEE address, request type, start index."""
    return bytes([fc, endpoint, cluster & 0xFF, cluster >> 8, profile & 0xFF, profile >> 8,
                  endpoint, ctr, 0x31]) + ieee + tail


# --- the portable part on the host -----------------------------------------------------------

HARNESS = r"""
#include <stdint.h>
#include <string.h>
#include "hal/tasks.h"
#include "zigbee/downlink_hint.h"

static uint32_t now_s;
uint32_t downlink_hint_now_s(void) { return now_s; }

static uint16_t children[32];
static int      n_children, child_checks;
uint8_t downlink_hint_is_child(uint16_t a) {
    child_checks++;
    for (int i = 0; i < n_children; i++) if (children[i] == a) return 1;
    return 0;
}
static const uint8_t tc[8] = { 0x01, 0, 0, 0, 0, 0x4B, 0x12, 0x00 };
uint8_t downlink_hint_is_tc(const uint8_t *ieee) { return !memcmp(ieee, tc, 8); }

static int      no_buffer, no_buffer_calls, n_sent;
static uint16_t sent[4096];
static uint32_t sent_at[4096];
static uint8_t  sent_was_child[4096];
uint8_t downlink_hint_send(uint16_t c) {
    if (no_buffer) { no_buffer--; no_buffer_calls++; return 0; }
    if (n_sent < 4096) {
        sent[n_sent] = c; sent_at[n_sent] = now_s; sent_was_child[n_sent] = 0;
        for (int i = 0; i < n_children; i++) if (children[i] == c) sent_was_child[n_sent] = 1;
    }
    n_sent++;
    return 1;
}

/* the HAL's tasks: scheduling one again replaces its delay (Telink cancels and posts again) */
#define NT 4
static hal_task_t *pend[NT];
static uint32_t    pend_delay[NT];
void hal_tasks_init(hal_task_t *t) { (void)t; }
void hal_tasks_schedule(hal_task_t *t, uint32_t d) {
    int f = -1;
    for (int i = 0; i < NT; i++) { if (pend[i] == t) { pend_delay[i] = d; return; } if (!pend[i] && f < 0) f = i; }
    pend[f] = t; pend_delay[f] = d;
}
void hal_tasks_unschedule(hal_task_t *t) { for (int i = 0; i < NT; i++) if (pend[i] == t) pend[i] = 0; }
/* runs every task that waits (whatever its delay); how many ran */
int h_fire(void) {
    hal_task_t *run[NT];
    int n = 0;
    for (int i = 0; i < NT; i++) if (pend[i]) { run[n++] = pend[i]; pend[i] = 0; }
    for (int i = 0; i < n; i++) run[i]->handler(run[i]->arg);
    return n;
}
int h_delay(void) { for (int i = 0; i < NT; i++) if (pend[i]) return (int)pend_delay[i]; return -1; }

void h_now(uint32_t t) { now_s = t; }
void h_child(uint16_t a, int on) {
    for (int i = 0; i < n_children; i++) if (children[i] == a) { if (!on) children[i] = children[--n_children]; return; }
    if (on) children[n_children++] = a;
}
void h_no_buffer(int n) { no_buffer = n; }
int h_no_buffer_calls(void) { return no_buffer_calls; }
int h_child_checks(void) { return child_checks; }
int h_sent(uint16_t *out, uint32_t *at, uint8_t *was_child, int max) {
    for (int i = 0; i < n_sent && i < max; i++) { out[i] = sent[i]; at[i] = sent_at[i]; was_child[i] = sent_was_child[i]; }
    return n_sent;
}
int h_frame(uint16_t mac_src, uint16_t nwk_src, uint16_t nwk_dst, uint8_t seq, uint8_t data,
            const uint8_t *aps, uint8_t len) {
    downlink_hint_frame_t f = { aps, mac_src, nwk_src, nwk_dst, seq, data, len };
#ifdef MCU_FLASHER_DUMP
    if (downlink_hint_bench_drop(&f)) return 1;
#endif
    downlink_hint_nwk_frame(&f);
    return 0;
}
#ifdef MCU_FLASHER_DUMP
void h_bench(uint32_t v) { g_downlink_hint_bench = v; downlink_hint_bench_on_write(); }
uint32_t h_bench_value(void) { return g_downlink_hint_bench; }
#endif
"""


class Hint:
    """The portable part, a fresh build per instance (its statics start at zero, as at a
    start-up)."""

    def __init__(self, tmp_path: Path, debug: bool = False) -> None:
        d = tmp_path / ("debug" if debug else "release")
        d.mkdir(exist_ok=True)
        (d / "h.c").write_text(HARNESS)
        so = d / "hint.so"
        subprocess.run(["cc", "-shared", "-fPIC", "-Wall", "-Wextra", "-Werror", "-DHAL_STUB",
                        *(["-DMCU_FLASHER_DUMP"] if debug else []), "-I", str(SRC),
                        str(PORTABLE_C), str(d / "h.c"), "-o", str(so)], check=True)
        self.lib = ctypes.CDLL(str(so))
        self.lib.h_now.argtypes = [ctypes.c_uint32]
        self.lib.h_child.argtypes = [ctypes.c_uint16, ctypes.c_int]
        self.lib.h_frame.argtypes = [ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint16,
                                     ctypes.c_uint8, ctypes.c_uint8, ctypes.c_char_p,
                                     ctypes.c_uint8]
        if debug:
            self.lib.h_bench.argtypes = [ctypes.c_uint32]
            self.lib.h_bench_value.restype = ctypes.c_uint32
        self.t = 0
        self.seq = 0
        self.lib.h_now(0)

    def at(self, t: int) -> "Hint":
        self.t = t
        self.lib.h_now(t & 0xFFFFFFFF)
        return self

    def child(self, addr: int, on: bool = True) -> None:
        self.lib.h_child(addr, int(on))

    def frame(self, mac_src: int, nwk_src: int, nwk_dst: int, aps: bytes, data: bool = True,
              seq: int | None = None) -> bool:
        """A frame reached the NWK layer; then the task, as the stack's main loop runs it.
        True: the bench dropped it."""
        if seq is None:
            self.seq = (self.seq + 1) & 0xFF
            seq = self.seq
        dropped = bool(self.lib.h_frame(mac_src, nwk_src, nwk_dst, seq, int(data), aps,
                                        len(aps)))
        self.fire()
        return dropped

    def fire(self) -> int:
        return self.lib.h_fire()

    def up(self, aps: bytes, child: int = CHILD, dst: int = COORD, seq: int | None = None) -> None:
        """From the child itself (MAC source = NWK source)."""
        self.frame(child, child, dst, aps, seq=seq)

    def down(self, child: int = CHILD, mac_src: int = UPSTREAM, aps: bytes = aps_ack(0)) -> bool:
        """A frame from the coordinator for the child, through the router mac_src."""
        return self.frame(mac_src, COORD, child, aps)

    def sent(self) -> list[tuple[int, int]]:
        """(child, time) of every hint sent; each was a child when it went."""
        n = 4096
        out, at, was = (ctypes.c_uint16 * n)(), (ctypes.c_uint32 * n)(), (ctypes.c_uint8 * n)()
        k = self.lib.h_sent(out, at, was, n)
        assert all(was[i] for i in range(min(k, n))), "a hint for a non-child"
        return [(out[i], at[i]) for i in range(min(k, n))]


@pytest.fixture
def h(tmp_path) -> Hint:
    hint = Hint(tmp_path)
    hint.child(CHILD)
    return hint


@pytest.fixture
def hd(tmp_path) -> Hint:
    hint = Hint(tmp_path, debug=True)
    hint.child(CHILD)
    return hint


def retry_pair(h: Hint, t: int, ctr: int = 7, child: int = CHILD, answered: bool = False) -> None:
    """A try at t and its APS retry 2 s later (a new NWK sequence number)."""
    h.at(t).up(aps_try(ctr), child)
    if answered:
        h.down(child)
    h.at(t + 2).up(aps_try(ctr), child)


# APS retry

def test_an_aps_retry_with_nothing_down_sends_one_hint_at_once(h):
    """The incident's check-in: try, retry 1 at +2 s (the hint, from the task queue at once: no
    delay), retry 2 at +4 s (no second one: the child's gap)."""
    h.at(1000).up(aps_try(144))
    assert h.sent() == []
    h.at(1002).lib.h_frame(CHILD, CHILD, COORD, 99, 1, aps_try(144), 11)
    assert h.lib.h_delay() == 0
    h.fire()
    assert h.sent() == [(CHILD, 1002)]
    h.at(1004).up(aps_try(144))
    assert h.sent() == [(CHILD, 1002)]


def test_a_frame_for_the_child_between_try_and_retry_is_no_hint(h):
    """Whatever it is and however it came (also from the coordinator as a direct neighbour:
    MAC source = NWK source), it reached this router: the route works."""
    for mac_src, aps in ((UPSTREAM, aps_ack(7)), (COORD, aps_ack(7)), (UPSTREAM, b"")):
        h.at(h.t + 100).up(aps_try(7))
        h.frame(mac_src, COORD, CHILD, aps, data=bool(aps))
        h.at(h.t + 2).up(aps_try(7))
    assert h.sent() == []


def test_the_same_nwk_sequence_number_is_a_copy_not_a_retry(h):
    h.at(10).up(aps_try(7), seq=40)
    h.at(12).up(aps_try(7), seq=40)
    assert h.sent() == []


def test_another_aps_counter_is_a_new_frame_not_a_retry(h):
    h.at(10).up(aps_try(7))
    h.at(12).up(aps_try(8))
    assert h.sent() == []
    h.at(14).up(aps_try(8))
    assert h.sent() == [(CHILD, 14)]


def test_two_tries_retried_in_turn_get_their_hint(h):
    """Two reports sent back to back at a wake, neither ACK coming down: their retries come in
    turn (5, 6, 5, 6), each matched with its own try."""
    for dt in (0, 2, 4):
        h.at(100 + dt).up(aps_try(5))
        h.at(100 + dt).up(aps_try(6))
    assert h.sent() == [(CHILD, 102)]


def test_a_frame_down_ends_the_wait_of_both_tries(h):
    """The ACK for one of the two comes down: the other one's retry right after it is no hint
    (the route works), its next retry with nothing down since is."""
    h.at(100).up(aps_try(5))
    h.at(100).up(aps_try(6))
    h.down(aps=aps_ack(5))
    h.at(102).up(aps_try(6))
    assert h.sent() == []
    h.at(104).up(aps_try(6))
    assert h.sent() == [(CHILD, 104)]


def test_a_third_try_takes_the_older_ones_place(h):
    """Three outstanding: the oldest try is forgotten (its retry is a try again, in the place of
    the next older one), the newest still gets its hint."""
    h.at(100).up(aps_try(5))
    h.at(100).up(aps_try(6))
    h.at(101).up(aps_try(7))                # 5 forgotten
    h.at(102).up(aps_try(5))                # a try again, 6 forgotten
    h.at(102).up(aps_try(6))                # a try again, 7 forgotten ...
    assert h.sent() == []
    h.at(103).up(aps_try(5))                # ... but 5 and 6 kept
    assert h.sent() == [(CHILD, 103)]


@pytest.mark.parametrize("after, hinted", [(RETRY_S, True), (RETRY_S + 1, False)])
def test_a_retry_counts_within_the_window(h, after, hinted):
    h.at(50).up(aps_try(7))
    h.at(50 + after).up(aps_try(7))
    assert h.sent() == ([(CHILD, 50 + after)] if hinted else [])


def test_a_frame_without_an_ack_request_between_keeps_the_wait(h):
    """A press between try and retry changes nothing: the same APS frame came again and
    nothing came down."""
    h.at(10).up(aps_try(7))
    h.at(11).up(aps_no_ack(8))
    h.at(12).up(aps_try(7))
    assert h.sent() == [(CHILD, 12)]


@pytest.mark.parametrize("aps, dst, data", [
    (aps_no_ack(7), COORD, True),                   # no APS ACK request (a press)
    (aps_try(7, fc=0x4C), COORD, True),             # group delivery
    (aps_try(7, fc=0x48), COORD, True),             # broadcast delivery
    (aps_try(7, fc=0xC0), COORD, True),             # extended header (fragments)
    (aps_try(7, fc=0x41), COORD, True),             # an APS command
    (aps_try(7), 0x1234, True),                     # to another device, not the coordinator
    (aps_try(7), COORD, False),                     # a NWK command
    (aps_try(7)[:7], COORD, True),                  # too short for an APS counter
], ids=["no_ack_request", "group", "broadcast", "ext_header", "aps_command", "not_to_0x0000",
        "nwk_command", "short"])
def test_only_ack_requested_unicast_data_to_the_coordinator_is_a_try(h, aps, dst, data):
    h.at(10).frame(CHILD, CHILD, dst, aps, data=data)
    h.at(12).frame(CHILD, CHILD, dst, aps, data=data)
    assert h.sent() == []


def test_an_aps_secured_try_counts(h):
    """APS security leaves the APS header plaintext (the counter at byte 7)."""
    h.at(10).up(aps_try(7, fc=0x60))
    h.at(12).up(aps_try(7, fc=0x60))
    assert h.sent() == [(CHILD, 12)]


def test_a_frame_of_the_child_relayed_by_another_router_is_ignored(h):
    """MAC source != NWK source: the child sends through another parent now (or this router
    relays for someone else): never a hint from it."""
    h.at(10).frame(UPSTREAM, CHILD, COORD, aps_try(7))
    h.at(12).frame(UPSTREAM, CHILD, COORD, aps_try(7))
    assert h.sent() == []


def test_a_neighbour_that_is_no_child_is_never_hinted(h):
    """A router neighbour sends with MAC source = NWK source too; also a child that has left."""
    router = 0x2E46
    retry_pair(h, 10, child=router)
    h.at(20).up(aps_addr_req(), router, 0xFFFD)
    assert h.sent() == []
    h.child(CHILD, False)
    retry_pair(h, 100)
    h.at(110).up(aps_addr_req(), CHILD, 0xFFFD)
    assert h.sent() == []


def test_a_neighbour_that_is_no_child_takes_no_slot(tmp_path):
    """Four children wait for their retries, a router neighbour sends its own APS-ACK-requested
    frames in between: their slots stay, all four get their hints."""
    h = Hint(tmp_path)
    kids = [0x4B21 + k for k in range(4)]
    for k in kids:
        h.child(k)
        h.at(0).up(aps_try(1), k)
    for ctr in range(8):
        h.at(1).up(aps_try(ctr), 0x2E46)
    for k in kids:
        h.at(2).up(aps_try(1), k)
    assert sorted(c for c, _ in h.sent()) == kids


def test_a_former_child_that_signals_gives_its_slot_back(tmp_path):
    """Four slots in use; one of the four is no child any more (it became a router, or moved
    to another parent and is heard directly) and sends its retry: its slot is freed, so a fifth
    child takes that one and not the slot of the child heard from longest ago, whose retry still
    gets its hint."""
    h = Hint(tmp_path)
    kids = [0x4B21 + k for k in range(5)]
    for k in kids:
        h.child(k)
    h.at(0).up(aps_try(1), kids[0])
    for k in kids[1:4]:
        h.at(1).up(aps_try(1), k)
    h.child(kids[2], False)
    h.at(2).up(aps_try(1), kids[2])         # a retry, but no child now: no hint, slot freed
    h.at(3).up(aps_try(1), kids[4])         # the freed slot (not kids[0]'s)
    h.at(4).up(aps_try(1), kids[0])         # its retry: its wait was kept
    assert h.sent() == [(kids[0], 4)]


def test_a_child_that_leaves_before_the_send_is_not_hinted_and_forgotten(h):
    """Checked again in the task: gone, its slot is cleared (its wait too), and a later frame
    after it is back starts over."""
    h.at(10).up(aps_try(7))
    h.at(12).lib.h_frame(CHILD, CHILD, COORD, 99, 1, aps_try(7), 11)
    h.child(CHILD, False)
    h.fire()
    assert h.sent() == []
    h.child(CHILD)
    h.at(13).up(aps_try(7))                 # a try again (its first one was forgotten)
    assert h.sent() == []
    h.at(15).up(aps_try(7))
    assert h.sent() == [(CHILD, 15)]


# NWK_addr_req

@pytest.mark.parametrize("dst, fc", [(0xFFFD, 0x08), (0xFFFF, 0x08), (COORD, 0x00), (COORD, 0x40)],
                         ids=["rx_on", "all", "unicast", "unicast_ack"])
def test_the_childs_nwk_addr_req_for_the_trust_centre_is_a_hint(h, dst, fc):
    h.at(5).up(aps_addr_req(fc=fc), CHILD, dst)
    assert h.sent() == [(CHILD, 5)]


@pytest.mark.parametrize("aps", [
    aps_addr_req(OTHER_IEEE),                       # another device's address
    aps_addr_req(fc=0x28),                          # APS-secured
    aps_addr_req(fc=0x0C),                          # group delivery
    aps_addr_req(fc=0x88),                          # extended header
    aps_addr_req(cluster=0x0001),                   # IEEE_addr_req
    aps_addr_req(cluster=0x8000),                   # NWK_addr_rsp
    aps_addr_req(profile=0x0104),                   # not ZDO
    aps_addr_req(endpoint=0x01),
    aps_addr_req(tail=b""),                         # no request type
], ids=["other_ieee", "aps_secured", "group", "ext_header", "ieee_addr_req", "rsp", "zha",
        "endpoint", "short"])
def test_other_zdo_frames_are_no_hint(h, aps):
    h.at(5).up(aps, CHILD, 0xFFFD)
    assert h.sent() == []


@pytest.mark.parametrize("mac_src", [UPSTREAM, 0xFFFF], ids=["relayed", "not_mac_unicast"])
def test_a_nwk_addr_req_relayed_by_another_router_is_no_hint(h, mac_src):
    """The child's broadcast heard again from a router that rebroadcast it, or another
    parent's child: MAC source != NWK source. Or it came MAC-broadcast (the glue gives 0xFFFF
    then): an end device sends its broadcasts MAC-unicast to its parent."""
    h.at(5).frame(mac_src, CHILD, 0xFFFD, aps_addr_req())
    h.at(6).frame(mac_src, CHILD, COORD, aps_try(7))
    h.at(8).frame(mac_src, CHILD, COORD, aps_try(7))
    assert h.sent() == []


# the bounds

def model_gaps(trigger_times: list[int]) -> list[int]:
    """The hint times for a single child that signals at these times (the router-wide budget
    never binds for one child: 7 hints in the first 2 h): each whole hour since its last signal
    or hint takes one doubling back; frames coming down change nothing."""
    out, level, last, signal = [], 0, None, None
    for t in trigger_times:
        if signal is not None:
            level = max(0, level - (t - signal) // GAP_MAX)
        signal = t
        if level and t - last < gap(level):
            continue
        out.append(t)
        last, level = t, min(level + 1, 7)
    return out


def test_a_child_that_keeps_asking_gets_gaps_that_double_up_to_an_hour(h):
    """A remote that repeats its NWK_addr_req every 3 s for 13 h behind a route no hint can
    repair: 7 hints in the first 2 h, then one an hour."""
    times = list(range(0, 13 * 3600, 3))
    for t in times:
        h.at(t).up(aps_addr_req(), CHILD, 0xFFFD)
    got = [t for _, t in h.sent()]
    assert got == model_gaps(times)
    assert got[:8] == [0, 60, 180, 420, 900, 1860, 3780, 7380]
    assert len([t for t in got if t < 7200]) == 7
    assert all(b - a == GAP_MAX for a, b in zip(got[6:], got[7:]))


def test_frames_coming_down_do_not_start_the_gaps_over(h):
    """Soon after a hint or a whole gap after it: the gaps stay (only time without a signal
    takes them back)."""
    h.at(0).up(aps_addr_req(), CHILD, 0xFFFD)           # 1st hint: a gap of 60 s
    h.at(30).down()
    h.at(61).up(aps_addr_req(), CHILD, 0xFFFD)           # 2nd: 120 s
    h.at(100).down()
    h.at(150).up(aps_addr_req(), CHILD, 0xFFFD)          # held back
    assert [t for _, t in h.sent()] == [0, 61]
    h.at(181).down()                                     # 120 s after the 2nd
    h.at(182).up(aps_addr_req(), CHILD, 0xFFFD)          # 3rd: 240 s
    h.at(400).down()
    h.at(421).up(aps_addr_req(), CHILD, 0xFFFD)          # held back
    h.at(422).up(aps_addr_req(), CHILD, 0xFFFD)
    assert [t for _, t in h.sent()] == [0, 61, 182, 422]


@pytest.mark.parametrize("cadence, hints, at", [
    (30, 11, [2, 62, 182, 422, 902, 1862, 3782, 7382]),
    (120, 11, [2, 242, 482, 722, 1202, 2162, 4082, 7682]),
    (300, 11, [2, 602, 1202, 1802, 2402, 3602, 6002, 9602]),
    (900, 9, [2, 1802, 3602, 5402, 7202, 9002, 12602, 16202]),
], ids=["30s", "120s", "300s", "900s"])
def test_a_child_that_keeps_losing_some_acks_still_backs_off(h, cadence, hints, at):
    """One ACK-requested frame every cadence s for 6 h, every other one answered, the others
    not (the coordinator's ACK lost upstream, a retry 2 s later): the hints go as for a dead
    route, settling at one an hour (a start over at any frame down a whole gap after the hint
    gave one per lost ACK, or the router-wide budget's 6 an hour)."""
    for k in range(6 * 3600 // cadence):
        t = cadence * k
        if k % 2:
            h.at(t).up(aps_try(k & 0xFF))
            h.down()
        else:
            retry_pair(h, t, ctr=k & 0xFF)
    got = [t for _, t in h.sent()]
    assert got == model_gaps([2 * cadence * k + 2 for k in range(3 * 3600 // cadence)])
    assert len(got) == hints and got[:8] == at
    assert all(b - a >= GAP_MAX for a, b in zip(got[6:], got[7:]))


def test_a_child_that_keeps_asking_while_answered_backs_off(h):
    """A remote that repeats its NWK_addr_req every 7 s for 3 h, the coordinator's answer
    coming down 2 s after each: as a dead route (each answer once started the gaps over)."""
    times = list(range(0, 3 * 3600, 7))
    for t in times:
        h.at(t).up(aps_addr_req(), CHILD, 0xFFFD)
        h.at(t + 2).down(aps=bytes([0x08, 0x00, 0x00, 0x80, 0x00, 0x00, 0x00, 0x92]))
    got = [t for _, t in h.sent()]
    assert got == model_gaps(times)
    assert got == [0, 63, 189, 434, 917, 1883, 3808, 7413]


@pytest.mark.parametrize("quiet, level", [(3599, 4), (3600, 3), (7199, 3), (7200, 2),
                                          (4 * 3600, 0), (30 * 3600, 0)])
def test_each_hour_without_a_signal_takes_one_doubling_back(h, quiet, level):
    """Hints at 0, 60, 180 and 420 s (a gap of 480 s next), then quiet s without a signal
    (frames coming down meanwhile): the next signal gets its hint at once, and the gaps after it
    are those one doubling on from the level left."""
    for t in range(0, 421, 3):
        h.at(t).up(aps_addr_req(), CHILD, 0xFFFD)
    assert [t for _, t in h.sent()] == [0, 60, 180, 420]
    for t in range(420 + 600, 420 + quiet, 600):
        h.at(t).down()
    start = 420 + quiet
    for t in range(start, start + 2 * GAP_MAX, 3):
        h.at(t).up(aps_addr_req(), CHILD, 0xFFFD)
    got = [t - start for _, t in h.sent()][4:7]
    assert got == [0, gap(level + 1), gap(level + 1) + gap(level + 2)]


def test_one_hint_after_a_long_quiet_time_goes_at_once(h):
    """A hint, then 10 h without a signal (the 16-bit clock of the study's prototype held a
    hint back from 9.1 h to 18.2 h after the last one), and 18.2 h + 30 s (where a 16-bit clock
    sees 30 s): the next dead route gets its hint at once."""
    h.at(100).up(aps_addr_req(), CHILD, 0xFFFD)
    for t in (100 + 10 * 3600, 100 + 10 * 3600 + 65536 + 30):
        retry_pair(h, t)
        h.at(t + 3).down()
    assert [t for _, t in h.sent()] == [100, 100 + 10 * 3600 + 2, 100 + 10 * 3600 + 65536 + 32]


def test_a_gap_counts_on_the_32_bit_clock_while_no_hint_can_go(h):
    """Hints up to the hour's gap, then no buffer for 18 h while the child keeps asking every
    30 min (a signal each half hour: its doublings stay): with buffers again, the next signal,
    18.2 h + 30 s after the last hint (where a 16-bit clock sees 30 s), gets its hint at once."""
    for t in range(0, 4000, 3):
        h.at(t).up(aps_addr_req(), CHILD, 0xFFFD)
    last = 3780
    assert [t for _, t in h.sent()] == model_gaps(list(range(0, 4000, 3))) == \
        [0, 60, 180, 420, 900, 1860, last]
    h.lib.h_no_buffer(1 << 20)
    for t in range(last + 1800, last + 65536, 1800):
        h.at(t).up(aps_addr_req(), CHILD, 0xFFFD)
        while h.fire():
            pass
    assert len(h.sent()) == 7 and h.lib.h_no_buffer_calls() > 0
    h.lib.h_no_buffer(0)
    h.at(last + 65536 + 30).up(aps_addr_req(), CHILD, 0xFFFD)
    assert [t for _, t in h.sent()][7:] == [last + 65536 + 30]


def test_the_gaps_count_across_the_32_bit_clocks_wrap(h):
    start = 0xFFFFFFF0
    h.at(start).up(aps_addr_req(), CHILD, 0xFFFD)
    h.at(start + GAP - 1).up(aps_addr_req(), CHILD, 0xFFFD)      # past 2^32, 59 s on
    assert len(h.sent()) == 1
    h.at(start + GAP).up(aps_addr_req(), CHILD, 0xFFFD)
    assert [t for _, t in h.sent()] == [start, (start + GAP) & 0xFFFFFFFF]


def test_the_router_wide_budget(tmp_path):
    """Four children with dead routes, asking again and again: four hints at once, then one
    every 10 minutes for all of them, though their own gaps are over long before."""
    h = Hint(tmp_path)
    kids = [0x4B21 + k for k in range(4)]
    for k in kids:
        h.child(k)

    def ask(t: int) -> int:
        n = len(h.sent())
        for k in kids:
            h.at(t).up(aps_addr_req(), k, 0xFFFD)
        return len(h.sent()) - n

    assert ask(0) == 4 and sorted(c for c, _ in h.sent()) == kids
    assert [ask(t) for t in (GAP, 2 * GAP, REFILL - 1)] == [0, 0, 0]
    assert [ask(t) for t in (REFILL, REFILL + 1, 2 * REFILL - 1, 2 * REFILL)] == [1, 0, 0, 1]
    assert ask(6 * REFILL) == 4                       # back to the whole budget


def test_more_children_than_slots_do_not_get_round_the_budget(tmp_path):
    """Eight children asking every 3 s for 2 h, four slots: a child that gets a slot back
    starts its gaps over, but the router-wide budget holds."""
    h = Hint(tmp_path)
    kids = [0x4B21 + k for k in range(8)]
    for k in kids:
        h.child(k)
    for t in range(0, 7200, 3):
        for k in kids:
            h.at(t).up(aps_addr_req(), k, 0xFFFD)
    assert len(h.sent()) == BUDGET + (7200 - 1) // REFILL      # 4 at once, one per refill


def test_more_children_than_slots(tmp_path):
    """A slot each for the children heard from last: a fifth takes the slot of the one heard
    from longest ago, which loses its wait for a retry (and its gaps)."""
    h = Hint(tmp_path)
    kids = [0x4B21 + k for k in range(5)]
    for k in kids:
        h.child(k)
    h.at(0).up(aps_try(1), kids[0])
    for k in kids[1:4]:
        h.at(1).up(aps_try(1), k)
    h.at(2).up(aps_try(1), kids[0])         # its retry: the four slots in use
    assert h.sent() == [(kids[0], 2)]
    h.at(3).up(aps_try(1), kids[4])         # takes kids[1]'s slot (heard from at 1)
    h.at(3).up(aps_try(1), kids[1])         # its try was forgotten: a try again (kids[2]'s slot)
    h.at(5).up(aps_try(1), kids[4])         # kept: its retry
    assert h.sent() == [(kids[0], 2), (kids[4], 5)]


def test_a_child_in_the_slot_of_another_starts_with_no_gap(tmp_path):
    """The slot of a child hinted about a moment ago (its gap of 60 s running) goes to a fifth
    child: that one's first signal gets its hint at once, nothing of the other's gaps kept."""
    h = Hint(tmp_path)
    kids = [0x4B21 + k for k in range(5)]
    for k in kids:
        h.child(k)
    h.at(0).up(aps_addr_req(), kids[0], 0xFFFD)
    for k in kids[1:4]:
        h.at(1).up(aps_try(1), k)
    h.at(2).up(aps_addr_req(), kids[4], 0xFFFD)        # takes kids[0]'s slot (heard from at 0)
    assert h.sent() == [(kids[0], 0), (kids[4], 2)]


def test_no_buffer_is_tried_again_inside_a_remotes_retry_and_spends_nothing(h):
    h.lib.h_no_buffer(2)
    h.at(10).up(aps_try(7))
    h.at(12).lib.h_frame(CHILD, CHILD, COORD, 200, 1, aps_try(7), 11)
    assert h.fire() == 1 and h.sent() == [] and h.lib.h_delay() == SEND_RETRY_MS
    assert h.fire() == 1 and h.sent() == [] and h.lib.h_delay() == SEND_RETRY_MS
    assert h.fire() == 1 and h.sent() == [(CHILD, 12)] and h.lib.h_delay() == -1
    # a hint's gap only after one went: the next one 60 s on
    h.at(71).up(aps_addr_req(), CHILD, 0xFFFD)
    h.at(72).up(aps_addr_req(), CHILD, 0xFFFD)
    assert h.sent() == [(CHILD, 12), (CHILD, 72)]


def test_no_buffer_for_a_while_gives_up_and_the_next_signal_tries_again(h):
    h.lib.h_no_buffer(100)
    h.at(10).up(aps_try(7))
    h.at(12).up(aps_try(7))
    while h.fire():
        pass
    assert h.lib.h_no_buffer_calls() == SEND_TRIES and h.sent() == []
    h.lib.h_no_buffer(0)
    h.at(14).up(aps_try(7))                 # retry 2: nothing was spent
    assert h.sent() == [(CHILD, 14)]


def test_the_neighbour_table_is_read_only_for_a_childs_signals(h):
    """Every secured frame passes the hint: the table only for frames from their source that
    are a try or a NWK_addr_req, and at a send."""
    for k in range(50):
        h.at(k).frame(UPSTREAM, COORD, 0x1234, aps_try(k))       # relayed downstream
        h.frame(0x1234, 0x1234, COORD, aps_no_ack(k))            # a press of someone
        h.frame(UPSTREAM, UPSTREAM, 0xFFFC, b"\x08", data=False)  # a link status
    assert h.lib.h_child_checks() == 0


@pytest.mark.parametrize("seed", range(6))
def test_random_sequences_keep_the_bounds(tmp_path, seed):
    """Children join and leave, try, retry, ask, get frames down, buffers run out, time goes on
    in steps of every size: every hint is for a child of that moment (Hint.sent), a child's
    hints are at least 60 s apart, and in any span the router sends no more than the budget
    allows."""
    rnd = random.Random(seed)
    h = Hint(tmp_path)
    kids = [0x4B21 + k for k in range(rnd.randint(2, 7))]
    member = {k: False for k in kids}
    t = rnd.randint(0, 0xFFFFFFFF)
    ctr = {k: 0 for k in kids}
    for _ in range(4000):
        t += rnd.choice((0, 1, 2, 2, 3, 30, 61, 700, 40000))
        h.at(t)
        k = rnd.choice(kids)
        e = rnd.random()
        if e < 0.05:
            member[k] = not member[k]
            h.child(k, member[k])
        elif e < 0.4:
            if rnd.random() < 0.5:
                ctr[k] = (ctr[k] + 1) & 0xFF
            h.up(aps_try(ctr[k]), k)
        elif e < 0.5:
            h.up(aps_addr_req(), k, 0xFFFD)
        elif e < 0.75:
            h.down(k)
        elif e < 0.8:
            h.lib.h_no_buffer(rnd.randint(0, 6))
        else:
            h.fire()
    sent = [(c, t0) for c, t0 in h.sent()]
    for k in kids:
        times = [t0 for c, t0 in sent if c == k]
        assert all((b - a) & 0xFFFFFFFF >= GAP for a, b in zip(times, times[1:])), k
    all_times = [t0 for _, t0 in sent]
    for i in range(len(all_times)):
        for j in range(i + 1, len(all_times)):
            span = (all_times[j] - all_times[i]) & 0xFFFFFFFF
            assert j - i + 1 <= BUDGET + span // REFILL, (i, j, span)


def test_a_signal_held_back_by_its_gap_counts(h):
    """Hints at 0, 60 and 180 s (a gap of 240 s next), a signal at 200 s held back by it, then
    none until 3790 s: less than an hour after that one, so no doubling back (the next gap is
    480 s, not 240)."""
    for t in range(0, 181, 3):
        h.at(t).up(aps_addr_req(), CHILD, 0xFFFD)
    h.at(200).up(aps_addr_req(), CHILD, 0xFFFD)
    assert [t for _, t in h.sent()] == [0, 60, 180]
    for t in range(3790, 3790 + 1000, 3):
        h.at(t).up(aps_addr_req(), CHILD, 0xFFFD)
    assert [t for _, t in h.sent()][3:5] == [3790, 3790 + 480]


@pytest.mark.parametrize("seed", range(6))
def test_random_sequences_keep_a_childs_long_run_bound(tmp_path, seed):
    """Up to four children that stay (each keeps its slot): tries answered or not (one or two
    retries, a frame down between now and then), address requests answered or not, frames
    down, buffers running out and sends going late, mostly minutes apart, now and then an hour:
    in any span of L s from one hint about a child to another there are at most 7 + L / 3600 of
    them (a child that loses only some of its ACKs gets no more than one whose route is dead;
    a start over at a frame down a gap after the hint broke it in most of these seeds)."""
    rnd = random.Random(100 + seed)
    h = Hint(tmp_path)
    kids = [0x4B21 + k for k in range(rnd.randint(1, 4))]
    for k in kids:
        h.child(k)
    h.at(rnd.randint(0, 0xFFFFFFFF))
    ctr = {k: 0 for k in kids}
    for _ in range(3000):
        t = h.t + rnd.choice((1, 30, 120, 300, 300, 600, 3600))
        k = rnd.choice(kids)
        e = rnd.random()
        if e < 0.45:
            ctr[k] = (ctr[k] + 1) & 0xFF
            h.at(t).up(aps_try(ctr[k]), k)
            if rnd.random() < 0.5:
                h.down(k)
            else:
                for dt in (2, 4)[:rnd.randint(1, 2)]:
                    h.at(t + dt).up(aps_try(ctr[k]), k)
                    if rnd.random() < 0.3:
                        h.down(k)
        elif e < 0.6:
            h.at(t).up(aps_addr_req(), k, 0xFFFD)
            if rnd.random() < 0.5:
                h.at(t + rnd.randint(0, 3)).down(k)
        elif e < 0.8:
            h.at(t).down(k)
        elif e < 0.85:
            h.at(t).lib.h_no_buffer(rnd.randint(0, 6))
        else:
            h.at(t).fire()
    sent = h.sent()
    assert len(sent) > 300
    for k in kids:
        times = [t0 for c, t0 in sent if c == k]
        for i in range(len(times)):
            for j in range(i + 1, len(times)):
                span = (times[j] - times[i]) & 0xFFFFFFFF
                assert j - i + 1 <= 7 + span // GAP_MAX, (k, i, j, span)


# --- the bench aid (debug builds) ------------------------------------------------------------

def bench(target: int, frames: int, minutes: int, ack_only: bool = False) -> int:
    return target | frames << 16 | minutes << 24 | (BENCH_ACK_ONLY if ack_only else 0)


def test_the_bench_drops_the_frames_for_its_address_and_counts_them(hd):
    hd.at(0).lib.h_bench(bench(0x1234, 2, 5))
    assert hd.down(0x1234) and hd.lib.h_bench_value() == bench(0x1234, 1, 5)
    assert not hd.down(0x2345)                              # another address
    assert not hd.frame(0x1234, 0x1234, COORD, aps_try(1))  # from it, not for it
    assert hd.down(0x1234) and hd.lib.h_bench_value() == 0
    assert not hd.down(0x1234)


def test_the_bench_drop_ends_when_its_time_is_up(hd):
    hd.at(1000).lib.h_bench(bench(0x1234, 0xFF, 1))
    for t in range(1000, 1060, 7):
        assert hd.at(t).down(0x1234)
    assert hd.lib.h_bench_value() == bench(0x1234, 0xFF, 1)       # no count
    assert not hd.at(1060).down(0x2345)                            # any frame after the time
    assert hd.lib.h_bench_value() == 0
    assert not hd.down(0x1234)


def test_the_bench_can_drop_aps_acks_only(hd):
    hd.at(0).lib.h_bench(bench(0x1234, 0xFF, 10, ack_only=True))
    assert hd.down(0x1234, aps=aps_ack(5))
    assert not hd.down(0x1234, aps=aps_try(5))
    assert not hd.frame(UPSTREAM, COORD, 0x1234, aps_ack(5), data=False)   # a NWK command


@pytest.mark.parametrize("value", [0, bench(0x1234, 0, 5), bench(0x1234, 3, 0)],
                         ids=["zero", "no_frames", "no_minutes"])
def test_a_bench_write_without_frames_or_minutes_ends_it(hd, value):
    hd.at(0).lib.h_bench(bench(0x1234, 3, 5))
    hd.lib.h_bench(value)
    assert hd.lib.h_bench_value() == 0
    assert not hd.down(0x1234)


def test_what_the_bench_drops_the_hint_does_not_see(hd):
    """As the child's parent (the self black hole of the bench plan): the coordinator's ACK
    for the try vanishes, the retry gets the hint, the ACK for the retry comes through."""
    hd.at(0).lib.h_bench(bench(CHILD, 1, 5, ack_only=True))
    hd.at(10).up(aps_try(7))
    assert hd.down(CHILD, aps=aps_ack(7))
    hd.at(12).up(aps_try(7))
    assert hd.sent() == [(CHILD, 12)]
    assert not hd.down(CHILD, aps=aps_ack(7))


def test_the_bench_sends_one_hint_at_once_for_any_address(hd):
    """No child check, no gaps: to see what the coordinator does with a hint from a router that
    is not on its route."""
    for _ in range(3):
        hd.lib.h_bench(BENCH_SEND_NOW | 0x6A5B)
        assert hd.lib.h_bench_value() == 0
        assert hd.fire() == 1
    n = 4096                                # not Hint.sent(): that one wants children only
    out, at, was = (ctypes.c_uint16 * n)(), (ctypes.c_uint32 * n)(), (ctypes.c_uint8 * n)()
    assert hd.lib.h_sent(out, at, was, n) == 3 and list(out[:3]) == [0x6A5B] * 3


# --- the stub ---------------------------------------------------------------------------------

RELAY = "A;B;RB0;"


def dl(proc: StubProc, *args) -> dict:
    res = proc.exec(" ".join(("dlhint",) + tuple(str(a) for a in args)))
    assert res.ok, res
    return res.payload


def stub_frame(proc: StubProc, mac_src: int, nwk_src: int, nwk_dst: int, seq: int, aps: bytes,
               data: int = 1) -> bool:
    p = dl(proc, "frame", f"0x{mac_src:04X}", f"0x{nwk_src:04X}", f"0x{nwk_dst:04X}", seq, data,
           aps.hex() or "-")
    assert proc.exec("poll 1").ok
    return p["dropped"] == "1"


def hints(device: Device) -> list[dict]:
    return [e.payload for e in device._events if e.kind == "nwk_status"]


def at_ms(device: Device, now: list[int], t_ms: int) -> None:
    """Moves the stub's clock to t_ms (from the start of the run)."""
    assert t_ms >= now[0]
    if t_ms > now[0]:
        device.step_time(t_ms - now[0])
    now[0] = t_ms


def test_stub_the_incident_with_a_hint_at_the_first_retry():
    """The recorded incident's timings (ms), invented addresses: 6 presses with no answer (no
    hint: missed Default Responses are not counted), the check-in and its retries at +2.007 s
    and +4.006 s (the hint at the first, nothing at the second), then the remote's NWK_addr_req
    114 s later (a second hint: the coordinator did not repair, the gap of 60 s is over)."""
    proc = StubProc(device_config=RELAY).start()
    try:
        device = Device(proc)
        now = [0]
        dl(proc, "child", f"0x{CHILD:04X}", 1)
        seq = 120
        for k in range(6):                                     # 12:49:47 .. 13:14:47, 300 s apart
            at_ms(device, now, 1000 + 300_000 * k)
            seq += 1
            stub_frame(proc, CHILD, CHILD, COORD, seq, aps_no_ack(130 + k))
        assert hints(device) == []
        check_in = 1000 + 300_000 * 5 + 184_265                # 13:17:51.715
        for i, dt in enumerate((0, 2007, 4006)):
            at_ms(device, now, check_in + dt)
            stub_frame(proc, CHILD, CHILD, COORD, 128 + i, aps_try(144))
            assert len(hints(device)) == (0 if i == 0 else 1)
        assert hints(device) == [{"dst": "0x0000", "status": "0x02", "addr": f"0x{CHILD:04X}"}]
        at_ms(device, now, check_in + 115_736)                 # 13:19:47.451
        stub_frame(proc, CHILD, CHILD, 0xFFFD, 132, aps_addr_req())
        assert len(hints(device)) == 2
    finally:
        proc.stop()


def test_stub_a_healthy_child_gets_no_hint():
    """Presses and answered APS-ACK-requested frames (the ACK 30 ms after each), a report and
    the child's MAC copies, for a simulated day: no hint."""
    proc = StubProc(device_config=RELAY).start()
    try:
        device = Device(proc)
        now = [0]
        dl(proc, "child", f"0x{CHILD:04X}", 1)
        seq = 0
        for k in range(150):
            t = 600_000 * k
            at_ms(device, now, t)
            seq = (seq + 1) & 0xFF
            stub_frame(proc, CHILD, CHILD, COORD, seq, aps_no_ack(k & 0xFF))
            stub_frame(proc, UPSTREAM, COORD, CHILD, k & 0xFF, aps_no_ack(k & 0xFF))
            seq = (seq + 1) & 0xFF
            stub_frame(proc, CHILD, CHILD, COORD, seq, aps_try((k + 1) & 0xFF))
            stub_frame(proc, CHILD, CHILD, COORD, seq, aps_try((k + 1) & 0xFF))   # a MAC copy
            at_ms(device, now, t + 30)
            stub_frame(proc, UPSTREAM, COORD, CHILD, k & 0xFF, aps_ack((k + 1) & 0xFF))
        assert hints(device) == []
    finally:
        proc.stop()


def test_stub_no_buffer_and_a_child_that_left():
    proc = StubProc(device_config=RELAY).start()
    try:
        device = Device(proc)
        dl(proc, "child", f"0x{CHILD:04X}", 1)
        dl(proc, "no_buffer", 1)
        stub_frame(proc, CHILD, CHILD, COORD, 1, aps_try(9))
        device.step_time(2000)
        stub_frame(proc, CHILD, CHILD, COORD, 2, aps_try(9))
        assert [e.kind for e in device._events if e.kind.startswith("nwk_status")] == \
            ["nwk_status_no_buffer"]
        device.step_time(SEND_RETRY_MS)
        assert proc.exec("poll 1").ok
        assert len(hints(device)) == 1
        dl(proc, "child", f"0x{CHILD2:04X}", 1)
        stub_frame(proc, CHILD2, CHILD2, COORD, 3, aps_try(4))
        device.step_time(2000)
        dl(proc, "child", f"0x{CHILD2:04X}", 0)
        stub_frame(proc, CHILD2, CHILD2, COORD, 4, aps_try(4))
        assert len(hints(device)) == 1
    finally:
        proc.stop()


def test_stub_bench():
    proc = StubProc(device_config=RELAY).start()
    try:
        device = Device(proc)
        assert dl(proc, "bench", bench(0x1234, 2, 1))["bench"] == f"0x{bench(0x1234, 2, 1):08X}"
        assert stub_frame(proc, UPSTREAM, COORD, 0x1234, 1, aps_ack(1))
        assert dl(proc, "bench")["bench"] == f"0x{bench(0x1234, 1, 1):08X}"
        device.step_time(60_000)
        assert not stub_frame(proc, UPSTREAM, COORD, 0x1234, 2, aps_ack(1))
        assert dl(proc, "bench")["bench"] == "0x00000000"
        assert dl(proc, "bench", BENCH_SEND_NOW | 0x6A5B)["bench"] == "0x00000000"
        assert proc.exec("poll 1").ok
        assert hints(device) == [{"dst": "0x0000", "status": "0x02", "addr": "0x6A5B"}]
    finally:
        proc.stop()


@pytest.mark.parametrize("args", ["", "frame 1 2 3 4 5", "frame 0x10000 1 2 3 1 -",
                                  "frame 1 2 3 4 2 -", "frame 1 2 3 4 1 4", "frame 1 2 3 4 1 zz",
                                  "child 0x1234", "child 0x1234 2", "no_buffer x", "bench 1 2",
                                  "other"])
def test_stub_dlhint_usage(args):
    proc = StubProc(device_config=RELAY).start()
    try:
        assert not proc.exec(f"dlhint {args}").ok
    finally:
        proc.stop()


# --- the build -------------------------------------------------------------------------------

BOARDS = {   # board.mk's variables of each kind of build (test_mgmt_rtg_rsp.py's): the ZDMS16-2's
    # two on the 1 MB map (OTA_LINK_VARS: FLASH_MAP=1M, the normal build and TRANSITION=1)
    "plain": {"DEVICE_TYPE": "router"},
    "ts110e": {"DEVICE_TYPE": "router", "DIMMER_ONLY": "1", "HK_DIMMER": "1"},
    "zdms16_2": {"DEVICE_TYPE": "router", "DIMMER_ONLY": "1", "SECONDARY_MCU_IMAGE": "1",
                 "FLASH_MAP": "1M"},
    "zdms16_2_transition": {"DEVICE_TYPE": "router", "DIMMER_ONLY": "1", "SECONDARY_MCU_IMAGE": "1",
                            "FLASH_MAP": "1M", "TRANSITION": "1"},
}
HAS_HINT = {"plain": True, "ts110e": True, "zdms16_2": True, "zdms16_2_transition": False}


def make_db(**overrides) -> dict:
    """The Telink Makefile's variables (make's database, nothing built), COMMON_SOURCES too."""
    args = [f"{k}={v}" for k, v in overrides.items()]
    out = subprocess.run(["make", "-s", "-C", str(TELINK_DIR), "-pn", "help", *args],
                         capture_output=True, text=True, timeout=60).stdout
    got = {}
    for line in out.splitlines():
        m = re.match(r"^(LNK_FLAGS|TELINK_SOURCES|COMMON_SOURCES|DEVICE_DEFS) :?= (.*)$", line)
        if m:
            got[m.group(1)] = m.group(2).split()
    assert set(got) == {"LNK_FLAGS", "TELINK_SOURCES", "COMMON_SOURCES", "DEVICE_DEFS"}, got
    return got


@pytest.mark.parametrize("board", BOARDS)
@pytest.mark.parametrize("device_type", ["router", "end_device"])
def test_the_makefile_has_the_hint_in_every_router_but_the_zdms16_2_transition(board, device_type):
    """The ZDMS16-2's normal build on the 1 MB map has it, its transition build leaves it out,
    the stack's other wraps kept: A's link status, B's periodic save (and the transition's
    NVMIG_FROM_512K and NO_MCU_FLASHER, which change none of them)."""
    v = make_db(**{**BOARDS[board], "DEVICE_TYPE": device_type})
    has = HAS_HINT[board] and device_type == "router"
    assert ("-DNO_DOWNLINK_HINT" in v["DEVICE_DEFS"]) == (not HAS_HINT[board])   # as NO_MGMT_RTG_RSP
    assert ("-DDOWNLINK_HINT" in v["DEVICE_DEFS"]) == has
    assert ("hal/downlink_hint.c" in v["TELINK_SOURCES"]) == has
    assert ("../../src/zigbee/downlink_hint.c" in v["COMMON_SOURCES"]) == has
    assert ("--wrap=ss_nwkDecryptFrame" in v["LNK_FLAGS"]) == has
    assert v["LNK_FLAGS"].count("--wrap=ss_nwkDecryptFrame") <= 1
    assert v["LNK_FLAGS"].count("--wrap=zdo_ssInfoUpdate") == 1
    assert v["LNK_FLAGS"].count("--wrap=tl_zbNwkLinkStatusStart") == (device_type == "router")
    assert ("-DNVMIG_FROM_512K" in v["DEVICE_DEFS"]) == ("TRANSITION" in BOARDS[board])
    assert ("-DNO_MCU_FLASHER" in v["DEVICE_DEFS"]) == ("TRANSITION" in BOARDS[board])


def check_line(**overrides) -> str:
    args = [f"{k}={v}" for k, v in overrides.items()]
    res = subprocess.run(["make", "-s", "-C", str(TELINK_DIR), "-n", "check-downlink-hint", *args],
                         capture_output=True, text=True, timeout=60)
    out = res.stdout
    if "check_downlink_hint_symbols.py" not in out:
        # CI has no SDK / tc32 toolchain under telink_tools: the Makefile stops before the rule
        if not (TC32_BIN / "tc32-elf-gcc").is_file() or not LIB_ROUTER.is_file():
            pytest.skip("no tc32 toolchain or SDK at telink_tools")
        raise AssertionError("make -n check-downlink-hint printed no check line:\n" + out +
                             res.stderr)
    line = " ".join(out[out.index("check_downlink_hint_symbols.py"):].replace("\\\n", " ").split())
    return line.splitlines()[0]


@pytest.mark.parametrize("board", BOARDS)
@pytest.mark.parametrize("mcu_dump", ["0", "1"])
def test_every_board_build_checks_its_elf_the_right_way(board, mcu_dump):
    hint = "--hint" if HAS_HINT[board] else "--no-hint"
    kind = "--debug" if mcu_dump == "1" else "--release"
    line = check_line(**BOARDS[board], MCU_DUMP=mcu_dump)
    assert f" {hint} {kind} ../../build/telink/tlc_switch.elf" in line
    ed = check_line(**{**BOARDS[board], "DEVICE_TYPE": "end_device"}, MCU_DUMP=mcu_dump)
    assert f" --no-hint {kind} " in ed


def test_the_build_and_the_ota_files_run_the_check():
    text = (TELINK_DIR / "Makefile").read_text()
    for target in ("build", "ota"):
        deps = re.search(rf"^{target}: (.*)$", text, re.M).group(1).split()
        assert "check-downlink-hint" in deps, target


def fake_nm(tmp_path: Path, listing: str) -> str:
    out = tmp_path / "listing.txt"
    out.write_text(listing)
    nm = tmp_path / "nm"
    nm.write_text(f"#!/bin/sh\ncat '{out}'\n")
    nm.chmod(0o755)
    return str(nm)


RELEASE = """\
00005704 T __wrap_ss_nwkDecryptFrame
00027074 T ss_nwkDecryptFrame
0000e6bc T downlink_hint_nwk_frame
000056e4 T downlink_hint_send
00025b60 T nwkRouteDiscStatusCodeSend
"""
DEBUG = RELEASE + """\
00847028 B g_downlink_hint_bench
0000f2a4 T downlink_hint_bench_drop
0000f250 T downlink_hint_bench_on_write
"""
NONE = """\
00027074 T ss_nwkDecryptFrame
00025b60 T nwkRouteDiscStatusCodeSend
"""


@pytest.mark.parametrize("listing, args, ok", [
    (RELEASE, ("--hint", "--release"), True), (DEBUG, ("--hint", "--debug"), True),
    (NONE, ("--no-hint", "--release"), True), (NONE, ("--no-hint", "--debug"), True),
    (DEBUG, ("--hint", "--release"), False),        # the bench aid in a release
    (RELEASE, ("--hint", "--debug"), False),
    (NONE, ("--hint", "--release"), False), (RELEASE, ("--no-hint", "--release"), False),
    (DEBUG, ("--no-hint", "--debug"), False),
    (RELEASE.replace("downlink_hint_send", "x"), ("--hint", "--release"), False),
], ids=["release", "debug", "none", "none_debug", "bench_in_release", "debug_without_bench",
        "missing", "unwanted", "unwanted_debug", "part_missing"])
def test_the_elf_check(tmp_path, listing, args, ok):
    res = subprocess.run([sys.executable, "-I", str(CHECK), "--nm", fake_nm(tmp_path, listing),
                          *args, str(tmp_path / "fw.elf")], capture_output=True, text=True)
    assert (res.returncode == 0) == ok, res.stdout + res.stderr


def tc32_object(tmp_path: Path, source: str, **overrides) -> Path:
    """One source compiled by the Makefile's own command for it, with these variables."""
    if not ((TC32_BIN / "tc32-elf-gcc").is_file() and LIB_ROUTER.is_file()):
        pytest.skip("no tc32 toolchain or SDK at telink_tools")
    obj = {"glue": "../../build/telink/telink/hal/downlink_hint.o",
           "portable": "../../build/telink/common/zigbee/downlink_hint.o"}[source]
    args = [f"{k}={v}" for k, v in overrides.items()]
    out = subprocess.run(["make", "-s", "-C", str(TELINK_DIR), "-n", "-B", obj, *args],
                         capture_output=True, text=True, timeout=60).stdout
    cmd = [line for line in out.splitlines() if "tc32-elf-gcc" in line and " -c " in line]
    assert len(cmd) == 1, out
    o = tmp_path / f"{source}_{'_'.join(args)}.o"
    res = subprocess.run(cmd[0].replace(f"-o {obj}", f"-o {o}"), shell=True, cwd=TELINK_DIR,
                         capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
    return o


def nm_of(path: Path) -> dict[str, str]:
    out = subprocess.run([str(TC32_BIN / "tc32-elf-nm"), str(path)], capture_output=True,
                         text=True, check=True).stdout
    return {line.split()[-1]: line.split()[-2] for line in out.splitlines() if line.split()}


@pytest.mark.parametrize("board", ["ts110e", "zdms16_2"])
@pytest.mark.parametrize("mcu_dump", ["0", "1"], ids=["release", "debug"])
def test_tc32_objects_of_the_dimmer_boards(tmp_path, board, mcu_dump):
    """The TS110E and the ZDMS16-2's normal build: the glue refers to what it declares itself
    (libzb_router.a has it, below), the bench aid only in a debug build, with -Os and no jump
    table (DIMMER_ONLY)."""
    ts = {**BOARDS[board], "MCU_DUMP": mcu_dump}
    glue = nm_of(tc32_object(tmp_path, "glue", **ts))
    portable = nm_of(tc32_object(tmp_path, "portable", **ts))
    for name in ("__real_ss_nwkDecryptFrame", "nwkRouteDiscStatusCodeSend", "g_secondCnt",
                 "nwk_neTblGetByShortAddr", "zb_buf_allocate", "ss_ib", "g_zbInfo",
                 "downlink_hint_nwk_frame"):
        assert glue.get(name) == "U", name
    assert glue.get("__wrap_ss_nwkDecryptFrame") == "T"
    assert portable.get("downlink_hint_nwk_frame") == "T"
    bench = {"downlink_hint_bench_drop", "g_downlink_hint_bench", "downlink_hint_bench_on_write"}
    assert (bench & set(portable)) == (bench if mcu_dump == "1" else set())
    assert ("downlink_hint_bench_drop" in glue) == (mcu_dump == "1")
    assert ("zb_buf_free" in glue) == (mcu_dump == "1")        # only the bench drops a frame


def test_the_glue_refuses_a_build_without_the_hint(tmp_path):
    """Compiled for the ZDMS16-2's transition anyway (NO_DOWNLINK_HINT) or an end device, it
    stops."""
    if not ((TC32_BIN / "tc32-elf-gcc").is_file() and LIB_ROUTER.is_file()):
        pytest.skip("no tc32 toolchain or SDK at telink_tools")
    obj = "../../build/telink/telink/hal/downlink_hint.o"
    out = subprocess.run(["make", "-s", "-C", str(TELINK_DIR), "-n", "-B", obj,
                          *[f"{k}={v}" for k, v in BOARDS["zdms16_2_transition"].items()]],
                         capture_output=True, text=True, timeout=60).stdout
    cmd = [line for line in out.splitlines() if "tc32-elf-gcc" in line and " -c " in line]
    assert len(cmd) == 1, out
    res = subprocess.run(cmd[0].replace(f"-o {obj}", f"-o {tmp_path / 'x.o'}"), shell=True,
                         cwd=TELINK_DIR, capture_output=True, text=True)
    assert res.returncode != 0 and "the downlink hint is for router builds" in res.stderr


def library_objects(tmp_path: Path) -> Path:
    if not ((TC32_BIN / "tc32-elf-ar").is_file() and LIB_ROUTER.is_file()):
        pytest.skip("no tc32 toolchain or SDK at telink_tools")
    d = tmp_path / "lib"
    d.mkdir()
    subprocess.run([str(TC32_BIN / "tc32-elf-ar"), "x", str(LIB_ROUTER)], cwd=d, check=True)
    return d


def test_the_library_has_what_the_glue_declares(tmp_path):
    """SDK 3.7.2.0 declares none of these in a header: they are in libzb_router.a as the glue
    has them. ss_nwkDecryptFrame is called from another object only (nwk_data.o), so the wrap
    reaches every call."""
    d = library_objects(tmp_path)
    assert nm_of(d / "second_clock.o").get("g_secondCnt") == "B"
    assert nm_of(d / "nwk_route_disc.o").get("nwkRouteDiscStatusCodeSend") == "T"
    assert nm_of(d / "ss_nwkEnDecrypt.o").get("ss_nwkDecryptFrame") == "T"
    callers = [o.name for o in sorted(d.glob("*.o")) if nm_of(o).get("ss_nwkDecryptFrame") == "U"]
    assert callers == ["nwk_data.o"]
    dump = subprocess.run([str(TC32_BIN / "tc32-elf-objdump"), "-dr", str(d / "ss_nwkEnDecrypt.o")],
                          capture_output=True, text=True, check=True).stdout
    body = dump[dump.index("<ss_nwkDecryptFrame>:"):]
    assert "R_TC32_CALL\tss_nwkDecryptFrame" not in body      # it does not call itself


def disassembly(obj: Path, name: str) -> str:
    dump = subprocess.run([str(TC32_BIN / "tc32-elf-objdump"), "-dr", str(obj)],
                          capture_output=True, text=True, check=True).stdout
    m = re.search(r"^[0-9a-f]+ <" + re.escape(name) + r">:\n(.*?)(?:\n\n|\Z)", dump, re.M | re.S)
    assert m, name
    return m.group(1)


def test_the_status_sender_does_what_the_glue_expects(tmp_path):
    """nwkRouteDiscStatusCodeSend(buf, dstAddr, statusAddr, statusCode): r1 and r2 taken as
    16-bit, r3 as 8-bit; the command id 3, statusCode and statusAddr into the command; then
    tl_zbNwkSendNwkStatusCmd(buf, hdr, cmd, 0xC9), which takes a 4-byte payload for every code
    but 0x0c (the many-to-one failure's own path)."""
    d = library_objects(tmp_path)
    code = disassembly(d / "nwk_route_disc.o", "nwkRouteDiscStatusCodeSend")
    for insn in (r"tshftls\tr7, r1, #16", r"tshftls\tr2, r2, #16", r"tshftls\tr3, r3, #24",
                 r"tmovs\tr6, #3\b", r"tmovs\tr3, #201\b"):
        assert re.search(insn, code), insn
    calls = re.findall(r"R_TC32_CALL\t(\w+)", code)
    assert calls[-2:] == ["tl_zbNwkSendNwkStatusCmd", "ss_keyPreconfigured"], calls
    send = disassembly(d / "nwk.o", "tl_zbNwkSendNwkStatusCmd")
    head = send[:send.index("R_TC32_CALL\ttl_bufInitalloc")]
    assert re.search(r"tcmp\tr3, #12\b", head) and re.search(r"tmovs\tr1, #4\b", head)


# --- the sources -------------------------------------------------------------------------------

def test_the_glue_reads_the_mac_source_before_the_real_decryption():
    """The real one frees the buffer when it fails; the bench drop comes before the hint and
    only in debug builds."""
    wrap = function_text(GLUE_C.read_text(), "__wrap_ss_nwkDecryptFrame")
    assert wrap.index("ind->srcAddr") < wrap.index("__real_ss_nwkDecryptFrame(")
    # the MAC source only of a frame MAC-unicast to this router (else 0xFFFF): read first too
    mac = " ".join(wrap[wrap.index("f.mac_src ="):wrap.index("__real_ss_nwkDecryptFrame(")].split())
    assert re.fullmatch(r"f\.mac_src = ind->srcAddr\.addrMode == ADDR_MODE_SHORT && "
                        r"ind->dstAddr\.addrMode == ADDR_MODE_SHORT && "
                        r"ind->dstAddr\.addr\.shortAddr == NIB_NETWORK_ADDRESS\(\) \? "
                        r"ind->srcAddr\.addr\.shortAddr : 0xFFFF; r =", mac), mac
    assert wrap.index("if (r) {") < wrap.index("f.aps ")
    bench = wrap[wrap.index("#ifdef MCU_FLASHER_DUMP"):wrap.index("#endif")]
    assert "downlink_hint_bench_drop(&f)" in bench and "zb_buf_free(buf)" in bench
    assert wrap.index("#endif") < wrap.index("downlink_hint_nwk_frame(&f)")


def test_the_status_is_0x02():
    """0x00 / 0x01 are taken the same by a receiver, but R23 senders must not send them; 0x0b
    would claim a failed source route and starts a many-to-one discovery."""
    assert re.search(r"#define DOWNLINK_HINT_STATUS\s+0x02\b", HEADER.read_text())
    assert "nwkRouteDiscStatusCodeSend(buf, 0x0000, child, DOWNLINK_HINT_STATUS)" in \
        GLUE_C.read_text()


def test_the_bench_attribute_only_in_debug_builds_with_the_hint():
    h = (SRC / "zigbee" / "basic_cluster.h").read_text()
    assert re.search(r"#if defined\(DOWNLINK_HINT\) && defined\(MCU_FLASHER_DUMP\)\n"
                     r"#define BASIC_DOWNLINK_HINT_ATTRS    1\n#else\n"
                     r"#define BASIC_DOWNLINK_HINT_ATTRS    0\n#endif", h)
    # counted in the Basic attribute table's size, with the other optional parts (the 1 MB map's)
    size = re.search(r"attr_infos\[([^\]]*)\]", h).group(1)
    assert re.findall(r"\bBASIC_DOWNLINK_HINT_ATTRS\b", size) == ["BASIC_DOWNLINK_HINT_ATTRS"]
    c = (SRC / "zigbee" / "basic_cluster.c").read_text()
    blocks = re.findall(r"#if BASIC_DOWNLINK_HINT_ATTRS\n(.*?)#endif", c, re.S)
    assert len(blocks) == 3
    assert any("ZCL_ATTR_BASIC_DOWNLINK_HINT_BENCH, ZCL_DATA_TYPE_UINT32, ATTR_WRITABLE" in b
               for b in blocks)
    assert any("downlink_hint_bench_on_write()" in b for b in blocks)
    assert c.count("g_downlink_hint_bench") == 1 and c.count("downlink_hint_bench_on_write") == 1
    consts = (SRC / "zigbee" / "consts.h").read_text()
    ids = re.findall(r"#define (ZCL_ATTR_BASIC_\w+)\s+(0x[0-9a-fA-F]{4})", consts)
    values = [v.lower() for _, v in ids]
    assert len(values) == len(set(values))   # 0xff62 clashes with no other, the 1 MB map's neither
    assert dict(ids)["ZCL_ATTR_BASIC_DOWNLINK_HINT_BENCH"] == "0xff62"
    assert dict(ids)["ZCL_ATTR_BASIC_NV_MAP"] == "0xff60"
    assert dict(ids)["ZCL_ATTR_BASIC_NV_MAP_REARM"] == "0xff61"
    portable = PORTABLE_C.read_text()
    bench = portable[portable.index("#ifdef MCU_FLASHER_DUMP"):]
    assert "g_downlink_hint_bench" not in portable[:portable.index("#ifdef MCU_FLASHER_DUMP")]
    assert bench.rstrip().endswith("#endif")
