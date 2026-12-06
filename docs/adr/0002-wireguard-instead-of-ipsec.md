# ADR 2: WireGuard instead of IPsec for the site VPN

**Status:** accepted

## Context
HQ and branch need an encrypted site-to-site link across the ISP that carries a routing protocol.

## Decision
WireGuard (`wg0`, 10.255.0.0/30) between the edges' public addresses (UDP 51820). Each edge has its own private key and
the peer's public key; keys are created once into the git-ignored `lab/keys/` with mode 600 and each container mounts
only the two files it needs. The firewall accepts UDP 51820 only from the other site's public address.

## Consequences
- Configuration is a few lines per side and `wg0` behaves like a cable, so OSPF runs over it unchanged.
- No negotiation or certificate machinery to operate; rotation is `scripts/lab.sh rekey`.
- WireGuard needs the kernel module on the lab host. IPsec/IKEv2 interoperability with vendor gear is not exercised.
- Peers are static: dynamic or roaming peers would need more design.
