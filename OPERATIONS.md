# Operations

Run live commands only in an approved maintenance window. Use
[README](README.md) for host bootstrap/VPNs and [disaster recovery](DISASTER_RECOVERY.md)
for data restoration. Never prune Docker volumes or overwrite initialized secrets.

## AmneziaWG production

`playbooks/amneziawg.yml` prepares files, the dedicated bridge and unit definitions
without enabling/starting services, loading the guard or changing Tailscale. It is
not in `site.yml`. Do not run it against OVH, even with `--check`, without separate
preparation approval. Existing consumers load the shared filter on their next
start too; coordinate its reviewed preparation with the Warpgate procedure.

The pinned amd64 image bundles `awg v3.1.20260812`; its old daemon banner is not
protocol evidence. The tested startup explicitly runs `amneziawg-go -f`, waits
for UAPI, applies `awg setconf` with `awg-quick strip`, sets IPv4/MTU/NAT, and waits
for the daemon. Do not use `awg-quick up` (kernel selection). Root has only
`NET_ADMIN` and `/dev/net/tun`; `/run` and `/tmp` are writable. Persistent config:
`/opt/bedrin-infra/amneziawg/awg0.conf`, root:root 0600. Docker restart is `no`;
systemd loads/checks the shared guard's AWG chain before Compose. Health checks
indicate readiness, not network acceptance.

Bridge `br-awg-out` is `172.30.254.16/29`, gateway `.17`, container `.18`.
Clients `10.203.60.2–254` use server `.1`. Container MASQUERADE changes client
sources to `.18` before the host guard; Docker then changes them to OVH's public
or Tailscale address. The guard permits public IPv4 via `ens3`, tower TCP3389,
Plex TCP32000, and JetKVM TCP80/443 plus UDP to that single destination. It denies
other home/tailnet/Docker/host access and IPv6. Conntracked replies/related ICMP
are retained. UDP `57.131.201.160:585` is published by the existing
`compose.override.yml`; retain that override on every Compose operation.

Current approved home access follows the existing shared guard and Tailscale
grants. Do not change either as part of onboarding or peer enrollment.

Initial SOPS peers follow the existing device labels: `iphone` (`.2`) and
`android` (`.3`); Mother/Father use `.4`/`.5`, with independent keys and per-peer
PSKs; `vera-ipad` uses `.6` with separate credentials. Export ordinary `.conf`
files on the Mac, without SSH or OVH fact gathering:

```bash
export SOPS_AGE_KEY_FILE="$HOME/Library/Application Support/sops/age/keys.txt"
ansible-playbook -i inventory/hosts.yml playbooks/amneziawg.yml --tags profiles
```

Profiles are 0600 under `~/Library/Application Support/bedrin-infra/amneziawg/profiles`
(directory 0700), outside Git. Import with a current 3.1-capable official iOS
client. New exports use MTU 1280, required for the client IPv6 address on Android,
public DNS through the tunnel and full IPv4 routing. Server interface `awg0`,
startup and health check also use 1280. Docker/host/Tailscale MTUs are unchanged.
An IPv6 ULA plus `::/0` requests IPv6 capture; the server disables IPv6 and the
guard drops it. **Real-device IPv6/DNS leak prevention is not yet verified.**
Keep full-tunnel mode; test iOS imports, roaming, leak behavior and home services
before family use. `DisableCookies=on` follows the tested profile and trades away
userspace cookie/rate-limit protection. No DPI-blocking guarantee is implied.

For another device, choose a new name/address and generate its credentials with
the same upstream tools, never in the repository or in terminal output:

```bash
umask 077
KEY_DIR="$HOME/Library/Application Support/bedrin-infra/amneziawg/new-device"
mkdir -m 700 "$KEY_DIR"
AWG_IMAGE="$(docker compose -f apps/amneziawg/compose.yml config --format json | jq -r '.services.amneziawg.image')"
docker run --rm --platform linux/amd64 --network none --cap-drop ALL \
  --user "$(id -u):$(id -g)" -v "$KEY_DIR:/keys" --entrypoint /bin/bash "$AWG_IMAGE" -ec \
  'umask 077; awg genkey > /keys/private; awg pubkey < /keys/private > /keys/public; awg genpsk > /keys/psk'
SOPS_EDITOR='code --wait' sops edit secrets/amneziawg.sops.yml
```

Add `name`, `address`, `private_key`, `public_key`, `preshared_key` under
`amneziawg_clients`, then re-export profiles. Server/header keys stay unchanged.
For revocation remove that peer from SOPS, prepare the updated server file in an
approved window and restart **only AWG**; recheck after restart. If immediate
revocation is approved, upstream `awg set awg0 peer PUBLIC_KEY remove` removes it
in memory first; persist the SOPS/config change so it cannot return on restart.
Delete the revoked local profile separately. Never log `awg showconf`, `dump`,
header-protection/private/PSK fields or QR contents. No API/controller is needed.

