"""ZHA with no radio, in front of the stub firmware.

A ZHA gateway (the `zha` library Home Assistant runs, with the quirks package it
loads custom quirks through) gets a module whose endpoints, device types,
clusters and attribute types are the ones a build of the firmware registers for
a board's config, and whose ZCL traffic the running stub answers: an attribute
read returns the firmware's value in the firmware's ZCL type, a write goes
through the firmware's own write handling, a cluster command through its
command handling. What ZHA then shows for the module (its entities, their
values, what a change of one sends) is what a user's Home Assistant would get
from that firmware, less the radio.

The dimming MCU behind the module is the caller's to play (bench's chip): it
has its first contact before ZHA meets the module, as on a module that is
paired long after its power-up, and it answers after every call ZHA makes.

Not modelled: joining, the interview itself, OTA, reporting (a Configure
Reporting is answered per attribute and kept in the log, nothing is reported),
and the answers of commands that have one of their own (every cluster command
gets a Default Response).

Needs the packages of tests/requirements-zha.txt. A test module that uses this
starts with pytest.importorskip("zha"), so a run without them skips it."""

from __future__ import annotations

import asyncio
import contextlib
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import Any, Callable, Iterator
from unittest.mock import AsyncMock, patch

import zhaquirks
import zhaquirks.legacy
import zigpy.config
import zigpy.device
import zigpy.types as t
import zigpy.zdo.types as zdo_t
from client import StubProc
from conftest import Device
from zha.application.gateway import Gateway
from zha.application.helpers import (
    CoordinatorConfiguration,
    QuirksConfiguration,
    ZHAConfiguration,
    ZHAData,
)
from zha.quirks import DEVICE_REGISTRY
from zigpy.application import ControllerApplication
from zigpy.zcl import foundation as f

ROOT = Path(__file__).resolve().parent.parent
STUB = ROOT / "build/stub/stub_device"

MODULE_IEEE = "a4:c1:38:00:00:00:00:01"
COORDINATOR_IEEE = "00:12:4b:00:00:00:00:01"

OCTET_STR, CHAR_STR, LONG_CHAR_STR = 0x41, 0x42, 0x44


# --------------------------------------------------------------------------
# What a build registers


@dataclass(frozen=True)
class EndpointLayout:
    """One endpoint of the firmware: cluster -> attribute -> ZCL type."""

    profile: int
    device_type: int
    server: dict[int, dict[int, int]]
    client: dict[int, dict[int, int]]


def firmware_layout(config: str, dp_config: str, cwd: Path,
                    binary: Path = STUB) -> dict[int, EndpointLayout]:
    """The endpoints a build registers for a config (zcl_list_endpoints,
    zcl_list_attrs of the stub)."""
    cwd.mkdir(parents=True, exist_ok=True)   # the stub's NV lives in its working directory
    args = [str(binary), "--device-config", config, "--freeze-time"]
    if dp_config:
        args += ["--dp-config", dp_config]
    out = subprocess.run(args, input="zcl_list_endpoints\nzcl_list_attrs\nq\n", capture_output=True,
                         text=True, timeout=10, cwd=cwd, check=True,
                         env={**os.environ, "SWD_TARGET_CONNECT": "0"}).stdout
    types = {int(m[1]): (int(m[2], 16), int(m[3], 16)) for m in re.finditer(
        r"^Endpoint (\d+): profile 0x([0-9a-f]{4}) device 0x([0-9a-f]{4})", out, re.M)}
    layout: dict[int, EndpointLayout] = {}
    endpoint = table = None
    for line in out[out.index("=== Zigbee Attributes ==="):].splitlines():
        if m := re.match(r"Endpoint (\d+):", line):
            profile, device_type = types[int(m[1])]
            endpoint = layout[int(m[1])] = EndpointLayout(profile, device_type, {}, {})
        elif m := re.match(r"\s+Cluster 0x([0-9a-f]{4}) \((server|client)\)", line):
            table = getattr(endpoint, m[2]).setdefault(int(m[1], 16), {})
        elif m := re.match(r"\s+Attr 0x([0-9a-f]{4}) \(type 0x([0-9a-f]{2}),", line):
            table[int(m[1], 16)] = int(m[2], 16)
    assert layout and set(layout) == set(types), out
    return layout


# --------------------------------------------------------------------------
# The stub as the module's Zigbee side


