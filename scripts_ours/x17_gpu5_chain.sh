#!/bin/bash
# GPU 5 串行:等 gate_k 烟测完 → SkillCome-lite 烟测 → 真值 worker 乙(分片 1/2,开 caching;B12c 启动器到点会停它)
cd /remote-home/ziyesong/SkillTriage; L=runs/logs/x17_gpu5_chain.log
until grep -q "X17_SMOKE_K2_DONE\|起服报错\|起服超时" runs/logs/x17_smoke_k2.log 2>/dev/null; do sleep 60; done; echo "[$(date '+%m-%d %H:%M:%S')] smoke_k2 结束,起 smoke_sc" >> $L
bash scripts_ours/x17_smoke_sc.sh 5; echo "[$(date '+%m-%d %H:%M:%S')] smoke_sc 结束:$(tail -1 runs/logs/x17_smoke_sc.log)" >> $L
PREFIX_FLAG=--enable-prefix-caching bash scripts_ours/x17_truth_worker.sh 5 8111 1/2; echo "[$(date '+%m-%d %H:%M:%S')] worker 乙 退出" >> $L
