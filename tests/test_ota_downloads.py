""".github/ci/ota_downloads.py: the download-count page of the fork (main branch), counted per
board: the ZDMS16-2 and ZDMS16-1 of a zdms16-2 release, the TS110E boards of the ts110e-*
releases, and the 1 MB transition build as a row of its own."""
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
# the 1 MB transition build (one board: plain names) and the TS110E releases of one build
TO1M = {"tag_name": "zdms16-2-1.2.0-cccccccc", "created_at": "2026-12-01T00:00:00Z",
        "name": "AVATTO ZDMS16-2 1.2.0-cccccccc (Open Dimmer 2.2.8), 1 MB flash map transition",
        "assets": [asset("tlc_switch-1.2.0-cccccccc-to1m.zigbee", 4), asset("tlc_switch-1.2.0-cccccccc-to1m-47121.zigbee", 2),
                   asset("tlc_switch-1.2.0-cccccccc-to1m-from_tuya.zigbee", 0),
                   asset("tlc_switch-1.2.0-cccccccc-to1m-forced.zigbee", 1)]}
TS = {"tag_name": "ts110e-3mpwqzuu-1.2.0-dddddddd", "created_at": "2026-12-01T01:00:00Z", "name": "Tuya TS110E (ZH-Z06) 1.2.0-dddddddd",
      "assets": [asset("tlc_switch-1.2.0-dddddddd.zigbee", 1), asset("tlc_switch-1.2.0-dddddddd-from_tuya.zigbee", 6),
                 asset("tlc_switch-1.2.0-dddddddd-forced.zigbee", 0)]}
TS_1CH = {"tag_name": "ts110e-1ch-1.2.0-dddddddd", "created_at": "2026-12-01T01:00:05Z", "name": "Tuya TS110E 1-gang (EXPERIMENTAL, untested) 1.2.0-dddddddd",
          "assets": [asset("tlc_switch-1.2.0-dddddddd-from_tuya.zigbee", 2)]}
TS_KLT = {"tag_name": "ts110e-klt-1.2.0-dddddddd", "created_at": "2026-12-01T01:00:09Z", "name": "Tuya TS110E klt names (EXPERIMENTAL, untested) 1.2.0-dddddddd",
          "assets": [asset("MODULE_TUYA_TS110E_KLT_PAGAJPOG-tlc_switch-1.2.0-dddddddd-from_tuya.zigbee", 3),
                     asset("MODULE_TUYA_TS110E_KLT_1CH_NGQK6JIA-tlc_switch-1.2.0-dddddddd-from_tuya.zigbee", 1),
                     asset("MODULE_TUYA_TS110E_KLT_1CH_NGQK6JIA-tlc_switch-1.2.0-dddddddd.zigbee", 7)]}
OTHER = {"tag_name": "v9.9.9", "created_at": "2026-12-01T02:00:00Z", "name": "something else",
         "assets": [asset("tlc_switch-9.9.9.zigbee", 99)]}

HEAD = ("time_utc,updates,conversions,forced,zdms16_1_updates,zdms16_1_conversions,zdms16_1_forced,"
        "ts110e_updates,ts110e_conversions,ts110e_forced,ts110e_1ch_updates,ts110e_1ch_conversions,ts110e_1ch_forced,"
        "ts110e_klt_2ch_updates,ts110e_klt_2ch_conversions,ts110e_klt_2ch_forced,"
        "ts110e_klt_1ch_updates,ts110e_klt_1ch_conversions,ts110e_klt_1ch_forced")


def test_counts_per_board_plain_names_are_the_zdms16_2():
    rows = od.builds([OLD, NEW])
    tot = od.totals(rows)
    assert (tot["updates"], tot["conversions"], tot["forced"]) == (7, 4, 1)
    assert (tot["zdms16_1_updates"], tot["zdms16_1_conversions"], tot["zdms16_1_forced"]) == (0, 1, 0)
    page = od.page("o/r", rows, tot, "2026-11-27 00:00")
    assert "| Board | Updates | Conversions | Forced |" in page     # a row per board
    assert "| ZDMS16-2 | 7 | 4 | 1 |" in page
    assert "| ZDMS16-1 (untested board) | 0 | 1 | 0 |" in page
    assert "| TS110E 2-gang | 0 | 0 | 0 |" in page
    assert "| 2.2.8 | 5 | 3 | 0 | 0 / 1 / 0 |" in page     # the new build, with the ZDMS16-1's counts
    assert "| 2.2.6 | 2 | 1 | 1 | - |" in page              # an old build: no ZDMS16-1 images
    assert "## TS110E builds" not in page                     # no TS110E release yet: no empty table


