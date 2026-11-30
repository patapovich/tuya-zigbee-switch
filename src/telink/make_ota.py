import binascii
import struct
from dataclasses import dataclass
from typing import Callable

import click

ZIGBEE_OTA_MAGIC = 0xBEEF11E
TELINK_OTA_MAGIC = b"\x5d\x02"

OTA_HDR_STRUCT = struct.Struct("<I5HIH32sI")

OTA_SUB_ELEMENT_HDR_STRUCT = struct.Struct("<HI")

# create-ota --max-size warns when less than this is left below the limit.
LOW_MARGIN = 4096

# Telink's start-up flag (TL_START_UP_FLAG_WHOLE "KNLT", ota_reformating/ensure_ota_scheme.h) at
# offset 8 of a bootable image.
STARTUP_FLAG = b"KNLT"
# The flash addresses main() and ensure_correct_ota_scheme() (src/telink/main.c,
# ota_reformating/ensure_ota_scheme.c) read that flag at, at every start-up from either slot:
# 0x8008 (an image of the Tuya bootloader mode) and 0x20008 (a "small OTA" image). Found there,
# it makes them copy what follows over the slot at 0x40000 (the running image, if that is the
# one) or reset in a loop. An image in slot 0x0 has its own bytes there: none may be the flag.
STARTUP_FLAG_ADDRS = (0x8008, 0x20008)

# A from_tuya file (--from-tuya): the conversion from the factory firmware. Its OTA client stages
# the image at 0x70000 (read from the factory firmware of the ZDMS16-2 and the TS110E: Tuya's
# build is bootloader mode with its own staging base; 0x77000 is the SDK's default for that mode
# on 1 MB flash, proj/drivers/drv_nv.h, and is checked too for a factory firmware that keeps it),
# its bootloader copies it to 0x8000, and ensure_correct_ota_scheme() copies that to 0x40000;
# nothing erases the first two copies.
FROM_TUYA_COPIES = (0x70000, 0x77000, 0x8000, 0x40000)
# That last copy overwrites its own unread source above 0x38000 (an SWS-only brick): a from_tuya
# file stays below 0x37000, 4 KB of margin (src/telink/Makefile FROM_TUYA_OTA_MAX, the same).
FROM_TUYA_MAX = 0x37000
# The copy at 0x8000 stays in slot 0x0 behind the moved image: its bytes at 0x20008 are read as
# the small OTA slot's start-up flag at every start-up (its own flag at 0x8008 is cleared).
FROM_TUYA_STARTUP_FLAG_OFFSETS = (0x20008 - 0x8000,)

# NV sector starts (address, module id) of the SDK's flash maps (proj/drivers/drv_nv.h): modules
# 0..7 of two sectors each, 4 KB but the key pairs' (module 7: 8 KB in the 512 KB map, 16 KB in
# the 1 MB map). 512 KB map: modules 0..5 from 0x34000, 6 and 7 from 0x7A000; 1 MB map: all from
# 0x80000.
NV_SECTORS = {
    "512K": [(0x34000 + 0x2000 * m + 0x1000 * s, m) for m in range(6) for s in (0, 1)]
    + [(0x7A000 + 0x1000 * s, 6) for s in (0, 1)] + [(0x7C000 + 0x2000 * s, 7) for s in (0, 1)],
    "1M": [(0x80000 + 0x2000 * m + 0x1000 * s, m) for m in range(7) for s in (0, 1)]
    + [(0x8E000 + 0x4000 * s, 7) for s in (0, 1)],
}
# The maps a firmware of each map reads: a 1 MB-map transition firmware also reads the 512 KB
# map's NV (to move it).
NV_MAPS_READ = {"512K": ("512K",), "1M": ("512K", "1M")}
NV_SECTOR_VALID, NV_SECTOR_VALID_CHECKCRC, NV_SECTOR_VALID_READY_CHECKCRC = 0x5A5A, 0x7A7A, 0xFAFA
# A normal file of a 1 MB-map firmware (--slots-over-512k): its OTA client stages it in the other
# slot, over the 512 KB map's NV areas (0x34000.. in slot 0x0, 0x7A000.. in slot 0x40000). The
# transition firmware (src/telink/hal/nv_migrate.c) runs on while it is staged (a download cut
# short or refused) and looks there at every start-up for the NV of a 512 KB-map firmware run
# since, which it would move again: no byte of the image there may read as a sector header.
SLOTS = (0x0, 0x40000)


