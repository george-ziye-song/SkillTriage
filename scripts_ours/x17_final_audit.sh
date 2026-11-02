#!/bin/bash
# 收尾测量(等有空 4B 卡):x17_final_audit.sh <gpu>
# ① 开 caching 协议 held-out:所有未测终点(E3 bseg345/343、bstep_k243、Bns44/45、k4×3、Bns43 若有);② E1 best-of-chain(val 40×k8)对 E3 ours 九条链;③ E1 选出的态若 ≠ 终点,再测其 held-out
cd /remote-home/ziyesong/SkillTriage; GPU=$1; X=$PWD/runs/x14; L=runs/logs/x17_final_audit.log; VPY=/remote-home/share/data116/ziyesong/miniconda3/envs/oprd_repro/bin/python
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*" >> $L; }
bash scripts_ours/gpu_release.sh $GPU >/dev/null 2>&1; sleep 3
ST_ARGS=""; for n in Bseg43 Bseg44v2 Bseg45v2 B12 B2 B3 B12c E3_bseg344 E3_bstep_k244 E3_bstep_k245 E3_bseg345 E3_bstep_k243 E3_bseg343 Bns44 Bns45 Bns43 E3_bstep_k444 E3_bstep_k445 E3_bstep_k443; do f=$X/evolve_$n/skills/skill_v0012.md; [ -f $f ] && ST_ARGS="$ST_ARGS x17pc_${n}_end=$f"; done
[ -f runs/evolve_x3b/skills/skill_v0012.md ] && ST_ARGS="$ST_ARGS x17pc_B1_end=$PWD/runs/evolve_x3b/skills/skill_v0012.md"   # seed 43 原版(Phase 11 臂 B,12 步终点)
log "① held-out 状态:$(echo $ST_ARGS | wc -w) 个"
PREFIX_FLAG=--enable-prefix-caching venv/bin/python scripts_ours/x14_heldout.py --gpus $GPU --kmax 8 --maxfail 100 --states $ST_ARGS --init-tag x17pc_init_d12 --marker X17_PC_AUDIT >> runs/logs/x17_pc_audit.log 2>&1; log "① held-out 完"
# ② E1:起 4B(caching):8140,对 ours 九条链做 best-of-chain
env -u http_proxy -u https_proxy CUDA_VISIBLE_DEVICES=$GPU setsid nohup $VPY -m vllm.entrypoints.openai.api_server --model /remote-home/ziyesong/models/Qwen3.5-4B --served-model-name Qwen/Qwen3.5-4B --host 127.0.0.1 --port 8140 --max-model-len 131072 --gpu-memory-utilization 0.90 --enable-prefix-caching > runs/logs/x17_final_vllm_8140.log 2>&1 < /dev/null &
W=0; until curl -s --noproxy '*' --max-time 3 http://127.0.0.1:8140/v1/models 2>/dev/null | grep -q Qwen; do sleep 20; W=$((W+1)); [ $W -gt 60 ] && { log "起服超时"; exit 4; }; done; log "4B :8140 就绪"
export TARGET_QWEN_CHAT_BASE_URL=http://127.0.0.1:8140/v1 QWEN_CHAT_API_KEY=dummy TARGET_QWEN_CHAT_TEMPERATURE=0.7 no_proxy=127.0.0.1,localhost NO_PROXY=127.0.0.1,localhost
for n in E3_bseg344 E3_bseg345 E3_bseg343 E3_bstep_k244 E3_bstep_k245 E3_bstep_k243 E3_bstep_k444 E3_bstep_k445 E3_bstep_k443; do [ -d $X/evolve_$n/steps ] || continue; [ -f $X/evolve_$n/best_k8.json ] && continue
  venv/bin/python scripts_ours/x17_best_of_chain.py $X/evolve_$n --bench ssb --port 8140 --k 8 >> runs/logs/x17_best_of_chain.log 2>&1; log "② E1 $n: $(python3 -c "import json;d=json.load(open('$X/evolve_$n/best_k8.json'));print(d['endpoint'],d['endpoint_score'],'->',d['best'],d['best_score'])" 2>/dev/null)"; done
for p in $(ls /proc | grep -E '^[0-9]+$'); do [ "$p" = "$$" ] && continue; tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null | grep -q "^[^ ]*python -m vllm.entrypoints.openai.api_server .*--port 8140 " && { CH=""; for c in $(ls /proc | grep -E '^[0-9]+$'); do [ "$(awk '{print $4}' /proc/$c/stat 2>/dev/null)" = "$p" ] && CH="$CH $c"; done; kill -TERM $p $CH 2>/dev/null; sleep 20; kill -9 $p $CH 2>/dev/null; }; done; sleep 10
# ③ E1 选出的态 ≠ 终点 → held-out
ST2=""; for n in E3_bseg344 E3_bseg345 E3_bseg343 E3_bstep_k244 E3_bstep_k245 E3_bstep_k243 E3_bstep_k444 E3_bstep_k445 E3_bstep_k443; do b=$X/evolve_$n/best_k8.json; [ -f $b ] || continue; python3 -c "import json,sys;d=json.load(open('$b'));sys.exit(0 if not d['best_is_endpoint'] else 1)" && ST2="$ST2 x17pc_${n}_e1=$(python3 -c "import json;print(json.load(open('$b'))['best_skill'])")"; done
if [ -n "$ST2" ]; then log "③ E1 选态 held-out:$(echo $ST2 | wc -w) 个"; PREFIX_FLAG=--enable-prefix-caching venv/bin/python scripts_ours/x14_heldout.py --gpus $GPU --kmax 8 --maxfail 100 --states $ST2 --init-tag x17pc_init_d12 --marker X17_PC_AUDIT >> runs/logs/x17_pc_audit.log 2>&1; fi
log "X17_FINAL_AUDIT_DONE"
