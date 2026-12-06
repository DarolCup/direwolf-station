# Architecture

## Scope

A native Linux replacement for the *configuration* half of Flydigi Space
Station, focused on the Direwolf 3 (`fp3`). It changes settings stored in the
controller's own flash. It is not a gamepad driver, does not relay input, and
does not replace `xpad`.

The controller has two USB personalities:

- **XInput** `045e:028e`: a standard Xbox 360 pad, driven by `xpad`. Good for
  games, useless for configuration on Linux because the vendor channel is not
  exposed as hidraw.
- **DInput** `04b4:2412`: composite HID. Interface 2 (usage page `0xFFA0`) is
  the configuration channel. This is what the project uses.

Mappings live in the pad. Once written, they survive unplugging, mode changes
and reboots, and apply in XInput mode where games see them as normal button
presses. This is why the project can be small: no kernel module, no uinput, no
background daemon for the core use case.

## Layers

```
┌──────────────────────────────────────────────────────────────┐
│ cli.py          argparse commands, backups, verification     │
├──────────────────────────────────────────────────────────────┤
│ blob.py         GamepadConfig: parse/edit/serialise profile  │
│ keys.py         ControllerKey ids, names, aliases            │
│ device_catalog  DeviceType id → codename/product             │
├──────────────────────────────────────────────────────────────┤
│ protocol.py     DInput reports, request/reply, bulk transfer │
├──────────────────────────────────────────────────────────────┤
│ hidraw.py       sysfs enumeration, ioctls, non-blocking I/O  │
├──────────────────────────────────────────────────────────────┤
│ Linux: usbhid → /dev/hidrawN                                  │
└──────────────────────────────────────────────────────────────┘
```

### `hidraw.py`

Enumerates `/sys/class/hidraw/hidraw*` without opening the nodes. It reads
`uevent` for `HID_ID`, parses the report descriptor to recover application
usage pages, and walks sysfs to the USB interface number. This means `scan` and
`doctor` work for unprivileged users even when the node is `0600`.

Only three ioctls/operations are needed: `HIDIOCGRAWINFO` for identity, `read`,
and `write`. Reports are non-blocking with `select()` for timeouts. No hidapi
binding, no libusb, no udev library.

The report descriptor is also parsed for sizes. The vendor interface declares a
63-byte output report for id 5 while protocol commands are only 12 or 14
meaningful bytes. `Hidraw.write_report()` pads to the declared length, because
a short output-report write is rejected by some kernel/host combinations; the
firmware ignores the trailing zeros. If the descriptor cannot be read, the
packet is written as-is.

Finding the right node is deliberately strict: vendor `04b4`, product `2412`,
usage page `0xFFA0`. If descriptor parsing fails it falls back to interface 2.
The error message tells the user to switch to DInput, because that is by far
the most common cause.

### `protocol.py`

One `Session` wraps an open node. Commands are 12-byte reports beginning with
report id 5. Config writes are 14-byte header + parcel reports. Replies begin
with report id 4; the parcel index is at byte 3 and the command tag at byte 15.

`read_config_blob()` is deliberately adaptive: it does not assume 79 parcels
(790 B) or 84 (840 B). It collects parcels keyed by index until the burst goes
idle, then rejects gaps. This handles Apex 4 v3.0 profiles and the larger v3.1
layout likely used by newer pads.

`write_config_blob()` waits for an ack per packet with retries. Acks are
1-based in byte 3, and the header is acked with `0xFF`; the reader accepts an
ack for the current or a later packet, matching the reference implementation.

`Session.save()` implements the two-step commit: read a random id with
`05 50 02`, then send `05 50 03 <id+1>`. Without this step a write survives
only until power-off.

### `blob.py`

`GamepadConfig` is a bytearray with typed views. It never rebuilds the blob from
scratch: every setter patches the original bytes. Unknown fields therefore
survive, which is essential because the blob contains trigger, gyro, vibration
and LED-adjacent data this project does not model. `to_bytes()` is safe to send
back even if only one key changed.

