# Learn the concepts (for someone who knew Packet Tracer)

Every section: what it is in plain words, how you did it in Packet Tracer / Cisco IOS, and where this repo does it.
Read the file named in "In this repo" next to the section; each one is short. The expected output of
every command is in `docs/WALKTHROUGH.md`.

The big difference from Packet Tracer: there you type commands into each device by hand and the result
lives only in the `.pkt` file. Here **every device is configured by a file in Git**, generated from one
data file, applied by a tool, and checked by tests. The network "runs" in Containerlab (Docker
containers), where every router is real software (FRR, nftables, Linux) instead of a simulator.

| Packet Tracer | This repo |
|---|---|
| Drag a device onto the canvas | A node in `lab/company.clab.yml` |
| Draw a cable | A line under `links:` in the same file |
| Type config into the CLI | A file in `configs/<node>/`, mounted into the container |
| `show ip route`, ping to check | `tests/test_lab.py` does it for you, 52 live checks |
| Save the `.pkt` | `git commit` |

---

## 1. VLAN and trunk

**Plain words.** One physical switch is split into several separate "virtual switches". Hosts in VLAN 10
cannot talk to VLAN 20 without a router. A **trunk** is the one cable between switches (or switch and
router) that carries all VLANs at once; each frame gets a 4-byte tag with its VLAN number (802.1Q).
An **access port** carries exactly one VLAN, untagged, to a host.

**Packet Tracer / Cisco.**
```
vlan 10
 name users
interface fa0/2
 switchport mode access
 switchport access vlan 10
interface fa0/1
 switchport mode trunk
```
**In this repo.** The VLAN list and which port is in which VLAN are data in `data/addressing.yml`
(`vlans:`, `access_ports:`). `templates/switch-setup.sh.j2` turns that into Linux bridge commands
(`bridge vlan add ... pvid untagged` for access ports, tagged for the trunk `eth1`). Result:
`configs/hq-sw/setup.sh`. A Linux bridge with VLAN filtering is the "switch".

## 2. Router-on-a-stick

**Plain words.** VLANs are separate networks, so something must route between them. With only one cable
(the trunk) to the router, the router makes one **subinterface** per VLAN on that cable; each is the
default gateway for its VLAN (`.1` of the subnet).

**Packet Tracer / Cisco.**
```
interface g0/0.10
 encapsulation dot1Q 10
 ip address 10.10.10.1 255.255.255.0
```
**In this repo.** `templates/edge-setup.sh.j2`: `ip link add link eth2 name eth2.10 type vlan id 10` and an
`ip addr` per VLAN. Result: `configs/hq-edge/setup.sh`. Traffic between VLANs goes through the nftables
`forward` chain, which is where the security policy sits (section 10).

## 3. DHCP and DNS

**Plain words.** DHCP gives hosts an address, gateway and DNS server when they plug in. DNS turns names
(`srv.hq.lab`) into addresses. Both are tiny jobs here, done by one program: **dnsmasq**.

**Packet Tracer / Cisco.** `ip dhcp pool USERS` / `network 10.10.10.0 255.255.255.0` / `default-router ...`
on a router, or the Server device's DHCP and DNS tabs.

**In this repo.** `templates/dnsmasq.conf.j2` -> `configs/hq-edge/dnsmasq.conf` (one `dhcp-range` per VLAN,
a `host-record` for `srv.hq.lab`). The guest VLAN is served by a second dnsmasq (`templates/dnsmasq-guest.conf.j2`)
that has no internal records, so guests get NXDOMAIN for `srv.hq.lab`. Hosts run `configs/hosts/dhcp.sh` (udhcpc). The edge's firewall allows
UDP 67/53 and TCP 53 on the VLAN subinterfaces only (`input` chain).

**Two sites, two domains.** HQ answers `hq.lab`, the branch answers `branch.lab`. Each edge forwards the other
site's domain through the tunnel (`server=/hq.lab/10.255.0.1` on the branch), so a branch PC can resolve
`srv.hq.lab`. This is "conditional forwarding" (Packet Tracer: you would point each DNS server at the other).
The lab has no internet DNS, so there is no upstream `server=` line; names outside the two domains do not resolve.
Test: `test_branch_resolves_hq_name_over_tunnel`.

## 4. NAT

**Plain words.** Inside we use private addresses (10.x) that cannot exist on the internet. At the edge,
the router rewrites the source address to a public one and remembers the conversation so the reply
finds its way back. This is **source NAT / PAT**.

