#!/bin/bash
# A thin local entry point; Ansible owns selection, validation and rendering.
set +x
set -euo pipefail
umask 077
repo=$(cd -- "$(dirname -- "$0")/../.." && pwd -P)
# Standard SOPS discovery still applies; callers can override the existing keyfile.
export SOPS_AGE_KEY_FILE=${SOPS_AGE_KEY_FILE:-"$HOME/Library/Application Support/sops/age/keys.txt"}
if [ "$#" -eq 1 ] && [ "$1" = --status ]; then
  exec ansible-playbook -i localhost, "$repo/playbooks/clients.yml" --tags status
fi
if [ "$#" -lt 2 ] || [ "$#" -gt 3 ] || [[ ! "$1" =~ ^[a-z0-9][a-z0-9_-]{0,63}$ ]] ||
   { [ "$#" -eq 3 ] && [ "$3" != --demo ]; }; then
  printf 'Usage: %s DEVICE /absolute/new-output-directory [--demo]\n       %s --status\n' "$0" "$0" >&2
  exit 1
fi
export VPN_ONBOARD_DEVICE="$1" VPN_ONBOARD_OUTPUT="$2" VPN_ONBOARD_DEMO=false
if [ "${3:-}" = --demo ]; then
  export VPN_ONBOARD_DEMO=true
fi
exec ansible-playbook -i localhost, "$repo/playbooks/clients.yml"
