# Application operations

WordPress and Sniffy are live on OVH `57.131.201.160` (`apps-ovh`). No live
commands in this guide are permission to deploy, restart, change DNS or delete.
Use [DISASTER_RECOVERY.md](DISASTER_RECOVERY.md) for backups/rebuilds and
[README.md](README.md) for the shared bootstrap and VPN instructions.

## Production layout

| Service | Repository source | Host configuration / data |
| --- | --- | --- |
| WordPress + MySQL + shared Caddy | `apps/wordpress/`, `playbooks/wordpress-production.yml` | `/opt/bedrin-infra/wordpress-production`, `/var/lib/bedrin-infra/wordpress-production` |
| Sniffy | `apps/sniffy/compose.yml`, `playbooks/sniffy.yml` | `/opt/bedrin-infra/sniffy`; no persistent application data |

WordPress 7.1.3 / PHP 8.3.35 / MySQL 8.4.11 / Caddy 2.11.7; accepted release
`20261015-media02`. Runtime digests are in Compose; release identity and build
inputs are in `apps/wordpress/release.yml`. Code is read-only and root-owned;
only uploads are writable to WordPress (33:33); MySQL uses 999:999. No dashboard
code edits/installations, automatic file updates, public DB or Docker socket.
Bounded Compose logs: `json-file`, 10m × three files. No UFW, daemon logging
customization, journald policy, backup daemon or additional orchestration.

Public Caddy serves blog apex/www and demo. Its database-free networks are the
production application/front networks plus external `bedrin-sniffy_demo`.
Sniffy never joins WordPress or DB networks and has no credentials. Its exact
3.1.14 image is pinned; memory limit 512 MiB, Java heap 256 MiB, read-only root,
nonroot UID, diagnostic endpoints disabled/denied. Direct HTTP binds only
127.0.0.1:18085. HSQLDB is `mem:xdb`: restart intentionally resets synthetic edits.
The Wikipedia example's blocked Java User-Agent/403 handling is a known deferred
application defect. No migration code change is hidden in this consolidation.

## Check or apply one application

Controller commands, from the repository on the Mac:

```bash
export SOPS_AGE_KEY_FILE="$HOME/Library/Application Support/sops/age/keys.txt"
ARTIFACTS="$HOME/Library/Mobile Documents/com~apple~CloudDocs/Binaries/Backups/wordpress-production-20261015"
ansible-playbook -i inventory/hosts.yml playbooks/wordpress-production.yml \
  --limit apps-ovh -e "@$ARTIFACTS/production-vars.json" \
  -e '{"warpgate_public_enabled":true}' --check
# Only after approval/review, repeat without --check.
ansible-playbook -i inventory/hosts.yml playbooks/sniffy.yml --limit apps-ovh --check
# Only after approval, repeat without --check to apply Sniffy.
```

The WordPress playbook prepares files/releases/unit, not data or service startup.
It refuses mismatched archive hashes or changed contents under an existing ID,
and refuses database-password file changes without coordinated SQL rotation.
Sniffy's playbook manages only its service and applies changed Compose configuration.
Neither is part of `site.yml`. Host/VPN provisioning is unchanged.

`production-vars.json` contains only nonsecret paths/release/contact/enable flags.
On another Mac, regenerate its archive path as described in DR. Secrets are only
`secrets/wordpress-production.sops.yml`; use the existing Mac age identity:

```bash
SOPS_EDITOR="code --wait" sops edit secrets/wordpress-production.sops.yml
```

The age private key never goes to OVH. Application/root passwords and salts are
separate; do not overwrite initialized MySQL credentials with the example.
Ansible decrypts locally with `no_log`/`diff: false` and protected deployed files.
Atomic file replacement can leave a running bind mount on its old inode. For an
approved WordPress config/release change, recreate only WordPress on OVH:

```bash
sudo -n docker compose --project-directory /opt/bedrin-infra/wordpress-production \
  --env-file /opt/bedrin-infra/wordpress-production/production.env \
  up -d --no-deps --force-recreate wordpress
```

Use the equivalent `caddy` target only for its approved policy change; preserve
certificate data. An unchanged preparation rerun does not require any restart.
Rollback selects the previous immutable release vars and recreates that service.
Preserve/reconcile new writes before any data restore or traffic rollback.

Read-only status after separately approved server access:

```bash
ssh bedrin@57.131.201.160 'sudo -n systemctl status bedrin-wordpress-production bedrin-sniffy --no-pager; sudo -n docker ps; free -m; df -h /'
curl -fsS -o /dev/null https://zmirnofa.me/
curl -fsS -o /dev/null https://www.zmirnofa.me/
curl -fsS -o /dev/null https://demo.sniffy.io/owners/1
```

## Rescue console

Public activation on 2026-10-16: **https://console.kudyablik.eu/@warpgate** has a
trusted Let's Encrypt certificate and HTTP→HTTPS redirects. Only existing Caddy
was recreated; WordPress/MySQL/Sniffy IDs, start times and restart counts remain
unchanged. The root URL redirects HTML browsers to login; API-style requests to
root return 401. On 2026-10-16 the owner accepted iPhone/mobile-internet HTTPS,
password + TOTP, SSH, browser RDP/input/resizing, disconnect and logout. This
confirms authenticated public WebSocket operation without automated use of
their credentials. Warpgate remains boot-disabled; no reboot was performed.
The private SSH tunnel is still a recovery path.

Live backend-denial checks passed from WordPress, MySQL, Sniffy and an
unprivileged host UID. Only Caddy `.3` and Warpgate `.2` occupy the proxy bridge.
A forged-header request logged the real Mac public peer, independently matched
against an incoming TCP SYN; fake XFF/Forwarded/X-Real-IP values were ignored.
Public admin/target APIs reject unauthenticated requests. Auth/target settings
match the pre-restart snapshot; no recordings or API tokens were created.
Rollback configuration and checksum are on OVH under
`/var/lib/bedrin-infra/rollback/warpgate-public-20261016/` with a verified Mac copy
under `~/Library/Application Support/bedrin-infra/warpgate-public-20261016/`.
The recreation sequence below remains approval-gated; it is not boot approval.

