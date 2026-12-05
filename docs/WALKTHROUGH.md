# Walkthrough: run the lab yourself

Everything below was run for real; the output blocks are copied from `docs/evidence/` (the file is named
under each block). Your addresses for DHCP hosts, timestamps and key names will differ; everything else should match.

**Where to run it.** Linux with Docker and Containerlab (this was a WSL2 Ubuntu on the PC). The
lab uses 15 containers and about 1-2 GB of RAM. All commands are from the repo root.

## 0. One-time setup

```sh
git clone https://github.com/panmanzee/pan-company-network && cd pan-company-network
sudo apt install -y python3-pip && pip install pyyaml jinja2 pytest ansible-core --break-system-packages
ansible-galaxy collection install community.docker
sudo modprobe wireguard                 # WireGuard kernel module (needed for the site tunnel)
./scripts/lab.sh build                  # builds pan-frr:10.7.1 = FRR + nftables + tcpdump + wireguard-tools + dnsmasq
```

## 1. Read the single source of truth, then render the configs

Open `data/addressing.yml` (every IP, VLAN, ASN and port-to-VLAN mapping, and the firewall `policy:`).
Then:

```sh
python3 scripts/check_addressing.py     # no overlapping subnets, every IP inside its network
python3 scripts/render.py               # templates/ + data -> configs/
python3 scripts/render.py --check       # exits 0 when configs/ matches the data (CI runs this)
```
Expected: `addressing OK`, ten `wrote configs/...` lines, and no `STALE` lines. Now change a VLAN network in
the data file, run `render.py --check` and watch it print `STALE ...`; run `render.py` and `git diff configs/`
to see exactly what changed on which device.

## 2. Start the lab

```sh
./scripts/lab.sh up        # render --check, generate WireGuard keys, containerlab deploy, retry DHCP
sleep 40                   # BGP, OSPF and the tunnel need a moment
```
You should see a table of 15 containers all `running` (ISP: isp-pe1, isp-pe2, internet; HQ: hq-edge, hq-sw,
hq-pc1, hq-pc2, hq-guest1, hq-srv; Branch: br-edge, br-sw, br-pc1, br-guest1; monitoring: prometheus, grafana).
Open `docker ps` or `containerlab inspect -t lab/company.clab.yml` any time to see them.

## 3. Hosts get an address, a gateway and DNS (VLANs + DHCP + DNS)

```
$ docker exec clab-pco-hq-pc1 ip -4 addr show eth1 | grep inet
    inet 10.10.10.188/24 brd 10.10.10.255 scope global eth1

$ docker exec clab-pco-hq-pc1 ip route
default via 10.10.10.1 dev eth1  metric 303 
10.10.10.0/24 dev eth1 scope link  src 10.10.10.188 
172.20.20.0/24 dev eth0 scope link  src 172.20.20.9 

$ docker exec clab-pco-hq-pc1 nslookup srv.hq.lab 10.10.10.1
Server:		10.10.10.1
Address:	10.10.10.1:53

Name:	srv.hq.lab
Address: 10.10.20.10

Non-authoritative answer:
```

`hq-pc1` is on VLAN 10 (it got `10.10.10.x` from dnsmasq on `hq-edge`, gateway `.1` = the VLAN 10
subinterface `eth2.10`). The access switch shows which port is in which VLAN:

```
$ docker exec clab-pco-hq-sw bridge vlan show
port              vlan-id  
eth1              10
                  20
                  30
                  40
                  99
eth2              10 PVID Egress Untagged
eth3              20 PVID Egress Untagged
eth4              30 PVID Egress Untagged
eth5              10 PVID Egress Untagged
br0               1 PVID Egress Untagged
```

`eth1` is the trunk (VLANs 10/20/30/40/99 tagged), `eth2..eth5` are access ports ("PVID Egress Untagged"). The router side:

```
$ docker exec clab-pco-hq-edge ip -d link show eth2.10 | sed -n 1,3p
3: eth2.10@eth2: <BROADCAST,MULTICAST,UP,LOWER_UP> mtu 9500 qdisc noqueue state UP mode DEFAULT group default qlen 1000
    link/ether aa:c1:ab:1d:a3:ce brd ff:ff:ff:ff:ff:ff promiscuity 0 allmulti 0 minmtu 0 maxmtu 65535 
    vlan protocol 802.1Q id 10 <REORDER_HDR> addrgenmode eui64 numtxqueues 1 numrxqueues 1 gso_max_size 65536 gso_max_segs 65535 tso_max_size 524280 tso_max_segs 65535 gro_max_size 65536 gso_ipv4_max_size 65536 gro_ipv4_max_size 65536 
```

## 4. Internet via BGP and NAT

```
$ docker exec clab-pco-hq-pc1 wget -qO- -T 3 http://203.0.113.10
internet-ok

$ docker exec clab-pco-hq-pc1 ping -c 3 203.0.113.10
PING 203.0.113.10 (203.0.113.10): 56 data bytes
64 bytes from 203.0.113.10: seq=0 ttl=62 time=0.108 ms
64 bytes from 203.0.113.10: seq=1 ttl=62 time=0.134 ms
64 bytes from 203.0.113.10: seq=2 ttl=62 time=0.122 ms

--- 203.0.113.10 ping statistics ---
3 packets transmitted, 3 packets received, 0% packet loss
round-trip min/avg/max = 0.108/0.121/0.134 ms
```

The ISP only ever sees the public NAT address, never 10.x (the capture is on `isp-pe1`, on the link to the internet node):

```
$ (isp-pe1 capture while hq-pc1 pings the internet)
08:28:35.776691 IP 198.51.100.1 > 203.0.113.10: ICMP echo request, id 153, seq 0, length 64
08:28:35.776711 IP 203.0.113.10 > 198.51.100.1: ICMP echo reply, id 153, seq 0, length 64
```

The rule that does it:

```
$ docker exec clab-pco-hq-edge nft list table ip nat
table ip nat {
	chain postrouting {
		type nat hook postrouting priority srcnat; policy accept;
		ip saddr 10.10.0.0/16 oifname { "eth1", "eth3" } snat to 198.51.100.1
	}
}
```

`hq-edge` has **two** BGP sessions, one per ISP router (`docs/evidence/lab-validation.txt`):

```
$ docker exec clab-pco-hq-edge vtysh -c "show bgp ipv4 unicast summary"
BGP router identifier 192.0.2.2, local AS number 65010 VRF default vrf-id 0
BGP table version 5
RIB entries 2, using 320 bytes of memory
Peers 2, using 46 KiB of memory

Neighbor        V         AS   MsgRcvd   MsgSent   TblVer  InQ OutQ  Up/Down State/PfxRcd   PfxSnt Desc
192.0.2.1       4      64500        12        12        5    0    0 00:00:04            1        1 isp-pe1
192.0.2.13      4      64500        10        11        5    0    0 00:01:30            1        1 isp-pe2

Total number of neighbors 2
```

and it prefers the primary (local-preference 200) over the backup (100):

```
$ docker exec clab-pco-hq-edge vtysh -c "show ip bgp 0.0.0.0/0"
BGP routing table entry for 0.0.0.0/0, version 5
Paths: (2 available, best #1, table default)
  Not advertised to any peer
  64500
    192.0.2.1 from 192.0.2.1 (10.255.1.1)
      Origin IGP, metric 0, localpref 200, valid, external, best (Local Pref)
      Last update: Sat Dec  5 08:28:23 2026
  64500
    192.0.2.13 from 192.0.2.13 (10.255.1.2)
      Origin IGP, metric 0, localpref 100, valid, external
      Last update: Sat Dec  5 08:26:57 2026
```

Only a default route is accepted from the ISP (`PfxRcd 1`), and we announce only our public /28.

## 5. Site-to-site VPN and OSPF

From the branch router:

```
$ docker exec clab-pco-br-edge vtysh -c "show ip ospf neighbor"

Neighbor ID     Pri State           Up Time         Dead Time Address         Interface                        RXmtL RqstL DBsmL
192.0.2.2         1 Full/-          1m33s             36.532s 10.255.0.1      wg0:10.255.0.2                       0     0     0
```