@dataclass(frozen=True)
class Frame:
    """One ZCL request ZHA sent, and how the firmware took it."""

    endpoint: int
    cluster: int
    kind: str                         # read, write, report, command, other
    command: int
    attributes: tuple[tuple[int, f.Status], ...] = ()
    status: f.Status = f.Status.SUCCESS


def stub_value(type_id: int, raw: str) -> Any:
    """A value as the stub prints it (stub_app_attribute_value_to_string), in the
    zigpy type of its ZCL type."""
    python_type = f.DataType.from_type_id(type_id).python_type
    if type_id == OCTET_STR:
        return python_type(b"" if raw == "-" else bytes.fromhex(raw))
    if type_id in (CHAR_STR, LONG_CHAR_STR):
        return python_type(raw)
    if re.fullmatch(r"\d+", raw):
        return python_type(int(raw))
    # The stub's fallback for the types it has no text form of: the bytes, in hex.
    return python_type.deserialize(bytes.fromhex(raw.replace(" ", "")))[0]


def stub_text(type_id: int, value: Any) -> str:
    """A value ZHA writes, as zcl_write takes it."""
    if type_id == OCTET_STR:
        return bytes(value).hex().upper() or "-"
    if type_id in (CHAR_STR, LONG_CHAR_STR):
        return str(value)
    return str(int(value))


