#!/bin/bash
# Phase 17 v3 臂(验证侧记忆 + racing 归因;repo runs/x17/repo_v3):x17_run_arm_v3.sh <arm> <seed> <opt_port> <tgt_port> <out_dir>
#   sq_bseg3  = SearchQA 段式 m=3 + 参照重测 + 记忆(10 段) + racing(k 4→8,上限 8;§3.2:SearchQA 失败率高,先 k_max=8)
#   sq_bstep3 = SearchQA 逐步 + 参照重测 + 记忆(10 段)
#   ssb_bseg3 / ssb_bstep3 = SSB 同上(记忆 6 段;racing 上限 16;35B optimizer)
#   smoke     = SearchQA 烟测:smoke split(train 80 → 2 步/epoch)、sel 8 题、2 epoch = 4 步、段式 + 记忆 + racing(k 2→4)
set -e
ST=/remote-home/ziyesong/SkillTriage; ARM=$1; SEED=$2; OPT_PORT=$3; TGT_PORT=$4; OUT=$5; shift 5; EXTRA2="$*"   # 第 6 个参数起:追加 cfg-options(如 env.workers=48)
REPO=$ST/runs/x17/repo_v3; PY=$ST/venv/bin/python
MEM="evaluation.verifier_memory=1 evaluation.ref_retest=1 evaluation.seg_early_stop_tasks=0"; SPLITDIR=$ST/runs/searchqa_split_official
case $ARM in
  sq_bseg3)  BENCH=sq;  EXTRA="$MEM evaluation.verifier_memory_segments=10 evaluation.seg_gate_m=3 evaluation.attr_race=1 evaluation.attr_k_start=4 evaluation.attr_k_max=8";;
  sq_bstep3) BENCH=sq;  EXTRA="$MEM evaluation.verifier_memory_segments=10 evaluation.seg_gate_m=0";;
  ssb_bseg3) BENCH=ssb; EXTRA="$MEM evaluation.verifier_memory_segments=6 evaluation.seg_gate_m=3 evaluation.attr_race=1 evaluation.attr_k_start=4 evaluation.attr_k_max=16 optimizer.use_slow_update=false";;
  ssb_bstep3) BENCH=ssb; EXTRA="$MEM evaluation.verifier_memory_segments=6 evaluation.seg_gate_m=0 optimizer.use_slow_update=false";;
  ssb_bstep_k2) BENCH=ssb; EXTRA="$MEM evaluation.verifier_memory_segments=6 evaluation.seg_gate_m=0 evaluation.gate_k=2 optimizer.use_slow_update=false";;   # E3:逐步两侧新鲜 k=2(与段式等预算)
  ssb_bstep_k4) BENCH=ssb; EXTRA="$MEM evaluation.verifier_memory_segments=6 evaluation.seg_gate_m=0 evaluation.gate_k=4 optimizer.use_slow_update=false";;   # E3:逐步两侧新鲜 k=4(不计成本上限)
  ssb_bstep_k32) BENCH=ssb; EXTRA="$MEM evaluation.verifier_memory_segments=6 evaluation.seg_gate_m=0 evaluation.gate_k=32 optimizer.use_slow_update=false";;   # 10-19 用户:验证集每题 32 次采样(两侧新鲜 k=32)
  smoke_k2)  BENCH=sq;  EXTRA="$MEM evaluation.verifier_memory_segments=10 evaluation.seg_gate_m=0 evaluation.gate_k=2 evaluation.sel_env_num=8 train.num_epochs=2 train.train_size=80"; SPLITDIR=$ST/runs/searchqa_split_smoke;;
  smoke)     BENCH=sq;  EXTRA="$MEM evaluation.verifier_memory_segments=10 evaluation.seg_gate_m=3 evaluation.attr_race=1 evaluation.attr_k_start=2 evaluation.attr_k_max=4 evaluation.sel_env_num=8 train.num_epochs=2 train.train_size=80"; SPLITDIR=$ST/runs/searchqa_split_smoke;;
  *) echo "未知 arm $ARM"; exit 2;;
