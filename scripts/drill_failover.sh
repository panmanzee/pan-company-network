#!/usr/bin/env bash
# Failover drill (run on the lab host after ./scripts/lab.sh up):
# ping the internet from an HQ user, cut the primary uplink, measure loss, restore it.
set -u
x() { docker exec "clab-pco-$1" sh -c "$2"; }
# if the drill is interrupted, always put the primary link back
trap 'x isp-pe1 "ip link set eth1 up" >/dev/null 2>&1 || true' EXIT
INT=0.2; COUNT=450          # 450 pings every 0.2 s = 90 s
echo "== 1. before: best default route at hq-edge (primary = isp-pe1, local-pref 200)"
x hq-edge "vtysh -c 'show ip bgp 0.0.0.0/0' | sed -n 1,12p; ip route show default"
echo "== 2. start $COUNT pings hq-pc1 -> 203.0.113.10 (every ${INT}s)"
x hq-pc1 "ping -c $COUNT -i $INT -W 1 203.0.113.10 > /tmp/ping.txt 2>&1" &
PING=$!
sleep 10
echo "== 3. t=10s: cut the primary uplink (isp-pe1 eth1 down)"
x isp-pe1 "ip link set eth1 down"
sleep 3
echo "-- 3s later: route at hq-edge"
x hq-edge "ip route show default"
echo "-- NAT source seen on the backup link (isp-pe2 eth3):"
x isp-pe2 "timeout 3 tcpdump -lni eth3 -c 2 icmp 2>/dev/null"
echo "-- branch still reaches HQ server over the tunnel (br-pc1 -> 10.10.20.10):"
x br-pc1 "ping -c 2 -W 2 10.10.20.10 | tail -2"
sleep 20
echo "== 4. t=~35s: restore the primary uplink"
x isp-pe1 "ip link set eth1 up"
sleep 8
echo "-- route back on the primary:"
x hq-edge "ip route show default"
wait "$PING"
echo "== 5. result"
x hq-pc1 "tail -3 /tmp/ping.txt"
x hq-pc1 "cat /tmp/ping.txt" | python3 -c '
import re, sys
seen = {int(m.group(1)) for m in re.finditer(r"seq=(\d+)", sys.stdin.read())}
lost = [s for s in range('"$COUNT"') if s not in seen]
runs, start = [], None
for s in range('"$COUNT"' + 1):
    if s in lost and start is None: start = s
    if (s not in lost) and start is not None: runs.append((start, s - 1)); start = None
print(f"lost {len(lost)} of '"$COUNT"' pings, outage runs (seq ranges): {runs}")
print("estimated outage per run: " + ", ".join(f"{(b - a + 1) * '"$INT"':.1f}s" for a, b in runs))'
