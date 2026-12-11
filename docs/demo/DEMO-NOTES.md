# Demo recording notes

Recorded 2026-12-10 in WSL2 Ubuntu (Docker 29, containerlab) with `vhs` from [failover.tape](failover.tape). Nothing is staged: the tape starts the real lab, runs the scripts in this folder, and tears the lab down.

## Steps

1. `./scripts/lab.sh up`, then [wait_converged.sh](wait_converged.sh) waits for OSPF/BGP/BFD and the default route.
2. Left pane: `ping -i 0.2` from `br-pc1` (branch) to the HQ server `10.10.20.10` over the WireGuard tunnel, logged with `tmux pipe-pane`.
3. Right pane: [bfd_cut.sh](bfd_cut.sh) adds an nftables drop on `isp-pe1 eth1`. The link stays UP, so only BFD can notice.
4. [bfd_restore.sh](bfd_restore.sh) removes the drop and waits for the primary route to return.
5. [ping_summary.py](ping_summary.py) counts the missing sequence numbers in the ping log.
6. `./scripts/lab.sh down`.

## Numbers from this run

| What | Value |
| --- | --- |
| BFD failover (drop -> default route via 192.0.2.13) | 0.83 s |
| Primary restored after removing the drop | 1.43 s |
| Lost pings | 5 of 67 (seq 18-22, about 1.0 s at 0.2 s interval) |

The README's 0.7 s figure comes from `scripts/drill_bfd.sh`; this recording measured 0.83 s with its own timer, so the two differ slightly.

## Files

- `failover.gif`: 1200x720, 30.7 s, 0.99 MB. `failover.mp4`: same frames, 0.78 MB.
