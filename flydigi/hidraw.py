"""Minimal Linux hidraw access with no third-party dependencies.

Why not hidapi/python-evdev?
    hidapi needs a compiled binding; hidraw + a few ioctls is enough for
    Flydigi's DInput vendor interface (report id 5 out / 4 in).

The vendor interface is ``04b4:2412`` interface 2, HID usage page ``0xFFA0``.
It exists only in DInput mode.  In XInput mode (``045e:028e``) the single
vendor-specific USB interface is claimed by ``xpad`` and Linux exposes no
hidraw node, so configuration over hidraw is impossible there.
"""

from __future__ import annotations

import fcntl
import glob
import os
import select
import struct
import time
from dataclasses import dataclass, field
from pathlib import Path

HIDIOCGRAWINFO = 0x80084803  # _IOR('H', 0x03, struct hidraw_devinfo)

# Flydigi ids
DINPUT_VID = 0x04B4
DINPUT_PID = 0x2412
DINPUT_USAGE_PAGE = 0xFFA0
DINPUT_INTERFACE = 2

XINPUT_VID = 0x045E
XINPUT_PID = 0x028E

NEW_VENDOR_ID = 0x37D7  # Apex 5/6, Vader 5 Pro (new protocol, not supported yet)


@dataclass
class HidrawDevice:
    path: str
    name: str
    vid: int
    pid: int
    bus: int = 0
    interface: int | None = None
    usage_pages: tuple[int, ...] = ()
    usb_path: str | None = None
    writable: bool = False
    output_report_size: int | None = None

    @property
    def is_flydigi_dinput(self) -> bool:
        return self.vid == DINPUT_VID and self.pid == DINPUT_PID

    @property
    def is_vendor_interface(self) -> bool:
        return DINPUT_USAGE_PAGE in self.usage_pages

    def describe(self) -> str:
        iface = f" if{iface}" if (iface := self.interface) is not None else ""
        pages = ", ".join(f"0x{p:04X}" for p in self.usage_pages) or "?"
        perm = "rw" if self.writable else "no-access"
        size = f" out={self.output_report_size}B" if self.output_report_size else ""
        return (
            f"{self.path}  {self.vid:04x}:{self.pid:04x}{iface}  "
            f"{self.name!r}  usage_pages=[{pages}]{size}  {perm}"
        )


def _read_text(path: str) -> str:
    try:
        return Path(path).read_text(errors="replace")
    except OSError:
        return ""


