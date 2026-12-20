# Product Requirements Document (PRD): Company Network as Code

| Field | Value |
| --- | --- |
| Document Owner | Network & Security Engineering |
| Repository | [panmanzee/pan-company-network](https://github.com/panmanzee/pan-company-network) |
| Status | Approved / Operational (Lab Verified) |
| Last Updated | 2026-12-17 |
| Target Audience | Network Engineers, SecOps, Infrastructure Leads, Engineering Management |

## 1. Executive Summary & Business Problem
Traditional enterprise branch-and-HQ networks rely on manual CLI configuration across routers, switches, and firewalls. That approach causes configuration drift, inconsistent firewall policies, silent ISP outages lasting minutes, and high-risk manual changes. **Company Network as Code** models a dual-site enterprise network (HQ + Branch + simulated Dual-ISP WAN) from a single YAML source of truth (`data/addressing.yml`), automatically renders router/firewall/DNS/switch configs, deploys and repairs them idempotently via Ansible, and validates routing, failover, and firewall controls with automated tests and out-of-band monitoring.

## 2. Stakeholders & Personas
- **Network Engineers**: Manage addressing, VLANs, BGP/OSPF/BFD routing, and WAN failover through Git Pull Requests rather than manual SSH sessions.
- **Network Security / SecOps Engineers**: Enforce Zero-Trust zone segmentation (`nftables` default-drop), encrypted site-to-site WAN transit (WireGuard), guest DNS isolation, and CI security/hygiene gates.
- **NOC / Operations Staff**: Monitor routing/tunnel health via Prometheus, Alertmanager, and Grafana, and execute standardized SOPs during ISP failovers, key rotations, or drift recovery.

## 3. Functional Requirements
| ID | Requirement | Priority | Verification Method |
| --- | --- | --- | --- |
| FR-01 | Define all ASNs, WAN links, VLANs, subnets, switch ports, and firewall policies in one YAML source of truth (`data/addressing.yml`) and render deterministic configs. | Must Have | `scripts/check_addressing.py`, `scripts/render.py --check` |
| FR-02 | Provide dual-ISP internet edge at HQ with eBGP (`local-pref 200` primary, AS-path prepend backup) and BFD (`300ms x 3`) achieving sub-second failover on silent link drops. | Must Have | `scripts/drill_bfd.sh` (0.7 s measured vs 170 s without BFD) |
| FR-03 | Establish encrypted site-to-site HQ-to-Branch connectivity using WireGuard with OSPF Area 0 dynamic routing over the tunnel. | Must Have | `tests/test_lab.py` (packet capture & OSPF Full check) |
| FR-04 | Segment LANs into isolated VLANs (Users 10, Servers 20, Guest 30, VoIP 40, Management 99) with split internal/guest DNS (`hq.lab` / `branch.lab`). | Must Have | `tests/test_lab.py`, `docs/evidence/firewall-policy.txt` |
| FR-05 | Apply and repair device configurations idempotently via Ansible (`changed=0` on clean runs) and monitor BGP/BFD/OSPF/tunnel health via Prometheus + Alertmanager + Grafana. | Must Have | `ansible/site.yml`, `scripts/drill_alert.sh`, `promtool` |

## 4. Security & Non-Functional Requirements
| ID | Requirement | Standard / Control | Verification Method |
| --- | --- | --- | --- |
| SEC-01 | Enforce default-drop `nftables` firewall on Input and Forward chains with explicit source-scoped rules (e.g., BGP TCP 179 only from ISP peers, WireGuard UDP 51820 only from peer IP, ICMP rate-limited). | Zero-Trust Network Segmentation | `tests/test_hygiene.py`, `tests/test_lab.py` |
| SEC-02 | Isolate Guest VLAN completely from internal networks and internal DNS records (`srv.hq.lab -> NXDOMAIN`). | Guest Isolation | `tests/test_hygiene.py`, `tests/test_lab.py` |
| SEC-03 | Isolate WireGuard keys per device (`mode 0600`, git-ignored, mounted read-only, never shared across edges) and support repeatable key rotation (`lab.sh rekey`). | Key Management | `tests/test_hygiene.py`, `scripts/lab.sh` |
| SEC-04 | Enforce CI DevSecOps gates: hygiene tests, Bandit SAST on Python tooling, Trivy secret & misconfig scan with SARIF upload, SHA-pinned CI actions, and digest-pinned container images. | Supply Chain & DevSecOps | `.github/workflows/ci.yml`, `tests/test_hygiene.py` |

## 5. Scope Boundaries
- **In Scope**: Dual-site HQ/Branch topology on Containerlab, FRR (BGP/OSPF/BFD), WireGuard, `nftables`, `dnsmasq`, Ansible idempotent automation, Prometheus/Alertmanager/Grafana monitoring, CI offline + security checks, and operational SOPs.
- **Out of Scope**: Physical switch hardware deployment, BGP TCP-MD5 secrets on static simulated ISP nodes, and public internet routing (documentation/RFC1918 ranges used by design).

## 6. Success Metrics (KPIs)
- **Silent-Link Failover SLA**: < 1.0 second failover to backup ISP with BFD (0.7 s measured).
- **Automated Test Coverage**: 79 test cases (live + offline) passing with 0 skipped in full lab validation.
- **Drift Repair Time**: Single idempotent Ansible run restores a wiped edge firewall to 100% policy compliance.