@dataclass
class OTAHeader:
    """
    Header structure:
    Offset  Size    Name
    0       4       Upgrade File Identifier
    4       2       Header Version
    6       2       Header Length
    8       2       Field Control
    10      2       Manufacturer Code
    12      2       Image Type
    14      4       File Version
    18      2       Zigbee Stack Version
    20      32      Header String
    52      4       Total Image Size
    (little endian)
    """

    upgrade_file_identifier: int = ZIGBEE_OTA_MAGIC  # Zigbee OTA magic number
    header_version: int = 0x100  # Version 1.0
    header_length: int = 56  # Fixed size
    field_control: int = 0  # No optional fields
    manufacturer_code: int = 0x1141  # Telink Manufacturer Code
    image_type: int = 0x0000  # Device specific image type, should be set by user
    file_version: int = 0x00000000  # Should be set by user
    zigbee_stack_version: int = 2  # Zigbee stack version
    header_string: bytes = b"NOT_SET"  # Should be set by user, max 31 bytes
    total_image_size: int = 0  # Should be set by user

    def pack(self) -> bytes:
        return OTA_HDR_STRUCT.pack(
            self.upgrade_file_identifier,
            self.header_version,
            self.header_length,
            self.field_control,
            self.manufacturer_code,
            self.image_type,
            self.file_version,
            self.zigbee_stack_version,
            self.header_string + b"\x00" * (32 - len(self.header_string)),
            self.total_image_size,
        )


@dataclass
class OTASubElementHeader:
    """
    Sub-element header structure:
    Offset  Size    Name
    0       2       Sub-element ID
    2       4       Sub-element Length
    """

    sub_element_id: int
    sub_element_length: int

    def pack(self) -> bytes:
        return OTA_SUB_ELEMENT_HDR_STRUCT.pack(
            self.sub_element_id, self.sub_element_length
        )


def make_ota_image(
    image_data: bytes,
    manufacturer_id: int,
    image_type: int,
    file_version: int | None,
    header_string: str,
) -> bytes:
    # Prepare image itself:

    if image_data[6:8] != TELINK_OTA_MAGIC:
        # Ensure FW size is multiple of 16
        padding = 16 - len(image_data) % 16
        if padding < 16:
            image_data += b"\xff" * padding
        # Fix FW length
        image_data = bytearray(image_data)
        image_data[0x18:0x1C] = (len(image_data) + 4).to_bytes(4, byteorder="little")
        # Add magic constant
        image_data[6:8] = TELINK_OTA_MAGIC
        # Add CRC
        crc = binascii.crc32(image_data) ^ 0xFFFFFFFF
        image_data += crc.to_bytes(4, byteorder="little")

    hs = str.encode(header_string)
    if len(hs) > 31:
        print("Error: header_string size is too long!")
        exit(2)

    total_image_size = (
        OTA_HDR_STRUCT.size + OTA_SUB_ELEMENT_HDR_STRUCT.size + len(image_data)
    )
    if file_version is None:
        file_version = int.from_bytes(image_data[2:6], byteorder="little")

    ota_header = OTAHeader(
        manufacturer_code=manufacturer_id,
        image_type=image_type,
        file_version=file_version,
        header_string=hs,
        total_image_size=total_image_size,
    )
    sub_element_header = OTASubElementHeader(
        sub_element_id=0, sub_element_length=len(image_data)
    )

    return ota_header.pack() + sub_element_header.pack() + image_data


