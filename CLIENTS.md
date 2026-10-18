# Kudyablik Private Access

Live at https://connect.kudyablik.eu on the existing OVH Caddy. Only common static
assets and AES-GCM ciphertext are published. Offline PDFs and invitation keys stay
on the owner’s Mac; PDF password `dima` deters casual viewing only.

## Local generation

Use the existing Ansible/SOPS, Xray, OpenSSL and qrencode installation, plus three
pinned local Python dependencies (Typst is supplied by its Python binding):

```bash
uv venv .venv
uv pip install --python .venv/bin/python -r apps/clients/requirements.txt
.venv/bin/python apps/clients/generate.py mother-android "$HOME/mother-access-demo" \
  --demo --origin http://localhost:8765
```

For a dummy-only localhost preview with native Caddy:

```bash
caddy file-server --listen localhost:8765 --root "$HOME/mother-access-demo/public"
```

Open `delivery/invitation/invitation.txt` privately and follow its link; do not print it in
the terminal. Stop the preview with Ctrl-C. Production uses the restricted Caddy
configuration below, not this local preview command.

`--demo` creates independent random dummy UUIDs/AWG keys on documentation-only
endpoints; SOPS is never decrypted. `--existing` instead exports the selected
SOPS identity and preferred SOPS invitation, after separate approval; missing
invitation keys fail closed, never silently reissue. It never enrolls or deploys.
Choose a new absolute, nonsynced output directory outside Git or below
`<repo>/.private/deliveries` (the only in-repository exception). Directories are
0700, files 0600; existing/symlink/cloud paths are rejected. Custom sync roots
cannot be detected. No invitation key, QR payload or profile is printed.

```text
output/
  public/                    ONLY this directory may be deployed
    index.html               common, no recipient information
    portal.css
    portal.js
    invitations/<opaque-id>.bin
  delivery/                  NEVER deploy or serve this directory
    invitation/invitation.txt URL with secret key in fragment
    offline/guide-ios.pdf     iOS-first, complete universal recovery guide
    offline/guide-android.pdf Android-first, same full access information
    profiles/                optional --profiles; plaintext, sensitive files
```

One in-memory normalized model feeds both AES-GCM and the single Typst template.
Friendly route names, import names and descriptions have one source:
`apps/clients/routes.yml`, read by the exporter and carried in that model. Internal
backend IDs, endpoints and credentials are unchanged; only profile remarks and
download filenames change. New packages use this presentation. Existing published
ciphertext, invitations and completed PDFs are not edited or regenerated; their
stored labels remain until an explicitly requested replacement delivery. A future
frontend update also reads old bundles without requiring the new metadata fields.
Both guides use password `dima` and AES-256/R6. Their first two pages fit a phone
screen; recovery pages are identical A4 content. Each first-page CTA links to the
EXACT personal invitation, including its fragment/key, never just the homepage.
The Android quick start links directly to the official Happ APK source and Play.
Full-mode browser IP checks and selected-app checks are explained separately;
a local browser IP is expected when that browser is excluded from Happ. AWG `.conf`
files are downloaded from the personal portal; the PDF retains the full manual
configuration and an enlarged-second-screen QR fallback, not an attached `.conf`.
Temporary exports are removed on success/failure. The existing Ansible templates
remain the source of Xray/AWG connection settings. The obsolete standalone HTML
renderer was removed. To clean up, check the exact path then `rm -r -- "$HOME/mother-access-demo"`.
Deleting files does not guarantee erasure of backups, clipboard or messenger copies.

## Encryption and browser behavior

