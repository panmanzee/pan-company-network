#!/usr/bin/env bash
# Idempotency proof (lab host, lab running): damage two devices on purpose, then run the playbook twice.
#   run 1 repairs the drift and must report changed>0 only on the broken devices
#   run 2 must report changed=0 everywhere
set -u
export DOCKER_CONFIG=${DOCKER_CONFIG:-/tmp/dcfg} ANSIBLE_NOCOLOR=1
x() { docker exec "clab-pco-$1" sh -c "$2"; }
echo '== drift: delete the whole firewall on hq-edge, remove VLAN 10 from a switch port on hq-sw'
x hq-edge 'nft delete table inet filter'
x hq-sw 'bridge vlan del dev eth5 vid 10'
echo '$ ansible-playbook -i ansible/inventory.yml ansible/site.yml   # run 1 (repairs the drift)'
ansible-playbook -i ansible/inventory.yml ansible/site.yml
echo; echo '$ ansible-playbook -i ansible/inventory.yml ansible/site.yml   # run 2 (nothing left to do)'
ansible-playbook -i ansible/inventory.yml ansible/site.yml
