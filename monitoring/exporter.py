#!/usr/bin/env python3
"""Tiny Prometheus exporter that runs inside every router container (port 9100).
Reads the real state: BGP/OSPF from FRR (vtysh json), links from `ip`, tunnel from `wg`."""
import json, os, re, subprocess, time
from http.server import BaseHTTPRequestHandler, HTTPServer


def run(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=5).stdout
    except Exception:
        return ""


def vty(cmd):
    try:
        return json.loads(run("vtysh", "-c", cmd + " json") or "{}")
    except ValueError:
        return {}


def metrics():
    out = []

    def add(name, value, **labels):
        lab = ",".join(f'{k}="{v}"' for k, v in labels.items())
        out.append(f"{name}{{{lab}}} {value}" if lab else f"{name} {value}")

    for peer, p in vty("show bgp ipv4 unicast summary").get("peers", {}).items():
        add("lab_bgp_peer_up", int(p.get("state") == "Established"),
            peer=peer, description=p.get("desc", ""), remote_as=p.get("remoteAs", ""))
        add("lab_bgp_prefixes_received", p.get("pfxRcd", 0), peer=peer)

    bfd = vty("show bfd peers")
    for p in bfd if isinstance(bfd, list) else []:
        add("lab_bfd_peer_up", int(p.get("status") == "up"), peer=p.get("peer", ""))

    nbrs = vty("show ip ospf neighbor").get("neighbors", {})
    add("lab_ospf_neighbors_full",
        sum(1 for n in nbrs.values() for x in n if str(x.get("nbrState", "")).startswith("Full")))

    try:
        links = json.loads(run("ip", "-j", "link", "show") or "[]")
    except ValueError:
        links = []
    for l in links:
        if re.match(r"(eth[1-9]|wg0)", l.get("ifname", "")):
            up = l.get("operstate") == "UP" or (l.get("operstate") == "UNKNOWN" and "LOWER_UP" in l.get("flags", []))
            add("lab_interface_up", int(up), interface=l["ifname"])

    for line in run("wg", "show", "wg0", "latest-handshakes").splitlines():
        key, ts = line.split()
        age = time.time() - int(ts) if int(ts) else 1e9
        add("lab_wireguard_handshake_age_seconds", round(age), interface="wg0", peer=key[:8])

    add("lab_exporter_scrape_timestamp_seconds", round(time.time()))
    return "\n".join(out) + "\n"


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = metrics().encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def mgmt_ip():
    """Listen only on the management address (eth0): the exporter must not answer on data-plane links."""
    try:
        for link in json.loads(run("ip", "-j", "-4", "addr", "show", "eth0") or "[]"):
            for a in link.get("addr_info", []):
                return a["local"]
    except ValueError:
        pass
    return "127.0.0.1"


if __name__ == "__main__":
    HTTPServer((os.environ.get("EXPORTER_BIND") or mgmt_ip(), 9100), Handler).serve_forever()
