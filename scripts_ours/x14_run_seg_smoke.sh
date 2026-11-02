#!/bin/bash
# seg-gate 烟测:x14_run_seg_smoke.sh <opt_port> <tgt_port> <out_dir> [seg_gate_m(默认 3)]
# 与 x14_run_arm.sh bseg 一致,只改:sel_env_num=8(selection 40→8 题,快)、num_epochs=2(4 步 = 1 整段 + 段 2 首步)、seed 43。
# 自测三项(spec §七):① seg_gate_m=0 时字段集合与上游一致(另跑 1 步);② 盲收两步 action、段末 6 个 results.jsonl 各 8 行、decision.json 的 d 与手算一致、回滚后 skills/skill_v0003 == 段起点;③ 预算计数。
set -e
ST=/remote-home/ziyesong/SkillTriage; OPT_PORT=$1; TGT_PORT=$2; OUT=$3; M=${4:-3}
REPO=$ST/runs/x14/repo_bseg; PY=$ST/venv/bin/python
export no_proxy=127.0.0.1,localhost NO_PROXY=127.0.0.1,localhost QWEN_CHAT_API_KEY=dummy
export TARGET_QWEN_CHAT_BASE_URL=http://127.0.0.1:$TGT_PORT/v1 OPTIMIZER_QWEN_CHAT_BASE_URL=http://127.0.0.1:$OPT_PORT/v1
export SKILLTRIAGE_ANALYST_CRASH_LOG=$OUT/analyst_crash.jsonl
bash $ST/scripts_ours/dataset_gate.sh || exit 3
for p in $OPT_PORT $TGT_PORT; do W=0; until curl -s --noproxy '*' --max-time 3 http://127.0.0.1:$p/v1/models 2>/dev/null | grep -q Qwen; do sleep 30; W=$((W+1)); [ $W -gt 80 ] && exit 4; done; done
OPTS="model.optimizer_backend=qwen_chat model.target_backend=qwen_chat model.optimizer=Qwen/Qwen3.5-35B-A3B model.target=Qwen/Qwen3.5-4B \
model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled model.optimizer_qwen_chat_thinking_mode=disabled \
env.split_dir=$ST/runs/ssb_split_official env.data_root=$ST/downloads/datasets/SpreadsheetBench/spreadsheetbench_verified_400"
echo "[$(date '+%m-%d %H:%M:%S')] seg 烟测开跑 m=$M -> $OUT"
$PY $REPO/scripts/train.py --config $REPO/configs/spreadsheetbench/default.yaml --cfg-options $OPTS \
  gradient.minibatch_size=2 train.num_epochs=2 train.seed=43 evaluation.eval_test=false evaluation.sel_env_num=8 \
  optimizer.slow_update_samples=8 env.exec_timeout=1800 env.skill_init=$REPO/skillopt/envs/spreadsheetbench/skills/initial.md \
  env.out_root=$OUT evaluation.seg_gate_m=$M
bash $ST/scripts_ours/check_dataset_pristine.sh
echo "[$(date '+%m-%d %H:%M:%S')] X14_SEG_SMOKE_DONE m=$M"
