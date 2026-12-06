# Architecture

Company network for an HQ, a branch and a simulated ISP, built and operated as code. This document describes
the network as built. Individual decisions and their trade-offs are recorded in [docs/adr/](adr/).

## Goals

- One data file describes the network; every device config is generated from it.
- Everything runs in Containerlab on one machine and is verified by automated tests.
- Failures are detected quickly and are visible (metrics, alerts).

Out of scope: real hardware, IPv6, a second core switch, Terraform, a VoIP endpoint (the VLAN exists).

## Components

| Site | Node | Role |
|---|---|---|
| ISP (AS64500) | `isp-pe1`, `isp-pe2`, `internet` | Two FRR routers (iBGP between them) and one web server standing in for the internet |
| HQ (AS65010) | `hq-edge` | FRR (eBGP to both ISP routers, OSPF), nftables firewall + NAT, dnsmasq, WireGuard |
| | `hq-sw` | Linux bridge with VLAN filtering (trunk + access ports) |
| | `hq-pc1/2`, `hq-guest1`, `hq-mgmt1`, `hq-srv` | Hosts; `hq-srv` is the web server in the servers VLAN, `hq-mgmt1` an admin workstation in VLAN 99 |
| Branch (AS65010) | `br-edge`, `br-sw`, `br-pc1`, `br-guest1` | Same roles, single uplink |
| Monitoring | `prometheus`, `alertmanager`, `alert-webhook`, `grafana` | On the management network only |

## Addressing

All values live in `data/addressing.yml` (documentation ranges 192.0.2.0/24, 198.51.100.0/24, 203.0.113.0/24 for
"public" space; 10.0.0.0/8 inside).

- Edge uplinks: `192.0.2.0/30` (hq-edge to isp-pe1, primary), `192.0.2.12/30` (hq-edge to isp-pe2, backup),
  `192.0.2.4/30` (br-edge to isp-pe2), `192.0.2.8/30` (ISP backbone).
- Public NAT/VPN blocks: HQ `198.51.100.0/28`, branch `198.51.100.16/28`.
- Site LANs: HQ `10.10.0.0/16`, branch `10.20.0.0/16`. Tunnel: `10.255.0.0/30`.
- VLANs (HQ): 10 users, 20 servers, 30 guest, 40 voip, 99 mgmt. Branch: 10 users, 30 guest, 99 mgmt.

## Data plane

- **Routing.** Each edge runs eBGP with the ISP: it announces only its own public block, and accepts only a default
  route (prefix lists) with a maximum-prefix limit. HQ has two uplinks: primary by local-preference 200, backup
  announced with AS-path prepend. BFD (300 ms x 3) is enabled on every ISP session. OSPF area 0 runs on the
  WireGuard tunnel only and carries the site LANs. See ADR 1, 3, 5.
- **VPN.** WireGuard between the edges' public addresses, accepted only from the expected peer address. See ADR 2.
- **Switching.** VLAN-aware Linux bridges; the edge routes between VLANs (router-on-a-stick).
- **NAT.** nftables SNAT of the site supernet to the site's public address, on every uplink.
- **Firewall.** nftables, default drop on `input` and `forward`. Users reach servers only on ping, TCP 53/80/443 and
  UDP 53 (ports are data in `policy:`); guests reach the internet only; servers cannot open connections to users; the
  branch's users reach only the HQ servers, over the tunnel, on the same ports. BGP and BFD are accepted only from the
  ISP routers' addresses. Ping from the ISP side is rate-limited; the management VLAN reaches only the servers (admin
  ports) and the internet. See ADR 4.
- **DHCP/DNS.** dnsmasq on each edge. Each site answers its own domain (`hq.lab`, `branch.lab`) and forwards the other
  site's domain to the other edge over the tunnel. The guest VLAN is served by a second dnsmasq instance without internal
  records. The lab has no recursive resolver.

## Control and management plane

- **Configuration as code.** `scripts/render.py` renders `templates/` with `data/addressing.yml` into `configs/`
  (committed; CI fails on drift). The ISP side is hand-written because it is not ours.
- **Ansible.** `ansible/site.yml` over the `community.docker.docker` connection re-applies the switches' VLAN config and
  the edges' firewall, FRR and dnsmasq config, and asserts BGP, BFD and OSPF health. Idempotent: a second run reports
  `changed=0`.
- **Secrets.** WireGuard keys are created once by `scripts/lab.sh` (mode 600, git-ignored); each edge mounts only its own
  private key and the peer's public key. The Grafana admin password comes from `GRAFANA_ADMIN_PASSWORD`.

## Observability

An exporter on each router (listening on the management address only) publishes BGP, BFD, OSPF, interface and
WireGuard state. Prometheus scrapes every 5 s and evaluates alert rules (unit-tested with promtool); firing alerts go
to Alertmanager and then to a webhook receiver. Grafana shows a provisioned dashboard. Prometheus, Alertmanager and
Grafana publish ports on `127.0.0.1` of the lab host only. See ADR 6.

## Verification

- Offline (CI): addressing checks, render drift, YAML and shell lint, promtool/amtool, Ansible syntax, unit tests.
- Live (lab host, `LAB_REQUIRED=1`): `tests/test_lab.py`; a missing lab fails the run instead of skipping.
- Drills with saved output in `docs/evidence/`: ISP failover, BFD on a silent failure, alert delivery, break/fix.

## Known limits

- Linux bridges instead of a vendor core switch; DHCP/DNS on the edges.
- BGP sessions are not password-protected (TCP-MD5 needs secret handling inside static ISP configs).
- Only HQ is dual-homed. The ISP is two routers.
