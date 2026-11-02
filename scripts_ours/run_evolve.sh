#!/bin/bash
# Phase 0 最小进化 run:12 epochs(每 epoch 1 step,LiveMath train=35<batch=40)≈ 12 个候选 edit
set -e
source /remote-home/ziyesong/SkillTriage/scripts_ours/env.sh
cd $ST
$PY $SKILLOPT/scripts/train.py --config $CFG \
  --cfg-options $COMMON_OPTS train.num_epochs=12 evaluation.eval_test=false env.skill_init=$SKILLOPT/skillopt/envs/livemathematicianbench/skills/initial.md env.out_root=$ST/runs/evolve_r1
