# ADR 3: OSPF over the tunnel

**Status:** accepted

## Context
Each site must learn the other site's LAN prefixes. Static routes work but have to be edited with every VLAN change.

## Decision
OSPF area 0 runs only on `wg0` (point-to-point network type; `passive-interface default`). The edges advertise their
VLAN subnets and the tunnel network. BGP is used only towards the ISPs.

## Consequences
- Adding a VLAN is one line of data; the other site learns it without a manual route.
- OSPF multicast over WireGuard needs `224.0.0.5/32` in the peer's allowed IPs; the firewall accepts OSPF on `wg0` only.
- If the tunnel is down, OSPF drops the remote routes and the `OSPFNeighborDown` alert fires.
- OSPF is unauthenticated here; the tunnel itself is the trust boundary.
