#!/usr/bin/env bash
# Regenerate every file in docs/evidence/ from a fresh deploy. Run on the lab host from the repo root:
#   bash scripts/collect_evidence.sh        (takes about 15 minutes)
set -uo pipefail
cd "$(dirname "$0")/.."
E=docs/evidence
export DOCKER_CONFIG=${DOCKER_CONFIG:-/tmp/dcfg}
SCRUB="s#/root/net/pan-company-network#<repo>#g; s#/root/net/#<repo>/#g; s/DESKTOP-KMA4SKU/lab-host/g"
sed -i "$SCRUB" $E/*.txt   # old evidence must be clean before the hygiene test runs
bash scripts/validate.sh > $E/lab-validation.txt 2>&1 || { echo "validate.sh FAILED"; tail -30 $E/lab-validation.txt; exit 1; }
sleep 20
bash scripts/drill_bfd.sh bfd > $E/bfd-drill.txt 2>&1
bash scripts/drill_bfd.sh nobfd > $E/bfd-drill-without-bfd.txt 2>&1
sleep 20
bash scripts/drill_failover.sh > $E/failover-drill.txt 2>&1
sleep 20
bash scripts/drill_alert.sh > $E/monitoring-alert-drill.txt 2>&1
bash scripts/show_firewall.sh > $E/firewall-policy.txt 2>&1
bash scripts/walkthrough_outputs.sh > $E/walkthrough-outputs.txt 2>&1
bash scripts/monitoring_state.sh > $E/monitoring-state.txt 2>&1
bash scripts/promtool.sh > $E/promtool.txt 2>&1
bash scripts/ansible_evidence.sh > $E/ansible-run.txt 2>&1
LAB_REQUIRED=1 bash scripts/break_fix_drill.sh > $E/break-fix-drill.txt 2>&1
bash scripts/screenshot_dashboard.sh > /dev/null 2>&1
# no personal host names or paths in the published evidence
sed -i "$SCRUB" $E/*.txt
echo DONE