Each invitation has a random 192-bit opaque ID, independent 256-bit AES key and
96-bit nonce. Envelope: `KPA1 || nonce || ciphertext+128-bit tag`; authenticated
data is UTF-8 `KPA1:<id>`. Python cryptography AESGCM and native Web Crypto implement
the same format. The URL is `https://connect.kudyablik.eu/#i=<id>&k=<base64url-key>`.
Neither key nor recipient name is sent in the request. The fragment is captured
and replaced immediately. Store links open separately without a referrer. Returning
to the same living tab (including Back/Forward cache) keeps the unlocked view in
memory. Explicit Lock clears it. Reload, tab closure
or OS memory eviction requires reopening the original invitation from the message;
the key is never restored to the URL or saved in browser storage. The installation
guide explains this before leaving for the store. An unlocked tab remains sensitive
until locked or destroyed; switching apps alone does not lock it. Reopening an
original invitation in the same tab also works without reloading: its fragment is
consumed again, the previous profile is cleared, and a fresh unlock is required.
Decrypted data stays in page memory; explicit copying/downloading is user initiated.
No storage, workers, analytics, third-party assets, subscriptions or backend exist.

The connection-check button makes one CORS request to the official
[ipify IPv4 JSON API](https://www.ipify.org/). The provider sees the outgoing IP;
no invitation, key, profile, cookies or referrer is sent. Matching one of the
three profile exit addresses gives a green indicator; another IPv4 gives red
in full-app mode. Android selected-app mode (or no mode chosen) keeps a different
browser IP neutral: an unselected browser should use the local connection.
Timeout/API failure stays neutral, because it does not establish VPN failure.
This checks only that browser request, not all traffic, DNS or IPv6. Results are
time-stamped; recheck after changing VPN. There is no automatic polling.

`dima`, `DIMA`, `дима`, `ДИМА` are friendly local greetings, not passwords or
cryptographic factors. Every PDF opens with `dima`; AES-256/R6 encryption and
encrypted metadata remain enabled. This weak password does not resist offline
attacks or determined device inspection. No password file or separate password
delivery is needed. PDF permissions are not DRM. `--profiles` files are intentionally plaintext: send only by E2EE.

**Threat limits:** trusted frontend hosting and browser are required. A compromised
server can replace JavaScript and steal a fragment before decryption; AES-GCM/CSP
do not solve that. Browser extensions, OS clipboard/sync, screenshots, downloaded
files and forwarded invitations can expose access. Ciphertext length and server
connection metadata remain observable. Fragment removal cannot erase prior history,
link previews or copies. The private offline PDF does not need the
website, but installing apps and checking IP require internet.

## Clients, delivery and remaining acceptance

- iOS/iPadOS: [Shadowrocket](https://apps.apple.com/app/shadowrocket/id932747118)
  primary, [Happ](https://apps.apple.com/app/happ-proxy-utility/id6504287215) optional.
  Shadowrocket requires iOS 13+; Happ/AWG require iOS 15+. App Store regions vary.
- Android: [Happ Play](https://play.google.com/store/apps/details?id=com.happproxy)
  or [official APK](https://github.com/Happ-proxy/happ-android/releases/latest).
  [Happ desktop releases](https://github.com/Happ-proxy/happ-desktop/releases/latest)
  cover Windows/macOS. These desktop imports remain unverified.
- OVH: official AWG **3.1-capable** [Apple app](https://apps.apple.com/app/amneziawg/id6478942365),
  [Android APK](https://github.com/amnezia-vpn/amneziawg-android/releases/latest) /
  [Play](https://play.google.com/store/apps/details?id=org.amnezia.awg),
  [Windows releases](https://github.com/amnezia-vpn/amneziawg-windows-client/releases/latest).
  Native file/QR import is source-supported. The owner tested iOS and Samsung
  Android; Samsung requires the corrected client MTU 1280.

Shadowrocket's native dialect preserves `fingerprint=Chrome140` from the owner's
working export (including its encoded `:UUID@host:port` authority). Happ gets separate
standard links and full JSON with XHTTP auto, empty flow, explicit `hellochrome_131`,
REALITY parameters or Cherry TLS/SNI/h2. JSON bypasses Happ's usual routing rules;
its interaction with Android app filtering remains unverified, so start with the
VLESS link for per-app use. Hiddify in sing-box mode remains excluded because upstream transports
do not list XHTTP. No server was changed to accommodate an importer.

On iPhone, a plain `vless://` tap may open Shadowrocket regardless of its label.
Only Shadowrocket retains a direct VLESS link. For either Frodo or Bilbo in Happ,
open the personal portal link at the top of either PDF → **Copy for Happ** →
open Happ → **+ → Import from Clipboard**. Both PDFs retain selectable Happ URIs
and QR codes, without Happ URI hyperlink annotations. The portal copies Happ's
own URI and confirms success; blocked clipboard access offers selectable text.
[Official Happ documentation](https://www.happ.su/main/dev-docs/examples-of-links-and-parameters)
documents raw URI clipboard/QR import; a Happ-specific single-profile iOS deep
link has not been confirmed and device-tested, so no `happ://add/` action is offered.
Full JSON opens a
read-only dialog with a separate copy button. AmneziaWG's Apple source registers
`.conf` documents but no app launch scheme: iOS offers native file sharing when
available, plus an explicit manual app-opening step. On Samsung, find downloads
in **My Files → Downloads**, or Chrome's **⋮ → Downloads**; import from inside AWG.

Local checks: desktop Chrome/Safari decryption, fragment removal, clipboard
success and exact downloaded .conf; phone/desktop responsive views; failed-key/tag
handling; static allowlists/headers; PDF AES-256/password failure and visual rendering;
QR/profile syntax and public-output boundary checks. The owner accepted the iOS experience and Android downloads/imports, and confirmed
Android AWG works with MTU 1280. New Mother/Father imports, messenger WebViews,
per-app routing, DNS/IPv6 leaks, roaming and sleep recovery still require tests
on each receiving phone. Blocked deep links are handled by
primary clipboard/file import; blocked clipboard has a selectable-text dialog.
Test the actual receiving phone and messenger before calling onboarding accepted.

Nearby: Mac QR in the correct app, or AirDrop the one needed importable file.
Remote parents: send **only the invitation** through an E2EE channel first. Send
the encrypted PDF as a separate fallback delivery, not an archive of the output
folder. The PDF opens with `dima`; treat the document itself as full VPN access. The
invitation independently grants access; neither item needs the other.

Only request `--profiles` when a particular native file is needed, for example
AWG `.conf` when the PDF viewer cannot import/copy. Send that **one plaintext file**
through E2EE deliberately; the PDF password does not protect it. Do not zip or
forward the entire `output/` or `delivery/` folder. Choose the needed delivery
item deliberately; keep optional plaintext profiles on the Mac until requested.
Open invitations in external Safari/Chrome if the messenger restricts them. No QR
on the same phone is required. Never send via ordinary Telegram cloud chat or a
public file host. Forwarding grants access as that device. Save the offline package
before travel; the setup hostname itself may be blocked.

## Android: selected apps in Happ

Mother/Father bundles recommend selected apps; Olga's bundle leaves both guide
modes unselected until she chooses. The portal selector changes instructions in
memory only. It cannot inspect installed apps, configure Happ or persist settings.
Manual setup: import Netcup VLESS, Happ settings → per-app proxy → **ON**, select
the installed Telegram and optionally YouTube, connect. Add further apps explicitly
and reconnect after changing the list. **Bypass** means the opposite selection;
**OFF** disables app filtering. Whole-app inclusion does not disable Happ's own
direct routing rules; strict VPN egress also needs a mode without those exceptions.

The [official management documentation](https://www.happ.su/main/ru/dev-docs/app-management)
places `per-app-proxy-mode` and `per-app-proxy-list-set` under advanced subscription
management requiring Provider ID. It documents HTTP headers/subscription bodies,
not reliable application of these parameters through a single VLESS URI or local
clipboard/file subscription. The [import documentation](https://www.happ.su/main/ru/faq/adding-configuration-subscription)
does not establish that path. `list-set` clears previous selections, so repeating
it could erase apps added later. No Provider ID, local subscription experiment,
plaintext endpoint or automatic setting changes are shipped. Native manual Happ
settings are the fallback; preservation across Netcup/Cherry is **not assumed**.

Static inspection of the official **4.7.1 APK** with installed Android SDK `aapt`
confirmed the Russian menu/mode labels and `SUPPORTS_ALWAYS_ON=true`, plus the boot
receiver. This is binary/static evidence, not a running-phone test. The APK package
is `su.happ.proxyutility`; the [official download page](https://www.happ.su/main)
links Play package `com.happproxy`. Do not assume settings migrate between them.
Russian-region Play availability is unverified. Use the linked official GitHub APK
if needed; permit the downloading app to install it, then revoke that permission.
Install APK updates manually as needed. No APK is bundled with a family package.

Telegram packages: [Play](https://play.google.com/store/apps/details?id=org.telegram.messenger)
`org.telegram.messenger`; [telegram.org APK](https://core.telegram.org/reproducible-builds)
`org.telegram.messenger.web`. [YouTube](https://play.google.com/store/apps/details?id=com.google.android.youtube):
`com.google.android.youtube`. Other clients/clones may differ. The owner/recipient
chooses the installed app; browsers, banks and other messengers are never preselected.

[Android's VPN contract](https://developer.android.com/develop/connectivity/vpn)
distinguishes inclusion/exclusion and requires a new connection after list changes.
Excluded apps are expected to use system networking; their Android Private DNS or
app DoH and included-app Happ DNS need actual verification. A stopped VPN usually
permits normal networking without lockdown: this is not fail-closed protection.
Always-on can be enabled where available; keep **Block connections without VPN off**
for intentional direct access. Check background/battery restrictions if connections
drop: [Samsung](https://developer.samsung.com/mobile/app-management.html) sleeping
lists and [Xiaomi](https://www.mi.com/global/support/faq/details/KA-497677/) background
autostart vary by model/version. No device-specific behavior is claimed verified.

Still pending on each phone: prove Telegram egress through VPN and an excluded app
through the ISP; DNS paths; Netcup/Cherry switching; reconnect/reboot/sleep/update
persistence; selecting a newly installed app; Play-unavailable APK installation;
same-device clipboard import. Opening Telegram alone does not prove its route.
The page/PDF illustrate the manual steps; OS/app settings are applied by the user.
iOS/iPadOS guidance stays separate; standalone AWG per-app behavior is unverified.

## Enrollment, access and revocation

[devices.yml](devices.yml) is the complete, Git-managed desired inventory. Keep
**all authorized devices**, with exactly `id` and `name`; `platform` is forbidden.
See [examples/devices.yml](examples/devices.yml) for the shape. One person can own
several independent device IDs. SOPS still owns credentials; committing/editing
inventory alone never contacts a server. Browser detection/manual override and
both PDF variants work independently of the device ID.

Owner cookbook:

```bash
# One-time migration, after reviewing the read-only recovery preview:
./apps/clients/enroll.sh invitations-migrate
./apps/clients/enroll.sh invitations-migrate --apply  # LOCAL SOPS only; confirm
# Daily: devices.yml contains ALL authorized devices.
./apps/clients/enroll.sh sync
./apps/clients/enroll.sh sync --apply
# Later: edit devices.yml (add, rename, or remove one lost device), then:
./apps/clients/enroll.sh sync          # read-only full add/remove/rename plan
./apps/clients/enroll.sh sync --apply  # confirm the reviewed operations
./apps/clients/enroll.sh generate-all  # offline regeneration, SAME URLs; no publish
./apps/clients/enroll.sh generate-all --demo  # dummy only, no SOPS decryption
./apps/clients/enroll.sh publish-pending  # prepare/review pending reissues; HTTPS reads only
# Then use the printed --publication-dir ... --apply command; type publish.
open .private/deliveries         # exact per-device paths are printed
```

`secrets/invitations.sops.yml` holds encrypted ID/key history, one preferred active
invitation per device, revoked states, the completed inventory and a pending-operation
marker. Use the existing age identity; back it up independently. Commit/back up
`devices.yml` and all four encrypted VPN/invitation stores before cleaning generated
files. Git operations remain manual. No keys/URLs go in inventory or receipts.

Migration scans `.private/deliveries`, `~/kudyablik-access` and an explicit
`--output-root`, checks retained hashes and decrypts available bundles. PDFs with
the current `dima` password are also inspected privately. Originals stay untouched.
Multiple recovered invitations remain in encrypted history; use
`--prefer DEVICE=EXISTING_ID` if there is no unambiguous preferred one. Missing
keys/IDs are **UNKNOWN**, not replacements. Try the original E2EE message or private
backup; opaque server ciphertext cannot recover a lost key. Only an explicitly
confirmed `invitations-reissue DEVICE --apply` (type `REISSUE DEVICE`) creates a
new ID/key. It preserves old IDs and does not deploy/publish or invalidate older
links/imported profiles. Unknown old links
cannot be reconstructed, enumerated or removed automatically.
Unattributed IDs/keys are encrypted in `unassigned` history. They cannot be assigned,
generated or published automatically, even if later scans find apparent ownership.

The initial durable baseline refuses any missing/new/partial identity, so an
incomplete first manifest cannot authorize revocation. Existing `iphone`/`android` map to
`dmitry-travel-iphone`/`olga-travel-android`; Mother/Father/Vera retain their IDs,
addresses and keys. Ambiguous aliases fail closed.

Adding an entry enrolls missing credentials locally, deploys/verifies once per
server through the existing peer-only paths, and generates/publishes its invitation.
New credentials AND invitation ID/key are saved together in one local SOPS transaction
before any deployment/publication. Retries reuse them. Changing `name` refreshes
local delivery with the SAME invitation and VPN credentials; existing public
ciphertext is not overwritten to refresh labels. Old deliveries remain intact.
**Trusted-family access:** additions inherit current Plex, JetKVM and RDP access;
the confirmation acknowledges this, it does not isolate guests. Do not add friends
before explicitly approving this trust model.

Removing an entry previews all three credential removals and known ciphertext IDs.
Apply needs the ordinary confirmation **and** `REMOVE device-id ...`, typed exactly.
Durable SOPS history supplies known IDs even after completed receipts are deleted.
Missing/ambiguous history blocks automatic removal. Three removals, or half the inventory, are
blocked as unexpected mass deletion; reconcile the inventory instead of bypassing
this guard. Incomplete rollouts and unexplained SOPS drift also block sync.
Only after all three running endpoints verify the new configuration does sync
remove the known ciphertext, checking HTTPS404 for each. A failure never declares
revocation complete. Older/manual invitation IDs may remain unknown; their already
imported VPN credentials stop working once server-side revocation is verified.

Delivery (directories 0700, files 0600):

```text
<repo>/.private/deliveries/YYYY-MM-DD-BATCH/
  DEVICE/invitation.txt
  DEVICE/guide-ios.pdf
  DEVICE/guide-android.pdf
  rollout.json                    # nonsecret IDs + progress
  .staging/private-packages/       # sensitive retained packages/receipts
  .staging/public/                 # ONLY common assets and encrypted .bin
```

`generate-all` creates a fresh `YYYY-MM-DD-guides-RANDOM/DEVICE/` tree
with `invitation.txt` and `guide-{ios,android}.pdf`. It reads the
complete inventory and SOPS only, preserves exact IDs/fragment keys and writes no
public files. It never contacts servers, creates real invitation keys or publishes.
Retained originals are never overwritten. Both guides link to the same full URL.

Each guide has the same complete Netcup/Cherry Shadowrocket links, Happ copy text and both QR codes,
OVH AWG3.1 configuration/QR, application sources and technical recovery information.
Only quick-start ordering differs. Both PDFs use `dima`, a casual-viewing deterrent;
they contain the same secret portal fragment as `invitation.txt`. Send one person's
invitation deliberately via E2EE; send a guide separately when needed. Never send
an entire batch or `.staging/`. Optional plaintext profiles require an explicit
standalone `generate.py --profiles` export and separate handling.

The default output root is `<repo>/.private/deliveries`; only this exact subtree
is permitted inside Git. `.private/`, delivery directories and files use 0700/0600;
symlinks and unsafe writable parents are refused. SOPS, age keys and enrollment
transaction state keep their existing locations.

**`git clean -fdx` deletes ignored files, including `.private/`.** Gitignore protects
against accidental commits; it is not backup or encryption. Keep a protected backup
outside the checkout and never serve the private tree.

Existing `~/kudyablik-access` remains usable for retained rollout/sync with explicit
`--output-root`; `generate-all` stays inside the ignored delivery subtree.
Never migrate a pending sync/rollout: finish it using its original root/code first.
For completed batches, retain the original tree, copy the entire tree (including
hidden staging/receipts) into an empty new root, and verify file checksums and
0700/0600 permissions before switching. Do not edit receipts or reissue invitations.
Changed source fingerprints still require explicit reconciliation; copying alone
does not authorize replaying an old batch. Keep originals until acceptance.

During an operation, keep the same protected, nonsynced `--output-root` and `--state-dir`.
Never use iCloud/shared storage or edit/deploy concurrently. Keep inventory, SOPS
and code unchanged during a pending operation. On failure, use the exact printed
retry command: committed credentials are reused, matching servers are not redeployed,
completed packages are not overwritten, and publication copies the same IDs.
State under `~/Library/Application Support/bedrin-infra/enrollment` contains only
nonsecret sync metadata and encrypted SOPS transaction backups. Completed
`sync.json`, `rollout.json`, `package.json` and generated deliveries are disposable:
the durable baseline/keys survive in SOPS. `sync-pending.json`, unfinished rollout
receipts and local transaction backups remain essential DURING an operation.
A durable pending marker without its matching journal fails closed; see
[lost-journal reconciliation](DISASTER_RECOVERY.md#personal-invitations-and-lost-journals).
There is no cross-server atomic rollback. Readiness checks
are not phone acceptance tests; retain working profiles until new imports work.
AWG runtime verification compares peer public-key membership with SOPS, alongside
health/network checks. It does not prove runtime PSKs, AllowedIPs or header
parameters match; config-file mtime is not runtime drift evidence for AWG.

**Existing deliveries / migration:** old single-PDF packages, receipts and published
IDs are preserved. Incomplete old rollouts must be reconciled with their previously
reviewed code/inputs before sync; never delete a pending receipt to bypass the guard.
Completed legacy deliveries require explicit `--migrate-delivery` when refreshing
those devices through rollout/sync. Recover their keys into SOPS first. Refreshing
now reuses the preferred invitation; it does not issue a replacement automatically.
Old files/IDs stay intact. `generate-all` does not need legacy receipts.

Public ciphertext repair is a separate approved operation: verify the exact ID is
actually missing (trusted HTTPS404), generate a local package using the same SOPS
ID/key and a fresh random AES-GCM nonce, inspect `public/`, then explicitly publish.
Never replace an existing live blob with regenerated ciphertext merely to refresh
a guide. Ordinary `generate-all` discards public artifacts; ordinary sync publishes
only newly issued, unpublished invitations. Removing ciphertext alone never revokes
already imported VPN credentials. The publication playbook refuses a different
existing blob at the same ID; byte-identical publication retries are allowed.

For explicit reissues, `publish-pending` prepares a protected static-only draft and
prints its exact approval command. The draft contains the reviewed common frontend
and only preferred, authorized, unpublished ciphertexts; no PDFs, keys or private URLs.
`--apply` uses `clients-site.yml` with `clients_site_publication_only=true`, skipping
Caddy/Compose preparation and all service actions. Expected ciphertext SHA256s are
saved in SOPS BEFORE copying. Publication is recorded only after every public `.bin`
and common asset returns the exact expected bytes over HTTPS. Failures keep the
same IDs/keys unconfirmed. If local drafts are lost, preview again: matching public
ciphertext is authenticated and reused against the durable hash; different live
data is refused. A confirmed missing blob needs a fresh reviewed nonce/draft.
Completed publication receipts are disposable; generation alone never marks success.

Advanced troubleshooting (standalone entry points remain supported):

```bash
./apps/clients/enroll.sh list
./apps/clients/enroll.sh validate
# Explicitly complete a reviewed partial enrollment, preserving existing keys:
./apps/clients/enroll.sh add-batch devices.yml --complete-missing --trusted-family --apply
# Recover an interrupted local SOPS transaction, then resume the printed sync:
./apps/clients/enroll.sh recover
./apps/clients/enroll.sh recover --apply
# Explicit legacy delivery refresh (review plan, then add --apply):
./apps/clients/enroll.sh rollout devices.yml --migrate-delivery
# Local-only emergency credential removal; deployment is STILL required:
./apps/clients/enroll.sh revoke DEVICE
./apps/clients/enroll.sh revoke DEVICE --apply
```

For separately reviewed manual revocation: deploy `netcup.yml --tags peers`,
`cherry.yml --tags peers`, `amneziawg.yml --tags peers`; activate only AWG with
`clients-rollout.yml --limit apps-ovh --tags activate -e clients_rollout_activation_approved=true`,
then run `clients-rollout.yml --tags verify` (all use `-i inventory/hosts.yml`).
Exact-ID ciphertext removal remains `clients-invitation-remove.yml --limit apps-ovh
-e clients_invitation_removal_approved=true -e clients_invitation_id=EXACT_ID`.
Never restore old public packages after revocation: removing a local file does not
remove remote ciphertext, and removing ciphertext alone never revokes imported VPN.
No Tailscale, routing or shared firewall change is made by sync.

Dummy-only tests use Ansible's Python plus existing packaging, SOPS/age, Xray and
Docker with the pinned AWG image already present; no new dependency is installed:

```bash
PYTHONDONTWRITEBYTECODE=1 /path/to/ansible/python -B -m unittest discover -s apps/clients -p test_enroll.py -v
```

## Production desired state

`clients_site_enabled: true` in OVH inventory preserves the deployed site.
WordPress writes `production.env` with base Compose, Warpgate, then Connect last.
Both ordinary WordPress and Warpgate paths import `tasks/clients-site-config.yml`;
no manual `COMPOSE_FILE` append is needed. Existing routes, networks, certificates
and volumes are retained. Caddy is not recreated for invitation updates.

The publisher `playbooks/clients-site.yml` requires explicit approval and a reviewed
`clients_public_dir`. It copies only assets/ciphertext without deleting other
invitations. Public data lives at `/var/lib/bedrin-infra/connect/`; the read-only
mount and Caddy wrapper live in `/opt/bedrin-infra/wordpress-production/`.
The DNS-only A record points `connect.kudyablik.eu` to `57.131.201.160`.
Trusted HTTPS, CSP, no-referrer/no-store, disabled access logs, restricted paths
and no directory listings are active.

Generate an enrolled device’s package locally, then publish only its `public/`:

```bash
.venv/bin/python apps/clients/generate.py mother-android "$HOME/mother-access" --existing --profiles
ansible-playbook -i inventory/hosts.yml playbooks/clients-site.yml --limit apps-ovh \
  -e clients_site_preparation_approved=true -e clients_public_dir="$HOME/mother-access/public"
```

A new package has a fresh invitation ID/key; older published invitations remain
valid until explicitly removed. Generation never enrolls or deploys credentials.
Keep the working phone profile until the new import succeeds. Check fresh imports,
store → same-tab return, clipboard/file fallback and the Android checks above on
each actual device. Local/server tests cannot establish phone behavior.

For rollback, restore only the affected reviewed static/config files from the
protected deployment backup. Do not recreate Caddy for a ciphertext replacement.
Credential revocation remains a separate operation on all three VPN servers.
