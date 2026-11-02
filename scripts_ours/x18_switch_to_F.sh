#!/bin/bash
# 10-26:停掉不纯的 E3 v3 k32 seed 43 链(接力 / run / watchdog / train.py),保留 35B + 两台 4B,起 phase18 的 F 对接力(brefpair:44 45 43)。
cd /remote-home/ziyesong/SkillTriage; L=runs/logs/x18_switch.log; log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*" | tee -a $L; }
killpat(){ local pat=$1 p cl; for p in $(ls /proc | grep -E '^[0-9]+$'); do [ "$p" = "$$" ] && continue; cl=$(tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null); case "$cl" in "/bin/bash -c "*) continue;; esac; case "$cl" in $pat) kill -TERM $p 2>/dev/null && log "停 pid $p: $(echo "$cl" | cut -c1-80)";; esac; done; }
killpat "bash scripts_ours/x17_k32_next.sh *"; sleep 1
killpat "bash scripts_ours/x17_k32_watchdog_seed.sh 43*"
killpat "bash scripts_ours/x17_k32_run_seed.sh 43*"
killpat "bash scripts_ours/x17_run_arm_v3.sh ssb_bstep_k32 43 *"
killpat "*/venv/bin/python */repo_v3/scripts/train.py *"
sleep 8; killpat "*/venv/bin/python */repo_v3/scripts/train.py *"
log "剩余相关进程:$(ps -eo pid,cmd | grep -E 'x17_k32_|repo_v3/scripts/train.py' | grep -v grep | grep -v '/bin/bash -c' | wc -l)"
for p in 8104 8141 8142; do echo -n "$p:$(curl -s --noproxy '*' --max-time 3 -o /dev/null -w '%{http_code}' http://127.0.0.1:$p/v1/models) "; done; echo
touch runs/x14/E3_bstep_k3243.PREEMPTED_1026; log "seed 43 不纯链已停(步数 $(ls runs/x14/evolve_E3_bstep_k3243/steps 2>/dev/null | wc -l)),起 F 对接力"
setsid nohup bash scripts_ours/x17_clean_next.sh "brefpair:44 brefpair:45 brefpair:43" > runs/logs/x17_clean_next.out 2>&1 &
sleep 3; log "接力 pid $(ps -eo pid,cmd | grep 'x17_clean_next.sh' | grep -v grep | grep -v '/bin/bash -c' | awk '{print $1}' | head -1)"
