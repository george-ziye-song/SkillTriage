#!/bin/bash
# 空卡排队:0/1/2/3/4/6 里谁连续两次采样(间隔 3 min)显存 < 1500 MiB 就占来用,依次:① E1 剩余 draw(6 个 e1 态,自动跳过已完成)→ 重算 pc_audit;
# ② Bns seed 43(原版 − slow update;4B@该卡 :8132 0.90 无 caching,optimizer 共享 35B :8104)——若会跨过 k32 seed 44→45 的 35B 重启窗口,就等 seed 45 的 server 起来再开;③ Bns43 终点 held-out。
cd /remote-home/ziyesong/SkillTriage; L=runs/logs/x17_gpu_queue.log; VPY=/remote-home/share/data116/ziyesong/miniconda3/envs/oprd_repro/bin/python; X=$PWD/runs/x14
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*" >> $L; }
up(){ curl -s --noproxy '*' --max-time 5 http://127.0.0.1:$1/v1/models 2>/dev/null | grep -q Qwen; }
gpu_used(){ nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits -i $1 | tr -d ' '; }
find_free(){ for g in 0 1 2 3 4 6; do [ "$(gpu_used $g)" -lt 1500 ] || continue; sleep 180; [ "$(gpu_used $g)" -lt 1500 ] && { echo $g; return 0; }; done; return 1; }
log "排队启动"
G=""; until G=$(find_free); do sleep 300; done; log "占到 GPU $G"
# ① E1 剩余 draw
ST2=""; for n in E3_bseg344 E3_bseg345 E3_bseg343 E3_bstep_k444 E3_bstep_k445 E3_bstep_k443; do b=$X/evolve_$n/best_k8.json; [ -f $b ] || continue; ST2="$ST2 x17pc_${n}_e1=$(python3 -c "import json;print(json.load(open('$b'))['best_skill'])")"; done
log "① E1 剩余 held-out @GPU$G:$(echo $ST2 | wc -w) 个态"; PREFIX_FLAG=--enable-prefix-caching venv/bin/python scripts_ours/x14_heldout.py --gpus $G --kmax 8 --maxfail 100 --states $ST2 --init-tag x17pc_init_d12 --marker X17_PC_AUDIT >> runs/logs/x17_pc_audit.log 2>&1
for n in E3_bseg344 E3_bseg345 E3_bseg343 E3_bstep_k444 E3_bstep_k445 E3_bstep_k443; do log "  $n e1: $(ls runs/rerun/x17pc_${n}_e1/k*/eval_summary.json 2>/dev/null | wc -l) draw"; done
venv/bin/python scripts_ours/phase17_pc_audit_analyze.py > runs/analysis/phase17_pc_audit_latest.txt 2>&1; log "X17_E1_DONE(pc_audit 已重算)"; echo "[$(date '+%m-%d %H:%M:%S')] X17_E1_DONE" >> runs/logs/x17_final_audit.log
# ② Bns43:判断会不会跨过 k32 的 35B 重启窗口
if [ -d $X/evolve_Bns43/steps ] && [ $(ls $X/evolve_Bns43/steps | wc -l) -ge 12 ]; then log "Bns43 已存在 12 步,跳过"; else
  est=$(python3 - <<'PY'
import os,glob,time
fs=sorted(glob.glob('runs/x14/evolve_E3_bstep_k3244/steps/step_*/step_record.json')); n=len(fs)
if n>=12 or not fs: print(0)
else: print(int(os.path.getmtime(fs[-1]) + (12-n)*4.6*3600 - time.time()))
PY
)
  k32_done=$(ls runs/x14/evolve_E3_bstep_k3244/steps 2>/dev/null | wc -l)
  if [ "$k32_done" -ge 12 ] || [ "$est" -gt $((14*3600)) ]; then log "Bns43 现在开(距 k32 seed44 结束约 $((est/3600)) h,或已结束)"
  else log "Bns43 会跨过 35B 重启窗口(距 seed44 结束约 $((est/3600)) h),等 seed 45 的 server 起来"; W=0; until up 8104 && ps -eo cmd | grep -v grep | grep -q "x17_k32_run_seed.sh"; do sleep 300; W=$((W+1)); [ $W -gt 360 ] && { log "等了 30 h 还没等到,停下 X17_QUEUE_STOP"; exit 1; }; done; sleep 120; fi
  W=0; until up 8104; do sleep 60; W=$((W+1)); [ $W -gt 60 ] && { log "35B :8104 不在,停下 X17_QUEUE_STOP"; exit 1; }; done
  bash scripts_ours/dataset_gate.sh >> $L 2>&1 || { log "数据集门未过,停下 X17_QUEUE_STOP"; exit 1; }
  env -u http_proxy -u https_proxy CUDA_VISIBLE_DEVICES=$G setsid nohup $VPY -m vllm.entrypoints.openai.api_server --model /remote-home/ziyesong/models/Qwen3.5-4B --served-model-name Qwen/Qwen3.5-4B --host 127.0.0.1 --port 8132 --max-model-len 131072 --gpu-memory-utilization 0.90 > runs/logs/x14_Bns43_vllm_8132.log 2>&1 < /dev/null &
  W=0; until up 8132; do sleep 30; W=$((W+1)); [ $W -gt 60 ] && { log "4B :8132 起服超时,停下 X17_QUEUE_STOP"; exit 1; }; done
  log "② Bns43 开跑 @GPU$G(4B :8132,35B :8104)"; bash scripts_ours/x16_run_arm.sh b_noslow 43 8104 8132 $X/evolve_Bns43 >> runs/logs/x14_Bns43.log 2>&1; rc=$?
  log "Bns43 结束 rc=$rc 步数 $(ls $X/evolve_Bns43/steps 2>/dev/null | wc -l)"
  for p in $(ls /proc | grep -E '^[0-9]+$'); do [ "$p" = "$$" ] && continue; cl=$(tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null); case "$cl" in "/bin/bash -c "*) continue;; esac; case "$cl" in *"python -m vllm.entrypoints.openai.api_server "*"--port 8132 "*) CH=""; for c in $(ls /proc | grep -E '^[0-9]+$'); do [ "$(awk '{print $4}' /proc/$c/stat 2>/dev/null)" = "$p" ] && CH="$CH $c"; done; kill -TERM $p $CH 2>/dev/null;; esac; done; sleep 30
fi
# ③ Bns43 终点 held-out
f=$X/evolve_Bns43/skills/skill_v0012.md
if [ -f $f ]; then log "③ Bns43 终点 held-out @GPU$G"; PREFIX_FLAG=--enable-prefix-caching venv/bin/python scripts_ours/x14_heldout.py --gpus $G --kmax 8 --maxfail 100 --states x17pc_Bns43_end=$f --init-tag x17pc_init_d12 --marker X17_PC_AUDIT >> runs/logs/x17_pc_audit.log 2>&1; venv/bin/python scripts_ours/phase17_pc_audit_analyze.py > runs/analysis/phase17_pc_audit_latest.txt 2>&1; log "Bns43 终点 held-out 完:$(ls runs/rerun/x17pc_Bns43_end/k*/eval_summary.json 2>/dev/null | wc -l) draw"
else log "Bns43 没有 skill_v0012,不量终点"; fi
log "X17_QUEUE_DONE(GPU $G 已空)"
