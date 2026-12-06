#!/usr/bin/env bash
# Break-fix drill (lab host, lab running): wipe the HQ firewall by hand, watch tests fail, repair with Ansible.
set -u
export DOCKER_CONFIG=${DOCKER_CONFIG:-/tmp/dcfg} ANSIBLE_NOCOLOR=1 LAB_REQUIRED=1
SEL='test_internet_reachable or test_nat_source or test_firewall_blocks or test_blocked_port or test_firewall_counters'
echo "## 1. Break: someone wipes the HQ edge ruleset by hand"
echo '$ docker exec clab-pco-hq-edge nft flush ruleset'; docker exec clab-pco-hq-edge nft flush ruleset
echo "## 2. Detect: lab tests"
echo "\$ python3 -m pytest -q --tb=no -k '...' tests/test_lab.py"; python3 -m pytest -q --tb=no -k "$SEL" tests/test_lab.py 2>&1 | sed 's/ in [0-9.]*s.*//' | tail -n 22
echo "## 3. Fix: re-apply the source of truth with Ansible"
echo '$ ansible-playbook -i ansible/inventory.yml ansible/site.yml'; ansible-playbook -i ansible/inventory.yml ansible/site.yml
echo "## 4. Verify: same tests again"
python3 -m pytest -q --tb=no -k "$SEL" tests/test_lab.py 2>&1 | sed 's/ in [0-9.]*s.*//' | tail -n 5
