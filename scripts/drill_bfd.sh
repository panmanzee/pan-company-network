#!/usr/bin/env bash
# BFD drill (run on the lab host after ./scripts/lab.sh up):  drill_bfd.sh [bfd|nobfd]
# The primary ISP link stays UP (interface up, carrier up) but isp-pe1 silently drops every packet on it.
# That is a "gray failure": only a liveness protocol can notice. We time how long hq-edge needs to
# move its default route to the backup ISP (isp-pe2, 192.0.2.13).
#   bfd   = normal lab config (BFD on the BGP sessions)  -> expect about 1 second
#   nobfd = BFD removed from both ends of the primary session -> BGP has to wait for its hold timer
set -u
MODE=${1:-bfd}
x() { docker exec "clab-pco-$1" sh -c "$2"; }
bfd_cfg() {   # $1 = "neighbor 192.0.2.x bfd profile lab" or "no neighbor 192.0.2.x bfd" style suffix: on|off
  if [ "$1" = off ]; then A="no neighbor 192.0.2.1 bfd"; B="no neighbor 192.0.2.2 bfd"
  else A="neighbor 192.0.2.1 bfd profile lab"; B="neighbor 192.0.2.2 bfd profile lab"; fi
  x hq-edge "vtysh -c 'conf t' -c 'router bgp 65010' -c '$A'" >/dev/null 2>&1
  x isp-pe1 "vtysh -c 'conf t' -c 'router bgp 64500' -c '$B'" >/dev/null 2>&1
}
cleanup() {
  x isp-pe1 "nft delete table inet drill" >/dev/null 2>&1 || true
  bfd_cfg on
}
trap cleanup EXIT
via() { x hq-edge "ip route show default" | grep -o 'via [0-9.]*' | head -1; }

echo "== mode: $MODE"
[ "$MODE" = nobfd ] && bfd_cfg off
for _ in $(seq 1 60); do [ "$(via)" = "via 192.0.2.1" ] && break; sleep 2; done   # start from a settled lab
sleep 5
echo "== 1. before: BFD peers and default route at hq-edge"
x hq-edge "vtysh -c 'show bfd peers brief'"
x hq-edge "ip route show default"
if [ "$MODE" = bfd ]; then
  x hq-pc1 "ping -c 150 -i 0.2 -W 1 203.0.113.10 > /tmp/ping.txt 2>&1" &
  PING=$!
  sleep 5
fi
echo "== 2. block all packets on isp-pe1 eth1 (interface stays UP)"
x isp-pe1 "nft add table inet drill
nft add chain inet drill i '{ type filter hook input priority -300; }'
nft add chain inet drill o '{ type filter hook output priority -300; }'
nft add chain inet drill f '{ type filter hook forward priority -300; }'
nft add rule inet drill i iifname eth1 drop
nft add rule inet drill o oifname eth1 drop
nft add rule inet drill f iifname eth1 drop
nft add rule inet drill f oifname eth1 drop"
x isp-pe1 "ip -br link show eth1"
T0=$(date +%s.%N)
LIMIT=300
while :; do
  if [ "$(via)" = "via 192.0.2.13" ]; then break; fi
  NOW=$(date +%s.%N)
  if [ "$(echo "$NOW - $T0 > $LIMIT" | bc -l 2>/dev/null || python3 -c "print(int($NOW-$T0>$LIMIT))")" = 1 ]; then echo "gave up after ${LIMIT}s"; break; fi
  sleep 0.1
done
T1=$(date +%s.%N)
printf '== 3. default route moved to the backup ISP after %.1f s\n' "$(python3 -c "print($T1-$T0)")"
x hq-edge "ip route show default"
x hq-edge "vtysh -c 'show bgp ipv4 unicast summary' | grep -E 'Neighbor|192.0.2'"
if [ "$MODE" = bfd ]; then
  wait "$PING"
  echo "== 4. ping result (150 pings, 0.2 s apart, hq-pc1 -> internet)"
  x hq-pc1 "tail -3 /tmp/ping.txt"
fi
echo "== 5. remove the block; primary comes back"
cleanup
for i in $(seq 1 60); do [ "$(via)" = "via 192.0.2.1" ] && break; sleep 2; done
echo "default route: $(via)  (after about $((i*2)) s)"
