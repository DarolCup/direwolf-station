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
