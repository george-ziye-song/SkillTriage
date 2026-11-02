#!/bin/bash
# k32 接力(只用 GPU 5/7):[可选等 WAIT_PID 结束] → 量 held-out(PREV 终点 + E1 剩余 draw;需要时先杀 35B 腾卡)→ 依次跑 seeds(35B 不在才起;**35B 完全就绪后再起 4B**,
# 否则 vLLM 按设备级显存增量做 profiling 会被并行加载的 35B 搅乱 → "No available memory for the cache blocks"(10-23 11:31 就是这么停的,白等一天);起服失败重试 3 次)→ 最后 Bns43 → 量终点。
# 任一链没跑满 12 步就停下,写 X17_K32_NEXT_STOP。用法:[WAIT_PID=<pid>] x17_k32_next.sh <prev_seed> "<seed1> <seed2> ...">
cd /remote-home/ziyesong/SkillTriage; PREV=$1; SEEDS="$2"; L=runs/logs/x17_k32_next.log; VPY=/remote-home/share/data116/ziyesong/miniconda3/envs/oprd_repro/bin/python; X=$PWD/runs/x14
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*" >> $L; }
up(){ curl -s --noproxy '*' --max-time 5 http://127.0.0.1:$1/v1/models 2>/dev/null | grep -q Qwen; }
gpu_used(){ nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits -i $1 | tr -d ' '; }
kill_ports(){ local p cl CH c port; for p in $(ls /proc | grep -E '^[0-9]+$'); do [ "$p" = "$$" ] && continue; cl=$(tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null); case "$cl" in "/bin/bash -c "*) continue;; esac
  for port in "$@"; do case "$cl" in *"python -m vllm.entrypoints.openai.api_server "*"--port $port "*) CH=""; for c in $(ls /proc | grep -E '^[0-9]+$'); do [ "$(awk '{print $4}' /proc/$c/stat 2>/dev/null)" = "$p" ] && CH="$CH $c"; done; kill -TERM $p $CH 2>/dev/null; log "杀 server :$port pid $p";; esac; done; done; sleep 25; }
wait_free(){ local g W; for g in 5 7; do W=0; until [ "$(gpu_used $g)" -lt 2000 ]; do sleep 30; W=$((W+1)); [ $W -gt 40 ] && { log "GPU$g 显存没空出来($(gpu_used $g) MiB)"; return 1; }; done; done; return 0; }
analyze(){ venv/bin/python scripts_ours/phase17_pc_audit_analyze.py > runs/analysis/phase17_pc_audit_latest.txt 2>&1; }
e1_states(){ local n b; for n in E3_bseg344 E3_bseg345 E3_bseg343 E3_bstep_k444 E3_bstep_k445 E3_bstep_k443; do b=$X/evolve_$n/best_k8.json; [ -f $b ] || continue; [ $(ls runs/rerun/x17pc_${n}_e1/k*/eval_summary.json 2>/dev/null | wc -l) -ge 8 ] && continue; echo -n " x17pc_${n}_e1=$(python3 -c "import json;print(json.load(open('$b'))['best_skill'])")"; done; }
heldout(){ local STS; STS="$1 $(e1_states)"; [ -z "$(echo $STS)" ] && { log "没有要量的 held-out"; return 0; }
  kill_ports 8104 8141 8142 8132; wait_free || return 1; log "held-out @GPU5+7:$(echo $STS | wc -w) 个态 [$(echo $STS | tr ' ' '\n' | cut -d= -f1 | tr '\n' ' ')]"
  HO_PORT_BASE=8030 PREFIX_FLAG=--enable-prefix-caching venv/bin/python scripts_ours/x14_heldout.py --gpus 5 7 --kmax 8 --maxfail 100 --states $STS --init-tag x17pc_init_d12 --marker X17_PC_AUDIT >> runs/logs/x17_pc_audit.log 2>&1
  kill_ports 8030 8031; analyze; log "held-out 完;pc_audit 已重算"; }
