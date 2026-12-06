# ADR 5: Dual ISP with local-preference, AS-path prepend and BFD

**Status:** accepted

## Context
HQ must keep working when one ISP link fails. The first version relied on the BGP session dropping when the link went
down. A failure that leaves the link up but passes no traffic (a gray failure) would wait for the BGP hold timer
(180 s by default).

## Decision
- Outbound: local-preference 200 on the primary ISP, 100 on the backup.
- Inbound: the backup session announces our prefix with AS-path prepend (`65010 65010 65010`).
- Every ISP session has BFD (profile `lab`: 300 ms interval, multiplier 3, so about 1 s detection); BGP is torn down as soon
  as BFD declares the peer dead. `timers connect 5` makes BGP retry quickly after recovery.
- BGP safety: only a default route is accepted; `maximum-prefix 5` on every session.

## Consequences
- Measured with `scripts/drill_bfd.sh`: default route on the backup ISP 0.8 s after the primary link starts dropping
  everything with BFD, 172 s without it (`docs/evidence/bfd-drill*.txt`).
- BFD adds control traffic (UDP 3784), so the firewall accepts it from the ISP routers.
- Aggressive timers can flap on a loaded or lossy link; 300 ms x 3 is a lab value, WAN links usually use larger ones.
- Only HQ is dual-homed; the branch has one uplink and the VPN depends on it.
