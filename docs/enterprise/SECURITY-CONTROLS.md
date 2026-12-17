# Network Security Architecture & Zero-Trust Control Matrix

| Field | Value |
| --- | --- |
| System | `pan-company-network` |
| Assessment Date | 2026-12-17 |
| Enforcement Layers | Edge Firewall (`nftables`), Routing Plane (`FRR`), WAN Crypto (`WireGuard`), DNS Split-Horizon (`dnsmasq`), CI Supply Chain (`pytest`, `bandit`, `trivy`) |

## 1. Zone-to-Zone Segmentation Matrix (`nftables` Default-Drop)
| Source Zone | Destination Zone | Policy | Permitted Traffic |
| --- | --- | --- | --- |
| Users VLAN (10) | Servers VLAN (20) | Restrictive Allow | ICMP echo, TCP 53/80/443, UDP 53 (data-driven in `data/addressing.yml`) |
| Servers VLAN (20) | Users VLAN (10) | **Deny (New)** | Only `established,related` return traffic (prevents lateral movement from compromised server) |
| Guest VLAN (30) | Internal VLANs (10/20/40/99) | **Deny All** | Blocked; internet egress only |
| Guest VLAN (30) | Internal DNS (`hq.lab`, `branch.lab`) | **Deny (NXDOMAIN)** | Served by isolated `dnsmasq-guest` instance with `no-hosts` / `no-resolv` |
| Management VLAN (99) | Servers VLAN (20) | Restrictive Allow | Admin ports TCP 22, 53, 80, 443 + WAN egress; all other internal lateral traffic dropped |
| Branch Users (`10.20.10.0/24`) | HQ Servers (`10.10.20.0/24`) | Restrictive Allow | Only over `wg0` tunnel on approved service ports |
| External WAN (ISP) | Edge Control Plane | Restrictive Allow | TCP 179 strictly from `$ISP_PEERS`; UDP 51820 strictly from peer public IP; ICMP echo rate-limited (`10/s`) before stateful rule |

## 2. Security Controls & Automated Verification
| Control Domain | Implementation | Automated Gate |
| --- | --- | --- |
| **BGP Edge Hardening** | Prefix lists announce only owned `/28` and accept only `0.0.0.0/0`; `maximum-prefix 5`; source-IP filtered TCP 179. | `tests/test_hygiene.py`, `tests/test_lab.py` |
| **WAN Confidentiality** | WireGuard tunnel between HQ and Branch; per-device `0600` keys mounted read-only; no key sharing. | `tests/test_hygiene.py`, WireGuard packet capture test |
| **Management Plane Isolation** | Prometheus, Alertmanager, Grafana bound to `127.0.0.1` only; router exporters listen strictly on management interface (never data-plane IPs); Grafana password generated dynamically (no hardcoded literals). | `tests/test_hygiene.py` (`test_published_ports_bind_to_localhost_only`, `test_grafana_password_comes_from_the_environment_with_no_default`) |
| **Supply Chain & CI Security** | Every container image digest-pinned (`@sha256:`), `apk` packages version-pinned, Python tools pinned (`==`), GitHub Actions pinned to 40-char SHAs, top-level `contents: read`, Bandit SAST + Trivy secret/misconfig + SARIF upload. | `tests/test_hygiene.py`, `.github/workflows/ci.yml` |
