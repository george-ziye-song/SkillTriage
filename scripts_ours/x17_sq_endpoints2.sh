#!/bin/bash
# §3.3 五链终点 held-out(test 1400 × k=8,开 caching):x17_sq_endpoints2.sh <gpu> <port>;跑完接着重起 pc 审计(GPU 7)
cd /remote-home/ziyesong/SkillTriage; GPU=$1; PORT=$2; VPY=/remote-home/share/data116/ziyesong/miniconda3/envs/oprd_repro/bin/python; X=$PWD/runs/x14; SB=$PWD/runs/repo_sandbox; L=runs/logs/x17_sq_endpoints2.log
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*" >> $L; }
bash scripts_ours/gpu_release.sh $GPU >/dev/null 2>&1; sleep 5
env -u http_proxy -u https_proxy CUDA_VISIBLE_DEVICES=$GPU setsid nohup $VPY -m vllm.entrypoints.openai.api_server --model /remote-home/ziyesong/models/Qwen3.5-4B --served-model-name Qwen/Qwen3.5-4B --host 127.0.0.1 --port $PORT --max-model-len 131072 --gpu-memory-utilization 0.90 --enable-prefix-caching > runs/logs/x17_sqep2_vllm_$PORT.log 2>&1 < /dev/null &
W=0; until curl -s --noproxy '*' --max-time 3 http://127.0.0.1:$PORT/v1/models 2>/dev/null | grep -q Qwen; do sleep 20; W=$((W+1)); grep -q "raise ValueError\|WorkerProc failed" runs/logs/x17_sqep2_vllm_$PORT.log && { log "起服报错"; exit 4; }; [ $W -gt 60 ] && { log "起服超时"; exit 4; }; done; log "4B :$PORT GPU$GPU 就绪(caching)"
export TARGET_QWEN_CHAT_BASE_URL=http://127.0.0.1:$PORT/v1 QWEN_CHAT_API_KEY=dummy TARGET_QWEN_CHAT_TEMPERATURE=0.7 no_proxy=127.0.0.1,localhost NO_PROXY=127.0.0.1,localhost
OPTS="model.optimizer_backend=qwen_chat model.target_backend=qwen_chat model.optimizer=Qwen/Qwen3.5-9B model.target=Qwen/Qwen3.5-4B model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled model.optimizer_qwen_chat_thinking_mode=disabled env.split_mode=split_dir env.split_dir=$PWD/runs/searchqa_split_official"
for n in SQ_A44 SQ_A45 SQb12_43 SQb12_44 SQb12_45; do f=$X/evolve_$n/skills/skill_v0040.md; [ -f $f ] || { log "$n 无终点,跳过"; continue; }
  for k in 1 2 3 4 5 6 7 8; do OUT=$PWD/runs/rerun_sq/sq_${n}_full/k$k; [ -f $OUT/eval_summary.json ] && continue; rm -rf $OUT
    venv/bin/python $SB/scripts/eval_only.py --config $SB/configs/searchqa/default.yaml --skill $f --split test --cfg-options $OPTS env.out_root=$OUT > runs/logs/p17_sq_${n}_k$k.log 2>&1
    log "$n k$k hard=$(python3 -c "import json;print(json.load(open('$OUT/eval_summary.json'))['hard'])" 2>/dev/null) n=$(wc -l < $OUT/results.jsonl 2>/dev/null) infra=$(grep -c 'task-timeout\|llm-call-failed' $OUT/results.jsonl 2>/dev/null)"; done; done
for p in $(ls /proc | grep -E '^[0-9]+$'); do [ "$p" = "$$" ] && continue; tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null | grep -q "^[^ ]*python -m vllm.entrypoints.openai.api_server .*--port $PORT " && { CH=""; for c in $(ls /proc | grep -E '^[0-9]+$'); do [ "$(awk '{print $4}' /proc/$c/stat 2>/dev/null)" = "$p" ] && CH="$CH $c"; done; kill -TERM $p $CH 2>/dev/null; sleep 20; kill -9 $p $CH 2>/dev/null; log "停 :$PORT pid=$p"; }; done
sleep 10; log "X17_SQ_ENDPOINTS2_DONE;GPU$GPU $(nvidia-smi --query-gpu=memory.used --format=csv,noheader -i $GPU)"
# 接着重起 pc 审计(可续)
PREFIX_FLAG=--enable-prefix-caching nohup venv/bin/python scripts_ours/x14_heldout.py --gpus $GPU --kmax 8 --maxfail 100 --states x17pc_Bseg43_end=$X/evolve_Bseg43/skills/skill_v0012.md x17pc_Bseg44v2_end=$X/evolve_Bseg44v2/skills/skill_v0012.md x17pc_Bseg45v2_end=$X/evolve_Bseg45v2/skills/skill_v0012.md x17pc_B12_end=$X/evolve_B12/skills/skill_v0012.md x17pc_B2_end=$X/evolve_B2/skills/skill_v0012.md x17pc_B3_end=$X/evolve_B3/skills/skill_v0012.md --init-tag x17pc_init_d12 --marker X17_PC_AUDIT >> runs/logs/x17_pc_audit.log 2>&1 &
log "pc 审计重起"