Source: `apps/warpgate/compose.yml`, `playbooks/warpgate.yml` and
`playbooks/files/bedrin-warpgate.service` and `bedrin-ovh-network.service`.
Warpgate **0.29.2** uses the tested
multi-architecture digest. One nonroot container, SQLite under `/data`, 512 MiB,
one CPU, read-only root filesystem and 10m × three JSON logs. Host paths will be
`/opt/bedrin-infra/warpgate` and `/var/lib/bedrin-infra/warpgate`; no Docker socket,
Tailscale state/socket, host networking or privileged capabilities are mounted.
The preparation playbook neither initializes SQLite nor enables/starts units.
Docker restart is **no**; systemd supervises foreground Compose and reloads the
scoped filter before every application start. TLS files from interactive setup
must exist first. Leave the application unit disabled until MFA acceptance.

2026-10-16 checkpoint: official amd64 Warpgate image reports **v0.29.2**;
guard active/enabled; application running/healthy after manual setup, with
boot startup still disabled pending separate approval. Private password/TOTP
login was accepted by the owner.
Tailscale **1.104.1** is active/enabled and manually authenticated as
**100.89.227.22**, with only **tag:rescue-console**. DNS/route acceptance,
Tailscale SSH, advertised routes and exit-node use are off. After approved
Checkpoint 2B, stateful filtering is **off on OVH only**, netfilter remains on,
and the shared guard provides service isolation. The owner saved the single
rescue grant to tower TCP3389; tag ownership and all other grants are unchanged.
Production IDs, start times, restart counts and Caddy configuration were unchanged;
WordPress/Sniffy trusted HTTPS checks passed after installation and restart testing.
Read-only inspection confirms global MFA **Require**, one enrolled OTP credential,
and an explicit admin HTTP policy requiring **password + OTP**. Login protection
is enabled and master recording disabled (zero recordings).
SCP/keyboard recording flags remain on behind the disabled master switch;
analytics is Undecided (not opted in). Deliberate graceful container stop verified
automatic systemd recovery: systemd restart count incremented, Docker's stayed
zero, the same container ID returned healthy, and filter loading/checking passed
before application startup. No host reboot or Docker daemon restart was used.
Boot startup and public activation still require separate approval.
Warpgate listens only on `172.30.254.2:8888`, with verified upstream TLS and no
published ports. Before Checkpoint 2B, `ts-forward` contained
`-o tailscale0 -m conntrack ! --ctstate RELATED,ESTABLISHED -j DROP` before
Docker forwarding/NAT could admit a new rescue connection. This was a blocking
rule-path finding, not a failed live target probe. Checkpoint 2B resolved that
conflict using the approved Tailscale preference, after installing/verifying
the restrictive shared guard. No Docker/NAT workaround was introduced.

**Networking and identity boundaries:**

- Dedicated internal `bedrin-warpgate_proxy` / `br-rescue-proxy`: only Warpgate
  and, after approval, existing Caddy. Warpgate listens only on this bridge IP.
  Dedicated `bedrin-warpgate_egress` / `br-rescue-out`: Warpgate only. No ports
  are published. Allocations checked against OVH routes in Phase B:
  proxy `172.30.254.0/29`, gateway `.1`, Warpgate `.2` (future Caddy `.3`);
  egress `172.30.254.8/29`, gateway `.9`, Warpgate `.10`.
  Do not accept subnet routes without reviewing these allocations again.
- RDP path: container → egress bridge → host forwarding/NAT → `tailscale0` →
  tower. Checkpoint 2B captured source `172.30.254.10` on `br-rescue-out`, normal
  Docker MASQUERADE to `100.89.227.22` on `tailscale0`, and tower's SYN-ACK back
  to that OVH address. Tailscale evaluates **OVH's tag**, not a container identity.
  Other containers/host processes inherit the same access if allowed to reach
  `tailscale0`; forwarding rules isolate containers, not trusted host processes.
- `playbooks/templates/ovh-network.nft.j2` is the shared host guard. It manages
  only `inet bedrin_rescue`, retaining the existing name for atomic replacement.
  INPUT/FORWARD hook priority **-10** runs before Docker/Tailscale's priority 0.
  RETURN permits evaluation by later chains; their DROP still wins. FORWARD order:
  replies to incoming tailnet connections; Warpgate `.10` on `br-rescue-out` to
  tower `100.78.42.51:3389/TCP` (and related ICMP errors); **drop every other
  forwarded packet into tailscale0**, including other bridges, physical ingress,
  IPv6 and established original-direction flows. Then isolate rescue bridges
  from other networks, allowing only replies to the approved egress flow.
  OVH SSH at `.1:22` is reachable only from the rescue proxy address `.2` on
  that bridge. Other applications cannot route to backend `.2:8888`.
  Host-originated access remains available for the private tunnel, with forwarded
  headers ignored. Public activation requires further Caddy-only access checks.
  Host-originated OUTPUT is unchanged: this is a container/forwarding boundary,
  not isolation from host administrators. Other Docker bridges cannot use host
  services via its Tailscale addresses; existing public host SSH stays unchanged.
  Same-proxy traffic relies on restricted bridge membership when bridge netfilter
  is off. Do not attach other containers to either rescue bridge.
  The shared oneshot unit retains rules when stopped and loads them before
  Tailscale. Warpgate requires it and reloads the file before **every** start;
  Docker restart remains `no`. Reload is atomic; a rejected transaction leaves
  the prior rules intact. Neither unit stop nor Docker restart clears this table.
  Existing global policies, NAT and Docker/Tailscale tables remain untouched.
  Tailscale's stateful NEW-traffic DROP was removed in approved Checkpoint 2B.
  The shared guard must remain installed/active while that preference is off.
  Keep Docker firewall
  management and Tailscale netfilter integration on. Root/Docker administrators
  remain trusted. A filtering/production failure requires immediate rollback.
  No future AmneziaWG permissions exist. They require validation of its actual
  bridge/tunnel/NAT paths and a separate review; both services would share OVH's
  tailnet identity, so grants alone cannot distinguish them.
