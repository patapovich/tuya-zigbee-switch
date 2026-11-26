"""Zigbee2MQTT OTA index entries (zigbee2mqtt/ota/index_*.json).

    make_z2m_ota_index.py --db_file device_db.yaml --board B FILE INDEX
        the entry of the OTA file FILE into INDEX, in place of an entry with the same key
        (manufacturerName list, manufacturerCode, imageType);
    make_z2m_ota_index.py --pinned PINNED INDEX
        the pinned entries of PINNED (zigbee2mqtt/ota/pinned_<type>[-FORCE].json) into INDEX,
        each unless INDEX has an entry that stands for it (merge_pinned below).

Pinned entries are images kept in the index for good, while CI empties the index files at every
run (tools.mk clean_z2m_index) and fills them from that run's builds: the 1 MB flash map's
transition build of a flash_map 1M board (board.mk TRANSITION=1), built once and published,
which every unit still on the 512 KB map must find. CI merges them after the builds (build.yml),
so a build's own entry wins over a pinned one that stands for the same units (the normal build's
from_tuya over the transition's); their links must name a release or a commit, never a branch.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path
import yaml
import subprocess


BOARD_TO_MANUFACTURER_NAMES = {
    "TS0011": [
        '_TZ3000_qmi1cfuq',
        '_TZ3000_txpirhfq',
        '_TZ3000_ji4araar',
        'Tuya-TS0011-custom',
    ],
    "TS0011_END_DEVICE": [
        '_TZ3000_qmi1cfuq',
        '_TZ3000_txpirhfq',
        '_TZ3000_ji4araar',
        'Tuya-TS0011-custom',
    ],
    "TS0012": [
        '_TZ3000_jl7qyupf',
        '_TZ3000_nPGIPl5D',
        '_TZ3000_kpatq5pq',
        '_TZ3000_ljhbw1c9',
        '_TZ3000_4zf0crgo',
        'Tuya-CUSTOM',
        'Tuya-TS0012-custom',
    ],
    "TS0012_END_DEVICE": [
        '_TZ3000_jl7qyupf',
        '_TZ3000_nPGIPl5D',
        '_TZ3000_kpatq5pq',
        '_TZ3000_ljhbw1c9',
        '_TZ3000_4zf0crgo',
        'Tuya-CUSTOM',
        'Tuya-TS0012-custom',
    ],
    "TS0001": [
        '_TZ3000_skueekg3',
        'Tuya-TS0001-custom',
    ],
    "TS0002": [
        '_TZ3000_01gpyda5',
        '_TZ3000_bvrlqyj7',
        '_TZ3000_7ed9cqgi',
        '_TZ3000_zmy4lslw',
        '_TZ3000_ruxexjfz',
        '_TZ3000_4xfqlgqo',
        '_TZ3000_hojntt34',
        '_TZ3000_eei0ubpy',
        '_TZ3000_qaa59zqd',
        '_TZ3000_lmlsduws',
        '_TZ3000_lugaswf8',
        '_TZ3000_fbjdkph9',
        'Tuya-TS0002-custom',
    ],
    
}


# The -from_tuya entry of untested boards (device_db untested: true): its own entry for their
# stock names, with this warning (Zigbee2MQTT 2.8+ shows it as the update's release notes) and
# only for a stock file version from the boards' stock_min_file_version to stock_max_file_version.
UNTESTED_RELEASE_NOTES = (
    "UNTESTED on this Tuya name: no unit has been converted yet. The conversion is one-way "
    "(no OTA way back to the stock firmware). Read first: "
    "https://github.com/patapovich/open-dimmer/blob/main/docs/other-boards.md"
)


def from_tuya_entries(entry: dict, board: str, db: dict) -> list[dict]:
    """The index entries of a board's -from_tuya image: the stock names of the tested boards in
    one entry as before, those of the untested boards (same config_str) in one of their own with
    UNTESTED_RELEASE_NOTES and minFileVersion / maxFileVersion."""
    device = db[board]
    same = [(name, other) for name, other in db.items()
            if isinstance(other, dict) and other.get("config_str") == device["config_str"]
            and other.get("stock_manufacturer_name")]
    untested = [other for _, other in same if other.get("untested")]
    if not untested:
        return [entry]
    out = []
    risky = {o["stock_manufacturer_name"] for o in untested}
    if any(not o.get("untested") for _, o in same):  # tested names keep the entry they had
        out.append({**entry, "manufacturerName": [n for n in entry["manufacturerName"] if n not in risky]})
    out.append({**entry,
                "manufacturerName": [n for n in entry["manufacturerName"] if n in risky],
                "minFileVersion": max(o["stock_min_file_version"] for o in untested),
                "maxFileVersion": min(o["stock_max_file_version"] for o in untested),
                "releaseNotes": UNTESTED_RELEASE_NOTES})
    return out


def make_ota_index_entry(file: Path, base_url: str, manufacturer_names: list[str] | None) -> dict[str, str | int]:
    data = file.read_bytes()
    res = {
        "fileName": file.name,
        "fileVersion": int.from_bytes(data[14:18], "little"),
        "fileSize": len(data),
        
        "url": f"{base_url}/{file}",
        "imageType": int.from_bytes(data[12:14], "little"),
        "manufacturerCode": int.from_bytes(data[10:12], "little"),
        "sha512": hashlib.sha512(data).hexdigest(),
        "otaHeaderString": data[20:52].decode('unicode_escape'), 
    }
    if manufacturer_names:
        res["manufacturerName"] = manufacturer_names
    return res

# Links that stay: a release asset, or a raw file at a commit (not at a branch, which moves).
PERMANENT_URL = re.compile(
    r"^https://(?:github\.com/[^/]+/[^/]+/releases/download/[^/]+/"
    r"|github\.com/[^/]+/[^/]+/raw/[0-9a-f]{40}/"
    r"|raw\.githubusercontent\.com/[^/]+/[^/]+/[0-9a-f]{40}/)")
PINNED_FIELDS = ("fileName", "fileVersion", "fileSize", "url", "imageType", "manufacturerCode",
                 "sha512")


def stands_for(a: dict, b: dict) -> bool:
    """a and b offer an image to the same units: the same image type and manufacturer code, and
    a manufacturer name in common (or neither names any)."""
    if a.get("imageType") != b.get("imageType") or a.get("manufacturerCode") != b.get("manufacturerCode"):
        return False
    na, nb = set(a.get("manufacturerName") or []), set(b.get("manufacturerName") or [])
    return bool(na & nb) or (not na and not nb)


def pinned_problems(pinned: object) -> list[str]:
    """What is wrong with the content of a pinned entry file (empty: nothing)."""
    if not isinstance(pinned, list):
        return ["not a list of index entries"]
    out = []
    for i, e in enumerate(pinned):
        what = f"entry {i} ({e.get('fileName', '?') if isinstance(e, dict) else '?'})"
        if not isinstance(e, dict):
            out.append(f"{what}: not an object")
            continue
        missing = [f for f in PINNED_FIELDS if f not in e]
        if missing:
            out.append(f"{what}: no {', '.join(missing)}")
            continue
        if not PERMANENT_URL.match(e["url"]):
            out.append(f"{what}: url {e['url']} names no release or commit (a branch link moves)")
        elif e["url"].rsplit("/", 1)[1] != e["fileName"]:
            out.append(f"{what}: url {e['url']} is not of {e['fileName']}")
        for other in pinned[:i]:
            if isinstance(other, dict) and stands_for(e, other):
                out.append(f"{what}: stands for the same units as {other.get('fileName')}")
    return out


def merge_pinned(index_data: list[dict], pinned: list[dict]) -> tuple[list[dict], list[str], list[str]]:
    """(the index with the pinned entries added, the names added, the names left out). A pinned
    entry is left out when an entry of the index stands for it (stands_for): the build's own
    one (its newer image wins), or the pinned entry itself, merged before (a run again adds
    nothing)."""
    out, added, kept_out = list(index_data), [], []
    for p in pinned:
        if any(stands_for(e, p) for e in index_data):
            kept_out.append(p["fileName"])
        else:
            out.append(p)
            added.append(p["fileName"])
    return out, added, kept_out


def merge_pinned_file(pinned_file: Path, index_file: Path) -> int:
    if not pinned_file.exists():
        print(f"{pinned_file}: none (no pinned entries)")
        return 0
    pinned = json.loads(pinned_file.read_text() or "[]")
    problems = pinned_problems(pinned)
    if problems:
        for problem in problems:
            print(f"ERROR: {pinned_file}: {problem}")
        return 1
    index_data = json.loads(index_file.read_text()) if index_file.exists() else []
    merged, added, kept_out = merge_pinned(index_data, pinned)
    if added:
        index_file.write_text(json.dumps(merged, indent=2))
    print(f"{index_file}: pinned entries added: {', '.join(added) or 'none'}"
          + (f"; left out (the index has their units' entry): {', '.join(kept_out)}" if kept_out else ""))
    return 0


def get_raw_github_link():
    try:
        branch = subprocess.run(
            ["git", "branch", "--show-current"],
            capture_output=True, text=True, check=True
        ).stdout.strip() or "main"

        remote = subprocess.run(
            ["git", "config", "--get", "branch." + branch + ".remote"],
            capture_output=True, text=True, check=True
        ).stdout.strip() or "origin"

        remote_url = subprocess.run(
            ["git", "remote", "get-url", remote],
            capture_output=True, text=True, check=True
        ).stdout.strip() or "https://github.com/romasku/tuya-zigbee-switch"

    except subprocess.CalledProcessError:
        # Fallback if any git command fails
        return "https://github.com/romasku/tuya-zigbee-switch/raw/refs/heads/main"

    # Normalize to HTTPS GitHub URL
    if remote_url.startswith("git@github.com:"):
        remote_url = remote_url.replace("git@github.com:", "https://github.com/")
    elif remote_url.startswith("gh:"):
        remote_url = remote_url.replace("gh:", "https://github.com/")
    elif remote_url.startswith("git://github.com/"):
        remote_url = remote_url.replace("git://", "https://")
    elif remote_url.startswith("http:"):
        remote_url = remote_url.replace("http:", "https:")

    if remote_url.endswith(".git"):
        remote_url = remote_url[:-4]

    return f"{remote_url}/raw/refs/heads/{branch}"

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Create Zigbee2mqtt index json",
        epilog="Reads a zigbee image file and updates index.json")
    parser.add_argument("filename", metavar="INPUT", type=str, help="OTA filename")
    parser.add_argument("index_file", type=str, help="OTA index.json file")
    parser.add_argument("--base-url", required=False, help="Base url to use", 
                        default=get_raw_github_link())
    parser.add_argument(
        "--db_file", metavar="INPUT", type=str, help="File with device db"
    )
    parser.add_argument("--board", required=False, help="Used to select manufacturerName list to avoid flashing wrong devices")
    parser.add_argument("--pinned", action="store_true",
                        help="INPUT is a pinned entry file: add its entries to the index (merge_pinned)")

    args = parser.parse_args()

    if args.pinned:
        exit(merge_pinned_file(Path(args.filename), Path(args.index_file)))

    db_str = Path(args.db_file).read_text()
    db = yaml.safe_load(db_str)

    manufacturer_names = []
    device = db.get(args.board)
    if device:
      
        if device.get("stock_manufacturer_name"):
            manufacturer_names.append(device["stock_manufacturer_name"])
        # Boards with the same config_str build the same image (e.g. the three AVATTO ZDMS16-2
        # boards, which only CI's one board build makes): their stock names get it too.
        for other_name, other in db.items():
            if (other_name != args.board and isinstance(other, dict)
                    and other.get("config_str") == device["config_str"]
                    and other.get("stock_manufacturer_name")
                    and other["stock_manufacturer_name"] not in manufacturer_names):
                manufacturer_names.append(other["stock_manufacturer_name"])
        if device.get("old_manufacturer_names"):
            manufacturer_names.extend(device["old_manufacturer_names"])
        manufacturer_names.append(
            device["config_str"].split(";")[0]
        )

    entry = make_ota_index_entry(
        file=Path(args.filename),
        base_url=args.base_url,
        manufacturer_names=manufacturer_names,
    )
    entries = [entry]
    # The -from_tuya image: the stock image type with version 0xFFFFFFFF
    if (device and entry["fileVersion"] == 0xFFFFFFFF
            and entry["imageType"] == device.get("stock_image_type")
            and entry["imageType"] != device.get("firmware_image_type")):
        entries = from_tuya_entries(entry, args.board, db)
    index_file = Path(args.index_file)
    if index_file.exists():
        index_data = json.loads(index_file.read_text())
    else:
        index_data = []
    for entry in entries:
        index_data = [
            it for it in index_data if
            (
                it.get("manufacturerName") != entry.get("manufacturerName")
                or it["manufacturerCode"] != entry["manufacturerCode"]
                or it["imageType"] != entry["imageType"]
            )
        ]
    index_data.extend(entries)
    index_file.write_text(json.dumps(
        index_data,
        indent=2,
    ))
    exit(0)