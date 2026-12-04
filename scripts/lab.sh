#!/usr/bin/env bash
# Run ON the PC (WSL) from the repo root: ./scripts/lab.sh build|render|up|down
set -euo pipefail
export DOCKER_CONFIG=${DOCKER_CONFIG:-/tmp/dcfg}; mkdir -p "$DOCKER_CONFIG"; [ -f "$DOCKER_CONFIG/config.json" ] || echo '{}' > "$DOCKER_CONFIG/config.json"
keys() {  # fresh WireGuard keys per lab, never committed (lab/keys is git-ignored)
  mkdir -p lab/keys
  for n in hq-edge br-edge; do
    [ -s lab/keys/$n.key ] || docker run --rm --entrypoint wg pan-frr:10.7.1 genkey > lab/keys/$n.key
    docker run --rm -i --entrypoint wg pan-frr:10.7.1 pubkey < lab/keys/$n.key > lab/keys/$n.pub
  done
}
case "${1:-}" in
  build)  docker build -t pan-frr:10.7.1 images/frr ;;
  render) python3 scripts/render.py ;;
  up)     python3 scripts/render.py --check; sudo modprobe wireguard; keys
          containerlab deploy -t lab/company.clab.yml --reconfigure
          # hosts can boot before their edge's dnsmasq is up: retry DHCP where no lease was taken
          for h in hq-pc1 hq-pc2 hq-guest1 br-pc1 br-guest1; do
            docker exec clab-pco-$h sh -c 'ip -4 addr show eth1 | grep -q inet || sh /dhcp.sh'
          done ;;
  down)   containerlab destroy -t lab/company.clab.yml --cleanup ;;
  *) echo "usage: $0 build|render|up|down"; exit 2 ;;
esac