**Packet Tracer / Cisco.**
```
interface g0/1
 ip nat outside
ip nat inside source list 1 interface g0/1 overload
```
**In this repo.** The `table ip nat` block at the bottom of `templates/edge-nftables.nft.j2`:
`ip saddr 10.10.0.0/16 oifname $WAN snat to 198.51.100.1`. The test `test_nat_source_is_public` sniffs on the
ISP router and checks it only ever sees `198.51.100.1`, never `10.x`.

## 5. BGP, and why ISPs use it

**Plain words.** OSPF/EIGRP find routes *inside* one organisation. BGP exchanges routes *between*
organisations (autonomous systems, each with an AS number). The internet is about 100,000 such systems
telling each other "I can reach these prefixes". BGP is used because it is built for **policy**: you decide
what to announce, what to accept, and which path you prefer, and it scales to the whole internet. Here:
the ISP is AS64500, the company AS65010 (private ASN, lab only).

The rules we use are what a real customer does: **announce only your own public block** (`198.51.100.0/28`),
**accept only a default route** from the ISP. Nothing else is allowed through the prefix-lists, so a
mistake cannot leak or hijack routes.

**Packet Tracer / Cisco.**
```
router bgp 65010
 neighbor 192.0.2.1 remote-as 64500
 network 198.51.100.0 mask 255.255.255.240
 neighbor 192.0.2.1 route-map FROM-ISP in
```
**In this repo.** Company side: `templates/edge-frr.conf.j2` (rendered to `configs/hq-edge/frr.conf`).
ISP side, written by hand because "the ISP is not ours": `configs/isp-pe1/frr.conf`, `configs/isp-pe2/frr.conf`.
Check it with `vtysh -c "show bgp ipv4 unicast summary"`; the test is `test_bgp_established`.

## 6. Two ISPs: local-preference and AS-path prepend

**Plain words.** With two uplinks you must tell BGP which one to use normally. Two knobs, one per direction:

- **Outbound (we choose how our traffic leaves): local-preference.** Higher wins, and it is only
  shared inside your own AS. We set 200 on routes from the primary ISP and 100 on the backup.
- **Inbound (we influence how the world reaches us): AS-path prepend.** BGP prefers the shorter AS path,
  so on the backup link we announce our prefix with our AS number added twice more (`65010 65010 65010`).
  It looks "farther away", so the ISP sends traffic over the primary. If the primary dies, the backup
  route is still there and takes over automatically.

No tracking scripts, no probing: when the primary link or BGP session goes down, the route simply disappears.

**Packet Tracer / Cisco.**
```
route-map PRIMARY-IN permit 10
 set local-preference 200
route-map BACKUP-OUT permit 10
 set as-path prepend 65010 65010
```
**In this repo.** `templates/edge-frr.conf.j2` (`FROM-ISP-PRIMARY/BACKUP`, `TO-ISP-BACKUP`), the second link
in `data/addressing.yml` (`hq_isp2`, `uplinks:`), proof in `docs/evidence/failover-drill.txt` (1 of 450
pings lost, 0.2 s) and test `test_failover_to_backup_isp_and_back`.

**Protecting the BGP session.** The ISP should never be able to flood us with routes, so each session has
`maximum-prefix 5` (we only ever expect 1: the default). In Cisco IOS this is `neighbor X maximum-prefix 5`. The
firewall also accepts TCP 179 only from the ISP routers' own addresses, not from the whole internet. What we did
not add is a BGP password (TCP-MD5): it needs a secret inside the ISP config files, which are static text in Git.

One real-world detail worth knowing: the edge NATs to `198.51.100.1`, and the ISP only knows how to return
traffic to that address. `set src 198.51.100.1` in the `SET-SRC` route-map makes every BGP route (so both
uplinks) use it as source address, so the VPN and NAT traffic leaves with the right address on either link.

## 7. BFD: noticing a dead link in one second

**Plain words.** BGP only notices that its neighbour is gone when no keepalive arrives for the **hold timer**
(180 s by default). If the cable is unplugged, the interface goes down and BGP reacts at once. But many real
failures leave the link "up" while traffic is lost (a broken provider device, a bad optic, a filter): the
router keeps sending traffic into a black hole for three minutes. **BFD** (Bidirectional Forwarding Detection) is a
tiny hello protocol, sent every 300 ms. If 3 hellos in a row are missing (about 1 s), BFD tells BGP "this
neighbour is dead" and BGP drops the session immediately; the backup route takes over.

