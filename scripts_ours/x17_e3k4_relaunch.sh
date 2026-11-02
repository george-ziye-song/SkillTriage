#!/bin/bash
# 现跑的 E3 supervisor 内存里 e3k4 的卡表是旧的(三链都指 GPU 1);等 e3c 结束后停它,用修好的表只跑 e3k4
cd /remote-home/ziyesong/SkillTriage; L=runs/logs/x17_e3k4_relaunch.log
until [ -f runs/x14/ROUND_e3c_DONE ] || [ -f runs/x14/SUPERVISOR_STOP ]; do sleep 300; done
[ -f runs/x14/SUPERVISOR_STOP ] && { echo "[$(date '+%m-%d %H:%M:%S')] STOP,不起 e3k4" >> $L; exit 1; }
for p in $(ls /proc | grep -E '^[0-9]+$'); do [ "$p" = "$$" ] && continue; cl=$(tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null); case "$cl" in "/bin/bash -c "*) continue;; esac; case "$cl" in *"python scripts_ours/x14_supervisor.py --rounds e3a e3b e3c e3k4"*) kill $p; echo "[$(date '+%m-%d %H:%M:%S')] 停旧 supervisor $p" >> $L;; esac; done; sleep 60
# 旧 supervisor 可能已起了 e3k4 的 server/arm(都指 GPU 1):停掉 8122 的 server 与 e3k4 的 arm
for p in $(ls /proc | grep -E '^[0-9]+$'); do [ "$p" = "$$" ] && continue; cl=$(tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null); case "$cl" in "/bin/bash -c "*) continue;; esac; case "$cl" in *"python -m vllm.entrypoints.openai.api_server "*"--port 8122 "*|"bash scripts_ours/x17_run_arm_v3.sh ssb_bstep_k4"*|*"train.py"*"evolve_E3_bstep_k4"*) CH=""; for c in $(ls /proc | grep -E '^[0-9]+$'); do [ "$(awk '{print $4}' /proc/$c/stat 2>/dev/null)" = "$p" ] && CH="$CH $c"; done; kill -TERM $p $CH 2>/dev/null;; esac; done; sleep 30
rm -f runs/x14/E3_bstep_k444.DONE runs/x14/E3_bstep_k445.DONE runs/x14/E3_bstep_k443.DONE 2>/dev/null
for g in 1 5 7; do bash scripts_ours/gpu_release.sh $g >/dev/null 2>&1; done
E3_OPT_GPUS=2,3 nohup venv/bin/python scripts_ours/x14_supervisor.py --rounds e3k4 >> runs/logs/x17_supervisor_e3k4.out 2>&1 &
echo "[$(date '+%m-%d %H:%M:%S')] e3k4 supervisor 起(GPU 5/7/1)" >> $L