- Local `tailscale.json` permits all personal-member traffic; tagged nodes do
  not inherit user identity. `tag:vpn-entry` has broader ASUS/JetKVM/RDP access:
  assign OVH **only `tag:rescue-console`**. `original-tailscala.json` contains an
  allow-all grant and must never be installed as the rescue policy. Grants are
  additive: a narrow rule cannot cancel an overlapping broad allow. The live
  policy was confirmed by the owner to match `tailscale.json` in Phase B.
  Rescue tag ownership and the single access grant were separately approved
  and saved manually by the owner. The local policy mirrors them; the grant is
  only `{src:["tag:rescue-console"],dst:["100.78.42.51"],ip:["tcp:3389"]}`;
  no other grant or ownership changed. See [Tailscale's Docker warning](https://tailscale.com/docs/reference/messages/client/docker-stateful-filtering)
  and [Docker bridge behavior](https://docs.docker.com/engine/network/drivers/bridge/).

**Caddy/TLS:** the base blog/Sniffy Caddyfile is unchanged. Public integration joins
only Caddy to the proxy bridge, mounts a verified copy of Warpgate's **public**
setup-generated certificate and trusts that certificate with `tls_trust_pool
file`, using `tls_server_name warpgate.local` (a setup certificate SAN). No TLS
verification bypass or plaintext upstream. No private TLS key goes to Caddy.
`apps/warpgate/public.Caddyfile` imports the unchanged blog/Sniffy Caddyfile;
`public-compose.yml` attaches only existing Caddy at `.3`. WebSockets are native
to Caddy's reverse proxy. No `trusted_proxies` is configured: Caddy replaces
untrusted incoming X-Forwarded-For with its actual peer, fixes host/proto, and
removes Forwarded/X-Real-IP. Local fixtures passed header spoofing, WebSocket
upgrade, existing routes and upstream TLS hostname rejection.
Private mode ignores forwarded headers. The opt-in boolean
`warpgate_public_enabled` enables their trust and a same-table OUTPUT gate:
only root and the existing trusted `bedrin` UID retain host-originated backend
access for recovery; other host users are dropped. Existing forwarding rules
block other application networks. Both public-mode gates are deployed and tested
on OVH. Revalidate them before any Caddy/Warpgate recovery. Trusted host/Docker
administrators can still impersonate clients. Never attach another container
to the proxy bridge or configure unreviewed trusted proxies.

**Secrets and initialization:** the fresh 32-byte key already exists encrypted
in `secrets/warpgate.sops.yml`, using the existing age recipient. Ansible decrypts
on the Mac with `no_log`/`diff: false`; existing key changes are refused pending
coordinated rotation. A Compose secret is read by a short entrypoint into the
process environment; neither Compose YAML nor `compose config` contains its
value. Never dump the process environment or inspect secret files. Root/Docker
administrators can still read process secrets. `--skip-securing-files` is used
because Ansible owns the read-only configuration; data is UID 1000, mode 0700,
and configuration/key files are root:1000, mode 0440. Reapplying preparation
does not change running containers or reset database settings.

After file/filter installation, use official interactive setup with a separate
`--config /data/initial-setup.yaml`; the normal read-only `/etc/warpgate.yaml`
must remain managed by Ansible. Setup writes the same `/data/db` and TLS files.
Private defaults are external host `localhost` and port `18445`; forward Mac
18445 to the proxy IP:8888. Public values `console.kudyablik.eu:443` require
separate approval and a Warpgate-only restart. On OVH, in your own interactive
terminal (password stays out of arguments/logs):

```bash
sudo -i
cd /opt/bedrin-infra/warpgate
docker compose --env-file compose.env run --rm warpgate --config /data/initial-setup.yaml setup
systemctl start bedrin-warpgate.service
```

The generated setup YAML is never used to run the service; managed listener
configuration keeps every native protocol disabled. Do not repeat setup on an
existing database. From the Mac, use a currently unused local port:

```bash
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18445:172.30.254.2:8888 bedrin@57.131.201.160
```

Open **https://localhost:18445/**; the setup-generated self-signed certificate
causes a browser warning. Port 18444 belongs to the preserved local PoC.
Never copy PoC data or credentials to OVH.
You choose a fresh password and select **no session recording**. Before enabling
the systemd unit or attaching public Caddy, verify in the private admin UI:
global MFA **Require**, your manually enrolled TOTP, and an explicit HTTP auth
policy requiring **both Password and OTP** (`Any credential` off); browser clients enabled,
recordings off, analytics off, login protection on and the accepted idle timeout.
These are **SQLite settings**, not listener YAML;
the preparation playbook does not claim to have configured them. Managed YAML
disables native SSH/RDP/VNC/database/Kubernetes listeners; browser SSH/RDP are
independent. No PoC database, passwords, OTP seeds or targets are copied.

**Host Tailscale and SSH:** the existing `playbooks/tailscale.yml` now also
selects `ovh`; no tasks or existing VPN settings changed. After separate install
and policy approval, run it with `--limit apps-ovh`; it manages `tailscaled`
through systemd but does not log in. You authenticate manually, with only the
rescue tag, DNS/route acceptance off, no advertised routes/exit node and no
Tailscale SSH. Verify approved and denied connections from the actual bridge,
and denied connections from other OVH app bridges, before configuring RDP.
Do not run `tailscale up` until the rescue tag ownership is approved. Keep
`--stateful-filtering=true` on fresh recovery until the shared guard, narrow grant
and isolation checks pass. OVH now uses the approved false setting; always keep
`--netfilter-mode=on`. Authentication URLs,
passwords, seeds and tokens must stay in your own terminal/browser.

Proposed OVH target: separate regular **`rescue`** account, dedicated restricted
Warpgate public key, PTY allowed, agent/port/X11 forwarding disabled. No Docker,
application-data or passwordless-sudo membership. Deliberate elevation would use
password-required sudo with a separate Unix password entered by you inside the
terminal, never saved in Warpgate; approve its scope before creating the account.
Keep `bedrin`, personal keys and existing SSH policy unchanged. Netcup/Cherry
target accounts/keys and all real RDP access require their own approval.

Phase C local-network probes confirmed `.2 -> .1:22` with packet capture and
matching counters. Denied probes confirmed rescue egress cannot reach host SSH
or production MySQL, and WordPress/Sniffy cannot reach `.2:8888`. The temporary
probe container was removed. Missing filter configuration prevented service
startup; filter stop/reload retained/restored its rules without Docker restart.
Manual setup/MFA and private application restart tests passed. Subsequent
Checkpoint 2B validated TCP-only tower forwarding/NAT. RDP authentication,
Windows credentials, browser sessions and real SSH targets remain unapproved.

**Checkpoint 2A completed, 2026-10-16:** `bedrin-ovh-network.service` is enabled
and active; `bedrin-warpgate-filter.service` is disabled/inactive with no remaining
consumers. Warpgate and Tailscale require the shared guard. Warpgate remains
running but boot-disabled. During 2A, neither it, Tailscale nor production was
restarted; stateful filtering stayed enabled and grants unchanged. The subsequent
2B preference change and Warpgate-only restart are recorded below.
The old unit's `Before=` still contributes harmless ordering edges while its
file is preserved; it is no longer a RequiredBy/WantedBy dependency or boot loader.

Live checks: 11 TCP denials, one UDP denial and the permitted private gateway
SSH path passed. Probe processes entered existing container network namespaces;
no application configuration or extra container was needed. Targets were OVH
services and Tailscale's local virtual endpoint `100.100.100.100` on unused high
ports, never tower/other peers. The shared tailscale0 DROP counted seven packets,
with zero matching egress packets captured. The conntrack reply exception stayed
at zero during denials, then counted 39 reply packets for a successful Mac → OVH
HTTPS request over Tailscale. It admits tracked reply-direction traffic, not new
outgoing sessions. Private tunnel UI and trusted public HTTPS passed. Production
IDs/start times/restarts, Caddy hashes and all iptables/ip6tables rules/policies
were unchanged (traffic counters excluded). IPv6/unknown-interface denials were
tested locally in Checkpoint 1; no new live interfaces/routes were introduced.

Rollback files and checksum manifest are root-only on OVH:
`/var/lib/bedrin-infra/rollback/ovh-network-20261016T093013Z/`.
`configuration.tar` preserves the previous units/drop-in and Warpgate config;
the previous guard, full ruleset and iptables snapshots are also preserved.

**Checkpoint 2B completed, 2026-10-16:** the owner approved/saved the one TCP3389
grant above. With the unchanged shared guard active, OVH alone was set to
`--stateful-filtering=false`; netfilter remains on, only `tag:rescue-console`
is assigned, and normal tailnet ACL enforcement remains enabled. No Tailscale
or Docker restart, reboot, target credentials or Windows authentication occurred.

TCP from the actual Warpgate container connected, with zero application payload.
Socket state, pre/post-NAT packet headers, the Docker MASQUERADE counter and the
guard's conntrack-established return counter confirmed the path. Initial guard
counters: RDP allow 0→3, return 0→2, tailnet DROP 7→22. Twelve TCP denials plus
UDP passed: other app bridges→tower, Warpgate→tower:22/unapproved virtual endpoint,
and app/database/backend isolation. The denied-flow capture on tailscale0 was
empty. IPv6 requests were unroutable with Docker IPv6 disabled and host IPv6
forwarding off; this did not exercise live IPv6 forwarding through nftables.

Warpgate alone was then restarted: its pre-start nftables load/check succeeded,
the same container returned healthy, and boot startup remains disabled. The guard
reload resets its counters: repeated RDP allow/return were 3/2, six TCP denials
plus UDP produced 11 tailnet drops. Inbound Mac→OVH HTTPS over Tailscale and
private tunnel UI passed again. Production IDs/start times/restart counts and
Caddy files were unchanged; only Tailscale's stateful DROP rules changed.
Evidence and prior preferences/rules are root-only under
`/var/lib/bedrin-infra/rollback/warpgate-2b-20261016/`, with a checksummed local
copy under `~/Library/Application Support/bedrin-infra/warpgate-checkpoint2b-20261016/`.

Local Checkpoint 1 validation passed native nftables load/reload and 25 isolated
namespace checks, including source/port/IPv6 denial, preexisting-session denial,
reply preservation and pre-NAT matching with MASQUERADE. Ansible syntax/lint,
YAML, Compose and static systemd verification also passed (dependency stubs for
the latter). Those local tests did not validate OVH runtime or boot. Runtime was
subsequently checked in 2A/2B above; host reboot remains untested.

**Checkpoint 2C — private functional acceptance passed, 2026-10-16:** the owner
accepted browser RDP/input/resizing, password/TOTP/login/logout and actual idle
expiry. Subsequent
read-only checks found four ended RDP sessions, zero active target sessions,
no established RDP socket and zero recordings. The target password has the
encrypted storage prefix; no credential value was read/exported. Current target
settings are TLS 1.2, interactive logon **on**, certificate verification **off**.
The owner accepted this restricted-Tailscale exception and the current session
timeouts as final; see [accepted risks](apps/warpgate/SECURITY.md). Do not change
these settings or investigate Windows certificates as an activation prerequisite.

Diff/untracked-file
review found no plaintext credentials or generated data; the rescue SOPS value
is encrypted. Ansible syntax/lint, Compose and unit verification pass. Production
HTTPS/container metadata and Caddy/guard hashes are unchanged. No live settings
or networking were changed for this inspection.

Read-only SQLite checks confirm admin HTTP requires password + OTP, global MFA
Require, one password/OTP credential each, login protection enabled, recordings
off and zero recordings/active target sessions. SCP/keyboard recording subflags
are still on behind the disabled master switch. Idle expiry is configured at
15 minutes and cookie age at one hour; `web_auth_max_age_seconds` is unset.
Active WebSockets keep sessions alive: idle expiry is not an absolute limit on
an active RDP connection. Login/logout and actual idle expiry passed the owner's
manual tests; this does not validate an absolute active-session limit.

Create targets through the authenticated private admin UI (the CLI has no target
creation command); do not export an API token or edit SQLite directly:

- RDP `bedrin-tower`: host `100.78.42.51`, port `3389`, TLS 1.2, default RemoteFX,
  NLA, certificate verification off as explicitly accepted above.
  Enter Windows username/domain/password only in that UI. Version 0.29.2 uses
  an encrypted saved target password for NLA/CredSSP; interactive logon still
  needs those credentials and then presents Windows' own sign-in screen.
  Stop on an authentication error; do not relax TLS/NLA.
- SSH `OVH Rescue` → `172.30.254.1:22`, username `rescue`, with a
  dedicated identity/key, prepared by the explicitly selected `rescue` task tag.
  Both real targets have admin-only permissions. The unused bootstrap `localhost`
  (`root@192.168.0.1`) remains admin-only; it is not an OVH target. It can be
  removed in the owner's UI; never use its root/default-key configuration.
  Runtime host-key mode is Prompt despite the legacy YAML value; pin the
  verified OVH host key before granting SSH access. ED25519 fingerprint:
  `SHA256:YEIOnHaA4e4YdOx0qbpy0krjTxDz2twrP3dKsXj/1/k`.

Manual acceptance: confirm password/TOTP and logout/relogin; test browser RDP
keyboard/mouse, resizing and fullscreen; use Disconnect, then logout. Windows
may retain a disconnected logon session; disconnect is not Windows sign-out.
For idle expiry, close all Warpgate tabs/connections without logging out, wait
over 16 minutes, then reopen and check authentication is required. No credentials,
OTP values, screenshots, browser sessions or RDP input should be shared with the
agent. Subsequent checks read only safe settings, session counts and whether the
saved target password has the encrypted prefix, never its value.

Boot audit (no reboot): Tailscale requires/starts after the enabled shared guard;
Warpgate requires Docker/guard and reloads/checks rules before each start, with
Docker restart=no and its unit boot-disabled. Docker/production do not depend
on the guard. The nftables distribution service is disabled and UFW inactive.
This is startup gating, not continuous detection of administrator rule deletion;
stopping Warpgate leaves Tailscale and guard running. Host boot remains untested.
Private RDP/authentication/idle acceptance is complete. The 2D read-only audit
found only `admin`, zero API tokens, zero recordings, and admin-only target roles.
The two bootstrap client keys are not an external access token; the OVH target
must explicitly select its own non-default Ed25519 key. Boot activation remains
disabled, and an actual reboot has not been tested.

**Dedicated SSH rescue identity (2D):** generate `OVH rescue` (Ed25519) in private
Admin → Config → SSH keys → Generate; leave it non-default. Transfer only its
public key to a protected Mac file. The account task is opt-in and does not run
the application/network preparation tasks. Account installation and the owner's
browser SSH/password-required sudo test passed on 2026-10-16. Read-only checks
confirm the specific non-default key, gateway/username, matching pinned Ed25519
host key, protected files, no supplementary groups, and PASSWD-only sudo.
Personal `bedrin` SSH/sudo is unchanged; a check-mode rerun reports zero changes.
For separately approved recreation:

```bash
ansible-playbook -i inventory/hosts.yml playbooks/warpgate.yml --limit apps-ovh \
  --tags rescue -e '{"warpgate_rescue_public_key_file":"/absolute/path/OVH-rescue.pub"}'
ssh -t bedrin@57.131.201.160 'sudo passwd rescue'
```

The owner chooses the independent Unix password interactively, never in chat,
arguments, Warpgate credentials or Git. Initially the password is locked; reruns
preserve the chosen password. The account has no supplementary groups, Docker
access or passwordless sudo. Its key permits PTY only from `172.30.254.2`;
a user-only validated SSH Match block prohibits password SSH and forwarding.
Only a changed SSH block reloads SSH; test a fresh personal `bedrin` SSH session
immediately afterward. In the target, select that specific key and confirm the
host fingerprint above (matched against the Mac's existing trusted known_hosts).
The owner tests `id`, `sudo -k; sudo -n true` (must fail), then `sudo -v` with their
password; keep personal SSH available. On rollback disable this target, remove
only its authorized key/sudoers entry/marked SSH block, validate/reload SSH and
lock `rescue`; preserve its home and existing admin configuration.

**Public activation/recreation — completed after approval; repeat only with approval:**

1. Accept browser SSH/sudo and review the final diff. Preserve existing Caddy,
   production.env, private Warpgate config and shared filter outside active paths.
2. Prepare Warpgate using the playbook with typed JSON extra-vars
   (only after activation approval):

   ```bash
   ansible-playbook -i inventory/hosts.yml playbooks/warpgate.yml --limit apps-ovh \
     -e '{"warpgate_public_enabled":true,"warpgate_external_host":"console.kudyablik.eu","warpgate_external_port":443}'
   ```

   Reload only `bedrin-ovh-network.service`; verify its OUTPUT/forwarding gates
   (including unprivileged host users), production health and private recovery.
   Then restart only Warpgate to use its public identity/header trust. Do not
   overwrite these public-mode files with a default/private playbook rerun.
3. Prepare `playbooks/wordpress-production.yml` with the existing accepted release,
   Resend/cron/offline-image settings and boolean `warpgate_public_enabled:true`.
   This copies only Warpgate's public certificate plus wrapper/overlay and sets
   COMPOSE_FILE; inspect/validate the merged configuration and pinned certificate
   before any activation. Preserve all existing production settings. Only Caddy
   may join `bedrin-warpgate_proxy`; WordPress/MySQL/Sniffy remain detached.

   ```bash
   ansible-playbook -i inventory/hosts.yml playbooks/wordpress-production.yml \
     --limit apps-ovh -e "@$ARTIFACTS/production-vars.json" \
     -e '{"warpgate_public_enabled":true}'
   ```

4. After DNS approval, create `console.kudyablik.eu` A → `57.131.201.160` (no AAAA
   unless separately reviewed). Run only:

   ```bash
   ssh bedrin@57.131.201.160 'sudo docker compose --project-directory /opt/bedrin-infra/wordpress-production --env-file /opt/bedrin-infra/wordpress-production/production.env up -d --no-deps --pull never caddy'
   ```

   Standard public Let's Encrypt issuance requires working DNS and TCP80/443;
   no extra inbound/native Warpgate ports are opened. Existing blog/Sniffy routes
   are imported unchanged. Never restart the whole production project for this.
5. Verify trusted public TLS, actual/spoofed client IPs, authenticated browser SSH
   and RDP/WebSockets, denial from other apps/users and production health. Only
   after separate boot approval run `sudo systemctl enable bedrin-warpgate.service`;
   reboot testing requires its own approval. Session/RDP decisions stay unchanged.

Public rollback restores prior production.env/Caddy mounts and recreates only
Caddy, then restores private Warpgate config and restarts only Warpgate. Preserve
the shared guard/Tailscale; restore its prior filter only after forwarded-header
trust is off. No volume/key/data deletion. The public certificate pin must be
recopied/revalidated if Warpgate's upstream certificate is deliberately replaced.
For this activation's rollback, after incident approval use a root shell on OVH:

```bash
cd /var/lib/bedrin-infra/rollback/warpgate-public-20261016
sha256sum -c SHA256SUMS
tar -C / -xpf configuration.tar opt/bedrin-infra/wordpress-production/production.env opt/bedrin-infra/wordpress-production/Caddyfile opt/bedrin-infra/wordpress-production/compose.yml
docker compose --project-directory /opt/bedrin-infra/wordpress-production --env-file /opt/bedrin-infra/wordpress-production/production.env up -d --no-deps --pull never caddy
# Verify WordPress/Sniffy HTTPS before continuing.
tar -C / -xpf configuration.tar opt/bedrin-infra/warpgate/warpgate.yaml
systemctl restart bedrin-warpgate.service
# Verify private HTTPS and header trust is off before relaxing the host gate.
tar -C / -xpf configuration.tar opt/bedrin-infra/network/filter.nft
systemctl reload bedrin-ovh-network.service
```

Repeatable shared-guard handover (steps 1–3 completed in Checkpoint 2A):

1. Preserve the old filter, both consumer unit definitions and Tailscale drop-in
   outside their active paths. Prepare files with
   `ansible-playbook -i inventory/hosts.yml playbooks/warpgate.yml --limit apps-ovh`.
   This validates files and reloads unit definitions; it does not apply rules
   or restart consumers. Keep stateful filtering **on** throughout the handover.
2. `sudo systemctl enable --now bedrin-ovh-network.service`. Inspect
   `sudo nft -a list table inet bedrin_rescue` and both consumer dependencies
   (`systemctl show -p Requires -p After bedrin-warpgate.service tailscaled.service`).
   Both must require the new unit, without requiring the old one. Verify negative
   paths, production IDs/restart counts/configuration and trusted public HTTPS.
3. Inspect `systemctl list-dependencies --reverse bedrin-warpgate-filter.service`
   before `sudo systemctl disable --now bedrin-warpgate-filter.service`.
   Stop only when no consumer still requires it. Its absent ExecStop leaves rules
   intact. Preserve its files for rollback, but never leave it enabled at boot:
   it could reload the older, weaker policy. Keep Warpgate boot startup disabled
   until the checkpoint passes. Do not reboot or restart Docker/Tailscale.
4. **Checkpoint 2B completed as recorded above; future repeats require approval.**
   Only after a separately approved
   tower TCP3389 grant and passing negative
   checks: `sudo tailscale set --stateful-filtering=false`. Keep netfilter on.
   Trace source `.10`, `br-rescue-out`, `tailscale0`, conntrack/NAT and matching
   counters; expect remote source `100.89.227.22`. Probe TCP only, no Windows login.
   Verify forbidden targets/ports/sources, production and Warpgate restart ordering.
   If this fails, stop; do not add speculative NAT/routing/filter exceptions.

Checkpoint 2B rollback: `sudo tailscale set --stateful-filtering=true`, then verify
production and stop target tests. The shared guard and existing grants stay in
place; do not flush rules or alter NAT. For a full guard handover rollback after
that, use the existing 2A archive to restore only guard/consumer definitions:

```bash
sudo tar -xpf /var/lib/bedrin-infra/rollback/ovh-network-20261016T093013Z/configuration.tar -C / \
  etc/systemd/system/bedrin-warpgate-filter.service \
  etc/systemd/system/bedrin-warpgate.service \
  etc/systemd/system/tailscaled.service.d/20-bedrin-rescue-filter.conf \
  opt/bedrin-infra/warpgate/filter.nft
sudo systemctl daemon-reload
sudo systemctl enable --now bedrin-warpgate-filter.service
sudo systemctl reload bedrin-warpgate-filter.service
sudo systemctl show -p RequiredBy bedrin-ovh-network.service
```

Only if no consumer still requires the new loader, disable it with
`sudo systemctl disable --now bedrin-ovh-network.service`. The old loader replaces
the same table atomically. Preserve data; never delete the guard table during
rollback. Revert only a separately approved grant change, preserving existing
personal/VPN grants. Neither consumer nor Docker needs a restart for this rollback.

Warpgate-only shutdown (preserve data/keys):

```bash
sudo systemctl disable --now bedrin-warpgate.service
```

This leaves Tailscale and the shared host guard running. Neither consumer has
`PartOf`/`BindsTo` propagation that would stop the guard when Warpgate stops.

Full shared-network teardown requires separate approval and an inventory of
**all** consumers, including future AmneziaWG. Inspect reverse unit dependencies,
Docker networks/forwarding rules and approved VPN client paths; manual consumers
may not appear in systemd. Stop/disable every consumer first. Only then:

```bash
sudo systemctl disable --now tailscaled.service
sudo systemctl disable --now bedrin-ovh-network.service
sudo nft delete table inet bedrin_rescue
```

Only delete that table after all consumers are stopped. The OVH Tailscale unit
override remains deliberately fail-closed; a later start would reload the guard.
No global firewall flush, Docker restart or package removal is necessary.

## WordPress compatibility and external services

- Yosemite Lite **1.0.1** retains its design. One 43-line `theme-compat.patch`
  corrects admin-bar height, MetaSlider styling and responsive image selection.
  Keeping this patch avoids vendoring the three upstream files (including an
  82 KB stylesheet). The original theme is retained in encrypted build inputs.
- Maintained plugin versions: CF7 6.2.2, Disqus 3.1.5, WPCode 2.4.0, MetaSlider
  3.113.1, Scripts n Styles 3.5.8, Importer 0.9.6, official Resend 1.0.0.
  Scripts n Styles editor/save/preview works; never uninstall it because its
  uninstall routine can delete customizations.
- MashShare was replaced with native sharing/metadata and preserved GPL styling;
  Slider CC is unused/inactive; WP-Markdown was retired with approval. Historical
  files/data remain in original archives. No uninstall hook ran. Seven actual
  sliders and 30 slides belong to MetaSlider.
- The corrected Resend transport is maintained directly as
  `apps/wordpress/overrides/resend/wp-mail.php` (4.6 KB, license/provenance beside
  it), copied over the pinned official ZIP. The separate Resend patch is retired.
  It preserves filtered attributes/Reply-To/CC/BCC, attachment handling and safe
  failure reporting. Keep exact behavior until a tested upstream replacement.
- MU plugins preserve fonts, the inert newsletter/jQuery correction, sharing and
  mail restrictions. Their deployed filenames are unchanged. Production sharing
  is active; isolated recovery clones default to inert sharing/blocked mail.
- Resend uses `WordPress <wordpress@zmirnofa.me>`, a domain-scoped sending key in
  SOPS, and the official `resend_get_api_key` filter reading a protected file.
  No second API-key option in SQL. Rotate SOPS, reapply, recreate WordPress, verify,
  then revoke the old key. Never paste credentials in the plugin UI or logs.
- Visitor cron is enabled. WordPress HTTP allows own-site cron, approved Resend
  requests and update metadata; automatic code updates remain disabled. A normal
  egress bridge is required; these hooks are not an outbound packet firewall.
- Approved article embeds and Disqus work under the retained Caddy policy.
  Newsletter submissions/analytics remain blocked. Olga will replace 23 missing
  Australia Flickr photos later. The recovered Giphy file is uploads data even
  though it is not a Media Library attachment; recover it with the SQL checkpoint.
- The owner accepted the real production password-reset sender, canonical HTTPS
  link and `dmitry` login. Olga's `zmirnofa` account is unchanged. Do not email or
  reset Olga or repeat mail tests automatically.

## Staging retirement receipt and host maintenance

Owner-approved Oct 15 shutdown: inspected `bedrin-wordpress.service` first;
`ExecStop` was Compose `stop`. Set `restart=no` on its three containers, then
`systemctl disable --now bedrin-wordpress.service`. Unit disabled/inactive,
Result=success; all three staging containers exited 0; port 18443 closed.
Production start times/restart policies were unchanged; public HTTPS passed.
No live server was contacted during this final repository consolidation.

Staging data/config/releases remain at `/opt/bedrin-infra/wordpress` (378 MiB)
and `/var/lib/bedrin-infra/wordpress` (482 MiB), with its stopped containers and
networks. Their permanent deletion requires separate approval. Shared images
must not be deleted. To undo shutdown only with approval: restore `unless-stopped`
on exactly the three `bedrin-wordpress-{wordpress,db,caddy}-1` containers, then
`systemctl enable --now bedrin-wordpress.service` using its retained host files.
Do not confuse these paths/unit with `wordpress-production`.

Last read-only maintenance audit: owner-account APT upgrade at 17:19 UTC and
boot at 17:25 UTC on Oct 15; kernel 7.0.0-38, no reboot-required marker. Three
packages were phased at 30%; simulation proposed zero upgrades. This is a dated
receipt, not current update status. Maintenance/update/reboot needs its own window.

## DigitalOcean retirement — still blocked

Old Droplet **53782542**, `bedrin.me`, **178.62.36.139**, remains running. No
shutdown, DNS change or deletion is authorized by repository cleanup.

- Old WordPress/Sniffy are rollback copies only. OVH has newer comments; powering
  DO back on must not revert blog DNS to its older database. Source counts were
  23 published posts + four drafts, three pages and 236 attachments.
- **Mail migration completed:** owner confirms `admin@bedrin.me` is on iCloud+.
  Oct 15 read-only DNS checks agree across all three DO authoritative nameservers
  and 1.1.1.1/8.8.8.8: MX priority 10 to `mx01.mail.icloud.com` and
  `mx02.mail.icloud.com`; one SPF record `v=spf1 include:icloud.com ~all`;
  Apple domain verification TXT; `sig1._domainkey` CNAME to Apple's published
  DKIM key. DMARC remains `p=reject; adkim=s; aspf=s`, reporting to the now-iCloud
  admin address. DNS proves routing/configuration, not mailbox delivery or
  authentication alignment: inbound/outbound delivery, received SPF/DKIM/DMARC
  headers and old-message preservation remain separately unverified here. No
  messages were sent. The old bedrin.me/mail/mx A records still point to DO and
  need separate retirement cleanup; incoming MX delivery no longer targets DO.
  WordPress's Hover/Resend records are unrelated and must be preserved.
- Mailu/Ghost/bot/IPsec/proxy/historical data need consistent encrypted archives.
  There are 76 volumes, 68 unreferenced, **25 unreferenced and nonempty**; no prune.
  Root-only jobs and complete DNS zone records still need owner review.
- Keep **sniffy-static-website** App Platform, all four DO DNS zones and account.
  `www.sniffy.io` CNAME is `sniffy-static-website-kdvn2.ondigitalocean.app`.
  Account inventory/latest DO backup and the four domain names remain incomplete.
- OVH Standard backup's last owner-confirmed point is Oct 14 at 23:15, before
  cutover. A successful post-cutover point remains to be confirmed manually.

Ordered future retirement, with separate approvals:

1. Verify independent encrypted archives/key/account recovery and current OVH
   restore point. Confirm the completed iCloud mail handover's delivery/history
   checks and finish separately approved old-IP DNS cleanup before releasing the
   IP; inspect all four zones, not just known hostnames.
2. In an approved consistency window archive Mailu, Ghost, bot source/custom
   image/state and historical volumes/host configuration. No live tar of writing
   SQLite/Redis stores is accepted alone; verify checksums and representative restore.
3. Obtain shutdown approval. In an owner-controlled DO admin shell run
   `sudo shutdown -h now`; confirm Off. Unattended DO sudo currently needs a
   password; do not change authentication or fall back to hard power-off silently.
4. Verify OVH blog/demo, admin, intended mail paths, VPNs and static www. Observe
   **48 hours**, including a successful post-cutover OVH backup; extend for known
   infrequent jobs. Powered-off Droplets remain billable.
5. Recovery: DO panel → Droplet 53782542 → Turn On Droplet, then
   `ssh -o HostKeyAlias=bedrin.me bedrin@178.62.36.139`. Leave blog/demo DNS on OVH.
6. Obtain separate destroy approval after archive/restore/DNS checks. In DO →
   Droplets → verify ID/name/IP → Destroy → type `bedrin.me`; destroy only that
   Droplet. Preserve required backups before plan-specific expiry; snapshots may
   cost extra. Never destroy the project/account/zones or static app wholesale.
7. Review independently billed snapshots/backups, volumes, Reserved IPv4s, load
   balancers, Spaces, databases/registries/apps individually. Their existence/costs
   are not established by this repository. Delete each only with specific approval.

[DO shutdown billing](https://docs.digitalocean.com/reference/doctl/reference/compute/droplet-action/shutdown/),
[destruction/resource selection](https://docs.digitalocean.com/products/droplets/how-to/destroy/).

## Final consolidation validation — 2026-10-15

- Three current guides: README, this operations guide and disaster recovery.
  Superseded guides/configuration are preserved in the encrypted historical tree.
  No production payload change: relocated WordPress Compose/Caddy and Sniffy
  Compose compare byte-for-byte with their pre-cleanup sources.
- Rebuilt from the independent iCloud input copy plus relocated repository source:
  **all 5,755 accepted code/tool files match**, including fonts and corrected
  Resend. Native table checks pass for all 12 application tables; all **2,042
  original uploads** hash-match in both disposable copies, and 236 attachment
  originals exist. Recovered GIF digest matches. Code is read-only/uploads writable.
- Five representative pages at desktop/mobile, accepted release versus rebuild:
  identical text, measured geometry and fonts; all **10 settled screenshot pairs
  pixel-identical**. Initial homepage image-paint timing differed and was rechecked
  after settling; original screenshots/results remain in the evidence.
- Both copies pass all seven slider navigations, mobile drawer/submenus, sticky
  header/sidebar, back-to-top, CF7 initialization and inert newsletter/sharing.
  Both pass admin authentication, draft create/edit/delete, Scripts n Styles
  head/footer JS and CSS save/preview, and image upload/read/delete. No real mail
  or third-party requests; all external browser traffic was blocked.
- No PHP fatal/warning or JavaScript exception. Both accepted and rebuilt code
  reproduce the same existing PHP notices/deprecations: initialization filesystem
  access with read-only code; Scripts n Styles' old contextual_help hook; Disqus
  returning null for a draft preview's comment template. These are retained in
  logs, not suppressed or patched during a behavior-preserving cleanup.
- Ansible syntax (site + both apps), offline ansible-lint, YAML/Compose validation,
  native Caddy validation, PHP lint including both rendered mail/cron template
  branches, all three SOPS decryptions and shell/whitespace checks pass.
- Test setup failures are preserved: exhausted default Docker pools (used unused
  test-only subnets); missing schema argument in a SQL checkpoint import; copied
  test environment initially sharing a test DB bind, whose second start InnoDB
  refused. That failed container/logs remain. The corrected candidate used a new,
  verified independent data path/project. The 8.4 image lacks mysqlcheck, so native
  CHECK TABLE was used. No production or accepted baseline database was involved.

Evidence and retained test data are outside Git:
`~/Library/Application Support/bedrin-infra/repository-finalization-20261015T174800Z/`.
Local verification copies run at **http://127.0.0.1:19081/** (accepted) and
**http://127.0.0.1:19082/** (rebuild). They contain disposable admin/editor fixtures;
never deploy their SQL. No existing local or live service was stopped, no Docker
resources/data were removed, and no commit/stage/push occurred. Review their later
cleanup separately. The existing Mac references still served HTTP 200 after moves;
their old Compose-file labels point to the historical layout, so recreating those
old experiments requires extracting the matching historical tree first.