def check_ota_size(size: int, max_size: int, name: str) -> None:
    """Refuse an OTA file of `size` bytes that is not below `max_size`, the
    image size limit of the device's OTA client: the client erases
    size / 4096 + 1 sectors, so a file of exactly the limit would erase the
    sector after the slot. Say how much is left otherwise."""
    left = max_size - size
    if left < 0:
        raise click.ClickException(
            f"{name} would be {size} bytes, {-left} over the {max_size} byte "
            f"(0x{max_size:X}) limit of the device's OTA client"
        )
    if left == 0:
        raise click.ClickException(
            f"{name} would be {size} bytes, exactly the {max_size} byte (0x{max_size:X}) "
            f"limit of the device's OTA client: a file must stay below it"
        )
    warning = "WARNING: " if left < LOW_MARGIN else ""
    click.echo(
        f"{warning}{name}: {size} bytes, {left} left below the {max_size} byte "
        f"(0x{max_size:X}) OTA limit"
    )


def raw_crc32(data: bytes) -> int:
    """The SDK's xcrc32(data, len, 0xffffffff) (proj/common/utility.c, src/zigbee/crc32_nibble.c):
    CRC-32 without the final inversion."""
    return binascii.crc32(data) ^ 0xFFFFFFFF


def sdk_takes_nv_sector(header: bytes, module: int) -> bool:
    """Whether nv_sector_read() (proj/drivers/drv_nv.c) takes these 4 bytes at the start of a
    sector of NV module `module` as that module's live sector header: usedFlag 0xFAFA with its
    6-bit check (over idName and the sector number), or 0x5A5A / 0x7A7A with the module's id (0x7A7A
    with the check too)."""
    used, id_name, op_sect = struct.unpack("<HBB", header)
    check = raw_crc32(bytes([id_name, op_sect & 0x3])) & 0x3F == op_sect >> 2
    if used == NV_SECTOR_VALID_READY_CHECKCRC:
        return check
    if used in (NV_SECTOR_VALID, NV_SECTOR_VALID_CHECKCRC) and id_name == module:
        return used == NV_SECTOR_VALID or check
    return False


def check_startup_flags(image: bytes, offsets: tuple[int, ...], name: str) -> None:
    """Refuse an image with Telink's start-up flag at one of these image offsets."""
    for offset in offsets:
        if image[offset:offset + 4] == STARTUP_FLAG:
            raise click.ClickException(
                f"{name}: the image has the start-up flag \"KNLT\" at offset 0x{offset:X}, which a "
                f"start-up reads as an image of its own there: a reset loop or a copy over the "
                f"running image"
            )


def check_from_tuya_nv(image: bytes, flash_map: str, name: str) -> None:
    """Refuse a from_tuya image whose bytes, where the conversion leaves them
    (FROM_TUYA_COPIES), would be taken as a live NV sector at a sector start of a map the
    firmware reads (NV_MAPS_READ): it would read a piece of image as its network and settings."""
    for nv_map in NV_MAPS_READ[flash_map]:
        for addr, module in NV_SECTORS[nv_map]:
            for base in FROM_TUYA_COPIES:
                offset = addr - base
                if 0 <= offset and offset + 4 <= len(image) and \
                        sdk_takes_nv_sector(image[offset:offset + 4], module):
                    raise click.ClickException(
                        f"{name}: the conversion copies the image to 0x{base:X}, which puts its "
                        f"bytes at offset 0x{offset:X} at 0x{addr:X}, a sector start of NV module "
                        f"{module} in the {nv_map} map; the SDK takes them as that module's sector "
                        f"header"
                    )


def check_slots_nv(image: bytes, name: str) -> None:
    """Refuse an image whose bytes, staged in either slot, would be taken as a live NV sector
    header at a sector start of the 512 KB map."""
    for addr, module in NV_SECTORS["512K"]:
        for base in SLOTS:
            offset = addr - base
            if 0 <= offset and offset + 4 <= len(image) and \
                    sdk_takes_nv_sector(image[offset:offset + 4], module):
                raise click.ClickException(
                    f"{name}: staged in the slot at 0x{base:X}, the image puts its bytes at offset "
                    f"0x{offset:X} at 0x{addr:X}, a sector start of NV module {module} in the 512K "
                    f"map; the transition firmware takes them as that module's sector header"
                )


