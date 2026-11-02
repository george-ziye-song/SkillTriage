#!/bin/bash
# base rate:Qwen3.5-4B + initial skill,test split(125 题),k=1
set -e
source /remote-home/ziyesong/SkillTriage/scripts_ours/env.sh
cd $ST
$PY $SKILLOPT/scripts/eval_only.py --config $CFG \
  --skill $SKILLOPT/skillopt/envs/livemathematicianbench/skills/initial.md \
  --split test \
  --cfg-options $COMMON_OPTS env.out_root=$ST/runs/base_rate_4b
