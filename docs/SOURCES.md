# Sources and attribution

- Existing local `flydigi-linux` project, MIT, copyright 2026 flydigi-linux
  contributors. HID enumeration, framing, base blob parser and original 24
  tests were carried forward. License retained in the repository root.
- [uiltonlopes/flydigi-space-station-mac](https://github.com/uiltonlopes/flydigi-space-station-mac):
  classic DInput, ack/save handshake, profile field offsets and macro encoding.
  MIT; see LICENSE-mac-reference. Source inspected locally and GitHub consulted
  on 2026-12-06. Particularly `GamepadConfig.swift`, `Framing.swift`,
  `Replies.swift` and `docs/protocol.md`.
- [pipe01/flydigictl](https://github.com/pipe01/flydigictl): comparison of classic
  DInput framing for other models. No additional code copied in this work.
- [mkaliaha/openflydigi](https://github.com/mkaliaha/openflydigi): device-family
  research and newer/classic protocol distinction. No additional code copied.
- [xkeyC/FlydigiLinux](https://github.com/xkeyC/FlydigiLinux): investigated as
  another Linux approach; its force-feedback/game-mod focus does not establish
  Direwolf 3 configuration compatibility. Not bundled.
- Locally installed Space Station 4.2.3.1 fp3 asset and profile defaults were
  inspected for interoperability; no proprietary app/assets are distributed.
  The shared fp3 key list includes C/Z entries despite the physical Direwolf 3
  layout; these phantom controls are not exposed by this app.

UI controller drawing is original QPainter code. Screenshots are from this app.
The 840-byte fixture is a configuration captured from the attached Direwolf 3,
not firmware. It contains no MAC address. The 790-byte Apex fixture is inherited
from the MIT predecessor/reference tests.

Flydigi and model names belong to their respective owners; no affiliation.
PySide6 is installed separately from PyPI, not vendored; see its Qt/PySide
license terms. The installer does not redistribute the Windows program.

## XInput transport (0.2.0)

[paulmiro/flugdiggi](https://github.com/paulmiro/flugdiggi), inspected
`core/src/usb.rs`, `protocol.rs`, `transfer.rs`, `config.rs`: per-interface
libusb auto-detach, xpad restoration, active-slot restriction, post-save settle,
and motion settings. This project targets Vader 4 Pro; its save byte order and
partial-write logic were not copied blindly. Direwolf 3 uses the already measured
big-endian random-id/save handshake. Transport code here was independently
written with Python ctypes/libusb; reference source license is Unlicense.
Also cross-checked classic XInput framing and replies against the MIT macOS
reference and flydigictl. libusb API: https://libusb.sourceforge.io/api-1.0/group__libusb__dev.html
