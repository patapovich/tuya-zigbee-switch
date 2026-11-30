"""The 1 MB map's transition build without the SWD master (src/telink/Makefile TRANSITION=1:
NO_MCU_FLASHER; the 1 MB plan's S3 shape, section 4.2): no SWD master, no bit protocol, no
carried PY32 bootloader; the carried app, Open Dimmer's identity and the MCU updates over the
UART stay. On a stub built in that shape (src/stub/Makefile NO_MCU_FLASHER=1) against the PY32
model:
- the SW token is ignored and the SWD pins are never driven, a first power-up with the wires to
  a factory MCU included (the full build installs there by itself);
- an armed install stays in NV as it is, power-up after power-up, and the next build with the
  master takes it up (user decision 2026-11-26: keep it armed);
- Open Dimmer support runs as in the full build (tests of test_mcu_ota.py run on this stub);
- the board default's SW token still goes into a stored config (config_nv.c), for the next
  build;
- the build refuses mcu_flasher.c with NO_MCU_FLASHER, and the Makefile leaves the master's
  sources out of a TRANSITION=1 build and checks its ELF in the matching mode."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

import test_mcu_ota
from client import StubProc
from conftest import Device
from test_mcu_flasher import (AUTO_USED, BASIC, JOB_ITEM, STATE_ARMED, WITH_TOKEN, ZDMS16_2,
                              check_installed, mcu_tells, run_install, run_until_settled, target)

ROOT = Path(__file__).resolve().parent.parent
TELINK_DIR = ROOT / "src" / "telink"
FLASHER_ATTRS = range(0xFF50, 0xFF55)       # status, control, confirm, dump address, dump data
HOST_COUNTERS = ("edges", "line_resets", "dpidr_reads", "mem_writes", "option_programs",
                 "erases", "mass_erases")


def build_stub(binary: Path, *args: str) -> str:
    subprocess.run(["make", "-s", "-C", str(ROOT / "src/stub"), "build", f"BINARY={binary}",
                    "NO_MCU_FLASHER=1", *args], check=True, capture_output=True)
    return str(binary)


@pytest.fixture(scope="module")
def no_flasher(tmp_path_factory) -> str:
    return build_stub(tmp_path_factory.mktemp("no_flasher") / "stub_device")


@pytest.fixture
def stock(monkeypatch, tmp_path):
    """A factory MCU (read-protected) behind the wires, kept over the stub's restarts."""
    monkeypatch.setenv("SWD_TARGET_PRESET", "stock")
    monkeypatch.setenv("SWD_TARGET_STATE", str(tmp_path / "py32.state"))
    return tmp_path


def host_counters(proc: StubProc) -> dict[str, int]:
    stats = target(proc, "stats")
    return {k: int(stats[k]) for k in HOST_COUNTERS}


def nothing_registered(proc: StubProc) -> None:
    for attr in FLASHER_ATTRS:
        assert not proc.exec(f"zcl_read 1 0x{BASIC:04X} 0x{attr:04X}").ok, hex(attr)


# --- the SWD master is not there -------------------------------------------------------------

def test_the_token_is_ignored_and_nothing_is_driven_at_a_first_power_up(no_flasher, stock,
                                                                        monkeypatch):
    """The wires and a factory MCU that leaves the pins free: the full build installs at this
    power-up by itself (test_mcu_flasher test_auto_install_at_the_first_power_up_with_the_wires).
    Here: no attribute, no edge on the wire, no NV item of the master."""
    monkeypatch.setenv("SWD_TARGET_STOCK_PINS_MS", "0")
    monkeypatch.setenv("SWD_TARGET_POWER_CYCLE", "1")
    with StubProc(cmd=[no_flasher], device_config=WITH_TOKEN) as proc:
        nothing_registered(proc)
        mcu_tells(proc)
        proc.exec("step_time 5000")
        for _ in range(400):
            proc.exec("s")
        assert host_counters(proc) == dict.fromkeys(HOST_COUNTERS, 0)
        stats = target(proc, "stats")
        assert stats["core"] == "running" and stats["rdp2_written"] == "0"
        # the rest of the config is taken: both dimmers are there
        assert proc.exec("zcl_read 2 0x0008 0x0000").ok
    assert not JOB_ITEM.exists() and not AUTO_USED.exists()


