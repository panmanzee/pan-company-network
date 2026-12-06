# ADR 1: FRR and Linux instead of a vendor NOS

**Status:** accepted

## Context
The lab needs routers that speak BGP and OSPF, a stateful firewall, NAT and a VPN. It has to run on one 12 GB
machine and be cheap to start, stop and reproduce. The first design used an SR Linux core switch.

## Decision
Routers are Linux containers (image `pan-frr`) running FRR for routing and nftables for filtering and NAT. The core
layer is dropped: access switches are Linux bridges with VLAN filtering and the edge routes between VLANs
(router-on-a-stick). Hosts are Alpine and BusyBox containers.

## Consequences
- Starts in about a minute and uses 1-2 GB RAM; configs are plain text and diff well.
- The kernel really forwards, filters and encrypts the packets, so `tcpdump` shows what a wire would show.
- FRR's CLI is close to IOS, but vendor-specific features (and vendor config syntax) are not exercised.
- There is no separate core layer, so the edge is a single point of failure at each site.
