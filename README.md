# pan-company-network
Company network (HQ + Branch + simulated ISP) as code: Containerlab builds it, Ansible configures it, Git is the source of truth.
Design: docs/DESIGN.md. Addressing data: data/addressing.yml (check: `python3 scripts/check_addressing.py`, tests: `pytest tests`).
Status: step 2 done (ISP + HQ edge, BGP, NAT proven, see docs/evidence/step2.txt). Lab: `./scripts/lab.sh build|up|down` on the PC.
