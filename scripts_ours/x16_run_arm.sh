#!/bin/bash
# Phase 16 进化臂:x16_run_arm.sh <arm: bseg|b12|bstep> <seed> <optimizer_port> <target_port> <out_dir> [extra cfg...]
# 全部用 runs/x14/repo_bseg(v2 补丁):bseg = seg_gate_m=3 + 早停 8 题 + 参照重测;b12 = 逐步 gate + edit_budget 12 + 参照重测;bstep = 逐步 + 参照重测
set -e
ST=/remote-home/ziyesong/SkillTriage; ARM=$1; SEED=$2; OPT_PORT=$3; TGT_PORT=$4; OUT=$5; shift 5; EXTRA2="$*"
REPO=$ST/runs/x14/repo_bseg; PY=$ST/venv/bin/python; OPTMODEL=Qwen/Qwen3.5-35B-A3B
case $ARM in
  bseg)  EXTRA="evaluation.seg_gate_m=3 evaluation.seg_early_stop_tasks=${SEG_T:-8} evaluation.ref_retest=1";;
  b12)   EXTRA="evaluation.seg_gate_m=0 evaluation.ref_retest=1 optimizer.learning_rate=12";;
  bstep) EXTRA="evaluation.seg_gate_m=0 evaluation.ref_retest=1";;
  b12clean) EXTRA="evaluation.seg_gate_m=0 evaluation.ref_retest=0 optimizer.learning_rate=12";;
  b_noslow) EXTRA="evaluation.seg_gate_m=0 evaluation.ref_retest=0 optimizer.use_slow_update=false";;   # 10-17:原版 gate(k=1 参照缓存、budget 4、无记忆)但关 slow update —— E3 三臂的同条件基线   # Phase 17 §3.3:与 B 臂完全相同(k=1、参照缓存),只改 edit_budget=12
  *) echo "未知 arm $ARM"; exit 2;;
esac
export no_proxy=127.0.0.1,localhost NO_PROXY=127.0.0.1,localhost QWEN_CHAT_API_KEY=dummy
export TARGET_QWEN_CHAT_BASE_URL=http://127.0.0.1:$TGT_PORT/v1 OPTIMIZER_QWEN_CHAT_BASE_URL=http://127.0.0.1:$OPT_PORT/v1
export SKILLTRIAGE_ANALYST_CRASH_LOG=$OUT/analyst_crash.jsonl
bash $ST/scripts_ours/dataset_gate.sh || { echo "数据集门未过"; exit 3; }
for p in $OPT_PORT $TGT_PORT; do W=0; until curl -s --noproxy '*' --max-time 3 http://127.0.0.1:$p/v1/models 2>/dev/null | grep -q Qwen; do sleep 30; W=$((W+1)); [ $W -gt 80 ] && { echo "server :$p 起服超时"; exit 4; }; done; echo "[$(date '+%m-%d %H:%M:%S')] server :$p 就绪"; done
OPTS="model.optimizer_backend=qwen_chat model.target_backend=qwen_chat model.optimizer=${OPTMODEL_OVERRIDE:-$OPTMODEL} model.target=Qwen/Qwen3.5-4B \
model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled model.optimizer_qwen_chat_thinking_mode=disabled \
env.split_dir=$ST/runs/ssb_split_official env.data_root=$ST/downloads/datasets/SpreadsheetBench/spreadsheetbench_verified_400"
echo "[$(date '+%m-%d %H:%M:%S')] 臂 $ARM seed=$SEED 开跑:optimizer=${OPTMODEL_OVERRIDE:-$OPTMODEL} :$OPT_PORT, executor=4B :$TGT_PORT -> $OUT  [$EXTRA $EXTRA2]"
$PY $REPO/scripts/train.py --config $REPO/configs/spreadsheetbench/default.yaml --cfg-options $OPTS \
  gradient.minibatch_size=2 train.num_epochs=${NUM_EPOCHS:-6} train.seed=$SEED evaluation.eval_test=false \
  optimizer.slow_update_samples=8 env.exec_timeout=1800 env.skill_init=$REPO/skillopt/envs/spreadsheetbench/skills/initial.md env.out_root=$OUT $EXTRA $EXTRA2
bash $ST/scripts_ours/check_dataset_pristine.sh || echo "**跑完复核:数据集不 pristine**"
echo "[$(date '+%m-%d %H:%M:%S')] X16_ARM_DONE $ARM seed=$SEED"
