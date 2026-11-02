#!/bin/bash
# Phase 15 §二 k-sweep 链(单卡):释放 GPU3 holder → 起 4B:8102 → SSB 21 skill × k1-32 → LiveMath 37 skill × k1-32 → 停 server → holder 占回 GPU3
cd /remote-home/ziyesong/SkillTriage; VPY=/remote-home/share/data116/ziyesong/miniconda3/envs/oprd_repro/bin/python; G=${1:-3}; PORT=${2:-8102}
bash scripts_ours/dataset_gate.sh || exit 2
bash scripts_ours/gpu_release.sh $G; sleep 3
CUDA_VISIBLE_DEVICES=$G setsid nohup env -u http_proxy -u https_proxy $VPY -m vllm.entrypoints.openai.api_server --model /remote-home/ziyesong/models/Qwen3.5-4B --served-model-name Qwen/Qwen3.5-4B --host 127.0.0.1 --port $PORT --max-model-len 131072 --gpu-memory-utilization 0.90 > runs/logs/x15_vllm_$PORT.log 2>&1 < /dev/null & SP=$!; echo $SP > runs/x15_server.pid
echo "[$(date '+%m-%d %H:%M:%S')] server pid=$SP GPU$G :$PORT"
W=0; until curl -s --noproxy '*' --max-time 3 http://127.0.0.1:$PORT/v1/models 2>/dev/null | grep -q Qwen; do sleep 30; W=$((W+1)); [ $W -gt 60 ] && { echo "起服超时"; exit 4; }; done
echo "[$(date '+%m-%d %H:%M:%S')] server 就绪;/metrics 计数器: $(curl -s --noproxy '*' http://127.0.0.1:$PORT/metrics | grep -c '^vllm:prompt_tokens_total\|^vllm:generation_tokens_total')"
venv/bin/python scripts_ours/phase15_ksweep.py --bench ssb --port $PORT --ks 1-32 > runs/logs/x15_ksweep_ssb.log 2>&1
bash scripts_ours/check_dataset_pristine.sh
venv/bin/python scripts_ours/phase15_ksweep.py --bench lm --port $PORT --ks 1-32 > runs/logs/x15_ksweep_lm.log 2>&1
kill -TERM $SP; sleep 30; kill -9 $SP 2>/dev/null; sleep 5
nohup $VPY scripts_ours/gpu_holder.py $G 70 >> runs/gpu_grab/holder_$G.log 2>&1 & echo $! > runs/gpu_grab/held_$G.pid
echo "[$(date '+%m-%d %H:%M:%S')] X15_CHAIN_EXIT(GPU$G holder $(cat runs/gpu_grab/held_$G.pid))"
