#!/usr/bin/env python3
"""In-lab alert receiver. Alertmanager POSTs here; every alert is appended to /tmp/alerts.jsonl
and printed (docker logs). GET /alerts returns the log. Stands in for Discord/Slack/e-mail."""
import json, time
from http.server import BaseHTTPRequestHandler, HTTPServer

LOG = "/tmp/alerts.jsonl"


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or "{}")
        with open(LOG, "a") as f:
            for a in body.get("alerts", []):
                line = json.dumps({"ts": time.strftime("%H:%M:%S"), "status": a.get("status"),
                                   "alertname": a["labels"].get("alertname"), "node": a["labels"].get("node"),
                                   "summary": a.get("annotations", {}).get("summary")})
                f.write(line + "\n")
                print(line, flush=True)
        self.send_response(200)
        self.end_headers()

    def do_GET(self):
        try:
            data = open(LOG, "rb").read()
        except FileNotFoundError:
            data = b""
        self.send_response(200)
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
