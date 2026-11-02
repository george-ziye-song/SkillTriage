#!/bin/bash
# phase11 §三 进化臂:x3_run_arm.sh <arm: a9|b35> <optimizer_port> <target_port>
# 每条臂用自己那份 repo 副本(含 reflect 留痕补丁),上游 repo 不动。
set -e
ST=/remote-home/ziyesong/SkillTriage
ARM=$1; OPT_PORT=$2; TGT_PORT=$3
REPO=$ST/runs/x3/repo_$ARM
PY=$ST/venv/bin/python
OUT=$ST/runs/evolve_x3${ARM:0:1}
case $ARM in a9) OPTMODEL=Qwen/Qwen3.5-9B; OUT=$ST/runs/evolve_x3a;; b35) OPTMODEL=Qwen/Qwen3.5-35B-A3B; OUT=$ST/runs/evolve_x3b;; esac

export no_proxy=127.0.0.1,localhost NO_PROXY=127.0.0.1,localhost
export QWEN_CHAT_API_KEY=dummy
export TARGET_QWEN_CHAT_BASE_URL=http://127.0.0.1:$TGT_PORT/v1
export OPTIMIZER_QWEN_CHAT_BASE_URL=http://127.0.0.1:$OPT_PORT/v1
export SKILLTRIAGE_ANALYST_CRASH_LOG=$ST/runs/x3/analyst_crash_$ARM.jsonl

# server 健康等待(最多 40 分钟)
for p in $OPT_PORT $TGT_PORT; do
  W=0; until curl -s --noproxy '*' --max-time 3 http://127.0.0.1:$p/v1/models 2>/dev/null | grep -q Qwen; do
    sleep 30; W=$((W+1)); [ $W -gt 80 ] && { echo "server :$p 起服超时"; exit 3; }; done
  echo "server :$p 就绪"
done

OPTS="model.optimizer_backend=qwen_chat model.target_backend=qwen_chat \
model.optimizer=$OPTMODEL model.target=Qwen/Qwen3.5-4B \
model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled \
model.optimizer_qwen_chat_thinking_mode=disabled \
env.split_dir=$ST/runs/ssb_split_official \
env.data_root=$ST/downloads/datasets/SpreadsheetBench/spreadsheetbench_verified_400"

echo "[$(date +%H:%M:%S)] 臂 $ARM 开跑:optimizer=$OPTMODEL :$OPT_PORT, executor=4B :$TGT_PORT -> $OUT"
$PY $REPO/scripts/train.py --config $REPO/configs/spreadsheetbench/default.yaml \
  --cfg-options $OPTS \
  gradient.minibatch_size=2 train.num_epochs=6 train.seed=43 evaluation.eval_test=false \
  optimizer.slow_update_samples=8 env.exec_timeout=1800 \
  env.skill_init=$REPO/skillopt/envs/spreadsheetbench/skills/initial.md \
  env.out_root=$OUT
echo "[$(date +%H:%M:%S)] X3_ARM_${ARM}_DONE"
