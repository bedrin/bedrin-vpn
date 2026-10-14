# DigitalOcean → OVHcloud migration

Milestone 1: agent work is local preparation only (2026-10-14). No server
connections, snapshots, backups, package installations, restores or DNS changes
were made by the agent.
All reported legacy counts/sizes are owner-provided, not independently verified.
The owner confirmed OVH Ansible SSH/sudo access on 2026-10-14 (`id -u` returned
`0`). The one-time access/approval flags were removed; live provisioning still
requires explicit operational approval.

## Architecture and repository decision

Keep this milestone here, using **the shared `inventory/hosts.yml` and README
bootstrap guide**, with an `ovh` group and its own provisioning playbook.
OVH imports GitHub public keys using `ssh-import-id gh:bedrin`, like Netcup and
Cherry. All three playbooks import the same Docker base task and package policy;
VPN application templates and credentials stay unchanged. `playbooks/site.yml`
is the common entry point, with `--limit` selecting a server. A separate
`bedrin-infra` repository would give clearer application ownership, but duplicates
setup and secret conventions. Recommend the shared conventions here initially;
moving/renaming a repository requires approval.

Existing conventions: `bedrin` + passwordless sudo, straightforward Ansible,
distro Docker packages, pinned images, native config validation, Compose managed
by systemd, and `community.sops.load_vars` decrypting on the Mac. There is no
`.sops.yaml`, Ansible config file or central validation script. SOPS recipients
are supplied explicitly; the installed collection is pinned in `requirements.yml`.

Target: Caddy → official WordPress Apache image + private MySQL; a separate
Sniffy container behind Caddy. Only Caddy publishes public HTTP(S) ports.
Use separate application networks; database has **no published port**. Caddy
does not need access to the database network. No Docker socket in applications.
Staging ports must bind to loopback; later publish only Caddy's intended ports.
Configuration: `/opt/bedrin-infra`; persistent application files:
`/var/lib/bedrin-infra`. Root owns the parents; set service-specific UID/GID on
data subdirectories during staging. Protect SOPS-rendered secrets with mode 0600,
`no_log: true` and `diff: false`; never copy the age identity to a server.
Keep certificate storage across container recreation. Compose/systemd service
files and Caddy configuration belong to the staging milestone, not this bootstrap.
Every future OVH application service must set Compose logging to `json-file`,
`max-size: "10m"`, `max-file: "3"`, matching Netcup/Cherry. Review all services and
run `docker compose config --quiet` before deployment. No host firewall, Docker
daemon logging or journald customization is part of provisioning.

