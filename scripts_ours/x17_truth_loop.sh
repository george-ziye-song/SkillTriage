#!/bin/bash
# Phase 17 §二 V1/V2/V3/V5 真值:SearchQA 六链的段起点/候选状态,test 400 × k=8(bench sqho)。GPU 7,等终点循环(P16_SQ_ENDPOINTS2_DONE)之后。
cd /remote-home/ziyesong/SkillTriage; GPU=7; PORT=8107; VPY=/remote-home/share/data116/ziyesong/miniconda3/envs/oprd_repro/bin/python; L=runs/logs/x17_truth_loop.log
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*" >> $L; }
until grep -q "P16_SQ_ENDPOINTS2_DONE" runs/logs/x16_sq_endpoints_loop.log 2>/dev/null; do sleep 600; done; log "终点循环已完成,起 4B :$PORT GPU$GPU"
bash scripts_ours/gpu_release.sh $GPU >/dev/null 2>&1
env -u http_proxy -u https_proxy CUDA_VISIBLE_DEVICES=$GPU setsid nohup $VPY -m vllm.entrypoints.openai.api_server --model /remote-home/ziyesong/models/Qwen3.5-4B --served-model-name Qwen/Qwen3.5-4B --host 127.0.0.1 --port $PORT --max-model-len 131072 --gpu-memory-utilization 0.90 > runs/logs/x17_truth_vllm_$PORT.log 2>&1 < /dev/null &
W=0; until curl -s --noproxy '*' --max-time 3 http://127.0.0.1:$PORT/v1/models 2>/dev/null | grep -q Qwen; do sleep 20; W=$((W+1)); grep -q "WorkerProc failed\|Error" runs/logs/x17_truth_vllm_$PORT.log && { log "起服报错"; exit 4; }; [ $W -gt 60 ] && { log "起服超时"; exit 4; }; done; log "4B :$PORT 就绪"
while :; do CH=""; for n in SQbseg43 SQbstep43 SQbseg44 SQbstep44 SQbseg45 SQbstep45; do m=runs/x14/ROUND_p16sq$(echo $n | sed 's/SQ\(bseg\|bstep\)\([0-9]*\)/\2\1/')_DONE; [ -f $m ] && CH="$CH $n"; done
  venv/bin/python scripts_ours/phase17_truth_states.py $CH >> $L 2>&1
  venv/bin/python scripts_ours/phase15_ksweep.py --bench sqho --port $PORT --ks 1-8 --states-json runs/analysis/phase17_truth_states.json --state-outer >> runs/logs/x17_truth_ksweep.log 2>&1
  N=$(echo $CH | wc -w); log "本轮覆盖 $N 条链的状态已测完"; [ $N -ge 6 ] && break
  { [ -f runs/x14/SUPERVISOR_STOP ] || ls runs/x14/*.FAILED >/dev/null 2>&1; } && { log "supervisor 停了,只有 $N 条链,退出"; break; }; sleep 900; done
for p in $(ls /proc | grep -E '^[0-9]+$'); do [ "$p" = "$$" ] && continue; tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null | grep -q "^[^ ]*python -m vllm.entrypoints.openai.api_server .*--port $PORT " && { CHl=""; for c in $(ls /proc | grep -E '^[0-9]+$'); do [ "$(awk '{print $4}' /proc/$c/stat 2>/dev/null)" = "$p" ] && CHl="$CHl $c"; done; kill -TERM $p $CHl 2>/dev/null; sleep 20; kill -9 $p $CHl 2>/dev/null; log "停 :$PORT pid=$p"; }; done
sleep 10; log "GPU$GPU 显存 $(nvidia-smi --query-gpu=memory.used --format=csv,noheader -i $GPU)"; log "P17_TRUTH_DONE"
