# Wine fallback: the Windows Space Station

The native tool is the target. This page records the working Wine installation
so another agent (or the user) can use Space Station for features the native
tool does not cover yet, and so nobody has to redo the setup.

## What is installed

| Item | Path |
|---|---|
| Installer (official 4.2.3.1) | `~/Downloads/FlydigiSpaceStation_setup_4.2.3.1.exe` |
| Wine prefix | `~/.local/share/flydigi-ss/prefix` |
| App directory | `$WINEPREFIX/drive_c/Program Files/Flydigi Space Station` |
| Launcher | `~/.local/bin/flydigi-space-station` |
| Desktop entry | `~/.local/share/applications/flydigi-space-station.desktop` |
| Service log | `~/.local/share/flydigi-ss/service.log` |
| Last app log capture | `/tmp/opencode/ss_launch.log` |

Installed with system Wine 11.23 using Inno Setup's silent mode. The Electron
app is 36.9.5. `SpaceStationService.exe` is a self-contained .NET binary and
does run under Wine; it creates `\\.\pipe\fcs.sock`, which the app connects to.

## Launch

```sh
~/.local/bin/flydigi-space-station
# or from the application menu: Flydigi Space Station
```

The launcher:

1. sets `WINEPREFIX` and `WINEDLLOVERRIDES='mscoree,mshtml='`,
2. starts `SpaceStationService.exe` in the background if it is not running,
3. starts the Electron app with `--no-sandbox --disable-gpu`.

Run it from a terminal if you want to see logs. To capture:

```sh
~/.local/bin/flydigi-space-station >/tmp/ss.log 2>&1
```

## Using it

1. Put the controller in **DInput** (O + A, blue LED). WebHID needs the vendor
   HID interface; XInput exposes no such node.
2. Launch the app.
3. **Accept the EULA/agreement dialog.** Until that is done, the app does not
   proceed to the device screen. This was still pending at the time of the
   handoff.
4. Wait for detection. The app polls WebHID every 2 s; the log contains
   `[DeviceManager]` lines. Detection of a Direwolf 3 in DInput under Wine was
   **not confirmed** before the controller was disconnected.
5. Configure M1/M2 and save. The pad stores the mapping itself.

## Known limitations under Wine

- `hidvirtualdriver.sys` and `PawnIO.sys` cannot load (no Windows kernel).
  Core controller communication is unaffected, but features that rely on
  Flydigi's virtual gamepad/keyboard driver will not work.
- Keyboard/mouse mappings need that driver, so they will not produce input
  under Wine either. Onboard controller-button remaps are fine.
- WebHID under Wine may or may not see the vendor interface. If the app never
  detects the pad, use the native `flyctl` tool, not more Wine tinkering.
- The service may log missing-driver errors; they are expected.

## Why not just use this forever?

- It is a 244 MB Electron app plus a .NET service under a translation layer.
- WebHID detection is unverified.
- The native tool is a few hundred lines of dependency-free Python and speaks
  the same protocol directly.

Keep the Wine install as a reference and as a fallback for adaptive triggers,
LEDs, screens and macros until those are implemented natively.

## Reinstalling from scratch (if needed)

```sh
WINEPREFIX=~/.local/share/flydigi-ss/prefix wine \
  ~/Downloads/FlydigiSpaceStation_setup_4.2.3.1.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART
```

The installer is Inno Setup; `/VERYSILENT` works. Do not let it install kernel
drivers or firmware updates.
