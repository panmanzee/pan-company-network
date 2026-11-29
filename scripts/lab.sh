#!/usr/bin/env bash
# Run ON the PC (WSL) from the repo root: ./scripts/lab.sh up|down|build
set -euo pipefail
export DOCKER_CONFIG=${DOCKER_CONFIG:-/tmp/dcfg}; mkdir -p "$DOCKER_CONFIG"; [ -f "$DOCKER_CONFIG/config.json" ] || echo '{}' > "$DOCKER_CONFIG/config.json"
case "${1:-}" in
  build) docker build -t pan-frr:10.7.1 images/frr ;;
  up)    containerlab deploy -t lab/company.clab.yml --reconfigure ;;
  down)  containerlab destroy -t lab/company.clab.yml --cleanup ;;
  *) echo "usage: $0 build|up|down"; exit 2 ;;
esac
