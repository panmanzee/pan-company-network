#!/usr/bin/env bash
# Snapshot of the monitoring stack (lab host, lab running): exporter, targets, Alertmanager, Grafana.
x() { docker exec "clab-pco-$1" sh -c "$2"; }
echo "== exporter output on hq-edge (listens on the mgmt address only)"
MG=$(x hq-edge "ip -4 -o addr show eth0" | awk '{print $4}' | cut -d/ -f1)
x hq-edge "wget -qO- http://$MG:9100/metrics"
echo; echo "== same exporter on the data-plane address of isp-pe1 (must fail)"
x hq-edge "wget -qO- -T 3 http://192.0.2.1:9100/metrics" 2>&1 || echo "no answer: exporter is not on 192.0.2.1"
echo; echo "== Prometheus targets"
curl -s localhost:9090/api/v1/targets | python3 -c '
import json, sys
for t in json.load(sys.stdin)["data"]["activeTargets"]: print("  ", t["labels"]["node"], t["scrapeUrl"], t["health"])'
echo; echo "== Prometheus -> Alertmanager"
curl -s localhost:9090/api/v1/alertmanagers
echo; echo "== Alertmanager status"
curl -s localhost:9093/api/v2/status | python3 -c 'import json,sys; print("  cluster:", json.load(sys.stdin)["cluster"]["status"])'
echo; echo "== Grafana provisioned dashboard (GET /api/search)"
curl -s localhost:3000/api/search?query=Company
echo; echo "== Grafana datasource health"
GRAFANA_ADMIN_PASSWORD=${GRAFANA_ADMIN_PASSWORD:-$(cat lab/secrets/grafana-admin-password)}
curl -s -u "admin:$GRAFANA_ADMIN_PASSWORD" localhost:3000/api/datasources/uid/prom/health
echo
