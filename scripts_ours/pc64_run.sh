#!/bin/bash
# §4.1 最强候选加密:5 题 × k=64 全新样本 × {init, pc_del_5},T=0.5
# 用法:pc64_run.sh <state:init|del5> <port>  (两个实例各占一个 4B 端口并行)
set -u
source /remote-home/ziyesong/SkillTriage/scripts_ours/env.sh
cd $ST
STATE=$1; PORT=$2
export TARGET_QWEN_CHAT_BASE_URL=http://127.0.0.1:$PORT/v1
export TARGET_QWEN_CHAT_TEMPERATURE=0.5
CFG2=$SKILLOPT/configs/spreadsheetbench/default.yaml
BASEOPT="model.optimizer_backend=qwen_chat model.target_backend=qwen_chat model.optimizer=Qwen/Qwen3.5-9B model.target=Qwen/Qwen3.5-4B model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled model.optimizer_qwen_chat_thinking_mode=disabled env.split_dir=$ST/runs/pc64/minisplit env.data_root=$ST/downloads/datasets/SpreadsheetBench/spreadsheetbench_verified_400"
if [ "$STATE" = init ]; then SKILL=$SKILLOPT/skillopt/envs/spreadsheetbench/skills/initial.md
else SKILL=runs/pc/skills/pc_del_5.md; fi
for k in $(seq 1 64); do
  OUT=$ST/runs/pc64/rerun/$STATE/k$k
  test -f $OUT/eval_summary.json && continue
  until curl -s --noproxy '*' --max-time 3 http://127.0.0.1:$PORT/v1/models >/dev/null 2>&1; do sleep 30; done
  $PY $SKILLOPT/scripts/eval_only.py --config $CFG2 --skill "$SKILL" --split test \
    --cfg-options $BASEOPT env.out_root=$OUT >> runs/logs/pc64_evals.log 2>&1
  M=$(wc -l < $OUT/results.jsonl 2>/dev/null || echo 0)
  F=$(grep -cE "llm-call-failed|task-timeout" $OUT/results.jsonl 2>/dev/null || true)
  { [ "$M" != "5" ] || [ "${F:-0}" -gt 0 ]; } && { echo "[pc64] $STATE k$k invalid ($M/5 fails=$F), purge"; rm -rf $OUT; }
done
echo "[pc64] $STATE DONE $(ls runs/pc64/rerun/$STATE/k*/eval_summary.json 2>/dev/null | wc -l)/64"