```
$ docker exec clab-pco-br-edge vtysh -c "show ip route ospf"
Codes: K - kernel route, C - connected, L - local, S - static,
       R - RIP, O - OSPF, I - IS-IS, B - BGP, E - EIGRP, N - NHRP,
       T - Table, v - VNC, V - VNC-Direct, A - Babel, F - PBR,
       f - OpenFabric, t - Table-Direct,
       > - selected route, * - FIB route, q - queued, r - rejected, b - backup
       t - trapped, o - offload failure

IPv4 unicast VRF default:
O>* 10.10.10.0/24 [110/20] via 10.255.0.1, wg0, weight 1, 00:01:29
O>* 10.10.20.0/24 [110/20] via 10.255.0.1, wg0, weight 1, 00:01:29
O>* 10.10.30.0/24 [110/20] via 10.255.0.1, wg0, weight 1, 00:01:29
O>* 10.10.40.0/24 [110/20] via 10.255.0.1, wg0, weight 1, 00:01:29
O>* 10.10.99.0/24 [110/20] via 10.255.0.1, wg0, weight 1, 00:01:29
```

Branch learned all HQ VLANs by OSPF over the WireGuard interface `wg0`. A branch user can reach the HQ web server:

```
$ docker exec clab-pco-br-pc1 wget -qO- -T 3 http://10.10.20.10
hq-srv-ok
```

On the ISP only WireGuard (UDP 51820 between the two public addresses) is visible, not the inner traffic
(capture on `isp-pe2` while `br-pc1` pings the HQ server):

```
$ (isp-pe2 capture while br-pc1 pings the HQ server: only WireGuard on the wire)
08:28:41.505419 IP 198.51.100.17.51820 > 198.51.100.1.51820: UDP, length 128
08:28:41.505646 IP 198.51.100.1.51820 > 198.51.100.17.51820: UDP, length 128
08:28:42.505528 IP 198.51.100.17.51820 > 198.51.100.1.51820: UDP, length 128
```

## 6. Firewall: allowed and blocked (`scripts/show_firewall.sh`)

A guest cannot reach internal servers:

```
$ docker exec clab-pco-hq-guest1 ping -c 2 -W 2 10.10.20.10; true
PING 10.10.20.10 (10.10.20.10): 56 data bytes

--- 10.10.20.10 ping statistics ---
2 packets transmitted, 0 packets received, 100% packet loss
```

Users may reach the servers only on the policy ports; everything else is dropped, and the drop counters
prove it (`docs/evidence/firewall-policy.txt`):

```
== users (hq-pc1) -> servers 10.10.20.10
HTTP  80   (policy: allowed)                   ALLOWED
HTTPS 443  (policy: allowed)                   ALLOWED
8080       (not in policy)                     BLOCKED
== branch users (br-pc1) -> HQ servers over the tunnel
HTTP  80   (policy: allowed)                   ALLOWED
8080       (not in policy)                     BLOCKED
== servers -> users (new connection from the server side)
hq-srv ping hq-pc1 (10.10.10.159)              BLOCKED
== drop counters on hq-edge (packets matched by the tightened rules)
		iifname "eth2.10" oifname "eth2.20" icmp type echo-request accept
		iifname "eth2.10" oifname "eth2.20" tcp dport { 53, 80, 443 } accept
		iifname "eth2.10" oifname "eth2.20" udp dport 53 accept
		iifname "eth2.10" counter packets 3 bytes 180 drop comment "users: everything else"
		iifname "eth2.20" oifname { "eth1", "eth3" } icmp type echo-request accept
		iifname "eth2.20" oifname { "eth1", "eth3" } tcp dport { 80, 443 } accept
		iifname "eth2.20" oifname { "eth1", "eth3" } udp dport { 53, 123 } accept
		iifname "eth2.20" counter packets 1 bytes 84 drop comment "servers: everything else"
		iifname "eth2.40" counter packets 0 bytes 0 drop comment "voip: everything else"
		iifname "wg0" oifname "eth2.20" icmp type echo-request accept
		iifname "wg0" oifname "eth2.20" tcp dport { 53, 80, 443 } accept
		iifname "wg0" oifname "eth2.20" udp dport 53 accept
```

