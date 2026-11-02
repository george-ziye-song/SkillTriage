#!/bin/bash
cd /remote-home/ziyesong/SkillTriage; L=runs/logs/x16_sq_endpoints_loop.log
while :; do
  grep -q "X16_GPU7_DRIVER_DONE" runs/logs/x16_gpu7_driver.log 2>/dev/null && { GPU=7; PORT=8105; break; }
  [ -f runs/x14/ROUND_p16sq45bstep_DONE ] && [ "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits -i 3)" -lt 1000 ] && { GPU=3; PORT=8106; break; }
  sleep 600; done
echo "[$(date '+%m-%d %H:%M:%S')] 启动终点循环 GPU$GPU :$PORT" >> $L; exec bash scripts_ours/x16_sq_endpoints_loop.sh $GPU $PORT
