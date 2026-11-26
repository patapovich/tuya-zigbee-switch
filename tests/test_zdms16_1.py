"""The AVATTO ZDMS16-1 boards (one channel, DM1) as device_db builds them: one dimmable light and
its wall switch, the stock DPs of channel 1 (1..6, power-on 14), and nothing that answers to the
channel-2 DPs (7..12) that a 2-channel MCU firmware (Open Dimmer) still reports.

No ZDMS16-1 unit has been converted: these tests check the board's own config, the hardware
part is untested."""
from pathlib import Path

import yaml

from client import StubProc
from conftest import Device
from test_dimmer_mcu import (
    SETTLE_MS,
    ZCL_ATTR_CURRENT_LEVEL,
    ZCL_CLUSTER_LEVEL_CONTROL,
    ZCL_CMD_LEVEL_MOVE_TO_LEVEL_WITH_ON_OFF,
    ack_writes,
    bool_dp,
    endpoint_device_ids,
    level,
    mcu_report,
    onoff,
    pump,
    take_tx,
    value_dp,
)
from tuya_mcu import TUYA_CMD_REPORT

ROOT = Path(__file__).resolve().parent.parent
DB = yaml.safe_load((ROOT / "device_db.yaml").read_text())
NAMES = [k for k in DB if k.startswith("MODULE_AVATTO_ZDMS16_1")]
BOARD = DB["MODULE_AVATTO_ZDMS16_1"]
CONFIG = BOARD["config_str"]
DP_CONFIG = "".join(f'{d["dp"]}{d["type"]}{d["attr"]};' for d in BOARD["dp_attributes"])


def test_all_zdms16_1_boards_build_the_same_1_channel_image():
    """One image for every ZDMS16-1 name (CI builds one board; the OTA index lists the others
    by the same config_str); DM1 and never DM2; the channel 1 settings only."""
    assert len(NAMES) == 6
    for name in NAMES:
        board = DB[name]
        assert board["config_str"] == CONFIG == "nqqylykc;TS0601-ZDMS16-1;DM1;M;SWD3D7;"
        assert board["dp_attributes"] == BOARD["dp_attributes"]
        assert board["stock_converter_model"] == "ZDMS16-1"
        assert board["stock_manufacturer_name"].startswith(("_TZE204_", "_TZE284_"))
        assert (board["stock_manufacturer_id"], board["stock_image_type"]) == (4417, 54179)
    assert DP_CONFIG == "65E30;96V32;97V33;98V34;99V35;9AV36;"
    assert all(d["dimmer"] == 1 for d in BOARD["dp_attributes"])
    types = [b["firmware_image_type"] for b in DB.values() if isinstance(b, dict) and "firmware_image_type" in b]
    for name in NAMES:
        assert types.count(DB[name]["firmware_image_type"]) == 1
        assert DB[name]["firmware_image_type"] > 47123   # 47120..47123: the ZDMS16-2 (1 MB map plan)


def test_one_light_and_its_wall_switch(tmp_path):
    assert endpoint_device_ids(tmp_path, CONFIG) == {1: "0x0101", 2: "0x0104"}


def start() -> tuple[StubProc, Device]:
    proc = StubProc(device_config=CONFIG, dp_config=DP_CONFIG).start()
    device = Device(proc)
    pump(proc)
    take_tx(proc)
    return proc, device


def test_the_light_uses_the_channel_1_dps_only():
    proc, device = start()
    try:
        device.call_zigbee_cmd(1, ZCL_CLUSTER_LEVEL_CONTROL, ZCL_CMD_LEVEL_MOVE_TO_LEVEL_WITH_ON_OFF,
                               bytes([200, 0, 0]))
        writes = ack_writes(proc, device)
        dps = {dp for dp, _ in writes}
        assert dps and dps <= {1, 2}, writes
        assert onoff(device) == 1
    finally:
        proc.stop()


def test_channel_2_reports_do_not_move_the_light():
    """Open Dimmer (2 channels) reports DPs 7..12 too; a 1-channel module ignores them."""
    proc, device = start()
    try:
        device.call_zigbee_cmd(1, ZCL_CLUSTER_LEVEL_CONTROL, ZCL_CMD_LEVEL_MOVE_TO_LEVEL_WITH_ON_OFF,
                               bytes([200, 0, 0]))
        ack_writes(proc, device)
        device.step_time(SETTLE_MS)
        pump(proc)
        before = (onoff(device), level(device))
        mcu_report(proc, bool_dp(7, False), cmd=TUYA_CMD_REPORT)
        mcu_report(proc, value_dp(8, 10), cmd=TUYA_CMD_REPORT)
        device.step_time(SETTLE_MS)
        pump(proc)
        assert (onoff(device), level(device)) == before
        assert not proc.exec(f"zcl_read 2 0x{ZCL_CLUSTER_LEVEL_CONTROL:04X} 0x{ZCL_ATTR_CURRENT_LEVEL:04X}").ok
    finally:
        proc.stop()
