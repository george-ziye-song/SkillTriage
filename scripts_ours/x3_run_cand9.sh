#!/bin/bash
# phase11 §三 臂D:把 ssb2#9 的 **after** 也今天重采一遍(280 题 × k=8,T=0.7),
# 与臂C的新鲜 ssb_init 时间匹配。directives 只说补 before,但 after 是 09-17 采的,
# 拿今天的 before 去配 5 天前的 after 比原来 3 天的间隔更糟 —— 必须两侧都新鲜。
set -e
ST=/remote-home/ziyesong/SkillTriage
source $ST/scripts_ours/env.sh
SSBCFG=$SKILLOPT/configs/spreadsheetbench/default.yaml
SSB_OPTS="model.optimizer_backend=qwen_chat model.target_backend=qwen_chat \
model.optimizer=Qwen/Qwen3.5-9B model.target=Qwen/Qwen3.5-4B \
model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled model.optimizer_qwen_chat_thinking_mode=disabled \
env.split_dir=$ST/runs/ssb_split_official env.data_root=$ST/downloads/datasets/SpreadsheetBench/spreadsheetbench_verified_400"
export RERUN_CFG=$SSBCFG RERUN_OPTS="$SSB_OPTS" RERUN_EXPECT=280
export RERUN_TARGET_URL=http://127.0.0.1:8003/v1
W=0; until curl -s --noproxy '*' --max-time 3 http://127.0.0.1:8003/v1/models 2>/dev/null | grep -q Qwen; do sleep 30; W=$((W+1)); [ $W -gt 80 ] && exit 3; done
echo "[$(date +%H:%M:%S)] 臂D 开跑:ssb2#9 的 after 重采 -> runs/rerun/x3_cand9"
bash $ST/scripts_ours/rerun_k8.sh $ST/runs/evolve_ssb2/steps/step_0009/candidate_skill.md x3_cand9
echo "[$(date +%H:%M:%S)] X3_CAND9_DONE"
