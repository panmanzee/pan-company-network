#!/usr/bin/env python3
"""Summarize lost sequence numbers from a live ping output log."""
import re, sys

text = open(sys.argv[1]).read()
seqs = [int(m.group(1)) for m in re.finditer(r"seq=(\d+)", text)]
if not seqs:
    print("No ping replies captured")
    sys.exit(1)

first, last = seqs[0], seqs[-1]
seen = set(seqs)
lost = [s for s in range(first, last + 1) if s not in seen]
runs, start = [], None
for s in range(first, last + 2):
    if s in lost and start is None:
        start = s
    elif s not in lost and start is not None:
        runs.append((start, s - 1))
        start = None

span = ", ".join(f"seq {a}..{b}" if a != b else f"seq {a}" for a, b in runs) or "none"
print(f"Measured loss: {len(lost)}/{last - first + 1} pings ({span}) = ~{len(lost) * 0.2:.1f}s outage")
