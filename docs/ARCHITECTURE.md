# Architecture

`gui.py` and `cli.py` call `controller.py` for all device transactions.
`settings.py` validates structured edits and patches a copy of the exact profile.
`protocol.py` frames classic DInput packets; `hidraw.py` handles Linux I/O and
blocks commands outside the configuration allowlist.

Qt USB work runs in a QThread. Editing, slot selection and Apply are disabled
while work runs, and window closure is deferred during transactions. Processes
cooperate through a flock in the application's private data directory. This
lock cannot stop Wine or unrelated programs: close other configurators first.

For writing: validate exact size/version → reject protected-byte changes →
lock → identify model → reread current profile → reject stale baseline → durable
backup → query save version (persistent only) → header and 84 acknowledged
parcels → full RAM read-back → save ACK → full final read-back.
Only dataVersion (225/226) is excluded from read-back equality.

The transport allows only EC/EB/EA/22/50(02,03)/ED. No firmware, DFU, LEDs,
arbitrary command interface or driver replacement is exposed. ED is inherited
library support; the user-facing application uses physical mode switching.

Firmware 5.3.1.4 answered every write with the exact expected index (header FF,
data 1..84). Unlike the predecessor, unrelated LED ACKs and later indexes are
not accepted. The initial dataVersion was FFFF; save wraps to 0000 correctly.

UI supports numeric ranges from the captured fp3 profile: sticks 0..127,
triggers 0..255, vibration thresholds 0..255 with scale 0..100. Preset curves
are editable; fp3's captured default points are 63/63 and 127/127, unlike
Apex 4's default. No unknown v3.1 extension fields are exposed.

The `docs/legacy` folder is archived research from the earlier project,
not current product documentation. In particular its claims about Wine support,
battery percentages, physical C/Z controls, and hardware verification are not
current assurances. See REPORT-RU.md for measured facts.

## XInput (0.2.0)

`xinput.py` uses ctypes with system libusb; no Python USB dependency. Sysfs
selects only Flydigi Direwolf 3 045e:028e, verifies product again on the opened
handle, configuration 1 and interrupt endpoints 81/05. libusb wraps a precisely
selected usbfs fd. It requires xpad, enables auto-detach, claims interface 0,
and releases/reattaches it in every context-manager exit. No set_configuration,
USB reset, module unload or firmware command is used.

The XInput allowlist permits only info, active slot, config read/full write and
save handshake. All packets are 15 bytes with additive checksum. Replies are
marked at offset 14; ordinary gameplay reports cannot acknowledge commands.
Only active slots 0..3 are read/written; switching is not implemented. Exactly
84 consistent parcels are required. Writer accepts exact packet ACK only and
never repeats a write after a missing ACK. Read-only active-slot queries have
bounded retries: fp3 ignored the first query after a full RAM write in testing.
After save ACK, wait 8 seconds for commit before verification and reattaching.

GUI chooses DInput when present, otherwise XInput. In XInput startup only detects
the device; reading is explicit, avoiding unexpected game disconnection. Normal
editing holds no USB handle. Joystick test identifies the USB ancestor, because
xpad names this controller Microsoft X-Box 360 pad rather than Flydigi.
