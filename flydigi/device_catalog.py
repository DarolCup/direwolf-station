"""Flydigi DeviceType table (the byte returned by the device-info command).

Only the entries that matter for classic-protocol pads are listed; the full
table lives in Space Station's ``FlydigiControllerFactory`` and is mirrored by
the macOS project (``FlydigiKit/DeviceCatalog.swift``).

Direwolf 3 is ``fp3``: device ids 95 (retail) and 97 (Naruto edition).
"""

from __future__ import annotations

#: DeviceType id -> (device code, marketing name)
DEVICES: dict[int, tuple[str, str]] = {
    24: ("k1", "Flydigi Apex 3"),
    25: ("fp1", "Flydigi Direwolf (FP1)"),
    26: ("k1", "Flydigi Apex 3 (edition)"),
    28: ("f3", "Flydigi Vader 3"),
    29: ("k1", "Flydigi Apex 3 (edition)"),
    30: ("fp1", "Flydigi Direwolf (FP1)"),
    31: ("fp1", "Flydigi Direwolf (FP1)"),
    80: ("f3p", "Flydigi Vader 3 Pro"),
    81: ("f3p", "Flydigi Vader 3 Pro One Piece"),
    82: ("fp2", "Flydigi Direwolf 2 (FP2)"),
    83: ("fp2", "Flydigi Direwolf 2 (FP2)"),
    84: ("k2", "Flydigi Apex 4"),
    85: ("f4", "Flydigi Vader 4 Pro"),
    86: ("k2", "Flydigi Apex 4 EVA"),
    87: ("k2", "Flydigi Apex 4 STN"),
    88: ("f3p", "Flydigi Vader 3 Pro EVA"),
    89: ("fp2", "Flydigi Direwolf 2 (FP2)"),
    90: ("fp2", "Flydigi Direwolf 2 (FP2)"),
    91: ("f4", "Flydigi Vader 4 Pro"),
    92: ("k2", "Flydigi Apex 4 Assassin's Creed"),
    93: ("k2", "Flydigi Apex 4 (RUS)"),
    94: ("fp2", "Flydigi Direwolf 2 (FP2)"),
    95: ("fp3", "Flydigi Direwolf 3"),
    97: ("fp3", "Flydigi Direwolf 3 Naruto"),
    102: ("k2", "Flydigi Apex 4 HSH"),
    103: ("k2", "Flydigi Apex 4 GS"),
    104: ("k2", "Flydigi Apex 4 SRS"),
    105: ("f4", "Flydigi Vader 4 Pro (105)"),
    128: ("k5", "Flydigi Apex 5"),
    129: ("k5", "Flydigi Apex 5 EVA"),
    130: ("f5", "Flydigi Vader 5 Pro"),
    132: ("fp4", "Flydigi Direwolf 4"),
    133: ("k5", "Flydigi Apex 5 MM"),
    134: ("k5", "Flydigi Apex 5 SRS"),
    135: ("k5", "Flydigi Apex 5 GS"),
    136: ("k5", "Flydigi Apex 5 LZ"),
    144: ("f5", "Flydigi Vader 5 DBZ"),
    145: ("f5", "Flydigi Vader 5 HK3"),
    146: ("fp4", "Flydigi Direwolf 4 GS"),
    147: ("fp4", "Flydigi Direwolf 4 JDB"),
    148: ("fp4", "Flydigi Direwolf 4 MRFZ"),
    149: ("k6", "Flydigi Apex 6"),
    150: ("k6", "Flydigi Apex 6 Pro"),
    152: ("k6", "Flydigi Apex 6 Pro Phantom Blade Zero"),
}

#: devices that speak the classic (A5/05) protocol
CLASSIC_IDS = frozenset(
    [24, 25, 26, 28, 29, 30, 31, 80, 81, 82, 83, 84, 85, 86, 87, 88, 89, 90, 91, 92, 93, 94, 95, 97, 102, 103, 104, 105, 132, 146, 147, 148]
)

#: devices that use the new 5A A5 protocol (not supported by this project)
NEW_PROTOCOL_IDS = frozenset([128, 129, 130, 133, 134, 135, 136, 144, 145, 149, 150, 152])


def device_code(device_id: int) -> str | None:
    return DEVICES.get(device_id, (None, None))[0]


def model_name(device_id: int) -> str:
    code, name = DEVICES.get(device_id, (None, None))
    if name is None:
        return f"Flydigi controller (id {device_id})"
    return f"{name} [{code}]"
