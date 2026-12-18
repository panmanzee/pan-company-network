# Executive Brief & Delivery Plan (Plain-English Overview)

> **Who this page is for:** Hiring managers, HR recruiters, IT managers, and non-technical stakeholders who want to understand **what this network project achieves and how it is operated like a real enterprise** — without needing networking jargon. Full technical details live in [PRD.md](PRD.md), [SECURITY-CONTROLS.md](SECURITY-CONTROLS.md), and [SOP-NETWORK-OPERATIONS.md](SOP-NETWORK-OPERATIONS.md).

---

## 1. The Problem (In Plain English)
In many companies, office routers, switches, and firewalls are still configured by hand one device at a time. That creates three major business risks:
1. **Slow internet outages**: If the main internet line silently stops passing traffic, the office can stay offline for minutes while waiting for routers to notice.
2. **Human firewall mistakes**: One typo on a router can accidentally let guest Wi-Fi devices reach internal company servers.
3. **Hard-to-fix failures**: If a router loses its settings, rebuilding it manually under pressure takes too long and introduces new errors.

## 2. What This Project Delivers
**Company Network as Code** builds a complete two-office corporate network (Headquarters + Branch + two internet providers) controlled from **one central settings file**:
- **Sub-second automatic internet backup**: When the primary internet connection silently fails, the network automatically switches to the backup provider in **0.7 seconds** (compared to **170 seconds** without fast failure detection).
- **Private, encrypted office-to-office link**: HQ and the Branch communicate over an encrypted tunnel so internal traffic cannot be read on the public internet.
- **Strict zone separation (Zero-Trust)**: Staff, Servers, Guests, Voice, and Admin teams live on separate virtual networks. Guests get internet only and cannot even look up internal company server names.
- **Self-healing automation**: If someone accidentally wipes a firewall, one automated repair command restores every rule cleanly — verified by **79 automated checks** and live monitoring dashboards.

## 3. Real-Company Delivery Plan & Team Ownership
| Phase | Plain-English Goal | Owner | Deliverable / Proof |
| --- | --- | --- | --- |
| **1. Requirements** | Define office sites, network zones, uptime targets (< 1 s failover), and security boundaries. | IT / Network Lead | [PRD.md](PRD.md) |
| **2. Network Design & Trade-offs** | Design the topology, dual-ISP routing, firewall zones, and document design choices. | Network Architect | [docs/DESIGN.md](../DESIGN.md), [docs/adr/](../adr/) |
| **3. Automation & Security Gates** | Build the single settings file, config generator, Ansible auto-repair, and CI security scans. | Network Automation / DevSecOps | `data/addressing.yml`, `ansible/`, `.github/workflows/ci.yml` |
| **4. Lab Testing & Failover Drills** | Prove failover speed, encryption on the wire, and blocked guest/admin paths with recorded output. | Network QA / SecOps | `tests/`, `docs/evidence/` |
| **5. Operations & Recovery SOPs** | Write clear step-by-step guides for safe changes, key rotation, and emergency drift repair. | NOC / Network Operations | [SOP-NETWORK-OPERATIONS.md](SOP-NETWORK-OPERATIONS.md) |

## 4. Honest Status At-a-Glance
- **Proven & Running Today**: Real routing software, real Linux firewalls, real WireGuard encryption, 0.7 s failover drill, 79 automated tests, Ansible break/fix repair, live Prometheus/Grafana alerts, and automated CI security scans.
- **Lab Scope**: Runs as an 18-node virtual company network (digital twin) using private lab IP addresses rather than physical office hardware.