Change `policy:` in `data/addressing.yml`, run `python3 scripts/render.py` then `ansible-playbook ansible/site.yml`,
and the new rule is live without redeploying.

## 7. Run all the tests

```sh
python3 -m pytest -v tests
```
Expected last line: `43 passed in 40.15s` (3 data tests, 35 live-lab tests, 5 monitoring-file tests;
the live ones skip themselves when no lab is running). The list is in `docs/evidence/lab-validation.txt`.
The last live test takes the primary uplink down and checks that the internet still works.

## 8. Monitoring: Prometheus, Grafana, alerts

- Prometheus: <http://localhost:9090> (Status -> Targets, Alerts)
- Grafana: <http://localhost:3000> (anonymous viewer; admin password `lab`). The dashboard
  "Company network" is provisioned from `monitoring/grafana/dashboards/lab.json`.

What every router's exporter publishes (`monitoring/exporter.py`, shown here for `hq-edge`):

```
== exporter output on hq-edge (docker exec clab-pco-hq-edge wget -qO- 127.0.0.1:9100)
lab_bgp_peer_up{peer="192.0.2.1",description="isp-pe1",remote_as="64500"} 1
lab_bgp_prefixes_received{peer="192.0.2.1"} 1
lab_bgp_peer_up{peer="192.0.2.13",description="isp-pe2",remote_as="64500"} 1
lab_bgp_prefixes_received{peer="192.0.2.13"} 1
lab_ospf_neighbors_full 1
lab_interface_up{interface="eth2.10"} 1
lab_interface_up{interface="eth2.20"} 1
lab_interface_up{interface="eth2.30"} 1
lab_interface_up{interface="eth2.40"} 1
lab_interface_up{interface="eth2.99"} 1
lab_interface_up{interface="wg0"} 1
lab_interface_up{interface="eth1"} 1
lab_interface_up{interface="eth3"} 1
lab_interface_up{interface="eth2"} 1
lab_wireguard_handshake_age_seconds{interface="wg0",peer="KD8BbkYr"} 9
lab_exporter_scrape_timestamp_seconds 1796459173
```

Prometheus has all four routers as targets (`docs/evidence/monitoring-state.txt`):

```
== Prometheus targets
br-edge http://clab-pco-br-edge:9100/metrics up
hq-edge http://clab-pco-hq-edge:9100/metrics up
isp-pe1 http://clab-pco-isp-pe1:9100/metrics up
isp-pe2 http://clab-pco-isp-pe2:9100/metrics up
```

Lint and unit-test the alert rules without installing anything (`scripts/promtool.sh`, runs promtool in Docker):

```
Checking prometheus.yml
  SUCCESS: 1 rule files found
 SUCCESS: prometheus.yml is valid prometheus config file syntax

Checking alerts.yml
  SUCCESS: 5 rules found

Checking alerts.yml
  SUCCESS: 5 rules found

  SUCCESS
```

**Make an alert fire for real** (`bash scripts/drill_alert.sh`): shut the BGP session `hq-edge` -> `isp-pe2`.
Prometheus goes `pending` after the metric drops, `firing` after 10 s; both ends (`hq-edge` and `isp-pe2`) report it.
Then the session is re-enabled and the alert clears.

```
== 2. shut the BGP session hq-edge -> isp-pe2 (backup, 192.0.2.13)
-- t=5s
  BGPSessionDown   pending  hq-edge: BGP session to 192.0.2.13 (isp-pe2) is down
-- t=10s
  BGPSessionDown   pending  hq-edge: BGP session to 192.0.2.13 (isp-pe2) is down
  BGPSessionDown   pending  isp-pe2: BGP session to 192.0.2.14 (hq-edge-backup) is down
-- t=15s
  BGPSessionDown   firing   hq-edge: BGP session to 192.0.2.13 (isp-pe2) is down
  BGPSessionDown   pending  isp-pe2: BGP session to 192.0.2.14 (hq-edge-backup) is down
-- t=20s
  BGPSessionDown   firing   isp-pe2: BGP session to 192.0.2.14 (hq-edge-backup) is down
  BGPSessionDown   firing   hq-edge: BGP session to 192.0.2.13 (isp-pe2) is down
-- t=25s
  BGPSessionDown   firing   hq-edge: BGP session to 192.0.2.13 (isp-pe2) is down
  BGPSessionDown   firing   isp-pe2: BGP session to 192.0.2.14 (hq-edge-backup) is down
-- t=30s
  BGPSessionDown   firing   hq-edge: BGP session to 192.0.2.13 (isp-pe2) is down
  BGPSessionDown   firing   isp-pe2: BGP session to 192.0.2.14 (hq-edge-backup) is down
-- the metric behind it:
   192.0.2.1 isp-pe1 = 1
   192.0.2.13 isp-pe2 = 0
```

