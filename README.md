# Bedrin infrastructure — Netcup, Cherry and OVHcloud

Simple Ansible + Docker Compose + SOPS infrastructure. Shared administrator
bootstrap, inventory and Docker tasks; independent VPN/application deployments.

- Netcup `159.195.124.38`: REALITY VPN. Cherry `88.216.62.157`: HTTPS VPN.
  Existing deployments and guides below are unchanged.
- OVH `57.131.201.160` (`apps-ovh`): production WordPress/MySQL, Sniffy and one
  shared public Caddy, plus Warpgate with host Tailscale and a shared nftables guard.
- [OPERATIONS.md](OPERATIONS.md): application commands, release/plugin policy,
  networking, service control and rollback.
- [DISASTER_RECOVERY.md](DISASTER_RECOVERY.md): verified artifacts, reproducible
  release build, logical recovery and backup procedures. No extra backup service.

```text
apps/wordpress/       production Compose/Caddy/PHP, MU plugins, release metadata
  overrides/resend/   one small corrected upstream file, license and provenance
  recovery/           local-only recovery Compose/fixtures and count query
apps/sniffy/          pinned Compose deployment
apps/warpgate/        rescue-console Compose and shared-Caddy overlay
playbooks/            existing host/VPN and separate application playbooks
inventory/            shared host groups/settings
secrets/              SOPS-encrypted VPN, WordPress and rescue-console secrets
examples/             nonsecret credential schemas
```

The one theme patch avoids vendoring three upstream files. Large upstream ZIPs,
fonts, exact release/images and private data are preserved outside Git in
**iCloud Drive / Binaries / Backups**, with checksums. No permanent migration or
staging deployment directory/playbook, build framework or large vendored project.

## Quick commands — applications

Run on the Mac from this repository. These commands validate/check, not deploy:

```bash
export SOPS_AGE_KEY_FILE="$HOME/Library/Application Support/sops/age/keys.txt"
ARTIFACTS="$HOME/Library/Mobile Documents/com~apple~CloudDocs/Binaries/Backups/wordpress-production-20261015"
ansible-playbook -i inventory/hosts.yml playbooks/wordpress-production.yml \
  --limit apps-ovh -e "@$ARTIFACTS/production-vars.json" --check
ansible-playbook -i inventory/hosts.yml playbooks/warpgate.yml --limit apps-ovh --check
ansible-playbook -i inventory/hosts.yml playbooks/sniffy.yml --limit apps-ovh --check
```

Review and obtain deployment approval before repeating without `--check`.

Warpgate is live at **https://console.kudyablik.eu/@warpgate**, behind existing
Caddy with password + TOTP. Its container publishes no ports; boot startup remains
disabled pending separate approval. Validate locally without contacting any server:

```bash
ansible-playbook -i inventory/hosts.yml playbooks/warpgate.yml --syntax-check
docker compose -f apps/warpgate/compose.yml config --quiet
```

OVH public defaults live in `inventory/group_vars/ovh.yml`; private recovery is
explicit opt-in. WordPress/Warpgate prepare files/networks without restarting apps
or importing data; Sniffy applies its own changes. Check mode contacts OVH.
Application playbooks remain separate from `site.yml` and host provisioning.

## Quick commands — one server or all three

Run from this repository on your Mac after the setup below. Commands that change servers require deployment/maintenance approval. `site.yml` applies each server's own playbook; Tailscale installation/authentication remains the separate procedure in section 8.
SSH/sudo access is established on all three servers. Use `--limit` to select one server; leaving it out applies all three playbooks.

**Validate locally — no server connection:**

```bash
ansible-playbook -i inventory/hosts.yml playbooks/site.yml --syntax-check
ansible-playbook -i inventory/hosts.yml playbooks/site.yml --list-hosts
```

**Check SSH and passwordless sudo — read-only, all servers or just Netcup:**

```bash
ansible -i inventory/hosts.yml all -b -m ansible.builtin.command -a 'id -u'
ansible -i inventory/hosts.yml all --limit vpn-netcup -b -m ansible.builtin.command -a 'id -u'
```

**Apply configuration to one server — choose the corresponding command:**

```bash
ansible-playbook -i inventory/hosts.yml playbooks/site.yml --limit vpn-netcup
ansible-playbook -i inventory/hosts.yml playbooks/site.yml --limit vpn-cherry
ansible-playbook -i inventory/hosts.yml playbooks/site.yml --limit apps-ovh
```