**Packet Tracer / Cisco.** Not in Packet Tracer. On IOS: `bfd interval 300 min_rx 300 multiplier 3` on the
interface and `neighbor 192.0.2.1 fall-over bfd` under `router bgp`. Same idea as lowering the hello/dead timers of
OSPF, but BFD is separate, much faster, and shared by many protocols.

**In this repo.** The FRR `bfdd` daemon is switched on in `configs/daemons`. The `bfd` / `profile lab` block and
`neighbor X bfd profile lab` are in `templates/edge-frr.conf.j2` (company side) and in `configs/isp-pe*/frr.conf`
(ISP side; **both ends must run BFD**). The firewall accepts UDP 3784 (BFD) only from the ISP routers.
`timers connect 5` makes BGP retry quickly after the link heals, because BFD tears the session down.

**The proof.** `scripts/drill_bfd.sh` keeps the link up but makes isp-pe1 drop every packet on it (a `nft` table,
removed by a `trap` even if you press Ctrl+C), then times how long hq-edge needs to switch to the backup ISP:

| | time until the default route uses the backup ISP |
|---|---|
| with BFD | 0.7 s (5 of 150 pings lost) |
| without BFD (hold timer) | 170 s |

Evidence: `docs/evidence/bfd-drill.txt`, `docs/evidence/bfd-drill-without-bfd.txt`. Test:
`test_bfd_failover_when_link_stays_up`; metric `lab_bfd_peer_up` and alert `BFDSessionDown`.

## 8. OSPF

**Plain words.** OSPF is the routing protocol *inside* one organisation: routers share their links, each
builds a map, and finds the shortest path. Here HQ and branch are one company; OSPF area 0 runs **over the
VPN tunnel**, so HQ learns the branch's subnets (`10.20.x.x`) automatically instead of typing static routes.

**Packet Tracer / Cisco.**
```
router ospf 1
 network 10.255.0.0 0.0.0.3 area 0
 passive-interface default
 no passive-interface tunnel0
```
**In this repo.** Bottom of `templates/edge-frr.conf.j2`. `passive-interface default` + `no passive-interface wg0`
means OSPF is only spoken on the tunnel. Tests: `test_ospf_over_tunnel_full`, `test_branch_lan_learned_by_ospf`.

## 9. WireGuard (the site-to-site VPN)

**Plain words.** A VPN puts the HQ-branch traffic in an encrypted envelope while it crosses the (untrusted)
internet. WireGuard is a modern, tiny VPN: each side has a private key, knows the other's public key and
public address, and that is all the config there is. It appears as an ordinary interface `wg0`
(`10.255.0.1` / `.2`), so OSPF and routing work on it like on a cable.

**Packet Tracer / Cisco.** IPsec site-to-site (`crypto isakmp policy`, `crypto map`) or a GRE tunnel
interface. Packet Tracer cannot show you the packets on the wire; here `tcpdump` can.

**In this repo.** `templates/edge-setup.sh.j2` (the `wg set wg0 ...` lines). Keys are created by `scripts/lab.sh`
the first time you run `up`, into `lab/keys/` (mode 600, git-ignored): **a private key is never committed**. They are
**reused** on later runs so the peers stay the same; `./scripts/lab.sh rekey` makes new ones. Each edge container
gets only its own private key and the other side's public key (two files, read-only), never the whole folder: if
one router is hacked, it cannot read the other's private key. The firewall accepts UDP 51820 only from the other
site's public address. Test
`test_tunnel_traffic_is_encrypted_on_isp` captures on the ISP and sees only UDP/51820 between the two public
addresses, never the inner ping.

## 10. Firewall with nftables

**Plain words.** nftables is the Linux packet filter (the successor of iptables). Rules are grouped in
**chains**: `input` (traffic to the router itself), `forward` (traffic through it), `postrouting` (NAT).
The policy here is **default drop**: only what is listed is allowed. `ct state established,related accept`
lets replies to allowed connections back in (stateful firewall).

Policy implemented (rendered from the data file):

| From | To | Allowed |
|---|---|---|
| Users | Servers | ping, TCP 53/80/443, UDP 53 only |
| Users | Internet | everything |
| Servers | Internet | ping, TCP 80/443, UDP 53/123 |
| Servers | Users/anything internal | nothing (new connections) |
| Guest | Internet | everything; never any 10.x |
| Branch users (via tunnel) | HQ Servers | same ports as Users (matched on source `10.20.10.0/24`) |
| HQ Mgmt VLAN | everything on the HQ side | allowed |
| Branch Mgmt VLAN | HQ | nothing special: branch traffic over the tunnel reaches only the HQ servers, and only from the branch users subnet |

