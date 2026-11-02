#!/bin/bash
# k32 链(两卡,按 seed 参数化):4B@5 :8141 + 4B@7 :8142 进程内轮询,35B :8104;跑完只停 8104/8141/8142 三个 server。用法:x17_k32_run_seed.sh <seed>
cd /remote-home/ziyesong/SkillTriage; SEED=$1; L=runs/logs/x17_k32_2gpu_${SEED}.log; OUT=$PWD/runs/x14/evolve_E3_bstep_k32${SEED}
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*" >> $L; }; log "k32 seed=$SEED 开跑(臂直连两台 4B,进程内轮询 8141/8142)"
TARGET_URLS_OVERRIDE=http://127.0.0.1:8141/v1,http://127.0.0.1:8142/v1 TARGET_QWEN_CHAT_TIMEOUT_SECONDS=1200 bash scripts_ours/x17_run_arm_v3.sh ssb_bstep_k32 $SEED 8104 8141 $OUT env.workers=48 >> runs/logs/x14_E3_bstep_k32${SEED}.log 2>&1; rc=$?; log "k32 seed=$SEED 链结束 rc=$rc 步数 $(ls $OUT/steps 2>/dev/null | wc -l)"
for p in $(ls /proc | grep -E '^[0-9]+$'); do [ "$p" = "$$" ] && continue; cl=$(tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null); case "$cl" in "/bin/bash -c "*) continue;; esac
  case "$cl" in *"python -m vllm.entrypoints.openai.api_server "*"--port 8104 "*|*"python -m vllm.entrypoints.openai.api_server "*"--port 8141 "*|*"python -m vllm.entrypoints.openai.api_server "*"--port 8142 "*) CH=""; for c in $(ls /proc | grep -E '^[0-9]+$'); do [ "$(awk '{print $4}' /proc/$c/stat 2>/dev/null)" = "$p" ] && CH="$CH $c"; done; kill -TERM $p $CH 2>/dev/null;; esac; done
sleep 30; log "X17_K32_DONE seed=$SEED rc=$rc"
