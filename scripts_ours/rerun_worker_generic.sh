#!/bin/bash
# 用法: rerun_worker_generic.sh <run_tag(如 r2)> <rerun_url>
set -u
source /remote-home/ziyesong/SkillTriage/scripts_ours/env.sh
RT=$1; export RERUN_TARGET_URL=$2
STEPS=$ST/runs/evolve_$RT/steps
while true; do
  did=0
  for d in $(ls -d $STEPS/step_* 2>/dev/null | sort); do
    s=$(basename $d | sed 's/step_//'); SKILL=$d/candidate_skill.md; TAG=${RT}_$s
    test -f "$SKILL" && test -f "$d/step_record.json" || continue
    if [ ! -f $ST/runs/rerun/$TAG/k8/eval_summary.json ]; then
      echo "[worker-$RT] rerunning $TAG"
      bash $ST/scripts_ours/rerun_k8.sh "$SKILL" "$TAG" && echo "[worker-$RT] $TAG DONE"; did=1
    fi
  done
  if ! pgrep -f "evolve_$RT" >/dev/null 2>&1; then
    pend=0
    for d in $(ls -d $STEPS/step_* 2>/dev/null); do s=$(basename $d | sed 's/step_//')
      test -f "$d/candidate_skill.md" && test -f "$d/step_record.json" && test ! -f $ST/runs/rerun/${RT}_$s/k8/eval_summary.json && pend=1; done
    [ "$pend" = "0" ] && { echo "[worker-$RT] all done -> exit"; break; }
  fi
  [ "$did" = "0" ] && sleep 30
done
