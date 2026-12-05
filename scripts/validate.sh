#!/usr/bin/env bash
# Fresh deploy + full test run + state dump. Run on the lab host: bash scripts/validate.sh | tee docs/evidence/lab-validation.txt
cd "$(dirname "$0")/.." || exit 1
echo "Lab validation run on $(hostname), $(date -Iseconds)"
echo '$ ./scripts/lab.sh up  (fresh deploy, then wait 40 s for BGP/OSPF/WireGuard to settle)'
./scripts/lab.sh down >/dev/null 2>&1
./scripts/lab.sh up >/dev/null 2>&1
sleep 40
echo '$ python3 -m pytest -v tests/'
python3 -m pytest -v tests/ 2>&1
x() { echo "\$ docker exec clab-pco-$1 $2"; docker exec "clab-pco-$1" sh -c "$2"; }
x hq-edge 'vtysh -c "show bgp ipv4 unicast summary"'
x hq-edge 'vtysh -c "show ip bgp 0.0.0.0/0"'
x isp-pe2 'vtysh -c "show ip bgp 198.51.100.0/28"'
x hq-edge 'vtysh -c "show ip ospf neighbor"'
x hq-edge 'ip route'
x hq-edge 'wg show | sed "s/^peer: .*/peer: (key trimmed)/"'
x hq-sw 'bridge vlan show'
x hq-edge 'nft list chain inet filter forward'
