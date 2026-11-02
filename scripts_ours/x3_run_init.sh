#!/bin/bash
# phase11 §三 臂 C:新鲜 ssb_init(280 题 × k=8,T=0.7),给 ssb2#9 当时间匹配的 before
set -e
ST=/remote-home/ziyesong/SkillTriage
source $ST/scripts_ours/env.sh
SSBCFG=$SKILLOPT/configs/spreadsheetbench/default.yaml
SSB_OPTS="model.optimizer_backend=qwen_chat model.target_backend=qwen_chat \
model.optimizer=Qwen/Qwen3.5-9B model.target=Qwen/Qwen3.5-4B \
model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled model.optimizer_qwen_chat_thinking_mode=disabled \
env.split_dir=$ST/runs/ssb_split_official env.data_root=$ST/downloads/datasets/SpreadsheetBench/spreadsheetbench_verified_400"
export RERUN_CFG=$SSBCFG RERUN_OPTS="$SSB_OPTS" RERUN_EXPECT=280
export RERUN_TARGET_URL=http://127.0.0.1:8002/v1
echo "[$(date +%H:%M:%S)] 臂 C 开跑:新鲜 ssb_init -> runs/rerun/x3_init"
bash $ST/scripts_ours/rerun_k8.sh $SKILLOPT/skillopt/envs/spreadsheetbench/skills/initial.md x3_init
echo "[$(date +%H:%M:%S)] X3_INIT_DONE"
