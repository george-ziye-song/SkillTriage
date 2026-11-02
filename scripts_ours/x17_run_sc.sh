#!/bin/bash
# E4 SkillCome-lite 臂(SearchQA,repo_sc,9B optimizer,原版 gate):x17_run_sc.sh <seed> <opt_port> <tgt_port> <out_dir> [smoke]
# 环境变量 CONTRAST_N(默认 8)= 每题轨迹数。smoke 模式:smoke split(train 80 → 2 步/epoch)、sel 8、2 epoch、CONTRAST_N 默认 4。
ST=/remote-home/ziyesong/SkillTriage; SEED=$1; OPT_PORT=$2; TGT_PORT=$3; OUT=$4; MODE=${5:-full}
REPO=$ST/runs/x17/repo_sc; PY=$ST/venv/bin/python; SPLITDIR=$ST/runs/searchqa_split_official; N=${CONTRAST_N:-8}; EXTRA=""
[ "$MODE" = smoke ] && { SPLITDIR=$ST/runs/searchqa_split_smoke; N=${CONTRAST_N:-4}; EXTRA="evaluation.sel_env_num=8 train.num_epochs=2 train.train_size=80"; }
export no_proxy=127.0.0.1,localhost NO_PROXY=127.0.0.1,localhost QWEN_CHAT_API_KEY=dummy
export TARGET_QWEN_CHAT_BASE_URL=http://127.0.0.1:$TGT_PORT/v1 OPTIMIZER_QWEN_CHAT_BASE_URL=http://127.0.0.1:$OPT_PORT/v1 TARGET_QWEN_CHAT_TEMPERATURE=0.7
for p in $OPT_PORT $TGT_PORT; do W=0; until curl -s --noproxy '*' --max-time 3 http://127.0.0.1:$p/v1/models 2>/dev/null | grep -q Qwen; do sleep 30; W=$((W+1)); [ $W -gt 80 ] && { echo "server :$p 起服超时"; exit 4; }; done; echo "[$(date '+%m-%d %H:%M:%S')] server :$p 就绪"; done
OPTS="model.optimizer_backend=qwen_chat model.target_backend=qwen_chat model.optimizer=Qwen/Qwen3.5-9B model.target=Qwen/Qwen3.5-4B model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled model.optimizer_qwen_chat_thinking_mode=disabled env.split_mode=split_dir env.split_dir=$SPLITDIR"
echo "[$(date '+%m-%d %H:%M:%S')] SkillCome-lite 臂 seed=$SEED contrast_samples=$N mode=$MODE -> $OUT"
$PY $REPO/scripts/train.py --config $REPO/configs/searchqa/default.yaml --cfg-options $OPTS train.seed=$SEED evaluation.eval_test=false optimizer.slow_update_samples=8 \
  env.skill_init=$REPO/skillopt/envs/searchqa/skills/initial.md env.out_root=$OUT gradient.contrast_samples=$N $EXTRA
echo "[$(date '+%m-%d %H:%M:%S')] X17_ARM_DONE sc seed=$SEED"