```
== 3. enable the session again
-- t=5s
  BGPSessionDown   firing   hq-edge: BGP session to 192.0.2.13 (isp-pe2) is down
  BGPSessionDown   firing   isp-pe2: BGP session to 192.0.2.14 (hq-edge-backup) is down
-- t=10s
  (no alerts)
-- t=15s
  (no alerts)
-- t=20s
  (no alerts)
```

## 9. Dual-ISP failover (`bash scripts/drill_failover.sh`)

Ping the internet from an HQ user every 0.2 s, cut the primary link (`isp-pe1 eth1 down`), restore it later.

```
== 1. before: best default route at hq-edge (primary = isp-pe1, local-pref 200)
BGP routing table entry for 0.0.0.0/0, version 2
Paths: (2 available, best #1, table default)
  Not advertised to any peer
  64500
    192.0.2.1 from 192.0.2.1 (10.255.1.1)
      Origin IGP, metric 0, localpref 200, valid, external, best (Local Pref)
      Last update: Sat Dec  5 08:19:57 2026
  64500
    192.0.2.13 from 192.0.2.13 (10.255.1.2)
      Origin IGP, metric 0, localpref 100, valid, external
      Last update: Sat Dec  5 08:21:44 2026
default nhid 42 via 192.0.2.1 dev eth1 proto bgp src 198.51.100.1 metric 20 
```

```
== 3. t=10s: cut the primary uplink (isp-pe1 eth1 down)
-- 3s later: route at hq-edge
default nhid 46 via 192.0.2.13 dev eth3 proto bgp src 198.51.100.1 metric 20 
-- NAT source seen on the backup link (isp-pe2 eth3):
08:22:30.817148 IP 198.51.100.1 > 203.0.113.10: ICMP echo request, id 40, seq 66, length 64
08:22:30.817193 IP 203.0.113.10 > 198.51.100.1: ICMP echo reply, id 40, seq 66, length 64
-- branch still reaches HQ server over the tunnel (br-pc1 -> 10.10.20.10):
2 packets transmitted, 2 packets received, 0% packet loss
round-trip min/avg/max = 0.475/0.665/0.856 ms
== 4. t=~35s: restore the primary uplink
-- route back on the primary:
default nhid 52 via 192.0.2.1 dev eth1 proto bgp src 198.51.100.1 metric 20 
```

```
== 5. result
--- 203.0.113.10 ping statistics ---
450 packets transmitted, 449 packets received, 0% packet loss
round-trip min/avg/max = 0.083/0.136/1.396 ms
lost 1 of 450 pings, outage runs (seq ranges): [(50, 50)]
estimated outage per run: 0.2s
```

The backup link carries the traffic (the ISP-side capture shows the NAT address `198.51.100.1`), the
branch tunnel keeps working, and one 0.2-s ping was lost. When the primary is restored the default route moves back by itself.

## 10. Break it and fix it with Ansible

```sh
docker exec clab-pco-hq-edge nft flush ruleset      # someone wipes the firewall by hand
python3 -m pytest -q tests/test_lab.py              # several tests turn red
ansible-playbook ansible/site.yml                   # re-apply the rendered configs
python3 -m pytest -q tests/test_lab.py              # green again
```
A recorded run (from before the monitoring and failover were added) is in `docs/evidence/break-fix-drill.txt`;
the current Ansible output is in `docs/evidence/ansible-run.txt`.

## 11. Clean up

```sh
./scripts/lab.sh down
```
