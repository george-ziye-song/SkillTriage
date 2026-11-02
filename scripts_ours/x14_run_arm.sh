#!/bin/bash
# Phase 14 进化臂:x14_run_arm.sh <arm: a9|b35|bseg> <seed> <optimizer_port> <target_port> <out_dir>
# a9 → runs/x3/repo_a9(9B optimizer);b35 → runs/x3/repo_b35(35B);bseg → runs/x14/repo_bseg(35B + seg_gate_m=3)
set -e
ST=/remote-home/ziyesong/SkillTriage
ARM=$1; SEED=$2; OPT_PORT=$3; TGT_PORT=$4; OUT=$5
PY=$ST/venv/bin/python
case $ARM in
  a9)   REPO=$ST/runs/x3/repo_a9;   OPTMODEL=Qwen/Qwen3.5-9B;      EXTRA="";;
  b35)  REPO=$ST/runs/x3/repo_b35;  OPTMODEL=Qwen/Qwen3.5-35B-A3B; EXTRA="";;
  bseg) REPO=$ST/runs/x14/repo_bseg; OPTMODEL=Qwen/Qwen3.5-35B-A3B; EXTRA="evaluation.seg_gate_m=3";;
  *) echo "未知 arm $ARM"; exit 2;;
esac
export no_proxy=127.0.0.1,localhost NO_PROXY=127.0.0.1,localhost QWEN_CHAT_API_KEY=dummy
export TARGET_QWEN_CHAT_BASE_URL=http://127.0.0.1:$TGT_PORT/v1 OPTIMIZER_QWEN_CHAT_BASE_URL=http://127.0.0.1:$OPT_PORT/v1
export SKILLTRIAGE_ANALYST_CRASH_LOG=$OUT/analyst_crash.jsonl
bash $ST/scripts_ours/dataset_gate.sh || { echo "数据集门未过,拒绝开跑"; exit 3; }
for p in $OPT_PORT $TGT_PORT; do
  W=0; until curl -s --noproxy '*' --max-time 3 http://127.0.0.1:$p/v1/models 2>/dev/null | grep -q Qwen; do sleep 30; W=$((W+1)); [ $W -gt 80 ] && { echo "server :$p 起服超时"; exit 4; }; done
  echo "[$(date '+%m-%d %H:%M:%S')] server :$p 就绪"
done
OPTS="model.optimizer_backend=qwen_chat model.target_backend=qwen_chat model.optimizer=$OPTMODEL model.target=Qwen/Qwen3.5-4B \
model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled model.optimizer_qwen_chat_thinking_mode=disabled \
env.split_dir=$ST/runs/ssb_split_official env.data_root=$ST/downloads/datasets/SpreadsheetBench/spreadsheetbench_verified_400"
echo "[$(date '+%m-%d %H:%M:%S')] 臂 $ARM seed=$SEED 开跑:optimizer=$OPTMODEL :$OPT_PORT, executor=4B :$TGT_PORT -> $OUT $EXTRA"
$PY $REPO/scripts/train.py --config $REPO/configs/spreadsheetbench/default.yaml --cfg-options $OPTS \
  gradient.minibatch_size=2 train.num_epochs=6 train.seed=$SEED evaluation.eval_test=false \
  optimizer.slow_update_samples=8 env.exec_timeout=1800 \
  env.skill_init=$REPO/skillopt/envs/spreadsheetbench/skills/initial.md env.out_root=$OUT $EXTRA
bash $ST/scripts_ours/check_dataset_pristine.sh || echo "**跑完复核:数据集不 pristine**"
echo "[$(date '+%m-%d %H:%M:%S')] X14_ARM_DONE $ARM seed=$SEED"
