# Disaster recovery

Preserve surviving data first; use an approved window and a disposable/new host.
Never overwrite an unexpected database or immutable release ID. VPS bootstrap is
below; use [OPERATIONS](OPERATIONS.md) for routine deployment and
[INVENTORY](INVENTORY.md) for evidence/account unknowns. All modifying commands
here are for a separately approved incident/rebuild, not the read-only audit.

## Recovery materials and limits

AmneziaWG is live on OVH UDP585 with MTU1280. Recovery inputs are the existing
`secrets/amneziawg.sops.yml`, separate age identity, Compose/templates, startup
script, guard and the Git-managed `apps/amneziawg/public-compose.yml`. Preserve
all server/header-protection/device keys and PSKs. `playbooks/amneziawg.yml`
prepares the bridge, files and unstarted unit. Normal OVH inventory explicitly
sets `amneziawg_public_enabled:true`, copying that exact public UDP585 binding
to `/opt/bedrin-infra/amneziawg/compose.override.yml` (root:root0600).

For **private recovery**, pass `-e '{"amneziawg_public_enabled":false}'`; this
removes the public overlay and validates the base-only configuration. It does
not stop or reconfigure an already running container. For approved production
restoration, restore `true`, validate the complete configuration, and activate
only after the guard/routes/grants checks. The service uses default Compose
base+override discovery; using only `-f compose.yml` omits the public listener.
On a replacement **different IP**, review the guard's hardcoded public endpoint,
this binding, client endpoint and exact-IP tailnet grants together before public
activation. Do not deploy the current guard unchanged and assume AWG will work.
After preparing SOPS-backed files on the approved host, verify guard/bridge,
route acceptance, scoped grants and upstream configuration first, then enable
only AWG with systemd. No imported profile replacement is needed when keys and
endpoint remain unchanged. Family package publication remains in CLIENTS; this
procedure does not automatically publish/decrypt invitations. Full restore and
client IPv6/DNS leak prevention remain unrehearsed.

Use **iCloud Drive / Binaries / Backups**, locally:
`$HOME/Library/Mobile Documents/com~apple~CloudDocs/Binaries/Backups`.

| Directory | Required contents / purpose |
| --- | --- |
| `wordpress-production-20261015` | Accepted `wordpress-20261015-media02.tar.gz`, encrypted `production-final-embeds.sql.gz.age`, recovered GIF delta, `release-inputs.tar.gz.age`, encrypted current/historical repository snapshots, nonsecret `production-vars.json`, `SHA256SUMS` |
| `do-wordpress-20261014T165611Z` | Original encrypted SQL/full webroot/config/source images and manifests. Source uploads come from here; all original 2,042 uploads were unchanged at cutover. |
| `wordpress-recovery-kit-20261014T223833Z` | Encrypted application assets, exact amd64 WordPress/PHP/MySQL/Caddy images, original repository snapshot and manifests |

`apps/wordpress/release.yml` pins accepted versions/archive hashes;
`release-inputs.sha256` pins the 74 build inputs, including theme/plugin ZIPs,
fonts, WP-CLI and cache. MU plugins, corrected Resend source and the theme patch
are in Git. No required code relies solely on a temporary folder or Docker cache.

This checkpoint predates later live writes: preserve newer posts/comments/media.
Expected: 23 published posts + four drafts, three pages, 236 attachments, seven
sliders, 3,594 pending comments. Restore the recovered GIF too; it has no attachment record.

Keep SOPS ciphertext in Git/snapshots and the age identity **separately**:
`$HOME/Library/Application Support/sops/age/keys.txt` (0600); do not replace it.
Confirm remote iCloud sync and independent age/SSH/provider/DNS/Apple/Resend MFA
recovery. Never put private keys/plaintext secrets in Git or application servers.

OVH Automated Backup Standard is the documented steady-state provider backup.
OWNER last confirmed point: **16 October2026 23:14** (timezone unspecified).
Not independently panel-verified in this audit; confirm latest success/retention.
Provider retention/access/live-VM SQL consistency are not guarantees; keep the independent checkpoint.

## Krakestra Head recovery

Keep the accepted Git revision of both repositories, the Mac's saved amd64
archive, the latest encrypted `secrets/krakestra.sops.yml` and an independent
age backup. Preserve the GitHub OAuth App, MFA recovery and the Mac's local
identity and Codex history separately. Never transfer an Arm or age private key.

1. Follow section D below through WordPress, the active shared guard, public
   Warpgate and Connect. Leave Krakestra out of the private phase. On a clean
   host the missing Krakestra overlay lets Caddy start without Head. If restoring
   a VM snapshot check for a stale overlay or an already enabled service before
   reconnecting it. Only one Head should serve the public name.
