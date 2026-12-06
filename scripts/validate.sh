#!/usr/bin/env bash
# Fresh deploy + full test run + state dump. Run on the lab host: bash scripts/validate.sh | tee docs/evidence/lab-validation.txt
# Any failure (deploy, test, skipped live test) makes the script exit non-zero.
set -euo pipefail
cd "$(dirname "$0")/.."
export LAB_REQUIRED=1      # live tests fail instead of skipping when the lab is not running
echo "Lab validation run on lab-host, $(date -Iseconds)"
echo '$ ./scripts/lab.sh up  (fresh deploy, then wait 40 s for BGP/BFD/OSPF/WireGuard to settle)'
./scripts/lab.sh down >/dev/null 2>&1 || true
./scripts/lab.sh up
sleep 40
# the tests must run with the pytest version pinned in requirements.txt (use the virtualenv), not whatever the OS ships
want=$(sed -n 's/^pytest==//p' requirements.txt)
have=$(python3 -m pytest --version 2>&1 | awk '{print $2}')
[ "$want" = "$have" ] || { echo "FAIL: pytest $have is installed, requirements.txt pins $want (activate the virtualenv)"; exit 1; }
echo "pytest $have (pinned in requirements.txt)"
echo '$ python3 -m pytest -v -rs tests/'
python3 -m pytest -v -rs tests/ 2>&1 | sed "s#$PWD#<repo>#g" | tee /tmp/pytest-out.txt
if grep -qi ' skipped' /tmp/pytest-out.txt; then echo "FAIL: tests were skipped"; exit 1; fi
x() { echo "\$ docker exec clab-pco-$1 $2"; docker exec "clab-pco-$1" sh -c "$2"; }
x hq-edge 'vtysh -c "show bgp ipv4 unicast summary"'
x hq-edge 'vtysh -c "show bfd peers brief"'
x hq-edge 'vtysh -c "show ip bgp 0.0.0.0/0"'
x isp-pe2 'vtysh -c "show ip bgp 198.51.100.0/28"'
x hq-edge 'vtysh -c "show ip ospf neighbor"'
x hq-edge 'ip route'
x hq-edge 'wg show | sed "s/^peer: .*/peer: (key trimmed)/"'
x hq-sw 'bridge vlan show'
x hq-edge 'nft list chain inet filter forward'
