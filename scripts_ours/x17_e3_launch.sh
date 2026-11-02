#!/bin/bash
# E3 启动器:等 B12c 结束(ROUND_p17b12c_DONE)→ 停 GPU 1/5/7 上的真值 worker / pc 审计(都可续)→ 起 E3 三轮(e3s44 e3s45 e3s43;35B@2+3 共享,4B@5/7/1;训练不开 caching)
cd /remote-home/ziyesong/SkillTriage; L=runs/logs/x17_e3_launch.log
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*" >> $L; }
until [ -f runs/x14/ROUND_p17b12c_DONE ]; do [ -f runs/x14/B12c.FAILED ] && { log "B12c FAILED,E3 不自动起"; exit 1; }; sleep 300; done; log "B12c 结束"
until grep -q "X17_E4_CHAIN_DONE" runs/logs/x17_e4_chain.log 2>/dev/null || ! grep -q "烟测通过" runs/logs/x17_e4_chain.log 2>/dev/null; do sleep 300; done   # E4 链若在跑 GPU 1,等它完
for p in $(ls /proc | grep -E '^[0-9]+$'); do [ "$p" = "$$" ] && continue; cl=$(tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null); case "$cl" in "/bin/bash -c "*|"bash -c "*) continue;; esac; case "$cl" in "bash scripts_ours/x17_truth_worker.sh"*|*"python -m vllm.entrypoints.openai.api_server "*"--port 811"*|*"python scripts_ours/x14_heldout.py --gpus 7"*|*"python -m vllm.entrypoints.openai.api_server "*"--port 8020 "*|"bash scripts_ours/x17_e4_chain_launch.sh"*) CH=""; for c in $(ls /proc | grep -E '^[0-9]+$'); do [ "$(awk '{print $4}' /proc/$c/stat 2>/dev/null)" = "$p" ] && CH="$CH $c"; done; kill -TERM $p $CH 2>/dev/null; log "停 $p: $(echo $cl | cut -c1-70)";; esac; done; sleep 40
for d in runs/ksweep/sqho/p17s_*/k* runs/rerun/x17pc_*/k*; do [ -f $d/eval_summary.json ] || rm -rf $d; done 2>/dev/null
for g in 1 5 7; do bash scripts_ours/gpu_release.sh $g >/dev/null 2>&1; done; sleep 5; log "GPU 1/5/7: $(nvidia-smi --query-gpu=memory.used --format=csv,noheader -i 1,5,7 | tr '\n' ' ')"
rm -f runs/x14/SUPERVISOR_STOP; E3_OPT_GPUS=2,3 E3_EXEC_GPUS=5,7,1 nohup venv/bin/python scripts_ours/x14_supervisor.py --rounds e3s44 e3s45 e3s43 >> runs/logs/x17_supervisor_e3.out 2>&1 &
sleep 5; log "E3 supervisor 起(e3s44 → e3s45 → e3s43)"
