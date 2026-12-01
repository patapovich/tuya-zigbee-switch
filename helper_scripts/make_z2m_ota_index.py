"""Zigbee2MQTT OTA index entries (zigbee2mqtt/ota/index_*.json).

    make_z2m_ota_index.py --db_file device_db.yaml --board B FILE INDEX
        the entry of the OTA file FILE into INDEX, in place of an entry with the same key
        (manufacturerName list, manufacturerCode, imageType);
    make_z2m_ota_index.py --experimental --db_file DB INDEX EXPERIMENTAL_INDEX
        EXPERIMENTAL_INDEX = INDEX plus the conversion entries of the experimental boards
        (device_db `experimental: true`; experimental_index below). After everything else that
        writes INDEX (the pinned merge, the release links).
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
    "https://github.com/patapovich/open-dimmer/blob/main/docs/INSTALL-ZDMS16-UNTESTED.md"
)


def from_tuya_entries(entry: dict, board: str, db: dict) -> list[dict]:
    """The index entries of a board's -from_tuya image: the stock names of the tested boards in
    one entry as before, those of the untested boards (same config_str) in one of their own with
    UNTESTED_RELEASE_NOTES and minFileVersion / maxFileVersion."""
    device = db[board]
    same = [(name, other) for name, other in db.items()
            if isinstance(other, dict) and other.get("config_str") == device["config_str"]
            and other.get("stock_manufacturer_name")]
    # Experimental boards: never in this index (experimental_index adds their entries to the
    # experimental index only). An experimental board with an image of its own (built, all the
    # names of its config_str hidden) keeps the entry with its converted name alone: no stock
    # module has that name, so the entry offers nothing here, and experimental_index copies it.
    hidden = {o["stock_manufacturer_name"] for _, o in same if o.get("experimental")}
    if hidden:
        entry = {**entry, "manufacturerName": [n for n in entry["manufacturerName"] if n not in hidden]}
    untested = [other for _, other in same if other.get("untested") and not other.get("experimental")]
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


# The -from_tuya entries of experimental boards (device_db experimental: true, with untested):
# only in the experimental index, which a user sets as the OTA index in place of the default one.
EXPERIMENTAL_RELEASE_NOTES = (
    "EXPERIMENTAL and UNTESTED on this Tuya name: no unit has been converted yet, and the board "
    "is only believed to be the tested one. The conversion is one-way (no OTA way back to the "
    "stock firmware); a different board may stay dark or need a wired flash. Read first: "
    "https://github.com/patapovich/tuya-zigbee-switch/blob/home-dimmer/docs/ts110e.md#other-names-experimental"
)


# The same for an experimental board that has an image of its own (the built board of its
# config_str is experimental too): that image has never run on any unit.
EXPERIMENTAL_OWN_IMAGE_RELEASE_NOTES = (
    "EXPERIMENTAL and UNTESTED: this image has never run on a unit. No unit of this board has "
    "been opened or converted; its pins and the dimming MCU's protocol are guesses from the "
    "tested two-channel board. The conversion is one-way (no OTA way back to the stock "
    "firmware); the light may stay dark or the module may need a wired flash. Read first: "
    "https://github.com/patapovich/tuya-zigbee-switch/blob/home-dimmer/docs/ts110e.md#one-channel-names-experimental"
)


# The same for the boards of the klt firmware line (device_db hk_frame: klt): an image of their
# own that has never run on a unit either, but its pins and frames are read from the model's
# public stock image.
EXPERIMENTAL_KLT_RELEASE_NOTES = (
    "EXPERIMENTAL and UNTESTED: this image has never run on a unit. Its pins and level frames "
    "are read from this model's public stock firmware; the dimming MCU has not been seen, and "
    "no unit has been converted. The conversion is one-way by OTA (the stock image is public, but "
    "a wired flash back has not been tried); the light may stay dark or flicker. Read first: "
    "https://github.com/patapovich/tuya-zigbee-switch/blob/home-dimmer/docs/ts110e.md#klt-names-experimental"
)


def experimental_index(index_data: list[dict], db: dict) -> tuple[list[dict], list[str]]:
    """(the index plus the experimental boards' conversion entries, a line per board about what
    was done). An experimental board gets a copy of the -from_tuya entry of the built board
    with its config_str (the same image), for its own stock name and stock file versions;
    boards with the same image and the same versions share one entry. A board whose image is not
    in the index (not built in this run) gets none. The built board is a tested one (its entry
    names its stock name) or an experimental one with an image of its own (its entry names only
    its converted name, from_tuya_entries; EXPERIMENTAL_OWN_IMAGE_RELEASE_NOTES, or for a board
    of the klt line EXPERIMENTAL_KLT_RELEASE_NOTES)."""
    out, notes, groups = list(index_data), [], {}
    for name, board in db.items():
        if not (isinstance(board, dict) and board.get("experimental")):
            continue
        built = [o for o in db.values() if isinstance(o, dict) and o.get("build", True)
                 and o.get("config_str") == board.get("config_str") and o.get("stock_manufacturer_name")]
        source, own_image, text = None, False, EXPERIMENTAL_RELEASE_NOTES
        for b in built:
            # (an experimental built board's stock name is hidden: its converted name is there)
            named = b["config_str"].split(";")[0] if b.get("experimental") else b["stock_manufacturer_name"]
            source = next((e for e in index_data
                           if e.get("fileVersion") == 0xFFFFFFFF
                           and e.get("imageType") == b.get("stock_image_type")
                           and e.get("manufacturerCode") == b.get("stock_manufacturer_id")
                           and named in (e.get("manufacturerName") or [])
                           and "minFileVersion" not in e), None)
            if source:
                own_image = bool(b.get("experimental"))
                if own_image:
                    text = (EXPERIMENTAL_KLT_RELEASE_NOTES if b.get("hk_frame") == "klt"
                            else EXPERIMENTAL_OWN_IMAGE_RELEASE_NOTES)
                break
        if not source:
            notes.append(f"{name}: no -from_tuya entry of its image in the index, left out")
            continue
        key = (source["sha512"], board["stock_min_file_version"], board["stock_max_file_version"], own_image)
        if key not in groups:
            groups[key] = {**source, "manufacturerName": [],
                           "minFileVersion": board["stock_min_file_version"],
                           "maxFileVersion": board["stock_max_file_version"],
                           "releaseNotes": text}
            out.append(groups[key])
        groups[key]["manufacturerName"].append(board["stock_manufacturer_name"])
        notes.append(f"{name}: {board['stock_manufacturer_name']} -> {source['fileName']} "
                     f"(stock file versions {key[1]}..{key[2]})")
    return out, notes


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
    parser.add_argument("--experimental", action="store_true",
                        help="INPUT is the default index: write it plus the experimental boards' "
                             "conversion entries as the index file (experimental_index)")

    args = parser.parse_args()

    if args.pinned:
        exit(merge_pinned_file(Path(args.filename), Path(args.index_file)))
    if args.experimental:
        merged, notes = experimental_index(json.loads(Path(args.filename).read_text() or "[]"),
                                           yaml.safe_load(Path(args.db_file).read_text()))
        for note in notes:
            print(f"{args.index_file}: {note}")
        Path(args.index_file).write_text(json.dumps(merged, indent=2))
        exit(0)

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