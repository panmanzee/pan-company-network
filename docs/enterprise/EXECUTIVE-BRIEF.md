# Executive Summary: Company Network as Code

| Field | Value |
| --- | --- |
| Summary | Automated dual-site corporate network (HQ, Branch, Dual-ISP WAN) defined from a single YAML source of truth with sub-second BFD failover, WireGuard encryption, default-drop VLAN firewalls, and idempotent Ansible recovery. |
| Created | 2026-12-17 |
| Status | Implemented (Lab Verified) |
| Owner | Pongpanot Sribenjaluk |
| Repository | [panmanzee/pan-company-network](https://github.com/panmanzee/pan-company-network) |

## Overview
Manual CLI configuration across routers, switches, and firewalls introduces configuration drift, inconsistent access policies, and prolonged WAN outages. Company Network as Code models a two-site enterprise topology from a single source of truth (`data/addressing.yml`), generates deterministic device configurations, deploys and repairs devices idempotently via Ansible, and enforces routing, failover, and security invariants through automated CI and live-lab verification.

## Business & Operational Outcomes
- **Sub-Second WAN Failover:** Dual-ISP eBGP peering at HQ combined with Bidirectional Forwarding Detection (BFD, `300 ms x 3`) cuts silent-link failover time from **170 seconds** (BGP hold timer) to **0.7 seconds**, verified by `scripts/drill_bfd.sh`.
- **Zero-Trust Zone Segmentation:** Default-drop `nftables` policies separate Users, Servers, Guest, VoIP, and Management VLANs. Guests are restricted to internet egress only and isolated on a dedicated DNS instance that returns `NXDOMAIN` for internal domains.
- **Encrypted Site-to-Site Transit:** HQ and Branch exchange internal routes (OSPF Area 0) over a peer-authenticated WireGuard tunnel with per-device `0600` read-only keys and scripted key rotation (`lab.sh rekey`).
- **Automated Drift Recovery & Verification:** One idempotent Ansible run restores a wiped edge firewall (`changed=1`, then `changed=0` on re-run), validated by 79 automated tests, Prometheus/Alertmanager monitoring, and CI security scanning (Bandit SAST + Trivy SARIF).

## Delivery Lifecycle & Ownership
| Phase | Objective | Owner | Primary Artifact |
| --- | --- | --- | --- |
| 1. Requirements | Establish topology scope, failover SLAs, and VLAN segmentation policies. | Network Engineering | [PRD.md](PRD.md) |
| 2. Architecture | Document routing design, firewall zones, and technology trade-offs. | Network Architecture | [docs/DESIGN.md](../DESIGN.md), [docs/adr/](../adr/) |
| 3. Implementation | Maintain YAML source of truth, Jinja2 templates, Ansible playbooks, and CI gates. | Network Automation / DevSecOps | `data/addressing.yml`, `templates/`, `ansible/`, `.github/workflows/ci.yml` |
| 4. Verification | Execute 79 offline/live tests, BFD failover drills, and firewall policy audits. | Network QA & Security | `tests/`, [SECURITY-CONTROLS.md](SECURITY-CONTROLS.md), `docs/evidence/` |
| 5. Operations | Standardize change management, key rotation, and drift recovery procedures. | Network Operations (NOC) | [SOP-NETWORK-OPERATIONS.md](SOP-NETWORK-OPERATIONS.md) |

## Environment & Scope Status
- **Verified in Execution:** FRRouting (eBGP, OSPF, BFD), Linux kernel forwarding, `nftables` firewalls, NAT, WireGuard encryption on the wire, split-horizon `dnsmasq`, Ansible break/fix repair, Prometheus/Alertmanager/Grafana alerting, and CI security/hygiene gates.
- **Simulation Boundary:** Executed on an 18-node Containerlab digital twin using RFC 1918 and documentation IP ranges rather than physical office hardware.
