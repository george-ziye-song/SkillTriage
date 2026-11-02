#!/bin/bash
# 等 Phase 16 的 supervisor(pid 2920550)退出 → 起 Phase 17 §3.3 的 SearchQA 五条链(9B @GPU2 + 4B @GPU3),串行。
cd /remote-home/ziyesong/SkillTriage; L=runs/logs/x17_launch.log
while kill -0 2920550 2>/dev/null; do sleep 300; done
echo "[$(date '+%m-%d %H:%M:%S')] p16 supervisor 已退出;SearchQA 轮标记:$(ls runs/x14 | grep -E 'ROUND_p16sq|FAILED|STOP' | tr '\n' ' ')" >> $L
sleep 60; nohup venv/bin/python scripts_ours/x14_supervisor.py --rounds p17smoke p17sqA44 p17sqA45 p17sqb12_43 p17sqb12_44 p17sqb12_45 > runs/logs/x17_supervisor.out 2>&1 &
sleep 5; for p in $(ls /proc | grep -E '^[0-9]+$'); do tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null | grep -q "x14_supervisor.py --rounds p17smoke" && echo $p > runs/x14/supervisor_p17.pid; done
echo "[$(date '+%m-%d %H:%M:%S')] p17 supervisor 起,pid=$(cat runs/x14/supervisor_p17.pid 2>/dev/null)" >> $L
