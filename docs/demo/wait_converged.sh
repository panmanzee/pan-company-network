#!/usr/bin/env bash
set -euo pipefail

for i in $(seq 1 30); do
  BGP=$(docker exec clab-pco-hq-edge vtysh -c "show bgp ipv4 unicast summary json" 2>/dev/null | python3 -c "import sys,json; p=json.load(sys.stdin).get('peers',{}); print(int(p.get('192.0.2.1',{}).get('state')=='Established' and p.get('192.0.2.13',{}).get('state')=='Established'))" 2>/dev/null || echo 0)
  BFD=$(docker exec clab-pco-hq-edge vtysh -c "show bfd peers json" 2>/dev/null | python3 -c "import sys,json; ps=json.load(sys.stdin); print(int(sum(1 for p in ps if p.get('status')=='up')==2))" 2>/dev/null || echo 0)
  OSPF=$(docker exec clab-pco-hq-edge vtysh -c "show ip ospf neighbor json" 2>/dev/null | python3 -c "import sys,json; ns=json.load(sys.stdin).get('neighbors',{}); print(int(any(n[0]['nbrState'].startswith('Full') for n in ns.values())))" 2>/dev/null || echo 0)
  if [ "$BGP" = 1 ] && [ "$BFD" = 1 ] && [ "$OSPF" = 1 ]; then
    echo "Converged in ${i}s (BGP Established, BFD up, OSPF Full)"
    break
  fi
  sleep 1
done

docker exec clab-pco-hq-edge vtysh -c "show bgp ipv4 unicast summary" | grep -E "Neighbor|192\.0\.2\."
docker exec clab-pco-hq-edge vtysh -c "show bfd peers brief"
docker exec clab-pco-hq-edge vtysh -c "show ip ospf neighbor" | grep -E "Neighbor|192\.0\.2\."
docker exec clab-pco-hq-edge ip route show default
