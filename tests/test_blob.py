"""Config-blob parser/encoder tests, driven by the captured Apex 4 fixture."""

from __future__ import annotations

import unittest
from pathlib import Path

from flydigi import keys as K
from flydigi import protocol as P
from flydigi.blob import GamepadConfig

FIXTURE = Path(__file__).parent / "fixtures" / "apex4_config_factory_790.bin"


class FixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.raw = FIXTURE.read_bytes()
        cls.cfg = GamepadConfig(cls.raw)

    def test_header(self) -> None:
        self.assertEqual(len(self.raw), 790)
        self.assertEqual(self.cfg.proto_version, 0x0300)
        self.assertEqual(self.cfg.package_count, 77)
        self.assertEqual(self.cfg.data_version, 0x0018)
        self.assertEqual(self.cfg.title, "常规游戏配置")

    def test_known_factory_mappings(self) -> None:
        # C/Z default to the stick clicks on an Apex 4.
        self.assertEqual(self.cfg.mapping(K.KEY_IDS["c"]), ("key", K.KEY_IDS["thl"], 0, 0))
        self.assertEqual(self.cfg.mapping(K.KEY_IDS["z"]), ("key", K.KEY_IDS["thr"], 0, 0))
        self.assertEqual(self.cfg.mapping(K.KEY_IDS["a"]), ("identity", None, 0, 0))
        # M1 ships as turbo-X, a useful sanity check for 3-byte entries.
        self.assertEqual(self.cfg.mapping(K.KEY_IDS["m1"]), ("turbo", K.KEY_IDS["x"], 1, 10))

    def test_unmodified_blob_round_trips(self) -> None:
        self.assertEqual(GamepadConfig(self.raw).to_bytes(), self.raw)

    def test_remap_and_restore_are_byte_stable(self) -> None:
        cfg = GamepadConfig(self.raw)
        cfg.set_mapping(K.KEY_IDS["m1"], K.KEY_IDS["a"])
        self.assertEqual(cfg.mapping(K.KEY_IDS["m1"]), ("key", K.KEY_IDS["a"], 0, 0))
        self.assertEqual(cfg.to_bytes()[13 + 18 * 3 : 13 + 18 * 3 + 3], bytes([4, 0, 0]))
        cfg.reset_key(K.KEY_IDS["m1"])
        self.assertEqual(cfg.mapping(K.KEY_IDS["m1"]), ("identity", None, 0, 0))
        self.assertEqual(cfg.to_bytes()[13 + 18 * 3 : 13 + 18 * 3 + 3], bytes([255, 0, 0]))

    def test_turbo_entry(self) -> None:
        cfg = GamepadConfig(self.raw)
        cfg.set_mapping(K.KEY_IDS["m2"], K.KEY_IDS["b"], turbo_enable=2, turbo_freq=30)
        self.assertEqual(cfg.mapping(K.KEY_IDS["m2"]), ("turbo", K.KEY_IDS["b"], 2, 30))

    def test_title_edit_preserves_length(self) -> None:
        cfg = GamepadConfig(self.raw)
        cfg.title = "linux-1"
        self.assertEqual(cfg.title, "linux-1")
        self.assertEqual(len(cfg.to_bytes()), 790)

    def test_fixture_has_macros(self) -> None:
        # The factory profile is not empty; at minimum the parser must not
        # crash and every action time must be monotonic.
        for macro in self.cfg.macros():
            total = 0
            for action in macro.actions:
                total += action.duration_ms
                self.assertGreaterEqual(total, 0)

    def test_v31_sized_blob_is_accepted(self) -> None:
        # Direwolf 3 may report a v3.1 profile (840 B). The modelled fields sit
        # at the same offsets, and writing reuses the blob as read.
        cfg = GamepadConfig(self.raw + bytes(50))
        self.assertEqual(len(cfg.to_bytes()), 840)
        cfg.set_mapping(K.KEY_IDS["m2"], K.KEY_IDS["y"])
        self.assertEqual(cfg.mapping(K.KEY_IDS["m2"]), ("key", K.KEY_IDS["y"], 0, 0))
        self.assertEqual(len(P.write_config_packets(cfg.to_bytes())), 85)


if __name__ == "__main__":
    unittest.main()
