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
existing SOPS identity, after separate approval; it never enrolls or deploys.
Choose a new absolute, nonsynced output directory outside Git. Directories are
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
    offline/private-access.pdf 6 pages Apple / 7 Android, pikepdf AES-256 / R6
    profiles/                optional --profiles; plaintext, sensitive files
```

One in-memory normalized model feeds both AES-GCM and the single Typst template.
The first two PDF pages fit a phone screen; full profiles remain A4 for recovery.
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

Happ's official Android APK 4.7.1 registers `happ://add/`, not bare `vless://`:
the portal wraps only the app-opening link; clipboard links and QR payloads stay
unchanged. Native dispatch/import still needs a phone retest. Full JSON opens a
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

Owner-confirmed mapping: `dmitry-travel-iphone` -> existing `iphone`,
`olga-travel-android` -> existing `android`, on all three servers. Their existing
credentials are preserved. Mother/Father have independent UUIDs on both Xray
servers and independent AWG peers at `.4`/`.5`, allocated after live/SOPS checks.
`vera-ipad` has independent UUIDs and its own AWG peer at `.6`.
`apps/clients/export.sh --status` reports current labels/presence only.

After separate enrollment approval, append only missing identities using the
existing SOPS editor and upstream key generation: two independent Xray UUIDs and
one AWG keypair/address/PSK per new device. Deployment approval is separate;
Netcup first, test, then
Cherry/OVH. Do not blindly deploy OVH's preparation-only base Compose over the
approved production activation override. No enrollment database or automatic peer
installation was added.

All family profiles inherit approved Plex `100.93.14.16:32000/TCP`, JetKVM
`192.168.2.132:80,443/TCP` and UDP, and RDP `100.78.42.51:3389/TCP`, subject to
existing Tailscale grants. They are not internet-only guest credentials. No new
server routing policy or home/Tailscale access is introduced. Android app selection
is a client-side setting.

Publishing copies new files without deleting existing invitations. Deleting a local
`<id>.bin` does **not** remove its published copy. After separate explicit approval
for the exact opaque ID, the independent removal playbook unlinks just that file:

```bash
ansible-playbook -i inventory/hosts.yml playbooks/clients-invitation-remove.yml \
  --limit apps-ovh \
  -e clients_invitation_removal_approved=true \
  -e clients_invitation_id=REPLACE_WITH_EXACT_32_CHARACTER_ID
```

It refuses invalid IDs, redirected parent directories and directory targets. It
does not restart services, delete unrelated IDs or run during publishing. Remove
the withdrawn ciphertext from local publish sources too: copying an older source
back would republish it. Check that the remote URL returns 404 after the separately
approved operation; no production removal has been tested here.

Removing published `<id>.bin` stops future retrieval; it does **not** revoke downloaded
bundles or imported profiles. For compromise, separately approve removal of that
device's UUID on both Xray servers and AWG peer on OVH, persist in SOPS/config,
terminate old sessions and verify old profiles fail after restart. Dmitry's actual
label is `iphone`, Olga's `android`. Replace only the affected device's credentials;
leave every other device and shared server/header keys unchanged. Delete local copies.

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