esac
export no_proxy=127.0.0.1,localhost NO_PROXY=127.0.0.1,localhost QWEN_CHAT_API_KEY=dummy
export TARGET_QWEN_CHAT_BASE_URL=${TARGET_URLS_OVERRIDE:-http://127.0.0.1:$TGT_PORT/v1} OPTIMIZER_QWEN_CHAT_BASE_URL=http://127.0.0.1:$OPT_PORT/v1 TARGET_QWEN_CHAT_TEMPERATURE=0.7   # TARGET_URLS_OVERRIDE:逗号分隔多后端(进程内轮询)
export SKILLTRIAGE_ANALYST_CRASH_LOG=$OUT/analyst_crash.jsonl
EXTRA_PORTS=$(echo "${TARGET_URLS_OVERRIDE:-}" | grep -oE ':[0-9]+/' | tr -d ':/' | tr '\n' ' ')
for p in $OPT_PORT $TGT_PORT $EXTRA_PORTS; do W=0; until curl -s --noproxy '*' --max-time 3 http://127.0.0.1:$p/v1/models 2>/dev/null | grep -q Qwen; do sleep 30; W=$((W+1)); [ $W -gt 80 ] && { echo "server :$p 起服超时"; exit 4; }; done; echo "[$(date '+%m-%d %H:%M:%S')] server :$p 就绪"; done
if [ $BENCH = sq ]; then
  OPTMODEL=${OPTMODEL_OVERRIDE:-Qwen/Qwen3.5-9B}
  OPTS="model.optimizer_backend=qwen_chat model.target_backend=qwen_chat model.optimizer=$OPTMODEL model.target=Qwen/Qwen3.5-4B model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled model.optimizer_qwen_chat_thinking_mode=disabled env.split_mode=split_dir env.split_dir=$SPLITDIR"
  echo "[$(date '+%m-%d %H:%M:%S')] v3 臂 $ARM seed=$SEED 开跑 -> $OUT [$EXTRA]"
  $PY $REPO/scripts/train.py --config $REPO/configs/searchqa/default.yaml --cfg-options $OPTS train.seed=$SEED evaluation.eval_test=false optimizer.slow_update_samples=8 \
    env.skill_init=$REPO/skillopt/envs/searchqa/skills/initial.md env.out_root=$OUT $EXTRA $EXTRA2
else
  OPTMODEL=${OPTMODEL_OVERRIDE:-Qwen/Qwen3.5-35B-A3B}; bash $ST/scripts_ours/dataset_gate.sh || { echo "数据集门未过"; exit 3; }
  OPTS="model.optimizer_backend=qwen_chat model.target_backend=qwen_chat model.optimizer=$OPTMODEL model.target=Qwen/Qwen3.5-4B model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled model.optimizer_qwen_chat_thinking_mode=disabled env.split_dir=$ST/runs/ssb_split_official env.data_root=$ST/downloads/datasets/SpreadsheetBench/spreadsheetbench_verified_400"
  echo "[$(date '+%m-%d %H:%M:%S')] v3 臂 $ARM seed=$SEED 开跑 -> $OUT [$EXTRA]"
  $PY $REPO/scripts/train.py --config $REPO/configs/spreadsheetbench/default.yaml --cfg-options $OPTS gradient.minibatch_size=2 train.num_epochs=${NUM_EPOCHS:-6} train.seed=$SEED evaluation.eval_test=false \
    optimizer.slow_update_samples=8 env.exec_timeout=1800 env.skill_init=$REPO/skillopt/envs/spreadsheetbench/skills/initial.md env.out_root=$OUT $EXTRA $EXTRA2
  bash $ST/scripts_ours/check_dataset_pristine.sh || echo "**跑完复核:数据集不 pristine**"
fi
echo "[$(date '+%m-%d %H:%M:%S')] X17_ARM_DONE $ARM seed=$SEED"
