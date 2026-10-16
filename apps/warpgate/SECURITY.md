# Accepted security decisions

Retain these owner-approved settings unchanged.

- **Sessions:** tested 15-minute idle expiry, one-hour cookie age and no extra
  absolute reauthentication limit. Active WebSockets can keep a session alive;
  an unlocked browser or stolen valid session can remain usable until expiry,
  revocation or logout. Password + mandatory TOTP remain required for login.
- **bedrin-tower RDP:** TLS 1.2 and NLA, with certificate verification disabled,
  are explicitly accepted over the restricted Tailscale path to
  `100.78.42.51:3389/TCP`. Encryption remains, but X.509 server identity is not
  checked; identity assurance relies on Tailscale and the host forwarding guard.
  Compromise of that trusted path/endpoint can expose the RDP credentials/session.
  This exception applies only to this RDP target, not Caddy's Warpgate upstream.

- **SSH:** separate Warpgate-managed Ed25519 key and `rescue` user; source-restricted
  key-only SSH, no forwarding or Docker membership, sudo requires the owner's
  independently chosen Unix password. Personal `bedrin` access is separate.
- **Network boundary:** containers share OVH's Tailscale identity. The host guard,
  restricted bridge membership and narrow grants enforce service-specific access;
  root/Docker administrators remain trusted. Public Caddy uses verified upstream
  TLS. Never enable forwarded-header trust/public access without the guard:
  bypassing Caddy could spoof client IPs and bypass per-IP login protection.
- **Recording:** disabled, including for privileged terminal input. Login requires
  password + mandatory TOTP; target permissions remain admin-only.
