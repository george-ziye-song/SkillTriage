#!/bin/bash
# 10-26 接力(只用 GPU 5/7),任务列表按顺序串行:brefpair:<seed>(phase18 的 F32 与 F1:原版 + 参照重测 + slow update,只差 k;两条链同时跑)| bns:<seed>(原版无 slow update)| k32v3:<seed>(E3 v3 逐步 k=32)。
# 每条链:35B 不在才起(就绪后再起 4B,重试 3 次)→ 链 + 看门狗 → 杀 4B → 量终点 held-out(5+7 两卡,需要时先杀 35B)。任一链没跑满 12 步就停下,写 X17_CLEAN_STOP。
# 用法:x17_clean_next.sh "brefpair:44 brefpair:45 brefpair:43 bns:43 k32v3:43"
cd /remote-home/ziyesong/SkillTriage; JOBS="$1"; L=runs/logs/x17_clean_next.log; VPY=/remote-home/share/data116/ziyesong/miniconda3/envs/oprd_repro/bin/python; X=$PWD/runs/x14
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*" >> $L; }
up(){ curl -s --noproxy '*' --max-time 5 http://127.0.0.1:$1/v1/models 2>/dev/null | grep -q Qwen; }
gpu_used(){ nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits -i $1 | tr -d ' '; }
kill_ports(){ local p cl CH c port; for p in $(ls /proc | grep -E '^[0-9]+$'); do [ "$p" = "$$" ] && continue; cl=$(tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null); case "$cl" in "/bin/bash -c "*) continue;; esac
  for port in "$@"; do case "$cl" in *"python -m vllm.entrypoints.openai.api_server "*"--port $port "*) CH=""; for c in $(ls /proc | grep -E '^[0-9]+$'); do [ "$(awk '{print $4}' /proc/$c/stat 2>/dev/null)" = "$p" ] && CH="$CH $c"; done; kill -TERM $p $CH 2>/dev/null; log "杀 server :$port pid $p";; esac; done; done; sleep 25; }
wait_free(){ local g W; for g in 5 7; do W=0; until [ "$(gpu_used $g)" -lt 2000 ]; do sleep 30; W=$((W+1)); [ $W -gt 40 ] && { log "GPU$g 显存没空出来($(gpu_used $g) MiB)"; return 1; }; done; done; return 0; }
analyze(){ venv/bin/python scripts_ours/phase17_pc_audit_analyze.py > runs/analysis/phase17_pc_audit_latest.txt 2>&1; }
heldout(){ local tag=$1 f=$2 n; [ -f $f ] || { log "$tag 没有 skill_v0012"; return 0; }; n=$(ls runs/rerun/x17pc_${tag}_end/k*/eval_summary.json 2>/dev/null | wc -l); [ $n -ge 8 ] && { log "$tag 终点已量过"; return 0; }
  kill_ports 8104 8141 8142 8132; wait_free || return 1; log "held-out @GPU5+7:x17pc_${tag}_end"
  HO_PORT_BASE=8030 PREFIX_FLAG=--enable-prefix-caching venv/bin/python scripts_ours/x14_heldout.py --gpus 5 7 --kmax 8 --maxfail 100 --states x17pc_${tag}_end=$f --init-tag x17pc_init_d12 --marker X17_PC_AUDIT >> runs/logs/x17_pc_audit.log 2>&1
  kill_ports 8030 8031; analyze; log "held-out 完:$(ls runs/rerun/x17pc_${tag}_end/k*/eval_summary.json 2>/dev/null | wc -l) draw;pc_audit 已重算"; }