For an approved peer/MTU update, back up the full current configuration, validate
with the pinned upstream tools, and compare every existing peer/server parameter.
Update only AWG files; preserve `compose.override.yml` and all external networks.
A changed Compose health check requires recreating only the AWG service. Do not
run the preparation playbook’s shared-firewall block for routine peer updates.
Existing units attach to Compose: a direct child-container restart can exit the
unit and trigger its cleanup. For AWG-only maintenance, use a temporary runtime
systemd drop-in clearing `ExecStartPre` while retaining Compose validation;
restart only AWG, then remove the drop-in and daemon-reload. This avoids reloading
the shared guard. Never leave the maintenance override installed.
Rollback: restore the backed-up AWG files and recreate only AWG with the same
base/override pair. Do not load or replace the shared guard or change Tailscale.

## Current production

OVH `apps-ovh` / `57.131.201.160`, Ubuntu 26.04 amd64:

| Service | Configuration | Persistent data / unit |
| --- | --- | --- |
| WordPress/MySQL/Caddy | `/opt/bedrin-infra/wordpress-production` | `/var/lib/bedrin-infra/wordpress-production`; `bedrin-wordpress-production` |
| Sniffy | `/opt/bedrin-infra/sniffy` | Synthetic in-memory DB; `bedrin-sniffy` |
| Warpgate | `/opt/bedrin-infra/warpgate` | `/var/lib/bedrin-infra/warpgate`; `bedrin-warpgate` |
| AmneziaWG | `/opt/bedrin-infra/amneziawg` (base + public override) | `bedrin-amneziawg`; MTU 1280 |
| Connect | `/opt/bedrin-infra/wordpress-production/connect-*` | `/var/lib/bedrin-infra/connect`; existing Caddy |
| Shared guard | `/opt/bedrin-infra/network/filter.nft` | `bedrin-ovh-network` |

WordPress 7.1.3 / PHP 8.3.35 / MySQL 8.4.11, release `20261015-media02`;
Sniffy 3.1.14; Caddy 2.11.7; Warpgate 0.29.2. Digests are pinned in Compose.
One public Caddy serves blog apex/www, `demo.sniffy.io` and `console.kudyablik.eu`.
Warpgate has no published/native protocol ports; use **https://console.kudyablik.eu/@warpgate**.
WordPress/MySQL/Sniffy cannot join its proxy bridge or read its data/secrets.
Application logs use `json-file`, 10m × three files. No extra backup service.
Warpgate is running but **boot-disabled**; enablement and reboot need separate approval.

## Prepare and deploy

From the Mac repository:

```bash
export SOPS_AGE_KEY_FILE="$HOME/Library/Application Support/sops/age/keys.txt"
ARTIFACTS="$HOME/Library/Mobile Documents/com~apple~CloudDocs/Binaries/Backups/wordpress-production-20261015"
ansible-playbook -i inventory/hosts.yml playbooks/wordpress-production.yml \
  --limit apps-ovh -e "@$ARTIFACTS/production-vars.json" --check
ansible-playbook -i inventory/hosts.yml playbooks/warpgate.yml --limit apps-ovh --check
ansible-playbook -i inventory/hosts.yml playbooks/sniffy.yml --limit apps-ovh --check
```

After reviewing, repeat the selected command without `--check`. Check mode still
contacts OVH. `inventory/group_vars/ovh.yml` supplies the normal public hostname,
port and Caddy integration; no activation flags are needed. Private recovery
requires explicit overrides as described in DR. Application playbooks are separate
from `site.yml`; Netcup/Cherry provisioning is unchanged.

WordPress/Warpgate playbooks prepare files/networks/units without restarting apps.
Sniffy's playbook starts/enables its unit and applies changed Compose configuration.
An unchanged preparation requires no restart. `production-vars.json` supplies
release paths/ID/hash, ACME email and enabled mail/cron; update its archive path on
a different Mac. Never reuse a release ID for different code.

SOPS secrets are `secrets/wordpress-production.sops.yml` and `secrets/warpgate.sops.yml`:

```bash
SOPS_EDITOR="code --wait" sops edit secrets/wordpress-production.sops.yml
```

Decryption stays on the Mac; never copy its age identity to a server. Existing
MySQL passwords and Warpgate encryption-key changes require coordinated rotation.
Resend reads a protected file through its supported API-key filter, not a DB copy.
After rotating Resend, prepare/recreate only WordPress, verify, then revoke the old key.

## Caddy and the shared proxy network

