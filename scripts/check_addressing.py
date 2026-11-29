"""Pure checks on data/addressing.yml: no overlaps, hosts inside their nets, VLANs inside site supernets."""
import ipaddress as ip, itertools, sys, yaml

def nets(d):
    out = {}
    for k, l in d["links"].items(): out[f"link:{k}"] = ip.ip_network(l["net"])
    out["internet"] = ip.ip_network(d["internet"]["net"])
    for k, v in d["public_blocks"].items(): out[f"public:{k}"] = ip.ip_network(v)
    for s, site in d["sites"].items():
        for vid, v in site["vlans"].items(): out[f"{s}:vlan{vid}"] = ip.ip_network(v["net"])
    return out

def problems(d):
    errs, n = [], nets(d)
    for (a, x), (b, y) in itertools.combinations(n.items(), 2):
        if x.overlaps(y): errs.append(f"overlap {a} {x} / {b} {y}")
    for k, l in d["links"].items():
        net = ip.ip_network(l["net"])
        for end in ("a", "b"):
            if ip.ip_address(l[end]["ip"]) not in net: errs.append(f"link {k} {end} ip outside {net}")
    if ip.ip_address(d["internet"]["server"]) not in ip.ip_network(d["internet"]["net"]): errs.append("internet server outside net")
    for s, site in d["sites"].items():
        sup = ip.ip_network(site["supernet"])
        for vid, v in site["vlans"].items():
            if not ip.ip_network(v["net"]).subnet_of(sup): errs.append(f"{s} vlan{vid} outside {sup}")
    return errs

if __name__ == "__main__":
    errs = problems(yaml.safe_load(open(sys.argv[1] if len(sys.argv) > 1 else "data/addressing.yml")))
    print("\n".join(errs) or "addressing OK"); sys.exit(1 if errs else 0)
