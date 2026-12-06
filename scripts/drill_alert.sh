#!/usr/bin/env bash
# Alert drill (run on the lab host after ./scripts/lab.sh up): shut a BGP session on purpose,
# watch Prometheus fire BGPSessionDown, re-enable it, watch the alert clear.
set -u
x() { docker exec "clab-pco-$1" sh -c "$2"; }
alerts() { python3 scripts/alerts_now.py; }
# if the drill is interrupted, always re-enable the BGP session
trap 'x hq-edge "vtysh -c \"conf t\" -c \"router bgp 65010\" -c \"no neighbor 192.0.2.13 shutdown\"" >/dev/null 2>&1 || true' EXIT
echo "== 1. baseline: alerts before"; alerts
echo "== 2. shut the BGP session hq-edge -> isp-pe2 (backup, 192.0.2.13)"
x hq-edge "vtysh -c 'conf t' -c 'router bgp 65010' -c 'neighbor 192.0.2.13 shutdown'"
for i in 1 2 3 4 5 6; do sleep 5; echo "-- t=$((i*5))s"; alerts; done
echo "-- the metric behind it:"
curl -s -G localhost:9090/api/v1/query --data-urlencode 'query=lab_bgp_peer_up{node="hq-edge"}' | python3 -c '
import json, sys
for r in json.load(sys.stdin)["data"]["result"]: print("  ", r["metric"]["peer"], r["metric"]["description"], "=", r["value"][1])'
echo "== 3. enable the session again"
x hq-edge "vtysh -c 'conf t' -c 'router bgp 65010' -c 'no neighbor 192.0.2.13 shutdown'"
for i in 1 2 3 4; do sleep 5; echo "-- t=$((i*5))s"; alerts; done
echo "== 4. what Alertmanager delivered to the in-lab webhook receiver (docker logs clab-pco-alert-webhook)"
docker logs clab-pco-alert-webhook 2>&1 | tail -n 4 | tr -d "\r"
