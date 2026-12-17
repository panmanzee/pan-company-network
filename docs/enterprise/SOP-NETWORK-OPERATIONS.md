# Standard Operating Procedures (SOP): Network & Security Operations

| Field | Value |
| --- | --- |
| Document ID | SOP-PCN-001 |
| System | `pan-company-network` (HQ + Branch Enterprise Network) |
| Review Cadence | Quarterly or after any topology/firewall change |
| Audience | Network Engineers, SecOps, NOC / Operations |

---

## SOP-01: Standard Network Change Management (Config-as-Code)
**Trigger**: Adding a VLAN, updating an allowed firewall port, or changing BGP/OSPF parameters.

1. **Edit Source of Truth**: Modify `data/addressing.yml` (never hand-edit generated files under `configs/hq-*` or `configs/br-*`).
2. **Validate & Render Locally**:
   ```bash
   python3 scripts/check_addressing.py
   ./scripts/lab.sh render
   ```
3. **Run Offline Hygiene & Security Checks**:
   ```bash
   pytest -v tests/test_addressing.py tests/test_monitoring.py tests/test_hygiene.py
   bandit -r scripts monitoring -ll -q
   ```
4. **Open Pull Request**: Require green CI (`check` + `security` jobs) and peer review before merging.
5. **Apply & Verify**: On the lab host, run `ansible-playbook -i ansible/inventory.yml ansible/site.yml` followed by `LAB_REQUIRED=1 pytest -v tests`.

---

## SOP-02: ISP Failover & BFD Readiness Drill
**Trigger**: Quarterly resilience check or after any BGP/BFD template change.

1. Run the silent-failure BFD drill:
   ```bash
   bash scripts/drill_bfd.sh bfd
   ```
2. Verify default route moves from `isp-pe1` to `isp-pe2` in **< 1.0 second** and branch-to-HQ WireGuard traffic resumes automatically.
3. Verify Alertmanager delivers `BGPSessionDown` / `BFDSessionDown` notifications and clears them once the primary link is restored.

---

## SOP-03: WireGuard Site-to-Site Key Rotation
**Trigger**: Scheduled 90-day cryptographic rotation or suspected edge key compromise.

1. Rotate keys using the built-in script:
   ```bash
   ./scripts/lab.sh rekey
   ```
2. Confirm each edge mounts only its own private key and its peer's public key (`mode 0600`, read-only bind mount) and verify OSPF adjacency returns to `Full` over `wg0`.
3. Run `LAB_REQUIRED=1 pytest -v tests/test_lab.py -k "wireguard or ospf"` to prove encrypted transit and dynamic routing recovery.

---

## SOP-04: Emergency Firewall / Config Drift Recovery
**Trigger**: Alert fires, connectivity test fails, or unauthorized manual change is detected on `hq-edge` or `br-edge`.

1. **Confirm Drift**: Run `LAB_REQUIRED=1 pytest -v tests/test_lab.py` to isolate the failing control (e.g., firewall rule drop or routing loss).
2. **Repair Atomically**: Execute the idempotent Ansible playbook:
   ```bash
   ansible-playbook -i ansible/inventory.yml ansible/site.yml
   ```
   *(The playbook syntax-checks `nftables` before atomic reload and diff-reloads FRR without dropping healthy sessions.)*
3. **Verify Idempotency**: Re-run the playbook and confirm `changed=0` across all nodes, then re-run `pytest` to confirm 100% pass.

---

## SOP-05: CI Security Gate Failure Triage
**Trigger**: `security` job (`bandit` or `trivy`) fails on a PR.

1. Check GitHub Actions logs or **Security -> Code scanning** (SARIF).
2. For **secret findings**: revoke/rotate the credential immediately, purge it from the branch, and verify no secret literal exists in `lab/company.clab.yml` or tracked files.
3. For **Bandit SAST or Trivy misconfig findings**: fix the underlying code/template issue rather than bypassing the check.
