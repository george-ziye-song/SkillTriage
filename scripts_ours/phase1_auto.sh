#!/bin/bash
# Phase1 自动 orchestrator:T 扫描分析 → 选 T → 点火阳性对照 → screening 分析。磁盘状态驱动,可重入。
set -u
echo $$ > /remote-home/ziyesong/SkillTriage/runs/phase1_auto.pid
ST=/remote-home/ziyesong/SkillTriage; cd $ST
PY=$ST/venv/bin/python
tagdone() { test "$(ls runs/rerun/$1/k*/eval_summary.json 2>/dev/null | wc -l)" -ge 8; }
log() { echo "[$(date '+%m-%d %H:%M')] $*"; }
while true; do
  # A) T 扫描三臂齐 → 决策
  if tagdone ssb_init && tagdone ssb_init_t03 && tagdone ssb_init_t05 && [ ! -f runs/analysis/t_sweep_decision.json ]; then
    log "T-sweep complete -> analyzing"; $PY scripts_ours/t_sweep_analysis.py > runs/logs/t_sweep.log 2>&1 || log "t_sweep FAILED"
  fi
  # B) 决策已出 → 点火 PC(一次)
  if [ -f runs/analysis/t_sweep_decision.json ] && [ ! -f runs/pc_fired ]; then
    T=$($PY -c "import json; print(json.load(open('runs/analysis/t_sweep_decision.json'))['chosen_T'])")
    log "firing positive control at T=$T"
    touch runs/pc_fired
    setsid nohup bash scripts_ours/queue_pc.sh $T > runs/logs/queue_pc.log 2>&1 < /dev/null &
  fi
  # C) PC 五变体齐 → screening 分析并退出
  if [ -f runs/pc_fired ]; then
    n=0; for v in 1 2 3 4 5; do tagdone pc_del_$v && n=$((n+1)); done
    if [ "$n" = "5" ] && [ ! -f runs/analysis/pc_screen.json ]; then
      log "PC screening complete -> analyzing"; $PY scripts_ours/pc_screen_analysis.py > runs/logs/pc_screen.log 2>&1 || log "pc_screen FAILED"
      log "PHASE1_AUTO DONE"; break
    fi
  fi
  sleep 120
done
