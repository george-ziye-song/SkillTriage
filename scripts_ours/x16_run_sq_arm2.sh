#!/bin/bash
# Phase 16 SearchQA 复制臂:x16_run_sq_arm2.sh <arm: bseg|bstep> <seed> <opt_port> <tgt_port> <out_dir>
# repo_bseg(v2 补丁)+ SkillOpt searchqa 默认配置(40 步,selection = val 200 × k=1);optimizer 9B。bseg = seg_gate_m=3 + 参照重测(早停关);bstep = 逐步 + 参照重测。
set -e
ST=/remote-home/ziyesong/SkillTriage; ARM=$1; SEED=$2; OPT_PORT=$3; TGT_PORT=$4; OUT=$5
REPO=$ST/runs/x14/repo_bseg; PY=$ST/venv/bin/python
case $ARM in bseg) EXTRA="evaluation.seg_gate_m=3 evaluation.seg_early_stop_tasks=${SEG_T:-0} evaluation.ref_retest=1";; bstep) EXTRA="evaluation.seg_gate_m=0 evaluation.ref_retest=1";; *) echo "未知 arm $ARM"; exit 2;; esac
export no_proxy=127.0.0.1,localhost NO_PROXY=127.0.0.1,localhost QWEN_CHAT_API_KEY=dummy
export TARGET_QWEN_CHAT_BASE_URL=http://127.0.0.1:$TGT_PORT/v1 OPTIMIZER_QWEN_CHAT_BASE_URL=http://127.0.0.1:$OPT_PORT/v1 TARGET_QWEN_CHAT_TEMPERATURE=0.7
for p in $OPT_PORT $TGT_PORT; do W=0; until curl -s --noproxy '*' --max-time 3 http://127.0.0.1:$p/v1/models 2>/dev/null | grep -q Qwen; do sleep 30; W=$((W+1)); [ $W -gt 80 ] && { echo "server :$p 起服超时"; exit 4; }; done; echo "[$(date '+%m-%d %H:%M:%S')] server :$p 就绪"; done
OPTS="model.optimizer_backend=qwen_chat model.target_backend=qwen_chat model.optimizer=Qwen/Qwen3.5-9B model.target=Qwen/Qwen3.5-4B \
model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled model.optimizer_qwen_chat_thinking_mode=disabled \
env.split_mode=split_dir env.split_dir=$ST/runs/searchqa_split_official"
echo "[$(date '+%m-%d %H:%M:%S')] SearchQA 臂 $ARM seed=$SEED 开跑 -> $OUT [$EXTRA]"
$PY $REPO/scripts/train.py --config $REPO/configs/searchqa/default.yaml --cfg-options $OPTS train.seed=$SEED evaluation.eval_test=false optimizer.slow_update_samples=8 \
  env.skill_init=$REPO/skillopt/envs/searchqa/skills/initial.md env.out_root=$OUT $EXTRA
echo "[$(date '+%m-%d %H:%M:%S')] X16_ARM_DONE sq $ARM seed=$SEED"
