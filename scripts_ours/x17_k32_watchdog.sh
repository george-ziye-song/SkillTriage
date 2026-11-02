#!/bin/bash
# k32 看门狗:35B :8104 / 4B :8141 :8142 / 代理 :8143 任一死了就重起(每 2 分钟查一次);臂跑完(X17_K32_DONE)退出。进程检查锚定到可执行文件,不用 pgrep -f。
cd /remote-home/ziyesong/SkillTriage; VPY=/remote-home/share/data116/ziyesong/miniconda3/envs/oprd_repro/bin/python; L=runs/logs/x17_k32_watchdog.log
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*" >> $L; }
up(){ curl -s --noproxy '*' --max-time 5 http://127.0.0.1:$1/v1/models 2>/dev/null | grep -q Qwen; }
alive(){ for d in /proc/[0-9]*; do tr '\0' ' ' < $d/cmdline 2>/dev/null | grep -q "^[^ ]*python -m vllm.entrypoints.openai.api_server .*--port $1 " && return 0; done; return 1; }
while ! grep -q "X17_K32_DONE" runs/logs/x17_k32_2gpu.log 2>/dev/null; do
  if ! up 8104 && ! alive 8104; then log "35B 死,重起"; env -u http_proxy -u https_proxy CUDA_VISIBLE_DEVICES=5,7 setsid nohup $VPY -m vllm.entrypoints.openai.api_server --model /remote-home/ziyesong/models/Qwen3.5-35B-A3B --served-model-name Qwen/Qwen3.5-35B-A3B --host 127.0.0.1 --port 8104 --max-model-len 131072 --tensor-parallel-size 2 --gpu-memory-utilization 0.60 >> runs/logs/x17_k32_vllm_8104b.log 2>&1 < /dev/null & sleep 600; fi
  for pg in "8141 5" "8142 7"; do set -- $pg; if ! up $1 && ! alive $1; then log "4B :$1 死,重起"; env -u http_proxy -u https_proxy CUDA_VISIBLE_DEVICES=$2 setsid nohup $VPY -m vllm.entrypoints.openai.api_server --model /remote-home/ziyesong/models/Qwen3.5-4B --served-model-name Qwen/Qwen3.5-4B --host 127.0.0.1 --port $1 --max-model-len 131072 --gpu-memory-utilization 0.30 >> runs/logs/x17_k32_vllm_$1.log 2>&1 < /dev/null & sleep 200; fi; done
  sleep 120; done; log "看门狗退出"
