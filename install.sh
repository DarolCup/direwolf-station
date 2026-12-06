#!/usr/bin/env bash
set -euo pipefail
source_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
app_dir="${XDG_DATA_HOME:-$HOME/.local/share}/direwolf-station/app"
mkdir -p "$app_dir" "$HOME/.local/bin" "${XDG_DATA_HOME:-$HOME/.local/share}/applications"
python3 -m venv "$app_dir/venv"
"$app_dir/venv/bin/python" -m pip install --disable-pip-version-check "$source_dir"
# Quote paths for a shell launcher, including spaces in XDG_DATA_HOME.
printf '#!/usr/bin/env bash\nexec %q "$@"\n' "$app_dir/venv/bin/direwolf-station" > "$HOME/.local/bin/direwolf-station"
printf '#!/usr/bin/env bash\nexec %q "$@"\n' "$app_dir/venv/bin/direwolf-cli" > "$HOME/.local/bin/direwolf-cli"
chmod +x "$HOME/.local/bin/direwolf-station" "$HOME/.local/bin/direwolf-cli"
python3 - "$HOME/.local/bin/direwolf-station" "${XDG_DATA_HOME:-$HOME/.local/share}/applications/direwolf-station.desktop" <<'PY'
from pathlib import Path
import sys
exe=sys.argv[1].replace('\\','\\\\').replace('"','\\"').replace('`','\\`').replace('$','\\$').replace('%','%%')
Path(sys.argv[2]).write_text('[Desktop Entry]\nType=Application\nName=Direwolf Station\nComment=Flydigi Direwolf 3 configurator\nExec="'+exe+'"\nIcon=input-gaming\nTerminal=false\nCategories=Settings;HardwareSettings;\n')
PY
printf '\nInstalled. Launch: %s/.local/bin/direwolf-station\n' "$HOME"
printf 'If device access is denied: bash %s/setup-udev.sh\n' "$source_dir"
