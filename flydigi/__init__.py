"""Native Linux configuration library for Flydigi classic-protocol controllers.

Speaks the vendor HID interface that exists while the controller is in DInput
mode (``04b4:2412``, interface 2, usage page ``0xFFA0``). No Windows, no Wine,
no third-party dependencies.
"""

from __future__ import annotations

__version__ = "0.3.0"

from .blob import GamepadConfig
from .device_catalog import DEVICES, device_code, model_name
from .hidraw import (
    DINPUT_PID,
    DINPUT_USAGE_PAGE,
    DINPUT_VID,
    Hidraw,
    HidrawDevice,
    find_dinput,
    list_devices,
)
from .protocol import DeviceInfo, ProtocolError, Session

__all__ = [
    "__version__",
    "GamepadConfig",
    "DEVICES",
    "device_code",
    "model_name",
    "DINPUT_VID",
    "DINPUT_PID",
    "DINPUT_USAGE_PAGE",
    "Hidraw",
    "HidrawDevice",
    "find_dinput",
    "list_devices",
    "Session",
    "DeviceInfo",
    "ProtocolError",
]
