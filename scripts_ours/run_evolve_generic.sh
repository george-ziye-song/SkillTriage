#!/bin/bash
# 用法: run_evolve_generic.sh <seed> <out_tag> <target_url>
set -e
source /remote-home/ziyesong/SkillTriage/scripts_ours/env.sh
SEED=$1; TAG=$2; export TARGET_QWEN_CHAT_BASE_URL=$3
cd $ST
$PY $SKILLOPT/scripts/train.py --config $CFG \
  --cfg-options $COMMON_OPTS train.num_epochs=12 train.seed=$SEED evaluation.eval_test=false \
  env.skill_init=$SKILLOPT/skillopt/envs/livemathematicianbench/skills/initial.md \
  env.out_root=$ST/runs/evolve_$TAG
