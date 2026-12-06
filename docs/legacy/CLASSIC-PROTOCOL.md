# Classic Flydigi HID protocol (Direwolf 3 / Apex 4 / Vader 3-4)

Sources, in order of confidence:

1. `uiltonlopes/flydigi-space-station-mac` — Apex 4, verified on hardware:
   `docs/protocol.md`, `FlydigiKit/Sources/FlydigiKit/Framing.swift`,
   `Replies.swift`, `GamepadConfig.swift`.
2. `pipe01/flydigictl` — Vader 3 Pro, working Go implementation:
   `pkg/flydigi/protocol/dinput/`.
3. `mkaliaha/openflydigi` — SDK decompile notes: `docs/findings-other-devices.md`,
   `flydigi/mapping.py`, `flydigi/identity.py`.
4. Space Station 4.2.3.1 assets — device table and capability lists
   (`resources/app.asar`, `Configs/Controller/fp3/`).

Anything marked **unverified** was not exercised on a Direwolf 3. The protocol
is shared across the classic family, but the Direwolf 3 itself has not been
tested by this project.

## 1. Transport

### Modes

| Mode | VID:PID | Endpoint / node | Notes |
|---|---|---|---|
| XInput | `045e:028e` | `xpad`, interrupt OUT 5 / IN 1 | Games work. No hidraw vendor node on Linux. |
| DInput | `04b4:2412` | HID interface 2, usage page `0xFFA0` | Configuration channel. |
| NewXInput | `37d7:*` | vendor HID | Apex 5/6, Vader 5 Pro. **Different protocol, unsupported.** |

Enter DInput with **O + A** (blue LED), XInput with **O + X** (white LED).
The pad may auto-switch or power off after ~15 minutes idle.

On Linux, `usbhid` binds the DInput interfaces. No exclusive claim is needed:
opening `/dev/hidrawN` read-write is enough and does not disturb `xpad` (there
is none in DInput).

### HID reports

The vendor interface has one output and one input report:

| Direction | Report id | Size | Format |
|---|---|---|---|
| host → pad | `5` | 12 B (commands), 14 B (parcels) | `05 <cmd> <args…> 00…` |
| pad → host | `4` | 31 B (observed Apex 4) | `04 xx xx <payload…>` |

Firmware ignores a 5-byte report on macOS; always pad commands to 12 bytes.
hidraw reads include the report-id byte as byte 0.

The descriptor declares a **63-byte output report** for id 5 on the Apex 4,
while the meaningful packet is 12 or 14 bytes. On Linux, writes are padded to
the declared report size; on macOS, IOKit accepts the short buffer and the
reference project sends 12/14. Both are the same protocol — trailing zeros are
ignored. Do not "optimise" this by truncating the padded write.

### Reply layout

For most replies:

```
r[0]  = 0x04              report id
r[3]  = parcel index / first payload byte
r[5..14] = 10 data bytes (bulk transfers)
r[15] = command id that this replies to
```

Device info is special: `r[3]` is the device id, `r[5..8]` the MAC, and the
command tag is at `r[15]` like everything else.

## 2. Commands (DInput)