**Packet Tracer / Cisco.** Extended ACLs (`ip access-list extended USERS-IN` / `permit tcp any host ... eq 80`
/ `deny ip any any`) or zone-based firewall. nftables rules are evaluated top to bottom, like an ACL, but
state tracking is built in.

The `input` chain (traffic to the router itself) is narrow too: BGP (TCP 179) and BFD (UDP 3784) only from the ISP
routers, WireGuard only from the other site's public address, DNS over the tunnel only from the other edge. A rule
without a source address would let anyone on the internet try to talk to the router's BGP daemon.

**In this repo.** `templates/edge-nftables.nft.j2` (rendered: `configs/hq-edge/nftables.nft`); allowed
ports are data in `data/addressing.yml` under `policy:`. Proof: `docs/evidence/firewall-policy.txt` and the
`test_users_*`, `test_firewall_*` tests.

## 11. Infrastructure as Code: Ansible and Jinja

**Plain words.** *Infrastructure as code* means the network is described in files, not typed by hand. Then
it is repeatable, reviewable in Git, and you can rebuild it from nothing.

- **One data file** (`data/addressing.yml`): ASNs, links, VLANs, ports. Only place addresses live.
- **Jinja2 templates** (`templates/*.j2`): config text with `{{ variables }}` and `{% for %}` loops.
- **`scripts/render.py`** merges data + templates and writes `configs/`. Adding a VLAN = one line of data.
- **Ansible** (`ansible/site.yml`): applies the configs to the running devices and checks they are healthy
  (BGP and BFD up, OSPF Full). Re-running it fixes drift and is **idempotent**: a task reports `changed` only if
  the device really changed, so a second run says `changed=0`.
- **Drift check**: CI re-renders and fails if committed `configs/` differ from what the data says.

**Packet Tracer / Cisco.** Equivalent of keeping `running-config` text files and pasting them in, but
automatically generated, versioned, and tested. The "break-fix drill" in `docs/evidence/break-fix-drill.txt`
shows it: someone wipes the firewall by hand, tests fail, `ansible-playbook` restores it, tests pass.

How Ansible reaches the routers: the inventory (`ansible/inventory.yml`) lists the containers with the
`community.docker.docker` connection, which runs `docker exec`. Packet Tracer analogy: instead of opening the CLI tab
of each device, one tool opens all of them. It covers the two switches (VLANs) and the two edges (firewall, FRR,
dnsmasq). `ansible/site.yml` compares the device state before and after each step (`nft -s list ruleset`, `show
running-config`, `bridge vlan show`, a hash of the dnsmasq config) and marks `changed` only when they differ.
`scripts/ansible_evidence.sh` damages two devices on purpose; run 1 repairs them (`changed=1` on each), run 2
shows `changed=0` everywhere (`docs/evidence/ansible-run.txt`). Limit: the switch step only adds VLANs, it does not
remove extra ones. What Ansible does not do: write the config files (that is `render.py`) or the interface addresses of
the hosts.

## 12. Tests as the source of truth

**Plain words.** "It works" is a claim; a test is a proof. `tests/test_lab.py` asks the live network real
questions (is BGP Established? did the host get a DHCP lease? does the ISP see the NAT address? is the
blocked port really blocked? does the internet survive the primary link going down?). If someone changes
a config and breaks something, a test turns red. Tests answer "is the network correct?", the config files
only say "what we wanted".

**Packet Tracer.** The nearest thing is the activity "Check Results" / the grader. Here you write the
checks yourself, with `pytest`.

**A test must be able to fail.** Two early mistakes show why. (1) The live tests skipped themselves when the lab was
down, so a broken deploy still printed green: now `scripts/validate.sh` sets `LAB_REQUIRED=1`, a missing lab is a
failure, and the script also fails if anything was skipped. (2) The drop-counter test accepted `counter packets 0`, which
is true on a firewall that never dropped anything: now the test sends blocked traffic and checks that the counter went
up. Likewise the "blocked port" tests measure the time: a firewall **drop** makes the client wait for its full
timeout, a closed port (**refused**) answers at once, so waiting >= 2.5 s proves a silent drop, and a control test
proves the port is open on the server itself.

**In this repo.** `tests/test_lab.py` (needs the lab), `tests/test_addressing.py` and
`tests/test_monitoring.py` and `tests/test_hygiene.py` (offline, run in CI; the hygiene test checks ports bound to localhost, pinned images and packages, firewall source filters, and that no host name or local path is committed in docs, scripts or evidence).

