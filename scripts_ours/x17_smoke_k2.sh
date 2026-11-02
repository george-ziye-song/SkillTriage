#!/bin/bash
# v3.1 gate_k 烟测:单卡两台小 server(9B + 4B,各 0.45 显存、32k 上下文)跑 smoke_k2(SearchQA smoke split,4 步,逐步两侧新鲜 k=2 + 记忆)。用法:x17_smoke_k2.sh <gpu>
cd /remote-home/ziyesong/SkillTriage; GPU=$1; VPY=/remote-home/share/data116/ziyesong/miniconda3/envs/oprd_repro/bin/python; L=runs/logs/x17_smoke_k2.log; OUT=$PWD/runs/x17/evolve_SMOKEk2
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*" >> $L; }
bash scripts_ours/gpu_release.sh $GPU >/dev/null 2>&1; sleep 5; rm -rf $OUT
env -u http_proxy -u https_proxy CUDA_VISIBLE_DEVICES=$GPU setsid nohup $VPY -m vllm.entrypoints.openai.api_server --model /remote-home/ziyesong/models/Qwen3.5-4B --served-model-name Qwen/Qwen3.5-4B --host 127.0.0.1 --port 8131 --max-model-len 32768 --gpu-memory-utilization 0.42 > runs/logs/x17_smoke_k2_vllm_8131.log 2>&1 < /dev/null &
sleep 60
env -u http_proxy -u https_proxy CUDA_VISIBLE_DEVICES=$GPU setsid nohup $VPY -m vllm.entrypoints.openai.api_server --model /remote-home/ziyesong/models/Qwen3.5-9B --served-model-name Qwen/Qwen3.5-9B --host 127.0.0.1 --port 8130 --max-model-len 32768 --gpu-memory-utilization 0.45 > runs/logs/x17_smoke_k2_vllm_8130.log 2>&1 < /dev/null &
for p in 8131 8130; do W=0; until curl -s --noproxy '*' --max-time 3 http://127.0.0.1:$p/v1/models 2>/dev/null | grep -q Qwen; do sleep 15; W=$((W+1)); grep -q "raise ValueError\|WorkerProc failed" runs/logs/x17_smoke_k2_vllm_$p.log && { log ":$p 起服报错 $(grep -m1 'Error' runs/logs/x17_smoke_k2_vllm_$p.log | cut -c1-160)"; exit 4; }; [ $W -gt 60 ] && { log ":$p 起服超时"; exit 4; }; done; log ":$p 就绪"; done
bash scripts_ours/x17_run_arm_v3.sh smoke_k2 43 8130 8131 $OUT > runs/logs/x17_smoke_k2_arm.log 2>&1; rc=$?; log "烟测 arm rc=$rc"
for p in 8130 8131; do for q in $(ls /proc | grep -E '^[0-9]+$'); do [ "$q" = "$$" ] && continue; tr '\0' ' ' < /proc/$q/cmdline 2>/dev/null | grep -q "^[^ ]*python -m vllm.entrypoints.openai.api_server .*--port $p " && { CH=""; for c in $(ls /proc | grep -E '^[0-9]+$'); do [ "$(awk '{print $4}' /proc/$c/stat 2>/dev/null)" = "$q" ] && CH="$CH $c"; done; kill -TERM $q $CH 2>/dev/null; sleep 15; kill -9 $q $CH 2>/dev/null; }; done; done
sleep 10; log "GPU$GPU 显存 $(nvidia-smi --query-gpu=memory.used --format=csv,noheader -i $GPU)"; log "X17_SMOKE_K2_DONE rc=$rc"
