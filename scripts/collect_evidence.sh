#!/usr/bin/env bash
# Regenerate every file in docs/evidence/ from a fresh deploy. Run on the lab host from the repo root:
#   bash scripts/collect_evidence.sh        (takes about 15 minutes)
# Any failing step stops the run with its name; nothing is reported as DONE unless every step passed.
set -euo pipefail
cd "$(dirname "$0")/.."
E=docs/evidence
export DOCKER_CONFIG=${DOCKER_CONFIG:-/tmp/dcfg}
STEP=start
trap 'echo "collect_evidence.sh FAILED at step: $STEP (exit $?)" >&2' ERR

# Host name and checkout path are taken from this machine at run time, never written into the repo.
HOST=$(hostname)
scrub() { sed -i "s#$PWD#<repo>#g; s#$HOST#lab-host#g; s#${VIRTUAL_ENV:-/nonexistent-venv}#<venv>#g" "$E"/*.txt; }

run() {  # run <step name> <output file> <command...>: output goes to the evidence file, a failure names the step
  STEP=$1; local out=$2; shift 2
  echo "== $STEP"
  "$@" > "$out" 2>&1 || { echo "step '$STEP' failed, last lines of $out:" >&2; tail -20 "$out" >&2; return 1; }
}

STEP="scrub old evidence"; scrub     # old evidence must be clean before the hygiene test runs
run "validate (fresh deploy + pytest)" $E/lab-validation.txt bash scripts/validate.sh
sleep 20
run "BFD drill with BFD"    $E/bfd-drill.txt              bash scripts/drill_bfd.sh bfd
run "BFD drill without BFD" $E/bfd-drill-without-bfd.txt  bash scripts/drill_bfd.sh nobfd
sleep 20
run "failover drill"        $E/failover-drill.txt         bash scripts/drill_failover.sh
sleep 20
run "alert drill"           $E/monitoring-alert-drill.txt bash scripts/drill_alert.sh
run "firewall policy"       $E/firewall-policy.txt        bash scripts/show_firewall.sh
run "walkthrough outputs"   $E/walkthrough-outputs.txt    bash scripts/walkthrough_outputs.sh
run "monitoring state"      $E/monitoring-state.txt       bash scripts/monitoring_state.sh
run "promtool"              $E/promtool.txt               bash scripts/promtool.sh
run "ansible idempotency"   $E/ansible-run.txt            bash scripts/ansible_evidence.sh
export LAB_REQUIRED=1
run "break/fix drill"       $E/break-fix-drill.txt        bash scripts/break_fix_drill.sh
STEP="dashboard screenshot"; bash scripts/screenshot_dashboard.sh > /dev/null
STEP="walkthrough sync"; python3 scripts/sync_walkthrough.py
STEP="final scrub"; scrub            # no personal host names or paths in the published evidence
echo DONE
