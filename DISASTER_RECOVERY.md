# Disaster recovery

Current application source is `apps/wordpress/` and `apps/sniffy/`; operational
policy and DigitalOcean retirement gates are in [OPERATIONS.md](OPERATIONS.md).
All server restores, deployments, DNS changes and email tests require incident
approval. Preserve surviving data first. Recovery rehearsals below used
disposable local copies; current installation gates are in OPERATIONS.md.

## Recovery materials and limits

Use **iCloud Drive / Binaries / Backups**, locally:
`$HOME/Library/Mobile Documents/com~apple~CloudDocs/Binaries/Backups`.

| Directory | Required contents / purpose |
| --- | --- |
| `wordpress-production-20261015` | Accepted `wordpress-20261015-media02.tar.gz`, encrypted `production-final-embeds.sql.gz.age`, recovered GIF delta, `release-inputs.tar.gz.age`, encrypted current/historical repository snapshots, nonsecret `production-vars.json`, `SHA256SUMS` |
| `do-wordpress-20261014T165611Z` | Original encrypted SQL/full webroot/config/source images and manifests. Source uploads come from here; all original 2,042 uploads were unchanged at cutover. |
| `wordpress-recovery-kit-20261014T223833Z` | Encrypted application assets, exact amd64 WordPress/PHP/MySQL/Caddy images, original repository snapshot and manifests |

`apps/wordpress/release.yml` identifies accepted versions/archive hashes;
`release-inputs.sha256` pins 74 build inputs (original theme, seven plugin ZIPs,
fonts, WP-CLI, .htaccess, mount placeholder and MetaSlider cache). These are
preserved encrypted outside Git rather than vendoring upstream projects. The
small MU plugins/corrected Resend source and one theme patch live in the repo.
Fonts also exist in both the accepted release and original independent kit.
No application code depends solely on a disposable directory or Docker cache.

The current data checkpoint reflects the accepted morning cutover/media repairs,
not later live writes. Preserve newer OVH comments/posts/media before any rollback.
Restore original 23 published posts + four drafts, three pages, 236 attachments,
seven sliders and 3,594 pending comments for this checkpoint; production may now
have more. The recovered GIF is not a Media Library attachment: restore it too.

The SOPS files are encrypted in the repository/current repository snapshot.
Keep the **age identity separately**, not alongside ciphertext in plaintext:
`$HOME/Library/Application Support/sops/age/keys.txt` (0600). Do not generate a
replacement key. Independent key recovery and completed iCloud upload require
owner confirmation; local checksum verification does not prove remote sync.
Preserve SSH identities and provider/DNS/Apple/Resend account MFA recovery too.
Private keys and plaintext secrets never belong in Git or on application servers.

No new backup system: OVH Automated Backup Standard remains the steady-state
provider backup. Last owner-confirmed point: Oct 14 2026 23:15, before cutover.
Confirm a successful post-cutover point manually. Provider retention/account
availability and live-VM SQL consistency are not guarantees. The encrypted
independent checkpoint is a separate recovery source, not continuous replication.

## Rescue console recovery

Warpgate source is `apps/warpgate/compose.yml` plus `playbooks/warpgate.yml`
and `playbooks/files/bedrin-{warpgate,ovh-network}.service`;
`playbooks/templates/ovh-network.nft.j2` owns only the `inet bedrin_rescue` table
(the existing name is retained for atomic replacement). The encryption key is
in `secrets/warpgate.sops.yml`. Restore the guard before either Tailscale or
Warpgate starts; its persistent file is `/opt/bedrin-infra/network/filter.nft`.
The shared-guard handover passed Checkpoint 2A; the old loader is disabled/inactive.
See OPERATIONS for its preserved rollback archive. Do not enable both old and new
policy loaders at boot. Stopping Warpgate alone leaves Tailscale/guard running;
shared-network teardown requires checking and stopping every consumer first,
including any future AmneziaWG service.
Checkpoint 2B validated OVH-only `stateful-filtering=false` with normal netfilter
and the narrow tower TCP3389 grant. On fresh recovery keep stateful filtering
enabled until the shared guard and isolation checks pass. To block new forwarded
connections, use `sudo tailscale set --stateful-filtering=true`; this does not
terminate existing conntracked sessions. Warpgate-only shutdown leaves the shared
guard and Tailscale running, as documented in OPERATIONS.
Docker never autostarts Warpgate; systemd requires and reloads the guard first.
After approved recovery, keep native ports unpublished and validate the private
tunnel/MFA before any public activation or startup enablement. Public Caddy
integration was activated on 2026-10-16; Warpgate boot startup remains disabled.
Fresh recovery must establish private authentication/targets first, then follow
OPERATIONS public-mode flags and guard checks, recopy the public upstream
certificate and attach only Caddy to the rescue proxy network. Do not restore
forwarded-header trust without its host/forwarding access gates. Accepted session
and RDP decisions are in `apps/warpgate/SECURITY.md` and must remain unchanged.
No separate backup service is planned. Existing OVH protection may help, but
complete loss of `/var/lib/bedrin-infra/warpgate` can require manual recreation
of users, TOTP enrollment, target roles, host-key pins and target credentials.
New SSH client keys must be reauthorized on targets; the encryption key alone
cannot reconstruct lost SQLite state. Keep independent personal/provider access.

