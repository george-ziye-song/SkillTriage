#!/bin/bash
# SearchQA 六条复制链终点 held-out(test 1400 × k=8),循环:哪条链跑完就测哪条,六条齐了退出。用法:x16_sq_endpoints_loop.sh <gpu> <port>
cd /remote-home/ziyesong/SkillTriage; GPU=$1; PORT=$2; VPY=/remote-home/share/data116/ziyesong/miniconda3/envs/oprd_repro/bin/python; X=$PWD/runs/x14; SB=$PWD/runs/repo_sandbox; L=runs/logs/x16_sq_endpoints_loop.log
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*" >> $L; }
mark(){ n=$1; echo "ROUND_p16sq$(echo $n | sed 's/SQ\(bseg\|bstep\)\([0-9]*\)/\2\1/')_DONE"; }
bash scripts_ours/gpu_release.sh $GPU >/dev/null 2>&1
env -u http_proxy -u https_proxy CUDA_VISIBLE_DEVICES=$GPU setsid nohup $VPY -m vllm.entrypoints.openai.api_server --model /remote-home/ziyesong/models/Qwen3.5-4B --served-model-name Qwen/Qwen3.5-4B --host 127.0.0.1 --port $PORT --max-model-len 131072 --gpu-memory-utilization 0.90 ${PREFIX_FLAG:-} > runs/logs/x16_sqep_vllm_$PORT.log 2>&1 < /dev/null &
W=0; until curl -s --noproxy '*' --max-time 3 http://127.0.0.1:$PORT/v1/models 2>/dev/null | grep -q Qwen; do sleep 20; W=$((W+1)); grep -q "WorkerProc failed\|Error" runs/logs/x16_sqep_vllm_$PORT.log && { log "server :$PORT 起服报错"; exit 4; }; [ $W -gt 60 ] && { log "server :$PORT 起服超时"; exit 4; }; done; log "4B :$PORT GPU$GPU 就绪 $(grep -o 'enable_prefix_caching=[A-Za-z]*' runs/logs/x16_sqep_vllm_$PORT.log | head -1)"
export TARGET_QWEN_CHAT_BASE_URL=http://127.0.0.1:$PORT/v1 QWEN_CHAT_API_KEY=dummy TARGET_QWEN_CHAT_TEMPERATURE=0.7 no_proxy=127.0.0.1,localhost NO_PROXY=127.0.0.1,localhost
OPTS="model.optimizer_backend=qwen_chat model.target_backend=qwen_chat model.optimizer=Qwen/Qwen3.5-9B model.target=Qwen/Qwen3.5-4B model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled model.optimizer_qwen_chat_thinking_mode=disabled env.split_mode=split_dir env.split_dir=$PWD/runs/searchqa_split_official"
while :; do PEND=0; RAN=0
  for n in SQbseg43 SQbstep43 SQbseg44 SQbstep44 SQbseg45 SQbstep45; do f=$X/evolve_$n/skills/skill_v0040.md
    if ! { [ -f $X/$(mark $n) ] && [ -f $f ]; }; then PEND=$((PEND+1)); continue; fi
    for k in 1 2 3 4 5 6 7 8; do OUT=$PWD/runs/rerun_sq/sq_${n}_full/k$k; [ -f $OUT/eval_summary.json ] && continue; rm -rf $OUT; RAN=1
      venv/bin/python $SB/scripts/eval_only.py --config $SB/configs/searchqa/default.yaml --skill $f --split test --cfg-options $OPTS env.out_root=$OUT > runs/logs/p16_sq_${n}_k$k.log 2>&1
      log "$n k$k hard=$(python3 -c "import json;print(json.load(open('$OUT/eval_summary.json'))['hard'])" 2>/dev/null) n=$(wc -l < $OUT/results.jsonl 2>/dev/null) infra=$(grep -c 'task-timeout\|llm-call-failed\|Connection reset\|Broken pipe\|chat call failed' $OUT/results.jsonl 2>/dev/null)"; done; done
  [ $PEND -eq 0 ] && break; [ $RAN -eq 0 ] && { [ -f runs/x14/SUPERVISOR_STOP ] || ls runs/x14/*.FAILED >/dev/null 2>&1; } && { log "supervisor 停了,还有 $PEND 条链没完成,退出"; break; }
  [ $RAN -eq 0 ] && sleep 900; done
for p in $(ls /proc | grep -E '^[0-9]+$'); do [ "$p" = "$$" ] && continue; tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null | grep -q "^[^ ]*python -m vllm.entrypoints.openai.api_server .*--port $PORT " && { CH=""; for c in $(ls /proc | grep -E '^[0-9]+$'); do [ "$(awk '{print $4}' /proc/$c/stat 2>/dev/null)" = "$p" ] && CH="$CH $c"; done; kill -TERM $p $CH 2>/dev/null; sleep 20; kill -9 $p $CH 2>/dev/null; log "停 :$PORT pid=$p"; }; done
sleep 10; log "GPU$GPU 显存 $(nvidia-smi --query-gpu=memory.used --format=csv,noheader -i $GPU)"; log "P16_SQ_ENDPOINTS2_DONE"
