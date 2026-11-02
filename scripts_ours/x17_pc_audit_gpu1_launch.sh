#!/bin/bash
# GPU 7 的 pc 审计窗口让位后,在 GPU 1 继续 pc 审计(同一状态表,可续;E3 e3k4 的 k443 要用 GPU 1 时再停)
cd /remote-home/ziyesong/SkillTriage; X=$PWD/runs/x14; L=runs/logs/x17_pc_audit_gpu1.log
until grep -q "让位\|自行结束" runs/logs/x17_pc_audit_window.log 2>/dev/null; do sleep 120; done; sleep 30
for d in runs/rerun/x17pc_*/k*; do [ -f $d/eval_summary.json ] || rm -rf $d; done 2>/dev/null; bash scripts_ours/gpu_release.sh 1 >/dev/null 2>&1
PREFIX_FLAG=--enable-prefix-caching nohup venv/bin/python scripts_ours/x14_heldout.py --gpus 1 --kmax 8 --maxfail 100 --states x17pc_Bseg43_end=$X/evolve_Bseg43/skills/skill_v0012.md x17pc_Bseg44v2_end=$X/evolve_Bseg44v2/skills/skill_v0012.md x17pc_Bseg45v2_end=$X/evolve_Bseg45v2/skills/skill_v0012.md x17pc_B12_end=$X/evolve_B12/skills/skill_v0012.md x17pc_B2_end=$X/evolve_B2/skills/skill_v0012.md x17pc_B3_end=$X/evolve_B3/skills/skill_v0012.md x17pc_B12c_end=$X/evolve_B12c/skills/skill_v0012.md x17pc_E3_bseg344_end=$X/evolve_E3_bseg344/skills/skill_v0012.md x17pc_E3_bstep_k244_end=$X/evolve_E3_bstep_k244/skills/skill_v0012.md x17pc_E3_bstep_k245_end=$X/evolve_E3_bstep_k245/skills/skill_v0012.md --init-tag x17pc_init_d12 --marker X17_PC_AUDIT >> runs/logs/x17_pc_audit.log 2>&1 &
echo "[$(date '+%m-%d %H:%M:%S')] pc 审计在 GPU 1 续起 pid=$!" >> $L
