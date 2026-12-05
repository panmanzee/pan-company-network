#!/usr/bin/env python3
"""Print the alerts Prometheus currently knows about (needs the lab: localhost:9090)."""
import json, urllib.request

alerts = json.load(urllib.request.urlopen("http://localhost:9090/api/v1/alerts"))["data"]["alerts"]
for a in alerts:
    print(f"  {a['labels']['alertname']:16} {a['state']:8} {a['annotations']['summary']}")
if not alerts:
    print("  (no alerts)")
