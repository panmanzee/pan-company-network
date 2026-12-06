#!/usr/bin/env bash
# promtool/amtool without installing them: check the Prometheus config + rules, run the alert unit tests, check the Alertmanager config
set -e
export DOCKER_CONFIG=${DOCKER_CONFIG:-/tmp/dcfg}; mkdir -p "$DOCKER_CONFIG"; [ -f "$DOCKER_CONFIG/config.json" ] || echo '{}' > "$DOCKER_CONFIG/config.json"
pt() { docker run --rm --entrypoint promtool -v "$PWD/monitoring:/m" -w /m prom/prometheus:v2.55.1@sha256:2659f4c2ebb718e7695cb9b25ffa7d6be64db013daba13e05c875451cf51b0d3 "$@"; }
pt check config prometheus.yml
pt check rules alerts.yml
pt test rules alerts.test.yml
docker run --rm --entrypoint amtool -v "$PWD/monitoring:/m" -w /m prom/alertmanager:v0.27.0@sha256:e13b6ed5cb929eeaee733479dce55e10eb3bc2e9c4586c705a4e8da41e5eacf5 check-config alertmanager.yml
