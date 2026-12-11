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


def test_grafana_password_comes_from_the_environment_with_no_default():
    """No password literal and no default in the topology: scripts/lab.sh generates one when the variable is unset."""
    pw = nodes["grafana"]["env"]["GF_SECURITY_ADMIN_PASSWORD"]
    assert pw == "${GRAFANA_ADMIN_PASSWORD}"
    assert all(p.startswith("127.0.0.1:") for p in nodes["grafana"]["ports"])
    assert "GRAFANA_ADMIN_PASSWORD" in (ROOT / "scripts/lab.sh").read_text()
    text = (ROOT / "lab/company.clab.yml").read_text()
    literals = re.findall(r"(?i)\w*(?:password|passwd|secret|token)\w*\"?\s*[:=]\s*\"?([^\s\",]+)", text)
    assert literals == ["${GRAFANA_ADMIN_PASSWORD}"], literals


def test_every_image_is_pinned_by_digest():
    for name, n in nodes.items():
        if not n["image"].startswith("pan-frr:"):          # pan-frr is built locally from the pinned Dockerfile
            assert re.search(r"@sha256:[0-9a-f]{64}$", n["image"]), f"{name}: {n['image']}"
    assert re.search(r"^FROM \S+@sha256:[0-9a-f]{64}$", (ROOT / "images/frr/Dockerfile").read_text(), re.M)
    for img in re.findall(r"(?:prom/\S+)", (ROOT / "scripts/promtool.sh").read_text()):
        assert "@sha256:" in img, img


def test_apk_packages_are_pinned():
    dockerfile = (ROOT / "images/frr/Dockerfile").read_text()
    pkgs = re.search(r"apk add --no-cache (.+?)\n(?!\s)", dockerfile.replace("\\\n", " "), re.S).group(1).split()
    assert pkgs and all(re.fullmatch(r"[a-z0-9-]+=\S+", p) for p in pkgs), pkgs


def test_exporter_and_webhook_do_not_bind_all_interfaces():
    for f in ("exporter.py", "webhook.py"):
        assert "0.0.0.0" not in (ROOT / "monitoring" / f).read_text()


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


def test_wan_icmp_is_rate_limited_and_mgmt_vlan_is_scoped():
    for node in ("hq-edge", "br-edge"):
        rules = (ROOT / f"configs/{node}/nftables.nft").read_text()
        assert re.search(r"iifname \$WAN icmp type echo-request limit rate \d+/second burst \d+ packets accept", rules)
        assert not re.search(r"^\s*ip protocol icmp accept", rules, re.M)
        assert rules.index("echo-request limit rate") < rules.index("ct state established,related accept")   # limit must come first
        assert not re.search(r'^\s*iifname "eth2\.99" accept', rules, re.M), "mgmt VLAN must not be accepted unconditionally"
        assert 'iifname "eth2.99" oifname $WAN accept' in rules
        assert re.search(r'iifname "eth2\.99" counter drop comment "mgmt: everything else"', rules)
    assert 'iifname "eth2.99" oifname "eth2.20" tcp dport { 22, 53, 80, 443 } accept' in (ROOT / "configs/hq-edge/nftables.nft").read_text()


def test_guest_dns_has_no_internal_records_and_the_main_instance_skips_the_guest_vlan():
    for node in ("hq-edge", "br-edge"):
        guest = (ROOT / f"configs/{node}/dnsmasq-guest.conf").read_text()
        main = (ROOT / f"configs/{node}/dnsmasq.conf").read_text()
        assert "no-hosts" in guest and "no-resolv" in guest
        assert not re.search(r"^(host-record|server|local|expand-hosts|domain)=?", guest, re.M)
        assert "address=/hq.lab/" in guest and "address=/branch.lab/" in guest
        assert "eth2.30" in guest and "eth2.30" not in main


def test_no_private_keys_or_personal_paths_committed():
    """Tracked text files (docs, evidence, scripts, configs, tests, workflows) carry no secrets, host names or local paths.
    The host name and checkout path are read at run time, so nothing personal has to be written into this file."""
    import socket
    host = socket.gethostname()
    personal = [re.escape(str(ROOT)), "/root/", "/home/[a-z][a-z0-9_-]*/", "[A-Za-z]:\\\\Users\\\\", "DESKTOP-[A-Z0-9]{7}"] + ([re.escape(host)] if len(host) >= 8 else [])
    bad = re.compile(r"PRIVATE KEY|ghp_[A-Za-z0-9]{20}|AKIA[0-9A-Z]{16}|" + "|".join(personal))
    skip_dirs = {".git", "__pycache__", ".pytest_cache", ".ansible", ".venv", "keys", "secrets"}
    binary = {".png", ".gif", ".mp4", ".jpg", ".key", ".pub"}
    import subprocess
    tracked = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True).stdout.split("\0")
    for p in sorted(ROOT / f for f in tracked if f):   # tracked files only: CI downloads tool binaries into the checkout
        rel = p.relative_to(ROOT).parts
        if (p.name == "test_hygiene.py" or not p.is_file() or p.suffix in binary
                or skip_dirs & set(rel) or rel[0].startswith("clab-")):
            continue
        if os.environ.get("LAB_REQUIRED") == "1" and p.name == "lab-validation.txt":
            continue   # being written by the run that executes this test; scrubbed at the end (collect_evidence.sh)
        text = p.read_text(errors="ignore")
        assert not bad.search(text), f"{p}: {bad.search(text).group(0)}"
