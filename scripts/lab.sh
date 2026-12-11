#!/usr/bin/env bash
# Run on the lab host from the repo root: ./scripts/lab.sh build|render|up|down|rekey
set -euo pipefail
export DOCKER_CONFIG=${DOCKER_CONFIG:-/tmp/dcfg}; mkdir -p "$DOCKER_CONFIG"; [ -f "$DOCKER_CONFIG/config.json" ] || echo '{}' > "$DOCKER_CONFIG/config.json"
keys() {  # WireGuard keys: created once (mode 600), reused by later runs, never committed (lab/keys is git-ignored)
  umask 077
  mkdir -p lab/keys
  for n in hq-edge br-edge; do
    [ -s lab/keys/$n.key ] || docker run --rm --entrypoint wg pan-frr:10.7.1 genkey > lab/keys/$n.key
    docker run --rm -i --entrypoint wg pan-frr:10.7.1 pubkey < lab/keys/$n.key > lab/keys/$n.pub
  done
  chmod 600 lab/keys/*
}
grafana_password() {  # GRAFANA_ADMIN_PASSWORD wins; otherwise a random one is created once (mode 600, git-ignored lab/secrets)
  if [ -z "${GRAFANA_ADMIN_PASSWORD:-}" ]; then
    (umask 077; mkdir -p lab/secrets)
    [ -s lab/secrets/grafana-admin-password ] || (umask 077; head -c 18 /dev/urandom | base64 | tr -d '/+=' > lab/secrets/grafana-admin-password)
    GRAFANA_ADMIN_PASSWORD=$(cat lab/secrets/grafana-admin-password)
    echo "Grafana admin password: stored in lab/secrets/grafana-admin-password (user: admin)"
  fi
  export GRAFANA_ADMIN_PASSWORD
}
case "${1:-}" in
  build)  docker build -t pan-frr:10.7.1 images/frr ;;
  render) python3 scripts/render.py ;;
  rekey)  rm -f lab/keys/*.key lab/keys/*.pub; keys; echo "new WireGuard keys written; redeploy with: $0 up" ;;
  up)     python3 scripts/render.py --check; sudo modprobe wireguard; keys; grafana_password
          containerlab deploy -t lab/company.clab.yml --reconfigure
          # hosts can boot before their edge's dnsmasq is up: retry DHCP where no lease was taken
          for h in hq-pc1 hq-pc2 hq-guest1 br-pc1 br-guest1; do
            docker exec clab-pco-$h sh -c 'ip -4 addr show eth1 | grep -q inet || sh /dhcp.sh'
          done ;;
  down)   containerlab destroy -t lab/company.clab.yml --cleanup ;;
  *) echo "usage: $0 build|render|up|down|rekey"; exit 2 ;;
esac
