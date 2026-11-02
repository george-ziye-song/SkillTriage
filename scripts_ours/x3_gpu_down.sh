#!/bin/bash
# 释放 §三 占用的 GPU 并核验显存归零(用户硬性要求:用完就清)
cd /remote-home/ziyesong/SkillTriage
for f in runs/x3/vllm_*.pid; do
  [ -f "$f" ] || continue
  PID=$(cat $f); ps -p $PID >/dev/null 2>&1 && { kill -TERM $PID 2>/dev/null; echo "SIGTERM $f -> pid $PID"; }
  rm -f $f
done
sleep 20
# 兜底只清 §三 自己的端口(8000-8003),不碰 phase12 的 8004/8005
for port in 8000 8001 8002 8003; do
  for p in $(ps -o pid= -e | tr -d " "); do
    cl=$(tr "\0" " " < /proc/$p/cmdline 2>/dev/null) || continue
    case "$cl" in *api_server*--port\ $port*) kill -9 $p 2>/dev/null; echo "SIGKILL 残留 :$port pid $p";; esac
  done
done
sleep 10
echo "=== GPU 3/5/6/7 显存:"; nvidia-smi --query-gpu=index,memory.used --format=csv,noheader | grep -E "^(3|5|6|7),"