end_state(){ local f; f=$X/evolve_$1/skills/skill_v0012.md; [ -f $f ] || { log "$1 没有 skill_v0012"; return; }; [ $(ls runs/rerun/x17pc_$1_end/k*/eval_summary.json 2>/dev/null | wc -l) -ge 8 ] && { log "$1 终点已量过"; return; }; echo "x17pc_$1_end=$f"; }
start_35b(){ env -u http_proxy -u https_proxy CUDA_VISIBLE_DEVICES=5,7 setsid nohup $VPY -m vllm.entrypoints.openai.api_server --model /remote-home/ziyesong/models/Qwen3.5-35B-A3B --served-model-name Qwen/Qwen3.5-35B-A3B --host 127.0.0.1 --port 8104 --max-model-len 131072 --tensor-parallel-size 2 --gpu-memory-utilization 0.60 > runs/logs/x17_k32_vllm_8104_$1.log 2>&1 < /dev/null & }
start_4b(){ env -u http_proxy -u https_proxy CUDA_VISIBLE_DEVICES=$1 setsid nohup $VPY -m vllm.entrypoints.openai.api_server --model /remote-home/ziyesong/models/Qwen3.5-4B --served-model-name Qwen/Qwen3.5-4B --host 127.0.0.1 --port $2 --max-model-len 131072 --gpu-memory-utilization 0.30 >> runs/logs/x17_k32_vllm_$2_$3.log 2>&1 < /dev/null & }
wait_ports(){ local p W; for p in "$@"; do W=0; until up $p; do sleep 30; W=$((W+1)); [ $W -gt 80 ] && { log ":$p 起服超时"; return 1; }; done; done; return 0; }
ensure_35b(){ up 8104 && { log "35B :8104 已在,复用"; return 0; }; kill_ports 8104; log "起 35B@5,7 :8104 ($1)"; start_35b $1; wait_ports 8104; }
bring_4bs(){ # $1=tag  $2...=“gpu:port” 列表;35B 就绪后才起;失败重试 3 次(函数内变量一律 local —— 10-24 kill_ports 的 p 把端口冲成了 pid 8238)
  local try ports gp g p; for try in 1 2 3; do ports=""; for gp in "${@:2}"; do g=${gp%%:*}; p=${gp##*:}; kill_ports $p >/dev/null; start_4b $g $p $1; ports="$ports $p"; done
    wait_ports $ports && return 0; log "4B 起服失败(第 $try 次),重试"; done; return 1; }
log "接力启动(只用 GPU 5/7):PREV=$PREV seeds=[$SEEDS] WAIT_PID=${WAIT_PID:-无}"
if [ -n "$WAIT_PID" ]; then while kill -0 $WAIT_PID 2>/dev/null; do sleep 300; done; sleep 60; kill_ports 8141 8142; fi
if [ -n "$PREV" ]; then n=$(ls $X/evolve_E3_bstep_k32$PREV/steps 2>/dev/null | wc -l); log "seed $PREV 步数 $n"; [ $n -ge 12 ] || { log "seed $PREV 没跑满 12 步,停下 X17_K32_NEXT_STOP"; exit 1; }; heldout "$(end_state E3_bstep_k32$PREV)"; fi
for S in $SEEDS; do
  ensure_35b $S || { log "35B 起不来,停下 X17_K32_NEXT_STOP"; exit 1; }
  bring_4bs $S 5:8141 7:8142 || { log "4B 起不来,停下 X17_K32_NEXT_STOP"; exit 1; }
  SEG_DRAW_PARALLEL=2 setsid nohup bash scripts_ours/x17_k32_run_seed.sh $S > runs/logs/x17_k32_run_$S.out 2>&1 & RP=$!
  sleep 5; setsid nohup bash scripts_ours/x17_k32_watchdog_seed.sh $S > /dev/null 2>&1 &
  log "seed $S 链已启动(run pid $RP)"; while kill -0 $RP 2>/dev/null; do sleep 600; done; sleep 60; kill_ports 8141 8142
  n=$(ls $X/evolve_E3_bstep_k32$S/steps 2>/dev/null | wc -l); log "seed $S 结束,步数 $n"
  [ $n -ge 12 ] || { log "seed $S 没跑满 12 步,停下 X17_K32_NEXT_STOP"; exit 1; }
  heldout "$(end_state E3_bstep_k32$S)"
done
if [ -d $X/evolve_Bns43/steps ] && [ $(ls $X/evolve_Bns43/steps | wc -l) -ge 12 ]; then log "Bns43 已有 12 步,跳过"; else
  ensure_35b bns43 || { log "35B 起不来,停下 X17_K32_NEXT_STOP"; exit 1; }
  bring_4bs bns43 7:8132 || { log "4B 起不来,停下 X17_K32_NEXT_STOP"; exit 1; }
  bash scripts_ours/dataset_gate.sh >> $L 2>&1 || { log "数据集门未过,停下 X17_K32_NEXT_STOP"; exit 1; }
  log "Bns43 开跑(4B :8132@7,35B :8104)"; bash scripts_ours/x16_run_arm.sh b_noslow 43 8104 8132 $X/evolve_Bns43 >> runs/logs/x14_Bns43.log 2>&1; rc=$?
  log "Bns43 结束 rc=$rc 步数 $(ls $X/evolve_Bns43/steps 2>/dev/null | wc -l)"; kill_ports 8132
fi
heldout "$(end_state Bns43)"; kill_ports 8104
log "X17_K32_NEXT_DONE(GPU 5/7 已空)"
