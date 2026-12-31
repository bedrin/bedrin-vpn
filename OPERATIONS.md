# Operations

Run live commands only in an approved maintenance window. Use
[disaster recovery](DISASTER_RECOVERY.md) for host bootstrap/data restoration and
[architecture](ARCHITECTURE.md) for network policy. Never prune Docker volumes or overwrite initialized secrets.

## Controller setup and VPS maintenance

Run local commands from this repository on the Mac. Restore the **existing** age
identity separately; do not generate a replacement when recovering current SOPS.
For a genuinely new infrastructure identity only, `age-keygen -o FILE` creates
one; back it up independently before encrypting anything to its public recipient.

```bash
brew install ansible age sops xray yamllint ansible-lint
ansible-galaxy collection install -r requirements.yml -p "$HOME/.ansible/collections"
export SOPS_AGE_KEY_FILE="$HOME/Library/Application Support/sops/age/keys.txt"
ansible-playbook -i inventory/hosts.yml playbooks/site.yml --syntax-check
ansible-playbook -i inventory/hosts.yml playbooks/site.yml --list-hosts
ansible-lint --offline playbooks/site.yml
git diff --check
```

Install collections before offline lint. `community.sops.load_vars` decrypts on
this Mac, never on a VPS. Use `SOPS_EDITOR='code --wait' sops edit FILE` after
installing VS Code's `code` shell command; save and close the temporary tab to
reencrypt. Never use plaintext `--extra-vars @secrets/...` or dump decrypted vars.
For Netcup, REALITY `PrivateKey` is server-only; the upstream `Password/PublicKey`
is the client's `pbk`. UUID and short ID belong in that server's SOPS/client
settings. Preserve existing values; new-device enrollment belongs in CLIENTS.

Read-only SSH/sudo check (still needs approved host access):

```bash
ansible -i inventory/hosts.yml all -b -m ansible.builtin.command -a 'id -u'
```

After **deployment approval**, select one host; never use an all-host run for
recovery. These reapply host/VPN configuration; OVH applications are separate:

```bash
ansible-playbook -i inventory/hosts.yml playbooks/site.yml --limit vpn-netcup
ansible-playbook -i inventory/hosts.yml playbooks/site.yml --limit vpn-cherry
ansible-playbook -i inventory/hosts.yml playbooks/site.yml --limit apps-ovh
# Only after one-server acceptance and approval for all three:
ansible-playbook -i inventory/hosts.yml playbooks/site.yml
```

`playbooks/tasks/docker.yml` installs distribution packages (`docker-cli`/
`docker-compose` on Debian, `docker-compose-v2` on Ubuntu). Ordinary runs use
`docker_package_state:present`; no host version holds. Explicit maintenance may
use `-e docker_package_state=latest`, first on Netcup, then other approved hosts.
OS maintenance uses standard APT, for example:

```bash
ansible -i inventory/hosts.yml all --limit vpn-netcup -b \
  -m ansible.builtin.apt -a 'upgrade=safe update_cache=true'
```

Package maintenance may restart Docker/services. Check reboot requirements and
schedule separately; it does not upgrade the OS release or container contents.
Container version/digest pins are deliberate: validate, deploy one VPS, test its
VPN before extending. Routine application playbooks are separate from `site.yml`.
Even `--check` can contact hosts and run `check_mode:false` tasks; review source
and obtain approval before using it, rather than treating it as an offline check.

## Faina GitHub Actions runners

`bedrin/faina` uses `runs-on: faina-vps` for the desktop pool, Netcup and OVH.
Each runner takes one job at a time. GitHub can send a new job to whichever
runner is online and idle. An interrupted job must be rerun.

Provision one host at a time from the Mac with an authenticated `gh` session
that administers `bedrin/faina`. Verify Netcup with a job before provisioning OVH.
The token is passed to Ansible for registration and expires after one hour.

```bash
FAINA_RUNNER_TOKEN="$(gh api --method POST repos/bedrin/faina/actions/runners/registration-token --jq .token)" \
  ansible-playbook -i inventory/hosts.yml playbooks/github-runner.yml --limit vpn-netcup
```

Repeat with `--limit apps-ovh`. Once registered, the playbook can maintain the
service without a token. The pinned archive is used for fresh installs. GitHub
manages the installed runner's automatic updates. The playbook installs Git,
Make, Bubblewrap, the runtime libraries and fonts for headless Chromium, and
`libicu76` on Netcup. OVH already has its Ubuntu ICU runtime. Faina's workflow
downloads its pinned Playwright browser into `$RUNNER_TEMP`.

