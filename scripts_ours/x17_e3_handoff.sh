#!/bin/bash
# ① bseg343 第 11 步落盘 → 杀 e3 supervisor(防 e3k4 自动起、防它收尾时停掉共享的 35B);② 等 bns 轮完 + bseg343 臂完 → 起 e3k4(5/7/1)
cd /remote-home/ziyesong/SkillTriage; L=runs/logs/x17_e3_handoff.log
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*" >> $L; }
until [ -f runs/x14/evolve_E3_bseg343/steps/step_0011/step_record.json ] || [ -f runs/x14/ROUND_e3c_DONE ]; do sleep 120; done
for p in $(ls /proc | grep -E '^[0-9]+$'); do [ "$p" = "$$" ] && continue; cl=$(tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null); case "$cl" in "/bin/bash -c "*) continue;; esac; case "$cl" in *"x14_supervisor.py --rounds e3b e3c e3k4"*) kill $p; log "杀 e3 supervisor $p(bseg343 到第 11 步)";; esac; done
until grep -q "X17_ARM_DONE ssb_bseg3 seed=43" runs/logs/x14_E3_bseg343.log 2>/dev/null; do sleep 300; done; log "bseg343 跑完"
for p in $(ls /proc | grep -E '^[0-9]+$'); do [ "$p" = "$$" ] && continue; tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null | grep -q "^[^ ]*python -m vllm.entrypoints.openai.api_server .*--port 8126 " && { CH=""; for c in $(ls /proc | grep -E '^[0-9]+$'); do [ "$(awk '{print $4}' /proc/$c/stat 2>/dev/null)" = "$p" ] && CH="$CH $c"; done; kill -TERM $p $CH 2>/dev/null; log "停 bseg343 的 4B :8126"; }; done
venv/bin/python scripts_ours/x14_chain_report.py runs/x14/evolve_E3_bseg343 > runs/x14/E3_bseg343.report.txt 2>&1; echo "$(date '+%m-%d %H:%M')" >> runs/x14/E3_bseg343.DONE
until [ -f runs/x14/ROUND_bns_DONE ] || [ -f runs/x14/SUPERVISOR_STOP ]; do sleep 300; done; log "bns 轮完"
sleep 60; for g in 1 5 7; do bash scripts_ours/gpu_release.sh $g >/dev/null 2>&1; done; log "GPU 1/5/7: $(nvidia-smi --query-gpu=memory.used --format=csv,noheader -i 1,5,7 | tr '\n' ' ')"
rm -f runs/x14/SUPERVISOR_STOP; E3_OPT_GPUS=2,3 nohup venv/bin/python scripts_ours/x14_supervisor.py --rounds e3k4 >> runs/logs/x17_supervisor_e3k4.out 2>&1 &
log "e3k4 supervisor 起"
