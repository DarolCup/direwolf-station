# Direwolf Station — desktop interface

Direction: a controller settings desk. The two rear buttons and gyro modes lead;
protocol detail is secondary. Familiar, restrained, legible. Avoid terminal-like
copy, decorative dashboards and duplicate instructions.

Approaches: keep nine equal pages (easy migration, too much navigation); replace
with a single long form (simple hierarchy, excessive scrolling); use a quick
start screen plus grouped expert tabs (chosen for M1/M2 and gyro tasks).
The user delegated design decisions earlier; preserve Qt and the transaction layer.

Tokens: Noto Sans (existing Cyrillic coverage); body 14px, small 12px, brand 16px,
heading 26px. Canvas #111315, surface #1b1e22, input #24282d, border #454c55,
text #f1f3f5, secondary #b0b8c2, blue #8dbaff, selection #283b56.
Spacing 8/12/16/24; corner radii 8/12; minimum controls 36px. Sidebar 176px.
Existing controller/curve illustration colors remain inherited artwork.

Primary flow: Connect → edit quick mappings/gyro → review changed sections → Save.
No automatic controller writes. Edits on both representations stay synchronized.
Saved state says no changes; pending state counts sections, offers discard.
Busy: controls blocked, save says Saving; errors preserve edits and explain recovery.

Navigation: Quick setup, Buttons, Gyro, Fine tuning (sticks/triggers/vibration),
Macros, Service (test/backups). Advanced gyro fields collapse by default.
Desktop viewport matrix: 960×720, 1200×820, 1440×900. Content scrolls vertically;
footer stays visible. Keyboard traversal and Ctrl+S supported. Native focus and
pressed feedback; no idle animation or spatial transitions (reduced-motion safe).
Validation: fixture-only GUI interactions; empty edits, synchronized M1/M2,
presets, discard, busy and tab routing; render all matrix sizes. No USB writes.