start_35b(){ env -u http_proxy -u https_proxy CUDA_VISIBLE_DEVICES=5,7 setsid nohup $VPY -m vllm.entrypoints.openai.api_server --model /remote-home/ziyesong/models/Qwen3.5-35B-A3B --served-model-name Qwen/Qwen3.5-35B-A3B --host 127.0.0.1 --port 8104 --max-model-len 262144 --tensor-parallel-size 2 --gpu-memory-utilization 0.60 --disable-custom-all-reduce --enforce-eager > runs/logs/x17_vllm_8104_$1.log 2>&1 < /dev/null & }
start_4b(){ env -u http_proxy -u https_proxy CUDA_VISIBLE_DEVICES=$1 setsid nohup $VPY -m vllm.entrypoints.openai.api_server --model /remote-home/ziyesong/models/Qwen3.5-4B --served-model-name Qwen/Qwen3.5-4B --host 127.0.0.1 --port $2 --max-model-len 131072 --gpu-memory-utilization 0.30 >> runs/logs/x17_vllm_$2_$3.log 2>&1 < /dev/null & }
wait_ports(){ local p W; for p in "$@"; do W=0; until up $p; do sleep 30; W=$((W+1)); [ $W -gt 80 ] && { log ":$p 起服超时"; return 1; }; done; done; return 0; }
alive(){ local d; for d in /proc/[0-9]*; do tr '\0' ' ' < $d/cmdline 2>/dev/null | grep -q "^[^ ]*python -m vllm.entrypoints.openai.api_server .*--port $1 " && return 0; done; return 1; }
wait_room(){ local g W; for g in 5 7; do W=0; until [ "$(gpu_used $g)" -lt 30000 ]; do sleep 30; W=$((W+1)); [ $W -gt 40 ] && { log "GPU$g 显存没腾出 35B 的位置($(gpu_used $g) MiB)"; return 1; }; done; done; return 0; }
ensure_35b(){ up 8104 && { log "35B :8104 已在,复用"; return 0; }; if alive 8104; then log "35B :8104 在加载(看门狗起的),等它"; wait_ports 8104; return $?; fi; wait_room || return 1; log "起 35B@5,7 :8104 ($1)"; start_35b $1; wait_ports 8104; }   # 10-27:4B 在时只要求显存 < 30 GB(不是全空);看门狗已起的就等,不重复起
bring_4bs(){ local tag=$1 try ports gp g p; shift; for try in 1 2 3; do ports=""; for gp in "$@"; do g=${gp%%:*}; p=${gp##*:}; up $p && { log "4B :$p 已在,复用"; ports="$ports $p"; continue; }; kill_ports $p >/dev/null; start_4b $g $p $tag; ports="$ports $p"; done
    wait_ports $ports && return 0; log "4B 起服失败(第 $try 次),重试"; done; return 1; }
running_pid(){ local p cl; for p in $(ls /proc | grep -E '^[0-9]+$'); do cl=$(tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null); case "$cl" in "/bin/bash -c "*) continue;; *"scripts/train.py "*"env.out_root=$1 "*|*"scripts/train.py "*"env.out_root=$1") echo $p; return 0;; esac; done; return 1; }
run_pair(){ # brefpair:<seed>:原版 + 参照重测 + slow update,k=32 与 k=1 两条链同时跑(k=1 链的负载只有 k=32 的 ~1/20),共用 35B :8104 + 4B :8141/:8142
  local seed=$1 tag=F_$1 o32 o1 p32 p1 n32 n1; o32=$X/evolve_F32_$seed; o1=$X/evolve_F1_$seed
  ensure_35b $tag || return 1; bring_4bs $tag 5:8141 7:8142 || return 1
  setsid nohup bash scripts_ours/x17_stack_watchdog4.sh $tag "5:8141 7:8142" > /dev/null 2>&1 &
  if [ $(ls $o32/steps 2>/dev/null | wc -l) -ge 12 ]; then log "F32_$seed 已有 12 步,跳过"; p32=""; elif p32=$(running_pid $o32); then log "F32_$seed 已在跑(认领 pid $p32)"; else
    SEG_DRAW_PARALLEL=2 TARGET_URLS_OVERRIDE=http://127.0.0.1:8141/v1,http://127.0.0.1:8142/v1 TARGET_QWEN_CHAT_TIMEOUT_SECONDS=1200 setsid nohup bash scripts_ours/x17_run_arm_F2.sh $seed 8104 8141 $o32 32 >> runs/logs/x14_F32_$seed.log 2>&1 & p32=$!; fi
  if [ $(ls $o1/steps 2>/dev/null | wc -l) -ge 12 ]; then log "F1_$seed 已有 12 步,跳过"; p1=""; elif p1=$(running_pid $o1); then log "F1_$seed 已在跑(认领 pid $p1)"; else
    sleep 60; TARGET_URLS_OVERRIDE=http://127.0.0.1:8141/v1,http://127.0.0.1:8142/v1 TARGET_QWEN_CHAT_TIMEOUT_SECONDS=1200 setsid nohup bash scripts_ours/x17_run_arm_F2.sh $seed 8104 8141 $o1 1 >> runs/logs/x14_F1_$seed.log 2>&1 & p1=$!; fi
  log "F 对 seed $seed 两条链已启动(k32 pid ${p32:-跳过}, k1 pid ${p1:-跳过})"
  while { [ -n "$p32" ] && kill -0 $p32 2>/dev/null; } || { [ -n "$p1" ] && kill -0 $p1 2>/dev/null; }; do sleep 600; done; sleep 30
  touch runs/x14/WATCHDOG_STOP_$tag; kill_ports 8141 8142
  n32=$(ls $o32/steps 2>/dev/null | wc -l); n1=$(ls $o1/steps 2>/dev/null | wc -l); log "F 对 seed $seed 结束:k32 步数 $n32,k1 步数 $n1"
  [ $n32 -ge 12 ] && [ $n1 -ge 12 ] || { log "有链没跑满 12 步,停下 X17_CLEAN_STOP"; return 1; }
  heldout F32_$seed $o32/skills/skill_v0012.md && heldout F1_$seed $o1/skills/skill_v0012.md; }
