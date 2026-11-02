#!/bin/bash
# k=8 重跑:用法 rerun_k8.sh <skill.md 路径> <tag>
# 对 test split(125 题)独立跑 8 遍,输出 runs/rerun/<tag>/k1..k8/
set -e
source /remote-home/ziyesong/SkillTriage/scripts_ours/env.sh
SKILL=$1; TAG=$2
test -n "$RERUN_TARGET_URL" && export TARGET_QWEN_CHAT_BASE_URL=$RERUN_TARGET_URL
test -f "$SKILL" || { echo "skill file not found: $SKILL"; exit 1; }
cd $ST
for k in 1 2 3 4 5 6 7 8; do
  OUT=$ST/runs/rerun/$TAG/k$k
  test -f $OUT/eval_summary.json && { echo "skip k$k (done)"; continue; }   # 断点续跑
  # server 健康等待(最多 30 分钟)
  W=0; until curl -s --max-time 3 ${TARGET_QWEN_CHAT_BASE_URL%/v1}/v1/models >/dev/null 2>&1; do sleep 30; W=$((W+1)); [ $W -gt 60 ] && { echo "server unreachable, abort tag"; exit 3; }; done
  $PY $SKILLOPT/scripts/eval_only.py --config ${RERUN_CFG:-$CFG} --skill "$SKILL" --split test \
    --cfg-options ${RERUN_OPTS:-$COMMON_OPTS} env.out_root=$OUT > $ST/runs/logs/rerun_${TAG}_k$k.log 2>&1
  N=$(wc -l < $OUT/results.jsonl 2>/dev/null || echo 0)
  if [ "$N" != "${RERUN_EXPECT:-125}" ]; then echo "integrity fail k$k ($N lines), purging"; rm -rf $OUT; continue; fi
  FAILN=$(grep -cE "llm-call-failed|task-timeout" $OUT/results.jsonl || true)
  if [ "${FAILN:-0}" -gt $(( ${RERUN_EXPECT:-125} / 20 )) ]; then echo "validity fail k$k (infra fails $FAILN), purging"; rm -rf $OUT; continue; fi
  echo "k$k done: $(grep -o '"hard": [0-9.]*' $OUT/eval_summary.json | head -1)"
done