def test_ts110e_releases_are_counted_per_board_and_shown_as_one_row_per_build():
    rows = od.builds([OLD, TS, TS_1CH, TS_KLT, OTHER])
    tot = od.totals(rows)
    assert (tot["updates"], tot["conversions"], tot["forced"]) == (2, 1, 1)     # the ZDMS16-2's: unchanged
    assert (tot["ts110e_updates"], tot["ts110e_conversions"], tot["ts110e_forced"]) == (1, 6, 0)
    assert tot["ts110e_1ch_conversions"] == 2
    assert (tot["ts110e_klt_2ch_updates"], tot["ts110e_klt_2ch_conversions"]) == (0, 3)
    assert (tot["ts110e_klt_1ch_updates"], tot["ts110e_klt_1ch_conversions"]) == (7, 1)
    assert sum(tot.values()) == 4 + 7 + 2 + 3 + 8             # the release of another tag is not counted
    page = od.page("o/r", rows, tot, "2026-12-01 02:00")
    for line in ("| ZDMS16-2 | 2 | 1 | 1 |", "| TS110E 2-gang | 1 | 6 | 0 |", "| TS110E 1-gang (experimental) | 0 | 2 | 0 |",
                 "| TS110E klt 2-gang (experimental) | 0 | 3 | 0 |", "| TS110E klt 1-gang (experimental) | 7 | 1 | 0 |"):
        assert line in page
    # the build's table: a row per board, the build and its date in the first row only
    table = page.split("## TS110E builds")[1].split("## Notes")[0].splitlines()
    rel = "https://github.com/o/r/releases/tag"
    assert [line for line in table if line.startswith("| ") and "](" in line] == [
        f"| 1.2.0-dddddddd | 2026-12-01 | [TS110E 2-gang]({rel}/ts110e-3mpwqzuu-1.2.0-dddddddd) | 1 | 6 | 0 |",
        f"| | | [TS110E 1-gang (experimental)]({rel}/ts110e-1ch-1.2.0-dddddddd) | 0 | 2 | 0 |",
        f"| | | [TS110E klt 2-gang (experimental)]({rel}/ts110e-klt-1.2.0-dddddddd) | 0 | 3 | 0 |",
        f"| | | [TS110E klt 1-gang (experimental)]({rel}/ts110e-klt-1.2.0-dddddddd) | 7 | 1 | 0 |"]
    assert "| Build | Released | Board | Updates | Conversions | Forced |" in table
    assert "1.2.0-dddddddd" not in page.split("## TS110E builds")[0].split("## Per build")[1]   # not a ZDMS16 row
    # a build with the two-gang image only: one row
    page = od.page("o/r", od.builds([TS]), od.totals(od.builds([TS])), "2026-12-01 02:00")
    assert [line for line in page.split("## TS110E builds")[1].splitlines() if "](" in line] == [
        f"| 1.2.0-dddddddd | 2026-12-01 | [TS110E 2-gang]({rel}/ts110e-3mpwqzuu-1.2.0-dddddddd) | 1 | 6 | 0 |"]


def test_the_transition_build_is_a_zdms16_2_row_of_its_own():
    rows = od.builds([NEW, TO1M])
    tot = od.totals(rows)
    assert (tot["updates"], tot["conversions"], tot["forced"]) == (5 + 6, 3, 1)     # both -to1m update images
    page = od.page("o/r", rows, tot, "2026-12-01 00:00")
    assert "| [1.2.0-cccccccc](https://github.com/o/r/releases/tag/zdms16-2-1.2.0-cccccccc) (1 MB transition) | 2026-12-01 | 2.2.8 | 6 | 0 | 1 | - |" in page
    assert "| [1.1.3-bbbbbbbb](https://github.com/o/r/releases/tag/zdms16-2-1.1.3-bbbbbbbb) | 2026-11-27 |" in page


def test_old_history_rows_get_zero_counts_of_the_new_boards_and_no_new_row_without_a_change(tmp_path):
    (tmp_path / "history.csv").write_text("time_utc,updates,conversions,forced\n2026-11-24 19:05,2,1,1\n")
    assert od.update([OLD], tmp_path, "o/r", "2026-11-26 12:00")     # the page changed (title)
    lines = (tmp_path / "history.csv").read_text().splitlines()
    assert lines == [HEAD, "2026-11-24 19:05,2,1,1" + ",0" * 15]
    assert not od.update([OLD], tmp_path, "o/r", "2026-11-26 13:00")
    assert od.update([OLD, NEW], tmp_path, "o/r", "2026-11-27 01:00")
    assert (tmp_path / "history.csv").read_text().splitlines()[-1] == "2026-11-27 01:00,7,4,1,0,1,0" + ",0" * 12
    # a history written with the ZDMS16-1 columns only (as before the TS110E): padded the same way
    (tmp_path / "history.csv").write_text("time_utc,updates,conversions,forced,zdms16_1_updates,zdms16_1_conversions,zdms16_1_forced\n"
                                          "2026-11-27 01:00,7,4,1,0,1,0\n")
    assert od.update([OLD, NEW, TS], tmp_path, "o/r", "2026-12-01 03:00")
    assert (tmp_path / "history.csv").read_text().splitlines() == [
        HEAD, "2026-11-27 01:00,7,4,1,0,1,0" + ",0" * 12, "2026-12-01 03:00,7,4,1,0,1,0,1,6,0" + ",0" * 9]
