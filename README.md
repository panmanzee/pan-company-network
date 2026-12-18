# pan-company-network

![Demo: branch to HQ ping while the primary WAN fails silently, BFD failover to the second ISP, then restore](docs/demo/failover.gif)

*Live run: continuous ping branch -> HQ over WireGuard, silent failure of the primary ISP link, BFD moves the default route to the second ISP in 0.83 s (5 of 67 pings lost), then the primary comes back ([MP4](docs/demo/failover.mp4), [how it was recorded](docs/demo/DEMO-NOTES.md)).*

A small company network (HQ + branch + a simulated ISP) built as code: one YAML file holds every
address, Python/Jinja2 renders the router and switch configs from it, Containerlab runs it, Ansible
applies and verifies it (idempotently), and pytest checks that the network actually works. Prometheus,
Alertmanager and Grafana watch it. GitHub Actions checks the data, rendered configs and alert rules on every push.

**New here?** Start with [docs/LEARN.md](docs/LEARN.md) (every concept in plain words, with the Packet Tracer / Cisco
equivalent and the file that implements it), then [docs/WALKTHROUGH.md](docs/WALKTHROUGH.md) (run it step by
step with the real expected output). [docs/DESIGN.md](docs/DESIGN.md) is the architecture;
[docs/adr/](docs/adr/) holds the design decisions (FRR, WireGuard, OSPF, nftables, dual ISP + BFD, monitoring).
For enterprise documentation, start with the plain-English [docs/enterprise/EXECUTIVE-BRIEF.md](docs/enterprise/EXECUTIVE-BRIEF.md), followed by [docs/enterprise/PRD.md](docs/enterprise/PRD.md), [docs/enterprise/SECURITY-CONTROLS.md](docs/enterprise/SECURITY-CONTROLS.md), and [docs/enterprise/SOP-NETWORK-OPERATIONS.md](docs/enterprise/SOP-NETWORK-OPERATIONS.md).

> **At a glance**
> - **0.7 s** failover to the backup ISP when a link stays up but silently drops traffic (BFD); the same failure takes **170 s** without it (BGP hold timer). Measured by `scripts/drill_bfd.sh`.
> - **75 test cases (55 test functions, parametrized), 0 skipped** in the recorded fresh deploy (52 cases against the live lab, 23 offline in CI), plus promtool unit tests for every alert rule. Four offline webhook tests were added after that run (79 cases now).
> - **Idempotent Ansible break/fix**: wipe the HQ firewall, tests fail, one playbook run repairs it (`changed=1` on the broken device), the next run reports `changed=0`.