For surviving data, preserve it before repair; SQLite uses WAL, so do not copy
only its main file while running. Any approved restore must pair data with its
original encryption key. Never overwrite an existing key with a newly generated
one. Do not copy the local PoC into production or recover by resetting targets.
Official `recover-access` adds a password and resets the user's HTTP auth policy;
in 0.29.2 it does not remove OTP credentials or override global MFA Require.
Rehearse this on a disposable copy before activation. A lost-OTP incident may
need privileged, isolated MFA-policy repair and fresh enrollment; never expose
the public console with MFA relaxed. Full loss can instead use fresh setup and
manual reconfiguration, with explicit incident approval. No restore is tested
by private installation. See the activation gates and scoped rollback in OPERATIONS.md.

## A. Provider restore

1. Obtain incident approval; record restore-point timestamp and acceptable data
   loss. Preserve newer data where possible. Arrange isolation/maintenance first:
   restored Docker/systemd policies may immediately start public applications.
2. In OVH's VPS Automated Backup panel, choose the reviewed point and Restoration.
   This overwrites the existing system. Review root-password/access choices;
   verify console/SSH identity afterward. Do not improvise raw MySQL repair flags.
3. Mounting a backup copy can aid inspection, but inspect `lsblk -f` first and
   read OVH's reboot/unmount behavior before acting. Do not assume a device name.
4. Verify release/config/data/network, MySQL crash recovery, certificate validity,
   admin and content before reopening writes. Check the actual IP/DNS; don't
   assume restore behavior has been tested. Shared Caddy must retain both apps.

A full provider restore remains untested. Prefer independent logical recovery
if MySQL cannot recover normally. Do not transplant 5.7 data files into 8.4.

## B. Recover the accepted modern checkpoint locally

Run Bash from the repository on a Mac with Docker Desktop, existing CLI tools and
restored age identity. Use **new private directories/projects**. Never use a live
or accepted reference database. These commands decrypt sensitive data only locally:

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
Reserve 10 GB free for source extraction, images and independent DB copies.
Original/kit tests previously verified 5,337 files, all attachments and all 12
application tables. The current release's 5,755 files were independently rebuilt
and compared during consolidation; the local restore receipt is below.

For native local replay, `apps/wordpress/recovery/compose.yml` retains the tested
loopback-only PHP/DB/Caddy fixture and internal networks. `LOCAL_DIR` holds a
**copied** wordpress tree, logs, wp-cli.phar, local-clone-guards.php and fresh
`db-root-password`, `db-password`, `admin-password` files. Supply an isolated
wp-config with local URLs, fresh salts, `BEDRIN_STAGING=true`, Resend disabled,
cron and automatic updates off. Use serialization-aware WP-CLI search-replace
on this DB only, excluding GUIDs, before browsing. Never reuse production secrets.
Mount code read-only and uploads/config separately for production-like checks.
No default image is floating: set exact `MYSQL_IMAGE`/`WORDPRESS_IMAGE` from the
production Compose or preserved image aliases, plus their actual platforms.
Start DB alone, then import with an **explicit database argument**:

```bash
# Set LOCAL_DIR, exact image variables and LOCAL_PORT; use a fresh project name.
docker --context desktop-linux compose -p wordpress-recovery \
  -f apps/wordpress/recovery/compose.yml up -d --wait db
cat "$DR/wordpress.sql" | docker --context desktop-linux compose -p wordpress-recovery \
  -f apps/wordpress/recovery/compose.yml exec -T db sh -c \
  'MYSQL_PWD="$(cat /run/secrets/db_root_password)" exec mysql -uroot --default-character-set=utf8mb4 wordpress'
```

