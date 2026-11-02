#!/bin/bash
# GPU4(:8000) 一次性作业队列:5.0.5 的空skill k=8 → 0.5 的 SSB 温度扫描
set -u
source /remote-home/ziyesong/SkillTriage/scripts_ours/env.sh
export RERUN_TARGET_URL=http://127.0.0.1:8000/v1
cd $ST
echo "[queue] job1: LiveMath 空skill k=8"
bash scripts_ours/rerun_k8.sh runs/empty_skill.md noskill
echo "[queue] job2: SSB init T=0.3 k=8"
export RERUN_CFG=$SKILLOPT/configs/spreadsheetbench/default.yaml
export RERUN_OPTS="model.optimizer_backend=qwen_chat model.target_backend=qwen_chat model.optimizer=Qwen/Qwen3.5-9B model.target=Qwen/Qwen3.5-4B model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled model.optimizer_qwen_chat_thinking_mode=disabled env.split_dir=$ST/runs/ssb_split_official env.data_root=$ST/downloads/datasets/SpreadsheetBench/spreadsheetbench_verified_400"
export RERUN_EXPECT=280
TARGET_QWEN_CHAT_TEMPERATURE=0.3 bash scripts_ours/rerun_k8.sh downloads/repos/SkillOpt/skillopt/envs/spreadsheetbench/skills/initial.md ssb_init_t03
echo "[queue] job3: SSB init T=0.5 k=8"
TARGET_QWEN_CHAT_TEMPERATURE=0.5 bash scripts_ours/rerun_k8.sh downloads/repos/SkillOpt/skillopt/envs/spreadsheetbench/skills/initial.md ssb_init_t05
echo "[queue] ALL DONE"
