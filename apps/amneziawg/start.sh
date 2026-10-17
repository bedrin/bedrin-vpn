#!/bin/bash
set -euo pipefail

# Explicit userspace startup; awg-quick up tries a kernel module first.
amneziawg-go -f awg0 &
awg_pid=$!

cleanup() {
  kill "${awg_pid}" 2>/dev/null || true
  wait "${awg_pid}" 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 143' TERM
trap 'exit 130' INT

for _ in {1..50}; do
  [ -S /run/amneziawg/awg0.sock ] && break
  kill -0 "${awg_pid}"
  sleep 0.1
done
awg setconf awg0 <(awg-quick strip /config/awg0.conf)
ip address add 10.203.60.1/24 dev awg0
ip link set awg0 mtu 1280 up
iptables -P FORWARD DROP
iptables -A FORWARD -i awg0 -o eth0 -s 10.203.60.0/24 -j ACCEPT
iptables -A FORWARD -i eth0 -o awg0 -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
iptables -t nat -A POSTROUTING -s 10.203.60.0/24 -o eth0 -j MASQUERADE
wait "${awg_pid}"
