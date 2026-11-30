"""Boards built as another board: device_db `build: no` with the config_str of a board that is
built. They are the same image (the three AVATTO ZDMS16-2 boards: one board build, one image
type), so the generated files keep them as if they were built: their Z2M definitions, the stock
definition's OTA for their stock names (the conversion), the ZHA quirk and the supported devices
list. make_z2m_ota_index.py gives their stock names the built board's files by the same rule.
CI's board loop reads `build` itself and builds the image once."""


def is_built(db: dict, device: dict) -> bool:
    """Whether `device` (an entry of `db`) has firmware: its own build (`build` yes, the default)
    or the build of a board with the same config_str."""
    if device.get("build", True):
        return True
    return any(other is not device and isinstance(other, dict) and other.get("build", True)
               and other.get("config_str") == device.get("config_str")
               for other in db.values())
