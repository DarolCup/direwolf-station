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

## Reference-led shell 0.4.0

User's Space Station screenshot supersedes the quick-settings shell direction.
Preserve its composition: 240px graphite profile rail (#202223), upper controller
stage (#191a1b), horizontal tabs (#1c1e1f), blue underline/accent #4668ee
(focus/hover #6f8aff), lower parameter workspace. Controls remain at least 36px;
left/right stick and trigger selectors use tabs. Three equal columns contain
curve selection, plot and active zones. Numbers/sliders share the same values.
The original QPainter controller artwork uses its own neutral shading and a
subdued blue grounding glow (#252e53); no vendor imagery/logo is distributed.
Direwolf M1/M2 replaces the reference's four rear buttons. Unsupported circularity
and other Vader features are omitted rather than represented as fake controls.
Viewport matrix now 1000×760, 1440×940, 1900×1000; scroll lower content and keep
footer visible. Profile clicks select the slot but do not trigger USB exchange.
The explicit Read action and existing hardware safety rules remain authoritative.

## Detail and interaction pass 0.5.0

The reference-led composition remains. Hero maximum 500px with 5:5 stretch
relative to the settings workspace; 1000px minimum window width. Controller is
original procedural artwork (pad_view.py), with geometry/shading/texture colors
kept as illustration-local values. Hover and selection accent are #6f8aff.
Clickable artwork selects a key, while native table controls remain the keyboard
alternative. On the stick tab, L3/R3 select the side without remapping a key.

Response plot is square, with ten intervals, percent labels and draggable points.
Plot roles: canvas #191a1b; grid #303338; labels #aeb3bc; neutral #454c55;
line #a9b5d7; handles #4668ee and #f1f3f5. Selected curve preset #283044.
Sliders have a 4px rail, 12px handle and blue active range. Controls are 36px+.
No inert decorative mode controls are added. Dragging only changes bound editor
values and selects custom mode; limits keep point ordering monotonic.

Draft macro edits block Save until transferred to the list or discarded. A new
selected-but-unread profile disables the old editor; its draft survives selection.
RAM, tabs and artwork lock during USB work. Backup access is a stable sidebar
button; the last saved path remains in the status tooltip.
No idle animations. Native hover/press/focus and graph drag supply state feedback.
