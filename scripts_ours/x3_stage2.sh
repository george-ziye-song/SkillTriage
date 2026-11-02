#!/bin/bash
# phase11 §三 阶段2:35B 第二臂。前提 = 阶段1(A/C/D)全部结束、GPU 0-3 已释放。
set -e
ST=/remote-home/ziyesong/SkillTriage
cd $ST
VPY=/remote-home/share/data116/ziyesong/miniconda3/envs/oprd_repro/bin/python

echo "[$(date +%H:%M:%S)] 阶段2:先释放阶段1 的 server"
bash scripts_ours/x3_gpu_down.sh

echo "[$(date +%H:%M:%S)] 起 4B(GPU0:8000) 与 35B(TP=2 GPU2+3:8003)"
CUDA_VISIBLE_DEVICES=3 setsid nohup $VPY -m vllm.entrypoints.openai.api_server \
  --model /remote-home/ziyesong/models/Qwen3.5-4B --served-model-name Qwen/Qwen3.5-4B \
  --host 127.0.0.1 --port 8000 --max-model-len 32768 --gpu-memory-utilization 0.90 \
  > runs/logs/x3b_vllm_8000.log 2>&1 < /dev/null &
CUDA_VISIBLE_DEVICES=6,7 setsid nohup $VPY -m vllm.entrypoints.openai.api_server \
  --model /remote-home/ziyesong/models/Qwen3.5-35B-A3B --served-model-name Qwen/Qwen3.5-35B-A3B \
  --host 127.0.0.1 --port 8003 --max-model-len 131072 --tensor-parallel-size 2 \
  --gpu-memory-utilization 0.90 > runs/logs/x3b_vllm_8003.log 2>&1 < /dev/null &
sleep 10
for pid in $(ps -o pid= -e | tr -d ' '); do
  cl=$(tr '\0' ' ' < /proc/$pid/cmdline 2>/dev/null)
  case "$cl" in *api_server*--port*) p=$(echo "$cl"|sed -n 's/.*--port \([0-9]*\).*/\1/p'); [ -n "$p" ] && echo $pid > runs/x3/vllm_$p.pid;; esac
done

echo "[$(date +%H:%M:%S)] 启动臂B(optimizer=35B :8003, executor=4B :8000)"
nohup bash scripts_ours/x3_run_arm.sh b35 8003 8000 > runs/logs/x3_arm_b35.log 2>&1 &
echo $! > runs/x3/arm_b35.pid
nohup bash scripts_ours/x3_monitor.sh s2 > runs/logs/x3_monitor_s2.log 2>&1 &
echo $! > runs/x3/monitor_s2.pid
echo "[$(date +%H:%M:%S)] 阶段2 已启动 (臂B pid=$(cat runs/x3/arm_b35.pid))"
