"""Parser/editor for the classic Flydigi mapping blob (790 bytes on Apex 4).

Layout is taken from Space Station 4's ``MappingConfigParserV30`` and verified
on an Apex 4 (k2).  The classic protocol uses the same layout for the whole
family (Direwolf 3 included); fields that are not modelled are preserved
byte-for-byte because all edits mutate the original buffer in place.

Key areas
---------
* 0..1    protocol version, little-endian (0x0300 = "3.0")
* 2       parcel count stored in the header (77 on a 79-parcel transfer)
* 13..108 32 key entries of 3 bytes: target, turbo-enable, turbo-frequency
* 109..136 sticks
* 123..136 triggers
* 137..144 motion
* 145..153 vibration
* 185..224 adapter triggers
* 225..226 data version (the "random id" used by save-to-flash)
* 230..767 macro store (538 bytes, protocol <3.2; 10 macros at >=3.2)
* 770..789 profile title, UTF-16LE
"""

from __future__ import annotations

from dataclasses import dataclass

from . import keys as K

CONFIG_LEN = 790
KEY_TABLE_OFFSET = 13
KEY_COUNT = 32
MACRO_OFFSET = 230
MACRO_LEN = 538
TITLE_OFFSET = 770
TITLE_LEN = 20
DATA_VERSION_OFFSET = 225


@dataclass
class MacroAction:
    duration_ms: int
    key: int
    event: int  # 0 release, 1 press, 2 left stick, 3 right stick, 5 hold

    @property
    def event_name(self) -> str:
        return {0: "release", 1: "press", 2: "lstick", 3: "rstick", 5: "hold"}.get(self.event, str(self.event))


@dataclass
class Macro:
    key: int
    enable: int  # 0 none, 1 once, 2 press, 3 click
    actions: list[MacroAction]
    count: int = 0

    @property
    def enable_name(self) -> str:
        return {0: "off", 1: "once", 2: "hold", 3: "toggle"}.get(self.enable, str(self.enable))


class ConfigError(ValueError):
    pass


