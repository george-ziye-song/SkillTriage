#!/bin/bash
# PC stage-2:嫌疑题 fresh k=24 加密(T=0.5,port 8000);init 侧跑 union,变体侧各跑自己的嫌疑集
set -u
source /remote-home/ziyesong/SkillTriage/scripts_ours/env.sh
cd $ST
export TARGET_QWEN_CHAT_BASE_URL=http://127.0.0.1:8000/v1
export TARGET_QWEN_CHAT_TEMPERATURE=0.5
CFG2=$SKILLOPT/configs/spreadsheetbench/default.yaml
BASEOPT="model.optimizer_backend=qwen_chat model.target_backend=qwen_chat model.optimizer=Qwen/Qwen3.5-9B model.target=Qwen/Qwen3.5-4B model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled model.optimizer_qwen_chat_thinking_mode=disabled env.data_root=$ST/downloads/datasets/SpreadsheetBench/spreadsheetbench_verified_400"
declare -A SK=( [init_conf]=$SKILLOPT/skillopt/envs/spreadsheetbench/skills/initial.md \
  [pc_del_1]=runs/pc/skills/pc_del_1.md [pc_del_2]=runs/pc/skills/pc_del_2.md \
  [pc_del_3]=runs/pc/skills/pc_del_3.md [pc_del_4]=runs/pc/skills/pc_del_4.md [pc_del_5]=runs/pc/skills/pc_del_5.md )
for st in init_conf pc_del_1 pc_del_2 pc_del_3 pc_del_4 pc_del_5; do
  N=$(venv/bin/python -c "import json;print(len(json.load(open('runs/pc32/minisplit_$st/test/items.json'))))")
  for k in $(seq 1 24); do
    OUT=$ST/runs/pc32/rerun/$st/k$k
    test -f $OUT/eval_summary.json && continue
    until curl -s --max-time 3 ${TARGET_QWEN_CHAT_BASE_URL%/v1}/v1/models >/dev/null 2>&1; do sleep 30; done
    $PY $SKILLOPT/scripts/eval_only.py --config $CFG2 --skill "${SK[$st]}" --split test \
      --cfg-options $BASEOPT env.split_dir=$ST/runs/pc32/minisplit_$st env.out_root=$OUT >> runs/logs/pc32_evals.log 2>&1
    M=$(wc -l < $OUT/results.jsonl 2>/dev/null || echo 0)
    F=$(grep -cE "llm-call-failed|task-timeout" $OUT/results.jsonl 2>/dev/null || true)
    { [ "$M" != "$N" ] || [ "${F:-0}" -gt 0 ]; } && { echo "[pc32] $st k$k invalid ($M/$N fails=$F), purge"; rm -rf $OUT; k=$((k-1)); continue; }
  done
  echo "[pc32] $st done"
done
echo "[pc32] ALL DONE"
