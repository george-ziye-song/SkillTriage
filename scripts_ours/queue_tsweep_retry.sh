#!/bin/bash
# t03/t05 补跑(重试直到 8/8),port 8000
set -u
source /remote-home/ziyesong/SkillTriage/scripts_ours/env.sh
cd $ST
export RERUN_TARGET_URL=http://127.0.0.1:8000/v1
export RERUN_CFG=$SKILLOPT/configs/spreadsheetbench/default.yaml
export RERUN_OPTS="model.optimizer_backend=qwen_chat model.target_backend=qwen_chat model.optimizer=Qwen/Qwen3.5-9B model.target=Qwen/Qwen3.5-4B model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled model.optimizer_qwen_chat_thinking_mode=disabled env.split_dir=$ST/runs/ssb_split_official env.data_root=$ST/downloads/datasets/SpreadsheetBench/spreadsheetbench_verified_400"
export RERUN_EXPECT=280
done8() { test "$(ls runs/rerun/$1/k*/eval_summary.json 2>/dev/null | wc -l)" -ge 8; }
for arm in "0.3 ssb_init_t03" "0.5 ssb_init_t05"; do
  set -- $arm; T=$1; TAG=$2
  until done8 $TAG; do
    echo "[retry] $TAG (T=$T), have $(ls runs/rerun/$TAG/k*/eval_summary.json 2>/dev/null | wc -l)/8"
    TARGET_QWEN_CHAT_TEMPERATURE=$T bash scripts_ours/rerun_k8.sh downloads/repos/SkillOpt/skillopt/envs/spreadsheetbench/skills/initial.md $TAG || sleep 120
    sleep 30
  done
  echo "[retry] $TAG COMPLETE"
done
echo "[retry] ALL ARMS DONE"