The key table is 32 entries × 3 bytes at offset 13:

| byte | meaning |
|---|---|
| 0 | target key id, `0x20` macro, `0xFE` keyboard/mouse, `0xFF` identity |
| 1 | turbo enable: 0 off, 1 while held, 2 toggle |
| 2 | turbo frequency; non-zero means the entry is a turbo mapping |

`set_mapping()` follows Space Station's encoding: identity is always `FF 00 00`
(even if the firmware sometimes uses the key's own id instead), a target equal
to the physical key is identity, and a normal remap clears turbo.

Macros at offset 230 are decoded and can be re-encoded, but no CLI edit command
exists yet. Protocol ≥3.2 moves macros to a separate config; the Direwolf 3's
version must be checked on hardware before that path is enabled.

### `cli.py`

Commands open the device, do one thing, and close it. Mutating commands:

1. read device info (for the model name in the backup filename),
2. read the full blob,
3. show before/after,
4. write a timestamped backup,
5. optionally stop (`--dry-run`),
6. write the blob,
7. save to flash unless `--no-save`,
8. read back and compare.

The read-back is the actual test: the exit status is non-zero if the pad did not
return the expected entry.

## Data flow for a remap

```
set-key m1 a
  ├─ find_dinput() ── /dev/hidrawN (04b4:2412, 0xFFA0)
  ├─ 05 EC …            → device id / firmware / battery
  ├─ 05 EB 00 …         → 79 reply reports (10 B each) → 790 B blob
  ├─ blob[13 + 18*3] = 4
  ├─ backup ~/.local/share/flydigi/backups/...bin
  ├─ 05 EA 4F A0 00     → header ack
  ├─ 05 22 <10 B> A0 i  → per-parcel ack, ×79
  ├─ 05 50 02 00 <crc>  → random id
  ├─ 05 50 03 <hi> <lo> <crc> → save ack
  └─ 05 EB 00 …         → verify blob[13 + 18*3] == 4
```

## Error handling

- `DeviceNotFound` (exit 2): wrong mode / unplugged / no vendor page.
- `PermissionError` (exit 3): udev rule missing; message includes the command.
- `ProtocolError` (exit 4): no reply, missing parcels, or missing ack.
- Verification mismatch returns 1.

No command writes unless it first read a complete blob and produced a backup.
`--dry-run` exercises everything except the write.

## Testing strategy

Hardware-free tests cover:

- exact command/parcel bytes (including the checksum-in-place quirk for `05 50`),
- the 32-entry table offsets and identity/turbo encoding,
- parsing and byte-stable round-trip of a captured Apex 4 factory blob,
- 840-byte (v3.1) resilience,
- the HID report-descriptor parser.

Hardware validation cannot be faked. The first session with a Direwolf 3 should
record `info`, `dump`, the raw hex of every reply, and the before/after of a
single M1 remap. Put captures in `tests/fixtures/` and findings in
`docs/FINDINGS.md`.

## Why not libusb / hidapi?

- The vendor interface is a normal HID node; hidraw is sufficient and needs no
  root once a udev rule exists.
- Python has no stdlib hidapi; requiring a compiled binding would make the tool
  harder to run on a fresh CachyOS install.
- In XInput mode there is no hidraw node, and libusb would have to fight `xpad`
  for the interface. Not worth it: DInput mode is user-selectable and is what
  Space Station itself uses for configuration.

## Future: host-side input features

If M1/M2 need to send *keyboard* input while in XInput, one possible route is
to read the vendor interface in DInput mode (if it reports M1/M2 as separate
bits, which is **unverified**) and emit `uinput` events. That turns the tool
into a relay and conflicts with using the pad in XInput simultaneously, so it
is out of scope for the first version. See `docs/ROADMAP.md`.
