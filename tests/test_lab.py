"""Live lab validation. Runs on the lab host (PC WSL) against containerlab "pco":
    pytest -v tests/test_lab.py      (skipped automatically when the lab is not running)
Each test asks the network a question through `docker exec` and checks the answer."""
import json, os, re, shutil, subprocess, time
import pytest

def _running():
    if not shutil.which("docker"):
        return False
    r = subprocess.run(["docker", "ps", "-q", "-f", "name=clab-pco-hq-edge"], capture_output=True, text=True)
    return bool(r.stdout.strip())

# LAB_REQUIRED=1 (set by scripts/validate.sh): a missing lab is a failure, never a silent skip.
REQUIRED = os.environ.get("LAB_REQUIRED") == "1"
pytestmark = pytest.mark.skipif(not REQUIRED and not _running(), reason="lab pco not running (set LAB_REQUIRED=1 to fail instead)")

@pytest.fixture(autouse=True)
def lab_must_be_up():
    if REQUIRED:
        assert _running(), "LAB_REQUIRED=1 but containerlab pco is not running"

def sh(node, cmd, timeout=30):
    if REQUIRED and not shutil.which("docker"):
        pytest.fail("docker not found")
    r = subprocess.run(["docker", "exec", f"clab-pco-{node}", "sh", "-c", cmd],
                       capture_output=True, text=True, timeout=timeout)
    return r.returncode, r.stdout + r.stderr

def vtysh_json(node, cmd):
    return json.loads(sh(node, f"vtysh -c '{cmd} json'")[1])

def ping(node, dst, count=2):
    return sh(node, f"ping -c {count} -W 2 {dst}")[0] == 0

def wait(fn, tries=20, delay=2):
    for _ in range(tries):
        if fn():
            return True
        time.sleep(delay)
    return False

@pytest.mark.parametrize("node,peer", [("hq-edge", "192.0.2.1"), ("br-edge", "192.0.2.5"),
                                       ("isp-pe1", "192.0.2.10")])
def test_bgp_established(node, peer):
    assert wait(lambda: vtysh_json(node, "show bgp ipv4 unicast summary")["peers"][peer]["state"] == "Established")

def test_hq_edge_gets_only_default_from_isp():
    rib = vtysh_json("hq-edge", f"show bgp ipv4 unicast neighbors 192.0.2.1 routes")
    assert list(rib["routes"]) == ["0.0.0.0/0"]

@pytest.mark.parametrize("node,peer", [("hq-edge", "192.0.2.1"), ("hq-edge", "192.0.2.13"), ("br-edge", "192.0.2.5")])
def test_bfd_session_up(node, peer):
    def up():
        peers = vtysh_json(node, "show bfd peers")
        return any(p["peer"] == peer and p["status"] == "up" for p in peers)
    assert wait(up)

def test_ospf_over_tunnel_full():
    assert wait(lambda: any(n[0]["nbrState"].startswith("Full") for n in
                            vtysh_json("hq-edge", "show ip ospf neighbor")["neighbors"].values()))

def test_branch_lan_learned_by_ospf():
    assert wait(lambda: "10.20.10.0/24" in vtysh_json("hq-edge", "show ip route ospf"))

@pytest.mark.parametrize("host,net", [("hq-pc1", "10.10.10."), ("hq-pc2", "10.10.10."),
                                      ("hq-guest1", "10.10.30."), ("br-pc1", "10.20.10."),
                                      ("br-guest1", "10.20.30.")])
def test_dhcp_lease(host, net):
    assert net in sh(host, "ip -4 addr show eth1")[1]

def test_dns_internal_name():
    assert "10.10.20.10" in sh("hq-pc1", "nslookup srv.hq.lab 10.10.10.1")[1]

def test_branch_resolves_hq_name_over_tunnel():
    """br-edge forwards hq.lab to hq-edge through the WireGuard tunnel."""
    assert "10.10.20.10" in sh("br-pc1", "nslookup srv.hq.lab 10.20.10.1")[1]

