#!/bin/bash
# verification §八 5:去衰减上限。LiveMath 链状态(init + 各链 accept 态)与全部 36 个候选,在 selection 集(valid_seen,17 题)重测 k=8。
# 用法:phase14_deatten.sh <target_port>   (需一个 4B server)
set -e
ST=/remote-home/ziyesong/SkillTriage; PORT=$1
source $ST/scripts_ours/env.sh
export TARGET_QWEN_CHAT_BASE_URL=http://127.0.0.1:$PORT/v1 TARGET_QWEN_CHAT_TEMPERATURE=0.7
run_tag(){ # <tag> <skill>
  TAG=$1; SKILL=$2
  for k in 1 2 3 4 5 6 7 8; do
    OUT=$ST/runs/rerun_sel/$TAG/k$k; test -f $OUT/eval_summary.json && continue
    $PY $SKILLOPT/scripts/eval_only.py --config $CFG --skill "$SKILL" --split valid_seen --cfg-options $COMMON_OPTS env.out_root=$OUT > $ST/runs/logs/sel_${TAG}_k$k.log 2>&1 || true
    N=$(wc -l < $OUT/results.jsonl 2>/dev/null || echo 0); [ "$N" != "17" ] && { echo "  $TAG k$k 行数 $N,清掉"; rm -rf $OUT; }
  done
  echo "[$(date '+%H:%M:%S')] $TAG 完成 $(ls -d $OUT/../k* 2>/dev/null | wc -l)/8"
}
run_tag sel_init $ST/runs/evolve_r1/skills/skill_v0000.md
for r in r1 r2 r3; do
  for s in $(seq -f "%04g" 1 12); do
    f=$ST/runs/evolve_$r/steps/step_$s/candidate_skill.md; [ -f $f ] && run_tag sel_${r}_cand_$s $f
  done
done
echo "P14_DEATTEN_DONE"
