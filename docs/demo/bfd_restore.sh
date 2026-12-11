#!/usr/bin/env bash
# Remove the nft drop filter on isp-pe1 eth1 and wait for primary BGP path to return.
set -euo pipefail

echo ""
echo "== Restore primary link (remove nft drop) =="
docker exec clab-pco-isp-pe1 nft delete table inet drill
T0=$(python3 -c 'import time; print(f"{time.monotonic():.6f}")')
OUT=$(docker exec clab-pco-hq-edge sh -c 'while ! ip route show default | grep -q "192.0.2.1 "; do sleep 0.1; done; ip route show default')
T1=$(python3 -c 'import time; print(f"{time.monotonic():.6f}")')
python3 -c "print(f'Primary restored after {$T1 - $T0:.2f}s')"
echo "$OUT"
docker exec clab-pco-hq-edge vtysh -c "show bfd peers json" | python3 -c "
import sys, json
for p in sorted(json.load(sys.stdin), key=lambda x: x['peer']):
    print(f'  BFD {p[\"peer\"]}: {p[\"status\"]}')
"
