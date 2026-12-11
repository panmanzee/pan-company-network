#!/usr/bin/env bash
# Simulate silent primary WAN failure (link UP, all packets dropped) per WALKTHROUGH.md section 10.
set -euo pipefail

echo "== Before cut =="
docker exec clab-pco-hq-edge ip route show default
docker exec clab-pco-hq-edge vtysh -c "show bfd peers json" | python3 -c "
import sys, json
for p in sorted(json.load(sys.stdin), key=lambda x: x['peer']):
    print(f'  BFD {p[\"peer\"]}: {p[\"status\"]} ({p[\"profile\"]})')
"

echo ""
echo "== Silent failure on isp-pe1 eth1 (nft drop, link UP) =="
docker exec clab-pco-isp-pe1 sh -c "
nft add table inet drill
nft add chain inet drill i '{ type filter hook input priority -300; }'
nft add chain inet drill o '{ type filter hook output priority -300; }'
nft add chain inet drill f '{ type filter hook forward priority -300; }'
nft add rule inet drill i iifname eth1 drop
nft add rule inet drill o oifname eth1 drop
nft add rule inet drill f iifname eth1 drop
nft add rule inet drill f oifname eth1 drop
"
T0=$(python3 -c 'import time; print(f"{time.monotonic():.6f}")')
OUT=$(docker exec clab-pco-hq-edge sh -c 'while ! ip route show default | grep -q 192.0.2.13; do sleep 0.05; done; ip route show default')
T1=$(python3 -c 'import time; print(f"{time.monotonic():.6f}")')

docker exec clab-pco-isp-pe1 ip -br link show eth1 | awk '{print $1, $2, $4}'
python3 -c "print(f'BFD failover elapsed: {$T1 - $T0:.2f}s')"
echo "$OUT"
docker exec clab-pco-hq-edge vtysh -c "show bfd peers json" | python3 -c "
import sys, json
for p in sorted(json.load(sys.stdin), key=lambda x: x['peer']):
    print(f'  BFD {p[\"peer\"]}: {p[\"status\"]}')
"
