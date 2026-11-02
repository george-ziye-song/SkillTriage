#!/bin/bash
# phase18 §四 线上测量(只用 GPU 5/7,等 F 对接力写出 X17_CLEAN_DONE 后自动开始):
#   A:原版 B1/B2/B3 三条链全部 12 个候选(含被拒)的 held-out(245 × k=8,开 caching)→ 误杀损失 / 原版 gate 线上平衡准确率 / oracle 上限
#   B:F32 三条链全部候选的 held-out → k=32 线上平衡准确率 / 可加性 / |Δ|<1pp 比例
#   D:E1(val k=8 重判)对 B / F1 / F32 九条链 → 选态 ≠ 终点者做 held-out
# 候选标签 x17pc_<chain>_c<NN>;已有 8 个 draw 的态自动跳过。日志 runs/logs/x18_measure.log;完成写 X18_MEASURE_DONE。
cd /remote-home/ziyesong/SkillTriage; L=runs/logs/x18_measure.log; X=$PWD/runs/x14; VPY=/remote-home/share/data116/ziyesong/miniconda3/envs/oprd_repro/bin/python
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*" >> $L; }
up(){ curl -s --noproxy '*' --max-time 5 http://127.0.0.1:$1/v1/models 2>/dev/null | grep -q Qwen; }
gpu_used(){ nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits -i $1 | tr -d ' '; }
kill_ports(){ local p cl CH c port; for p in $(ls /proc | grep -E '^[0-9]+$'); do [ "$p" = "$$" ] && continue; cl=$(tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null); case "$cl" in "/bin/bash -c "*) continue;; esac
  for port in "$@"; do case "$cl" in *"python -m vllm.entrypoints.openai.api_server "*"--port $port "*) CH=""; for c in $(ls /proc | grep -E '^[0-9]+$'); do [ "$(awk '{print $4}' /proc/$c/stat 2>/dev/null)" = "$p" ] && CH="$CH $c"; done; kill -TERM $p $CH 2>/dev/null; log "杀 server :$port pid $p";; esac; done; done; sleep 25; }
wait_free(){ local g W; for g in 5 7; do W=0; until [ "$(gpu_used $g)" -lt 2000 ]; do sleep 30; W=$((W+1)); [ $W -gt 60 ] && { log "GPU$g 显存没空出来($(gpu_used $g) MiB)"; return 1; }; done; done; return 0; }
chain_dir(){ case $1 in B1) echo $PWD/runs/evolve_x3b;; *) echo $X/evolve_$1;; esac; }
cand_states(){ local c d i f; for c in "$@"; do d=$(chain_dir $c); for i in $(seq -w 1 12); do f=$d/steps/step_00$i/candidate_skill.md; [ -f $f ] || continue; [ $(ls runs/rerun/x17pc_${c}_c$i/k*/eval_summary.json 2>/dev/null | wc -l) -ge 8 ] && continue; echo -n " x17pc_${c}_c$i=$f"; done; done; }
heldout(){ local STS="$1"; [ -z "$(echo $STS)" ] && { log "没有要量的态"; return 0; }; wait_free || return 1; log "held-out @GPU5+7:$(echo $STS | wc -w) 个态"
  HO_PORT_BASE=8030 PREFIX_FLAG=--enable-prefix-caching venv/bin/python scripts_ours/x14_heldout.py --gpus 5 7 --kmax 8 --maxfail 100 --states $STS --init-tag x17pc_init_d12 --marker X18_MEAS >> runs/logs/x17_pc_audit.log 2>&1; kill_ports 8030 8031; log "held-out 完"; }
log "测量脚本启动:等 F 对接力 X17_CLEAN_DONE"
until grep -q "X17_CLEAN_DONE" runs/logs/x17_clean_next.log 2>/dev/null; do sleep 600; done; sleep 60; kill_ports 8104 8141 8142 8030 8031
log "== A:原版三链候选"; heldout "$(cand_states B1 B2 B3)" || { log "A 失败 X18_MEASURE_STOP"; exit 1; }
log "== B:F32 三链候选"; heldout "$(cand_states F32_44 F32_45 F32_43)" || { log "B 失败 X18_MEASURE_STOP"; exit 1; }
log "== D:E1(val k=8 重判)B / F1 / F32 九链"; wait_free || exit 1
env -u http_proxy -u https_proxy CUDA_VISIBLE_DEVICES=5 setsid nohup $VPY -m vllm.entrypoints.openai.api_server --model /remote-home/ziyesong/models/Qwen3.5-4B --served-model-name Qwen/Qwen3.5-4B --host 127.0.0.1 --port 8140 --max-model-len 131072 --gpu-memory-utilization 0.90 --enable-prefix-caching > runs/logs/x18_e1_vllm_8140.log 2>&1 < /dev/null &
W=0; until up 8140; do sleep 20; W=$((W+1)); [ $W -gt 60 ] && { log "E1 4B 起服超时 X18_MEASURE_STOP"; exit 1; }; done
export TARGET_QWEN_CHAT_BASE_URL=http://127.0.0.1:8140/v1 QWEN_CHAT_API_KEY=dummy TARGET_QWEN_CHAT_TEMPERATURE=0.7 no_proxy=127.0.0.1,localhost NO_PROXY=127.0.0.1,localhost BOC_DRAW_PARALLEL=4
ST2=""; for c in B1 B2 B3 F1_44 F1_45 F1_43 F32_44 F32_45 F32_43; do d=$(chain_dir $c); [ -d $d/steps ] || continue
  [ -f $d/best_k8.json ] || venv/bin/python scripts_ours/x17_best_of_chain.py $d --bench ssb --port 8140 --k 8 >> runs/logs/x17_best_of_chain.log 2>&1
  [ -f $d/best_k8.json ] || { log "E1 $c 失败"; continue; }
  log "E1 $c: $(python3 -c "import json;d=json.load(open('$d/best_k8.json'));print(d['endpoint'],d['endpoint_score'],'->',d['best'],d['best_score'])" 2>/dev/null)"
  python3 -c "import json,sys;d=json.load(open('$d/best_k8.json'));sys.exit(0 if not d['best_is_endpoint'] else 1)" && ST2="$ST2 x17pc_${c}_e1=$(python3 -c "import json;print(json.load(open('$d/best_k8.json'))['best_skill'])")"; done
kill_ports 8140; heldout "$ST2"
venv/bin/python scripts_ours/phase17_pc_audit_analyze.py > runs/analysis/phase17_pc_audit_latest.txt 2>&1
log "X18_MEASURE_DONE(GPU 5/7 已空)"
