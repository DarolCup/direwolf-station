# Direwolf Station

Native Linux/Qt configurator focused on model 95 (97 is untested). Read README,
docs/ARCHITECTURE.md and docs/REPORT-RU.md first. docs/legacy is historical,
not current guidance. Never enable firmware/DFU or arbitrary HID commands.
Do not change drivers, game settings, Wine prefixes or other projects.

All writes through controller.apply: preserve unknown bytes, exact fp3 blob
validation, fresh snapshot check, durable backup, exact ACKs, full RAM read-back
before save and final read-back. Do not remove any safety gate to make a test pass.

Use settings.patch for field edits. Tests must cover protocol changes and
failure paths. Run QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover
-s tests -v. Unit/GUI tests must never touch a real device. Explicitly document
whether a claim is offline-tested, device read-back, or physically verified.
Physical input, power-cycle persistence and other slots remain unverified.

The original profile was restored after hardware tests. Do not change the user's
mappings permanently during development; back up, test narrowly, and restore.
