"""Flydigi ControllerKey identifiers.

The mapping blob stores a 32-entry table indexed by these ids; each entry's
target byte is also one of these ids (or a special marker).

Sources
-------
* Space Station 4 ``MappingConfigParserV30`` / ``ControllerKey`` enum.
* flydigictl ``pkg/flydigi/config/unmarshal.go`` (same ids).
* openflydigi ``flydigi/mapping.py`` (same ids, names ``thl``/``thr``).
"""

from __future__ import annotations

#: id -> canonical name
KEY_NAMES: dict[int, str] = {
    0: "up",
    1: "right",
    2: "down",
    3: "left",
    4: "a",
    5: "b",
    6: "select",
    7: "x",
    8: "y",
    9: "start",
    10: "lb",
    11: "rb",
    12: "lt",
    13: "rt",
    14: "thl",   # left stick click
    15: "thr",   # right stick click
    16: "c",
    17: "z",
    18: "m1",
    19: "m2",
    20: "m3",
    21: "m4",
    22: "m5",
    23: "m6",
    24: "menu",  # silkscreened "Fn" on most pads
    25: "turbo",
    27: "home",
    28: "back",
}

#: name -> id
KEY_IDS: dict[str, int] = {name: key for key, name in KEY_NAMES.items()}

#: aliases people actually type
ALIASES: dict[str, str] = {
    "l3": "thl",
    "r3": "thr",
    "thumb_l": "thl",
    "thumb_r": "thr",
    "lstick": "thl",
    "rstick": "thr",
    "dpad_up": "up",
    "dpad_down": "down",
    "dpad_left": "left",
    "dpad_right": "right",
    "guide": "home",
    "fn": "menu",
    "view": "back",
    "menu_button": "start",
}

#: special target bytes
TARGET_MACRO = 0x20
TARGET_KEYBOARD = 0xFE
TARGET_IDENTITY = 0xFF

SPECIAL_TARGETS: dict[str, int] = {
    "macro": TARGET_MACRO,
    "none": TARGET_IDENTITY,
    "identity": TARGET_IDENTITY,
    "default": TARGET_IDENTITY,
    "kb": TARGET_KEYBOARD,
    "keyboard": TARGET_KEYBOARD,
    "kbm": TARGET_KEYBOARD,
    "keyboard_mouse": TARGET_KEYBOARD,
}


def normalize(name: str) -> str:
    """Lower-case and resolve a user-facing button alias to a canonical name."""
    key = name.strip().lower().replace("-", "_").replace(" ", "_")
    return ALIASES.get(key, key)


def resolve_key(name: str) -> int:
    """Resolve a button name to a ControllerKey id, or raise ValueError."""
    key = normalize(name)
    if key in KEY_IDS:
        return KEY_IDS[key]
    raise ValueError(
        f"unknown button {name!r}; known buttons: {', '.join(sorted(KEY_IDS))}"
    )


def resolve_target(name: str) -> int:
    """Resolve a mapping target: a button name or a special marker."""
    key = normalize(name)
    if key in SPECIAL_TARGETS:
        return SPECIAL_TARGETS[key]
    return resolve_key(name)


def key_name(key: int) -> str:
    return KEY_NAMES.get(key, f"0x{key:02x}")
