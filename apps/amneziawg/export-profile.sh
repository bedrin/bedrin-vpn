#!/bin/bash
# Local export of an existing protected profile for AmneziaWG's QR scanner.
set +x
set -euo pipefail
umask 077

device=${1:-iphone}
if [ "$#" -gt 2 ] || [[ ! "$device" =~ ^[a-z0-9][a-z0-9_-]*$ ]]; then
  printf 'Usage: %s [device-name] [existing-profile-directory]\n' "$0" >&2
  exit 1
fi
if ! command -v qrencode >/dev/null; then
  printf 'qrencode is required: brew install qrencode\n' >&2
  exit 1
fi

profile_dir=${2:-"$HOME/Library/Application Support/bedrin-infra/amneziawg/profiles"}
if [[ "$profile_dir" != /* ]]; then
  printf 'Profile directory must be absolute.\n' >&2
  exit 1
fi
profile="$profile_dir/ovh-$device.conf"
qr="$profile_dir/ovh-$device.png"
if [ ! -f "$profile" ]; then
  printf 'Profile not found: %s\nExport it with playbooks/amneziawg.yml --tags profiles first.\n' "$profile" >&2
  exit 1
fi

chmod 700 "$profile_dir"
chmod 600 "$profile"
qrencode -8 -l M -s 8 -m 4 -o "$qr" < "$profile"
chmod 600 "$qr"
printf 'Created private AmneziaWG configuration QR:\n%s\n' "$qr"
