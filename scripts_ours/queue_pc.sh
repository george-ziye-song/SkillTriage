#!/bin/bash
# 阳性对照测量:5 个删除变体 × pc minisplit(44 题)× k=8,port 8000
# 用法: queue_pc.sh <temperature>
set -u
source /remote-home/ziyesong/SkillTriage/scripts_ours/env.sh
cd $ST
export RERUN_TARGET_URL=http://127.0.0.1:8000/v1
export RERUN_CFG=$SKILLOPT/configs/spreadsheetbench/default.yaml
export RERUN_OPTS="model.optimizer_backend=qwen_chat model.target_backend=qwen_chat model.optimizer=Qwen/Qwen3.5-9B model.target=Qwen/Qwen3.5-4B model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled model.optimizer_qwen_chat_thinking_mode=disabled env.split_dir=$ST/runs/pc/minisplit env.data_root=$ST/downloads/datasets/SpreadsheetBench/spreadsheetbench_verified_400"
export RERUN_EXPECT=44
export TARGET_QWEN_CHAT_TEMPERATURE=$1
for v in 1 2 3 4 5; do
  echo "[pc] variant $v (T=$1)"
  bash scripts_ours/rerun_k8.sh runs/pc/skills/pc_del_$v.md pc_del_$v
done
echo "[pc] ALL DONE"
