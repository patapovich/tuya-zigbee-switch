""".github/ci/ota_downloads.py: the download-count page of the fork (main branch), counted per
board when a release carries the images of both the ZDMS16-2 and the ZDMS16-1."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("ota_downloads", ROOT / ".github" / "ci" / "ota_downloads.py")
od = importlib.util.module_from_spec(spec)
spec.loader.exec_module(od)


def asset(name, n):
    return {"name": name, "download_count": n}


OLD = {"tag_name": "zdms16-2-1.1.3-aaaaaaaa", "created_at": "2026-11-20T00:00:00Z", "name": "AVATTO ZDMS16-2 1.1.3-aaaaaaaa (Open Dimmer 2.2.6)",
       "assets": [asset("tlc_switch-1.1.3-aaaaaaaa.zigbee", 2), asset("tlc_switch-1.1.3-aaaaaaaa-from_tuya.zigbee", 1),
                  asset("tlc_switch-1.1.3-aaaaaaaa-forced.zigbee", 1)]}
NEW = {"tag_name": "zdms16-2-1.1.3-bbbbbbbb", "created_at": "2026-11-27T00:00:00Z", "name": "AVATTO ZDMS16-2 / ZDMS16-1 1.1.3-bbbbbbbb (Open Dimmer 2.2.8)",
       "assets": [asset("MODULE_AVATTO_ZDMS16_2-tlc_switch-1.1.3-bbbbbbbb.zigbee", 5),
                  asset("MODULE_AVATTO_ZDMS16_2-tlc_switch-1.1.3-bbbbbbbb-from_tuya.zigbee", 3),
                  asset("MODULE_AVATTO_ZDMS16_1-tlc_switch-1.1.3-bbbbbbbb-from_tuya.zigbee", 1),
                  asset("MODULE_AVATTO_ZDMS16_1-tlc_switch-1.1.3-bbbbbbbb.zigbee", 0)]}


def test_counts_per_board_plain_names_are_the_zdms16_2():
    rows = od.builds([OLD, NEW])
    tot = od.totals(rows)
    assert (tot["updates"], tot["conversions"], tot["forced"]) == (7, 4, 1)
    assert (tot["zdms16_1_updates"], tot["zdms16_1_conversions"], tot["zdms16_1_forced"]) == (0, 1, 0)
    page = od.page("o/r", rows, tot, "2026-11-27 00:00")
    assert "| Conversions | 4 | 1 |" in page
    assert "| 2.2.8 | 5 | 3 | 0 | 0 / 1 / 0 |" in page     # the new build, with the ZDMS16-1's counts
    assert "| 2.2.6 | 2 | 1 | 1 | - |" in page              # an old build: no ZDMS16-1 images


def test_old_history_rows_get_zero_zdms16_1_counts_and_no_new_row_without_a_change(tmp_path):
    (tmp_path / "history.csv").write_text("time_utc,updates,conversions,forced\n2026-11-24 19:05,2,1,1\n")
    assert od.update([OLD], tmp_path, "o/r", "2026-11-26 12:00")     # the page changed (title)
    lines = (tmp_path / "history.csv").read_text().splitlines()
    assert lines == ["time_utc,updates,conversions,forced,zdms16_1_updates,zdms16_1_conversions,zdms16_1_forced",
                     "2026-11-24 19:05,2,1,1,0,0,0"]
    assert not od.update([OLD], tmp_path, "o/r", "2026-11-26 13:00")
    assert od.update([OLD, NEW], tmp_path, "o/r", "2026-11-27 01:00")
    assert (tmp_path / "history.csv").read_text().splitlines()[-1] == "2026-11-27 01:00,7,4,1,0,1,0"