Both services run as `faina-runner` (UID and GID 61001) with a one-CPU quota and
a memory limit of 1 GiB on Netcup and 1.5 GiB on OVH. Systemd blocks tailnet and
private-network traffic. The runner service loads a dedicated nftables table
that blocks its account's host loopback traffic apart from the local DNS stub.
Bubblewrap gives browser tests and the offline
rebuild private loopback with no external network. Keep jobs on this label
limited to trusted workflows. Check the service with
`systemctl status bedrin-faina-runner` and check job routing under the
repository's **Settings → Actions → Runners**.

### Automatic Faina fallback

First [register the Ubuntu worker](hyperv/ubuntu-worker/README.md#optional-github-actions-runners).
Check for four online runners named `bedrin-ubuntu-worker` and its
`-2`, `-3`, `-4` siblings, all with the label `faina-vps`. Check that
`vpn-netcup` and `apps-ovh` have that label too. Correct existing labels in
GitHub before rollout. The controller needs the current playbook and all
three `playbooks/templates/bedrin-faina-fallback.*.j2` files.

Create a fine-grained GitHub token restricted to `bedrin/faina` with
**Administration → Read-only** for [listing repository runners](https://docs.github.com/en/rest/actions/self-hosted-runners#list-self-hosted-runners-for-a-repository).
On the controller, use the existing age identity and a private editor without
swap or backups. In the following Bash example replace the encrypted placeholder
in the SOPS editor with the read token. Skip creation if the file exists.

```bash
set -o noclobber
printf '%s\n' 'faina_runner_read_token: REPLACE_IN_SOPS_EDITOR' |
  sops encrypt --age "$(age-keygen -y "$SOPS_AGE_KEY_FILE")" --input-type yaml --output-type yaml /dev/stdin > secrets/faina-runner.sops.yml
set +o noclobber
sops edit secrets/faina-runner.sops.yml
```

Only the encrypted file belongs in Git. Ansible decrypts on the controller
and installs a root-only header on each host. Renew before expiration and
reapply on both hosts. Existing VPS registrations need no registration token.

```bash
ansible-playbook -i inventory/hosts.yml playbooks/github-runner.yml --syntax-check
ansible-playbook -i inventory/hosts.yml playbooks/github-runner.yml --limit vpn-netcup -e runner_fallback=true
# After Netcup acceptance
ansible-playbook -i inventory/hosts.yml playbooks/github-runner.yml --limit apps-ovh -e runner_fallback=true
```

On each VPS check `systemctl status bedrin-faina-fallback.timer`,
`sudo journalctl -u bedrin-faina-fallback.service -n 20` and
`systemctl is-active bedrin-faina-runner.service`. With a desktop runner
online, expect the idle VPS runner to stop after two checks. For a live test,
wait for all desktop jobs to finish, shut down the VM, verify the VPS starts,
then restart the VM and verify the VPS returns to standby. Test Netcup before
OVH. A busy VPS should finish its job before stopping.

The timer polls every minute. Two consecutive observations with no online
`bedrin-ubuntu-worker` runner (including numeric suffixes) carrying
`faina-vps` start the VPS service.
Busy desktop runners count as online. On recovery two idle observations plus
a local worker process check allow the VPS to stop. GitHub may still assign
jobs to either pool during transitions. A job assigned between the last check
and shutdown can be interrupted. Rerun interrupted jobs. API errors, incomplete
lists (including over 100 runners) or missing VPS registration preserve the
current state and log an error. After reboot, fallback waits for valid checks.

Reapplication preserves fallback mode. To return to always-on operation, run
the same playbook with `-e runner_fallback=false` on each host. This removes
the monitor and read token from the host and enables the runner at boot.

### Remove a VPS runner

First roll back automatic fallback on that host. Then disable and stop `bedrin-faina-runner.service`,
then remove that host's runner in GitHub. To uninstall, delete the unit and
`/opt/github-runner` and reload systemd. Remove `/etc/bedrin-faina-runner.nft`
and remove only its table with `sudo nft delete table inet bedrin_faina_runner`.
Then remove the `faina-runner` account and group.
The runner's downloaded archive can also be removed from `/var/cache`.

### Set up runners for another repository

The two `faina-vps` runners are registered to `bedrin/faina`. A second personal
repository needs its own registration and runner instance on each VPS it uses.
Repositories in the same GitHub organization can instead share organization
runners through a runner group with access limited to selected repositories.
[GitHub runner setup](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/add-runners)

1. In the new private repository, open **Settings → Actions → Runners → New
   self-hosted runner** and select **Linux / x64**. Use that repository's URL
   and short-lived registration token. Keep the token out of Git and logs.
2. Use `playbooks/github-runner.yml` and
   `playbooks/templates/bedrin-faina-runner.service.j2` as examples. For a second
   installation on the same VPS, give it its own Unix account, `/opt` directory,
   and systemd unit. Reserve a UID and GID unused by host accounts and
   containers. In the playbook, set the new repository URL and job label and
   update the service and firewall filenames and paths. In the unit, match
   `User`, `WorkingDirectory`, and `ExecStart` to the new account and
   directory. Give the firewall file its own table name, match the new account
   in `meta skuid`, and load it with `ExecStartPre`. Keep the network restrictions
   and resource limits, and check available capacity before adding an instance.
   Use the same custom label on both VPSs if either should be eligible for a job.
3. Configure the first VPS and confirm it is **Online** in the new repository's
   runner settings. Add the example below to the default branch as
   `.github/workflows/runner-smoke.yml`, replacing `my-project-vps` with the
   registered label. In **Actions → Runner smoke**, click **Run workflow**.
   Check the runner name in the log. Then configure and test the second VPS.

```yaml
name: Runner smoke
on: workflow_dispatch
permissions: {}
jobs:
  smoke:
    runs-on: my-project-vps
    timeout-minutes: 2
    steps:
      - run: printf 'Runner %s\n' "$RUNNER_NAME"
```

Use the custom label for trusted jobs that have the required tools on both
hosts. Keep public pull-request jobs on GitHub-hosted runners.
[GitHub workflow routing](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/use-in-a-workflow)

## Netcup and Cherry

Persistent paths, image versions and ports are in INVENTORY. After approving a
change, their individual playbooks are `playbooks/netcup.yml --limit vpn-netcup`
and `playbooks/cherry.yml --limit vpn-cherry`, with `-i inventory/hosts.yml`.
Both decrypt/render Xray on the controller, validate with upstream Xray on the
selected VPS, and deploy through systemd.
They do not change SSH, DNS or host firewall. Cherry requires public TCP80/443
for ACME; preserve `bedrin-vpn-cherry_caddy_data`, never `down -v`.

Read-only native configuration/status checks, then real client acceptance:

```bash
ssh bedrin@159.195.124.38 'sudo systemctl status bedrin-vpn --no-pager; sudo docker exec bedrin-vpn-xray-1 xray run -test -config /etc/xray/config.json'
ssh bedrin@88.216.62.157 'sudo systemctl status bedrin-vpn-cherry --no-pager; sudo ss -lntp'
curl --fail --http2 -I https://direct.kudyablik.eu/
```

Expect Netcup public443; Cherry public443/80 and backend **only127.0.0.1:10000**.
HTTP200 alone is not a VPN test. Their systemd units attach to Compose; restarting
the unit can recreate the project. For approved endpoint shutdown use
`systemctl disable --now bedrin-vpn` or `bedrin-vpn-cherry` on the selected host;
keep SSH/provider access. Roll back by restoring that host's known-good config
and SOPS/image pin, validating, then deploying only that host; preserve certs.
Do not reuse UUIDs between Xray servers or replace working phone profiles first.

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
`compose.override.yml`; retain that override on every production Compose operation.
The exact file is managed from `apps/amneziawg/public-compose.yml` when
`amneziawg_public_enabled:true` (normal OVH inventory). Explicit private/recovery
preparation uses `-e '{"amneziawg_public_enabled":false}'`, removing only this
overlay. Base Compose remains unpublished. Preparation validates the effective
configuration but never starts/recreates AWG; changing files on an existing host
does not change its running port binding until separately approved activation.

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
| [Krakestra Head](#krakestra-head) | `/opt/bedrin-infra/krakestra` | `bedrin-krakestra`, no data volume |
| Shared guard | `/opt/bedrin-infra/network/filter.nft` | `bedrin-ovh-network` |

WordPress 7.1.3 / PHP 8.3.35 / MySQL 8.4.11, release `20261015-media02`;
Sniffy 3.1.14; Caddy 2.11.7; Warpgate 0.29.2. Digests are pinned in Compose.
One public Caddy serves blog apex/www, `demo.sniffy.io`, `console.kudyablik.eu`,
`connect.kudyablik.eu` and `krakestra.bedrin.me`.
Warpgate has no published/native protocol ports; use **https://console.kudyablik.eu/@warpgate**.
WordPress/MySQL/Sniffy cannot join its proxy bridge or read its data/secrets.
Application logs use `json-file`, 10m × three files. No extra backup service.
The original four application units and the shared guard were boot-enabled on
18 October 2026. Head was verified boot-enabled on 30 December 2026. Previous
controlled OVH reboot tests predate Head. Full disaster recovery remains untested.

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

WordPress and Krakestra share the complete `COMPOSE_FILE` calculation in
`playbooks/tasks/wordpress-compose.yml`. WordPress renders `production.env`
with the base, optional offline images, Warpgate, Connect and, when installed,
the Krakestra overlay. Initial Head activation updates only this list and backs
up the previous environment. Warpgate and Connect preparations leave the outer
wrapper and environment intact. Private recovery without Connect omits Head.
Do not append overlays manually or use bare `docker compose -f compose.yml up`
on this shared project. Krakestra imports Connect, which imports Warpgate,
which imports the blog/demo configuration. Separate publication/removal of
invitation ciphertext remains in CLIENTS; it is not part of this audit.

Read-only checks on OVH (adapt parses configuration; it is not a full TLS or
application acceptance test):

```bash
P=/opt/bedrin-infra/wordpress-production
sudo docker compose --project-directory "$P" --env-file "$P/production.env" config --quiet
sudo docker exec bedrin-wordpress-production-caddy-1 caddy adapt \
  --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null
```

Before an **approved activation**, validate the candidate in an isolated native
Caddy invocation with temporary certificate directories, no network and all
wrapper/pin/static mounts. Do not use the old Warpgate-only mount list for a
Connect-enabled candidate:

```bash
# OVH root shell. Select the outermost installed public wrapper.
P=/opt/bedrin-infra/wordpress-production
K=/opt/bedrin-infra/krakestra
set -- -v "$P/connect.Caddyfile:/etc/caddy/Caddyfile:ro"
if grep -Fq "$K/caddy-compose.yml" "$P/production.env"; then
  set -- -v "$K/Caddyfile:/etc/caddy/Caddyfile:ro" -v "$P/connect.Caddyfile:/etc/caddy/connect.Caddyfile:ro"
fi
docker run --rm --pull=never --network none --read-only --tmpfs /data --tmpfs /config \
  --env-file "$P/production.env" \
  "$@" \
  -v "$P/warpgate.Caddyfile:/etc/caddy/warpgate.Caddyfile:ro" \
  -v "$P/Caddyfile:/etc/caddy/wordpress.Caddyfile:ro" \
  -v "$P/warpgate.crt:/etc/caddy/warpgate.crt:ro" \
  -v /var/lib/bedrin-infra/connect:/srv/connect:ro --entrypoint caddy \
  caddy:2.11.7-alpine@sha256:d8542f48d34a9cf4e4c11a478865229840e87e4c96ea3f439101f31a5d35f75f \
  validate --config /etc/caddy/Caddyfile --adapter caddyfile
# Only after validation/review, recreate ONLY Caddy; retain its /data.
docker compose --project-directory "$P" --env-file "$P/production.env" up -d --no-deps --pull never --force-recreate caddy
```

For offline recovery use preserved `bedrin-dr:caddy-2.11.7` instead. Never use
`compose down` to update the shared proxy. Verify blog, demo, console, Connect and any active Head
afterward; preserve the previous wrapper/overlays/environment as rollback.

## Krakestra Head

One Head routes ChatGPT MCP requests and outbound Arm WebSockets on
`krakestra.bedrin.me`. It runs in its own Compose project, UID 65532, with
a read-only filesystem, 256 MiB memory, 128 PIDs and three 10 MiB logs.
Systemd supervises the attached project and loads its dedicated nftables
table before every start. Keep Docker restart disabled for this reason.
See [network boundaries](ARCHITECTURE.md#krakestra) and
[recovery](DISASTER_RECOVERY.md#krakestra-head-recovery).

### Build, deploy and upgrade

On the Mac from `bedrin-vpn`, use the sibling checkout and Docker Desktop.
The image tag in `apps/krakestra/compose.yml` is the full Git commit.
For an upgrade use `git -C ../krakestra fetch origin`, review the new release,
and set the tag to the output of `git -C ../krakestra rev-parse 'RELEASE^{commit}'`
with the reviewed revision in place of `RELEASE`. Repeat the build and deploy.
Keep the previous image and archive. The Dockerfile uses a moving Go base tag,
so preserve the archive for an exact image restore. Check wire compatibility
with every Arm before switching releases.

Release `b3a46fa` accepts wire v4 for shared checkouts and v5 for Arms with
any `git-worktree` project. Before restarting Head, pause new submissions,
check `list_jobs` for pending work and let the queue drain. Save signed task
IDs and turn IDs. Head loses all job IDs and waiting prompts on restart.
Use `list_arms` to check that `active` is zero before restarting an Arm.
The Arm defaults to 48 hours per turn. Set `turn_timeout` in the local Arm
YAML to override it. Keep the previous binaries for rollback. Preserve identities,
permissions, OAuth credentials and the signing key. Keep the workspace mode
of existing tasks unchanged so their signed IDs remain usable.
Restart each upgraded Arm and verify its projects with `list_projects`.
Refresh ChatGPT's tool list for the optional `start_thread` title and job
tools. Preserve the WebSocket response headers `X-Krakestra-Thread-Titles: 1`
and `X-Krakestra-Job-Reads: 1` through Caddy. Queues require job support
on both ends. Use direct calls without `title` on older Arms.
Automatic job monitoring stops after two hours. An `unknown` job can
still be running. Use `get_thread` before retrying.

```bash
set -eo pipefail
umask 077
export SOPS_AGE_KEY_FILE="$HOME/Library/Application Support/sops/age/keys.txt"
KDIR="$HOME/Library/Application Support/bedrin-infra/krakestra"
mkdir -p "$KDIR"
IMAGE=$(docker compose -f apps/krakestra/compose.yml config --no-env-resolution --images)
REV=${IMAGE##*:}
test "$(git -C ../krakestra rev-parse "$REV^{commit}")" = "$REV"
if test ! -f "$KDIR/$REV.tar"; then
  git -C ../krakestra archive "$REV" | docker build --platform linux/amd64 --provenance=false \
    --label "org.opencontainers.image.revision=$REV" -t "$IMAGE" -
  docker save -o "$KDIR/$REV.tar.partial" "$IMAGE"
  mv "$KDIR/$REV.tar.partial" "$KDIR/$REV.tar"
fi
ansible-playbook -i inventory/hosts.yml playbooks/krakestra.yml --syntax-check
ansible-lint --offline playbooks/krakestra.yml playbooks/wordpress-production.yml
dig +short krakestra.bedrin.me A
```

Expect only `57.131.201.160` and no conflicting AAAA. On first installation,
restore the existing public Caddy, Connect, Warpgate and OVH guard first.
Check existing sites, free bridge ranges, SSH and certificate storage.
The optional `--tags prepare` stages the image, nonsecret files and empty
internal bridge before first login setup. It validates Caddy without starting
Head or publishing the route. Use the complete playbook for activation and
all subsequent deployments.

[Register an OAuth App](https://github.com/settings/applications/new) as
`bedrin`, name `Krakestra`, homepage `https://krakestra.bedrin.me`, callback
`https://krakestra.bedrin.me/oauth/github/callback`. Leave device flow off.
Generate a client secret. Fill `github_client_id` and `github_client_secret`
in the private editor, keeping both generated Krakestra values intact.
No repository scopes or PAT are needed.

```bash
SOPS_EDITOR='vim -n -i NONE' sops edit secrets/krakestra.sops.yml
ansible-playbook -i inventory/hosts.yml playbooks/krakestra.yml --limit apps-ovh
```

Run the editor only for initial setup or rotation. Commit only SOPS ciphertext.
Ansible transfers missing images over SSH, checks platform and revision, and
installs root-only `head.env` under the private deployment directory. It checks
Head and the complete Caddy configuration, waits for private health, validates
the merged Compose files, recreates only Caddy if necessary and checks HTTPS.
Proxy recreation briefly interrupts existing connections. Use the normal public
inventory. With verified offline image aliases add `-e wordpress_offline_images=true`
and ensure the Caddy validation image is available. Never print Head's
environment or the resolved Compose model. Docker administrators can read both.

### Mac Arm and ChatGPT

Build from the clean Krakestra checkout at the Head revision with `make build`.
Check `go version -m bin/krakestra-arm` for the expected `vcs.revision` and
`vcs.modified=false`. Updating the checkout alone leaves old binaries in `bin/`.
For an upgrade, save the installed Arm under
`$KDIR/krakestra-arm-darwin-arm64-<old full commit>`, stop the idle Arm,
replace its binary and launcher, then repeat both checks and start it once.
Keep the existing `arm.yaml`. To roll back, follow the same steps with the
saved binary and matching launcher.

For initial setup, use the example below with the verified binary.
Sign in to Codex locally. Start with one read-only project. Review any existing
Arm configuration before replacing it. The Arm account can read personal
files accessible to that user, so keep its project list and permissions small.

```bash
cd /Users/bedrin/work/krakestra
ssh-add -l -E sha256
# Unlock locally if the matching key is absent
ssh-add ~/.ssh/id_ed25519
mkdir -p "$HOME/.local/bin" "$HOME/.config/krakestra"
chmod 700 "$HOME/.config/krakestra"
install -m 755 bin/krakestra-arm deploy/krakestra-launch "$HOME/.local/bin/"
(umask 077; set -C; cat > "$HOME/.config/krakestra/arm.yaml" <<'YAML'
name: macbook
head: wss://krakestra.bedrin.me/arms
identity: /Users/bedrin/.ssh/id_ed25519.pub
allowed_users:
  - issuer: https://krakestra.bedrin.me
    subject: "github:4654384"
projects:
  krakestra: /Users/bedrin/work/krakestra
permissions:
  krakestra: read-only
YAML
)
"$HOME/.local/bin/krakestra-launch" -check
"$HOME/.local/bin/krakestra-launch" -check-codex
"$HOME/.local/bin/krakestra-launch"
```

Expect `SHA256:MocHYl8kPkllHspBn2ssjeY1A45FGO82nRVgoQKG+fE`, then
`arm connected`. Stop the foreground process with Ctrl+C before optionally
installing [the upstream LaunchAgent](https://github.com/bedrin/krakestra#macos).
The agent must have the same unlocked key and `SSH_AUTH_SOCK`.

From `bedrin-vpn` copy just the pre-registered MCP client secret to the
Mac clipboard. Use a private session without clipboard history or sync.
Clear it with `pbcopy </dev/null` immediately after pasting.

```bash
cd /Users/bedrin/work/bedrin-vpn
export SOPS_AGE_KEY_FILE="$HOME/Library/Application Support/sops/age/keys.txt"
sops decrypt --extract '["krakestra_client_secret"]' secrets/krakestra.sops.yml | pbcopy
```

In [ChatGPT Plugins](https://chatgpt.com/plugins) choose **+ → Add custom MCP
server**, name **Krakestra**, URL `https://krakestra.bedrin.me/mcp`, OAuth
with static credentials, client ID `krakestra-chatgpt` and the copied secret.
Scope is `krakestra:use`. Keep both GitHub credentials on the Head.
Confirm the redirect matches `https://chatgpt.com/connector_platform_oauth_redirect`.
If ChatGPT displays a specific `https://chatgpt.com/connector/oauth/…` instead,
set that exact `auth.github.redirect_uri` in `apps/krakestra/head.yaml` and
redeploy. Leave GitHub's callback unchanged. Review the warning, create and
install the plugin, authenticate as `bedrin` and consent on the Head. Keep write
confirmations enabled. Check for twelve tools including `submit_jobs`,
`list_jobs`, `get_job` and `cancel_job`. Call `list_arms` and
`list_projects` for each Arm. Use `list_models` with an Arm and project to see
available models and reasoning levels without starting a turn. See [OpenAI setup](https://developers.openai.com/api/docs/guides/custom-mcp-server)
and [redirect selection](https://developers.openai.com/plugins/build/auth).

### M1 MacBook worker

Build the Arm at the Head revision and install the binary and launcher as
above. Skip the first Mac's `arm.yaml` example. On the M1, adjust the public
key and absolute checkout paths in the [macbook-m1 profile](apps/krakestra/arm-macbook-m1.yaml)
and install it as `~/.config/krakestra/arm.yaml` with mode 0600. It grants
`github:4654384` read-only access to `krakestra` with one active turn.
The OVH playbook does not install this profile.

Use a key unique to the M1 and available to the login user's SSH agent.
If needed, [register the public key with GitHub](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/adding-a-new-ssh-key-to-your-github-account)
as an authentication key. This also grants SSH access to the GitHub account.
Run `~/.local/bin/krakestra-launch -check` and repeat with `-check-codex`. Match the
reported fingerprint to the GitHub key before pinning it under
`arms.macbook-m1` with `github_id: 4654384` in [Head policy](apps/krakestra/head.yaml).
Deploy with the Krakestra playbook.

Use one [macOS LaunchAgent](https://github.com/bedrin/krakestra#macos).
An extra foreground launcher will retry because Head reserves each name
for one connection. Verify `macbook-m1` in `list_arms` and confirm the project
and permission with `list_projects`. After a login, check the signing key
is unlocked in the same agent used by launchd.

### Ubuntu worker

The Hyper-V worker registers as `ubuntu` for `github:4654384`. Its local
`krakestra-arm.service` controls the `krakestra` and `faina` projects, both
configured for `workspace-write` with command networking disabled. Confirm
that policy with `list_projects` after connecting. On the worker use
`systemctl --user status krakestra-arm` and
`journalctl --user -u krakestra-arm -n 30` to diagnose reconnects.
An HTTP 401 before upgrade can mean the Arm name is missing on Head.
After upgrade, check the per-machine fingerprint and GitHub key membership.
On OVH an `arm online` event confirms the signed handshake completed.

### Verification and troubleshooting

```bash
base=https://krakestra.bedrin.me
curl -fsS "$base/healthz"
curl -fsS "$base/.well-known/oauth-authorization-server"
curl -fsS "$base/.well-known/oauth-protected-resource/mcp"
curl -i "$base/mcp"
ssh bedrin@57.131.201.160 'sudo systemctl is-enabled bedrin-krakestra && sudo systemctl is-active bedrin-krakestra && sudo docker port bedrin-krakestra-head-1'
```

Expect `ok`, the HTTPS origin as issuer, `/mcp` as resource and an unauthenticated
401 Bearer challenge with resource metadata. Expect no port bindings. Verify the
WordPress apex and www redirect, Sniffy `/owners/1`, Warpgate `/@warpgate`,
Connect, SSH, AWG health and Tailscale. Repeat the playbook for `changed=0`.
In an approved window restart **only** `bedrin-krakestra` to recreate Head,
then check Arm reconnection and use a previously issued token and saved task ID.
A lost acknowledgement can hide a completed action. Inspect before retrying.

- **502 or TLS failure** — check DNS, Caddy's complete mount set, shared
  bridge membership and `sudo journalctl -u bedrin-krakestra -n 30` on OVH.
  The internal endpoint is `http://172.30.254.26:8080/healthz`.
- **OAuth rejection** — compare the two different callbacks, numeric ID,
  clock, exact audience and the dedicated GitHub App's empty scopes.
- **Missing thread after an Arm restart** — call `get_thread` with the
  original signed task ID before sending a follow-up. For a `git-worktree`
  project, check `git worktree list`. Each task must keep its registered
  directory and matching `krakestra/<id>` branch. Inspect local changes
  before switching branches or retrying any work.
- **Missing Arm** — check the SSH agent, pin, owner, principal, duplicate
  processes and GitHub API reachability. Compare the fingerprint from
  `krakestra-launch -check` with the Head pin and GitHub authentication keys
  using `gh api users/bedrin/keys --paginate --jq '.[].key' | ssh-keygen -lf - -E sha256`.
  Head caches the user's public keys for up to 15 minutes. Let the existing
  Arm retry after a new key appears on GitHub. Inspect `sudo nft list table inet
  bedrin_krakestra` and the shared guard. Never flush them for debugging.

### Rotation, revocation and rollback

Edit only the intended SOPS fields and redeploy. For GitHub rotation install
the newly issued secret and test login before retiring the old one.
For a new MCP secret use the pinned image's `-generate-secret` privately,
update `krakestra_client_secret` and update ChatGPT. This revokes all issued
sessions while retaining task IDs. Rotating `krakestra_signing_key` invalidates
both tokens and saved task IDs. Keep this key stable during upgrades.
For an intentional MCP rotation only, with `IMAGE` set as above and the
release loaded on the Mac, pipe the new value directly to SOPS, then deploy.

```bash
set -o pipefail
docker run --rm --platform linux/amd64 --network none "$IMAGE" -generate-secret |
  jq -R 'select(length == 43)' | sops set --value-stdin secrets/krakestra.sops.yml '["krakestra_client_secret"]'
```

Removing a GitHub login alone cannot revoke existing JWTs. Remove access from
the numeric allowlist and local Arm policy. If retiring the last user or Arm,
stop and disable Head until a valid configuration is available.

Add a machine under `arms` in `apps/krakestra/head.yaml` with a unique name,
numeric owner `github_id` and SHA256 fingerprint verified against both the local
public key and GitHub authentication keys. Deploy, then authorize users and
projects locally. For immediate revocation stop the local Arm and remove its
entry and redeploy. GitHub key removal alone can take 15 minutes. Accepted
work may continue. Review SSH access separately before retiring a reused key.

To undo a release, restore the previous image pin and compatible configuration
without reverting credentials or reinstating revoked users or machines.
Run from the controller with the same SOPS environment and the previous archive.
Drain the queue and save task IDs first. For the pre-upgrade Head (`ddd4916`),
use `c568e3a` as `GOOD_INFRA_COMMIT`. The updated Arm can reconnect
to that Head without queue or title support. To roll
back the M4 too, wait for its turns to finish and restore `32be98e`. Keep
the same workspace settings and remove any explicit `turn_timeout` first.
For older v4-only and v3 releases use `307420d` and `d866a37` respectively.
Finish any worktree tasks before reverting to a release without v5 support.

```bash
git restore --source="$GOOD_INFRA_COMMIT" -- apps/krakestra/compose.yml
ansible-playbook -i inventory/hosts.yml playbooks/krakestra.yml --limit apps-ovh
```

To remove the public route, take an OVH root shell. Confirm the saved
`production.env.*~` backup matches the current release and all earlier
overlays except Krakestra. If the stack has moved on, move the Head overlay
aside and rerun current WordPress preparation instead of restoring old paths.
Keep the full Caddy data directory and all other networks.

```bash
K=/opt/bedrin-infra/krakestra
P=/opt/bedrin-infra/wordpress-production
mv "$K/caddy-compose.yml" "$K/caddy-compose.yml.disabled"
install -m 600 "$REVIEWED_ENV_BACKUP" "$P/production.env"
docker compose --project-directory "$P" --env-file "$P/production.env" config --quiet
```

Run the [Caddy validation and Caddy-only recreation](#caddy-and-the-shared-proxy-network)
above, confirm the other sites, then `systemctl disable --now bedrin-krakestra`.
Keep the SOPS file and old images for recovery. Never stop the shared stack.
Before first activation there is no route to roll back. Remove only the
unused bridge and move the staged directory aside in an OVH root shell.

```bash
K=/opt/bedrin-infra/krakestra
test ! -e "$K/head.env" && test ! -e "$K/caddy-compose.yml" &&
  docker network rm bedrin-krakestra_proxy && mv "$K" "$K.staged-$(date -u +%Y%m%dT%H%M%SZ)"
```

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
netfilter integration, stateful filtering **off**, **accepted subnet routes**,
no accepted DNS, selected exit node or Tailscale SSH. `RouteAll:true` is required
for the approved JetKVM route. The OVH exact-IP Plex/JetKVM grants are additional
to its rescue-console tower grant; `tailscale.json` now matches the owner-confirmed
console export, with ASUS TCP22 retained pending separate approval. `playbooks/tailscale.yml --limit apps-ovh` installs
without authenticating; manual authentication/recovery is in DR.

The shared `inet bedrin_rescue` INPUT/FORWARD/OUTPUT hooks run at priority -10,
before normal Docker/Tailscale rules. They classify AWG `.18` on `br-awg-out` first, permitting its approved
Plex/JetKVM/tower flows and public IPv4. They preserve replies, allow Warpgate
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
rules. Full teardown requires checking/stopping **all** consumers, including the active
AmneziaWG service, before disabling Tailscale/guard or deleting only this table.
Never flush global rules, change firewall backends or restart Docker to apply it.
On isolation failure, stop and obtain incident-action approval. Re-enabling
Tailscale stateful filtering is a proposed containment action, not a substitute
for the guard; it may interrupt Docker-to-tailnet traffic. Existing conntracked flows may survive.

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

DigitalOcean retirement is owner-managed separately. On 18 October2026 the owner
confirmed all DO workloads powered off, DNS migrated to Cloudflare/Hover and
`sniffy-static-website` moved to Cloudflare. Do not restart Droplet `53782542`
(`178.62.36.139`) or treat DO DNS/App Platform as active dependencies. Preserve
verified recovery archives before separately approved deletion; retained resources
and remaining billing still need confirmation. Active domain auto-renewal is
enabled everywhere per owner. Legacy apex/`mail.bedrin.me` A records still point
to the old DO IP and require a separate DNS review.
Mail `admin@bedrin.me` has moved to iCloud+; do not undo email-verification DNS.
Legacy archive requirements and recovery locations remain in DR.