Both preparation playbooks idempotently ensure `bedrin-warpgate_proxy` exists:
internal bridge `br-rescue-proxy`, `172.30.254.0/29`, gateway `.1`, Warpgate `.2`,
Caddy `.3`, IPv6 off. Unexpected existing settings fail rather than replace it.
Both Compose projects treat it as external; stopping/removing Warpgate cannot
remove the bridge. Docker persists it across daemon/host restarts. On a fresh
host, run WordPress preparation before starting Caddy; Warpgate need not exist.
If someone deletes an unused bridge, rerun preparation before recreating Caddy.

`apps/warpgate/upstream.crt` is the accepted **public** TLS trust pin, independent
of Warpgate's availability. The playbook copies it to Caddy; no private key is
shared. An absent/unhealthy Warpgate yields a console-only 502, not a blog/demo
startup failure. Sniffy's external network must also exist (DR covers recovery).

Caddy imports the unchanged blog/demo routes and uses `tls_trust_pool file` plus
`tls_server_name warpgate.local`. Never bypass verification. If the upstream
certificate is replaced, independently verify and update the public pin first.
No `trusted_proxies`: Caddy replaces client XFF, fixes forwarded host/proto and
removes Forwarded/X-Real-IP. The guard blocks direct backend access except trusted
root/`bedrin` recovery. WebSockets use Caddy's normal reverse proxy.

After preparation, in an OVH root shell validate without touching live certificate data:

```bash
P=/opt/bedrin-infra/wordpress-production
docker compose --project-directory "$P" --env-file "$P/production.env" config --quiet
docker run --rm --pull=never --network none --read-only --tmpfs /data --tmpfs /config \
  --env-file "$P/production.env" \
  -v "$P/warpgate.Caddyfile:/etc/caddy/Caddyfile:ro" \
  -v "$P/Caddyfile:/etc/caddy/wordpress.Caddyfile:ro" \
  -v "$P/warpgate.crt:/etc/caddy/warpgate.crt:ro" --entrypoint caddy \
  caddy:2.11.7-alpine@sha256:d8542f48d34a9cf4e4c11a478865229840e87e4c96ea3f439101f31a5d35f75f \
  validate --config /etc/caddy/Caddyfile --adapter caddyfile
# Then recreate ONLY Caddy; retain /var/lib/bedrin-infra/wordpress-production/caddy.
docker compose --project-directory "$P" --env-file "$P/production.env" up -d --no-deps --pull never caddy
```

Validation is isolated from live networks and certificate data. For verified
offline recovery use the preserved `bedrin-dr:caddy-2.11.7` alias instead.
Never use `compose down` to update the shared proxy.

## Status, logs and safe restarts

On OVH:

```bash
sudo systemctl status bedrin-wordpress-production bedrin-sniffy bedrin-warpgate bedrin-ovh-network tailscaled --no-pager
sudo docker ps
sudo journalctl -u bedrin-warpgate -u bedrin-ovh-network -n 50 --no-pager
sudo docker logs --tail 50 bedrin-wordpress-production-caddy-1
sudo docker logs --tail 50 bedrin-wordpress-production-wordpress-1
free -m; df -h /
curl -fsS -o /dev/null https://zmirnofa.me/
curl -fsS -o /dev/null https://demo.sniffy.io/owners/1
curl -fsS -o /dev/null https://console.kudyablik.eu/@warpgate
```

Do not dump Docker environments, keys, SQLite credential columns or browser tokens.
For approved WordPress file/release changes, bind mounts need recreation, not just restart:

```bash
sudo docker compose --project-directory /opt/bedrin-infra/wordpress-production \
  --env-file /opt/bedrin-infra/wordpress-production/production.env \
  up -d --no-deps --force-recreate wordpress
sudo systemctl restart bedrin-sniffy       # resets synthetic demo edits
sudo systemctl restart bedrin-warpgate     # reloads/checks guard before starting
```

Use `systemctl stop/start bedrin-warpgate` for Warpgate-only shutdown/start;
`disable --now` also prevents boot startup. This does not stop Tailscale or remove
the guard/shared networks. Do not restart the entire WordPress unit for a proxy
change: its stop affects blog, DB and Caddy. Preserve volumes, images and releases.

## Tailscale and host guard

Host Tailscale uses only `tag:rescue-console` (currently `100.89.227.22`), normal
netfilter integration, stateful filtering **off**, no accepted DNS/subnet routes,
exit node or Tailscale SSH. `playbooks/tailscale.yml --limit apps-ovh` installs
without authenticating; manual authentication/recovery is in DR.

