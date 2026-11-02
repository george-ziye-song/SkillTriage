#!/bin/bash
# 臂C/D 跑完 -> 腾出 GPU6/7 -> 起 phase12 的两个 4B server -> 跑 no-skill 2x2
cd /remote-home/ziyesong/SkillTriage
VPY=/remote-home/share/data116/ziyesong/miniconda3/envs/oprd_repro/bin/python
echo "[$(date +%H:%M:%S)] 等臂C/D 跑完(它们占着 GPU6/7)…"
while ! { grep -q X3_INIT_DONE runs/logs/x3_init.log 2>/dev/null && grep -q X3_CAND9_DONE runs/logs/x3_cand9.log 2>/dev/null; }; do
  sleep 180
done
echo "[$(date +%H:%M:%S)] 臂C/D 完成,释放 :8002 :8003"
for port in 8002 8003; do
  f=runs/x3/vllm_$port.pid
  [ -f "$f" ] && { P=$(cat $f); kill -TERM $P 2>/dev/null; rm -f $f; echo "  停 :$port pid=$P"; }
done
sleep 25
touch runs/x4/running          # 给 x3_chain 看的信号:GPU6/7 被 phase12 占用
echo "[$(date +%H:%M:%S)] 起 phase12 的 server(GPU6:8004, GPU7:8005)"
for spec in "6 8004" "7 8005"; do
  set -- $spec
  CUDA_VISIBLE_DEVICES=$1 setsid nohup $VPY -m vllm.entrypoints.openai.api_server \
    --model /remote-home/ziyesong/models/Qwen3.5-4B --served-model-name Qwen/Qwen3.5-4B \
    --host 127.0.0.1 --port $2 --max-model-len 131072 --gpu-memory-utilization 0.90 \
    > runs/logs/x4_vllm_$2.log 2>&1 < /dev/null &
done
sleep 15
for p in $(ps -o pid= -e|tr -d ' '); do
  cl=$(tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null) || continue
  case "$cl" in *api_server*--port\ 8004*) echo $p > runs/x4/vllm_8004.pid;; *api_server*--port\ 8005*) echo $p > runs/x4/vllm_8005.pid;; esac
done
echo "[$(date +%H:%M:%S)] 启动 phase12 采集"
venv/bin/python scripts_ours/phase12_run_x4.py > runs/logs/x4_collect.log 2>&1
echo "[$(date +%H:%M:%S)] phase12 采集结束,释放 GPU6/7"
for port in 8004 8005; do
  f=runs/x4/vllm_$port.pid
  [ -f "$f" ] && { P=$(cat $f); kill -TERM $P 2>/dev/null; rm -f $f; }
done
rm -f runs/x4/running
sleep 20
echo "[$(date +%H:%M:%S)] X4_CHAIN_DONE"; nvidia-smi --query-gpu=index,memory.used --format=csv,noheader | grep -E "^(6|7),"