class FirmwareBridge:
    """Answers the ZCL frames ZHA sends to the module from the stub."""

    def __init__(self, device: Device, layout: dict[int, EndpointLayout]) -> None:
        self.device = device
        self.layout = layout
        self.frames: list[Frame] = []
        self.binds: list[tuple[int, int]] = []

    def attach(self, zigpy_device: zigpy.device.ZigbeeDevice) -> None:
        for endpoint_id, endpoint in zigpy_device.endpoints.items():
            if not endpoint_id:
                continue                    # ZDO
            endpoint.request = partial(self._request, endpoint)
            for cluster in (*endpoint.in_clusters.values(), *endpoint.out_clusters.values()):
                cluster.bind = AsyncMock(side_effect=partial(self._bind, endpoint_id, cluster))
                cluster.unbind = AsyncMock(return_value=[f.Status.SUCCESS])

    async def _bind(self, endpoint_id: int, cluster: Any, *args: Any, **kwargs: Any) -> list:
        self.binds.append((endpoint_id, cluster.cluster_id))
        return [f.Status.SUCCESS]

    def refused(self, kind: str | None = None) -> list[tuple[int, int, int, f.Status]]:
        """(endpoint, cluster, attribute, status) of every attribute the firmware
        did not take."""
        return [(frame.endpoint, frame.cluster, attribute, status)
                for frame in self.frames if kind in (None, frame.kind)
                for attribute, status in frame.attributes if status != f.Status.SUCCESS]

    async def _request(self, endpoint: Any, cluster: int, sequence: int, data: bytes,
                       *args: Any, **kwargs: Any) -> Any:
        hdr, payload = f.ZCLHeader.deserialize(data)
        to_server = hdr.direction == f.Direction.Client_to_Server
        zcl_cluster = (endpoint.in_clusters if to_server else endpoint.out_clusters)[cluster]
        ep = self.layout[endpoint.endpoint_id]
        table = (ep.server if to_server else ep.client).get(cluster)
        assert table is not None, f"ZHA has cluster 0x{cluster:04x} the firmware does not"
        # No cluster of this firmware's dimmers takes a manufacturer code.
        assert hdr.manufacturer is None, f"manufacturer specific frame to 0x{cluster:04x}"
        reply = (self._general(endpoint.endpoint_id, cluster, table, hdr, payload)
                 if hdr.frame_control.is_general
                 else self._command(endpoint.endpoint_id, cluster, hdr, payload))
        if reply is None:
            return None
        command, body = reply
        answer = f.ZCLHeader.general(
            tsn=hdr.tsn, command_id=command,
            direction=f.Direction.Server_to_Client if to_server else f.Direction.Client_to_Server)
        # Through the wire format, as a frame off the air would come.
        return zcl_cluster.deserialize(answer.serialize() + body)[1]

    def _general(self, endpoint_id: int, cluster: int, table: dict[int, int], hdr: f.ZCLHeader,
                 payload: bytes) -> tuple[int, bytes] | None:
        general = f.GeneralCommand
        if hdr.command_id not in (general.Read_Attributes, general.Write_Attributes,
                                  general.Configure_Reporting):
            self.frames.append(Frame(endpoint_id, cluster, "other", hdr.command_id,
                                     status=f.Status.UNSUP_GENERAL_COMMAND))
            return general.Default_Response, bytes([hdr.command_id,
                                                    f.Status.UNSUP_GENERAL_COMMAND])
        request, rest = f.GENERAL_COMMANDS[hdr.command_id].schema.deserialize(payload)
        assert not rest, (hdr, payload)

        if hdr.command_id == general.Read_Attributes:
            done, body = [], b""
            for attribute in request.attribute_ids:
                if attribute not in table:
                    status = f.Status.UNSUPPORTED_ATTRIBUTE
                    body += f.ReadAttributeRecord(attrid=attribute, status=status).serialize()
                else:
                    status = f.Status.SUCCESS
                    value = stub_value(table[attribute], self.device.read_zigbee_attr(
                        endpoint_id, cluster, attribute))
                    body += f.ReadAttributeRecord(
                        attrid=attribute, status=status,
                        value=f.TypeValue(type=table[attribute], value=value)).serialize()
                done.append((int(attribute), status))
            self.frames.append(Frame(endpoint_id, cluster, "read", hdr.command_id, tuple(done)))
            return general.Read_Attributes_rsp, body

        if hdr.command_id == general.Write_Attributes:
            done = []
            for attribute in request.attributes:
                if attribute.attrid not in table:
                    status = f.Status.UNSUPPORTED_ATTRIBUTE
                elif attribute.value.type != table[attribute.attrid]:
                    status = f.Status.INVALID_DATA_TYPE     # as the stacks answer
                else:
                    result = self.device.p.exec(
                        f"zcl_write {endpoint_id} 0x{cluster:04X} 0x{attribute.attrid:04X} "
                        f"{stub_text(table[attribute.attrid], attribute.value.value)}")
                    status = (f.Status.SUCCESS if result.ok
                              else f.Status.READ_ONLY if "read_only" in result.payload
                              else f.Status.INVALID_VALUE)
                done.append((int(attribute.attrid), status))
            self.frames.append(Frame(endpoint_id, cluster, "write", hdr.command_id, tuple(done)))
            failed = [(attribute, status) for attribute, status in done
                      if status != f.Status.SUCCESS]
            return general.Write_Attributes_rsp, (
                b"".join(bytes([status]) + t.uint16_t(attribute).serialize()
                         for attribute, status in failed) or bytes([f.Status.SUCCESS]))

        done = []
        for record in request.config_records:
            status = (f.Status.UNSUPPORTED_ATTRIBUTE if record.attrid not in table
                      else f.Status.INVALID_DATA_TYPE if record.datatype != table[record.attrid]
                      else f.Status.SUCCESS)
            done.append((int(record.attrid), status))
        self.frames.append(Frame(endpoint_id, cluster, "report", hdr.command_id, tuple(done)))
        failed = [(attribute, status) for attribute, status in done if status != f.Status.SUCCESS]
        return general.Configure_Reporting_rsp, (
            b"".join(bytes([status, 0]) + t.uint16_t(attribute).serialize()
                     for attribute, status in failed) or bytes([f.Status.SUCCESS]))

    def _command(self, endpoint_id: int, cluster: int, hdr: f.ZCLHeader,
                 payload: bytes) -> tuple[int, bytes]:
        result = self.device.p.exec(
            f"zcl_cmd {endpoint_id} 0x{cluster:04X} 0x{hdr.command_id:02X} "
            + " ".join(f"{byte:02X}" for byte in payload))
        status = (f.Status.SUCCESS if result.ok and result.payload.get("result") == "PROCESSED"
                  else f.Status.FAILURE)
        self.frames.append(Frame(endpoint_id, cluster, "command", hdr.command_id, status=status))
        return f.GeneralCommand.Default_Response, bytes([hdr.command_id, status])


# --------------------------------------------------------------------------
# ZHA


class NoRadio(ControllerApplication):
    """A zigpy application with nothing behind it."""

    async def add_endpoint(self, descriptor): pass
    async def connect(self): pass
    async def disconnect(self): pass
    async def force_remove(self, dev): pass
    async def load_network_info(self, *, load_devices=False): pass
    async def permit_ncp(self, time_s=60): pass
    async def permit_with_link_key(self, node, link_key, time_s=60): pass
    async def reset_network_info(self): pass
    async def send_packet(self, packet): pass
    async def start_network(self): pass
    async def write_network_info(self, *, network_info, node_info): pass
    async def move_network_to_channel(self, new_channel, *, num_broadcasts=5): pass


