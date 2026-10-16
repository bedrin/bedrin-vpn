# Disaster recovery

Preserve surviving data first; use an approved window and a disposable/new host.
Never overwrite an unexpected database or immutable release ID. See [README](README.md)
for bootstrap/VPNs and [OPERATIONS](OPERATIONS.md) for routine deployment.

## Recovery materials and limits

AmneziaWG is prepared locally only, with no approved deployment or public port.
Its recovery inputs are `secrets/amneziawg.sops.yml`, the separate existing age
identity, Compose/templates and the shared guard. Preserve original server,
header-protection and device keys; an interface has no persistent runtime state.
After recovery approval, use `playbooks/amneziawg.yml` against the recovery
inventory to recreate its dedicated bridge, root-only config and unstarted unit.
Do not enable it before the shared guard's AWG chain and scoped tailnet grants/
JetKVM route are verified. The base Compose still publishes no UDP port.
Export client profiles locally with `--tags profiles`; changing server/header
keys requires redistributing profiles. Roll back by stopping only AWG before
restoring the shared policy; keep Warpgate/Tailscale protection in place. See
the short AmneziaWG section in OPERATIONS for activation gates and revocation.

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

OVH Automated Backup Standard is the only steady-state backup. Last confirmed
point: Oct 14 2026 23:15, before cutover; confirm a successful newer point manually.
Provider retention/access/live-VM SQL consistency are not guarantees; keep the independent checkpoint.

## Warpgate, network and access recovery

Normal OVH inventory defaults to public mode. For an isolated reconstruction,
load `inventory/group_vars/ovh.yml` explicitly with an external recovery inventory,
then override `warpgate_public_enabled:false`, external host `localhost`, port
`18445`. Keep Caddy on its base blog/demo configuration until MFA is verified.

```bash
ansible-playbook -i "$DR/inventory.yml" playbooks/warpgate.yml --limit apps-ovh \
  -e @inventory/group_vars/ovh.yml \
  -e '{"warpgate_public_enabled":false,"warpgate_external_host":"localhost","warpgate_external_port":18445}'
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
   Never re-enable obsolete `bedrin-warpgate-filter`; boot enablement needs approval.
4. Install Tailscale with `playbooks/tailscale.yml --limit apps-ovh` using the
   recovery inventory. Authenticate manually with only `tag:rescue-console`, no
   DNS/subnet-route acceptance, Tailscale SSH, advertised routes or exit node.
   Keep `--stateful-filtering=true` and `--netfilter-mode=on` until guard/isolation
   tests pass; then restore the accepted OVH-only `stateful-filtering=false`.
   Preserve the narrow tower TCP3389 grant and other tailnet policy unchanged.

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
console/README bootstrap; independently verify replacement host keys.

## A. Provider restore

1. Record restore timestamp/acceptable data loss. Preserve newer data; isolate
   first, because restored Docker/systemd can immediately start public apps.
2. In OVH's VPS Automated Backup panel, choose the reviewed point and Restoration.
   This overwrites the existing system. Review root-password/access choices;
   verify console/SSH identity afterward. Do not improvise raw MySQL repair flags.
3. Mounting a backup copy can aid inspection, but inspect `lsblk -f` first and
   read OVH's reboot/unmount behavior before acting. Do not assume a device name.
4. Verify release/data/network, MySQL recovery, certs, IP/DNS, admin and content
   before reopening writes. Shared Caddy must retain both apps.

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

1. Use Ubuntu 26.04 amd64 and README's `bedrin`/GitHub-key bootstrap; verify the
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
   `warpgate_public_enabled:false` until private Warpgate MFA recovery is complete. Use
   `wordpress_offline_images:true` only with the verified preserved aliases
   (WordPress/MySQL/Caddy); the playbook then writes `pull_policy: never` overrides.
   Prepare via `playbooks/wordpress-production.yml` using the recovery inventory.

   ```bash
   jq --arg archive "$ARTIFACTS/wordpress-20261015-media02.tar.gz" \
     '.wordpress_release_archive=$archive | .wordpress_resend_enabled=false | .wordpress_cron_enabled=false | .warpgate_public_enabled=false' \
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
   and CA-visible DNS. Preserve MX/SPF/DKIM/DMARC and static Sniffy App Platform.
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

Before DO deletion, archive Ghost `/var/data/var/lib/ghost` (SQLite), Mailu
`/mailu/{mail,data,dkim,certs,redis,filter,webmail,overrides}`, anonymous IMAP `/data`
volume `b0b7eb0b21e7253a4f067df2598196a02bf14fb7104712c2fc2dce197f435ddc`,
SMTP `/data` volume `bc51fc7f77e5fea26981e70d22c731ce941380ec1abb98bb4626150432743b48`,
bot `/var/data/alerts-email-bot/chats`, custom bot image/source, proxy volumes,
all nonempty unidentified historical volumes and relevant root/home/system
configuration. Handle keys/Docker credentials/env files only in encrypted archives.
Agree SQLite/Redis/mail consistency/quiescence with approval; an online tar alone
is insufficient. Verify SQLite integrity/representative recovery and independent
copy before deletion. DigitalOcean retirement is managed separately by the owner.

## Recovery limits and configuration rollback

Verify 12 tables, 236 attachments, 2,042 original uploads, recovered GIF and 5,755
release files. Provider/fresh-VPS/lost-OTP repair remains unrehearsed; confirm
iCloud sync, independent key/MFA recovery and a recent OVH restore point.

Configuration rollback archive on OVH:
`/var/lib/bedrin-infra/rollback/warpgate-public-20261016/configuration.tar`, paired
with `SHA256SUMS`. A verified copy is under the Mac's
`~/Library/Application Support/bedrin-infra/warpgate-public-20261016/`.
It contains pre-public config, not application data. In an approved root shell:

```bash
cd /var/lib/bedrin-infra/rollback/warpgate-public-20261016
sha256sum -c SHA256SUMS
tar -C / -xpf configuration.tar opt/bedrin-infra/wordpress-production/production.env opt/bedrin-infra/wordpress-production/Caddyfile opt/bedrin-infra/wordpress-production/compose.yml
docker compose --project-directory /opt/bedrin-infra/wordpress-production --env-file /opt/bedrin-infra/wordpress-production/production.env up -d --no-deps --pull never caddy
# Verify blog/demo HTTPS. Then remove forwarded-header trust before relaxing OUTPUT.
tar -C / -xpf configuration.tar opt/bedrin-infra/warpgate/warpgate.yaml
systemctl restart bedrin-warpgate.service
# Verify private HTTPS/trust off first.
tar -C / -xpf configuration.tar opt/bedrin-infra/network/filter.nft
systemctl reload bedrin-ovh-network.service
```

Older procedures are preserved in `historical-repository.tar.gz.age` in the
production artifact directory. Decrypt into a **separate** private tree; never
overlay it on current production or reset newer Git work/data.
