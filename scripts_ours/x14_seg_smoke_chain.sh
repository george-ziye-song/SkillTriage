#!/bin/bash
# seg-gate 烟测链:起 4B@GPU3:8102 + 35B TP2@GPU6,7:8103 → 跑 4 步烟测(sel_env_num=8)→ 自检 → 停 server。
# 同时在 :8102 上跑 LiveMath 去衰减重测(轻负载,烟测不是测量,允许共用)。
cd /remote-home/ziyesong/SkillTriage; VPY=/remote-home/share/data116/ziyesong/miniconda3/envs/oprd_repro/bin/python; OUT=runs/x14/evolve_seg_smoke
bash scripts_ours/dataset_gate.sh || exit 2
CUDA_VISIBLE_DEVICES=3 setsid nohup env -u http_proxy -u https_proxy $VPY -m vllm.entrypoints.openai.api_server --model /remote-home/ziyesong/models/Qwen3.5-4B --served-model-name Qwen/Qwen3.5-4B --host 127.0.0.1 --port 8102 --max-model-len 131072 --gpu-memory-utilization 0.90 > runs/logs/x14_smoke_vllm_8102.log 2>&1 < /dev/null & P1=$!
CUDA_VISIBLE_DEVICES=6,7 setsid nohup env -u http_proxy -u https_proxy $VPY -m vllm.entrypoints.openai.api_server --model /remote-home/ziyesong/models/Qwen3.5-35B-A3B --served-model-name Qwen/Qwen3.5-35B-A3B --host 127.0.0.1 --port 8103 --max-model-len 262144 --tensor-parallel-size 2 --gpu-memory-utilization 0.90 > runs/logs/x14_smoke_vllm_8103.log 2>&1 < /dev/null & P2=$!
echo "[$(date '+%m-%d %H:%M:%S')] server pids 4B=$P1 35B=$P2"; echo "$P1 $P2" > runs/x14/smoke_server.pids
# 去衰减重测:等 :8102 起来就跑(后台)
nohup bash -c 'until curl -s --noproxy "*" --max-time 3 http://127.0.0.1:8102/v1/models | grep -q Qwen; do sleep 30; done; bash /remote-home/ziyesong/SkillTriage/scripts_ours/phase14_deatten.sh 8102' > runs/logs/x14_deatten.log 2>&1 &
rm -rf $OUT; bash scripts_ours/x14_run_seg_smoke.sh 8103 8102 $PWD/$OUT 3 > runs/logs/x14_seg_smoke.log 2>&1; rc=$?
echo "[$(date '+%m-%d %H:%M:%S')] 烟测 rc=$rc"; venv/bin/python scripts_ours/x14_seg_smoke_check.py $PWD/$OUT 8 | tee runs/x14/seg_smoke_check.txt
# 等去衰减跑完再停 server
for i in $(seq 1 120); do grep -q "P14_DEATTEN_DONE" runs/logs/x14_deatten.log 2>/dev/null && break; sleep 60; done
kill -TERM $P1 $P2 2>/dev/null; sleep 30; kill -9 $P1 $P2 2>/dev/null
echo "[$(date '+%m-%d %H:%M:%S')] X14_SMOKE_CHAIN_EXIT"; nvidia-smi --query-gpu=index,memory.used --format=csv,noheader | grep -E "^(3|6|7),"
