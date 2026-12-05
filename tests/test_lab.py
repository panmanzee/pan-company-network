"""Live lab validation. Runs on the lab host (PC WSL) against containerlab "pco":
    pytest -v tests/test_lab.py      (skipped automatically when the lab is not running)
Each test asks the network a question through `docker exec` and checks the answer."""
import json, shutil, subprocess, time
import pytest

def _running():
    if not shutil.which("docker"):
        return False
    r = subprocess.run(["docker", "ps", "-q", "-f", "name=clab-pco-hq-edge"], capture_output=True, text=True)
    return bool(r.stdout.strip())

pytestmark = pytest.mark.skipif(not _running(), reason="lab pco not running")

def sh(node, cmd, timeout=30):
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

def test_users_blocked_port_to_servers():
    """8080 is open on the server but not in the policy: the firewall must drop it (timeout, not refused)."""
    rc, out = sh("hq-pc1", "wget -qO- -T 3 http://10.10.20.10:8080")
    assert "hq-srv-ok" not in out and "refused" not in out.lower()

def test_branch_blocked_port_to_servers_over_tunnel():
    assert "hq-srv-ok" not in sh("br-pc1", "wget -qO- -T 3 http://10.10.20.10:8080")[1]

def test_servers_cannot_start_connections_to_users():
    assert not ping("hq-srv", lease("hq-pc1"), count=1)

def test_firewall_counters_show_drops():
    out = sh("hq-edge", "nft list chain inet filter forward")[1]
    assert 'comment "users: everything else"' in out and "counter packets" in out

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
    assert "Company network" in urllib.request.urlopen("http://localhost:3000/api/search?query=Company", timeout=5).read().decode()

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
