#!/bin/bash
# k32 链(两卡):TARGET 走轮询代理 :8143(→ 4B@5 :8141 + 4B@7 :8142),35B :8104;跑完停全部 server 与代理
cd /remote-home/ziyesong/SkillTriage; L=runs/logs/x17_k32_2gpu.log; OUT=$PWD/runs/x14/evolve_E3_bstep_k3244
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*" >> $L; }; log "臂直连两台 4B(进程内轮询 8141/8142,不经代理)"
TARGET_URLS_OVERRIDE=http://127.0.0.1:8141/v1,http://127.0.0.1:8142/v1 TARGET_QWEN_CHAT_TIMEOUT_SECONDS=1200 bash scripts_ours/x17_run_arm_v3.sh ssb_bstep_k32 44 8104 8141 $OUT env.workers=48 >> runs/logs/x14_E3_bstep_k3244.log 2>&1; rc=$?; log "k32 链结束 rc=$rc 步数 $(ls $OUT/steps | wc -l)"
for p in $(ls /proc | grep -E '^[0-9]+$'); do [ "$p" = "$$" ] && continue; cl=$(tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null); case "$cl" in "/bin/bash -c "*) continue;; esac; case "$cl" in *"python -m vllm.entrypoints.openai.api_server "*"--port 81"[04][1-4]" "*|*"rr_proxy.py 8143"*) CH=""; for c in $(ls /proc | grep -E '^[0-9]+$'); do [ "$(awk '{print $4}' /proc/$c/stat 2>/dev/null)" = "$p" ] && CH="$CH $c"; done; kill -TERM $p $CH 2>/dev/null;; esac; done; sleep 20; log "X17_K32_DONE rc=$rc"
