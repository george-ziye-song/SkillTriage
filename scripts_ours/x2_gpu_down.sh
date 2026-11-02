#!/bin/bash
# 释放 GPU 0-3 的 vLLM 副本并核验显存归零(用户硬性要求:用完就清)
for p in 8000 8001 8002 8003; do
  f=runs/x2/vllm_$p.pid
  if [ -f "$f" ]; then
    PID=$(cat $f)
    # PID 精确 kill(教训:pkill -f 会杀掉自己的 shell)
    if ps -p $PID >/dev/null 2>&1; then kill -TERM -$PID 2>/dev/null || kill -TERM $PID 2>/dev/null; echo "SIGTERM -> :$p (pid $PID)"; fi
    rm -f $f
  fi
done
sleep 20
for p in 8000 8001 8002 8003; do
  ps -o pid,args -e | grep "^ *[0-9]* .*api_server.*port $p" | grep -v grep | awk '{print $1}' | while read q; do kill -9 $q 2>/dev/null; echo "SIGKILL残留 :$p pid $q"; done
done
sleep 10
echo "=== GPU 0-3 显存:"
nvidia-smi --query-gpu=index,memory.used --format=csv,noheader | sed -n '1,4p'