| Function | Request | Reply |
|---|---|---|
| Dongle info | `05 11` | `r[0]=4, r[1]=17`; firmware bytes `r[2],r[3]`; zero = wired |
| Device info | `05 EC` (236) | `r[15]=236`, id `r[3]`, MAC `r[5..8]`, fw `r[9..10]`, battery `r[11]`, cpu `r[12]`, conn `r[13]`, motion `r[14]` |
| Read config | `05 EB <slot>` (235) | many `r[15]=235`, index `r[3]`, data `r[5..14]` |
| Write config header | `05 EA <N> A0 <slot>` (234) | ack `r[15]=234`, index `r[3]=0xFF` |
| Write config parcel | `05 22 <10 B> A0 <i>` (34) | ack `r[15]=234`, index `r[3]=i+1` |
| Read LED config | `05 E5 <slot>` (229) | `r[15]=229`; 50 parcels of 10 B |
| Write LED header | `05 E7 <slot> <N>` (231) | ack `r[15]=231` |
| Write LED parcel | `05 33 <10 B> A0 <i>` (51) | ack `r[15]=51`, index `r[3]` |
| Read random id | `05 50 02 <slot> <sum>` | `r[3]=0x50, r[4]=0x02`, id `r[5..6]` big-endian, slot `r[7]` |
| Save to flash | `05 50 03 <id+1 hi> <id+1 lo> <sum>` | `r[3]=0x50, r[4]=0x03`, `r[5]=1` on success |
| Switch active slot | `05 50 05 <slot>` | **unverified** |
| Switch to XInput | `05 ED` (237) | pad re-enumerates as `045e:028e` |
| Screen info / sleep | `05 F2 03` / `05 F2 02 <min>` | `r[3]=242, r[4]=3/4` |
| Module versions | `05 F5 01` | versions at `r[4..13]`; **unverified for fp3** |
| Mapping enable | `05 EE <0|1>` | **unverified** |

`N` is the number of 10-byte parcels: 79 for 790 B, 84 for 840 B.

### Checksums for `05 50`

Only the `05 50 xx` sub-commands carry a checksum, and it is **in place**:

```
05 50 02 <slot> <0>   →   05 50 02 <slot> <sum(first 4)>
05 50 03 <hi> <lo> <0> →  05 50 03 <hi> <lo> <sum(first 5)>
```

Then zero-pad to 12 bytes. This is Space Station's `Checksum.apply` (sum of all
bytes before the last, written into the last). Our first implementation appended
an extra checksum byte; that is wrong and was fixed. Firmware may tolerate it,
but do not reintroduce it.

An example: slot 0 read id is

```
05 50 02 00 57 00 00 00 00 00 00 00
```

`0x05 + 0x50 + 0x02 + 0x00 = 0x57`.

### Ack semantics (important)

- Acks for config/LED writes are reports with `r[15] ∈ {234, 231, 51}`.
- The header (`EA`/`E7`) is acked with **`r[3] = 0xFF`**.
- Data parcels are acked with a **1-based** index in `r[3]`: first parcel after
  the header is `1`, not `0`. Some references describe this loosely as "the
  parcel index"; compare against the packet's position in the full list, where
  the header is 0.
- Wait for an ack after each packet. The reference writer allows 3 retries and
  ~3 s per packet. This project uses 1 s and 3 retries.

### Reading a config

1. Drain stale input.
2. Send `05 EB <slot>` (12 bytes).
3. Read until the burst stops. Each valid report has `r[0]=4`, `r[15]=235`,
   index `r[3]`, and 10 bytes at `r[5..15)`.
4. Reassemble in index order; reject gaps.

Do not assume a fixed parcel count. Apex 4 v3.0 sends 79 (790 B); newer
profiles send 84 (840 B). The burst ends when no report arrives for ~300 ms.

**Caution:** reading a slot is believed to move the pad's "current config"
cursor (measured for the XInput read command). Re-select the user's profile
after enumerating slots.

### Writing a config

1. Read the blob first (never construct a blob from scratch).
2. Patch what you need.
3. Send header `05 EA <N> A0 <slot>`.
4. For each 10-byte chunk `i`: `05 22 <chunk> A0 <i>`, wait for its ack.
5. Read the random id: `05 50 02 <slot> <sum>`.
6. Send save: `05 50 03 <(id+1)>>8> <(id+1)&0xFF> <sum>`.
7. Optionally read back and verify.
8. Optionally activate the slot with `05 50 05 <slot>` (unverified).

Without step 5–6 the change lives in RAM only and is lost on power-off.
Saving rewrites the blob's `dataVersion` (offset 225) to the new id.

### Reading random id

The reply payload starts at `r[3]`, not `r[15]`:

```
r[3] = 0x50
r[4] = 0x02
r[5] = id high
r[6] = id low
r[7] = slot
```

`save` must send **id + 1**. This is Space Station's convention; the firmware
echoes the value back and stores it.

## 3. Config blob

### Sizes and versions

| Protocol | Blob | Parcels | Notes |
|---|---|---|---|
| 3.0 | 790 B | 79 | Apex 4 factory; macros inline at 230 |
| 3.1 | 840 B | 84 | likely Direwolf 3/4; extra fields after 790 |
| 3.2 | 840 B? | 84 | macros move to a second config (NewXInput path) |

The Direwolf 3's actual version is **not measured**, but its Space Station
default-mapping protobuf declares version `769 (0x0301)` and 84 packages, which
points at the 840-byte v3.1 layout. `flyctl dump` prints the version and blob
length; do not hardcode either. The Apex 4's header byte 2 is 77 even though the
transfer is 79 parcels, so treat byte 2 as a firmware bookkeeping field, not as
the parcel count for the write header (compute that from the blob length).

### Layout (v3.0, offsets in the assembled blob)

```
0..1     2    protocol version, LE (0x0300 = 3.0)
2        1    package count stored in header (77 on a 79-parcel Apex 4 profile)
3..12    10   legacy LED config
13..108  96   32 key entries × 3 bytes
109..122 14   2 stick curves (7 each)
123..136 14   2 trigger travel curves (7 each)
137..144 8    motion / gyro-to-stick
145..153 9    grip vibration
154..183 30   trigger motors
183..184 2    wheel
185..224 40   2 × 20 force-trigger (adaptive trigger) blocks
225..226 2    data version / "random id" (big-endian)
227..229 3    padding
230..767 538  macro store
768..769 2    padding
770..789 20   profile title, UTF-16LE (≤10 chars)
790..839 50   v3.1 extra fields (joystick extra, macro cycle, motion curve)
```

Validated against the captured Apex 4 factory profile in
`tests/fixtures/apex4_config_factory_790.bin`:

- protocol 3.0, header parcels 77, dataVersion `0x0018`
- title `常规游戏配置` (general gaming)
- C → left stick click, Z → right stick click
- M1 → X with turbo (enable 1, frequency 10)

### Key table

Indexed by `ControllerKey` id; each entry is `[target, turbo_enable, turbo_freq]`.

| id | key | id | key | id | key |
|---|---|---|---|---|---|
| 0 | up | 11 | rb | 22 | m5 |
| 1 | right | 12 | lt | 23 | m6 |
| 2 | down | 13 | rt | 24 | menu / Fn |
| 3 | left | 14 | thl (L3) | 25 | turbo |
| 4 | a | 15 | thr (R3) | 27 | home |
| 5 | b | 16 | c | 28 | back |
| 6 | select | 17 | z | 32 | macro |
| 7 | x | 18 | m1 | 160–168 | stick directions |
| 8 | y | 19 | m2 | 240–242 | js left/right/wheel |
| 9 | start | 20 | m3 | 254 | keyboard/mouse |
| 10 | lb | 21 | m4 | 255 | identity / none |

Encoding rules (verified in `GamepadConfig.swift`):

- `target=0xFF, turbo=0, freq=0` means identity ("do what the label says").
- A target equal to the key's own id is also treated as identity on read.
- `target=0x20` = run the macro bound to this key.
- `target=0xFE` = keyboard/mouse. **The pad only marks it; the Windows kernel
  driver does the injection.** Useful target list on Linux is controller keys.
- `freq > 0` makes the entry a turbo mapping; `turbo` is 0/1/2 and `target` is
  the button being repeated.
- Unmodelled bytes must be preserved. Patch the read buffer; never zero it.

### Macros (v3.0)

At 230, 538 bytes:

