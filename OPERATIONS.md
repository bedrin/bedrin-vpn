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
  --limit apps-ovh -e "@$ARTIFACTS/production-vars.json" --check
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