def _application() -> NoRadio:
    app = NoRadio({
        zigpy.config.CONF_DATABASE: None,
        zigpy.config.CONF_DEVICE: {zigpy.config.CONF_DEVICE_PATH: "/dev/null"},
        zigpy.config.CONF_NWK_BACKUP_ENABLED: False,
        zigpy.config.CONF_TOPO_SCAN_ENABLED: False,
        zigpy.config.CONF_OTA: {zigpy.config.CONF_OTA_ENABLED: False},
    })
    ieee = t.EUI64.convert(COORDINATOR_IEEE)
    app.state.node_info.nwk = 0x0000
    app.state.node_info.ieee = ieee
    app.state.network_info.pan_id = 0x1234
    app.state.network_info.extended_pan_id = ieee
    app.state.network_info.channel = 15
    coordinator = app.add_device(nwk=0x0000, ieee=ieee)
    coordinator.node_desc = zdo_t.NodeDescriptor()
    coordinator.node_desc.logical_type = zdo_t.LogicalType.Coordinator
    coordinator.manufacturer, coordinator.model = "Test", "Coordinator"
    endpoint = coordinator.add_endpoint(1)
    endpoint.add_input_cluster(0x0000)
    endpoint.profile_id = 0x0104
    return app


def _router_descriptor() -> zdo_t.NodeDescriptor:
    """A mains-powered router, as the modules announce themselves."""
    flags = zdo_t.NodeDescriptor.MACCapabilityFlags
    return zdo_t.NodeDescriptor(
        logical_type=zdo_t.LogicalType.Router, complex_descriptor_available=0,
        user_descriptor_available=0, reserved=0, aps_flags=0,
        frequency_band=zdo_t.NodeDescriptor.FrequencyBand.Freq2400MHz,
        mac_capability_flags=(flags.AllocateAddress | flags.MainsPowered
                              | flags.FullFunctionDevice | flags.RxOnWhenIdle),
        manufacturer_code=0x1141, maximum_buffer_size=82, maximum_incoming_transfer_size=82,
        server_mask=11264, maximum_outgoing_transfer_size=82,
        descriptor_capability_field=zdo_t.NodeDescriptor.DescriptorCapability.NONE)


@dataclass
class Bench:
    """ZHA, the module as ZHA has it, and the stub behind it."""

    loop: asyncio.AbstractEventLoop
    gateway: Gateway
    module: Any                                  # zha.zigbee.device.Device
    bridge: FirmwareBridge
    proc: StubProc
    firmware: Device
    layout: dict[int, EndpointLayout]
    settle: Callable[[], None] = field(repr=False, default=lambda: None)
    _report_tsn: int = field(repr=False, default=0x80)
    _stack: contextlib.ExitStack = field(repr=False, default_factory=contextlib.ExitStack)

    def run(self, awaitable: Any) -> Any:
        """Run a ZHA call to its end, with everything it set off, and let the
        dimming MCU answer what the firmware then sent it."""
        async def done() -> Any:
            result = await awaitable
            await self.gateway.async_block_till_done()
            return result
        result = self.loop.run_until_complete(done())
        self.settle()
        return result

    def report(self, endpoint_id: int, cluster_id: int, attribute: int) -> None:
        """An attribute report of the firmware to ZHA, with the value the firmware has now.
        The report itself is this harness's (it has no radio): what the firmware sends once
        ZHA has bound the cluster and set its reporting (bridge.binds, the "report" frames)."""
        type_id = self.layout[endpoint_id].server[cluster_id][attribute]
        value = stub_value(type_id, self.firmware.read_zigbee_attr(endpoint_id, cluster_id, attribute))
        cluster = self.module.device.endpoints[endpoint_id].in_clusters[cluster_id]
        self._report_tsn = (self._report_tsn + 1) & 0xFF
        header = f.ZCLHeader.general(tsn=self._report_tsn, command_id=f.GeneralCommand.Report_Attributes,
                                     direction=f.Direction.Server_to_Client)
        body = f.Attribute(attrid=attribute, value=f.TypeValue(type=type_id, value=value)).serialize()

        async def deliver() -> None:
            # Through the wire format, as a frame off the air would come.
            hdr, args = cluster.deserialize(header.serialize() + body)
            cluster.handle_message(hdr, args)
            await self.gateway.async_block_till_done()
        self.loop.run_until_complete(deliver())

    def entities(self, platform: str | None = None) -> list[Any]:
        return [entity for entity in self.module.platform_entities.values()
                if platform in (None, str(entity.PLATFORM))]

    def entity(self, platform: str, name: str, by: str = "unique_id") -> Any:
        """The one entity whose unique id ends with name, or (by="translation_key")
        whose translation key is name."""
        found = [entity for entity in self.entities(platform)
                 if (entity.translation_key == name if by == "translation_key"
                     else entity.unique_id.endswith(name))]
        assert len(found) == 1, (platform, name, [getattr(entity, by) for entity in self.entities(platform)])
        return found[0]

    def close(self) -> None:
        try:
            self.loop.run_until_complete(self.gateway.shutdown())
        finally:
            self._stack.close()
            self.proc.stop()
            self.loop.close()