```
[0]        macro count n (max 5 for <3.2, 10 for ≥3.2)
[1..n]     start offsets in 4-byte units
[base…]    per macro: key, actionCount LE16, enable (0 none, 1 once,
           2 press, 3 click), then actionCount × (t LE16 cumulative ×10 ms,
           key, event)
```

Event: 0 release, 1 press, 2 left stick, 3 right stick, 5 hold. The encoding
in `blob.encode_macros` is a best-effort port and is not wired to the CLI; test
it against real hardware before using it.

## 4. Direwolf 3 specifics

From Space Station 4.2.3.1's own assets:

- `device_config_fp3-*.js` lists the physical controls the UI can map:
  sticks (240/241), `Thl`/`Thr`, A/B/X/Y, D-pad, LT/LB/RT/RB, Start/Select,
  Home, Fn, **M1 (18)** and **M2 (19)**. It does **not** list M3–M6, C or Z.
- Product image directories: `Controller/fp3/{95,97}`; `fp3` = Direwolf 3,
  97 = Naruto edition.
- `Configs/Controller/fp3/default/default_mapping_95.dat` is a protobuf used by
  the desktop app for its default mapping view, not the on-device blob. It may
  be useful later as a cross-check for default targets, but it is not needed to
  read/write the pad.
- The service binary contains `MappingConfigParserV30/V31/V32`, so version
  detection is server-side; our parser keys off the blob length and version
  field.
- Space Station reaches this model by **product string** (`"Direwolf 3"`)
  because it does not carry Flydigi's vendor id. Its protocol class is the
  classic DInput/XInput one, not `NewXInput`.

**M1/M2 are not separate Linux input events in XInput mode.** They are entries
in the pad's mapping table. To make them useful in games, map them to standard
buttons in the pad's flash; do not expect `event22` to show them.

## 5. XInput envelope (for completeness)

When the pad is in XInput mode, configuration still works over the
Microsoft-identified interface 0 using interrupt endpoints (needs root/libusb
and fighting `xpad` on Linux). Frames are 15 or 32 bytes:

```
A5 <cmd> <args…> 00 …        (no checksum for most commands)
```

Replies carry `A5` (or `5A A5` for newer devices) and the command id at
`r[15]`. Known equivalents:

| Function | XInput |
|---|---|
| Device info | `A5 10` |
| Read config | `A5 21 <slot>` → cmd 34, idx `r[16]`, data `r[17..26]` |
| Write config header | `A5 25 <N> A0 <slot>` |
| Write config parcel | `A5 24 <10 B> A0 <i> 00 <sum>` |
| Save to flash | `A5 50 03 <hi> <lo>` (id+1) |
| Read random id | `A5 50 02 <slot>` |
| Switch slot | `A5 50 05 <slot>` |
| Xbox Home on/off | `A5 30 0A` / `A5 30 09` |
| Force trigger | `A5 30 06 …` |

This project uses DInput only. The XInput path is documented so a future agent
does not confuse the two dialects.

## 6. Version / mode switching

`05 ED` (237) tells a DInput pad to become XInput; it re-enumerates as
`045e:028e` within a few seconds. There is no verified Linux command to go the
other way except the physical **O + A** chord. The macOS project's
`switchToXInput` uses the same command.

Do not send mode-switch commands while a config transfer is in flight.

## 7. Open questions

Record answers here when hardware is available:

1. Does a Direwolf 3 dump 790 B (v3.0) or 840 B (v3.1)? What is the version
   field and header parcel count?
2. Which profile slot is active by default, and does `05 EB <slot>` change it?
3. Are M1/M2 factory entries identity or something else?
4. Does `05 50 05 <slot>` work on DInput?
5. Does a remap survive: power-cycle, XInput switch, Windows app read?
6. Are the Apex 4 ack indices and save semantics identical on fp3?
7. Is the macro section at 230 used, or does fp3 use the v3.2 separate store?
8. Does the pad expose the vendor interface over the 2.4 GHz dongle, or only
   wired? (Space Station supports both for some models.)