def test_without_the_token_it_is_the_same(no_flasher):
    with StubProc(cmd=[no_flasher], device_config=ZDMS16_2) as proc:
        nothing_registered(proc)
        for _ in range(20):
            proc.exec("s")
        assert host_counters(proc) == dict.fromkeys(HOST_COUNTERS, 0)


# --- an armed install waits for the build with the master (decision 14) ----------------------

def test_an_armed_install_is_kept_and_the_next_build_takes_it_up(no_flasher, stock, monkeypatch):
    """Armed by the full build (the factory firmware held the pins), then the transition runs
    for three power-ups: the job stays in NV byte for byte, its power-ups are not used up, the
    wire is never driven. The full build's next power-up installs, as it would have before."""
    AUTO_USED.parent.mkdir(exist_ok=True)
    AUTO_USED.write_bytes(b"\xa5")                          # a manual install, as an armed one is
    monkeypatch.setenv("SWD_TARGET_STOCK_PINS_MS", "1500")
    with StubProc(device_config=WITH_TOKEN) as proc:        # the full build
        device = Device(proc)
        proc.exec("step_time 2000")                         # the factory firmware has the pins
        mcu_tells(proc)
        st = run_install(proc, device)
        assert (st["state"], st["page"]) == (STATE_ARMED, 3)
    armed = JOB_ITEM.read_bytes()
    monkeypatch.setenv("SWD_TARGET_POWER_CYCLE", "1")
    for _ in range(3):                                      # the transition, mains off and on
        with StubProc(cmd=[no_flasher], device_config=WITH_TOKEN) as proc:
            before = host_counters(proc)
            nothing_registered(proc)
            mcu_tells(proc)
            proc.exec("step_time 5000")
            for _ in range(400):
                proc.exec("s")
            assert host_counters(proc) == before
        assert JOB_ITEM.read_bytes() == armed
        assert AUTO_USED.read_bytes() == b"\xa5"
    with StubProc(device_config=WITH_TOKEN) as proc:        # the next build: the full one
        device = Device(proc)
        assert target(proc, "stats")["pins_taken"] == "0"   # its early hook attached in time
        proc.exec("step_time 5000")
        check_installed(proc, run_until_settled(proc, device, passes=4000))


# --- Open Dimmer support stays ---------------------------------------------------------------

# Tests of test_mcu_ota.py that take no fixture: identity, the offer of the carried app, the
# serving of it to an app and to a bootloader without an app (the UART rescue).
KEPT = ["test_stock_1x_mcu_is_not_even_asked",
        "test_stock_mcu_with_a_2x_version_is_never_offered_an_update",
        "test_version_is_shown_only_once_the_mcu_said_who_it_is",
        "test_own_mcu_with_the_carried_version_is_left_alone",
        "test_own_mcu_with_an_older_version_is_offered_the_carried_one",
        "test_blocks_are_served_from_the_carried_image",
        "test_whole_image_can_be_fetched",
        "test_a_bootloader_fetching_the_image_is_not_asked_its_version",
        "test_the_carried_image_is_served",
        "test_any_request_a_bootloader_can_send_gets_a_well_formed_answer",
        "test_an_identified_mcu_gets_a_reply_to_every_network_query",
        "test_own_mcu_restarting_alone_is_noticed"]


@pytest.mark.parametrize("name", KEPT)
def test_open_dimmer_support_runs_as_in_the_full_build(no_flasher, monkeypatch, name):
    monkeypatch.setenv("STUB_DEVICE", no_flasher)           # client.StubProc's default binary
    getattr(test_mcu_ota, name)()


