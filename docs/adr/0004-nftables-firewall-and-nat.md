# ADR 4: nftables for firewall and NAT

**Status:** accepted

## Context
The edge needs a stateful firewall, source NAT and per-zone policy, generated from data and applied atomically.

## Decision
One nftables ruleset per edge, rendered from a template, default drop on `input` and `forward`. Zones are VLANs:
users, servers, guest, mgmt. Allowed service ports between users and servers are data (`policy:`), not template text.
Control-plane access is narrow: BGP and BFD only from the ISP routers' addresses, WireGuard only from the other
site's public address, DNS over the tunnel only from the other edge. Traffic from the tunnel to the servers VLAN is
matched on the other site's users subnet. Rules that end in `drop` carry counters.

Three limits were added after review: ICMP from the ISP side is rate-limited (10/s, burst 20) so the edge cannot be
used as a ping sink; the management VLAN may reach only the servers (admin ports, `mgmt_to_servers` in the data) and
the internet, never the containerlab management network or the other VLANs; and the guest VLAN is served by a second
dnsmasq with no internal records, so guests cannot learn internal names (`srv.hq.lab` answers NXDOMAIN there).

## Consequences
- `nft -f` replaces the whole ruleset atomically, so Ansible re-applies it without a gap.
- Counters make drops measurable; a test generates blocked traffic and checks the counter increases.
- Stateful tracking means only the initiating direction needs a rule.
- Source-address filters are defence in depth, not authentication: a spoofed packet from the right address would pass.
  BGP is not TCP-MD5 protected (see Known limits in DESIGN.md).
