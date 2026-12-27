# Bedrin infrastructure

Personal VPN, family access and recovery infrastructure using Ansible, Docker
Compose, SOPS/age and host Tailscale. Three independent VPN entry points keep
internet egress independent of the home network.

| Endpoint | Purpose |
| --- | --- |
| Netcup `159.195.124.38:443/TCP` | VLESS + REALITY + XHTTP |
| `direct.kudyablik.eu:443/TCP` → Cherry | VLESS + XHTTP over Caddy HTTPS |
| OVH `57.131.201.160:585/UDP` | Official userspace AmneziaWG 3.1, MTU 1280 |
| https://connect.kudyablik.eu | Encrypted static family onboarding |
| https://console.kudyablik.eu/@warpgate | Browser rescue, password + mandatory TOTP |
| https://zmirnofa.me / https://demo.sniffy.io | WordPress / Sniffy |

Start with:

- [Inventory](INVENTORY.md): machines, domains, providers, billing and unknowns.
- [Architecture](ARCHITECTURE.md): diagram, allowed flows, Tailscale policy and
  Google-independent administration plan.
- [Operations](OPERATIONS.md): local setup, validation, deployment and rollback.
- [Disaster recovery](DISASTER_RECOVERY.md): VPS bootstrap, preserved WordPress
  recovery, ASUS subnet router and Tailscale restoration.
- [Family clients](CLIENTS.md): onboarding, delivery, acceptance and revocation.
- [Ubuntu Desktop worker](hyperv/ubuntu-worker/README.md) for the personal Hyper-V host.

`inventory/hosts.yml` and `inventory/group_vars/` remain the machine-readable host
settings. `playbooks/site.yml` provisions the three VPS; application and Tailscale
playbooks remain separate. `apps/` contains pinned service configurations.
Only encrypted secrets belong in Git; the age identity and recovery artifacts
are stored separately as described in DR.

The 18 October 2026 audit was read-only. `tailscale.json` now matches the
owner-confirmed console export; it has not been applied. ASUS TCP22 removal
remains a separate, unapplied proposal in ARCHITECTURE.
Manual persistent settings and proposed changes are recorded in the linked docs;
production changes require separate approval. Family real-device acceptance
continues separately.
