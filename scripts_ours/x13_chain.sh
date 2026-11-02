#!/bin/bash
# Phase 13 §2.1+消融 自动链:等占卡 READY2(≥2 张)→ 把前两张登记进 INUSE(占卡循环不再碰)→ 跑 phase13_run_pandas.py
cd /remote-home/ziyesong/SkillTriage; D=runs/gpu_grab
echo "[$(date '+%m-%d %H:%M:%S')] 等占卡 READY2(≥2 张)…"
until [ -f $D/READY2 ]; do sleep 60; done
set -- $(cat $D/READY2); G1=$1; G2=$2
echo "$G1 $G2" > $D/INUSE
echo "[$(date '+%m-%d %H:%M:%S')] READY2:[$(cat $D/READY2)] → 用 GPU$G1(4B) GPU$G2(9B) 起跑;INUSE=[$(cat $D/INUSE)]"
venv/bin/python scripts_ours/phase13_run_pandas.py --gpus $G1 $G2 > runs/logs/x13_collect.log 2>&1
echo "[$(date '+%m-%d %H:%M:%S')] runner 退出 rc=$?;$(tail -1 runs/logs/x13_collect.log)"
nvidia-smi --query-gpu=index,memory.used --format=csv,noheader | grep -E "^($G1|$G2),"
echo "X13_CHAIN_EXIT"