def write_quirk(directory: Path) -> Path:
    """The quirk file as the build generates it, in a folder for ZHA's
    custom_quirks_path."""
    directory.mkdir(parents=True, exist_ok=True)
    source = subprocess.run([sys.executable, "helper_scripts/make_zha_quirk.py", "device_db.yaml"],
                            cwd=ROOT, check=True, capture_output=True, text=True).stdout
    (directory / "switch_quirk.py").write_text(source)
    return directory


Chip = Callable[[StubProc, Device], Callable[[], None]]


def bench(config: str, dp_config: str, quirks: Path, tmp_path: Path, binary: Path = STUB,
          chip: Chip | None = None) -> Bench:
    """Start the stub with a board's config and let ZHA find it as a module that
    has just been interviewed.

    binary: the build of the stub to run (a board's own flags).
    chip(proc, firmware): the dimming MCU. It makes its first contact with the
    started firmware and returns what lets it answer the firmware later."""
    layout = firmware_layout(config, dp_config, tmp_path / "layout", binary)
    proc = StubProc(cmd=[str(binary)], device_config=config, dp_config=dp_config or None).start()
    stack = contextlib.ExitStack()
    loop = asyncio.new_event_loop()
    try:
        firmware = Device(proc)
        settle = chip(proc, firmware) if chip else (lambda: None)
        app = _application()
        # The gateway makes its application from the radio type's class.
        stack.enter_context(patch("bellows.zigbee.application.ControllerApplication.new",
                                  return_value=app))
        stack.enter_context(patch("bellows.zigbee.application.ControllerApplication",
                                  return_value=app))
        # ZDO (binding among it) has no stub behind it: every request succeeds.
        stack.enter_context(patch("zigpy.device.ZigbeeDevice.request",
                                  return_value=[f.Status.SUCCESS]))
        data = ZHAData(config=ZHAConfiguration(
            coordinator_configuration=CoordinatorConfiguration(radio_type="ezsp", path="/dev/null"),
            quirks_configuration=QuirksConfiguration(
                enabled=True, setup_function=zhaquirks.setup, custom_quirks_path=str(quirks),
                uninitialized_packet_handler=(
                    zhaquirks.legacy.handle_message_from_uninitialized_sender))))

        async def start() -> tuple[Gateway, Any, FirmwareBridge]:
            gateway = await Gateway.async_from_config(data)
            await gateway.async_initialize()
            await gateway.async_block_till_done()

            manufacturer, model = config.split(";")[:2]
            device = zigpy.device.ZigbeeDevice(app, t.EUI64.convert(MODULE_IEEE), 0x1234)
            device.manufacturer, device.model = manufacturer, model
            device.node_desc = _router_descriptor()
            device.last_seen = time.time()
            for endpoint_id, ep in layout.items():
                endpoint = device.add_endpoint(endpoint_id)
                endpoint.profile_id = ep.profile
                endpoint.device_type = ep.device_type
                for cluster in ep.server:
                    endpoint.add_input_cluster(cluster)
                for cluster in ep.client:
                    endpoint.add_output_cluster(cluster)
            device = DEVICE_REGISTRY.resolve(device)
            bridge = FirmwareBridge(firmware, layout)
            bridge.attach(device)
            app.devices[device.ieee] = device
            await gateway.async_device_initialized(device)
            await gateway.async_block_till_done()
            return gateway, gateway.get_device(device.ieee), bridge

        gateway, module, bridge = loop.run_until_complete(start())
    except BaseException:
        stack.close()
        proc.stop()
        loop.close()
        raise
    return Bench(loop, gateway, module, bridge, proc, firmware, layout, settle, _stack=stack)


@contextlib.contextmanager
def running(config: str, dp_config: str, quirks: Path, tmp_path: Path, binary: Path = STUB,
            chip: Chip | None = None) -> Iterator[Bench]:
    made = bench(config, dp_config, quirks, tmp_path, binary, chip)
    try:
        yield made
    finally:
        made.close()
