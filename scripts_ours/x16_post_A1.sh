#!/bin/bash
# SQ_A1 跑完后:① 停 9B(GPU2),起 35B TP2 @GPU2+7 :8103,跑 SQ_B1(35B,seed 43),共用 4B :8102;② 同时在 :8102 上跑 A1 候选的 held-out(test400 × k=8)与 k-sweep(val 200 × k1-32)
cd /remote-home/ziyesong/SkillTriage; VPY=/remote-home/share/data116/ziyesong/miniconda3/envs/oprd_repro/bin/python
kill -TERM $(cat runs/sq_opt_server.pid) 2>/dev/null; sleep 25; kill -9 $(cat runs/sq_opt_server.pid) 2>/dev/null; bash scripts_ours/gpu_release.sh 7; sleep 5
CUDA_VISIBLE_DEVICES=2,7 setsid nohup env -u http_proxy -u https_proxy $VPY -m vllm.entrypoints.openai.api_server --model /remote-home/ziyesong/models/Qwen3.5-35B-A3B --served-model-name Qwen/Qwen3.5-35B-A3B --host 127.0.0.1 --port 8103 --max-model-len 262144 --tensor-parallel-size 2 --gpu-memory-utilization 0.90 > runs/logs/sq_vllm_8103.log 2>&1 < /dev/null & echo $! > runs/sq_opt35_server.pid
echo "[$(date '+%m-%d %H:%M:%S')] 35B server GPU2+7 :8103 pid=$(cat runs/sq_opt35_server.pid)"
nohup bash scripts_ours/x16_run_sq_arm.sh 35b 43 8103 8102 $PWD/runs/x16/evolve_SQ_B1 > runs/logs/x16_SQ_B1.log 2>&1 & echo $! > runs/x16/SQ_B1.pid; echo "[$(date '+%m-%d %H:%M:%S')] SQ_B1 chain pid=$(cat runs/x16/SQ_B1.pid)"
# A1 的 held-out 与 k-sweep(只含 SQ_A1 的候选;B1 的等它跑完再补)
venv/bin/python scripts_ours/phase15_ksweep.py --bench sqho --port 8102 --ks 1-8 > runs/logs/x16_sqho_A1.log 2>&1
venv/bin/python scripts_ours/phase15_ksweep.py --bench sq --port 8102 --ks 1-32 > runs/logs/x16_sq_A1.log 2>&1
echo "[$(date '+%m-%d %H:%M:%S')] X16_POST_A1_SWEEPS_DONE"