def _uevent(path: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in _read_text(path).splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            out[k] = v
    return out


def parse_report_descriptor(data: bytes) -> tuple[tuple[int, int], ...]:
    """Return ``(usage_page, usage)`` for every Application collection.

    This is a deliberately small HID descriptor parser: it only tracks global
    Usage Page and local Usage items, which is all we need to identify vendor
    collections (0xFFA0).
    """
    size_map = {0: 0, 1: 1, 2: 2, 3: 4}
    usage_page = 0
    usages: list[int] = []
    apps: list[tuple[int, int]] = []
    i = 0
    n = len(data)
    while i < n:
        prefix = data[i]
        i += 1
        if prefix == 0xFE:  # long item
            if i >= n:
                break
            size = data[i]
            i += 1 + size
            continue
        size = size_map[prefix & 0x03]
        itype = (prefix >> 2) & 0x03
        tag = (prefix >> 4) & 0x0F
        value = int.from_bytes(data[i : i + size], "little") if size else 0
        i += size
        if itype == 1:  # global
            if tag == 0x0:
                usage_page = value
        elif itype == 2:  # local
            if tag == 0x0:
                usages.append(value)
        else:  # main
            if tag == 0xA:  # Collection
                if value == 0x01 and usages:  # Application
                    apps.append((usage_page, usages[0]))
            usages = []
    return tuple(dict.fromkeys(apps))


def parse_report_sizes(data: bytes) -> dict[tuple[int, int], int]:
    """Return ``{(kind, report_id): bytes}`` for Input/Output/Feature reports.

    ``kind`` is 8 (Input), 9 (Output) or 11 (Feature); the size includes the
    report-id byte for numbered reports.  This is only used to pad writes to the
    length the descriptor declares, because some kernels/hosts reject a short
    output report.
    """
    size_map = {0: 0, 1: 1, 2: 2, 3: 4}
    report_id = 0
    report_size = 0
    report_count = 0
    bits: dict[tuple[int, int], int] = {}
    i = 0
    n = len(data)
    while i < n:
        prefix = data[i]
        i += 1
        if prefix == 0xFE:  # long item
            if i >= n:
                break
            length = data[i]
            i += 1 + length
            continue
        size = size_map[prefix & 0x03]
        itype = (prefix >> 2) & 0x03
        tag = (prefix >> 4) & 0x0F
        value = int.from_bytes(data[i : i + size], "little") if size else 0
        i += size
        if itype == 1:  # global
            if tag == 0x7:
                report_size = value
            elif tag == 0x8:
                report_id = value
            elif tag == 0x9:
                report_count = value
        elif itype == 0 and tag in (0x8, 0x9, 0xB):  # main: Input/Output/Feature
            bits[(tag, report_id)] = bits.get((tag, report_id), 0) + report_size * report_count
    out: dict[tuple[int, int], int] = {}
    for (kind, rid), total in bits.items():
        out[(kind, rid)] = (total + 7) // 8 + (1 if rid else 0)
    return out


def _interface_number(hid_device_dir: str) -> int | None:
    """Walk up to the USB interface directory (``1-12:1.2``) and read the number."""
    try:
        p = Path(os.path.realpath(hid_device_dir))
    except OSError:
        return None
    for parent in [p, *p.parents]:
        name = parent.name
        if ":" in name and "." in name.split(":", 1)[1]:
            try:
                return int(name.split(":", 1)[1].split(".", 1)[1])
            except (IndexError, ValueError):
                return None
    return None


def _usb_path(hid_device_dir: str) -> str | None:
    try:
        p = Path(os.path.realpath(hid_device_dir))
    except OSError:
        return None
    for parent in [p, *p.parents]:
        name = parent.name
        if name.count("-") == 1 and ":" not in name and name[0].isdigit():
            return name
    return None


def list_devices() -> list[HidrawDevice]:
    """Enumerate hidraw nodes from sysfs (works without device permissions)."""
    devices: list[HidrawDevice] = []
    for sysdir in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        devdir = os.path.join(sysdir, "device")
        uevent = _uevent(os.path.join(devdir, "uevent"))
        hid_id = uevent.get("HID_ID", "")
        try:
            _bus, vid_s, pid_s = hid_id.split(":")
            bus, vid, pid = int(_bus, 16), int(vid_s, 16), int(pid_s, 16)
        except ValueError:
            continue
        try:
            raw = Path(os.path.join(devdir, "report_descriptor")).read_bytes()
            apps = parse_report_descriptor(raw)
            sizes = parse_report_sizes(raw)
        except OSError:
            apps = ()
            sizes = {}
        node = "/dev/" + os.path.basename(sysdir)
        devices.append(
            HidrawDevice(
                path=node,
                name=uevent.get("HID_NAME", "").strip(),
                vid=vid,
                pid=pid,
                bus=bus,
                interface=_interface_number(devdir),
                usage_pages=tuple(page for page, _usage in apps),
                usb_path=_usb_path(devdir),
                writable=os.access(node, os.R_OK | os.W_OK),
                output_report_size=sizes.get((9, 5)),
            )
        )
    return devices


def find_dinput(require_usage_page: bool = True) -> HidrawDevice:
    """Find the Flydigi DInput vendor interface, or raise a helpful error."""
    candidates = [
        d for d in list_devices() if d.is_flydigi_dinput and (not require_usage_page or d.is_vendor_interface)
    ]
    if not candidates:
        raise DeviceNotFound(
            "Flydigi DInput interface (04b4:2412, usage page 0xFFA0) not found.\n"
            "  1. Connect the controller over USB.\n"
            "  2. Switch it to DInput mode: hold O + A until the LED turns blue.\n"
            "  3. Verify with: lsusb | grep 04b4\n"
            "In XInput mode (045e:028e) the config interface does not exist on Linux."
        )
    # Prefer the documented interface 2, then any vendor page node.
    candidates.sort(key=lambda d: (d.interface != DINPUT_INTERFACE, not d.is_vendor_interface))
    return candidates[0]


class DeviceNotFound(RuntimeError):
    pass


class Hidraw:
    """A single open hidraw node."""

    def __init__(self, device: HidrawDevice | str):
        self.device = device if isinstance(device, HidrawDevice) else None
        self.path = device.path if isinstance(device, HidrawDevice) else device
        self.report_length = self.device.output_report_size if self.device else None
        try:
            self.fd = os.open(self.path, os.O_RDWR | os.O_NONBLOCK)
        except PermissionError as exc:
            raise PermissionError(
                f"no permission to open {self.path}.\n"
                "Install the udev rule from scripts/99-flydigi.rules (see README) "
                "or run `flyctl doctor` for the exact command."
            ) from exc
        except FileNotFoundError as exc:
            raise DeviceNotFound(
                f"{self.path} disappeared; reconnect the controller and retry."
            ) from exc
        except OSError as exc:
            raise DeviceNotFound(f"cannot open {self.path}: {exc}") from exc

    # -- introspection -------------------------------------------------
    def raw_info(self) -> tuple[int, int, int]:
        buf = bytearray(8)
        fcntl.ioctl(self.fd, HIDIOCGRAWINFO, buf)
        bus, vid, pid = struct.unpack("=Ihh", bytes(buf))
        return bus, vid & 0xFFFF, pid & 0xFFFF

    # -- io ------------------------------------------------------------
    def write_report(self, packet: bytes) -> None:
        """Write an output report; byte 0 is the HID report number.

        The descriptor may declare a larger output report for this id (the
        Flydigi vendor interface reports 63 B). Some kernels reject a short
        write, so pad to the declared size; the protocol itself ignores the
        trailing zeros.
        """
        allowed = {0xEC, 0xEB, 0xEA, 0x22, 0x50, 0xED}
        if len(packet) < 2 or packet[0] != 5 or packet[1] not in allowed:
            raise ValueError("Command blocked: firmware/raw/LED commands are unavailable")
        if packet[1] == 0x50 and (len(packet) < 3 or packet[2] not in (2, 3)):
            raise ValueError("Subcommand blocked")
        if self.report_length and len(packet) < self.report_length:
            packet = packet + b"\x00" * (self.report_length - len(packet))
        written = os.write(self.fd, packet)
        if written != len(packet):
            raise OSError(f"short HID write: {written}/{len(packet)} bytes")

    def drain(self) -> None:
        """Discard already-queued input reports."""
        deadline = time.monotonic() + 0.1
        while time.monotonic() < deadline:
            try:
                if not os.read(self.fd, 64):
                    return
            except BlockingIOError:
                return
            except OSError:
                return

    def read_report(self, timeout: float = 1.0, size: int = 64) -> bytes | None:
        r, _, _ = select.select([self.fd], [], [], timeout)
        if not r:
            return None
        try:
            return os.read(self.fd, size)
        except BlockingIOError:
            return None

    def close(self) -> None:
        try:
            os.close(self.fd)
        except OSError:
            pass

    def __enter__(self) -> "Hidraw":
        return self

    def __exit__(self, *exc) -> None:
        self.close()