def test_the_board_default_token_still_goes_into_a_stored_config(tmp_path):
    """config_nv.c adds the board default's SW token once, also here: the next build finds the
    config as the full build would have left it."""
    import test_swd_default_token as t
    binary = build_stub(tmp_path / "stub_device", f"EXTRA_CFLAGS='-DDEFAULT_CONFIG={t.BOARD_DEFAULT}'")
    assert t.config_after_start(binary, t.STORED) == t.STORED + "SWD3D7;"
    assert t.config_after_start(binary, t.STORED) == t.STORED


# --- the build -------------------------------------------------------------------------------

@pytest.mark.skipif(shutil.which("gcc") is None, reason="no host gcc")
@pytest.mark.parametrize("defs, ok", [(["-DSECONDARY_MCU_IMAGE"], True),
                                      (["-DSECONDARY_MCU_IMAGE", "-DNO_MCU_FLASHER"], False),
                                      (["-DNO_MCU_FLASHER"], True)])   # no image: empty file
def test_mcu_flasher_c_refuses_a_no_mcu_flasher_build(tmp_path, defs, ok):
    res = subprocess.run(["gcc", "-fsyntax-only", "-std=c99", "-DHAL_STUB", *defs,
                          f"-I{ROOT / 'src'}", f"-I{ROOT / 'src/include'}",
                          str(ROOT / "src/zigbee/mcu_flasher.c")],
                         capture_output=True, text=True)
    assert (res.returncode == 0) == ok, res.stderr
    if not ok:
        assert "#error" in res.stderr and "NO_MCU_FLASHER" in res.stderr


FLASHER_SOURCES = {"hal/swd_io.c", "../../src/base_components/swd.c",
                   "../../src/zigbee/mcu_flasher.c", "../../src/zigbee/secondary_mcu_boot.c"}
ZDMS16_2_VARS = {"DEVICE_TYPE": "router", "DIMMER_ONLY": "1", "SECONDARY_MCU_IMAGE": "1",
                 "FLASH_MAP": "1M"}


def telink_make(*args: str, **overrides) -> subprocess.CompletedProcess:
    return subprocess.run(["make", "-s", "-C", str(TELINK_DIR), *args,
                           *[f"{k}={v}" for k, v in overrides.items()]],
                          capture_output=True, text=True, timeout=120)


def sources(**overrides) -> set[str]:
    out = telink_make("-pn", "help", **overrides)
    assert out.returncode == 0, out.stderr
    found = set()
    for name in ("TELINK_SOURCES", "COMMON_SOURCES"):
        value = re.search(rf"^{name} := (.*)$", out.stdout, re.M).group(1)
        found |= set(value.replace("$(SRC_DIR)", "../../src").split())
    return found


@pytest.mark.parametrize("transition", ["0", "1"])
def test_the_transition_build_leaves_the_master_out(transition):
    found = sources(**ZDMS16_2_VARS, TRANSITION=transition)
    assert found & FLASHER_SOURCES == (set() if transition == "1" else FLASHER_SOURCES)
    assert "../../src/zigbee/secondary_mcu_image.c" in found          # the app stays
    assert "../../src/zigbee/tuya_mcu_ota.c" in found


def test_a_board_without_an_image_has_no_master_in_either_build():
    assert not sources(DEVICE_TYPE="router") & FLASHER_SOURCES


@pytest.mark.parametrize("overrides, args", [
    ({**ZDMS16_2_VARS, "TRANSITION": "1"}, "--with-image --no-mcu-flasher"),
    ({**ZDMS16_2_VARS, "TRANSITION": "0"}, "--with-image"),
    ({**ZDMS16_2_VARS, "FLASH_MAP": "512K"}, "--with-image"),
    ({"DEVICE_TYPE": "router"}, ""),
])
def test_the_elf_is_checked_in_the_builds_mode(overrides, args):
    elf = "../../build/telink/tlc_switch.elf"
    out = telink_make("-n", "-o", elf, "check-open-dimmer", **overrides)
    assert out.returncode == 0, out.stderr
    text = out.stdout.replace("\\\n", " ")                     # the recipe's continued lines
    line = next(ln for ln in text.splitlines() if "check_open_dimmer_symbols.py" in ln)
    assert line.split("tc32-elf-nm", 1)[1].split() == args.split() + [elf], line
