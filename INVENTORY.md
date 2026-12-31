# Infrastructure inventory

Evidence date: **18 October 2026**. **VERIFIED** = read-only SSH, public DNS,
WHOIS or local source inspection in this audit. **OWNER** = supplied by owner;
**DOCUMENTED** = earlier record, not re-tested. **TO VERIFY** requires the named
owner action. No provider accounts or private credentials were opened. Capacity
below is observed guest capacity, not the purchased plan name.

## Machines

| Resource / provider | Addresses and purpose | Observed OS / capacity | Management and recovery |
| --- | --- | --- | --- |
| Netcup `vpn-netcup` | Public `159.195.124.38`, IPv6 `2a03:4000:a:153d:588d:26ff:febf:ab81`; TS `100.96.230.73`; REALITY VPN | VERIFIED Debian13.7, 2 vCPU, ~2 GiB RAM, 58 GiB root | VERIFIED `bedrin` SSH22 + sudo; provider console/account recovery TO VERIFY |
| Cherry `vpn-cherry` | Public `88.216.62.157`, private NIC `10.199.247.19`; TS `100.91.143.56`; HTTPS VPN | VERIFIED Ubuntu26.04.1, 1 vCPU, ~1 GiB RAM, 19 GiB root | VERIFIED `bedrin` SSH22 + sudo; provider console/account recovery TO VERIFY |
| OVH `apps-ovh` | Public `57.131.201.160`; TS `100.89.227.22`; applications, rescue and AWG | VERIFIED Ubuntu26.04.1, 2 vCPU, ~4 GiB RAM, 38 GiB root | VERIFIED `bedrin` SSH22 + sudo; Warpgate HTTPS responds. Provider console and retained initial `ubuntu` login DOCUMENTED, not exercised |
| ASUS `bedrin-asus` | LAN `192.168.2.32`, TS `100.93.14.16`; media server, subnet router, optional exit node | VERIFIED **ASUS PN41**, Pentium Silver N6000 / 4 cores, ~7 GiB usable RAM, Ubuntu26.04; 476.9 GiB NVMe (393 GiB root filesystem), 931.5 GiB ext4 `/data` | VERIFIED `bedrin` SSH + sudo; local display/keyboard recovery. DHCP gateway **`192.168.2.1`**; actual household router model/account TO VERIFY |
| Windows `bedrin-tower` | TS `100.78.42.51`; RDP TCP3389 | VERIFIED Windows/online from peer status only; release, capacity and LAN IP TO VERIFY | DOCUMENTED VPN/Warpgate RDP and physical JetKVM recovery. Owner verify Windows/BitLocker recovery and backups |
| JetKVM | LAN `192.168.2.132`; HTTP/HTTPS + UDP | OWNER address; route approved/distributed VERIFIED, but **TCP80/443 unreachable from ASUS; neighbor FAILED** | TO VERIFY power, Ethernet, IP reservation and firmware locally; no reset/update attempted |
| DO legacy Droplet `53782542` | `178.62.36.139`, historic `bedrin.me` workloads | DOCUMENTED WordPress/Ghost/Mailu/bot; **OWNER confirms powered off**, along with all other DO workloads | No SSH/start attempted. Owner-managed retirement; preserve archives/volumes listed in DR; deletion and remaining charges not confirmed |
| Former DO App Platform `sniffy-static-website` | Historical static Sniffy hosting; **OWNER confirms moved to Cloudflare** | No longer an active DO hosting dependency; exact Cloudflare project/product TO VERIFY in dashboard | All DO workloads are off per owner; old resources' deletion/billing status not confirmed |

ASUS is a Linux mini-PC despite the historical “router” label. Its sibling README
says PN42; live DMI says PN41. This audit changes neither that repository nor home
settings. Other hosts' public IPv6 assignments remain TO VERIFY, not assumed absent.

## Services, persistence and configuration ownership

All VPS application units, Docker and `tailscaled` were enabled/active. No failed
units on the four Linux hosts. Controlled OVH reboot tests previously passed;
this audit did not repeat them. Enablement alone is not a reboot test, and full
disaster recovery remains unrehearsed.

