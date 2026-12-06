"""Offline checks (run in CI) for the security and supply-chain rules of this repo."""
import os, pathlib, re
import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
clab = yaml.safe_load((ROOT / "lab/company.clab.yml").read_text())
nodes = clab["topology"]["nodes"]


def test_published_ports_bind_to_localhost_only():
    for name, n in nodes.items():
        for p in n.get("ports", []):
            assert p.startswith("127.0.0.1:"), f"{name} publishes {p} on all host interfaces"


def test_edges_mount_only_their_own_wireguard_files():
    for edge, peer in (("hq-edge", "br-edge"), ("br-edge", "hq-edge")):
        keys = [b for b in nodes[edge]["binds"] if b.split(":")[0].startswith("keys")]
        assert sorted(k.split(":")[0] for k in keys) == sorted([f"keys/{edge}.key", f"keys/{peer}.pub"])
        assert all(k.endswith(":ro") for k in keys)


def test_no_hardcoded_grafana_password():
    pw = nodes["grafana"]["env"]["GF_SECURITY_ADMIN_PASSWORD"]
    assert pw.startswith("${GRAFANA_ADMIN_PASSWORD")


def test_exporter_does_not_bind_all_interfaces():
    assert "0.0.0.0" not in (ROOT / "monitoring/exporter.py").read_text()


def test_workflow_is_least_privilege_and_pinned():
    wf = (ROOT / ".github/workflows/ci.yml").read_text()
    assert yaml.safe_load(wf)["permissions"] == {"contents": "read"}
    for use in re.findall(r"uses:\s*(\S+)", wf):
        assert re.fullmatch(r".+@[0-9a-f]{40}", use), f"action not pinned to a commit SHA: {use}"


def test_python_requirements_are_pinned():
    for line in (ROOT / "requirements.txt").read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            assert "==" in line, line


def test_edge_firewall_restricts_bgp_and_wireguard_sources():
    for node in ("hq-edge", "br-edge"):
        rules = (ROOT / f"configs/{node}/nftables.nft").read_text()
        assert re.search(r"saddr \$ISP_PEERS tcp dport 179 accept", rules)
        assert re.search(r"saddr 198\.51\.100\.\d+ udp dport 51820 accept", rules)
        assert not re.search(r'^\s*iifname \$WAN (tcp|udp) dport', rules, re.M)
    assert 'iifname $VPN ip saddr 10.20.10.0/24 oifname "eth2.20"' in (ROOT / "configs/hq-edge/nftables.nft").read_text()


def test_branch_dns_forwards_hq_domain_and_no_unreachable_upstream():
    conf = (ROOT / "configs/br-edge/dnsmasq.conf").read_text()
    assert "server=/hq.lab/10.255.0.1" in conf
    assert not re.search(r"^server=[0-9.]+$", conf, re.M)


def test_no_private_keys_or_personal_paths_committed():
    bad = re.compile(r"PRIVATE KEY|ghp_[A-Za-z0-9]{20}|AKIA[0-9A-Z]{16}|DESKTOP-[A-Z0-9]{7}")
    for p in list((ROOT / "docs").rglob("*.md")) + list((ROOT / "docs/evidence").glob("*.txt")) + [ROOT / "README.md"]:
        assert not bad.search(p.read_text()), p
    for p in (ROOT / "docs/evidence").glob("*.txt"):
        if os.environ.get("LAB_REQUIRED") == "1" and p.name == "lab-validation.txt":
            continue   # being written by the run that executes this test; scrubbed at the end (collect_evidence.sh)
        assert "/root/net/" not in p.read_text(), p