2. Verify ens3, the free `172.30.254.24/29` and `172.30.254.32/29` ranges, public
   DNS, Caddy storage, all existing sites and independent SSH access. A changed
   interface requires updating the Head filter. A changed public IP needs
   separately approved DNS work before the public health check.
3. Use [the Head runbook](OPERATIONS.md#krakestra-head) with the recovery-only
   inventory and `-e @inventory/group_vars/ovh.yml`. Rebuild the pinned release
   if the archive is unavailable. Reuse the same secrets, issuer, Arm pins and
   identities. There is no application data restore. The playbook creates the
   internal bridge before either project attaches to it and enables Head.
4. Verify the public certificate, metadata, challenge, login, reconnected Arm
   and access to a saved task ID. A lost signing key invalidates the signed IDs
   and all sessions. Lost client credentials require rotation as appropriate.
   Recheck work locally before retrying an interrupted request. If the machine
   key was lost, revoke it and explicitly authorize a new public fingerprint.
5. Head cannot restore waiting prompts or job IDs. Check `list_threads` on
   the original Arms and use `get_thread` with saved signed task IDs. Verify
   local history and effects before resubmitting any missing job.

## Personal invitations and lost journals

Recover the current Git checkpoint (including `devices.yml` and
`secrets/invitations.sops.yml`) plus the independently backed-up age identity.
After installing the existing local tools, `./apps/clients/enroll.sh generate-all`
reconstructs both full PDFs and EXACT invitation URLs without server contact.
Completed delivery trees and receipts are not recovery inputs. The encrypted
registry must have been committed/backed up AFTER issuance/revocation; an older
checkpoint cannot know later keys or withdrawals. Never restore old invitation
states over newer revocations.

Legacy recovery: preview `invitations-migrate`, restore missing private materials
from E2EE messages/backups, then explicitly confirm migration. UNKNOWN keys cannot
be recovered from public ciphertext; reissue requires separate explicit confirmation.
Unassigned ID/key history stays encrypted and is never eligible for automatic
assignment, guide generation or publication. Do not guess ownership.

For a pending reissue, `publish-pending` prepares a reviewed static-only draft;
its printed approval command copies through the existing publishing playbook,
without Caddy/Compose preparation or service actions. A durable expected ciphertext
hash resolves publication outcomes after local receipts are lost: the matching
public blob is authenticated and reused; conflicting bytes fail closed. Only exact
public HTTPS verification marks it published. `generate-all` never does.

If SOPS records a pending operation but its local journal is lost, automatic sync
and regeneration STOP. Preserve the current encrypted stores and surviving journals.
First try restoring the exact matching code, `sync-pending.json`, unfinished rollout
directory and encrypted transaction backup; resume the original command/root.
Otherwise use a separately approved reconciliation window:

1. Compare the registry's pending desired inventory, committed `devices.yml` and all
   three SOPS credential sets. Resolve partial/local transactions before any deployment.
2. Run `playbooks/clients-rollout.yml --tags verify` read-only against each of
   `vpn-netcup`, `vpn-cherry`, `apps-ovh` using `inventory/hosts.yml`. Any failure
   requires reviewed reconciliation; do not treat old receipts as proof of readiness.
3. For each known ID, privately authenticate/decrypt the existing ciphertext against
   its SOPS key and device. Publication outcome may be ambiguous. Retain matching live
   blobs; repair confirmed missing ones only with separate approval and fresh nonces.
   Verify actual credential revocation on ALL servers before removing withdrawn blobs
   and confirming HTTPS404. Never reactivate revoked IDs to resolve a retry.
4. Only after these checks, use ordinary SOPS editing to checkpoint the confirmed
   inventory/statuses/publication flags and clear `pending`; retain encrypted history.
   Archive conflicting local journals, back up/commit the encrypted checkpoint, then
   run read-only `sync` followed by `generate-all`. Clearing a marker alone is unsafe.

This is explicit incident reconciliation, not a disaster-recovery rehearsal or an
automatic guarantee of every AWG runtime parameter. PDFs still use weak password
`dima`; protect them and invitation links as credentials.

## Warpgate, network and access recovery

Normal OVH inventory defaults to public mode. For an isolated reconstruction,
load `inventory/group_vars/ovh.yml` explicitly with an external recovery inventory,
then override **both** `warpgate_public_enabled:false` and
`clients_site_enabled:false`, external host `localhost`, port
`18445`. Keep Caddy on its base blog/demo configuration until MFA is verified.

```bash
ansible-playbook -i "$DR/inventory.yml" playbooks/warpgate.yml --limit apps-ovh \
  -e @inventory/group_vars/ovh.yml \
  -e '{"warpgate_public_enabled":false,"clients_site_enabled":false,"warpgate_external_host":"localhost","warpgate_external_port":18445}'
```

1. Preparation creates the shared internal `bedrin-warpgate_proxy` independently
   of either app; incompatible existing settings fail without replacement.
   WordPress preparation also creates it and copies the public trust pin from
   `apps/warpgate/upstream.crt`, without requiring Warpgate/data/health.
2. Restore `/var/lib/bedrin-infra/warpgate` with its **original** SOPS encryption
   key, or reinitialize manually after complete loss. Stop Warpgate before copying
   SQLite/WAL; never restore only a live main DB file. Data is UID/GID 1000, 0700;
   root-owned configuration/key files are root:1000, 0440. Keep old data separately.
3. Before Tailscale/Warpgate: `sudo systemctl enable --now bedrin-ovh-network.service`.
   Warpgate loads/checks it before every start, Docker restart stays `no`.
   Never re-enable obsolete `bedrin-warpgate-filter`. Production guard,
   Tailscale, Warpgate and AWG are currently boot-enabled; restore enablement
   only after the recovery host passes its isolated acceptance gates.
4. Install Tailscale with `playbooks/tailscale.yml --limit apps-ovh` using the
   recovery inventory. Authenticate manually with only `tag:rescue-console`,
   no DNS acceptance, Tailscale SSH, advertised routes or selected exit node.
   Keep `--stateful-filtering=true` and `--netfilter-mode=on` until guard/isolation
   tests pass; then restore accepted **`--accept-routes=true`** and
   `--stateful-filtering=false`. Validate table52 contains JetKVM. Preserve the
   console policy, including OVH exact-IP Plex/JetKVM grants; a newly enrolled
   OVH with a different TS IP needs separately approved exact-IP reconciliation.
   `tailscale.json` matches the owner-confirmed export; compare it with the
   current console before any separately approved restoration/application.

For **empty data only**, after private preparation run official interactive setup
in an OVH root shell; never run it over an existing database:

```bash
cd /opt/bedrin-infra/warpgate
docker compose --env-file compose.env run --rm warpgate --config /data/initial-setup.yaml setup
systemctl start bedrin-warpgate.service
```

Use the OPERATIONS private tunnel; choose your password/TOTP manually. Require
global MFA and HTTP **Password AND OTP**, browser clients/login protection on,
recordings off. Retain `apps/warpgate/SECURITY.md` decisions. Setup writes DB/TLS;
the service uses managed `/etc/warpgate.yaml`, not setup YAML. Recreate admin-only
targets/host pins and the dedicated SSH key/account via OPERATIONS. New keys need
reauthorization; the encryption key alone cannot recreate users/OTP/target credentials.

Before restoring public mode, independently verify any replacement TLS certificate
and update **only its public certificate** in `apps/warpgate/upstream.crt` (SAN
`warpgate.local`). Prepare public guard/config, reload guard, verify negative
paths, then restart Warpgate. Reprepare WordPress with public integration and
recreate only Caddy. Personal SSH/provider access must remain available throughout.

For a forgotten password, use
`docker compose --env-file compose.env exec warpgate warpgate recover-access`.
It adds a password/resets HTTP policy: recheck Password AND OTP. It **does not
bypass MFA or remove a lost OTP**. Without another admin, preserve data/keep public
access off; isolated MFA repair is unrehearsed. Approved private reinitialization
is the fallback. Lost personal SSH: use rescue/password-required sudo or OVH
console/VPS bootstrap below; independently verify replacement host keys.

## VPS bootstrap — approved fresh-host recovery only

Check your actual Mac SSH key is published at https://github.com/bedrin.keys. All servers import **GitHub public keys for `bedrin`** using `ssh-import-id gh:bedrin`; no private key is copied to a VPS. Verify the VPS SSH host-key fingerprint in the provider console (for example, `sudo ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`). For a replacement with a different IP, substitute its approved address in the examples below; these IPs identify the existing hosts.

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

## ASUS subnet router and Tailscale recovery

**Observed, not reconstructed shell history:** ASUS is an Ubuntu26.04 **PN41**,
not Asuswrt/Merlin. Default LAN gateway is192.168.2.1; ASUS is192.168.2.32 on
`enp2s0`. Tailscale1.98.4 comes from official stable Ubuntu APT in
`/etc/apt/sources.list.d/tailscale.sources`, signed by
`/etc/apt/keyrings/tailscale.gpg`. Executables are `/usr/bin/tailscale` and
`/usr/sbin/tailscaled`. The enabled packaged systemd unit reads
`/etc/default/tailscaled`, starts with
`--state=/var/lib/tailscale/tailscaled.state`, and restarts on failure.

The state directory is root0700, state file root0600; never print it or put it
in Git. Preferences are persisted there, not in an Asus router startup script.
Ordinary daemon/OS restart retains them while that storage survives. Reinstall,
state loss or disk replacement requires recovery; no firmware/reboot test was
performed. Exact historical shell commands were not recovered.

Current state: advertisements `0.0.0.0/0`, `::/0`, `192.168.2.132/32`;
accept-routes false, accept-DNS true, no selected exit, SSH false, netfilter on,
subnet SNAT on, stateful filtering off. IPv4/IPv6 forwarding are1, persisted in
`/etc/sysctl.d/99-tailscale.conf`. Live `ts-postrouting` MASQUERADE implements
subnet SNAT. The JetKVM route appears as primary in peer maps and in all VPS
table52; ASUS is an available exit node on the Mac. Approvals are console state,
separate from advertisements. JetKVM itself failed TCP80/443 and LAN neighbor
resolution at audit time; it may simply have been powered off. This is not a
routing-failure diagnosis. Verify physical availability first; end-to-end
WebRTC/UDP media acceptance remains a separate test.

**Approved fresh-ASUS rebuild, not commands to rerun now:**

1. Recover Ubuntu, administrative SSH/sudo and the existing `/data` filesystem
   using the separate `bedrin-asus/ansible` repository. Preserve ext4 data;
   verify disk identity/mount before starting `mediastack`. Never format a disk
   by guessed device name. Restore protected `.env` and application data from a
   verified backup; backup coverage remains TO VERIFY. Its role already installs
   Tailscale and forwarding; default route-management is false, leaving JetKVM
   advertisement a manual dependency. Do not silently enable broader LAN routes.
2. Restore the original node state **only** from an approved protected backup
   with the old node offline, or authenticate a new node interactively. Never run
   duplicate copies of a node identity. No auth key belongs in inventory/logs.
   Example after installation on a fresh, unauthenticated node:

   ```bash
   sudo systemctl enable --now tailscaled
   sudo tailscale up --accept-dns=true --accept-routes=false --ssh=false
   # Complete authentication privately; then restore only observed preferences:
   sudo tailscale set --advertise-exit-node=true \
     --advertise-routes=192.168.2.132/32 --accept-routes=false \
     --accept-dns=true --snat-subnet-routes=true --netfilter-mode=on \
     --stateful-filtering=false --ssh=false --exit-node=
   ```

   These are reproducible recovery commands, not a claim about command history.
   `tailscale set` updates specified preferences only ([official CLI](https://tailscale.com/docs/reference/tailscale-cli)).
   Confirm forwarding file has `net.ipv4.ip_forward=1` and
   `net.ipv6.conf.all.forwarding=1`; the existing sibling role manages it.
3. In the existing tailnet console approve **only** `.132/32` and, if still
   intended, the two exit routes. Do not approve the whole home subnet or the
   sibling repository's historical Windows LAN route proposal. Check node
   ownership/expiry. A changed ASUS TS IP requires reviewed Plex proxy bind,
   narrow grants and VPN allowlist updates; do not broaden grants to bypass it.
4. Check enabled/active `tailscaled`, forwarding values, advertised preferences
   using a whitelist (never raw state), `ip route`/`ts-postrouting` and peer
   primary-route/table52 on each approved VPS. VPS must accept routes. Validate
   JetKVM locally before testing its routed path; then Plex, RDP, permitted UDP
   and negative destinations. Reboot/persistence tests need their own window.

Plex recovery additionally requires `/data`, `mediastack.service`, and enabled
`mediastack-plex-tailscale-proxy.service`: TS100.93.14.16:32000 →127.0.0.1:32400.
UFW allows trusted LAN/tailnet service ports and broad forwarding from tailscale0;
it is not the narrow tailnet grant boundary. Keep console grants and VPS guards.

For rebuilt Netcup/Cherry, install with `playbooks/tailscale.yml` on the selected
approved recovery inventory, authenticate with only `tag:vpn-entry`, then restore
accept-routes true, accept-DNS false, no selected exit/advertisements, SSH false,
netfilter on and observed stateful-off preference. For OVH install/verify the
shared guard and daemon dependency first, using its recovery sequence above.
Do not copy the Mac's age identity to any host or reuse one TS state on two nodes.
Recover current console policy from the owner's verified export; proposed
reconciliation/tightening in ARCHITECTURE remains unapplied.

## A. Provider restore

1. Record restore timestamp/acceptable data loss. Preserve newer data; isolate
   first, because restored Docker/systemd can immediately start public apps.
2. In OVH's VPS Automated Backup panel, choose the reviewed point and Restoration.
   This overwrites the existing system. Review root-password/access choices;
   verify console/SSH identity afterward. Do not improvise raw MySQL repair flags.
3. Mounting a backup copy can aid inspection, but inspect `lsblk -f` first and
   read OVH's reboot/unmount behavior before acting. Do not assume a device name.
4. Verify release/data/network, MySQL recovery, certs, IP/DNS, admin and content
   before reopening writes. Shared Caddy must retain blog/demo/console/Connect as applicable to the restore point.

Never transplant MySQL 5.7 data files into 8.4; use logical recovery.

## B. Recover the accepted modern checkpoint locally

Run Bash from this repository on the Mac with Docker Desktop/age. Use **new
private directories/projects**, never a live or accepted reference database:

```bash
set +x
set -euo pipefail
umask 077
export AGE_IDENTITY="$HOME/Library/Application Support/sops/age/keys.txt"
export SOPS_AGE_KEY_FILE="$AGE_IDENTITY"
STORE="$HOME/Library/Mobile Documents/com~apple~CloudDocs/Binaries/Backups"
export ARTIFACTS="$STORE/wordpress-production-20261015"
export ORIGINAL="$STORE/do-wordpress-20261014T165611Z"
export KIT="$STORE/wordpress-recovery-kit-20261014T223833Z"
export DR="$HOME/Library/Application Support/bedrin-infra/recovery-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -m 700 "$DR"
test -z "${DOCKER_HOST:-}"
test "$(docker --context desktop-linux info --format '{{.Name}}')" = docker-desktop
(cd "$ARTIFACTS" && shasum -a 256 -c SHA256SUMS) > "$DR/current-integrity.log"
(cd "$ORIGINAL" && shasum -a 256 -c SHA256SUMS) > "$DR/original-integrity.log"
(cd "$KIT" && shasum -a 256 -c SHA256SUMS) > "$DR/kit-integrity.log"
mkdir "$DR/release" "$DR/legacy"
tar -xzf "$ARTIFACTS/wordpress-20261015-media02.tar.gz" -C "$DR/release"
(cd "$DR/release" && shasum -a 256 -c FILES.sha256) > "$DR/code-integrity.log"
age -d -i "$AGE_IDENTITY" "$ORIGINAL/wordpress-files.tar.gz.age" | gzip -dc | tar -xpf - -C "$DR/legacy"
age -d -i "$AGE_IDENTITY" "$ARTIFACTS/production-final-embeds.sql.gz.age" | gzip -dc > "$DR/wordpress.sql"
mkdir -p "$DR/uploads/legacy-embeds"
cp -cR "$DR/legacy/wp-content/uploads/." "$DR/uploads/"
age -d -i "$AGE_IDENTITY" "$ARTIFACTS/recovered-gif-hj2RUv1ATEYrm.gif.gz.age" | gzip -dc > "$DR/uploads/legacy-embeds/hj2RUv1ATEYrm.gif"
printf 'a6953e309aac88fe5772cdeea2c7f6674ca17f682f8f2545e3bc1e2ae42ab679  %s\n' "$DR/uploads/legacy-embeds/hj2RUv1ATEYrm.gif" | shasum -a 256 -c -
```

Keep old wp-config/secrets in the protected extraction; never deploy them.
Reserve 10 GB free for extraction, images and independent DB copies.

For native local replay, `apps/wordpress/recovery/compose.yml` retains the tested
loopback-only PHP/DB/Caddy fixture and internal networks. `LOCAL_DIR` holds a
**copied** wordpress tree, logs, wp-cli.phar, local-clone-guards.php and fresh
`db-root-password`, `db-password`, `admin-password` files. Supply an isolated
wp-config with local URLs, fresh salts, `BEDRIN_STAGING=true`, Resend disabled,
cron and automatic updates off. Use serialization-aware WP-CLI search-replace
on this DB only, excluding GUIDs, before browsing. Never reuse production secrets.
Mount code read-only, uploads/config separately; set exact `MYSQL_IMAGE`/
`WORDPRESS_IMAGE` and platforms from Compose or verified image aliases.
Start only DB; import with an **explicit database argument**:

```bash
# Set LOCAL_DIR, exact image variables and LOCAL_PORT; use a fresh project name.
docker --context desktop-linux compose -p wordpress-recovery \
  -f apps/wordpress/recovery/compose.yml up -d --wait db
cat "$DR/wordpress.sql" | docker --context desktop-linux compose -p wordpress-recovery \
  -f apps/wordpress/recovery/compose.yml exec -T db sh -c \
  'MYSQL_PWD="$(cat /run/secrets/db_root_password)" exec mysql -uroot --default-character-set=utf8mb4 wordpress'
```

Validate DB/media/config before PHP. `recovery/mysql57.compose.yml` is only for
original 5.7 recovery, using its separate RECOVERY_DIR/root-secret contract.
If all modern checkpoints are lost, the kit's historical repo contains the matching
source-to-modern replay guide; decrypt separately, never over current production.

## C. Rebuild code independently

Redeploy the accepted archive; changed code needs a new ID/hash. Tar timestamps
can change hashes despite identical files; compare contents/manifests:

```bash
# DR and ARTIFACTS set above. INPUT is verified, immutable upstream material.
export INPUT="$DR/inputs"
export RELEASE="$DR/rebuilt"
mkdir -p "$INPUT" "$RELEASE/wordpress" "$RELEASE/tools"
age -d -i "$AGE_IDENTITY" "$ARTIFACTS/release-inputs.tar.gz.age" | gzip -dc | tar -xpf - -C "$INPUT"
(cd "$INPUT" && shasum -a 256 -c FILES.sha256) > "$DR/build-input-checks.log"
# If registry access is unavailable, load the preserved amd64 image kit and use
# its matching bedrin-dr:wordpress-7.1.3-php8.3 alias, verified against its manifest.
docker --context desktop-linux create --name "wordpress-code-$(date +%s)" \
  --platform linux/amd64 --entrypoint true \
  wordpress:7.1.3-php8.3-apache@sha256:81a34254acaa6ff3b9a67268c2745e9a041c4094cbe5ccd35b75ed3bbdc033b5 > "$DR/core.id"
docker --context desktop-linux cp "$(cat "$DR/core.id"):/usr/src/wordpress/." "$RELEASE/wordpress/"
cp -R "$INPUT/yosemite-lite" "$RELEASE/wordpress/wp-content/themes/"
patch --dry-run --batch -F 0 -p1 -d "$RELEASE/wordpress" < apps/wordpress/theme-compat.patch
patch --batch -F 0 -p1 -d "$RELEASE/wordpress" < apps/wordpress/theme-compat.patch
for plugin in contact-form-7 disqus-comment-system insert-headers-and-footers ml-slider scripts-n-styles wordpress-importer resend; do
  unzip -q "$INPUT/plugins/$plugin.zip" -d "$RELEASE/wordpress/wp-content/plugins"
done
cp apps/wordpress/overrides/resend/wp-mail.php "$RELEASE/wordpress/wp-content/plugins/resend/wp-mail.php"
mkdir -p "$RELEASE/wordpress/wp-content/mu-plugins" "$RELEASE/wordpress/wp-content/uploads"
cp apps/wordpress/mu-plugins/* "$RELEASE/wordpress/wp-content/mu-plugins/"
cp -R "$INPUT/extras/local-assets" "$RELEASE/wordpress/"
cp -R "$INPUT/extras/HTML" "$RELEASE/wordpress/wp-content/plugins/ml-slider/lib/htmlpurifier/library/MSHTMLPurifier/DefinitionCache/Serializer/"
cp "$INPUT/extras/.htaccess" "$INPUT/extras/wp-config.php" "$RELEASE/wordpress/"
cp "$INPUT/extras/wp-cli.phar" "$RELEASE/tools/"
(cd "$RELEASE" && shasum -a 256 -c "$DR/release/FILES.sha256") > "$DR/rebuild-content-check.log"
find "$RELEASE" -type d -exec chmod 755 {} +
find "$RELEASE" -type f -exec chmod 644 {} +
(cd "$RELEASE" && find wordpress tools -type f -exec shasum -a 256 {} \; > FILES.sha256)
COPYFILE_DISABLE=1 tar --no-xattrs --no-acls -czf "$DR/rebuilt.tar.gz" -C "$RELEASE" wordpress tools FILES.sha256
shasum -a 256 "$DR/rebuilt.tar.gz"
```

Resend's override includes license/provenance; keep the theme patch. Current
content repairs are in encrypted SQL. Never replay historical post bodies over
newer editorial changes. Preserve source containers/artifacts; no prune is needed.

## D. Fresh production host — approved incident only

1. Use Ubuntu 26.04 amd64 and the VPS bootstrap below; verify the
   host key through OVH console. Keep initial access until independent SSH/sudo works.
2. Create a **recovery-only inventory** using group `ovh`, host `apps-ovh`, and
   the replacement IP. Never run recovery through the repository's all-host command.
   Reuse `playbooks/ovh.yml` and its shared Docker task.

   ```bash
   RECOVERY_IP=REPLACE_WITH_NEW_HOST
   test "$RECOVERY_IP" != REPLACE_WITH_NEW_HOST
   case "$RECOVERY_IP" in 57.131.201.160|178.62.36.139|159.195.124.38|88.216.62.157) echo 'Use a new recovery host'; exit 1;; esac
   cat > "$DR/inventory.yml" <<YAML
   all:
     vars:
       ansible_user: bedrin
       ansible_python_interpreter: /usr/bin/python3
     children:
       ovh:
         hosts:
           apps-ovh:
             ansible_host: $RECOVERY_IP
   YAML
   ansible-playbook -i "$DR/inventory.yml" playbooks/ovh.yml --limit apps-ovh -e @inventory/group_vars/all.yml
   ```

3. Restore SOPS from Git/current snapshot; reuse known credentials only for a new
   DB. Rotation after compromise is separate; never replace a live DB's password files.
4. Restore Sniffy with `playbooks/sniffy.yml` against that recovery inventory
   first. If its registry image is unavailable, WordPress needs only the empty
   external network, created once before Caddy:

   ```bash
   sudo docker network create --label com.docker.compose.project=bedrin-sniffy \
     --label com.docker.compose.network=demo bedrin-sniffy_demo
   ```

   Only if absent. The demo returns 502 until its pinned image/service is restored.
   Registry availability remains a Sniffy recovery dependency; no valuable DB to copy.
5. Generate nonsecret release vars with the **local archive's current path**,
   accepted ID/hash from release.yml, owned ACME email, and initially
   `wordpress_resend_enabled:false`, `wordpress_cron_enabled:false`, and explicitly
   `warpgate_public_enabled:false` **and `clients_site_enabled:false`** until
   private Warpgate MFA recovery is complete. Use
   `wordpress_offline_images:true` only with the verified preserved aliases
   (WordPress/MySQL/Caddy); the playbook then writes `pull_policy: never` overrides.
   Prepare via `playbooks/wordpress-production.yml` using the recovery inventory.

   ```bash
   jq --arg archive "$ARTIFACTS/wordpress-20261015-media02.tar.gz" \
     '.wordpress_release_archive=$archive | .wordpress_resend_enabled=false | .wordpress_cron_enabled=false | .warpgate_public_enabled=false | .clients_site_enabled=false' \
     "$ARTIFACTS/production-vars.json" > "$DR/production-vars.json"
   ansible-playbook -i "$DR/inventory.yml" playbooks/wordpress-production.yml \
     --limit apps-ovh -e @inventory/group_vars/ovh.yml -e "@$DR/production-vars.json"
   ```

6. Start **DB only**, restore into the new empty `wordpress` schema and copy
   recovered uploads. The SQL checkpoint has no USE statement, so select the schema.
   These commands are for the approved new host, never current production:

   ```bash
   P=/opt/bedrin-infra/wordpress-production
   ssh "bedrin@$RECOVERY_IP" "sudo -n docker compose --project-directory $P --env-file $P/production.env up -d --wait db"
   cat "$DR/wordpress.sql" | ssh "bedrin@$RECOVERY_IP" "sudo -n docker compose --project-directory $P --env-file $P/production.env exec -T db sh -c 'MYSQL_PWD=\"\$(cat /run/secrets/db_root_password)\" exec mysql -uroot --default-character-set=utf8mb4 wordpress'"
   COPYFILE_DISABLE=1 tar --no-xattrs --no-acls -czf "$DR/uploads.tar.gz" -C "$DR/uploads" .
   cat "$DR/uploads.tar.gz" | ssh "bedrin@$RECOVERY_IP" 'sudo -n tar --no-overwrite-dir --no-same-owner -xzf - -C /var/lib/bedrin-infra/wordpress-production/uploads'
   ansible -i "$DR/inventory.yml" apps-ovh -b -m ansible.builtin.file \
     -a 'path=/var/lib/bedrin-infra/wordpress-production/uploads owner=33 group=33 recurse=true state=directory'
   ```

   Run native SQL `CHECK TABLE` on all application tables (the pinned 8.4 image
   does not include the `mysqlcheck` executable), SELECT-only `apps/wordpress/recovery/counts.sql`, all upload
   hashes/attachment paths, GIF digest, release manifest and PHP logs must pass.
   Do not drop an unexpected existing schema or import MySQL system users/files.
7. Obtain explicit public-service/DNS approval. Stock Caddy requires public 80/443
   and CA-visible DNS. Preserve MX/SPF/DKIM/DMARC and the static Sniffy site now
   hosted on Cloudflare (owner-confirmed; not the retired DO App Platform).
   Start/enable `bedrin-wordpress-production.service` only after data passes;
   verify trusted certificates, HTTP/www redirects and both application routes.
8. Enable approved mail/visitor cron through normal preparation + WordPress-only
   recreation, verify owner admin/edit/media/slider/mobile behavior. Reset/test mail
   only to the approved owner's mailbox, never Olga. Preserve any newer writes.
   Recover Warpgate using its section above. After private acceptance, discard
   private overrides and prepare the normal public configuration. WordPress
   preparation creates the shared rescue bridge even if Warpgate is still stopped;
   only the console route returns 502 until it starts. Never keep temporary private
   recovery vars in the normal production command.

Keep Caddy certificate storage. DNS rollback alone discards newer writes;
preserve/reconcile them through a compatible schema.

## E. Approved manual backup and remaining legacy archives

For approved maintenance, freeze WordPress writes, keep MySQL running, stream
encrypted SQL/uploads off-server and resume WordPress promptly. Choose the host explicitly:

```bash
set +x
set -euo pipefail
umask 077
TARGET_IP=REPLACE_WITH_APPROVED_IP
test "$TARGET_IP" != REPLACE_WITH_APPROVED_IP
MANUAL="$HOME/Library/Application Support/bedrin-infra/backups/manual-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -m 700 "$MANUAL"
recipient="$(age-keygen -y "$AGE_IDENTITY")"
P=/opt/bedrin-infra/wordpress-production
ssh "bedrin@$TARGET_IP" "sudo -n docker compose --project-directory $P --env-file $P/production.env stop wordpress"
ssh "bedrin@$TARGET_IP" "sudo -n docker compose --project-directory $P --env-file $P/production.env exec -T db sh -c 'MYSQL_PWD=\"\$(cat /run/secrets/db_root_password)\" exec mysqldump -uroot --single-transaction --quick --default-character-set=utf8mb4 --set-gtid-purged=OFF --no-tablespaces --routines --events --triggers --hex-blob --databases wordpress'" \
  | gzip -1 | age -r "$recipient" > "$MANUAL/wordpress.sql.gz.age.partial"
ssh "bedrin@$TARGET_IP" 'sudo -n tar --numeric-owner --acls --xattrs -C /var/lib/bedrin-infra/wordpress-production/uploads -cpf - .' \
  | gzip -1 | age -r "$recipient" > "$MANUAL/uploads.tar.gz.age.partial"
ssh "bedrin@$TARGET_IP" "sudo -n docker compose --project-directory $P --env-file $P/production.env up -d --wait wordpress"
```

If capture fails before resume, manually resume **only WordPress** using the last
command. Keep partial artifacts; diagnose and verify age/gzip/tar integrity before
renaming to completed files. Capture frozen counts/upload hashes, release/config
and SOPS (encrypted), UTC interval/method; checksum, copy independently and test
restore before acceptance. Never archive live raw MySQL files as logical recovery.

All DigitalOcean workloads are already powered off per owner confirmation on
18 October2026; DNS moved to Cloudflare/Hover and static Sniffy to Cloudflare.
Do not start old services for this audit. Before separately approved deletion,
verify existing encrypted archives cover Ghost `/var/data/var/lib/ghost` (SQLite), Mailu
`/mailu/{mail,data,dkim,certs,redis,filter,webmail,overrides}`, anonymous IMAP `/data`
volume `b0b7eb0b21e7253a4f067df2598196a02bf14fb7104712c2fc2dce197f435ddc`,
SMTP `/data` volume `bc51fc7f77e5fea26981e70d22c731ce941380ec1abb98bb4626150432743b48`,
bot `/var/data/alerts-email-bot/chats`, custom bot image/source, proxy volumes,
all nonempty unidentified historical volumes and relevant root/home/system
configuration. Handle keys/Docker credentials/env files only in encrypted archives.
If archives are incomplete, agree a separately approved offline capture/recovery
procedure; do not automatically restart the Droplet. An online tar alone is
insufficient. Verify SQLite integrity/representative recovery and independent
copy before deletion. DigitalOcean retirement is managed separately by the owner.

## Recovery limits and configuration rollback

Controlled OVH reboot tests previously passed. The read-only audit did not repeat
them; a reboot test is not a full disaster-recovery rehearsal.

Verify 12 tables, 236 attachments, 2,042 original uploads, recovered GIF and 5,755
release files. Provider/fresh-VPS/lost-OTP repair remains unrehearsed; confirm
iCloud sync, independent key/MFA recovery and a recent OVH restore point.

Configuration rollback archive on OVH:
`/var/lib/bedrin-infra/rollback/warpgate-public-20261016/configuration.tar`, paired
with `SHA256SUMS`. A verified copy is under the Mac's
`~/Library/Application Support/bedrin-infra/warpgate-public-20261016/`.
It contains **pre-public, pre-AWG/Connect configuration**, not application data.
Verify `SHA256SUMS` and extract to a separate protected directory for comparison,
not directly over `/`. Its old `production.env` removes newer overlays; its guard
predates AWG. Applying those blindly to the current running system can remove
service isolation or break the portal/AWG. Preserve the original archive, but
use a current matched snapshot of wrappers, complete Compose environment and
shared guard for a current rollback. OVH also has Connect rollback directories
under `/var/lib/bedrin-infra/rollback`; existence was observed, not restore-tested.
Recreate only the affected service after approval/native validation. When
returning Warpgate to private mode, remove forwarded-header trust **before**
relaxing the host OUTPUT gate; keep AWG and Tailscale guard coverage throughout.

Older procedures are preserved in `historical-repository.tar.gz.age` in the
production artifact directory. Decrypt into a **separate** private tree; never
overlay it on current production or reset newer Git work/data.