class GamepadConfig:
    def __init__(self, raw: bytes | bytearray):
        if len(raw) < DATA_VERSION_OFFSET + 2:
            raise ConfigError(f"config blob too short: {len(raw)} bytes")
        self.raw = bytearray(raw)
        self.proto_version = self.raw[0] | (self.raw[1] << 8)
        self.package_count = self.raw[2]

    # -- generic -------------------------------------------------------
    def __len__(self) -> int:
        return len(self.raw)

    @property
    def data_version(self) -> int:
        return (self.raw[DATA_VERSION_OFFSET] << 8) | self.raw[DATA_VERSION_OFFSET + 1]

    @data_version.setter
    def data_version(self, value: int) -> None:
        self.raw[DATA_VERSION_OFFSET] = (value >> 8) & 0xFF
        self.raw[DATA_VERSION_OFFSET + 1] = value & 0xFF

    # -- key table -----------------------------------------------------
    def _entry_offset(self, key: int) -> int:
        if not 0 <= key < KEY_COUNT:
            raise ConfigError(f"key id {key} outside the 32-entry table")
        return KEY_TABLE_OFFSET + key * 3

    def entry(self, key: int) -> tuple[int, int, int]:
        o = self._entry_offset(key)
        return self.raw[o], self.raw[o + 1], self.raw[o + 2]

    def mapping(self, key: int) -> tuple[str, int | None, int, int]:
        """Return (kind, target, turbo_enable, turbo_freq) for a physical key."""
        b0, b1, b2 = self.entry(key)
        if b0 == K.TARGET_MACRO:
            return "macro", None, b1, b2
        if b0 == K.TARGET_KEYBOARD:
            return "keyboard", None, b1, b2
        if b2 > 0:
            return "turbo", b0, b1, b2
        if b0 in (K.TARGET_IDENTITY, key) or b0 > 32:
            return "identity", None, 0, 0
        return "key", b0, 0, 0

    def set_mapping(self, key: int, target: int | None, *, turbo_enable: int = 0, turbo_freq: int = 0) -> None:
        """Write a key-table entry.

        ``target`` semantics depend on when ``turbo_freq`` is non-zero:
        with turbo the target is the button being turboed; otherwise special
        markers (0x20 macro, 0xFE keyboard, 0xFF identity) are allowed.
        """
        o = self._entry_offset(key)
        if turbo_freq:
            self.raw[o] = target if target is not None else K.TARGET_IDENTITY
            self.raw[o + 1] = turbo_enable & 0xFF
            self.raw[o + 2] = turbo_freq & 0xFF
        elif target is None or target == K.TARGET_IDENTITY or target == key:
            self.raw[o] = K.TARGET_IDENTITY
            self.raw[o + 1] = 0
            self.raw[o + 2] = 0
        else:
            self.raw[o] = target & 0xFF
            self.raw[o + 1] = turbo_enable & 0xFF
            self.raw[o + 2] = 0

    def reset_key(self, key: int) -> None:
        self.set_mapping(key, None)

    def remapped_keys(self) -> list[tuple[int, tuple[str, int | None, int, int]]]:
        out = []
        for key in range(KEY_COUNT):
            m = self.mapping(key)
            if m[0] != "identity":
                out.append((key, m))
        return out

    # -- title ---------------------------------------------------------
    @property
    def title(self) -> str:
        if len(self.raw) < TITLE_OFFSET + TITLE_LEN:
            return ""
        data = bytes(self.raw[TITLE_OFFSET : TITLE_OFFSET + TITLE_LEN])
        try:
            text = data.decode("utf-16-le", errors="replace")
        except UnicodeDecodeError:
            return ""
        return text.strip("\x00\uffff ")

    @title.setter
    def title(self, text: str) -> None:
        if len(self.raw) < TITLE_OFFSET + TITLE_LEN:
            return
        encoded = text.encode("utf-16-le")[:TITLE_LEN]
        encoded += b"\x00" * (TITLE_LEN - len(encoded))
        self.raw[TITLE_OFFSET : TITLE_OFFSET + TITLE_LEN] = encoded

    # -- macros --------------------------------------------------------
    def macros(self) -> list[Macro]:
        if len(self.raw) < MACRO_OFFSET + MACRO_LEN:
            return []
        data = bytes(self.raw[MACRO_OFFSET : MACRO_OFFSET + MACRO_LEN])
        max_macros, tick = (10, 1) if self.proto_version >= 0x0302 else (5, 10)
        n = data[0]
        if not 1 <= n <= max_macros:
            return []
        base = max_macros + 1
        out: list[Macro] = []
        for i in range(n):
            start = base + data[i + 1] * 4
            if i == n - 1:
                end = len(data)
            else:
                end = min(len(data), base + data[i + 2] * 4)
            if end <= start + 4:
                continue
            m = data[start:end]
            actions_count = m[1]
            if len(m) < actions_count * 4 + 4:
                actions_count = max(0, (len(m) - 4) // 4)
            actions: list[MacroAction] = []
            last = 0
            for j in range(actions_count):
                p = 4 + 4 * j
                if p + 3 >= len(m):
                    break
                t = (m[p] | (m[p + 1] << 8)) * tick
                actions.append(MacroAction(duration_ms=t - last, key=m[p + 2], event=m[p + 3]))
                last = t
            out.append(
                Macro(
                    key=m[0],
                    enable=m[3],
                    actions=actions,
                    count=m[1] | (m[2] << 8),
                )
            )
        return out

    def encode_macros(self, macros: list[Macro]) -> None:
        if len(self.raw) < MACRO_OFFSET + MACRO_LEN:
            return
        max_macros, tick = (10, 1) if self.proto_version >= 0x0302 else (5, 10)
        out = bytearray(b"\xff" * MACRO_LEN)
        head = bytearray(max_macros + 1)
        head[0] = min(len(macros), max_macros)
        body = bytearray()
        offset = 0
        for i, m in enumerate(macros[:max_macros]):
            if i < len(macros) - 1:
                offset += len(m.actions) + 1
                if i + 2 < len(head):
                    head[i + 2] = offset & 0xFF
            n = len(m.actions)
            body += bytes([m.key & 0xFF, n & 0xFF, (n >> 8) & 0xFF, m.enable & 0xFF])
            t = 0
            for a in m.actions:
                t += a.duration_ms // tick
                body += bytes([t & 0xFF, (t >> 8) & 0xFF, a.key & 0xFF, a.event & 0xFF])
        combined = bytes(head + body)[:MACRO_LEN]
        out[: len(combined)] = combined
        self.raw[MACRO_OFFSET : MACRO_OFFSET + MACRO_LEN] = out

    # -- output --------------------------------------------------------
    def to_bytes(self) -> bytes:
        return bytes(self.raw)

    def summary(self) -> str:
        lines = [
            f"proto {self.proto_version >> 8}.{self.proto_version & 0xFF}  "
            f"header-parcels {self.package_count}  blob {len(self.raw)} B  "
            f"data-version {self.data_version:#06x}  title {self.title!r}",
        ]
        remapped = self.remapped_keys()
        if not remapped:
            lines.append("keys: all identity (factory)")
        else:
            for key, (kind, target, en, freq) in remapped:
                src = K.key_name(key)
                if kind == "key":
                    lines.append(f"  {src:>5} -> {K.key_name(target)}")
                elif kind == "turbo":
                    lines.append(f"  {src:>5} -> {K.key_name(target)} (turbo {en}, freq {freq})")
                elif kind == "macro":
                    lines.append(f"  {src:>5} -> macro")
                elif kind == "keyboard":
                    lines.append(f"  {src:>5} -> keyboard/mouse (Windows driver only)")
        macros = self.macros()
        if macros:
            lines.append(f"macros: {len(macros)}")
            for m in macros:
                acts = ", ".join(f"{a.key}+{a.duration_ms}ms/{a.event_name}" for a in m.actions)
                lines.append(f"  on {K.key_name(m.key)} ({m.enable_name}): {acts}")
        return "\n".join(lines)
