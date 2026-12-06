"""Unit tests that need no controller attached."""

from __future__ import annotations

import unittest

from flydigi import keys as K


class KeyTableTests(unittest.TestCase):
    def test_canonical_ids_match_flydigi_sdk(self) -> None:
        self.assertEqual(K.KEY_IDS["m1"], 18)
        self.assertEqual(K.KEY_IDS["m2"], 19)
        self.assertEqual(K.KEY_IDS["m6"], 23)
        self.assertEqual(K.KEY_IDS["thl"], 14)
        self.assertEqual(K.KEY_IDS["home"], 27)

    def test_aliases(self) -> None:
        self.assertEqual(K.resolve_key("L3"), 14)
        self.assertEqual(K.resolve_key("rstick"), 15)
        self.assertEqual(K.resolve_key("FN"), 24)
        self.assertEqual(K.resolve_key(" Guide "), 27)

    def test_target_markers(self) -> None:
        self.assertEqual(K.resolve_target("identity"), K.TARGET_IDENTITY)
        self.assertEqual(K.resolve_target("macro"), K.TARGET_MACRO)
        self.assertEqual(K.resolve_target("keyboard"), K.TARGET_KEYBOARD)

    def test_unknown_button_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            K.resolve_key("m7")


if __name__ == "__main__":
    unittest.main()
