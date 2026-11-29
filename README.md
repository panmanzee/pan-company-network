# pan-company-network
Company network (HQ + Branch + simulated ISP) as code: Containerlab builds it, Ansible configures it, Git is the source of truth.
Design: docs/DESIGN.md. Addressing data: data/addressing.yml (check: `python3 scripts/check_addressing.py`, tests: `pytest tests`).
Status: step 1 done (skeleton + addressing). Nothing deployed yet.
