# Operations

Run live commands only in an approved maintenance window. Use
[README](README.md) for host bootstrap/VPNs and [disaster recovery](DISASTER_RECOVERY.md)
for data restoration. Never prune Docker volumes or overwrite initialized secrets.

## Current production

OVH `apps-ovh` / `57.131.201.160`, Ubuntu 26.04 amd64:

| Service | Configuration | Persistent data / unit |
| --- | --- | --- |
| WordPress/MySQL/Caddy | `/opt/bedrin-infra/wordpress-production` | `/var/lib/bedrin-infra/wordpress-production`; `bedrin-wordpress-production` |
| Sniffy | `/opt/bedrin-infra/sniffy` | Synthetic in-memory DB; `bedrin-sniffy` |
| Warpgate | `/opt/bedrin-infra/warpgate` | `/var/lib/bedrin-infra/warpgate`; `bedrin-warpgate` |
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