| Host | Live services / important listeners | Git → persistent location / startup |
| --- | --- | --- |
| Netcup | Xray26.10.10 host TCP443; SSH22; TS UDP41641 | `playbooks/netcup.yml`, vars/templates → `/opt/bedrin-vpn`; `bedrin-vpn.service` |
| Cherry | Xray26.10.10 **127.0.0.1:10000**; host Caddy2.11.7 TCP80/443, admin127.0.0.1:2019; SSH22; TS UDP41641 | `playbooks/cherry.yml`, vars/templates → `/opt/bedrin-vpn-cherry`; `bedrin-vpn-cherry.service`; certificate volume `bedrin-vpn-cherry_caddy_data` |
| OVH | WordPress7.1.3/PHP8.3.35, MySQL8.4.11; Sniffy3.1.14 (loopback18085); shared Caddy2.11.7 TCP80/443; Warpgate0.29.2 private8888; AWG3.1 publicUDP585; SSH22; TS UDP41641 | Separate app playbooks + `apps/` → `/opt/bedrin-infra/{wordpress-production,sniffy,warpgate,amneziawg,network}`; corresponding `bedrin-*` units; data `/var/lib/bedrin-infra`. Commands in OPERATIONS |
| OVH Krakestra · 31 Dec 2026 | VERIFIED Head and M4 Arm `b3a46fa` (wire v4/v5), shared HTTPS at `krakestra.bedrin.me` → private TCP8080. [Head policy](apps/krakestra/head.yaml) pins `macbook`, `macbook-m1` and `ubuntu`. Use `list_arms` for live connections. | [Playbook](playbooks/krakestra.yml) and [Head files](apps/krakestra/) → `/opt/bedrin-infra/krakestra`, `bedrin-krakestra.service` active and boot-enabled. In-memory queue, no database or data volume. [Runbook](OPERATIONS.md#krakestra-head) |
| ASUS | Plex1.43.1 TCP32400; socat **TS:32000 →127.0.0.1:32400**; gluetun3.41.1/qBittorrent4.6.7, Radarr6.1.1, Sonarr4.0.17, Bazarr1.5.6, Prowlarr2.3.5, Jackett0.24.2327, FlareSolverr3.5.0, Netdata2.10.3 | Separate `../bedrin-asus/ansible` → `/opt/mediastack/docker-compose.yml`, protected `.env`, `/data`; enabled `mediastack.service` requires `/data`, disk guard and Plex proxy units/timers |

ASUS publishes TCP6767/7878/8080/8989/9117/9696/19999 on all IPv4 interfaces.
UFW/tailnet policy still matter; no claim of internet exposure. VPS image
references match Git's immutable pins; ASUS uses version tags. Its stack was
inventoried, not exhaustively reconciled with every sibling template. No ASUS
application backup schedule verified; disk guards/cleanup are **not backups**.

Manual persistent inputs outside declarative VPS desired state:

- All four Linux nodes: Tailscale authentication/preferences in
  `/var/lib/tailscale/tailscaled.state` (root 0600), console policy/route approvals.
  Never dump this file. VPS installer does not restore these preferences.
- ASUS: JetKVM advertisement is unmanaged with sibling default
  `tailscale_manage_advertise_routes:false`; exact observed setup/recovery in DR.
- OVH: initialized WordPress data, Warpgate users/MFA/target credentials/state,
  Caddy certificates, service enablement and protected release vars/artifacts.
  Git alone does not reconstruct these.
- Krakestra requires the GitHub OAuth App under `bedrin` (ID 4654384),
  `secrets/krakestra.sops.yml`, the separate age identity, pinned application
  source or saved amd64 image and each worker's own SSH signing identity.
  [Head policy](apps/krakestra/head.yaml) pins each machine's public fingerprint.

AWG's formerly manual public overlay is now tracked as
`apps/amneziawg/public-compose.yml` and copied by Ansible with the explicit
`amneziawg_public_enabled` mode. Production is true; private recovery overrides
false. The current production file already has the accepted contents/permissions;
no live activation or container recreation is required for this reconciliation.

## Domains

DNS/WHOIS VERIFIED on the evidence date. OWNER confirms all domains have
auto-renewal enabled and DNS has moved from DigitalOcean to Cloudflare and/or
Hover. Registry expiry and auto-renewal do not prove future payment. Direct
origin A answers are observed; dashboard proxy switches were not inspected.
Registrar, DNS host, CDN and VPS provider are separate roles.

| Domain | Registrar / account evidence | DNS / authoritative nameservers | Records and dependencies | Expiry / owner action |
| --- | --- | --- | --- | --- |
| `kudyablik.eu` | VERIFIED EURid WHOIS Spaceship, Inc.; OWNER purchase13 Oct2026 €5.08 | Cloudflare: `naomi.ns.cloudflare.com`, `wesley.ns.cloudflare.com` | `connect`, `console` →OVH; `direct` **and `edge`** →Cherry. Apex A/AAAA/MX absent in queried answers. `edge` has a record but no configured Caddy route | OWNER auto-renew enabled. TO VERIFY exact expiry, renewal price/card and recovery email in Spaceship; purchase price is not renewal price |
| `zmirnofa.me` | VERIFIED Tucows; Hover retail account suggested by DNS/mail, **account TO VERIFY** | Hover: `ns1.hover.com`, `ns2.hover.com` | Apex/www →OVH. MX `mx.hover.com.cust.hostedemail.com`; DMARC `p=none`. Resend sender `wordpress@zmirnofa.me`; preserve DKIM/verification | VERIFIED expiry **13 Sep2027 09:53:04Z**; OWNER auto-renew enabled. Confirm Hover/Tucows reseller account, renewal price/card |
| `sniffy.io` | VERIFIED Tucows; reseller/account TO VERIFY via invoice | Cloudflare: same two NS | Apex/www Cloudflare IPv4/IPv6; OWNER static site moved from DO to Cloudflare, exact project TO VERIFY. `demo` →OVH directly. No A/CNAME found for `static.sniffy.io` | VERIFIED expiry **8 Nov2027 09:05:24Z**; OWNER auto-renew enabled. Identify reseller, renewal price/card and Cloudflare project |
| `bedrin.me` | VERIFIED Tucows; reseller/account TO VERIFY via invoice | Cloudflare: same two NS | `krakestra` → OVH 57.131.201.160 (29 Dec 2026). Apex and `mail` still →legacy DO IP. MX →iCloud `mx01/02.mail.icloud.com`, SPF includes iCloud, DMARC reject. OWNER/DOCUMENTED `admin@bedrin.me` moved to iCloud+; preserve Apple verification/DKIM | VERIFIED expiry **11 Aug2027 07:24:51Z**; OWNER auto-renew enabled. Identify reseller, renewal price/card; review legacy A records separately |

Reproduce public evidence with `dig NS/A/AAAA/MX`, selected SPF/DMARC TXT, and
`whois DOMAIN` (`whois -h whois.eu kudyablik.eu` for EURid). No need to copy public
verification tokens/DKIM contents here. Regaining access means recovering the
registrar account first for delegation/ownership, and the separate DNS account
for records; changing nameservers is not an account-recovery shortcut.

## Accounts, bills and recovery dependencies

| Account / service | Dependency | Exact owner confirmation / recovery action |
| --- | --- | --- |
| Netcup / Cherry / OVH | VPS power, consoles, IPs and restore | TO VERIFY each provider panel: service ID/plan, renewal, recurring cost/currency/tax, card, recovery email/MFA, independent console access. OVH hostname `vps-64eb1c66` |
| OVH Automated Backup Standard | Whole VM recovery | OWNER last confirmed point **16 Oct2026 23:14**, timezone unspecified; verify latest success/retention in panel before incident; not panel-verified in audit |
| Spaceship / Tucows reseller(s) | Domain ownership and renewal | Invoice/domain panel: confirm domain table; independent recovery email/MFA, no credentials in docs |
| Cloudflare / Hover | Active DNS, email, CDN and Cloudflare-hosted static Sniffy site | OWNER DNS migrated off DO; static Sniffy migrated to Cloudflare. Verify exact hosting project, account recovery/MFA; privately export current zones, preserving mail/static-site records |
| Tailscale | Enrollment, policy, route approvals | Existing Gmail identity DOCUMENTED; tags/preferences VERIFIED. Console Users/Billing: TO VERIFY owner/admins, actual plan/user count, key-expiry settings and recovery. Design in ARCHITECTURE |
| DigitalOcean | Powered-off legacy infrastructure; former static hosting migrated | OWNER confirms all DO workloads off, DNS migrated and static site moved to Cloudflare. Dashboard: TO VERIFY retained resources/volumes/snapshots/charges; no deletion before verified DR archives |
| GitHub `bedrin` / local SSH | Repository, one-time public-key bootstrap; registry pulls | Verify account/MFA, repo backup, independent Mac SSH-key recovery. GitHub public-key changes do not automatically update server authorized keys |
| Apple/iCloud+ / age identity | Mail, synced recovery artifacts, possibly passkeys | Verify independent Apple recovery, off-Mac encrypted backup and separate age-key custody. Local archive directories exist; sync/completeness not revalidated |
| Resend / container registries | Blog mail and pinned-image pulls | Verify account/MFA, domain and any plan billing; retain release/image kit. No API keys retrieved |
| Home ISP/router/power/disks | ASUS/Plex/JetKVM/home exit | TO VERIFY router recovery, `.32`/`.132` reservations, power restoration and independent `/data`/Windows backups |

WordPress archive paths/limits remain in [DR](DISASTER_RECOVERY.md).

## Consistency findings — highest risk first

| Priority / class | Evidence / consequence | Proposed follow-up, not applied |
| --- | --- | --- |
| Availability / UNKNOWN | JetKVM TCP80/443 and neighbor probes failed; it may be powered off. Route advertisement/approval/acceptance verified, not a routing-failure diagnosis | Check power/Ethernet/IP first; end-to-end WebRTC/UDP reachability is a separate, unverified test |
| Reproducibility / resolved locally | Exact AWG public override now tracked/copied by Ansible; private mode explicitly removes it | Production already matches; no live change/recreation needed. Future preparation must select the intended mode |
| High recovery / stale procedure | Old Warpgate rollback archive predates AWG/Connect; wholesale restore can remove overlays/guard coverage | Unsafe copy-paste rollback replaced by scoped comparison guidance in DR; archive retained unchanged |
| Policy / reconciled locally | `tailscale.json` now matches the owner-confirmed console export, including JetKVM UDP and both OVH exact-IP grants | No console application performed or needed; ASUS TCP22 tightening remains a separate proposal. Historical allow-all file is not a restore source |
| High recovery / manual persistent | ASUS JetKVM route and VPS TS preferences/authentication outside VPS Ansible; no verified ASUS backup plan | DR restoration gates; owner verify expiry, backups and approvals |
| Medium security / proposed tightening | ASUS TCP22: no Xray permission/identified managed consumer; retained SSH journal since13 Oct has zero accepted logins from both VPS TS IPs | Confirm no manual jump-host use, then remove only TCP22; exact proposal in ARCHITECTURE |
| Medium documentation / corrected locally | AWG “unpublished”, Warpgate “boot-disabled”, OVH “no accepted routes”; isolated DR omitted `clients_site_enabled:false`; sibling README says PN42 while hardware says PN41 | This repository's docs corrected; sibling repo, production and playbooks unchanged |
| Medium DNS/account / UNKNOWN | `edge` has a Cherry record; legacy DO A records remain despite owner-confirmed shutdown; exact Cloudflare static project and remaining DO charges unknown | Review legacy records, Cloudflare hosting details and DO retirement separately; auto-renew is owner-confirmed enabled everywhere |
| No observed drift in checked files | VPS pins, checked Compose/units, rendered Netcup/Cherry and OVH guard hashes match Git; live guard/network membership agree | Keep pins/routing. Xray tests, Caddy adaptation and resolved Compose checks passed; no full client/restore test; prior controlled OVH reboots passed and were not repeated |

No SOPS decryption, invitation inspection, Windows login, provider login, restart,
policy application or live Ansible playbook. HTTP health does not prove VPN
acceptance; enabled units do not prove disaster recovery.
