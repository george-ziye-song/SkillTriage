#!/bin/bash
# ssb2_0009 confirm:{54274,15671} × k=64 全新 × {parent9=skill_v0008, cand9=step_0009 candidate},T=0.5
# 用法:pc64b_run.sh <state:parent9|cand9> <port>
set -u
source /remote-home/ziyesong/SkillTriage/scripts_ours/env.sh
cd $ST
STATE=$1; PORT=$2
export TARGET_QWEN_CHAT_BASE_URL=http://127.0.0.1:$PORT/v1
export TARGET_QWEN_CHAT_TEMPERATURE=0.5
CFG2=$SKILLOPT/configs/spreadsheetbench/default.yaml
BASEOPT="model.optimizer_backend=qwen_chat model.target_backend=qwen_chat model.optimizer=Qwen/Qwen3.5-9B model.target=Qwen/Qwen3.5-4B model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled model.optimizer_qwen_chat_thinking_mode=disabled env.split_dir=$ST/runs/pc64/minisplit2 env.data_root=$ST/downloads/datasets/SpreadsheetBench/spreadsheetbench_verified_400"
if [ "$STATE" = parent9 ]; then SKILL=runs/evolve_ssb2/skills/skill_v0008.md
else SKILL=runs/evolve_ssb2/steps/step_0009/candidate_skill.md; fi
for k in $(seq 1 64); do
  OUT=$ST/runs/pc64/rerun/$STATE/k$k
  test -f $OUT/eval_summary.json && continue
  until curl -s --noproxy '*' --max-time 3 http://127.0.0.1:$PORT/v1/models >/dev/null 2>&1; do sleep 30; done
  $PY $SKILLOPT/scripts/eval_only.py --config $CFG2 --skill "$SKILL" --split test \
    --cfg-options $BASEOPT env.out_root=$OUT >> runs/logs/pc64_evals.log 2>&1
  M=$(wc -l < $OUT/results.jsonl 2>/dev/null || echo 0)
  F=$(grep -cE "llm-call-failed|task-timeout" $OUT/results.jsonl 2>/dev/null || true)
  { [ "$M" != "2" ] || [ "${F:-0}" -gt 0 ]; } && { echo "[pc64b] $STATE k$k invalid ($M/2 fails=$F), purge"; rm -rf $OUT; }
done
echo "[pc64b] $STATE DONE $(ls runs/pc64/rerun/$STATE/k*/eval_summary.json 2>/dev/null | wc -l)/64"