def test_hq_resolves_branch_name_over_tunnel():
    assert "10.20.10.1" in sh("hq-pc1", "nslookup br-edge.branch.lab 10.10.10.1")[1]

@pytest.mark.parametrize("host", ["hq-pc1", "hq-guest1", "br-pc1", "br-guest1", "hq-srv"])
def test_internet_reachable(host):
    assert wait(lambda: ping(host, "203.0.113.10"), tries=5)

def test_nat_source_is_public():
    """isp-pe1 must only ever see the HQ public address, never 10.x."""
    sh("isp-pe1", "timeout 6 tcpdump -lni eth3 -c 2 icmp > /tmp/cap.txt 2>/dev/null &")
    time.sleep(1)
    ping("hq-pc1", "203.0.113.10")
    time.sleep(2)
    cap = sh("isp-pe1", "cat /tmp/cap.txt")[1]
    assert "198.51.100.1 > 203.0.113.10" in cap and "10.10." not in cap

def test_users_reach_server_vlan():
    assert "hq-srv-ok" in sh("hq-pc1", "wget -qO- -T 3 http://10.10.20.10")[1]

def test_branch_reaches_hq_server_over_tunnel():
    assert "hq-srv-ok" in sh("br-pc1", "wget -qO- -T 3 http://10.10.20.10")[1]

def test_tunnel_traffic_is_encrypted_on_isp():
    """Branch->HQ traffic must cross the ISP as WireGuard UDP/51820 between the public addresses."""
    sh("isp-pe2", "timeout 6 tcpdump -lni eth1 -c 3 udp port 51820 > /tmp/wg.txt 2>/dev/null &")
    time.sleep(1)
    ping("br-pc1", "10.10.20.10")
    time.sleep(2)
    cap = sh("isp-pe2", "cat /tmp/wg.txt")[1]
    assert "198.51.100.17.51820 > 198.51.100.1.51820" in cap

@pytest.mark.parametrize("src,dst", [("hq-guest1", "10.10.20.10"), ("br-guest1", "10.10.20.10"),
                                     ("hq-guest1", "hq-pc1"), ("br-pc1", "hq-guest1")])
def test_firewall_blocks(src, dst):
    if not dst[0].isdigit():   # a DHCP host: look up its current address
        dst = sh(dst, "ip -4 -o addr show eth1")[1].split()[3].split("/")[0]
    assert not ping(src, dst, count=1)


def lease(host):
    return sh(host, "ip -4 -o addr show eth1")[1].split()[3].split("/")[0]

# ---- firewall: users -> servers only DNS/HTTP(S) + ping ----
@pytest.mark.parametrize("port", [80, 443])
def test_users_allowed_ports_to_servers(port):
    assert "hq-srv-ok" in sh("hq-pc1", f"wget -qO- -T 3 http://10.10.20.10:{port}")[1]

def fetch(host, url, timeout=3):
    """(rc, seconds, output). A DROP shows up as a full timeout; a REJECT/closed port fails at once."""
    t0 = time.time()
    rc, out = sh(host, f"wget -qO- -T {timeout} {url}")
    return rc, time.time() - t0, out

def test_port_8080_is_open_on_the_server_itself():
    """Control: the server answers on 8080 from the edge router (no firewall in between), so a failure from a user is the firewall."""
    assert "hq-srv-ok" in sh("hq-edge", "wget -qO- -T 3 http://10.10.20.10:8080")[1]

@pytest.mark.parametrize("host", ["hq-pc1", "br-pc1"])
def test_blocked_port_is_dropped_not_refused(host):
    rc, secs, out = fetch(host, "http://10.10.20.10:8080")
    assert rc != 0 and "hq-srv-ok" not in out
    assert secs >= 2.5, f"failed after {secs:.1f}s: that is a refusal (RST/ICMP), the firewall must silently drop"

def test_servers_cannot_start_connections_to_users():
    assert not ping("hq-srv", lease("hq-pc1"), count=1)

