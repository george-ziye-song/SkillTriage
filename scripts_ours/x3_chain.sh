#!/bin/bash
# 阶段1 完成后自动衔接阶段2。**带前置条件**:臂A 必须真的跑满 12 步才启动阶段2,
# 否则只报告不启动(避免在 stall 状态下把 GPU 交给下一阶段)。
cd /remote-home/ziyesong/SkillTriage
while true; do
  A=$(ls runs/evolve_x3a/steps/step_*/step_record.json 2>/dev/null|wc -l)
  C=$(ls runs/rerun/x3_init/k*/eval_summary.json 2>/dev/null|wc -l)
  D=$(ls runs/rerun/x3_cand9/k*/eval_summary.json 2>/dev/null|wc -l)
  if grep -q X3_ARM_a9_DONE runs/logs/x3_arm_a9.log 2>/dev/null \
     && grep -q X3_INIT_DONE runs/logs/x3_init.log 2>/dev/null \
     && grep -q X3_CAND9_DONE runs/logs/x3_cand9.log 2>/dev/null; then
    echo "[$(date +%H:%M:%S)] 阶段1 全部完成 A=$A C=$C D=$D"
    # phase12 占着 GPU6+7,臂B 的 35B 也要 GPU6+7 -> 必须等它跑完
    while [ -f runs/x4/running ] && ! grep -q X4_COLLECT_DONE runs/logs/x4_collect.log 2>/dev/null; do
      echo "[$(date +%H:%M:%S)] 等 phase12 让出 GPU6+7 …"; sleep 300
    done
    if [ "$A" -ge 12 ]; then
      echo "[$(date +%H:%M:%S)] 前置条件满足(12 步 + phase12 已让出 GPU),启动阶段2"
      bash scripts_ours/x3_stage2.sh
    else
      echo "[$(date +%H:%M:%S)] **不启动阶段2**:臂A 只有 $A/12 步"
    fi
    break
  fi
  if grep -q STALLED runs/logs/x3_monitor_s1.log 2>/dev/null; then
    echo "[$(date +%H:%M:%S)] 监视器报 STALLED,不自动衔接"; break
  fi
  sleep 300
done