## 13. CI (continuous integration)

**Plain words.** A robot (GitHub Actions) runs checks on every push, on a clean machine: addressing data has
no overlaps, rendered configs match the data, YAML and shell are lint-clean, Ansible syntax is valid,
Prometheus rules pass `promtool` unit tests, offline pytest passes. CI has no Containerlab, so the live
tests run on the lab host and their output is saved in `docs/evidence/`.

**Supply-chain hygiene (what a security reviewer looks for).** The workflow has `permissions: contents: read`, so a
compromised step cannot write to the repo. Third-party actions are pinned to a full commit SHA (a tag like `v4` can be
moved by its owner, a SHA cannot). Python tools are pinned in `requirements.txt` and the Ansible collection in
`ansible/requirements.yml`, so a new release cannot break or poison the build. `promtool` and `amtool` are downloaded with
`curl -fsSL` (fail on HTTP errors) and checked against a SHA-256 before use.

**In this repo.** `.github/workflows/ci.yml`; the badge in the README shows green or red.

## 14. Monitoring: Prometheus, Grafana, alerts

**Plain words.** Monitoring answers "what is the network doing right now, and tell me when it breaks".
- A small **exporter** (`monitoring/exporter.py`) on every router reads real state (BGP sessions, OSPF
  neighbors, interface up/down, WireGuard handshake age) and publishes it as text on port 9100.
- **Prometheus** fetches (scrapes) it every 5 s and stores it as time series; **alert rules**
  (`monitoring/alerts.yml`) fire when e.g. `lab_bgp_peer_up == 0` for 10 s.
- **Grafana** draws it. The dashboard is a JSON file in Git (`monitoring/grafana/dashboards/lab.json`) and
  is loaded automatically at start (provisioning), so nobody clicks it together by hand.
- **Alertmanager** receives firing alerts from Prometheus, groups them (one message per alert name and node) and sends
  them to a **receiver**. A rule that fires but tells nobody is not much use at 3 a.m.
- **promtool** unit-tests the alert rules in CI (`monitoring/alerts.test.yml`): feed fake metrics, expect an alert.

**Packet Tracer / Cisco.** SNMP + syslog + a NMS (PRTG, Zabbix), or `show` commands by hand. Prometheus pulls
instead of waiting for traps, and the alert logic is code. Evidence that an alert really fires:
`docs/evidence/monitoring-alert-drill.txt`.

**Where alerts go.** Prometheus (`alerting:` in `monitoring/prometheus.yml`) pushes to Alertmanager
(`monitoring/alertmanager.yml`), whose receiver is a tiny web server, `monitoring/webhook.py`, running as the
`alert-webhook` container. It prints every notification (`docker logs clab-pco-alert-webhook`) and the test
`test_alertmanager_delivers_alert_to_webhook` waits for the `firing` and then the `resolved` message after a BGP
session is shut and re-enabled. A webhook is how most chat tools receive alerts.

**Pointing it at Discord or Slack.** Replace the receiver (see `monitoring/alertmanager.discord.example.yml`):
create the channel webhook, put the URL in `lab/secrets/discord_webhook_url` (git-ignored, one line), mount that file
into the Alertmanager container, and use `api_url_file:` in a `slack_configs` receiver. For Discord, append `/slack` to the
webhook URL. The URL is a secret like a password: **never write it into a file that is committed**.

**BFD alert.** `BFDSessionDown` fires when a BFD session is down for 5 s (section 7).

**Security notes.** Prometheus, Alertmanager and Grafana are published only on `127.0.0.1` of the lab host, the
Grafana admin password is read from the `GRAFANA_ADMIN_PASSWORD` environment variable (`lab.sh up` generates a random one into `lab/secrets/` when it is unset), and
the exporter listens only on each router's management address, not on the links to the ISP.

## 15. Containerlab

**Plain words.** It reads `lab/company.clab.yml` (nodes + links), starts a Docker container per node and
connects them with virtual cables. Router containers (`pan-frr`) are Linux with FRR (the routing suite many
real routers use) and nftables. The same configs and the same `vtysh` commands are what you meet on real
Linux routers and, in concept, on Cisco gear (FRR's CLI is intentionally close to IOS).

**Packet Tracer.** The workspace canvas. Difference: nothing here is emulated glue, packets really traverse
a Linux kernel, which is why `tcpdump` shows what a real wire would show.
