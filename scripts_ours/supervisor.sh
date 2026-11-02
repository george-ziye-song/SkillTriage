#!/bin/bash
# daemon 保姆:每 5 分钟检查 auto_pipeline,死了且未完成就重拉(幂等,daemon 自身可重入)
ST=/remote-home/ziyesong/SkillTriage
echo $$ > $ST/runs/supervisor.pid
while true; do
  if grep -q "PIPELINE COMPLETE" $ST/runs/logs/auto_pipeline.log 2>/dev/null; then
    echo "[supervisor] pipeline complete, exiting"; break
  fi
  if ! { test -f $ST/runs/auto_pipeline.pid && kill -0 $(cat $ST/runs/auto_pipeline.pid) 2>/dev/null; }; then
    echo "[supervisor] daemon dead at $(date '+%m-%d %H:%M'), relaunching"
    setsid nohup bash $ST/scripts_ours/auto_pipeline.sh >> $ST/runs/logs/auto_pipeline.log 2>&1 < /dev/null &
    echo $! > $ST/runs/auto_pipeline.pid
  fi
  sleep 300
done
