# Accepted security decisions

Owner-approved on 2026-10-16; retain these settings unchanged.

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

No CA, Windows changes or further timeout/certificate work is required.
