#!/bin/bash
# GPU 7 空窗(bstep_k245 完 → e3c 起之间):跑 pc 审计(开 caching,k1-8,可续),bseg345 第 11 步落盘时停(给 e3c 留卡)
cd /remote-home/ziyesong/SkillTriage; X=$PWD/runs/x14; L=runs/logs/x17_pc_audit_window.log
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*" >> $L; }
bash scripts_ours/gpu_release.sh 7 >/dev/null 2>&1; sleep 3
PREFIX_FLAG=--enable-prefix-caching nohup venv/bin/python scripts_ours/x14_heldout.py --gpus 7 --kmax 8 --maxfail 100 --states x17pc_Bseg43_end=$X/evolve_Bseg43/skills/skill_v0012.md x17pc_Bseg44v2_end=$X/evolve_Bseg44v2/skills/skill_v0012.md x17pc_Bseg45v2_end=$X/evolve_Bseg45v2/skills/skill_v0012.md x17pc_B12_end=$X/evolve_B12/skills/skill_v0012.md x17pc_B2_end=$X/evolve_B2/skills/skill_v0012.md x17pc_B3_end=$X/evolve_B3/skills/skill_v0012.md x17pc_B12c_end=$X/evolve_B12c/skills/skill_v0012.md x17pc_E3_bseg344_end=$X/evolve_E3_bseg344/skills/skill_v0012.md x17pc_E3_bstep_k244_end=$X/evolve_E3_bstep_k244/skills/skill_v0012.md --init-tag x17pc_init_d12 --marker X17_PC_AUDIT >> runs/logs/x17_pc_audit.log 2>&1 &
PID=$!; log "pc 审计起 pid=$PID(GPU 7 空窗)"
until [ -f runs/x14/evolve_E3_bseg345/steps/step_0011/step_record.json ] || [ -f runs/x14/ROUND_e3b_DONE ] || ! kill -0 $PID 2>/dev/null; do sleep 120; done
if kill -0 $PID 2>/dev/null; then
  for p in $(ls /proc | grep -E '^[0-9]+$'); do [ "$p" = "$$" ] && continue; cl=$(tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null); case "$cl" in "/bin/bash -c "*) continue;; esac; case "$cl" in *"python scripts_ours/x14_heldout.py --gpus 7"*|*"python -m vllm.entrypoints.openai.api_server "*"--port 8020 "*) CH=""; for c in $(ls /proc | grep -E '^[0-9]+$'); do [ "$(awk '{print $4}' /proc/$c/stat 2>/dev/null)" = "$p" ] && CH="$CH $c"; done; kill -TERM $p $CH 2>/dev/null;; esac; done; sleep 30
  for p in $(ls /proc | grep -E '^[0-9]+$'); do tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null | grep -q "^[^ ]*python -m vllm.entrypoints.openai.api_server .*--port 8020 " && kill -9 $p; done 2>/dev/null; sleep 10
  for d in runs/rerun/x17pc_*/k*; do [ -f $d/eval_summary.json ] || rm -rf $d; done 2>/dev/null; log "bseg345 到第 11 步,停 pc 审计让位 e3c;GPU7 $(nvidia-smi --query-gpu=memory.used --format=csv,noheader -i 7)"
else log "pc 审计自行结束"; fi
