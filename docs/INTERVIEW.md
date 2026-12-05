# Interview questions this project lets you answer

Short answers in your own words, each with the file or evidence that proves it. Use the repo as props:
open the file while you talk. All numbers below come from `docs/evidence/`.

**1. Walk me through the project in one minute.**
A company with HQ, a branch and a simulated ISP, built as code: one YAML file (`data/addressing.yml`) holds
every address, Jinja2 renders router/switch configs from it (`scripts/render.py`), Containerlab runs 15
containers, Ansible applies and checks them, pytest proves it works (35 live tests), Prometheus/Grafana
watch it, GitHub Actions checks the code on every push. Diagram and evidence in `README.md`.

**2. How do VLANs and trunks work? Show me.**
A VLAN is a separate broadcast domain; a trunk carries many VLANs with 802.1Q tags; an access port carries one
untagged. `templates/switch-setup.sh.j2` (Linux bridge with VLAN filtering) and `bridge vlan show` output in
`docs/WALKTHROUGH.md` section 3.

**3. What is router-on-a-stick and what is its downside?**
One trunk to the router with a subinterface per VLAN as the gateway. Downside: all inter-VLAN traffic shares
one link and one device (a layer-3 switch avoids that). `templates/edge-setup.sh.j2` (`eth2.10` etc.).

**4. How do DHCP and DNS work here?**
dnsmasq on each edge: a DHCP range per VLAN plus a local zone (`srv.hq.lab`). `templates/dnsmasq.conf.j2`;
tests `test_dhcp_lease`, `test_dns_internal_name`.

**5. Explain NAT and prove it works.**
Source NAT rewrites 10.x to the site's public address. I proved it from the other side: tcpdump on the ISP
shows only `198.51.100.1`, never 10.x (`test_nat_source_is_public`, `docs/WALKTHROUGH.md` section 4).

**6. Why BGP between a company and an ISP, not OSPF?**
OSPF is for inside one organisation; BGP is between organisations and is about policy and scale. The
customer announces only its own block and accepts only a default route, which stops route leaks.
`templates/edge-frr.conf.j2` prefix-lists; ISP side `configs/isp-pe1/frr.conf`.

**7. How do you steer traffic with two ISPs?**
Outbound with local-preference (200 primary, 100 backup, only inside my AS); inbound with AS-path prepend on
the backup link so the world sees it as longer. `templates/edge-frr.conf.j2`, `docs/evidence/failover-drill.txt`.

**8. What happens when the primary link fails? Did you measure it?**
Yes: 450 pings every 0.2 s, primary uplink cut mid-run: 1 ping lost (about 0.2 s), traffic moved to
`isp-pe2`, the branch VPN stayed up, and the route moved back after restoring the link. Test:
`test_failover_to_backup_isp_and_back`.

**9. Why does return traffic need care with two uplinks?**
The ISP only routes back to my public /28, but the link subnets are not announced. If the router used the
interface address as source, replies would be lost. The route-map `SET-SRC` forces `198.51.100.1` as source
for BGP-learned routes on any uplink. (`edge-frr.conf.j2`)

**10. What is OSPF doing in a project that already has BGP?**
BGP is for the ISP boundary. OSPF area 0 runs only on the VPN tunnel so each site learns the other's VLANs
without static routes; `passive-interface default` keeps it off everything else.
`test_ospf_over_tunnel_full`, `test_branch_lan_learned_by_ospf`.

**11. Why WireGuard, and how do you handle keys?**
Small, fast, one interface per tunnel, no negotiation to debug. Keys are generated per lab run
(`scripts/lab.sh`), git-ignored, never committed. Proof of encryption: capture on the ISP shows only
UDP/51820 (`test_tunnel_traffic_is_encrypted_on_isp`).

**12. Describe your firewall policy and how you tested it.**
Default drop, stateful (`established,related`). Users reach Servers only on ping, TCP 53/80/443, UDP 53; guest
gets internet only; servers can't start connections inwards. Tests check an allowed port works and a
non-policy port on the *same open server* (8080) times out, and drop counters increase
(`docs/evidence/firewall-policy.txt`, `templates/edge-nftables.nft.j2`).

**13. Why is the firewall policy in the data file and not hand-written?**
So the policy is reviewable data, changes are one-line diffs, and both sites get consistent rules from the same
template. `policy:` in `data/addressing.yml`.

**14. What is infrastructure as code, concretely, here?**
Data (YAML) + templates (Jinja2) -> rendered configs committed in Git -> applied by Ansible -> verified by
tests. Rebuilding the whole network is `./scripts/lab.sh up`. `scripts/render.py`, `ansible/site.yml`.

**15. How do you detect and fix configuration drift?**
CI re-renders and fails if committed configs differ from the data (`render.py --check`). On a live network,
Ansible re-applies (nft atomic replace, FRR diff reload). Break-fix drill: wipe the firewall, 7 tests fail,
Ansible restores, all pass (`docs/evidence/break-fix-drill.txt`).

**16. How did you monitor it?**
A small exporter on every router (BGP session state, OSPF neighbors, interface up, WireGuard handshake age),
Prometheus scraping every 5 s, alert rules, Grafana dashboard provisioned from a JSON file in Git.
`monitoring/`, `docs/evidence/monitoring-state.txt`.

**17. Show me an alert that really fired.**
I shut the BGP session to the backup ISP: `BGPSessionDown` went pending, then firing after 10 s, then cleared
when I re-enabled it. `docs/evidence/monitoring-alert-drill.txt`. The rules are also unit-tested in CI with
promtool (`monitoring/alerts.test.yml`).

**18. What does CI check, and what can't it check?**
Addressing overlaps, rendered-config drift, YAML/shell lint, Ansible syntax, promtool config + alert tests,
offline pytest. It can't run the live network (needs Containerlab and the WireGuard kernel module), so the live
tests run on my lab host and their output is committed as evidence. `.github/workflows/ci.yml`.

**19. What would you change for production?**
Real hardware/NOS, BFD for sub-second failure detection (my failover relies on link-down; a silent failure waits
for the BGP hold timer), RPKI/max-prefix limits on BGP, secrets in a vault, a second core/HA edge pair, alert
routing through Alertmanager, config pushed over SSH/NETCONF instead of container exec, a real VoIP VLAN test.

**20. What was the hardest bug?**
Pick one from your notes, for example: the ISP could not route WireGuard replies back because the link
subnets aren't in BGP (fixed with the source address); or the Docker management default route beating the
BGP default; or a GitHub Actions workflow that silently ran zero jobs because of a YAML quoting error.