The shared `inet bedrin_rescue` INPUT/FORWARD/OUTPUT hooks run at priority -10,
before normal Docker/Tailscale rules. They preserve replies, allow Warpgate
`.10` on `br-rescue-out` → tower `100.78.42.51:3389/TCP`, then drop other forwarding
into `tailscale0`. They isolate rescue bridges, allow `.2` → gateway `.1:22`, and
limit host-originated backend access to root/`bedrin`. Tailnet grants see the OVH
host identity, not individual containers; trusted host/Docker admins remain privileged.

```bash
sudo nft -a list table inet bedrin_rescue
sudo systemctl show -p Requires -p After bedrin-warpgate tailscaled
# After reviewed preparation, atomically apply the prepared policy:
sudo systemctl reload bedrin-ovh-network
```

Guard persistence is independent of Warpgate: its enabled oneshot has no teardown;
Warpgate/Tailscale require it, and Warpgate loads/checks it before every start.
Docker restart policy for Warpgate is `no`. Never enable the obsolete
`bedrin-warpgate-filter` loader. Startup gating is not detection of root deleting
rules. Full teardown requires checking/stopping **all** consumers, including any
future AmneziaWG, before disabling Tailscale/guard or deleting only this table.
Never flush global rules, change firewall backends or restart Docker to apply it.
On isolation failure, restore `tailscale set --stateful-filtering=true`, preserve
the guard, verify production and stop. Existing conntracked flows may survive.

## Targets and access

Keep password + mandatory TOTP, recordings off and the accepted session/RDP
settings in [SECURITY.md](apps/warpgate/SECURITY.md). Manage targets through the
private/public authenticated UI; never create convenience API tokens or edit SQL.
Assign only the owner's admin access role. Target secrets stay encrypted using
the existing SOPS-managed Warpgate key; do not export them.

- `bedrin-tower`: `100.78.42.51:3389`, TLS 1.2/NLA, certificate verification off
  by owner decision; interactive logon on. Enter Windows credentials only in UI.
- `OVH Rescue`: `rescue@172.30.254.1:22`, select the non-default `OVH rescue`
  Ed25519 client key. Its source-restricted authorized key permits PTY, no
  forwarding. No Docker groups/NOPASSWD sudo; owner chooses the Unix sudo password
  using `ssh -t bedrin@57.131.201.160 'sudo passwd rescue'`. Personal `bedrin` stays unchanged.
  Independently verify/pin host fingerprint
  `SHA256:YEIOnHaA4e4YdOx0qbpy0krjTxDz2twrP3dKsXj/1/k`.
- New target: approve identity/privilege model, then add only the necessary host
  guard permission **and** narrow tailnet grant. Never add a broader OVH tag or
  grant to bypass filtering. Approve key distribution separately. Use the
  `--tags rescue -e warpgate_rescue_public_key_file=/absolute/public-key-file`
  task on `playbooks/warpgate.yml` only for approved account recreation.

Private recovery tunnel (self-signed backend certificate warning is expected):

```bash
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18445:172.30.254.2:8888 bedrin@57.131.201.160
```

Use https://localhost:18445/@warpgate; normal operation uses public HTTPS.

## Rollback and application constraints

Preserve previous config/release vars before updates. Roll back WordPress by
preparing the previous immutable release and recreating only WordPress; reconcile
newer data before any SQL rollback. Theme 1.0.1 keeps its patch; seven MetaSlider
sliders, custom CSS/JS, licensed sharing assets and corrected Resend code belong
to the release. Never uninstall Scripts n Styles or replace Yosemite Lite silently.
Newsletter/tracking protections remain; production sharing, content embeds and
Disqus are enabled. Mail sender is `WordPress <wordpress@zmirnofa.me>`; test only
the owner, never reset/email Olga. Approved visitor cron is on, automatic code
updates/install/editor are off; only uploads are writable. The WordPress HTTP
allowlist is not a packet firewall. Sniffy has no persistent business data.
Known deferred content issues: 23 missing Flickr photos (Olga will replace them)
and Sniffy's Wikipedia 403 example. Recovery preserves the separate recovered GIF.

Caddy rollback restores previous wrapper/Compose/production.env and recreates
only Caddy, retaining `/data`. For a return to private Warpgate, restore its private
configuration/restart it **before** relaxing the host OUTPUT gate. The verified
activation rollback is `/var/lib/bedrin-infra/rollback/warpgate-public-20261016/`:
check `SHA256SUMS`; extract only selected files from `configuration.tar`. It predates
public mode; do not overwrite current app data. Detailed restoration is in DR.

DigitalOcean retirement is owner-managed separately. Preserve Droplet `53782542`
(`bedrin.me`, `178.62.36.139`), all DNS zones and `sniffy-static-website` App Platform.
Mail `admin@bedrin.me` has moved to iCloud+; do not undo email-verification DNS.
Legacy archive requirements and recovery locations remain in DR.
