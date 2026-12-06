# Findings log

Facts measured or extracted on this machine. Newest first. Keep speculative
claims out; mark them **assumed** and move them to the open questions in
`PROTOCOL.md`.

## 2026-12-06 — host and reference app

### Host

- CachyOS, Linux 6.x, niri (Wayland), systemd-logind seat present.
- Python **3.14.10**. No Rust, Go, Node, .NET SDK, or compiler toolchain
  assumed; the project is dependency-free Python.
- User is in `wheel`, `video`, `audio`, `lp`, `storage`; **not** in `input`.
- `sudo` requires a password and must not be scripted. The udev rule has to be
  installed by the user (or with their explicit password entry).
- `/dev/hidraw*` are `root:root 0600`. Other devices present: `1d57:fa60`
  (2.4 GHz receiver, 4 hidraw nodes) and `1a2c:9605` (SEMICO keyboard). All are
  `no-access` to the user, but `flyctl scan` reads them from sysfs.

### Controller (last seen earlier; disconnected during development)

- XInput: `045e:028e`, bound to `xpad`, `/dev/input/js0`, `event22`. Standard
  11 Xbox 360 buttons; **M1/M2 do not appear as separate events**.
- DInput: `04b4:2412`, composite HID, 4 interfaces. Interface 2 has usage page
  `0xFFA0`; output report id 5, input report id 4.
- Observed transition `04b4:2412` → `045e:028e` about 12 s after connecting
  (14:27:44 → 14:27:56), i.e. the pad may default to XInput or switch modes on
  its own. Do not assume it stays in DInput.
- Modes: **O + X** = XInput (white LED), **O + A** = DInput (blue LED).
  Auto power-off after ~15 min idle.
- A 70 s capture of `event22` recorded no M1/M2 presses. Inconclusive because
  the user likely did not press them; the protocol evidence says they are not
  emitted in XInput anyway.

### Wine Space Station 4.2.3.1

- Installed under Wine 11.23 in `~/.local/share/flydigi-ss/prefix`; launcher
  and desktop entry exist (see `docs/WINE-FALLBACK.md`).
- `SpaceStationService.exe` runs and creates `\\.\pipe\fcs.sock`; the Electron
  renderer connects and its WebHID `DeviceManager` polls every 2 s.
- `hidvirtualdriver.sys` / `PawnIO.sys` fail to load (expected without a
  Windows kernel). Core communication is unaffected.
- EULA/agreement had **not** been accepted, and the controller was absent, so
  Direwolf 3 detection under Wine is **unconfirmed**.

### Reference app assets (4.2.3.1)

`resources/app.asar` was extracted to `/tmp/opencode/ss_asar` for inspection;
`Configs/Controller/fp3/` and the `device_config_fp3-*.js` chunk were read.

- `device_config_fp3` lists physical controls and ids:
  sticks 240/241, `Thl` 14 / `Thr` 15, A/B/X/Y, D-pad, LT/LB/RT/RB,
  Start 9 / Select 6, Home 27, Fn 24, **M1 18, M2 19**.
  There are **no M3–M6, C or Z** entries. Home and Fn are marked
  `clickable: false` (display only in the mapping UI).
- Product images: `Controller/fp3/95/main.png` and `.../97/main.png`
  (retail and Naruto).
- `Configs/Controller/fp3/default/default_mapping_95.dat` is 6857 bytes of
  protobuf (starts `0a ad 0d 10 81 06 18 54 20 ca 4c 2a 12 …`, containing the
  UTF-8 title `常规游戏配置`). It is the app's default-mapping model, not the
  on-device blob; no parser has been written.
- `SpaceStationService.exe` strings include `MappingConfigParserV30`,
  `MappingConfigParserV31`, `MappingConfigParserV32`, `GenerateControllerDirewolf`,
  `ApplyMappingConfigByCfgIdCommandDInput`, and `Fp3PNaruto`. This confirms the
  service, not the renderer, owns blob parsing.

### Cross-reference conclusions

- Direwolf 3 is `fp3`, ids 95/97. Space Station finds it by product string
  `"Direwolf 3"` because it has no Flydigi vendor id; it uses the classic
  DInput/XInput classes (`openflydigi` device table and dispatch).
- The classic blob layout is shared with Apex 4/Vader 3, but **the Direwolf 3's
  blob version and size are unmeasured**.
- The app's default-mapping protobuf for `fp3` (`default_mapping_95.dat`) has
  profile fields `version = 769 (0x0301)` and `package count = 84`; the same
  pair appears for the Vader 4 (`fp4`/`f4` defaults). The Apex 4 (`k2`) default
  has `version = 768 (0x0300)`, `package count = 77`, and its captured blob is
  790 B with 79 parcels. This strongly suggests the Direwolf 3 uses the
  **840-byte / 84-parcel v3.1 profile**, not the 790-byte one. The parser and
  tests already accept 840 B; verify against hardware before assuming offsets
  beyond 790.
- A captured Apex 4 factory blob (790 B, v3.0) is in
  `tests/fixtures/apex4_config_factory_790.bin`. It parses as:
  protocol 3.0, 77 header parcels, dataVersion `0x0018`, title
  `常规游戏配置`, C→L3, Z→R3, M1→X turbo (1, 10). This is the offline reference
  for the encoder.

## 2026-12-06 — implementation checks

- First run of `flyctl scan` on this machine: no Flydigi device; it enumerated
  six unrelated hidraw nodes from sysfs without permissions errors and exited
  with the "connect in DInput" message. `doctor` prints node modes.
- Unit tests: 24 passing (`python3 -m unittest discover -s tests`).
- A checksum bug was found and fixed while cross-checking the macOS reference:
  `05 50 xx` commands put the checksum in the last meaningful byte, not after
  an extra zero byte. See `PROTOCOL.md §2`.
- Save-to-flash was corrected to send **random id + 1**.
- The HID report descriptor is parsed for report sizes: the vendor interface
  declares a 63-byte output report for id 5, while protocol packets are 12/14
  meaningful bytes. Writes are padded to the declared size to avoid short-write
  rejection; this is unverified on the Flydigi node but tested on synthetic
  descriptors.

## Hardware results template

Copy this when the pad is connected. Include raw hex where possible.

```
Date:
Mode:                     DInput (04b4:2412) / XInput
hidraw node:
flyctl info:
  device id:
  model:
  firmware:
  battery:
  connection:
Blob:
  length:                 ___ B
  protocol version:       ___
  header parcel count:    ___
  parcels received:       ___
  title:
  M1 (18) entry:
  M2 (19) entry:
Write test:
  action:                 set-key m1 a
  header ack:
  parcel acks:            ___ / ___
  random id:              ___
  save ack:               ___
  read-back:              ___
  power-cycle result:
  XInput result:
Backup file:
Notes:
```