Bootstrap instructions are in [README section 1](README.md#1-bootstrap-each-vps--once-in-an-administrative-root-shell);
OVH provisioning, package choices, validation and rollback are in
[README section 9](README.md#9-ovhcloud--provision-before-website-staging).
Provisioning follows Cherry's Ubuntu Docker/Compose V2 packages.
Host package versions are not pinned: normal runs install missing packages,
explicit maintenance updates them from the distribution repositories. Application
image versions remain deliberate. Copy-paste commands for one/all servers and
package updates are near the top of [README.md](README.md).

## Milestones and approval checkpoints

| Milestone | Entry criteria | Acceptance / rollback |
|---|---|---|
| 1. Local preparation | Repository + legacy Compose inspected | Lint, syntax and playbook host checks pass. Review the local diff; discard only the intended local changes if needed. |
| 2. Recovery evidence | DO SSH/sudo available; snapshot, backup destination and operational backup explicitly approved | Consistent dump, file archives, manifest/checksums and disposable restore pass. DO keeps serving; discard only disposable copies on failure. |
| 3. OVH bootstrap/provision | Bootstrapped SSH/sudo access; provisioning explicitly approved | Fresh bedrin GitHub-key session + sudo work; Compose V2 and protected directories verified; second run has no changes. Retain ubuntu/console; recover access through them. |
| 4. Private staging/upgrades | Verified independent backups; OVH provision approved and verified; restore approved | Each upgrade step passes data/render checks. Restore the preceding staging checkpoint on failure; DO remains production. |
| 5. Acceptance | Supported stack and Sniffy staged | All checks below pass; unresolved differences block cutover. |
| 6. Cutover | Explicit traffic/DNS approval; agreed read-only window and final backup | Freeze old writes, final dump/files sync, restore/revalidate, change DNS, verify TLS/apps. Keep DO for rollback. |
| 7. Retirement | Observation period accepted; archives independently restorable; explicit deletion approval | Retire only approved resources. Never prune old Docker volumes. |

## Legacy evidence and backup prerequisites

Both local Compose copies are identical. The imported `bedrinme-configuration/`
is ignored in this repository to prevent accidental inclusion of credentials.
It declares secret env files, but those files are absent locally. Do not print
`docker inspect` environments, `docker-compose config`, wp-config or env contents.

| Data to preserve | Evidence / remaining check |
|---|---|
| WordPress database | Bind `/var/data/data/mysql` (~251 MB); logical dump mandatory. Verify actual container/image, database name, grants, table prefix, engines, SQL mode, charset/collations, routines/events/triggers and GTID settings. |
| WordPress files | Bind `/var/data/data/wp-content` (~1.6 GB). Also identify full `/var/www/html` mount/anonymous volume, wp-config, .htaccess, custom core files, MU plugins, drop-ins, theme edits and external uploads. |
| Ghost | Bind `/var/data/var/lib/ghost`; confirm SQLite vs external database and preserve config/content/database consistently. |
| Mail and bot | Archive `/mailu` (mail, data/admin DB, dkim, certs, redis, filter, webmail, overrides), env files and `/var/data/alerts-email-bot/chats`. Determine consistency requirements for SQLite/Redis and whether queues need preserving. |
| Proxy and all other volumes | Compose declares conf/vhost/html/certs. Map **all ~76 volumes** to containers, including stopped containers and anonymous volumes; preserve unidentified data before retirement. Never prune. |
| Sniffy | `sniffyio/sniffy-demo:3.1.14`; registry metadata confirms amd64, TCP 8080 and no image-declared volumes. Compose declares no mounts/dependencies/env file. Inspect actual mounts, writable changes, embedded DB, startup config, JVM/cgroup compatibility, external services and the running image digest. No statelessness claim yet. |

The Sniffy tag currently resolves to
`sha256:1ef1d556a01c2ba217c9d6a453b578fd9dfa93ad8b1f1ab3af664a58a27b58ea`.
Compare with the running legacy image before pinning; metadata inspection did not
pull or run it, and does not verify application operation.

Next read-only discovery should return a sanitized mount/volume inventory, exact
versions/digests, filesystem sizes/free space, DB metadata and theme/plugin versions.
Take baseline desktop/mobile screenshots before changing anything. The local
nginx template contains a custom mx.bedrin.me ACME proxy to Mailu and a redirect
to bedrin.me, plus dynamic vhost/htpasswd includes and HSTS. No blog/demo-specific
literal override was found; inspect the actual vhost volumes for redirects,
upload limits and headers. Archive these dependencies; do not copy the old proxy.

Before operational backups: confirm snapshot ID/time/status and cost approval;
choose a sufficiently large independent destination (Mac + encrypted external
disk/storage), age recipient/recovery identity, available space and an agreed
write/DDL policy. `mysqldump --single-transaction --quick` is consistent for InnoDB
only and requires no concurrent schema changes. Mixed engines require an approved
lock/read-only or stop window. Select dump flags after checking GTID, definers and
privileges; use the source-compatible client, include required stored objects,
and dump application schemas, not MySQL 5.7 system tables into a new major version.
Use protected credential files or container-internal credentials without printing
them or putting passwords in command arguments. Stream encrypted output off DO
to avoid consuming its nearly full disk; verify every pipeline exit status.

Archive files with owners/modes, symlinks and a checksummed file listing, including
actual uploads rather than only attachment records. Archives made while services
write are preliminary; agree a consistency window for DB+uploads and legacy data.
Encrypt large backups directly with age; use SOPS for small configuration secrets.
Do not commit archives, dumps, manifests containing private metadata, or plaintext.

Backup manifest (stored privately): UTC time, source/snapshot ID, versions/digests,
DB schemas/engines/charset, consistency method, dump flags, every mount/volume and
archive, bytes + SHA-256, encryption recipient, independent copy location,
verification date and disposable restore results. Verification currently **not
performed**: no snapshot confirmation, dump, archive or manifest exists here.
Verify transfer checksums, decrypt/decompress and archive listing, then restore
into isolated disposable containers and check DB counts, upload hashes and pages.
Retain a source-version recovery copy; no backup is accepted until this passes.
Retain two verified generations off-server; OVH is not the backup destination.
Keep at least 10 GB free on OVH and remove only approved temporary restore copies.

## Staging update path and acceptance

[WordPress requirements](https://wordpress.org/about/requirements/) recommend PHP
8.3+ and MySQL 8.0+ (or MariaDB 10.11+). The
[core compatibility matrix](https://make.wordpress.org/core/handbook/references/php-compatibility-and-wordpress-versions/)
does not support PHP 8 on WordPress 5.5. Provisional target: current stable
WordPress, PHP 8.3 Apache and MySQL 8.4 LTS, official images pinned by patch and
digest at staging time. PHP 8.3 has
[security support through 2027](https://www.php.net/supported-versions.php).
Theme/plugin compatibility cannot be inferred from core compatibility.

1. Restore WP 5.5.1/PHP 7.4/MySQL 5.7 into a disposable isolated baseline first.
   Resolve exact old image digests; keep old images only for private recovery.
   Bind HTTP only to loopback and access via SSH tunnel; no public legacy site.
   Disable outbound email/webhooks/scheduled side effects in the clone.
2. Upgrade WordPress core on PHP 7.4 with the database engine unchanged, following
   [official upgrade guidance](https://developer.wordpress.org/advanced-administration/upgrade/upgrading/).
   Checkpoint DB + files and test after each chosen version step. Inventory
   Yosemite Lite and every active plugin/version; preserve theme, layouts,
   content, widgets and settings. Inspect known wp-markdown warnings concretely.
3. Test PHP 8.3 separately. Review old plugin/theme code and PHP logs; update/fix
   only the smallest demonstrated incompatibility with approval. No silent plugin
   removal or theme substitution. Disable display_errors publicly, retain logs.
4. Logical MySQL migration uses **5.7 → 8.0 → 8.4**, checking/importing and testing
   at each step per the [official upgrade paths](https://dev.mysql.com/doc/refman/8.4/en/upgrade-paths.html).
   Do not mount old data directories into a new major image. Recreate users with
   least privilege; database credentials differ from the old server.
5. Prefer retaining production URLs in the clone using a local hosts override;
   otherwise use WP-CLI serialized-data-aware search-replace with dry-run/backups,
   excluding GUIDs. Never perform naive SQL replacements. Prevent clone traffic
   or writes from reaching production. Add public Caddy HTTPS only after patching
   and approving exposure; staging access remains restricted and DNS unchanged.

Acceptance: confirm the same counting definitions/statuses as baseline for **27
posts, 3 pages, 236 attachments**; compare upload manifests/hashes; homepage and
selected posts/desktop/mobile screenshots; Yosemite Lite, navigation, sliders,
forms, Disqus/social widgets, admin login, edit/publish and PHP logs. Validate
HTTPS without bypassing checks on both blog domains and demo.sniffy.io. Test
Sniffy browsing, database/demo operations and restart behavior. Stage memory
limits (~1 GB DB, 768 MB WP, 512 MB Sniffy, 128 MB Caddy starting budgets) and
measure peak usage/OOMs; leave room for Ubuntu. These are unverified estimates.

Password-reset mail: external authenticated SMTP avoids Mailu. Evaluate a single
maintained SMTP integration with an external provider such as
[Postmark SMTP](https://postmarkapp.com/developer/user-guide/send-email-with-smtp);
confirm cost, sender/domain verification and approval for SPF/DKIM/DMARC changes.
Keep its token in SOPS; test both password resets and any contact form. Do not
send real reset emails from private staging without approval. Existing sender,
mail-domain/MX retirement requirements and desired recipient remain unknown.

Cutover rollback: record old/new A/AAAA/CNAME and TTLs first. If reverting, stop
new writes and preserve an OVH dump/files before restoring DNS to DO. After new
writes, DNS rollback alone loses edits: reconcile changes or restore them through
a tested compatible path before reopening the old site. Do not import a newer
WP schema blindly into old WP. Account for DNS caches and stale AAAA records.

## Later services (design only)

Rescue Console: same-VPS hosting shares compromise/outage risk with WordPress.
Prefer an independent small host if rescue availability justifies the cost.
ttyd behind Caddy requires a separately reviewed MFA authentication layer,
restricted SSH keys and commands, no Docker socket or general sudo, isolated
network/user and verified iPhone/WebSocket behavior. No implementation now.

AmneziaWG: later verify official upstream release/client compatibility, image
provenance, Ubuntu kernel/module support, device/capability needs and explicit UDP
firewall rule. Keep identities/networks separate; benchmark memory/CPU and add
Tailscale home access only after a separate routing review. No implementation now.

## Next milestone

These are static local checks, not server/network/restore tests. Next milestone:
obtain authenticated read-only DO discovery, snapshot confirmation and an approved
backup destination/consistency procedure; prepare exact backup commands from that
evidence, request operational approval, then verify an independent disposable
restore. OVH credential recovery can proceed independently; no migration or
deployment is authorized by completing this document.