Do not start PHP before DB/media/config validation. The old DB-only
`recovery/mysql57.compose.yml` remains solely for original 5.7 source recovery;
its separate RECOVERY_DIR/root-secret contract is intentionally preserved.
The old recovery kit's historical repository contains its matching original
source-to-modern replay guide if all modern checkpoints are lost. Decrypt that
repository into a separate tree; never overlay it on current production.

## C. Rebuild code independently

Normal redeployment uses the accepted hash-verified archive, not a rebuild with
the same release ID. For new code use a new ID/hash. Container/tar timestamps can
change archive hashes despite identical files; compare contents/manifests.
The procedure uses standard Docker/copy/unzip/patch/tar, no build framework:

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

Keep the source container/test artifacts for review; no prune is needed. The
Resend override includes upstream license/provenance. The one theme patch is
smaller than vendoring upstream files. The old content-repair patch is historical:
current HTML is in the encrypted SQL, with before/after material in the historical
repository archive. Do not replay old post bodies over newer editorial changes.

## D. Fresh production host — approved incident only

1. Use Ubuntu 26.04 amd64, restore owner account/MFA access, verify SSH host key
   through the provider console. Follow README's same `bedrin`/GitHub-key bootstrap;
   retain the initial recovery account until independent SSH/sudo succeeds.
2. Create a **recovery-only inventory** using group `ovh`, host `apps-ovh`, and
   the replacement IP. Never run recovery through the repository's all-host command.
   Reuse `playbooks/ovh.yml` and shared Docker task; no unsupported repo workaround.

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

3. Restore production SOPS from this repo/current encrypted snapshot. Reuse its
   known credentials for a fresh initialized DB, or separately approve new secrets
   after compromise. Never replace password files under an existing live DB.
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
   `wordpress_resend_enabled:false`, `wordpress_cron_enabled:false`. Use
   `wordpress_offline_images:true` only with the verified preserved aliases
   (WordPress/MySQL/Caddy); the playbook then writes `pull_policy: never` overrides.
   Prepare via `playbooks/wordpress-production.yml` using the recovery inventory.

   ```bash
   jq --arg archive "$ARTIFACTS/wordpress-20261015-media02.tar.gz" \
     '.wordpress_release_archive=$archive | .wordpress_resend_enabled=false | .wordpress_cron_enabled=false' \
     "$ARTIFACTS/production-vars.json" > "$DR/production-vars.json"
   ansible-playbook -i "$DR/inventory.yml" playbooks/wordpress-production.yml \
     --limit apps-ovh -e "@$DR/production-vars.json"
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
   does not include the `mysqlcheck` executable), SELECT-only `recovery/counts.sql`, all upload
   hashes/attachment paths, GIF digest, release manifest and PHP logs must pass.
   Do not drop an unexpected existing schema or import MySQL system users/files.
7. Obtain explicit public-service/DNS approval. Stock Caddy requires public 80/443
   and CA-visible DNS. Preserve MX/SPF/DKIM/DMARC and static Sniffy App Platform.
   Start/enable `bedrin-wordpress-production.service` only after data passes;
   verify trusted certificates, HTTP/www redirects and both application routes.
8. Enable approved mail/visitor cron through normal preparation + WordPress-only
   recreation, verify owner admin/edit/media/slider/mobile behavior. Reset/test mail
   only to the approved owner's mailbox, never Olga. Preserve any newer writes.

Keep Caddy certificate storage when recovering it. Public rollback is not just
old DNS after new writes: preserve/reconcile data through a compatible schema.
No provider/fresh-VPS restore is claimed by local testing.

## E. Approved manual backup and remaining legacy archives

No added service/timer/software. For future major maintenance, agree a brief
WordPress write freeze, keep MySQL running, capture logical SQL and uploads to
encrypted off-server files, then resume WordPress promptly. Example reference
only; choose the host explicitly and obtain operational approval first:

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
copy before deletion. No legacy archive was created by this cleanup.

## Validation receipt and rollback

Historical source-version restore verified 12 tables, 5,337 files and all 236
attachment originals. Standard tools independently rebuilt all 5,755 accepted
release files during this consolidation. Local functional/visual results and
remaining limits are recorded in OPERATIONS.md after the test run.
The new encrypted production artifact directory carries hashes/current source;
iCloud remote upload, separate age/SSH/MFA recovery and a recent OVH provider
restore point still require owner verification.

The pre-cleanup tree is `historical-repository.tar.gz.age` in that same artifact
directory. Decrypt/extract into a separate private folder for historical procedures
or local rollback; do not overlay newer work or reset Git. Existing Docker data,
accepted baselines, live deployments and encrypted original backups were preserved.
