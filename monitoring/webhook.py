#!/usr/bin/env python3
"""In-lab alert receiver. Alertmanager POSTs here; every alert is appended to /tmp/alerts.jsonl
and printed (docker logs). GET /alerts returns the log. Stands in for Discord/Slack/e-mail.
Listens on the management address (eth0) only; WEBHOOK_BIND overrides it."""
import json, os, subprocess, tempfile, time
from http.server import BaseHTTPRequestHandler, HTTPServer

LOG = os.path.join(tempfile.gettempdir(), "alerts.jsonl")


def mgmt_ip():
    """Same rule as monitoring/exporter.py: answer on the management address (eth0), not on data-plane links."""
    try:
        out = subprocess.run(("ip", "-j", "-4", "addr", "show", "eth0"), capture_output=True, text=True, timeout=5).stdout
        for link in json.loads(out or "[]"):
            for a in link.get("addr_info", []):
                return a["local"]
    except Exception:
        pass
    return "127.0.0.1"


def alert_lines(body):
    """One log line per alert in an Alertmanager payload; missing keys become null, malformed entries are skipped."""
    alerts = body.get("alerts", []) if isinstance(body, dict) else []
    for a in alerts if isinstance(alerts, list) else []:
        if not isinstance(a, dict):
            continue
        labels = a.get("labels") if isinstance(a.get("labels"), dict) else {}
        notes = a.get("annotations") if isinstance(a.get("annotations"), dict) else {}
        yield json.dumps({"ts": time.strftime("%H:%M:%S"), "status": a.get("status"),
                          "alertname": labels.get("alertname"), "node": labels.get("node"),
                          "summary": notes.get("summary")})


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, data=b""):
        self.send_response(code)
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or "{}")
        except (ValueError, UnicodeDecodeError):
            return self.reply(400, b"invalid JSON\n")
        try:
            lines = list(alert_lines(body))
            with open(LOG, "a") as f:
                for line in lines:
                    f.write(line + "\n")
                    print(line, flush=True)
        except Exception as e:                      # never let one bad request kill the handler
            print("webhook error:", e, flush=True)
            return self.reply(500, b"error\n")
        self.reply(200)

    def do_GET(self):
        try:
            data = open(LOG, "rb").read()
        except FileNotFoundError:
            data = b""
        self.reply(200, data)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    HTTPServer((os.environ.get("WEBHOOK_BIND") or mgmt_ip(), 8080), Handler).serve_forever()
