#!/bin/bash
# del_5 定案:init 与 pc_del_5 在全 44 题补到 k=32(已有 k=8,各加 24 fresh),port 8000,T=0.5
set -u
source /remote-home/ziyesong/SkillTriage/scripts_ours/env.sh
cd $ST
export TARGET_QWEN_CHAT_BASE_URL=http://127.0.0.1:8000/v1
export TARGET_QWEN_CHAT_TEMPERATURE=0.5
CFG2=$SKILLOPT/configs/spreadsheetbench/default.yaml
BASEOPT="model.optimizer_backend=qwen_chat model.target_backend=qwen_chat model.optimizer=Qwen/Qwen3.5-9B model.target=Qwen/Qwen3.5-4B model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled model.optimizer_qwen_chat_thinking_mode=disabled env.split_dir=$ST/runs/pc/minisplit env.data_root=$ST/downloads/datasets/SpreadsheetBench/spreadsheetbench_verified_400"
declare -A SK=( [init_full]=$SKILLOPT/skillopt/envs/spreadsheetbench/skills/initial.md [del5_full]=runs/pc/skills/pc_del_5.md )
for st in init_full del5_full; do
  while [ "$(ls runs/pcfinal/$st/k*/eval_summary.json 2>/dev/null | wc -l)" -lt 24 ]; do
    for k in $(seq 1 24); do
      OUT=$ST/runs/pcfinal/$st/k$k
      test -f $OUT/eval_summary.json && continue
      until curl -s --max-time 3 http://127.0.0.1:8000/v1/models >/dev/null 2>&1; do sleep 30; done
      $PY $SKILLOPT/scripts/eval_only.py --config $CFG2 --skill "${SK[$st]}" --split test \
        --cfg-options $BASEOPT env.out_root=$OUT >> runs/logs/pcfinal_evals.log 2>&1
      M=$(wc -l < $OUT/results.jsonl 2>/dev/null || echo 0)
      F=$(grep -cE "llm-call-failed|task-timeout" $OUT/results.jsonl 2>/dev/null || true)
      { [ "$M" != "44" ] || [ "${F:-0}" -gt 0 ]; } && { echo "[pcfinal] $st k$k invalid, purge"; rm -rf $OUT; }
    done
  done
  echo "[pcfinal] $st done"
done
echo "[pcfinal] ALL DONE"