![ci](https://github.com/panmanzee/pan-company-network/actions/workflows/ci.yml/badge.svg)
CI runs the data, render-drift, lint, promtool/amtool, Ansible syntax and offline unit checks; the live-lab tests run on the lab host only and are skipped in CI.

![Grafana dashboard of the running lab](docs/img/grafana-dashboard.png)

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
    prom --> am[alertmanager] --> wh[alert-webhook]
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
| Internet edge | eBGP to the ISP at each site; prefix lists: we announce only our public /28 and accept only a default route; `maximum-prefix 5` per session; TCP 179 accepted only from the ISP routers; ping from the ISP side is rate-limited (10/s) |
| Dual ISP (HQ) | Second uplink to `isp-pe2`: primary by local-pref 200, backup announced with AS-path prepend. Cutting the primary link lost 1 of 450 pings (0.2 s) and the route returned by itself |
| BFD | BFD (300 ms x 3) on every ISP BGP session. A silent failure (link up, traffic dropped) moves the default route to the backup ISP in 0.7 s; without BFD the same failure takes 170 s (BGP hold timer). `scripts/drill_bfd.sh` |
| NAT | nftables SNAT of each site's 10.x supernet to its public address (198.51.100.1 / .17) |
| LAN | Router-on-a-stick: VLAN subinterfaces on the edge; access switch = Linux bridge with VLAN filtering (trunk + access ports). HQ: Users 10, Servers 20, Guest 30, VoIP 40, Mgmt 99. Branch: Users 10, Guest 30, Mgmt 99 |
| DHCP / DNS | dnsmasq on each edge: DHCP for user/guest/voice VLANs; each site answers its own domain (`hq.lab`, `branch.lab`) and forwards the other site's domain over the tunnel, so the branch resolves `srv.hq.lab`. The guest VLAN is served by a second dnsmasq without internal records (`srv.hq.lab` -> NXDOMAIN). No internet DNS in the lab |
| Site-to-site | WireGuard between the edges' public addresses, accepted only from the peer address. Keys are created once into the git-ignored `lab/keys/` (mode 600), reused on later runs (`lab.sh rekey` rotates them); each edge mounts only its own private key and the peer's public key. OSPF area 0 over the tunnel learns the other site's VLANs |
| Firewall | nftables, default drop on input and forward: Users -> Servers only ping and TCP 53/80/443 + UDP 53 (ports are data in `policy:`), guest = internet only, servers cannot start connections to users, the management VLAN reaches only the servers (admin ports) and the internet, and the branch's users (source `10.20.10.0/24`) reach only the HQ servers over the tunnel, on those ports |
| Monitoring | Exporter on every router (listening on the management address only) -> Prometheus (5 s) -> alert rules (BGP down, BFD down, OSPF down, tunnel stale, interface down) unit-tested with promtool in CI -> Alertmanager -> webhook receiver container (proof of delivery in the log; Discord/Slack: see LEARN.md) -> Grafana dashboard provisioned from `monitoring/grafana/dashboards/lab.json`. Prometheus, Alertmanager and Grafana are published on `127.0.0.1` only |
| Config as code | `data/addressing.yml` -> `scripts/render.py` + `templates/` -> `configs/` (committed; CI fails if they drift) |
| Apply / drift fix | `ansible/site.yml` over the `community.docker.docker` connection with an inventory of the two edges and two switches: VLAN config, nft syntax check + atomic replace, FRR diff reload, dnsmasq restart only on change, BGP/BFD/OSPF health assertions. Idempotent: a second run reports `changed=0` |
| Tests | `tests/test_lab.py` (52 live checks: BGP, BFD, OSPF, DHCP, DNS across the tunnel, internet, NAT as seen by the ISP, tunnel traffic is WireGuard on the wire, firewall allowed/dropped ports and drop counters, Prometheus/Grafana up, alert delivered to the webhook, exporter not on data-plane addresses, guests cannot resolve internal names, WAN ping is rate-limited, the management VLAN reaches only the servers, cable-cut and BFD failover), `tests/test_addressing.py`, `tests/test_monitoring.py` (alert rules, dashboard and exporter agree on metric names) and `tests/test_hygiene.py` (localhost-only ports, key mounts, pinned CI and pinned images, firewall source filters, no personal paths in scripts or docs). Live tests fail, not skip, when `LAB_REQUIRED=1` |

## Evidence (real command output from the lab)

All files in `docs/evidence/` come from one fresh deploy (`bash scripts/collect_evidence.sh`).

- `lab-validation.txt` - fresh `lab.sh up`, then `pytest -v tests/`: **75 passed, 0 failed, 0 skipped** (52 live, run with the pinned `pytest` from `requirements.txt` in a virtualenv); plus BGP summary with both uplinks, BFD peers, OSPF neighbor Full over wg0, routing table, `wg show`, bridge VLAN table, firewall chain with counters.
- `bfd-drill.txt`, `bfd-drill-without-bfd.txt` - the link stays up but drops everything: failover after 0.7 s with BFD, 170 s without.
- `failover-drill.txt` - 450 pings while the primary ISP link is cut and restored: 1 lost, NAT address seen on the backup link.
- `monitoring-alert-drill.txt` - shut a BGP session: `BGPSessionDown` pending -> firing -> cleared, and the Alertmanager notifications received by the webhook receiver. `monitoring-state.txt`: exporter output, Prometheus targets, Alertmanager, Grafana dashboard + datasource health. `promtool.txt`: config/rule checks, alert unit tests, `amtool check-config`.
- `firewall-policy.txt` - allowed vs blocked ports from users, branch users and the management VLAN, guest DNS (NXDOMAIN for internal names), the WAN ping limit, drop counters.
- `ansible-run.txt` - two devices damaged on purpose, then two playbook runs: `changed=1` on each broken device, then `changed=0` everywhere. `break-fix-drill.txt` - wipe the HQ firewall, tests fail, Ansible repairs it, tests pass.
- `walkthrough-outputs.txt` - the commands shown in the walkthrough (`scripts/sync_walkthrough.py` copies them into `docs/WALKTHROUGH.md`, including the WireGuard capture on the ISP link).

## Run it

Needs Linux (tested on WSL2 Ubuntu), Docker, containerlab and the `wireguard` kernel module on the lab host.
The Python tools are pinned in `requirements.txt` (use a virtualenv).

```sh
python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
ansible-galaxy collection install -r ansible/requirements.yml
./scripts/lab.sh build     # FRR 10.7.1 image + nftables, tcpdump, wireguard-tools, dnsmasq
./scripts/lab.sh render    # after editing data/addressing.yml or templates/
./scripts/lab.sh up        # deploy (refuses if rendered configs are stale; creates WireGuard keys once)
LAB_REQUIRED=1 python3 -m pytest -v tests     # live tests fail instead of skipping if the lab is down
bash scripts/validate.sh                      # fresh deploy + full test run, non-zero exit on any failure
bash scripts/drill_failover.sh                # cut the primary ISP link, measure loss
bash scripts/drill_bfd.sh [bfd|nobfd]         # silent failure: time the failover with and without BFD
bash scripts/drill_alert.sh                   # shut a BGP session, watch the alert fire and reach the webhook
ansible-playbook -i ansible/inventory.yml ansible/site.yml   # re-apply configs to a running lab
./scripts/lab.sh down
```

Prometheus <http://127.0.0.1:9090>, Alertmanager <http://127.0.0.1:9093>, Grafana <http://127.0.0.1:3000>
(user `admin`; the password is `GRAFANA_ADMIN_PASSWORD` if set before `up`, otherwise a random one that `lab.sh up` generates and stores in `lab/secrets/grafana-admin-password`; `tests/test_hygiene.py` allows no password literal in the topology).

## Layout

```
data/addressing.yml   single source of truth (ASNs, links, uplinks, VLANs, public blocks, switch ports, firewall policy)
monitoring/           exporter, Prometheus + Alertmanager config, alert rules + promtool tests, webhook receiver, Grafana provisioning + dashboard JSON
templates/            Jinja2 templates for edge FRR/nftables/dnsmasq/setup and switches
scripts/render.py     renders templates -> configs/  (--check = drift check)
configs/              rendered company configs + hand-written ISP configs (the ISP is "not ours")
lab/company.clab.yml  containerlab topology (18 nodes)
ansible/              site.yml (apply + verify), inventory.yml, requirements.yml
tests/                data, monitoring and hygiene tests (CI) and live lab tests
docs/                 LEARN.md, WALKTHROUGH.md, DESIGN.md, adr/ (decisions), evidence/ (real outputs), img/
scripts/              lab.sh, validate.sh, drill_*.sh, collect_evidence.sh, promtool.sh, ...
```

## Limits and changes from the design

- **Core switch**: the design had an SR Linux core. To keep the lab light and fast I used Linux
  bridges with VLAN filtering as the switches and routed between VLANs on the edge
  (router-on-a-stick). There is no separate core layer (ADR 1).
- **DHCP/DNS** runs on the edge routers, not on a separate server. There is no recursive resolver in the lab.
- **Ansible** applies configs that `render.py` produced (they are bind-mounted into the containers); it does not
  template them itself. The switch step only adds VLANs, it does not remove extra ones. Host interface addresses come from DHCP / the topology file.
- **BGP authentication**: sessions are not password-protected (TCP-MD5 needs the secret inside the static ISP configs). They are limited by source address, `maximum-prefix` and prefix lists.
- **Monitoring** sits on the container management network (out-of-band), not on a server VLAN. Alertmanager delivers to an in-lab webhook; sending to a real chat needs a webhook secret (see `docs/LEARN.md`).
- **Failover**: the cable-cut case and the silent-failure case (BFD) are both tested. Only HQ is dual-homed.
- **Not done**: a VoIP host (the VLAN exists), GRE fallback (not needed because WireGuard worked in the WSL kernel), Terraform, image digests pinned (`pan-frr` and the base images use version tags).
- **Real vs simplified**: real routing software (FRR), real Linux kernel forwarding, firewall, NAT and WireGuard; packets are really captured on the wire. Simplified: the ISP is two routers, "the internet" is one web server, addresses are documentation/private ranges, Grafana allows anonymous read-only access (bound to localhost).
- Grafana has no built-in default password: `scripts/lab.sh up` uses `GRAFANA_ADMIN_PASSWORD` if set, otherwise it generates a random one once and keeps it in `lab/secrets/grafana-admin-password` (mode 600, git-ignored). Containerlab's `${VAR}` expansion has no required-variable check, so running `containerlab deploy` directly without the variable leaves Grafana with an empty password setting: use `lab.sh up`.
- All addresses are documentation/private ranges. This is a lab, not a production network.

## License

[MIT](LICENSE)
