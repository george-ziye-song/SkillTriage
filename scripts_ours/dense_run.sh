#!/bin/bash
# 定向 k 加密:对 runs/dense/minisplit_<state> 里的任务,每个 state 补 16 次 fresh rollout(port 8003)
set -e
source /remote-home/ziyesong/SkillTriage/scripts_ours/env.sh
export TARGET_QWEN_CHAT_BASE_URL=http://127.0.0.1:8000/v1
cd $ST
for d in runs/dense/minisplit_*; do
  st=$(basename $d | sed 's/minisplit_//')
  case $st in
    init|init_r23) SKILL=$SKILLOPT/skillopt/envs/livemathematicianbench/skills/initial.md ;;
    cand_*) SKILL=$ST/runs/evolve_r1/steps/step_${st#cand_}/candidate_skill.md ;;
    r2_*) SKILL=$ST/runs/evolve_r2/steps/step_${st#r2_}/candidate_skill.md ;;
    r3_*) SKILL=$ST/runs/evolve_r3/steps/step_${st#r3_}/candidate_skill.md ;;
  esac
  for k in $(seq 1 16); do
    OUT=$ST/runs/dense/rerun/$st/k$k
    test -f $OUT/eval_summary.json && continue
    $PY $SKILLOPT/scripts/eval_only.py --config $CFG --skill "$SKILL" --split test \
      --cfg-options $COMMON_OPTS env.split_dir=$ST/runs/dense/minisplit_$st env.out_root=$OUT \
      >> /remote-home/ziyesong/SkillTriage/runs/logs/dense_evals.log 2>&1
  done
  echo "[dense] $st done (16x)"
done
echo "[dense] ALL DONE"
