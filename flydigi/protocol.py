"""Flydigi classic-protocol DInput framing (04b4:2412, report id 5/4).

References
----------
* docs/protocol.md in uiltonlopes/flydigi-space-station-mac (Apex 4, verified).
* pkg/flydigi/protocol/dinput/*.go in pipe01/flydigictl (Vader 3 Pro).
* openflydigi docs/findings-other-devices.md (classic dialect taxonomy).

Wire format
-----------
Output reports (host -> pad), report id 5::

    05 <cmd> <args...>                  zero padded to 12 bytes
    05 EA <n> A0 <cfg>                  config write header, 14 bytes
    05 22 <10 bytes> A0 <idx>           config write parcel, 14 bytes

Input reports (pad -> host), report id 4::

    04 xx xx <payload...>
    payload[0] = parcel index / first arg   (absolute byte 3)
    payload[?] ...
    command id at absolute byte 15 for bulk transfers

Bulk read replies carry the parcel index at ``buf[3]``, ten data bytes at
``buf[5:15]`` and the command id at ``buf[15]``.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from .hidraw import Hidraw

REPORT_ID = 5
INPUT_REPORT_ID = 4

# DInput command ids
CMD_DONGLE_INFO = 0x11
CMD_WRITE_CONFIG_DATA = 0x22
CMD_WRITE_CONFIG_START = 0xEA
CMD_READ_CONFIG = 0xEB
CMD_DEVICE_INFO = 0xEC
CMD_SWITCH_XINPUT = 0xED
CMD_READ_LED = 0xE5
CMD_WRITE_LED_START = 0xE7
CMD_WRITE_LED_DATA = 0x33
CMD_SUBFUNC = 0x50

#: command ids that acknowledge a config/LED write parcel
ACK_COMMANDS = frozenset({CMD_WRITE_CONFIG_START, CMD_WRITE_LED_START, CMD_WRITE_LED_DATA})

PARCEL_PAYLOAD = 10


def checksum_prefix(packet: bytes) -> int:
    """Byte-sum checksum used by the ``05 50 ...`` sub-commands."""
    return sum(packet) & 0xFF


def command(cmd: int, *args: int) -> bytes:
    """Build a 12-byte short command."""
    if len(args) > 10:
        raise ValueError("too many arguments for a 12-byte report")
    out = bytearray(12)
    out[0] = REPORT_ID
    out[1] = cmd
    out[2 : 2 + len(args)] = bytes(args)
    return bytes(out)


def _padded_checksum(packet: bytes) -> bytes:
    """Apply the DInput checksum in place and pad the command to 12 bytes.

    Space Station builds ``05 <cmd> … <0>`` and overwrites the trailing zero
    with the byte sum of everything before it (``Checksum.apply`` in the macOS
    reference), so the checksum is the last meaningful byte, not an extra one.
    """
    p = bytearray(packet)
    if not p:
        raise ValueError("empty packet")
    p[-1] = sum(p[:-1]) & 0xFF
    p += b"\x00" * (12 - len(p))
    return bytes(p[:12])


def read_config(slot: int = 0) -> bytes:
    return command(CMD_READ_CONFIG, slot)


def device_info() -> bytes:
    return command(CMD_DEVICE_INFO)


def switch_to_xinput() -> bytes:
    return command(CMD_SWITCH_XINPUT)


def read_random_id(slot: int = 0) -> bytes:
    return _padded_checksum(bytes([REPORT_ID, CMD_SUBFUNC, 0x02, slot, 0x00]))


def save_to_flash(random_id: int) -> bytes:
    return _padded_checksum(
        bytes([REPORT_ID, CMD_SUBFUNC, 0x03, (random_id >> 8) & 0xFF, random_id & 0xFF, 0x00])
    )


def write_config_packets(blob: bytes, slot: int = 0) -> list[bytes]:
    """Split a config blob into the header + 10-byte parcels."""
    n = (len(blob) + PARCEL_PAYLOAD - 1) // PARCEL_PAYLOAD
    if n > 0xFF:
        raise ValueError("config blob too large")
    header = bytearray(14)
    header[0] = REPORT_ID
    header[1] = CMD_WRITE_CONFIG_START
    header[2] = n
    header[3] = 0xA0
    header[4] = slot
    packets = [bytes(header)]
    for i in range(n):
        chunk = blob[i * PARCEL_PAYLOAD : (i + 1) * PARCEL_PAYLOAD]
        p = bytearray(14)
        p[0] = REPORT_ID
        p[1] = CMD_WRITE_CONFIG_DATA
        p[2 : 2 + len(chunk)] = chunk
        p[12] = 0xA0
        p[13] = i
        packets.append(bytes(p))
    return packets


@dataclass
class DeviceInfo:
    device_id: int
    mac: bytes
    firmware: str
    firmware_bytes: tuple[int, int]
    battery: int
    cpu: int
    connection: int
    motion: int
    mode: str = "DInput"

    @property
    def connection_name(self) -> str:
        return {1: "wired", 2: "dongle", 3: "bluetooth"}.get(self.connection, f"unknown({self.connection})")

    @property
    def model_name(self) -> str:
        from .device_catalog import model_name

        return model_name(self.device_id)


class ProtocolError(RuntimeError):
    pass


class Session:
    """Request/reply helper around an open DInput hidraw node."""

    def __init__(self, link: Hidraw):
        self.link = link

    # -- low level -----------------------------------------------------
    def _read_matching(self, predicate, timeout: float):
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            report = self.link.read_report(remaining)
            if report is None:
                return None
            if predicate(report):
                return report

    def request(self, packet: bytes, predicate, timeout: float = 1.0):
        self.link.drain()
        self.link.write_report(packet)
        return self._read_matching(predicate, timeout)

    # -- commands ------------------------------------------------------
    def get_device_info(self, timeout: float = 2.0) -> DeviceInfo:
        reply = self.request(
            device_info(),
            lambda r: len(r) > 15 and r[0] == INPUT_REPORT_ID and r[15] == CMD_DEVICE_INFO,
            timeout,
        )
        if reply is None:
            raise ProtocolError(
                "no device-info reply; is the pad really in DInput mode and does the "
                "hidraw node belong to the 0xFFA0 vendor interface?"
            )
        fw_l, fw_h = reply[9], reply[10]
        return DeviceInfo(
            device_id=reply[3],
            mac=bytes(reply[5:9]),
            firmware=f"{fw_h >> 4}.{fw_h & 0xF}.{fw_l >> 4}.{fw_l & 0xF}",
            firmware_bytes=(fw_l, fw_h),
            battery=reply[11],
            cpu=reply[12],
            connection=reply[13],
            motion=reply[14],
        )

    def read_config_blob(self, slot: int = 0, timeout: float = 3.0) -> bytes:
        """Read the mapping blob, adapting to the parcel count the pad sends."""
        self.link.drain()
        self.link.write_report(read_config(slot))
        parcels: dict[int, bytes] = {}
        deadline = time.monotonic() + timeout
        last_packet = time.monotonic()
        while time.monotonic() < deadline:
            remaining = min(deadline - time.monotonic(), 0.35)
            report = self.link.read_report(remaining)
            if report is None:
                # No more data for 350 ms: a complete burst ends here.
                if parcels and time.monotonic() - last_packet > 0.3:
                    break
                continue
            if len(report) < 16 or report[0] != INPUT_REPORT_ID or report[15] != CMD_READ_CONFIG:
                continue
            idx = report[3]
            if idx == 0xFF or idx > 120:
                continue
            if idx not in parcels:
                parcels[idx] = bytes(report[5:15])
                last_packet = time.monotonic()
            if len(parcels) >= 200:  # sanity cap; real blobs are 79-85 parcels
                break
        if not parcels:
            raise ProtocolError("no config parcels received")
        missing = [i for i in range(max(parcels) + 1) if i not in parcels]
        if missing:
            raise ProtocolError(f"incomplete config transfer, missing parcels: {missing[:8]}")
        return b"".join(parcels[i] for i in range(max(parcels) + 1))

    def write_config_blob(self, blob: bytes, slot: int = 0, retries: int = 3, timeout: float = 1.0) -> None:
        packets = write_config_packets(blob, slot)
        for i, packet in enumerate(packets):
            ok = False
            for _ in range(retries):
                self.link.drain()
                self.link.write_report(packet)
                # Acks carry a 1-based parcel index in r[3]; the header is
                # acknowledged with 0xFF. Require the exact command and index;
                # unrelated or delayed ACKs must not advance the transfer.
                reply = self._read_matching(
                    lambda r: len(r) > 15
                    and r[0] == INPUT_REPORT_ID
                    and r[15] == CMD_WRITE_CONFIG_START
                    and ((r[3] == 0xFF) if i == 0 else (r[3] == i)),
                    timeout,
                )
                if reply is not None:
                    ok = True
                    break
            if not ok:
                raise ProtocolError(f"no ack for config packet {i}/{len(packets) - 1}")

    def get_random_id(self, slot: int = 0, timeout: float = 2.0) -> int | None:
        reply = self.request(
            read_random_id(slot),
            lambda r: len(r) > 6
            and r[0] == INPUT_REPORT_ID
            and r[3] == CMD_SUBFUNC
            and r[4] == 0x02,
            timeout,
        )
        if reply is None:
            return None
        return (reply[5] << 8) | reply[6]

    def save(self, random_id: int, timeout: float = 2.0) -> bool:
        """Commit the written blob to flash.

        ``random_id`` is the value returned by :meth:`get_random_id`; the host
        sends ``random_id + 1`` (Space Station's convention) and the firmware
        echoes it back into the blob's ``dataVersion`` field.
        """
        self.link.drain()
        self.link.write_report(save_to_flash((random_id + 1) & 0xFFFF))
        reply = self._read_matching(
            lambda r: len(r) > 5
            and r[0] == INPUT_REPORT_ID
            and r[3] == CMD_SUBFUNC
            and r[4] == 0x03,
            timeout,
        )
        return reply is not None and len(reply) > 5 and reply[5] == 1

    def enter_xinput(self) -> None:
        """DInput -> XInput. The pad re-enumerates as 045e:028e."""
        self.link.drain()
        self.link.write_report(switch_to_xinput())