@click.group()
def cli():
    pass


def max_length_validator(
    max_length: int,
) -> Callable[[click.Context, click.Parameter, str | None], str | None]:
    """Factory to create a validator that checks for maximum string length."""

    def validate(
        ctx: click.Context,
        param: click.Parameter,
        value: str | None,
    ) -> str | None:
        if value is not None and len(value) > max_length:
            raise click.BadParameter(
                f"must be at most {max_length} characters long", ctx=ctx, param=param
            )
        return value

    return validate


class IntOrHexParamType(click.ParamType):
    name = "int-or-hex"

    def convert(
        self, value: str, param: click.Parameter | None, ctx: click.Context | None
    ) -> int:
        try:
            # Handles decimal, hex (0x...), octal (0o...), binary (0b...)
            return int(value, 0)
        except ValueError:
            self.fail(
                f"{value!r} is not a valid integer (supports 0x.., 0o.., 0b.., or decimal)",
                param,
                ctx,
            )


INT_OR_HEX = IntOrHexParamType()


@cli.command()
@click.argument("input_file", type=click.Path(exists=True))
@click.argument("output_file", type=click.Path())
@click.option(
    "--manufacturer-id",
    type=INT_OR_HEX,
    default="0x1141",
    help="Manufacturer ID (e.g., 0x1141 for Telink)",
)
@click.option(
    "--image-type", type=INT_OR_HEX, required=True, help="Image Type (device specific)"
)
@click.option(
    "--file-version",
    type=INT_OR_HEX,
    required=False,
    default=None,
    help="File Version (e.g., 0x00000001), uses value from firmware if not set",
)
@click.option(
    "--header-string",
    type=str,
    default="Telink OTA Image",
    callback=max_length_validator(31),
    help="Header String (max 31 characters)",
)
@click.option(
    "--max-size",
    type=INT_OR_HEX,
    required=False,
    default=None,
    help="Image size limit of the device's OTA client: a file that is not "
    "below it is not written and the command fails",
)
@click.option(
    "--from-tuya",
    "from_tuya",
    type=click.Choice(["512K", "1M"]),
    default=None,
    help="A file for the conversion from the factory firmware, of a firmware "
    "with this flash map: below 0x37000 whatever --max-size says, and no "
    "start-up flag or NV sector header where the conversion leaves its bytes",
)
@click.option(
    "--slots-over-512k",
    "slots_over_512k",
    is_flag=True,
    default=False,
    help="A normal file of a 1 MB-map firmware: no NV sector header of the 512 KB "
    "map where its OTA client stages the image (either slot)",
)
def create_ota(
    input_file: str,
    output_file: str,
    manufacturer_id: int,
    image_type: int,
    file_version: int | None,
    header_string: str,
    max_size: int | None,
    from_tuya: str | None,
    slots_over_512k: bool,
) -> None:
    with open(input_file, "rb") as f:
        image_data = f.read()
    ota_image = make_ota_image(
        image_data,
        manufacturer_id,
        image_type,
        file_version,
        header_string,
    )
    # the image as the device stores it: the sub-element's data
    image = ota_image[OTA_HDR_STRUCT.size + OTA_SUB_ELEMENT_HDR_STRUCT.size:]
    check_startup_flags(image, STARTUP_FLAG_ADDRS, output_file)
    if slots_over_512k:
        check_slots_nv(image, output_file)
    if from_tuya is not None:
        check_startup_flags(image, FROM_TUYA_STARTUP_FLAG_OFFSETS, output_file)
        check_from_tuya_nv(image, from_tuya, output_file)
        max_size = FROM_TUYA_MAX if max_size is None else min(max_size, FROM_TUYA_MAX)
    if max_size is not None:
        check_ota_size(len(ota_image), max_size, output_file)
    with open(output_file, "wb") as f:
        f.write(ota_image)


if __name__ == "__main__":
    cli()