**Apply to all three — after deployment/provisioning approval:**

```bash
ansible-playbook -i inventory/hosts.yml playbooks/site.yml
```

The shared entry point applies Netcup, Cherry and OVH in that order. Confirm the VPN works after updating one server before proceeding to the others. Approval is an operational checkpoint, not an extra-variable flag.

**Update Docker/Compose and the common base packages from the configured distribution repositories:**

```bash
# Update and verify Netcup first.
ansible-playbook -i inventory/hosts.yml playbooks/site.yml --limit vpn-netcup \
  -e docker_package_state=latest

# After that check and maintenance approval, update all three.
ansible-playbook -i inventory/hosts.yml playbooks/site.yml \
  -e docker_package_state=latest
```

For a Cherry/OVH-only package update, use its one-server command above with `-e docker_package_state=latest`. Package upgrades can restart Docker and briefly interrupt services; this is an explicit maintenance operation. The commands also reapply the selected server's application configuration.

**Update other OS packages during an approved maintenance window — one server or all:**

```bash
ansible -i inventory/hosts.yml all --limit vpn-netcup -b \
  -m ansible.builtin.apt -a 'upgrade=safe update_cache=true'
ansible -i inventory/hosts.yml all -b \
  -m ansible.builtin.apt -a 'upgrade=safe update_cache=true'
```

These commands upgrade packages in the existing OS release; they do not perform a release upgrade or reboot. Check whether a reboot is required and schedule it separately. An OS package upgrade does not update container contents.

### Package and image update policy

All three playbooks use `playbooks/tasks/docker.yml` and the settings in `inventory/group_vars/all.yml`. Debian needs `docker-cli`/`docker-compose`; Ubuntu uses `docker-compose-v2`. That distribution package naming is the only difference in this shared base. Netcup's tcpdump and OVH's application/data directories remain service-specific.