def drop_counter():
    out = sh("hq-edge", "nft list chain inet filter forward")[1]
    m = re.search(r'counter packets (\d+) bytes \d+ drop comment "users: everything else"', out)
    assert m, out
    return int(m.group(1))

def test_firewall_counters_show_drops():
    before = drop_counter()
    fetch("hq-pc1", "http://10.10.20.10:8080")          # generates dropped packets (TCP SYN retries)
    assert drop_counter() > before

# ---- monitoring ----
def prom(query):
    import urllib.parse, urllib.request
    url = "http://localhost:9090/api/v1/query?" + urllib.parse.urlencode({"query": query})
    return json.load(urllib.request.urlopen(url, timeout=5))["data"]["result"]

def test_prometheus_scrapes_all_four_routers():
    assert wait(lambda: len(prom("up == 1")) == 4)

def test_prometheus_sees_both_hq_uplinks_established():
    assert wait(lambda: sorted(r["metric"]["peer"] for r in prom('lab_bgp_peer_up{node="hq-edge"} == 1')) == ["192.0.2.1", "192.0.2.13"])

def test_grafana_dashboard_provisioned():
    import urllib.request
    def found():
        try:   # Grafana resets connections for a while after start
            return "Company network" in urllib.request.urlopen("http://localhost:3000/api/search?query=Company", timeout=5).read().decode()
        except OSError:
            return False
    assert wait(found, tries=30, delay=2)

def webhook_log():
    return sh("alert-webhook", "cat /tmp/alerts.jsonl 2>/dev/null; true")[1]

def test_alertmanager_delivers_alert_to_webhook():
    """Shut the backup BGP session: Prometheus fires BGPSessionDown, Alertmanager POSTs it to the webhook receiver.
    The log is append-only, so only text written after this test started counts (a rerun must not pass on old lines)."""
    neigh = "vtysh -c 'conf t' -c 'router bgp 65010' -c '{}neighbor 192.0.2.13 shutdown'"
    start = len(webhook_log())
    new_log = lambda: webhook_log()[start:]
    try:
        sh("hq-edge", neigh.format(""))
        assert wait(lambda: '"status": "firing", "alertname": "BGPSessionDown", "node": "hq-edge"' in new_log(), tries=30, delay=2)
    finally:
        sh("hq-edge", neigh.format("no "))
    assert wait(lambda: '"status": "resolved", "alertname": "BGPSessionDown", "node": "hq-edge"' in new_log(), tries=40, delay=2)

def test_exporter_listens_on_mgmt_address_only():
    """The ISP exporter must not answer on its data-plane address (192.0.2.1) - only on the mgmt network."""
    assert sh("hq-edge", "wget -qO- -T 3 http://192.0.2.1:9100/metrics")[0] != 0
    assert sh("prometheus", "wget -qO- -T 3 http://clab-pco-isp-pe1:9100/metrics")[0] == 0

# ---- guest isolation, WAN ICMP limit, management VLAN scope ----
@pytest.mark.parametrize("host,dns,name", [("hq-guest1", "10.10.30.1", "srv.hq.lab"), ("hq-guest1", "10.10.30.1", "hq-edge.hq.lab"),
                                           ("br-guest1", "10.20.30.1", "br-edge.branch.lab"), ("br-guest1", "10.20.30.1", "srv.hq.lab")])
def test_guest_cannot_resolve_internal_names(host, dns, name):
    """Guests get a DNS service of their own (second dnsmasq) that has no records for the internal domains."""
    rc, out = sh(host, f"nslookup {name} {dns}")
    answer = out.split("Name:")[-1] if "Name:" in out else ""
    assert not re.search(r"Address:\s+10\.", answer), out
    assert "NXDOMAIN" in out or "can't find" in out, out

def test_guest_dns_instance_is_separate_from_the_internal_one():
    assert sh("hq-edge", "kill -0 $(cat /run/dnsmasq.pid) && kill -0 $(cat /run/dnsmasq-guest.pid)")[0] == 0
    assert "10.10.20.10" in sh("hq-pc1", "nslookup srv.hq.lab 10.10.10.1")[1]       # control: users still resolve

