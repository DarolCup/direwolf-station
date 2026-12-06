#!/usr/bin/env bash
set -euo pipefail
source_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
sudo install -m 644 "$source_dir/scripts/70-direwolf-station.rules" /etc/udev/rules.d/70-direwolf-station.rules
sudo udevadm control --reload-rules
printf 'Reconnect the controller in DInput mode (O + A).\n'
