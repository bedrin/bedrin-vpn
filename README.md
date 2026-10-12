# Bedrin VPN — Milestone 1 (Netcup only)

Inventory contains Netcup (Debian 13) and Cherry (Ubuntu version unverified); only Netcup deploys.
Ansible uses `bedrin` with `become: true`; it manages no users, keys, sudo rules, or SSH policy.
Keep `AGENTS.md` as the engineering guide. No server, DNS, home, or tailnet changes are authorized yet.

## Manual bootstrap — root on EACH VPS
Verify the SSH host fingerprint through the provider console; keep the root session open until tests pass.
First verify https://github.com/bedrin.keys contains your actual trusted Mac SSH public key.
```bash
apt-get update
apt-get install -y sudo python3 ssh-import-id
id bedrin >/dev/null 2>&1 || adduser --disabled-password --gecos "" bedrin
su - bedrin -c 'ssh-import-id gh:bedrin'
printf '%s\n' 'bedrin ALL=(ALL:ALL) NOPASSWD:ALL' > /etc/sudoers.d/90-bedrin
chmod 0440 /etc/sudoers.d/90-bedrin
visudo -cf /etc/sudoers.d/90-bedrin
```
Do not disable password authentication or root login. Later hardening requires a separate approved Ansible step.
From your Mac (SSH agent loaded), both tests must print `bedrin`, then `0`:
```bash
ssh -o ControlMaster=no -o ControlPath=none -o PasswordAuthentication=no -o KbdInteractiveAuthentication=no bedrin@159.195.124.38 'id -un; sudo -n id -u'
ssh -o ControlMaster=no -o ControlPath=none -o PasswordAuthentication=no -o KbdInteractiveAuthentication=no bedrin@88.216.62.157 'id -un; sudo -n id -u'
```
Test normal Ansible become first; on Ubuntu 26.04 use `ansible_become_exe: /usr/bin/sudo.ws` only if needed and the executable exists.

## Local preparation and validation
Files: inventory and Netcup vars, `playbooks/netcup.yml`, two templates, one systemd unit, one secrets example.
Requires local Ansible, ansible-lint and yamllint; Docker enables local native validation. No extra Ansible collections.
```bash
mkdir -p secrets
cp examples/netcup-secrets.yml secrets/netcup.yml
chmod 0600 secrets/netcup.yml
yamllint --strict inventory examples playbooks/netcup.yml
ansible-lint --offline playbooks/netcup.yml
ansible-playbook -i inventory/hosts.yml playbooks/netcup.yml --syntax-check
ansible-playbook -i inventory/hosts.yml playbooks/netcup.yml --list-hosts
```
After credential-generation approval, fill that ignored file: REALITY private key, 16-hex short ID, separate iPhone/Android UUIDs.
Review pinned Debian Docker/Compose versions and Xray 26.10.10 (upstream prerelease) in group vars; update pins deliberately.
Choose a public target/SNI in group vars; the approved deployment verifies TLS 1.3/H2 from Netcup before starting Xray.
Production credentials are neither generated nor stored in tracked files; secret rendering hides Ansible logs/diffs.

## Deploy — only after explicit approval and bootstrap verification
```bash
ansible -i inventory/hosts.yml vpn-netcup -b -m ansible.builtin.command -a 'id -u'
ansible-playbook -i inventory/hosts.yml playbooks/netcup.yml --limit vpn-netcup -e @secrets/netcup.yml
```
Deployment validates Xray before replacing its config, validates Compose, and supervises the stack via `bedrin-vpn.service`.
Repeat the same playbook to converge; `--check` is useful after first provisioning (fresh-host dependencies cannot be created).
TCP 443 must be free and permitted by the provider/host firewall; SSH and firewall configuration stay under your control.
Next gate: verify a real phone using VLESS, XHTTP `/vpn` (REALITY normally uses `stream-one`), SNI, REALITY public material, short ID and its UUID.
Happ versions/core compatibility and real-phone behavior remain unverified; no client profiles or split rules are delivered in Milestone 1.
No protocol guarantees connectivity under restrictive mobile-network allowlisting.

## Troubleshoot / recover (provider console remains available)
On Netcup: `sudo systemctl status bedrin-vpn`; `sudo journalctl -u bedrin-vpn -n 50`; `sudo docker compose -f /opt/bedrin-vpn/compose.yml ps`.
Stop/undo the endpoint: `sudo systemctl disable --now bedrin-vpn` (Compose stops/removes its container); Docker/packages can remain.
For an update rollback, restore the previous repository pins/config and private credentials, then run the same approved deployment command.
SSH remains available through the manually bootstrapped account or the retained root/provider-console recovery path.

## Home access — Milestone 3, approval required
`xray_private_access: []` denies home access now; native [Freedom guards](https://xtls.github.io/en/config/outbounds/freedom.html) reject private/reserved destinations; host addresses are explicitly blocked.
Later add exact /32 IP, network and port entries; proposed Tailscale grant is `src: ['tag:bedrin-vpn']`, `dst: ['100.93.14.16/32']`, `ip: ['tcp:32000']`; other grants await verified service ports.
Tower is direct tailnet `100.78.42.51`; ASUS is direct `100.93.14.16` (verify Plex TCP 32000 proxy before use); neither needs a LAN route.
Only JetKVM needs ASUS routing: verify IP forwarding, then advertise `192.168.2.132/32` with [tailscale set](https://tailscale.com/docs/reference/tailscale-cli#set); include any existing routes in that flag and preserve exit-node settings.
Review [tailnet grants](https://tailscale.com/docs/features/access-control/grants) before enrollment (broad grants cannot be narrowed by adding restrictive ones); approve policy and subnet routes explicitly.
VPS Tailscale runs on the host, accepts approved routes and never selects a home exit node; host-network Compose uses standard host routing.
Additional native devices need IP/port permissions; LAN-only devices additionally need approved /32 routes. Never advertise the whole `192.168.2.0/24` by default.
Before enabling JetKVM permissions, verify HTTP/HTTPS and WebRTC ports, video, keyboard and mouse; tower service ports also need a decision. No ASUS repository/live changes are made here.
