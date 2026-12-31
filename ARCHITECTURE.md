# Architecture and Tailscale

Observed 18 October 2026; host evidence and limits are in [INVENTORY](INVENTORY.md).
The Krakestra paths below show the deployment design added 29 December 2026.
See [inventory](INVENTORY.md#services-persistence-and-configuration-ownership) for activation status.
The console policy was supplied in full by the owner during this audit; it was
not fetched through an API. No console policy, route, tag or production setting changed.

## Overview

Solid arrows are data paths; dotted arrows are optional/admin dependencies.
“Host” means the process uses the VPS network namespace; bridges are explicit.
The grants box is an access boundary, not another server.

```mermaid
flowchart TB
    FAMILY["Family devices · Europe / Russia"]
    OWNER["Owner · browser / personal Tailscale"]
    GPT["ChatGPT · OAuth · MCP"]
    ARM["macbook, macbook-m1 and ubuntu Arms<br/>distinct SSH keys · local Codex"]
    GH["GitHub · identity and public keys"]
    INTERNET["Internet · independent VPS egress"]

    subgraph NC["Netcup · 159.195.124.38"]
        NX["Xray · host network · TCP443<br/>VLESS / REALITY / XHTTP"]
        NT["Host tailscaled<br/>100.96.230.73 · vpn-entry"]
        NX --> NT
    end
    subgraph CH["Cherry · 88.216.62.157"]
        CX["Caddy HTTPS :443 · host network<br/>h2c → Xray 127.0.0.1:10000<br/>VLESS / XHTTP"]
        CT["Host tailscaled<br/>100.91.143.56 · vpn-entry"]
        CX --> CT
    end
    subgraph OVH["OVH · 57.131.201.160"]
        AWG["AWG userspace3.1 · UDP585<br/>10.203.60.0/24 → br-awg-out .18"]
        WEB["Shared Caddy · Docker bridge · HTTPS<br/>connect / console / blog / demo"]
        HEAD["Krakestra Head · private TCP8080<br/>in-memory job queue"]
        APPS["WordPress / MySQL / Sniffy<br/>separate application bridges"]
        WG["Warpgate · password + TOTP<br/>internal proxy .2 / egress .10"]
        GUARD["Host nftables guard · priority -10<br/>AWG: scoped home + public IPv4<br/>Warpgate: tower RDP only via Tailscale"]
        OT["Host tailscaled · 100.89.227.22<br/>rescue-console + exact-IP grants"]
        WEB --> APPS
        WEB -->|"br-krak-proxy · .27 to .26"| HEAD
        HEAD -->|"br-krak-out · HTTPS"| GH
        WEB -->|"verified upstream TLS · internal bridge"| WG
        WG --> GUARD
        AWG --> GUARD
        GUARD --> OT
        GUARD -->|"AWG public IPv4"| INTERNET
    end
    subgraph TAILNET["Encrypted Tailscale paths · scoped grants"]
        GRANTS["Scoped tailnet grants<br/>VPN: Plex / JetKVM / RDP<br/>Warpgate: RDP only"]
    end
    subgraph HOME["Home LAN · no public service exposure configured here"]
        ASUS["ASUS PN41 · Ubuntu<br/>100.93.14.16 / 192.168.2.32<br/>Plex proxy :32000 → :32400<br/>subnet router + optional exit"]
        KVM["JetKVM · 192.168.2.132<br/>route approved; device unreachable at audit"]
        TOWER["Windows tower · 100.78.42.51<br/>RDP TCP3389"]
        ASUS -->|"192.168.2.132/32 · LAN SNAT"| KVM
    end
    FAMILY --> NX
    FAMILY --> CX
    FAMILY --> AWG
    FAMILY -->|"encrypted invitation · HTTPS"| WEB
    OWNER -->|"browser rescue"| WEB
    GPT -->|"krakestra.bedrin.me/mcp"| WEB
    ARM -->|"outbound WSS /arms"| WEB
    NX --> INTERNET
    CX --> INTERNET
    NT --> GRANTS
    CT --> GRANTS
    OT --> GRANTS
    GRANTS -->|"Plex / JetKVM route"| ASUS
    GRANTS -->|"RDP"| TOWER
    OWNER -.->|"personal access / optional exit-node selection"| ASUS
    ASUS -.->|"optional home exit · not used by the VPS"| INTERNET
```

## Effective paths and trust

Netcup terminates REALITY itself (SNI/target `www.microsoft.com:443`, `/vpn`,
XHTTP `auto`, no Vision flow). Cherry terminates public TLS at Caddy on
`direct.kudyablik.eu`; only `/vpn` and descendants reach its loopback h2c backend.
Both Xray containers run as root in host networking. Their Freedom `finalRules`
block host addresses and permit the four home service classes shown above;
ASUS SSH is not permitted by the Xray configuration. Other private destinations
are not added to the allowlist. Xray opens host-originated outbound sockets:
there is no Docker bridge SNAT on these two VPN paths, and tailnet destinations
see the VPS identity rather than the phone. Public traffic exits each VPS directly.

OVH uses Docker bridges, not another Tailscale container. AWG client traffic is
SNATed **inside AWG** from `10.203.60.0/24` to `172.30.254.18`; the host guard
classifies bridge + source **before** Docker MASQUERADE. Docker then translates
outbound packets to OVH's public or Tailscale address. Warpgate has separate
egress `.10` and only tower RDP forwarding. Both ultimately share OVH's single
Tailscale identity; exact-IP grants do not identify an individual container.
Do not merge their host permissions or assume tags provide container isolation.

The shared `inet bedrin_rescue` table runs at priority -10, before ordinary
Docker/Tailscale filtering. It isolates application/rescue/AWG bridges, denies
unapproved forwarding into `tailscale0`, restricts backend HTTPS access to Caddy
and trusted host admins, allows the private rescue SSH hop `.2 →.1:22`, and
retains required replies. AWG IPv6 is disabled/dropped; client leak prevention
still requires separate real-device acceptance. Root/Docker admins are trusted.

### Krakestra

The existing Caddy terminates HTTPS for `krakestra.bedrin.me`. It shares the
internal `bedrin-krakestra_proxy` bridge (172.30.254.24/29) only with Head.
Head has no published port. Its separate `br-krak-out` bridge (172.30.254.32/29)
uses Docker DNS and IPv4 NAT. Before starting Head, systemd loads the dedicated
`inet bedrin_krakestra` rules at priority -11. They deny new connections to
the host, block forwarding between these bridges and other private networks
and allow outbound TCP443 through ens3 with replies. This permits public HTTPS,
without filtering by destination hostname. The shared rescue guard still applies.

Head authorizes the numeric GitHub ID and signs JWTs and task references.
Each Arm proves possession of its own pinned SSH key listed by GitHub for its
owner. The `macbook`, `macbook-m1` and `ubuntu` Arms initiate outbound WSS
connections. Project paths and Codex permissions stay on each worker.
No inbound worker port is required. Head needs no repository token, tailnet
route or private SSH key.
Head holds sockets, OAuth transactions and the optional job queue in memory.
A restart interrupts pending logins and sockets and discards queued prompts
and job IDs. Already accepted turns can continue on the Arms. Codex owns
history. Stable credentials preserve existing tokens and signed task IDs.

ASUS terminates the tailnet path for Plex; `socat` forwards TS:32000 to local
Plex32400. For JetKVM it forwards onto `enp2s0` with Tailscale subnet SNAT: JetKVM
sees ASUS's LAN source `192.168.2.32`, not a family client. Tower is a native
Tailscale peer; its RDP path does not depend on ASUS's subnet route. These are
family profiles with home access, not isolated internet-only guest credentials.

## Observed Tailscale state

| Node | Identity | Accept routes / DNS | Advertisements / selected exit | Filtering / persistence |
| --- | --- | --- | --- | --- |
| Netcup | `tag:vpn-entry` | true / false | None / none | Netfilter on (`2`), stateful off (`NoStatefulFiltering:true`), SSH off; Tailscale1.104.1 |
| Cherry | `tag:vpn-entry` | true / false | None / none | Same; Tailscale1.104.1 |
| OVH | `tag:rescue-console` | **true** / false | None / none | Same, plus shared guard required before daemon; Tailscale1.104.1 |
| ASUS | Untagged, user-owned | false / true | `0.0.0.0/0`, `::/0`, `192.168.2.132/32` / none | Netfilter on, stateful off, subnet SNAT on (`NoSNAT:false`), SSH off; Tailscale1.98.4 |

ASUS is the primary JetKVM route in peer maps; all three VPS have `.132` in table52.
This verifies route approval/distribution and acceptance, **not JetKVM health**.
The failed LAN neighbor/TCP probes may simply mean JetKVM was powered off; they
do not diagnose a routing failure. End-to-end browser/WebRTC reachability
(including UDP media/control) is a separate acceptance test, not established by
a route or a successful TCP probe.
The Mac sees ASUS as an available exit node, with none selected. None of the
three VPS selects an exit node. Other phones/tower exit selections were not
inspected. VPS IPv4 forwarding is1, IPv6 forwarding0; ASUS both1. ASUS persists
forwarding in `/etc/sysctl.d/99-tailscale.conf`; no explicit forwarding sysctl
file was found on OVH/Netcup in the checked paths, so Docker/startup remains a
dependency. Normal Tailscale `ts-forward`/MASQUERADE chains were observed on all
three VPS and ASUS. The live daemon argv on all four uses the standard state,
socket and UDP41641 arguments, with no extra flags.

An untagged device uses its user's identity; tagged servers use tags rather than
inheriting member-source permissions. Exact owner/account and key-expiry details
need console confirmation. `RunSSH:false` on all four nodes means ordinary
OpenSSH keys/accounts apply, even over Tailscale. The retained Tailscale SSH
member→self check rule does not enable the daemon or grant Unix SSH credentials.

Systemd and Tailscale state persist on disk; manual preference changes are not
shell-session-only. VPS Ansible installs/enables the daemon but does not log it
in or restore preferences. ASUS's sibling role manages forwarding/exit-node
advertisement, leaving subnet advertisements unmanaged by default. Reboot,
package-upgrade and fresh-host restoration were not tested; see DR.

## Console policy — reconciled Git, unapplied tightening

`tailscale.json` now matches the owner's full console export: JetKVM UDP was
added to `tag:vpn-entry`, alongside OVH exact-IP Plex TCP32000 and JetKVM
TCP80/443 + UDP grants. Tag owners, member permissions, RDP and Tailscale SSH
rules are preserved, **including ASUS TCP22**. This is local reconciliation only;
no console policy application is needed or performed. The console remains
operationally authoritative. `original-tailscala.json` remains an archival
allow-all policy, not a recovery baseline.

Separate owner approval is required before applying this tightening to either
Git or the console; TCP22 is retained now. After confirming no manual VPS→ASUS
jump-host/automation consumer, the exact proposal for **both console and Git**
changes only the existing ASUS grant (other grants unchanged):

```diff
--- a/tailscale.json
+++ b/tailscale.json
@@ -24,6 +24,6 @@
-    // VPN servers → ASUS (Plex and regular SSH).
+    // VPN servers → ASUS (Plex only).
     {
       "src": ["tag:vpn-entry"],
       "dst": ["100.93.14.16"],
-      "ip": ["tcp:32000", "tcp:22"]
+      "ip": ["tcp:32000"]
     },
```

No consumer was found in checked Git service definitions or ASUS managed
unit/cron/script references; retained ASUS SSH journal since13 October contained
zero accepted sessions from either VPS Tailscale IP. Retention/manual sessions
outside this window remain unknown. Xray does not need this grant, and
OVH→Netcup/Cherry Warpgate SSH is a different source/destination direction. Such
targets' credentials/reachability were not re-tested in this audit.

Keep the explicit member→internet rule: it documents intentional home-exit
access; no demonstrated benefit justifies deleting it. Exit-node permission,
advertisement, approval and selection are separate gates. Preserve OVH `/32`
grants and the host guard; replacing them with broader tags is not simplification.
See official [exit-node grants](https://tailscale.com/docs/features/exit-nodes/how-to/setup)
and [policy syntax](https://tailscale.com/docs/reference/syntax/policy-file).

## Failure boundaries

| Failure | Consequence / surviving path |
| --- | --- |
| ASUS, LAN or home power/ISP | Plex/JetKVM/home exit fail. Native tower RDP may survive if tower/power/ISP remain; independent VPS internet egress remains |
| OVH or its Caddy | Portal/blog/demo/browser rescue and deployed Head fail. AWG fails if host down. Netcup/Cherry remain independent. Imported VPN profiles do not need portal availability |
| Head or GitHub | Head downtime breaks MCP and Arm routing. Accepted turns may continue locally. GitHub failure blocks new login and key revalidation. Other sites and VPNs remain independent |
| Tailscale coordination | Cached paths/policies may continue, not guaranteed through expiry/restarts/NAT changes; enrollment/policy updates/recovery coordination unavailable. Public VPS VPN egress and ordinary public SSH do not require tailnet |
| Google authentication | Existing authenticated nodes need not immediately stop, but admin login/new enrollment/reauthentication can be blocked; independent passkey admin helps administration, not every existing Google-owned device login |
| Mac/age identity lost | SOPS cannot be recovered from ciphertext alone; preserve independent encrypted artifacts and separately recoverable age/SSH/provider credentials |

Tailscale describes the outage limits in [coordination server down](https://tailscale.com/docs/reference/coordination-server-down).

## Google-independent administration — design, not executed

**Recommend Option A first:** invite a separate **Admin** authenticated with a
passkey into this existing tailnet, keeping the Google Owner functional. An
Admin can manage users/devices, route approvals and policy; it is not ownership
migration. Use an incognito session to avoid accepting under the existing Google
login. No node reenrollment, key rotation or route changes are needed for adding
this administrator. Official [passkey-admin procedure](https://tailscale.com/docs/reference/tailnet-passkey-admin).

Passkeys remain beta and require an invitation to an existing tailnet. Acceptance
creates the identity's `<username>@passkey` home tailnet automatically; deleting
it removes memberships elsewhere, and the username cannot be reused. Choose a
non-Google recoverable manager such as Bitwarden/1Password, or a supported YubiKey.
Verify an independent recovery/backup path and sign-in from a second device before
depending on it; do not assume another hardware key is automatically enrolled.
Store recovery material separately from Google. Official [passkey limitations](https://tailscale.com/docs/integrations/identity/passkeys).

Current Personal pricing is **$0 for up to six users**, including an additional
admin identity within that limit; family VPN credentials are not automatically
Tailscale users. Confirm actual plan/occupied users in Billing before inviting:
new paid plans use seats, legacy plans may use active-user billing. The older
passkey page's active-user billing text is not sufficient for current pricing.
Basic Owner/Admin/Member roles are available on Personal; IT admin is an advanced
paid-plan role, so choose Admin here. Sources: [pricing](https://tailscale.com/pricing),
[April2026 plan change](https://tailscale.com/blog/pricing-v4),
[user roles](https://tailscale.com/docs/reference/user-roles).

**Option B, later:** Gmail/shared-domain tailnets require **Tailscale Support**
to switch IdP; self-service custom-domain migration does not cover this tailnet.
Owner is required, and shared-domain ownership transfer is also restricted.
Ask Support for a written in-place plan covering owner/user mapping, existing
node IDs/IPs and keys, tags/tag owners, grants, approved routes/exit node, auth
keys/expiry, billing, expected downtime and rollback. The public docs do not
guarantee preservation of every item for this Gmail migration. Keep both admin
paths and public SSH/provider access until that plan is approved and tested;
do not create a replacement tailnet or log out existing nodes as a shortcut.
Sources: [switch IdP](https://tailscale.com/docs/integrations/identity/switch-identity-provider),
[ownership limitations](https://tailscale.com/docs/features/sharing/how-to/change-role).

No accounts, invites, passkeys, support requests or policy changes were made.
