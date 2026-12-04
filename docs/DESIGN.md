---
status: in-progress
date: 2026-11-30
type: plan
summary: Company Network v1 = HQ + Branch + simulated ISP, built with Containerlab, configured by Ansible, Git as source of truth.
---
# Company Network (DevOps / IaC): design v1

> [!question] What I need from you (30-second version)
> Read the decisions at the bottom. Say "go" to take every default, or "1.x 2.y go".

## Goal
One resume project: a company with HQ + one branch, connected to a simulated ISP and to each other, built from code and configured by code. Topology first (steps 1-4), automation on top (steps 5-8). Everything lives in Git.

## Not included (v1)
Terraform, Arista cEOS, real hardware, IPv6, a second core switch, real VoIP (VLAN only).

## Sources
- Told by Pan: HQ + branch, ISP = 2 FRR routers, edge = FRR + nftables NAT, core = SR Linux, access = Linux bridge, hosts = Alpine, servers = dnsmasq/Prometheus/Grafana, Ansible + Git + CI, "like a real job".
- Verified: images pulled on the PC (FRR 10.7.1, SR Linux latest).
- Assumed (mine): all addresses, ASNs, VLAN numbers below. They are lab choices, not facts about any real network.
- Unverified until run: SR Linux RAM use in WSL, WireGuard module in the WSL kernel.

## Sites and devices
ISP (AS 64500, FRR)
- isp-pe1: customer link to HQ, link to isp-pe2, loopback 203.0.113.1/32
- isp-pe2: customer link to Branch, link to isp-pe1
- internet: Alpine web server 203.0.113.10 behind isp-pe1 ("the internet")

HQ (AS 65010)
- hq-edge: FRR + nftables. eBGP to isp-pe1, NAT, firewall, OSPF inward, WireGuard to branch
- hq-core: SR Linux. L3 gateway for all VLANs (IRBs), OSPF to hq-edge
- hq-acc1, hq-acc2: Linux bridge, VLAN filtering, trunk to core, access ports to hosts
- hq-srv: dnsmasq (DNS+DHCP), Prometheus, Grafana (server VLAN)
- hosts: hq-pc1 (Users), hq-pc2 (Users), hq-guest1 (Guest), hq-phone1 (VoIP)

Branch (same AS 65010)
- br-edge: FRR + nftables. eBGP to isp-pe2, NAT, firewall, router-on-a-stick for branch VLANs, WireGuard to HQ
- br-sw: Linux bridge, VLAN filtering, trunk to br-edge
- hosts: br-pc1 (Users), br-guest1 (Guest)

## Addressing plan (lab choices)
Documentation ranges are used for "public" space so nothing collides with real internet.
- ISP backbone isp-pe1 <-> isp-pe2: 192.0.2.8/30
- HQ <-> ISP link: 192.0.2.0/30 (isp-pe1 .1, hq-edge .2)
- Branch <-> ISP link: 192.0.2.4/30 (isp-pe2 .5, br-edge .6)
- Internet sim: 203.0.113.0/24
- HQ public block (NAT pool, announced by BGP): 198.51.100.0/28
- Branch public block: 198.51.100.16/28
- HQ LAN 10.10.0.0/16, Branch LAN 10.20.0.0/16
- Tunnel hq-edge <-> br-edge: 10.255.0.0/30
- Loopbacks (router IDs): 10.255.1.x/32 per device

VLANs
- HQ: 10 Users 10.10.10.0/24, 20 Servers 10.10.20.0/24, 30 Guest 10.10.30.0/24, 40 VoIP 10.10.40.0/24, 99 Management 10.10.99.0/24
- Branch: 10 Users 10.20.10.0/24, 30 Guest 10.20.30.0/24, 99 Management 10.20.99.0/24

## Routing and policy
- eBGP company (AS 65010, private ASN used for lab) to ISP (AS 64500); ISP sends default route, company announces its public /28.
- OSPF area 0 inside each site and across the tunnel; edges inject the BGP default into OSPF.
- NAT: masquerade Users/Servers behind the site public /28; Guest NAT too.
- Firewall (nftables, default drop on forward): Users -> Servers allowed (DNS/DHCP/web), Guest -> internet only, Guest blocked from all 10.0.0.0/8, Management reachable only from Management, VoIP only to its own VLAN + internet.
- Site-to-site: WireGuard tunnel between edges over the ISP. If the WSL kernel lacks it, fall back to GRE (decision recorded then).
- Monitoring: Prometheus scrapes node exporters and FRR; Grafana dashboard for links, BGP and OSPF state.

## Build steps (each ends with commit + push)
1. Repo skeleton + this design + addressing as data (YAML)
2. ISP + HQ underlay: containerlab file, FRR configs, BGP up, HQ host pings internet
3. HQ LAN: SR Linux core, access bridges, VLANs, DHCP/DNS, inter-VLAN routing, NAT
4. Branch + tunnel: branch LAN, WireGuard, OSPF across sites, firewall rules
5. Ansible: inventory from the YAML, roles (frr, srlinux, bridge, nftables), push all configs
6. Validation: Python/pytest tests (BGP up, ping matrix, VLAN isolation, NAT, failover)
7. CI: GitHub Actions (yamllint, ansible-lint, pytest unit tests; full lab runs on the PC)
8. Monitoring + README with diagram, test evidence, and a break/fix drill

## Real-job habits built in
Design doc first, addressing as data, one change per commit, config drift check (Ansible --check --diff), tested before "done", runbook + rollback note per step, no secrets in Git.

## Cost and risk
- No money. PC RAM is the risk: SR Linux is big; I will measure before adding nodes.
- Heavy runs go to the PC via pcjob; the minipc only edits files.

## Decisions (defaults in bold)
1. Core switch count: **one SR Linux (hq-core)**; two is realistic but doubles RAM.
2. Site VPN: **WireGuard, GRE fallback**.
3. Repo name: **pan-company-network** (needs a GitHub URL from you to push).
4. Terraform: **left out of v1**.
5. Guest VLAN at branch: **yes**.

## Your notes
Pan 2026-11-30: repo name pan-company-network; "go" with defaults for decisions 1,2,4,5 after explanation. PC (WSL) has 12 GB RAM, 12 cores; WireGuard is a kernel module there (CONFIG_WIREGUARD=m), still to be proven in step 4.

## Build notes (2026-12-04)
- Core: SR Linux replaced by Linux bridges with VLAN filtering + router-on-a-stick on the edges (lighter, faster lab). DHCP/DNS (dnsmasq) moved to the edges.
- WireGuard proven in the WSL kernel; GRE fallback not needed. OSPF area 0 runs over wg0 (point-to-point).
- Configs rendered from data/addressing.yml (scripts/render.py); Ansible applies + verifies them on the running lab.
- Not built yet: Prometheus/Grafana, BGP failover tests, VoIP host. Evidence: docs/evidence/.