Host packages have **no exact version pins**. Normal runs use `docker_package_state: present` to install missing packages without requesting upgrades of installed ones. Explicit maintenance uses `latest` to get current repository versions, including available security patches. This is standard [Ansible APT behavior](https://docs.ansible.com/projects/ansible/latest/collections/ansible/builtin/apt_module.html). No package holds or custom APT preferences are added or removed by these playbooks.

Container images remain pinned by tested version/digest. Xray changes can affect mobile compatibility, and WordPress/database upgrades need restore and application checks. Update those image variables deliberately, validate locally, deploy to one server and test before continuing. Avoiding OS package pins does not mean using floating `latest` for applications or databases.

## 1. Bootstrap each VPS — once, in an administrative root shell

Check your actual Mac SSH key is published at https://github.com/bedrin.keys. All servers import **GitHub public keys for `bedrin`** using `ssh-import-id gh:bedrin`; no private key is copied to a VPS. Verify the VPS SSH host-key fingerprint in the provider console (for example, `sudo ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`).

All three servers already have this bootstrap. For a new or rebuilt server, first obtain explicit approval for creating the user and installing packages. Use its initial administrative login or provider console to obtain a root shell.

**OVHcloud initial access (new/rebuilt VPS only):** retrieve the initial `ubuntu` password privately from OVH's provisioning message/account. From your Mac:

```bash
ssh -o ControlMaster=no -o ControlPath=none ubuntu@57.131.201.160
```

Enter the initial password interactively; do not store it in inventory or send it in chat. If access fails, use OVH's console/credential recovery and stop before bootstrap; do not guess passwords or change SSH authentication. **After bootstrap approval**, run `sudo -i` in that session, then use the same commands below as for Netcup/Cherry.

Run **on the server being bootstrapped**, in its root shell:

```bash
apt-get update
apt-get install -y sudo python3 ssh-import-id
id bedrin >/dev/null 2>&1 || adduser --disabled-password --gecos "" bedrin
su - bedrin -c 'ssh-import-id gh:bedrin'
printf '%s\n' 'bedrin ALL=(ALL:ALL) NOPASSWD:ALL' > /etc/sudoers.d/90-bedrin
chmod 0440 /etc/sudoers.d/90-bedrin
visudo -cf /etc/sudoers.d/90-bedrin
```

Keep the initial administrative/root session open. In a **second Mac terminal**, use the corresponding command to verify the server being bootstrapped independently (expected: `bedrin`, then `0`):

```bash
ssh -o ControlMaster=no -o ControlPath=none -o PasswordAuthentication=no -o KbdInteractiveAuthentication=no bedrin@159.195.124.38 'id -un; sudo -n id -u'
ssh -o ControlMaster=no -o ControlPath=none -o PasswordAuthentication=no -o KbdInteractiveAuthentication=no bedrin@88.216.62.157 'id -un; sudo -n id -u'
ssh -o ControlMaster=no -o ControlPath=none -o PasswordAuthentication=no -o KbdInteractiveAuthentication=no bedrin@57.131.201.160 'id -un; sudo -n id -u'
```

Keep OVH's initial `ubuntu` account and provider recovery path operational. Do NOT disable root/password SSH yet; hardening is a separate verified step. On Ubuntu 26.04, test ordinary Ansible `become` first; try `ansible_become_exe: /usr/bin/sudo.ws` only if actually needed. Bootstrap adds the GitHub keys once; later changes to GitHub keys do not automatically update existing servers.

## 2. Prepare your Mac — once

```bash
brew install ansible age sops xray yamllint ansible-lint
ansible-galaxy collection install -r requirements.yml -p "$HOME/.ansible/collections"
KEY="$HOME/Library/Application Support/sops/age/keys.txt"
mkdir -p "$(dirname "$KEY")"
if [ ! -f "$KEY" ]; then age-keygen -o "$KEY"; fi
chmod 600 "$KEY"
age-keygen -y "$KEY"   # this is your age PUBLIC key
```

Install the collection before running `ansible-lint --offline`: offline mode skips dependency installation. The shared user directory above makes `community.sops` available to both Homebrew Ansible and ansible-lint, which use separate environments.

**Back up `keys.txt` securely outside this repository.** Never send that private age key to GitHub, ChatGPT or a VPS. For this MVP, SOPS decrypts on **your Mac** using the standard Ansible `community.sops.load_vars` plugin. The VPS receives only the resulting root-readable Xray configuration; no custom Python or age identity on the VPS is required. No GitHub Actions deployment yet.

### Edit SOPS secrets in VS Code instead of vi

Make the `code` command available: in VS Code, press **Cmd+Shift+P**, run **Shell Command: Install 'code' command in PATH**, then restart your terminal ([macOS setup](https://code.visualstudio.com/docs/setup/mac)). The edit commands below use `SOPS_EDITOR="code --wait"` to select VS Code for that command.

Edit the temporary decrypted file, save with **Cmd+S**, then **close its tab**. SOPS waits for the file to close, re-encrypts your changes, and returns to the terminal; `--wait` is required. For a persistent default, add `export SOPS_EDITOR="code --wait"` to `~/.zshrc` and open a new terminal. No SOPS extension is needed.

## 3. Generate Xray credentials on your Mac

```bash
xray x25519            # generate REALITY PrivateKey and Password (PublicKey)
xray uuid              # UUID for your iPhone
xray uuid              # optional second UUID for Android
openssl rand -hex 8    # REALITY short ID, 16 hex characters
```

Where each value goes:

| Output | Where to put it |
|---|---|
| `PrivateKey` from `xray x25519` | `xray_reality_private_key` in the SOPS secrets file (server only) |
| `Password` / `PublicKey` from `xray x25519` | **Mobile client** REALITY public key / password (`pbk`), **not** the server private key |
| `xray uuid` | Each device's `xray_clients[].id` in SOPS AND its own client profile |
| `openssl rand -hex 8` | `xray_reality_short_id` in SOPS AND client `sid` |
| REALITY SNI and target | **Not secrets.** Set `xray_reality_server_name` and `xray_reality_target` in `inventory/group_vars/netcup.yml` after checking TLS 1.3 + HTTP/2 reachability from Netcup. |

Do **not** paste a private key in an ordinary YAML tracked by Git. First encrypt the empty example, then edit it with SOPS:

```bash
mkdir -p secrets
sops encrypt --age "$(age-keygen -y "$KEY")" examples/netcup-secrets.yml > secrets/netcup.sops.yml
SOPS_EDITOR="code --wait" sops edit secrets/netcup.sops.yml
```

In the editor, fill `xray_reality_private_key`, `xray_reality_short_id`, and the iPhone UUID. Add a separate Android UUID later, if needed. Save and close the file tab: SOPS re-encrypts it. Next time run `SOPS_EDITOR="code --wait" sops edit secrets/netcup.sops.yml`. Only `secrets/*.sops.yml` may be committed; plaintext files in `secrets/` are ignored.

## 4. Validate and deploy Netcup (only after approving live deployment)

```bash
ansible-playbook -i inventory/hosts.yml playbooks/netcup.yml --syntax-check
ansible-playbook -i inventory/hosts.yml playbooks/netcup.yml --list-hosts
ansible -i inventory/hosts.yml vpn-netcup -b -m ansible.builtin.command -a 'id -u'
ansible-playbook -i inventory/hosts.yml playbooks/netcup.yml --limit vpn-netcup
```

The playbook loads encrypted secrets **on the Mac**, renders and validates Xray, then starts Docker Compose via systemd. Never use `--extra-vars @secrets/netcup.yml`. TCP 443 must be open; changing SSH/firewall/DNS is not part of this playbook.

## 5. Mobile clients and first connection test

**iPhone:** [Shadowrocket](https://apps.apple.com/de/app/shadowrocket/id932747118) **2.2.92** (primary); [Happ](https://apps.apple.com/de/app/happ-proxy-utility/id6504287215) **6.0.0** (backup). **Android:** [Happ 4.7.1](https://github.com/Happ-proxy/happ-android/releases/tag/4.7.1) primary (Xray-core 26.9.9; verify the installed build); [v2rayNG](https://github.com/2dust/v2rayNG/releases) backup. Google Play and direct APK releases can update on different schedules.

First Netcup profile: server `159.195.124.38`, port `443`, VLESS, transport XHTTP, path `/vpn`, REALITY, the SNI from group vars, your device UUID, X25519 public key / password and short ID. No XTLS Vision flow. The exact supported XHTTP mode/URL import varies by client: confirm in both installed apps before calling the profile working.

**Shadowrocket on Netcup:** set the profile's fingerprint to **Chrome 140** and save it. This is the confirmed working setting; the connection did not work with the previous fingerprint setting. Check it after every QR/link import, since the generated link uses the generic `fp=chrome` value.

**Xray version:** `26.10.10` is pinned in group vars as an upstream **pre-release**, not an established compatible stable build. `26.3.27` is tagged latest stable but predates `freedom.finalRules` used by this configuration. Validate real browsing over Shadowrocket and Happ; do not downgrade blindly or assume that a successful ping equals usable traffic. Freeze the tested server/client versions before travel.

### 5.1. Create a `vless://` link and QR code on your Mac

Run these commands from the repository root after filling in the SOPS file. They export an existing profile without generating new keys. `VPN_DEVICE` matches the `email` field in `xray_clients`; for the second phone, use `android` after adding and deploying its separate UUID.

```bash
brew install jq yq qrencode  # If not already installed; use Homebrew's yq.
VPN_DEVICE=android
VPN_PROFILE_DIR="$HOME/Library/Application Support/bedrin-vpn"
(
  set +x
  set -euo pipefail
  umask 077
  STEP='creating the profile directory'
  trap 'printf "Profile export failed while %s.\n" "$STEP" >&2' ERR
  mkdir -p "$VPN_PROFILE_DIR"
  chmod 700 "$VPN_PROFILE_DIR"
  STEP='decrypting secrets/netcup.sops.yml'
  SECRETS="$(sops decrypt --output-type json secrets/netcup.sops.yml)"
  STEP="reading the UUID for $VPN_DEVICE (check its email and non-empty id in SOPS)"
  UUID="$(printf '%s' "$SECRETS" | jq -er --arg device "$VPN_DEVICE" '.xray_clients[] | select(.email == $device) | .id | select(length > 0)')"
  STEP='reading the REALITY private key and short ID from SOPS'
  PRIVATE="$(printf '%s' "$SECRETS" | jq -er '.xray_reality_private_key | select(length > 0)')"
  SID="$(printf '%s' "$SECRETS" | jq -er '.xray_reality_short_id | select(length > 0)')"
  STEP='deriving the REALITY public key with xray x25519'
  PUBLIC="$(xray x25519 -i "$PRIVATE" | awk '/^(Password \(PublicKey\)|Password|PublicKey):/{print $NF}')"
  test -n "$PUBLIC"
  STEP='reading the Netcup inventory settings'
  SERVER="$(yq -er '.all.children.netcup.hosts.vpn-netcup.ansible_host' inventory/hosts.yml)"
  PORT="$(yq -er '.xray_port' inventory/group_vars/netcup.yml)"
  SNI="$(yq -er '.xray_reality_server_name' inventory/group_vars/netcup.yml)"
  XHTTP_PATH="$(yq -er '.xray_xhttp_path' inventory/group_vars/netcup.yml)"
  test -n "$SNI"
  test -n "$XHTTP_PATH"
  STEP='building the VLESS link'
  LINK="$(jq -nr --arg id "$UUID" --arg server "$SERVER" --arg port "$PORT" \
    --arg sni "$SNI" --arg pbk "$PUBLIC" --arg sid "$SID" \
    --arg path "$XHTTP_PATH" --arg name "Netcup-$VPN_DEVICE" '
    {encryption:"none", security:"reality", sni:$sni, fp:"chrome", pbk:$pbk,
     sid:$sid, type:"xhttp", path:$path, mode:"auto"}
    | to_entries | map(.key + "=" + (.value | @uri)) | join("&")
    | "vless://\($id)@\($server):\($port)?\(.)#\($name | @uri)"
  ')"
  STEP='writing the profile TXT and QR PNG files'
  printf '%s\n' "$LINK" > "$VPN_PROFILE_DIR/netcup-$VPN_DEVICE.txt"
  printf '%s' "$LINK" | qrencode -s 8 -o "$VPN_PROFILE_DIR/netcup-$VPN_DEVICE.png"
  chmod 600 "$VPN_PROFILE_DIR/netcup-$VPN_DEVICE.txt" "$VPN_PROFILE_DIR/netcup-$VPN_DEVICE.png"
  printf 'Created:\n%s\n%s\n' "$VPN_PROFILE_DIR/netcup-$VPN_DEVICE.txt" "$VPN_PROFILE_DIR/netcup-$VPN_DEVICE.png"
)
```

On failure, the command reports the step without printing credentials. Xray's public-key output label varies by version (`Password (PublicKey)`, `Password`, or `PublicKey`); all three are supported above. To open the output folder in Finder, run `open "$VPN_PROFILE_DIR"` (include the `$` and quotes).

The link contains the REALITY `Password` / `PublicKey` (`pbk`); the server's `PrivateKey` stays in command memory. Parameters are encoded according to the [VLESS share-link format](https://github.com/XTLS/Xray-core/discussions/716). The TXT and PNG files are saved outside Git; both grant VPN access, so share them only with the owner of that profile.

### 5.2. Import a profile using its QR code

In the same terminal, open the PNG on your Mac or display the QR code directly in the terminal:

```bash
open "$VPN_PROFILE_DIR/netcup-$VPN_DEVICE.png"
qrencode -t ansiutf8 < "$VPN_PROFILE_DIR/netcup-$VPN_DEVICE.txt"
```

On your phone, open the QR scanner **inside the VPN app**: in Happ, add a configuration → scan a QR code; in Shadowrocket, use the scanner icon on the main screen. Point the camera at your Mac's screen and save the `Netcup-iphone` (or `Netcup-android`) profile. Enable it, allow iOS/Android to add the VPN configuration, and verify that websites load through the VPN.

### 5.3. Copy the link to share it

In the same terminal, copy the **complete link** to your Mac's clipboard and paste it into a private message to the intended recipient:

```bash
pbcopy < "$VPN_PROFILE_DIR/netcup-$VPN_DEVICE.txt"
```

On your phone, copy the entire received link, starting with `vless://`. In Happ, add a configuration → import from clipboard; in Shadowrocket, open the app and accept the clipboard import prompt. If no prompt appears, use the QR code. [Happ supports both import methods](https://www.happ.su/main/faq/adding-configuration-subscription).

After importing, check XHTTP, path `/vpn`, REALITY, SNI, your UUID and short ID; Flow must be empty. In **Shadowrocket**, explicitly select fingerprint **Chrome 140**; the generic `chrome` value in the link is insufficient for the tested Netcup setup. `mode=auto` lets the client select its mode; if the app did not import that setting, choose `auto` or `stream-one` for REALITY manually. Successful scanning does not confirm that the VPN works: the installed apps still need testing on the phone.

## 6. Troubleshooting

On Netcup: `sudo systemctl status bedrin-vpn`, `sudo journalctl -u bedrin-vpn -n 50`, `sudo docker compose -f /opt/bedrin-vpn/compose.yml ps`. To stop: `sudo systemctl disable --now bedrin-vpn`. Keep SSH/provider console access. No public Plex/JetKVM ports, no home routing, Cherry or CDN changes in this milestone.

## 7. Cherry — direct HTTPS, separate deployment

`direct.kudyablik.eu` → `88.216.62.157`, DNS only. `edge.kudyablik.eu` is reserved and unused. Caddy manages public TLS on TCP 80/443 and proxies unchanged `/vpn` paths over [h2c](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy) to Xray at `127.0.0.1:10000`. Certificates persist in `bedrin-vpn-cherry_caddy_data`; do not delete that volume or use `down -v`. Ubuntu Docker/Compose V2 packages follow the installed Ubuntu release; Xray uses Netcup's exact pin, Caddy has its own immutable pin.

Create Cherry secrets once using the **existing** Mac age identity. Generate a new UUID for each Cherry device; never copy Netcup's UUIDs. Fill both example entries (or remove an unused device).

```bash
xray uuid  # New Cherry iPhone UUID; repeat for Android.
mkdir -p secrets
test ! -e secrets/cherry.sops.yml && sops encrypt --age "$(age-keygen -y "$HOME/Library/Application Support/sops/age/keys.txt")" examples/cherry-secrets.yml > secrets/cherry.sops.yml
SOPS_EDITOR="code --wait" sops edit secrets/cherry.sops.yml
yamllint --strict inventory/group_vars/cherry.yml examples/cherry-secrets.yml playbooks/cherry.yml
ansible-lint --offline playbooks/cherry.yml
ansible-playbook -i inventory/hosts.yml playbooks/cherry.yml --syntax-check
ansible-playbook -i inventory/hosts.yml playbooks/cherry.yml --list-hosts
```

**Only after deployment approval**, confirm TCP 80/443 are available and allowed, then run the following. The playbook manages no SSH/firewall/DNS settings. The Ubuntu release is discovered through Ansible facts; initial check mode cannot install missing dependencies. Re-run the same command for updates.

```bash
ansible -i inventory/hosts.yml vpn-cherry -b -m ansible.builtin.command -a 'id -u'
ansible-playbook -i inventory/hosts.yml playbooks/cherry.yml --limit vpn-cherry
curl --fail --http2 -I https://direct.kudyablik.eu/
ssh bedrin@88.216.62.157 'sudo ss -lntp | grep -E ":(80|443|10000) "'
```

HTTPS must validate without `-k` and return HTTP/2 200; port 10000 must appear **only** on `127.0.0.1`. Certificate issuance requires inbound 80/443 and outbound ACME connectivity. An HTTPS check alone does not test the VPN.

Export the complete Cherry profile on the Mac after deploying its UUID. Dependencies and QR/clipboard import steps are the same as sections 5.1–5.3. These commands create a private link file and PNG outside Git; no REALITY keys, short IDs or manual phone fields are needed.

```bash
VPN_DEVICE=iphone  # Change to android for that device's separate Cherry UUID.
VPN_PROFILE_DIR="$HOME/Library/Application Support/bedrin-vpn"
(
  set +x
  set -euo pipefail
  umask 077
  STEP='creating the profile directory'
  trap 'printf "Profile export failed while %s.\n" "$STEP" >&2' ERR
  mkdir -p "$VPN_PROFILE_DIR"
  chmod 700 "$VPN_PROFILE_DIR"
  STEP='decrypting secrets/cherry.sops.yml'
  SECRETS="$(sops decrypt --output-type json secrets/cherry.sops.yml)"
  STEP="reading the UUID for $VPN_DEVICE (check its email and non-empty id in SOPS)"
  UUID="$(printf '%s' "$SECRETS" | jq -er --arg device "$VPN_DEVICE" '.xray_clients[] | select(.email == $device) | .id | select(length > 0)')"
  STEP='reading the Cherry inventory settings'
  DOMAIN="$(yq -er '.cherry_domain' inventory/group_vars/cherry.yml)"
  XHTTP_PATH="$(yq -er '.xray_xhttp_path' inventory/group_vars/cherry.yml)"
  test -n "$DOMAIN"
  test -n "$XHTTP_PATH"
  STEP='building the VLESS link'
  LINK="$(jq -nr --arg id "$UUID" --arg domain "$DOMAIN" --arg path "$XHTTP_PATH" --arg name "Cherry-$VPN_DEVICE" '
    {encryption:"none", security:"tls", sni:$domain, alpn:"h2", fp:"chrome", type:"xhttp", path:$path, mode:"auto"}
    | to_entries | map(.key + "=" + (.value | @uri)) | join("&")
    | "vless://\($id)@\($domain):443?\(.)#\($name | @uri)"
  ')"
  STEP='writing the profile TXT and QR PNG files'
  printf '%s\n' "$LINK" > "$VPN_PROFILE_DIR/cherry-$VPN_DEVICE.txt"
  printf '%s' "$LINK" | qrencode -s 8 -o "$VPN_PROFILE_DIR/cherry-$VPN_DEVICE.png"
  chmod 600 "$VPN_PROFILE_DIR/cherry-$VPN_DEVICE.txt" "$VPN_PROFILE_DIR/cherry-$VPN_DEVICE.png"
  printf 'Created:\n%s\n%s\n' "$VPN_PROFILE_DIR/cherry-$VPN_DEVICE.txt" "$VPN_PROFILE_DIR/cherry-$VPN_DEVICE.png"
)
```

The export reports the failed step without printing credentials. After it prints both created paths, open the QR code or copy the link in the same terminal:

```bash
open "$VPN_PROFILE_DIR/cherry-$VPN_DEVICE.png"
pbcopy < "$VPN_PROFILE_DIR/cherry-$VPN_DEVICE.txt"
```

In **both Happ and Shadowrocket**, scan the QR in the app or import the copied `vless://` link, select Cherry, connect and browse websites. Open `https://api.ipify.org` through the phone VPN: acceptance requires **`88.216.62.157`** in both apps. Server/client compatibility remains unverified until these real phone tests; the profile supplies TLS, SNI, HTTP/2 and XHTTP automatically, with no Vision flow.

Troubleshoot on Cherry: `sudo systemctl status bedrin-vpn-cherry`; `sudo journalctl -u bedrin-vpn-cherry -n 50`; `sudo docker compose -f /opt/bedrin-vpn-cherry/compose.yml logs --tail 50 caddy xray`. Stop/roll back the new endpoint with `sudo systemctl disable --now bedrin-vpn-cherry`; retain certificate volumes. For later updates restore the last working Cherry config/credentials and rerun its playbook. Netcup is independent and unchanged.

## 8. Tailscale — install first, authenticate manually

`playbooks/tailscale.yml` installs from the [official stable APT repository](https://pkgs.tailscale.com/stable/), selected using each server's distribution and codename, and enables `tailscaled`. It does not authenticate or rerun the VPN playbooks. After deployment approval, install on Netcup first, verify it, then Cherry:

```bash
ansible-playbook -i inventory/hosts.yml playbooks/tailscale.yml --limit vpn-netcup
ansible-playbook -i inventory/hosts.yml playbooks/tailscale.yml --limit vpn-cherry
```

Authenticate each server manually; open its printed login URL on your Mac. These [login flags](https://tailscale.com/docs/reference/tailscale-cli/up) preserve existing DNS and firewall settings. Existing firewall rules must permit the intended Tailscale traffic; no routes, exit node or Tailscale SSH are enabled here.

```bash
ssh -t bedrin@159.195.124.38 \
  'sudo tailscale up \
    --advertise-tags=tag:vpn-entry \
    --accept-routes=true \
    --accept-dns=false'
ssh bedrin@159.195.124.38 'systemctl is-enabled tailscaled; systemctl is-active tailscaled; tailscale status; tailscale ip -4'  
ssh -t bedrin@88.216.62.157 \
  'sudo tailscale up \
    --advertise-tags=tag:vpn-entry \
    --accept-routes=true \
    --accept-dns=false'
ssh bedrin@88.216.62.157 'systemctl is-enabled tailscaled; systemctl is-active tailscaled; tailscale status; tailscale ip -4'
```

Expect `enabled`, `active`, an authenticated tailnet status and a `100.x.y.z` address. To stop Tailscale on either server, run `sudo systemctl disable --now tailscaled`; the package and login state remain for recovery.

## 9. OVHcloud — host provisioning

Bootstrap `bedrin` using **section 1**, including GitHub key import, validated passwordless sudo and a second key-only SSH session. Keep the original `ubuntu` account available. Use the same Mac Ansible/SOPS setup from section 2; no separate bootstrap playbook or OVH inventory is needed.

OVH uses the same shared Docker task and package policy as Netcup/Cherry. Ubuntu's [release archive](https://archive.ubuntu.com/ubuntu/dists/resolute/) and [security archive](https://security.ubuntu.com/ubuntu/dists/resolute-security/) provide `docker.io` and `docker-compose-v2` for Ubuntu 26.04 (availability checked on 2026-10-13). The VPS must have Ubuntu universe enabled; installation/runtime remain unverified. Package versions follow its configured repositories; no foreign-release repository or manual plugin workaround is used.

The locally installed Ansible core 2.21.5 [supports target Python 3.14](https://docs.ansible.com/projects/ansible/latest/reference_appendices/release_and_maintenance.html), which Ubuntu 26.04 provides along with python3-apt. Verify the actual OS and sudo behavior on the VPS before provisioning; use the conditional sudo troubleshooting guidance in section 1 if necessary.

Validate locally:

```bash
yamllint --strict inventory/hosts.yml inventory/group_vars/all.yml \
  playbooks/tasks/docker.yml playbooks/ovh.yml playbooks/site.yml
ansible-lint --offline playbooks/site.yml
ansible-playbook -i inventory/hosts.yml playbooks/ovh.yml --syntax-check
ansible-playbook -i inventory/hosts.yml playbooks/ovh.yml --list-hosts
git diff --check
```

The OVH playbook must list only `apps-ovh`. Netcup, Cherry and Tailscale playbooks retain their existing host groups. These checks are static; they do not verify SSH, packages or application operation.

After bootstrap, verify ordinary Ansible sudo with this read-only command:

```bash
ansible -i inventory/hosts.yml apps-ovh -b -m ansible.builtin.command -a 'id -u'
```

**Only after separate provisioning approval**, inspect the fresh host's enabled Ubuntu sources, `apt-cache policy docker.io docker-compose-v2` and existing Docker configuration/containers. Stop on an unexpected existing workload or conflicting runtime. Then run:

```bash
ansible-playbook -i inventory/hosts.yml playbooks/ovh.yml --limit apps-ovh
```

The playbook installs distribution Docker/Compose using the shared task and creates protected `/opt/bedrin-infra` and `/var/lib/bedrin-infra` directories. It installs no application and manages no firewall, SSH authentication, Docker daemon configuration or journald settings. Production applications are managed separately as described in [OPERATIONS.md](OPERATIONS.md).

Every OVH application service must use the same Compose-level log limits as Netcup/Cherry when its deployment is added:

```yaml
logging:
  driver: json-file
  options:
    max-size: "10m"
    max-file: "3"
```

Include this block in every service, including Caddy, WordPress, the database and Sniffy. Review each service's logging configuration and validate it with `docker compose config --quiet` before deployment. Provisioning relies on standard Ubuntu/systemd journal behavior.

Verify with `sudo docker info`, `sudo docker compose version`, `free -h`, `df -h` and `systemctl --failed`; rerun once to check idempotence. Normal reruns ensure Docker is started without requesting a restart. Initial check mode cannot validate missing packages/services on an empty host.

**Rollback, only when authorized:** retain installed Docker packages and application/data directories; provisioning has not restored data or deployed applications. Remove only empty directories created by this provisioning if they are no longer needed; do not purge Docker or delete data. Bootstrap recovery uses retained `ubuntu`/console access to correct the GitHub keys or sudoers entry; do not remove the administrator while it is the only working path.

Initial local validation on 2026-10-14 passed for YAML/lint, shared-entry-point syntax and all/one-server host selection. The owner confirmed successful OVH provisioning and a `changed=0` rerun. Subsequent approved application cutovers are complete; the current guides above supersede the initial preparation-only milestone.
