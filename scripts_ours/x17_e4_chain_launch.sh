#!/bin/bash
# E4 正式链启动器:等 (a) SkillCome-lite 烟测通过 (b) V1 真值(优先级 ≤1 的状态)全部 k1-8 测完 → 停 GPU 1 的真值 worker 甲 → GPU 1 单卡双 server 跑 SkillCome-lite 链(SearchQA 9B seed 43 contrast 8)→ 完了重起 worker 甲(分片 0/2)
cd /remote-home/ziyesong/SkillTriage; L=runs/logs/x17_e4_chain.log; VPY=/remote-home/share/data116/ziyesong/miniconda3/envs/oprd_repro/bin/python; OUT=$PWD/runs/x17/evolve_SC43
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*" >> $L; }
until grep -q "X17_SMOKE_SC_DONE rc=0" runs/logs/x17_smoke_sc.log 2>/dev/null; do grep -q "X17_SMOKE_SC_DONE rc=[1-9]\|起服报错" runs/logs/x17_smoke_sc.log 2>/dev/null && { log "烟测失败,不起正式链"; exit 1; }; sleep 300; done; log "烟测通过"
until venv/bin/python - <<'PY'
import json, os, sys
ST="/remote-home/ziyesong/SkillTriage"; L=json.load(open(f"{ST}/runs/analysis/phase17_truth_states.json"))
p1=[s for s in L if s.get("prio",9)<=1]; done=[s for s in p1 if all(os.path.exists(f"{ST}/runs/ksweep/sqho/{s['tag']}/k{k}/eval_summary.json") for k in range(1,9))]
sys.exit(0 if p1 and len(done)==len(p1) else 1)
PY
do sleep 600; done; log "V1 真值已齐"
for p in $(ls /proc | grep -E '^[0-9]+$'); do [ "$p" = "$$" ] && continue; cl=$(tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null); case "$cl" in *"x17_truth_worker.sh 1 "*|*"api_server"*"--port 8110"*) CH=""; for c in $(ls /proc | grep -E '^[0-9]+$'); do [ "$(awk '{print $4}' /proc/$c/stat 2>/dev/null)" = "$p" ] && CH="$CH $c"; done; kill -TERM $p $CH 2>/dev/null; log "停 worker 甲 $p $CH";; esac; done; sleep 30
for d in runs/ksweep/sqho/p17s_*/k*; do [ -f $d/eval_summary.json ] || rm -rf $d; done 2>/dev/null; bash scripts_ours/gpu_release.sh 1 >/dev/null 2>&1; sleep 5
env -u http_proxy -u https_proxy CUDA_VISIBLE_DEVICES=1 setsid nohup $VPY -m vllm.entrypoints.openai.api_server --model /remote-home/ziyesong/models/Qwen3.5-4B --served-model-name Qwen/Qwen3.5-4B --host 127.0.0.1 --port 8151 --max-model-len 32768 --gpu-memory-utilization 0.38 > runs/logs/x17_e4_vllm_8151.log 2>&1 < /dev/null &
sleep 60
env -u http_proxy -u https_proxy CUDA_VISIBLE_DEVICES=1 setsid nohup $VPY -m vllm.entrypoints.openai.api_server --model /remote-home/ziyesong/models/Qwen3.5-9B --served-model-name Qwen/Qwen3.5-9B --host 127.0.0.1 --port 8150 --max-model-len 131072 --gpu-memory-utilization 0.50 > runs/logs/x17_e4_vllm_8150.log 2>&1 < /dev/null &
for p in 8151 8150; do W=0; until curl -s --noproxy '*' --max-time 3 http://127.0.0.1:$p/v1/models 2>/dev/null | grep -q Qwen; do sleep 20; W=$((W+1)); [ $W -gt 60 ] && { log ":$p 起服超时"; exit 4; }; done; log ":$p 就绪"; done
rm -rf $OUT; CONTRAST_N=8 bash scripts_ours/x17_run_sc.sh 43 8150 8151 $OUT > runs/logs/x17_SC43.log 2>&1; rc=$?; log "E4 链 rc=$rc 步数 $(ls $OUT/steps 2>/dev/null | wc -l)"
for p in 8150 8151; do for q in $(ls /proc | grep -E '^[0-9]+$'); do [ "$q" = "$$" ] && continue; tr '\0' ' ' < /proc/$q/cmdline 2>/dev/null | grep -q "^[^ ]*python -m vllm.entrypoints.openai.api_server .*--port $p " && { CH=""; for c in $(ls /proc | grep -E '^[0-9]+$'); do [ "$(awk '{print $4}' /proc/$c/stat 2>/dev/null)" = "$q" ] && CH="$CH $c"; done; kill -TERM $q $CH 2>/dev/null; sleep 15; kill -9 $q $CH 2>/dev/null; }; done; done; sleep 10
log "X17_E4_CHAIN_DONE rc=$rc;重起 worker 甲"; PREFIX_FLAG=--enable-prefix-caching setsid nohup bash scripts_ours/x17_truth_worker.sh 1 8110 0/2 > /dev/null 2>&1 < /dev/null &
