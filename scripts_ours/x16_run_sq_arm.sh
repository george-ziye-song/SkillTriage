#!/bin/bash
# SearchQA 进化臂(原版 gate):x16_run_sq_arm.sh <opt: 9b|35b> <seed> <opt_port> <tgt_port> <out_dir>;环境变量 EXTRA 追加 cfg-options(Phase 17:EXTRA='optimizer.learning_rate=12' = edit_budget 12)
# 代码 runs/repo_sandbox;SkillOpt searchqa 默认配置(train 400 / batch 40 → 10 步/epoch,num_epochs 4 → 40 步,minibatch 8,edit_budget 4,selection = val 200 × k=1)
set -e
ST=/remote-home/ziyesong/SkillTriage; OPT=$1; SEED=$2; OPT_PORT=$3; TGT_PORT=$4; OUT=$5
REPO=$ST/runs/repo_sandbox; PY=$ST/venv/bin/python
case $OPT in 9b) OPTMODEL=Qwen/Qwen3.5-9B;; 35b) OPTMODEL=Qwen/Qwen3.5-35B-A3B;; *) echo "未知 opt $OPT"; exit 2;; esac
export no_proxy=127.0.0.1,localhost NO_PROXY=127.0.0.1,localhost QWEN_CHAT_API_KEY=dummy
export TARGET_QWEN_CHAT_BASE_URL=http://127.0.0.1:$TGT_PORT/v1 OPTIMIZER_QWEN_CHAT_BASE_URL=http://127.0.0.1:$OPT_PORT/v1 TARGET_QWEN_CHAT_TEMPERATURE=0.7
for p in $OPT_PORT $TGT_PORT; do W=0; until curl -s --noproxy '*' --max-time 3 http://127.0.0.1:$p/v1/models 2>/dev/null | grep -q Qwen; do sleep 30; W=$((W+1)); [ $W -gt 80 ] && { echo "server :$p 起服超时"; exit 4; }; done; echo "[$(date '+%m-%d %H:%M:%S')] server :$p 就绪"; done
OPTS="model.optimizer_backend=qwen_chat model.target_backend=qwen_chat model.optimizer=$OPTMODEL model.target=Qwen/Qwen3.5-4B \
model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled model.optimizer_qwen_chat_thinking_mode=disabled \
env.split_mode=split_dir env.split_dir=$ST/runs/searchqa_split_official"
echo "[$(date '+%m-%d %H:%M:%S')] SearchQA 臂 opt=$OPTMODEL seed=$SEED 开跑 -> $OUT"
$PY $REPO/scripts/train.py --config $REPO/configs/searchqa/default.yaml --cfg-options $OPTS train.seed=$SEED evaluation.eval_test=false optimizer.slow_update_samples=8 \
  env.skill_init=$REPO/skillopt/envs/searchqa/skills/initial.md env.out_root=$OUT ${EXTRA:-}
echo "[$(date '+%m-%d %H:%M:%S')] X16_SQ_ARM_DONE opt=$OPT seed=$SEED"