def test_wan_icmp_is_rate_limited_but_works():
    assert ping("isp-pe1", "192.0.2.2", count=2)                                     # ordinary ping from the ISP is accepted
    out = sh("isp-pe1", "ping -q -c 200 -i 0.005 -W 1 192.0.2.2; true", timeout=60)[1]
    m = re.search(r"(\d+) received", out)
    assert m, out
    assert 0 < int(m.group(1)) < 150, f"a 200-packet burst must be partly dropped by the limit: {out}"

def mgmt_ping(dst):
    return ping("hq-mgmt1", dst, count=1)

def test_mgmt_vlan_reaches_servers_and_internet():
    assert mgmt_ping("10.10.20.10")
    assert "hq-srv-ok" in sh("hq-mgmt1", "wget -qO- -T 3 http://10.10.20.10:80")[1]
    assert mgmt_ping("203.0.113.10")

def test_mgmt_vlan_is_not_allowed_everywhere():
    prom_ip = sh("prometheus", "hostname -i")[1].split()[0]
    assert ping("hq-edge", prom_ip, count=1)                                         # control: the address answers from the edge
    assert not mgmt_ping(prom_ip), "mgmt VLAN must not be forwarded into the containerlab management network"
    rc, secs, out = fetch("hq-mgmt1", "http://10.10.20.10:8080")                     # a port that is not in mgmt_to_servers
    assert rc != 0 and "hq-srv-ok" not in out and secs >= 2.5
    assert not mgmt_ping(lease("hq-pc1"))                                            # other VLANs are not reachable either

# ---- dual ISP failover (keep last: it takes the primary link down and puts it back) ----
def default_via(node="hq-edge"):
    return sh(node, "ip route show default")[1]

def test_failover_to_backup_isp_and_back():
    assert "via 192.0.2.1 " in default_via()                 # primary in use
    try:
        sh("isp-pe1", "ip link set eth1 down")
        assert wait(lambda: "via 192.0.2.13 " in default_via(), tries=10, delay=1)
        assert wait(lambda: ping("hq-pc1", "203.0.113.10", count=2), tries=5, delay=1)
        assert wait(lambda: ping("br-pc1", "10.10.20.10", count=2), tries=5, delay=1)   # tunnel survives
    finally:
        sh("isp-pe1", "ip link set eth1 up")
    assert wait(lambda: "via 192.0.2.1 " in default_via(), tries=20, delay=1)
    assert wait(lambda: ping("hq-pc1", "203.0.113.10", count=2), tries=5, delay=1)

def test_bfd_failover_when_link_stays_up():
    """Gray failure: isp-pe1 eth1 stays UP but drops everything. BFD must notice in seconds (BGP alone needs its 180 s hold timer)."""
    block = ("nft add table inet drill; nft add chain inet drill i '{ type filter hook input priority -300; }'; "
             "nft add chain inet drill o '{ type filter hook output priority -300; }'; "
             "nft add rule inet drill i iifname eth1 drop; nft add rule inet drill o oifname eth1 drop")
    assert "via 192.0.2.1 " in default_via()
    try:
        t0 = time.time()
        assert sh("isp-pe1", block)[0] == 0
        assert wait(lambda: "via 192.0.2.13 " in default_via(), tries=100, delay=0.1), "no failover within 10 s"
        elapsed = time.time() - t0
        assert "UP" in sh("isp-pe1", "ip -br link show eth1")[1]       # the interface never went down
        assert elapsed < 8, f"failover took {elapsed:.1f}s"
        assert wait(lambda: ping("hq-pc1", "203.0.113.10", count=2), tries=5, delay=1)
    finally:
        sh("isp-pe1", "nft delete table inet drill")
    assert wait(lambda: "via 192.0.2.1 " in default_via(), tries=60, delay=2)
