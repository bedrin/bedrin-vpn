#!/bin/bash
# Reuse Ansible's installed Python (PyYAML + cryptography), not another environment.
set +x
set -euo pipefail
umask 077
repo=$(cd -- "$(dirname -- "$0")/../.." && pwd -P)
export SOPS_AGE_KEY_FILE=${SOPS_AGE_KEY_FILE:-"$HOME/Library/Application Support/sops/age/keys.txt"}
if [ -n "${ENROLL_PYTHON:-}" ]; then
  exec "$ENROLL_PYTHON" "$repo/apps/clients/enroll.py" "$@"
fi
IFS= read -r launcher < "$(command -v ansible)"
if [[ "$launcher" != '#!'*python* ]]; then
  printf 'Set ENROLL_PYTHON to the Python used by ansible (with yaml/cryptography).\n' >&2
  exit 1
fi
read -r -a runtime <<< "${launcher#\#!}"
exec "${runtime[@]}" "$repo/apps/clients/enroll.py" "$@"