run_chain(){ local kind=$1 seed=$2 tag out rp n; case $kind in
  brefpair) run_pair $seed; return $?;;
  k32v3)  tag=E3_bstep_k32$seed; out=$X/evolve_$tag; ensure_35b $tag || return 1; bring_4bs $tag 5:8141 7:8142 || return 1
          setsid nohup bash scripts_ours/x17_stack_watchdog4.sh $tag "5:8141 7:8142" > /dev/null 2>&1 &
          SEG_DRAW_PARALLEL=2 TARGET_URLS_OVERRIDE=http://127.0.0.1:8141/v1,http://127.0.0.1:8142/v1 TARGET_QWEN_CHAT_TIMEOUT_SECONDS=1200 setsid nohup bash scripts_ours/x17_run_arm_v3.sh ssb_bstep_k32 $seed 8104 8141 $out env.workers=48 >> runs/logs/x14_$tag.log 2>&1 & rp=$!;;
  bns)    tag=Bns$seed; out=$X/evolve_$tag; ensure_35b $tag || return 1; bring_4bs $tag 7:8132 || return 1
          setsid nohup bash scripts_ours/x17_stack_watchdog4.sh $tag "7:8132" > /dev/null 2>&1 &
          setsid nohup bash scripts_ours/x16_run_arm.sh b_noslow $seed 8104 8132 $out >> runs/logs/x14_$tag.log 2>&1 & rp=$!;;
  *) log "未知任务 $kind"; return 1;; esac
  log "$tag 链已启动(pid $rp)"; while kill -0 $rp 2>/dev/null; do sleep 600; done; sleep 30; touch runs/x14/WATCHDOG_STOP_$tag; kill_ports 8141 8142 8132
  n=$(ls $out/steps 2>/dev/null | wc -l); log "$tag 结束,步数 $n"; [ $n -ge 12 ] || { log "$tag 没跑满 12 步,停下 X17_CLEAN_STOP"; return 1; }
  heldout $tag $out/skills/skill_v0012.md; }
log "接力启动(只用 GPU 5/7):[$JOBS]"
for j in $JOBS; do run_chain ${j%%:*} ${j##*:} || { log "X17_CLEAN_STOP at $j"; exit 1; }; done
kill_ports 8104; log "X17_CLEAN_DONE(GPU 5/7 已空)"
