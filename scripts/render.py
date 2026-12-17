#!/usr/bin/env python3
"""Render every company-side node config from data/addressing.yml + templates/.
Output goes to configs/<node>/ and is committed, so CI can fail if a template or the
addressing data changed without re-rendering (git diff --exit-code)."""
import ipaddress, pathlib, sys
import yaml, jinja2

ROOT = pathlib.Path(__file__).resolve().parent.parent
data = yaml.safe_load((ROOT / "data/addressing.yml").read_text())
env = jinja2.Environment(loader=jinja2.FileSystemLoader(ROOT / "templates"),  # nosec B701 - renders router/firewall text configs, not HTML
                         keep_trailing_newline=True, trim_blocks=True, lstrip_blocks=True,
                         undefined=jinja2.StrictUndefined)

def gw(net):      # first usable host = router
    return str(next(ipaddress.ip_network(net).hosts()))
def plen(net):
    return ipaddress.ip_network(net).prefixlen
def host(net, n):
    return str(ipaddress.ip_network(net).network_address + n)
env.filters.update(gw=gw, plen=plen, host=host)

def site_ctx(site):
    s = data["sites"][site]
    other = "branch" if site == "hq" else "hq"
    pub = data["public_blocks"][site]
    ups = []
    for i, u in enumerate(data["uplinks"][site]):
        l = data["links"][u["link"]]
        ups.append(dict(iface=u["iface"], isp=l["a"], me=l["b"], net=l["net"], role="primary" if i == 0 else "backup"))
    srv = lambda st: [i for i, v in data["sites"][st]["vlans"].items() if v["name"] == "servers"]
    other_site = other
    users = lambda st: [v["net"] for v in data["sites"][st]["vlans"].values() if v["name"] == "users"][0]
    return dict(d=data, site=site, other_site=other_site, other_users=users(other),
                isp_ips=[u["isp"]["ip"] for u in ups], s=s, vlans=s["vlans"], other=data["sites"][other],
                ups=ups, isp=ups[0]["isp"], me=ups[0]["me"], policy=data["policy"],
                srv_id=(srv(site) or [None])[0],
                srv_remote=(data["sites"][other]["vlans"][srv(other)[0]]["net"] if srv(other) else None),
                pub=pub, pub_ip=host(pub, 1), other_pub=data["public_blocks"][other],
                other_pub_ip=host(data["public_blocks"][other], 1),
                tun=data["links"]["site_tunnel"], tun_me=data["links"]["site_tunnel"]["a" if site == "hq" else "b"],
                tun_peer=data["links"]["site_tunnel"]["b" if site == "hq" else "a"],
                mgmt_id=[i for i, v in s["vlans"].items() if v["name"] == "mgmt"][0],
                name="hq-edge" if site == "hq" else "br-edge", peer_name="br-edge" if site == "hq" else "hq-edge")

jobs = []
for site in ("hq", "branch"):
    c = site_ctx(site)
    n = c["name"]
    jobs += [(f"{n}/frr.conf", "edge-frr.conf.j2", c), (f"{n}/setup.sh", "edge-setup.sh.j2", c),
             (f"{n}/nftables.nft", "edge-nftables.nft.j2", c), (f"{n}/dnsmasq.conf", "dnsmasq.conf.j2", c),
             (f"{n}/dnsmasq-guest.conf", "dnsmasq-guest.conf.j2", c)]
    sw = "hq-sw" if site == "hq" else "br-sw"
    jobs.append((f"{sw}/setup.sh", "switch-setup.sh.j2", dict(c, ports=data["access_ports"][site])))

check = "--check" in sys.argv
bad = 0
for out, tpl, ctx in jobs:
    text = env.get_template(tpl).render(**ctx)
    p = ROOT / "configs" / out
    if check:
        if not p.exists() or p.read_text() != text:
            print(f"STALE {out}"); bad += 1
    else:
        p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text); print(f"wrote configs/{out}")
sys.exit(1 if bad else 0)
