# pan-company-network

A small company network (HQ + branch + a simulated ISP) built as code: one YAML file holds every
address, Python/Jinja2 renders the router and switch configs from it, Containerlab runs it, Ansible
applies and verifies it, and pytest checks that the network actually works. GitHub Actions checks
the data and rendered configs on every push.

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
  pe1 -- "eBGP 192.0.2.0/30" --- hqe
  pe2 -- "eBGP 192.0.2.4/30" --- bre
  hqe <-. "WireGuard 10.255.0.0/30 + OSPF" .-> bre
```

## What it does (all proven in the lab, see evidence)

| Area | How |
|---|---|
| Internet edge | eBGP to the ISP at each site; prefix lists: we announce only our public /28 and accept only a default route |
| NAT | nftables SNAT of each site's 10.x supernet to its public address (198.51.100.1 / .17) |
| LAN | Router-on-a-stick: VLAN subinterfaces on the edge; access switch = Linux bridge with VLAN filtering (trunk + access ports). HQ: Users 10, Servers 20, Guest 30, VoIP 40, Mgmt 99. Branch: Users 10, Guest 30, Mgmt 99 |
| DHCP / DNS | dnsmasq on each edge: DHCP for user/guest/voice VLANs, local zone `hq.lab` (`srv.hq.lab`) |
| Site-to-site | WireGuard between the edges' public addresses (keys generated per lab run, never committed); OSPF area 0 over the tunnel learns the other site's VLANs |
| Firewall | nftables, default drop on input and forward: guest = internet only, mgmt not reachable from other VLANs, branch reaches HQ users/servers/voice over the tunnel but not guest/mgmt |
| Config as code | `data/addressing.yml` -> `scripts/render.py` + `templates/` -> `configs/` (committed; CI fails if they drift) |
| Apply / drift fix | `ansible/site.yml`: nft syntax check + atomic replace, FRR diff reload, dnsmasq restart, BGP/OSPF health assertions |
| Tests | `tests/test_addressing.py` (data checks, run in CI) and `tests/test_lab.py` (25 live checks: BGP, OSPF, DHCP, DNS, internet, NAT as seen by the ISP, tunnel traffic is WireGuard on the wire, firewall blocks) |

## Evidence (real command output from the lab)

- `docs/evidence/step2.txt` - ISP + HQ edge: BGP, NAT seen with tcpdump on the ISP.
- `docs/evidence/lab-validation.txt` - fresh `lab.sh up`, then `pytest -v tests/`: **28 passed**; plus BGP summary, OSPF neighbor Full over wg0, routing table, `wg show`, bridge VLAN table, firewall chain with counters.
- `docs/evidence/break-fix-drill.txt` - wipe the HQ firewall/NAT by hand -> 7 tests fail -> `ansible-playbook ansible/site.yml` -> 25/25 pass again.

## Run it

Needs Linux (tested on WSL2 Ubuntu), Docker, containerlab, Python 3 with pyyaml/jinja2/pytest,
ansible-core + community.docker, and the `wireguard` kernel module.

```sh
./scripts/lab.sh build     # FRR 10.7.1 image + nftables, tcpdump, wireguard-tools, dnsmasq
./scripts/lab.sh render    # after editing data/addressing.yml or templates/
./scripts/lab.sh up        # deploy (refuses if rendered configs are stale)
python3 -m pytest -v tests
ansible-playbook ansible/site.yml   # re-apply configs to a running lab
./scripts/lab.sh down
```

## Layout

```
data/addressing.yml   single source of truth (ASNs, links, VLANs, public blocks, switch ports)
templates/            Jinja2 templates for edge FRR/nftables/dnsmasq/setup and switches
scripts/render.py     renders templates -> configs/  (--check = drift check)
configs/              rendered company configs + hand-written ISP configs (the ISP is "not ours")
lab/company.clab.yml  containerlab topology (14 nodes)
ansible/site.yml      apply + verify play
tests/                data tests and live lab tests
docs/DESIGN.md        design and decisions; docs/evidence/ real outputs
```

## Limits and changes from the design

- **Core switch**: the design had an SR Linux core. To keep the lab light and fast I used Linux
  bridges with VLAN filtering as the switches and routed between VLANs on the edge
  (router-on-a-stick). There is no separate core layer.
- **DHCP/DNS** runs on the edge routers, not on a separate server.
- **Ansible** applies configs that `render.py` produced (they are bind-mounted into the
  containers); it does not template them itself, and it reaches the containers through the Docker API.
- **Not done**: Prometheus/Grafana monitoring, BGP failover / dual-homing tests, a VoIP host,
  per-port rules for Users -> Servers (Users can reach the whole Servers VLAN), GRE fallback (not
  needed because WireGuard worked in the WSL kernel).
- Live-lab tests run on the lab host only. CI runs the data, render-drift, lint, Ansible syntax and
  unit checks; the live tests skip there.
- All addresses are documentation/private ranges. This is a lab, not a production network.
