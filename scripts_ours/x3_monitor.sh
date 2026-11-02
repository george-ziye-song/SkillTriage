#!/bin/bash
# phase11 §三 监视器(v2)。
# **v1 的教训**:用日志 mtime 当心跳是错的 —— train.py 的 stdout 重定向后是缓冲的,
# 日志不涨 ≠ 没干活,于是误报 STALLED(实测当时臂A 正常地从 step1 走到 step2)。
# v2 改用**真实进度 + 进程 CPU 时间**:三者(步数/k数/CPU时间)只要有一个在涨就算活着。
cd /remote-home/ziyesong/SkillTriage
STAGE=$1
PREV=""; STILL=0; ITER=0
# 宽限期:三条臂启动后要先等 server 起服(可达数分钟),期间没有 train.py/eval_only 是正常的
cpusum(){ local s=0; for p in $(ps -o pid= -e|tr -d ' '); do
    cl=$(tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null)
    case "$cl" in *train.py*|*eval_only.py*) t=$(ps -o etimes= -p $p 2>/dev/null|tr -d ' ');
      c=$(awk '{print $14+$15}' /proc/$p/stat 2>/dev/null); s=$((s+${c:-0}));; esac; done; echo $s; }
while true; do
  TS=$(date +%H:%M:%S)
  A=$(ls runs/evolve_x3a/steps/step_*/step_record.json 2>/dev/null|wc -l)
  B=$(ls runs/evolve_x3b/steps/step_*/step_record.json 2>/dev/null|wc -l)
  C=$(ls runs/rerun/x3_init/k*/eval_summary.json 2>/dev/null|wc -l)
  D=$(ls runs/rerun/x3_cand9/k*/eval_summary.json 2>/dev/null|wc -l)
  CP=$(cpusum); NP=$(ps -o args= -e|grep -c "[t]rain.py\|[e]val_only.py")
  U=$(nvidia-smi --query-gpu=index,utilization.gpu --format=csv,noheader|grep -E "^(3|5|6|7),"|tr -d " %"|paste -sd,)
  CUR="$A|$B|$C|$D|$CP"
  echo "[$TS] A=$A/12 B=$B/12 C=$C/8 D=$D/8 | 进程 $NP | CPU累计 ${CP}jiffies | GPU $U"
  if [ "$STAGE" = "s1" ]; then
    grep -q X3_ARM_a9_DONE runs/logs/x3_arm_a9.log 2>/dev/null \
      && grep -q X3_INIT_DONE runs/logs/x3_init.log 2>/dev/null \
      && grep -q X3_CAND9_DONE runs/logs/x3_cand9.log 2>/dev/null \
      && { echo "[$TS] STAGE1_DONE"; break; }
  else
    grep -q X3_ARM_b35_DONE runs/logs/x3_arm_b35.log 2>/dev/null && { echo "[$TS] STAGE2_DONE"; break; }
  fi
  ITER=$((ITER+1))
  # 前 6 轮(=30 分钟)不做"无进程"判定,给起服留时间
  if [ "$NP" -eq 0 ] && [ "$ITER" -gt 6 ]; then echo "[$TS] STALLED: 无 train.py/eval_only 进程且无完成标记"; break; fi
  if [ "$CUR" = "$PREV" ]; then STILL=$((STILL+1)); else STILL=0; fi
  PREV="$CUR"
  # 连续 12 次(=60 分钟)进度与 CPU 时间都一动不动才算卡住
  if [ "$STILL" -ge 12 ]; then echo "[$TS] STALLED: 60 分钟内进度与 CPU 时间均无变化"; break; fi
  sleep 300
done
