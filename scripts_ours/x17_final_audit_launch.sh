#!/bin/bash
cd /remote-home/ziyesong/SkillTriage; until [ -f runs/x14/ROUND_e3k4_DONE ] || [ -f runs/x14/SUPERVISOR_STOP ]; do sleep 120; done; sleep 90
echo "[$(date '+%m-%d %H:%M:%S')] e3k4 完,起收尾测量(GPU 1)" >> runs/logs/x17_final_audit.log; bash scripts_ours/x17_final_audit.sh 1
