# pan-company-network

A small company network (HQ + branch + a simulated ISP) built as code: one YAML file holds every
address, Python/Jinja2 renders the router and switch configs from it, Containerlab runs it, Ansible
applies and verifies it, and pytest checks that the network actually works. GitHub Actions checks
the data, rendered configs and Prometheus alert rules on every push.

**New here?** Start with [docs/LEARN.md](docs/LEARN.md) (every concept in plain words, with the Packet Tracer / Cisco
equivalent and the file that implements it), then [docs/WALKTHROUGH.md](docs/WALKTHROUGH.md) (run it step by
step with the real expected output). [docs/INTERVIEW.md](docs/INTERVIEW.md) has 20 questions this project answers.

![ci](https://github.com/panmanzee/pan-company-network/actions/workflows/ci.yml/badge.svg)

## Topology

```mermaid
flowchart LR
  subgraph ISP["ISP AS64500 (FRR)"]
    pe1[isp-pe1] --- pe2[isp-pe2]
    pe1 --- inet[internet<br/>203.0.113.10]
  end
  subgraph HQ["HQ AS65010 - 10.10.0.0/16"]
    hqe[hq-edge<br/>FRR, nftables, dnsmasq, WireGuard] -- "802.1Q trunk" --- hqsw[hq-sw<br/>Linux bridge, VLAN filtering]
    hqsw -- "VLAN 10" --- pc1[hq-pc1, hq-pc2]
    hqsw -- "VLAN 20" --- srv[hq-srv 10.10.20.10]
    hqsw -- "VLAN 30" --- g1[hq-guest1]
  end
  subgraph BR["Branch AS65010 - 10.20.0.0/16"]
    bre[br-edge<br/>FRR, nftables, dnsmasq, WireGuard] -- "802.1Q trunk" --- brsw[br-sw]
    brsw -- "VLAN 10" --- bpc[br-pc1]
    brsw -- "VLAN 30" --- bg[br-guest1]
  end
  subgraph MON["Monitoring (management network)"]
    prom[prometheus] --> graf[grafana]
  end
  pe1 ==>|"eBGP primary 192.0.2.0/30, local-pref 200"| hqe
  pe2 -.->|"eBGP backup 192.0.2.12/30, AS-path prepend"| hqe
  pe2 ---|"eBGP 192.0.2.4/30"| bre
  hqe <-.->|"WireGuard 10.255.0.0/30 + OSPF"| bre
  prom -.->|"scrape :9100 on every router"| hqe
```

## What it does (all proven in the lab, see evidence)

| Area | How |
|---|---|
| Internet edge | eBGP to the ISP at each site; prefix lists: we announce only our public /28 and accept only a default route |
| Dual ISP (HQ) | Second uplink to `isp-pe2`: primary by local-pref 200, backup announced with AS-path prepend. Cutting the primary link lost 1 of 450 pings (0.2 s) and the route returned by itself |
| NAT | nftables SNAT of each site's 10.x supernet to its public address (198.51.100.1 / .17) |
| LAN | Router-on-a-stick: VLAN subinterfaces on the edge; access switch = Linux bridge with VLAN filtering (trunk + access ports). HQ: Users 10, Servers 20, Guest 30, VoIP 40, Mgmt 99. Branch: Users 10, Guest 30, Mgmt 99 |
| DHCP / DNS | dnsmasq on each edge: DHCP for user/guest/voice VLANs, local zone `hq.lab` (`srv.hq.lab`) |
| Site-to-site | WireGuard between the edges' public addresses (keys generated per lab run, never committed); OSPF area 0 over the tunnel learns the other site's VLANs |
| Firewall | nftables, default drop on input and forward: Users -> Servers only ping and TCP 53/80/443 + UDP 53 (ports are data in `policy:`), guest = internet only, servers cannot start connections to users, the branch reaches only the HQ servers over the tunnel, and only on those ports |
| Monitoring | Exporter on every router -> Prometheus (5 s) -> alert rules (BGP down, OSPF down, tunnel stale, interface down) unit-tested with promtool in CI -> Grafana dashboard provisioned from `monitoring/grafana/dashboards/lab.json`. A real alert was fired by shutting a BGP session |
| Config as code | `data/addressing.yml` -> `scripts/render.py` + `templates/` -> `configs/` (committed; CI fails if they drift) |
| Apply / drift fix | `ansible/site.yml`: nft syntax check + atomic replace, FRR diff reload, dnsmasq restart, BGP/OSPF health assertions |
| Tests | `tests/test_addressing.py` (data checks, run in CI) and `tests/test_lab.py` (35 live checks: BGP, OSPF, DHCP, DNS, internet, NAT as seen by the ISP, tunnel traffic is WireGuard on the wire, firewall allowed/blocked ports, Prometheus/Grafana up, dual-ISP failover) and `tests/test_monitoring.py` (alert rules, dashboard and exporter agree on metric names) |

## Evidence (real command output from the lab)

- `docs/evidence/step2.txt` - ISP + HQ edge: BGP, NAT seen with tcpdump on the ISP.
- `docs/evidence/lab-validation.txt` - fresh `lab.sh up`, then `pytest -v tests/`: **43 passed** (35 live); plus BGP summary with both uplinks, OSPF neighbor Full over wg0, routing table, `wg show`, bridge VLAN table, firewall chain with counters.
- `docs/evidence/failover-drill.txt` - 450 pings while the primary ISP link is cut and restored: 1 lost, NAT address seen on the backup link.
- `docs/evidence/monitoring-alert-drill.txt` - shut a BGP session: `BGPSessionDown` pending -> firing -> cleared. `monitoring-state.txt`: exporter output, Prometheus targets, Grafana dashboard + datasource health. `promtool.txt`: config/rule checks and alert unit tests.
- `docs/evidence/firewall-policy.txt` - allowed vs blocked ports from users and branch users, drop counters.
- `docs/evidence/ansible-run.txt`, `walkthrough-outputs.txt` - Ansible apply; the commands shown in the walkthrough.
- `docs/evidence/break-fix-drill.txt` - wipe the HQ firewall/NAT by hand -> tests fail -> `ansible-playbook ansible/site.yml` -> pass again (recorded before monitoring/failover were added).

## Run it

Needs Linux (tested on WSL2 Ubuntu), Docker, containerlab, Python 3 with pyyaml/jinja2/pytest,
ansible-core + community.docker, and the `wireguard` kernel module.

```sh
./scripts/lab.sh build     # FRR 10.7.1 image + nftables, tcpdump, wireguard-tools, dnsmasq
./scripts/lab.sh render    # after editing data/addressing.yml or templates/
./scripts/lab.sh up        # deploy (refuses if rendered configs are stale)
python3 -m pytest -v tests
bash scripts/drill_failover.sh      # cut the primary ISP link, measure loss
bash scripts/drill_alert.sh         # shut a BGP session, watch the alert fire (Grafana :3000, Prometheus :9090)
ansible-playbook ansible/site.yml   # re-apply configs to a running lab
./scripts/lab.sh down
```

## Layout

```
data/addressing.yml   single source of truth (ASNs, links, uplinks, VLANs, public blocks, switch ports, firewall policy)
monitoring/           exporter, Prometheus config, alert rules + promtool tests, Grafana provisioning + dashboard JSON
templates/            Jinja2 templates for edge FRR/nftables/dnsmasq/setup and switches
scripts/render.py     renders templates -> configs/  (--check = drift check)
configs/              rendered company configs + hand-written ISP configs (the ISP is "not ours")
lab/company.clab.yml  containerlab topology (15 nodes)
ansible/site.yml      apply + verify play
tests/                data tests and live lab tests
docs/                 LEARN.md, WALKTHROUGH.md, INTERVIEW.md, DESIGN.md; evidence/ = real outputs
scripts/              lab.sh, render.py, drill_*.sh, validate.sh, promtool.sh
```

## Limits and changes from the design

- **Core switch**: the design had an SR Linux core. To keep the lab light and fast I used Linux
  bridges with VLAN filtering as the switches and routed between VLANs on the edge
  (router-on-a-stick). There is no separate core layer.
- **DHCP/DNS** runs on the edge routers, not on a separate server.
- **Ansible** applies configs that `render.py` produced (they are bind-mounted into the
  containers); it does not template them itself, and it reaches the containers through the Docker API.
- **Monitoring** sits on the container management network (out-of-band), not on a server VLAN, and there is no Alertmanager: alerts are visible in Prometheus/Grafana but not sent anywhere.
- **Failover** relies on the link going down (carrier loss), so it is fast here. A silent failure on a real WAN would wait for the BGP hold timer; BFD would fix that and is not configured. Only HQ is dual-homed.
- **Not done**: a VoIP host (the VLAN exists), GRE fallback (not needed because WireGuard worked in the WSL kernel), Terraform.
- **Real vs simplified**: real routing software (FRR), real Linux kernel forwarding, firewall, NAT and WireGuard; packets are really captured on the wire. Simplified: the ISP is two routers, "the internet" is one web server, addresses are documentation/private ranges, Grafana is open for the lab.
- Live-lab tests run on the lab host only. CI runs the data, render-drift, lint, Ansible syntax and
  unit checks; the live tests skip there.
- All addresses are documentation/private ranges. This is a lab, not a production network.
