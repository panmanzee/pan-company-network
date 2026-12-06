#!/usr/bin/env bash
# promtool/amtool without installing them: check the Prometheus config + rules, run the alert unit tests, check the Alertmanager config
set -e
export DOCKER_CONFIG=${DOCKER_CONFIG:-/tmp/dcfg}; mkdir -p "$DOCKER_CONFIG"; [ -f "$DOCKER_CONFIG/config.json" ] || echo '{}' > "$DOCKER_CONFIG/config.json"
pt() { docker run --rm --entrypoint promtool -v "$PWD/monitoring:/m" -w /m prom/prometheus:v2.55.1 "$@"; }
pt check config prometheus.yml
pt check rules alerts.yml
pt test rules alerts.test.yml
docker run --rm --entrypoint amtool -v "$PWD/monitoring:/m" -w /m prom/alertmanager:v0.27.0 check-config alertmanager.yml
