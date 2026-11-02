#!/bin/bash
# Phase 17 §二 真值 worker(分片版):x17_truth_worker.sh <gpu> <port> <shard i/n>;环境变量 PREFIX_FLAG(如 --enable-prefix-caching)可选。
# 不等终点循环;每轮重新枚举已跑完的链(phase17_truth_states.py,按优先级 V1 S0/C3 → C1 → C2 → 逐步),跑本分片里缺的 (状态,k1-8),六链齐且全跑完就退出。
cd /remote-home/ziyesong/SkillTriage; GPU=$1; PORT=$2; SHARD=$3; VPY=/remote-home/share/data116/ziyesong/miniconda3/envs/oprd_repro/bin/python; L=runs/logs/x17_truth_worker_gpu$GPU.log
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*" >> $L; }
bash scripts_ours/gpu_release.sh $GPU >/dev/null 2>&1; sleep 5
env -u http_proxy -u https_proxy CUDA_VISIBLE_DEVICES=$GPU setsid nohup $VPY -m vllm.entrypoints.openai.api_server --model /remote-home/ziyesong/models/Qwen3.5-4B --served-model-name Qwen/Qwen3.5-4B --host 127.0.0.1 --port $PORT --max-model-len 131072 --gpu-memory-utilization 0.90 ${PREFIX_FLAG:-} > runs/logs/x17_truth_vllm_$PORT.log 2>&1 < /dev/null &
W=0; until curl -s --noproxy '*' --max-time 3 http://127.0.0.1:$PORT/v1/models 2>/dev/null | grep -q Qwen; do sleep 20; W=$((W+1)); grep -q "WorkerProc failed\|raise ValueError\|Error:" runs/logs/x17_truth_vllm_$PORT.log && { log "起服报错 $(grep -m1 'Error' runs/logs/x17_truth_vllm_$PORT.log | cut -c1-160)"; exit 4; }; [ $W -gt 60 ] && { log "起服超时"; exit 4; }; done; log "4B :$PORT GPU$GPU 就绪 shard=$SHARD $(grep -o 'enable_prefix_caching=[A-Za-z]*' runs/logs/x17_truth_vllm_$PORT.log | head -1)"
while :; do CH=""; for n in SQbseg43 SQbstep43 SQbseg44 SQbstep44 SQbseg45 SQbstep45; do m=runs/x14/ROUND_p16sq$(echo $n | sed 's/SQ\(bseg\|bstep\)\([0-9]*\)/\2\1/')_DONE; [ -f $m ] && CH="$CH $n"; done
  venv/bin/python scripts_ours/phase17_truth_states.py $CH > runs/analysis/phase17_truth_states_gpu$GPU.txt 2>&1
  venv/bin/python scripts_ours/phase15_ksweep.py --bench sqho --port $PORT --ks 1-8 --states-json runs/analysis/phase17_truth_states.json --state-outer --shard $SHARD >> runs/logs/x17_truth_ksweep_gpu$GPU.log 2>&1
  N=$(echo $CH | wc -w); log "本轮 $N 条链、分片 $SHARD 的状态已测完"; [ $N -ge 6 ] && break; sleep 900; done
for p in $(ls /proc | grep -E '^[0-9]+$'); do [ "$p" = "$$" ] && continue; tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null | grep -q "^[^ ]*python -m vllm.entrypoints.openai.api_server .*--port $PORT " && { CHl=""; for c in $(ls /proc | grep -E '^[0-9]+$'); do [ "$(awk '{print $4}' /proc/$c/stat 2>/dev/null)" = "$p" ] && CHl="$CHl $c"; done; kill -TERM $p $CHl 2>/dev/null; sleep 20; kill -9 $p $CHl 2>/dev/null; log "停 :$PORT pid=$p"; }; done
sleep 10; setsid nohup $VPY scripts_ours/gpu_holder.py $GPU 70 > runs/gpu/holder_$GPU.log 2>&1 < /dev/null & sleep 3
for p in $(ls /proc | grep -E '^[0-9]+$'); do tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null | grep -q "gpu_holder.py $GPU " && echo $p > runs/gpu_grab/held_$GPU.pid; done
log "P17_TRUTH_WORKER_DONE gpu=$GPU shard=$SHARD(卡已重新占住)"
