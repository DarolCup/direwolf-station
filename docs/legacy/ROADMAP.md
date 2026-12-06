# Roadmap

The project is at **phase 1: offline implementation**. Nothing has touched a
Direwolf 3 yet. Phases are ordered by what unblocks the user's actual goal:
making M1/M2 useful in games without Windows.

## Phase 0 — foundations (done)

- [x] Verify the pad appears in XInput (`045e:028e`, `xpad`, `/dev/input/js0`).
- [x] Establish that M1/M2 are not separate Linux events in XInput.
- [x] Identify the DInput vendor interface: `04b4:2412`, interface 2,
      usage page `0xFFA0`, report id 5 out / 4 in.
- [x] Confirm Wine Space Station can act as an interim configurator.
- [x] Collect protocol and blob-layout knowledge from three reference projects.
- [x] Implement dependency-free hidraw enumeration and ioctls.
- [x] Implement DInput framing, bulk config read/write, save-to-flash.
- [x] Implement the 790/840-byte blob parser and in-place encoder.
- [x] Implement `scan`, `doctor`, `info`, `dump`, `keys`, `macros`, `set-key`,
      `mode`, `raw`, `models`.
- [x] Add hardware-free tests and an Apex 4 factory blob fixture.
- [x] Add udev rule, packaging and handoff docs.

## Phase 1 — first hardware contact (next)

**Prerequisites:** controller connected over USB, DInput mode (O + A, blue LED),
udev rule installed. If `sudo` is unavailable, ask the user to install the rule
or run the commands; do not try to escalate silently.

1. [ ] `flyctl scan` shows `04b4:2412` and usage page `0xFFA0`.
2. [ ] `flyctl info` returns a sane device id (expect **95** or **97**), a MAC,
       firmware, battery and `wired`.
3. [ ] `flyctl dump --out tests/fixtures/fp3_factory_slot0.bin` succeeds.
       Record the blob length, version, parcel count and title.
4. [ ] `flyctl keys` shows the 32 entries. Record what M1/M2 (18/19) contain.
5. [ ] Compare against the Apex 4 assumptions in `docs/PROTOCOL.md §3`.
       If fp3 is 840 B / v3.1, confirm offsets still line up.
6. [ ] Send one harmless command twice and compare replies (`info`) to check
       stability and timeouts.
7. [ ] Write findings to `docs/FINDINGS.md` and update the open questions.

**Acceptance:** a complete, reproducible `info` + `dump` transcript exists in
the repo, and no write has been attempted yet.

## Phase 2 — M1/M2 remap (the user's goal)

1. [ ] Back up the active profile (`dump --out`).
2. [ ] `set-key m1 a --dry-run` shows the expected byte change.
3. [ ] `set-key m1 a` writes, saves and verifies.
4. [ ] Power-cycle the pad. Read `keys` again: mapping must still be A.
5. [ ] Switch to XInput (`mode xinput` or O + X) and confirm in a game or
       `padmon` that M1 produces A.
6. [ ] Repeat for M2 → B.
7. [ ] Restore or leave as desired; verify restore works.
8. [ ] Document the exact sequence and observed ack counts in
       `docs/FINDINGS.md`.

**Acceptance:** M1/M2 can be remapped to any controller button and survive
power-cycle and mode switch, with a tested recovery path.

## Phase 3 — make the tool pleasant and safe

- [ ] `flyctl restore FILE --slot N` (write a saved blob, save, verify).
- [ ] `flyctl list-profiles` that enumerates slots **without** leaving the
      active slot changed (save/restore current slot).
- [ ] `flyctl set-title TEXT`.
- [ ] Interactive `flyctl tui` or a tiny GTK/Qt GUI if desired. Keep the CLI
      authoritative; no Electron.
- [ ] Better `doctor`: detect XInput mode and tell the user to switch, detect
      Wine Space Station holding the pipe, detect duplicate hidraw nodes.
- [ ] Structured `--json` output for every read command.
- [ ] Shell completions (bash/zsh/fish).

## Phase 4 — more of Space Station

Only after phases 1–2 are solid. Each item needs a read/edit/write cycle and a
byte-stability test.

- [ ] LED editor (500-byte blob, report ids `E5`/`E7`/`33`; 16 groups × 10
      RGB units, channels 0–100 %). Per-profile slot.
- [ ] Stick curves and dead zones (offsets 109–122).
- [ ] Trigger travel curves (123–136) and simple trigger settings.
- [ ] Vibration / grip strength (145–153).
- [ ] Gyro-to-stick mapping (137–144).
- [ ] Adaptive-trigger effect blocks (185–224) and the live `A5`/`05 A0`
      commands. **Hardware risk:** trigger resistance can behave unexpectedly;
      always keep the original block and a restore path.
- [ ] Macro editor: bind sequences to M1/M2, encode/decode, test on hardware.
      Requires determining whether fp3 uses inline macros (v3.0/3.1) or the
      separate v3.2 store.
- [ ] Profile copy / factory reset.
- [ ] Xbox Home enable/disable (`A5 30 0A` / `09` in XInput; DInput equivalent
      unverified). The Direwolf 3 shares Home with power, so be careful.

## Phase 5 — optional host-side features

- [ ] `uinput` relay for keys the firmware cannot express (keyboard/mouse
      mappings). Reads DInput reports and emits a virtual gamepad/keyboard.
      This conflicts with using XInput at the same time and needs a daemon;
      only build it if the flash-only approach is insufficient.
- [ ] Device hotplug monitor and desktop notifications ("pad connected in
      XInput; switch to DInput to configure").
- [ ] AUR package / `pipx` instructions.

## Explicitly out of scope

- Firmware updates (Telink/CH372 OTA on usage page `0xFFEF`, vendor
  `CH375DLL`/`WCH55xISP` paths). Bricking risk is not worth it.
- Apex 5/6 and Vader 5 Pro (`5A A5` NewXInput, vendor `37D7`), unless someone
  donates hardware and a separate transport is written.
- Reimplementing Flydigi's kernel drivers (`flydigimapclient.sys`,
  `hidvirtualdriver.sys`, `PawnIO.sys`) for anti-cheat-safe virtual devices.
  Not needed for onboard remapping.
- Emulating the full Space Station UI or its cloud/account features.

## Known risks

| Risk | Mitigation |
|---|---|
| Wrong ack handling → silent failed writes | Read back and compare; exit non-zero on mismatch. |
| Bad blob write → profile unusable | Automatic full backup before every write; restore path; keep `--dry-run`. |
| Reading slot changes active profile | Re-select the user's slot; add `list-profiles` that restores it. |
| fp3 uses a different blob version | Parser is length/version tolerant; write reuses the read buffer. |
| Interrupted save loses persistence | Re-run save; settings in RAM remain readable. |
| Device disconnects mid-transfer | Error out without saving; re-run from backup. |
| udev rule too broad | Matches only `04b4:2412`; `uaccess` limits to the logged-in user. |

## Definition of done for v1

- A Direwolf 3 user can install one udev rule, run two commands, and remap
  M1/M2 to any controller button.
- The change survives unplug/replug, power-cycle, and switching to XInput.
- Every write is backed up and verified, and can be reverted.
- `docs/PROTOCOL.md` and `docs/FINDINGS.md` describe what was actually measured,
  not what was assumed.
