#!/bin/bash
# 等 §3.3 五链(p17sqb12_45)结束 → 停 GPU 5 的真值 worker 乙(可续)→ 起 B12c(35B TP2 @2+3,4B @5;训练不开 prefix caching,与 B2/Bseg44v2 同协议)
cd /remote-home/ziyesong/SkillTriage; L=runs/logs/x17_b12c_launch.log
until [ -f runs/x14/ROUND_p17sqb12_45_DONE ] || [ -f runs/x14/SUPERVISOR_STOP ]; do sleep 300; done
[ -f runs/x14/SUPERVISOR_STOP ] && { echo "[$(date '+%m-%d %H:%M:%S')] supervisor 停了,不起 B12c" >> $L; exit 1; }
for p in $(ls /proc | grep -E '^[0-9]+$'); do [ "$p" = "$$" ] && continue; cl=$(tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null); case "$cl" in "/bin/bash -c "*|"bash -c "*) continue;; esac; case "$cl" in "bash scripts_ours/x17_truth_worker.sh 5 "*|*"python -m vllm.entrypoints.openai.api_server "*"--port 8111 "*) CH=""; for c in $(ls /proc | grep -E '^[0-9]+$'); do [ "$(awk '{print $4}' /proc/$c/stat 2>/dev/null)" = "$p" ] && CH="$CH $c"; done; kill -TERM $p $CH 2>/dev/null; echo "[$(date '+%m-%d %H:%M:%S')] 停 worker 乙 相关 $p $CH" >> $L;; esac; done; sleep 30
for d in runs/ksweep/sqho/p17s_*/k*; do [ -f $d/eval_summary.json ] || rm -rf $d; done 2>/dev/null
bash scripts_ours/gpu_release.sh 5 >/dev/null 2>&1; sleep 5; echo "[$(date '+%m-%d %H:%M:%S')] GPU5 $(nvidia-smi --query-gpu=memory.used --format=csv,noheader -i 5)" >> $L
B12C_OPT_GPUS=2,3 B12C_EXEC_GPU=5 nohup venv/bin/python scripts_ours/x14_supervisor.py --rounds p17b12c >> runs/logs/x17_supervisor_b12c.out 2>&1 &
sleep 5; echo "[$(date '+%m-%d %H:%M:%S')] B12c supervisor 起" >> $L
