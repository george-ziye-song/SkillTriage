#!/bin/bash
# phase17 §六.1:prefix caching A/B(GPU 5):同一长 skill 状态(SQbseg43 终点 56KB)在 test 400 × 1 draw 的墙钟,默认(enable_prefix_caching=False)vs --enable-prefix-caching
cd /remote-home/ziyesong/SkillTriage; GPU=5; PORT=8109; VPY=/remote-home/share/data116/ziyesong/miniconda3/envs/oprd_repro/bin/python; SB=$PWD/runs/repo_sandbox; L=runs/logs/x17_prefix_ab.log
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*" >> $L; }
SKILL=$PWD/runs/x14/evolve_SQbseg43/skills/skill_v0040.md
export TARGET_QWEN_CHAT_BASE_URL=http://127.0.0.1:$PORT/v1 QWEN_CHAT_API_KEY=dummy TARGET_QWEN_CHAT_TEMPERATURE=0.7 no_proxy=127.0.0.1,localhost NO_PROXY=127.0.0.1,localhost
OPTS="model.optimizer_backend=qwen_chat model.target_backend=qwen_chat model.optimizer=Qwen/Qwen3.5-9B model.target=Qwen/Qwen3.5-4B model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled model.optimizer_qwen_chat_thinking_mode=disabled env.split_mode=split_dir env.split_dir=$PWD/runs/searchqa_split_ho400"
bash scripts_ours/gpu_release.sh $GPU >/dev/null 2>&1; sleep 5
for MODE in off on; do
  if [ $MODE = on ]; then FLAG="--enable-prefix-caching"; else FLAG="--no-enable-prefix-caching"; fi
  env -u http_proxy -u https_proxy CUDA_VISIBLE_DEVICES=$GPU setsid nohup $VPY -m vllm.entrypoints.openai.api_server --model /remote-home/ziyesong/models/Qwen3.5-4B --served-model-name Qwen/Qwen3.5-4B --host 127.0.0.1 --port $PORT --max-model-len 131072 --gpu-memory-utilization 0.90 $FLAG > runs/logs/x17_prefix_vllm_$MODE.log 2>&1 < /dev/null &
  W=0; until curl -s --noproxy '*' --max-time 3 http://127.0.0.1:$PORT/v1/models 2>/dev/null | grep -q Qwen; do sleep 15; W=$((W+1)); grep -q "WorkerProc failed\|Error\|error" runs/logs/x17_prefix_vllm_$MODE.log && { log "$MODE: 起服报错 $(grep -m1 'Error\|error' runs/logs/x17_prefix_vllm_$MODE.log | cut -c1-200)"; break; }; [ $W -gt 40 ] && { log "$MODE: 起服超时"; break; }; done
  if curl -s --noproxy '*' --max-time 3 http://127.0.0.1:$PORT/v1/models 2>/dev/null | grep -q Qwen; then
    log "$MODE: server 就绪 $(grep -o 'enable_prefix_caching=[A-Za-z]*' runs/logs/x17_prefix_vllm_$MODE.log | head -1)"
    for rep in 1 2; do OUT=$PWD/runs/prefix_ab/${MODE}_r$rep; rm -rf $OUT; T0=$(date +%s)
      venv/bin/python $SB/scripts/eval_only.py --config $SB/configs/searchqa/default.yaml --skill $SKILL --split test --cfg-options $OPTS env.out_root=$OUT > runs/logs/x17_prefix_eval_${MODE}_r$rep.log 2>&1
      T1=$(date +%s); log "$MODE r$rep: 400×1 墙钟 $((T1-T0)) s,hard=$(python3 -c "import json;print(json.load(open('$OUT/eval_summary.json'))['hard'])" 2>/dev/null) n=$(wc -l < $OUT/results.jsonl 2>/dev/null) infra=$(grep -c 'task-timeout\|llm-call-failed' $OUT/results.jsonl 2>/dev/null)"; done
    grep -o "prefix cache hit rate[^,]*\|Prefix cache hit rate[^,]*" runs/logs/x17_prefix_vllm_$MODE.log | tail -1 | xargs -I{} echo "[$(date '+%m-%d %H:%M:%S')] $MODE: {}" >> $L
  fi
  for p in $(ls /proc | grep -E '^[0-9]+$'); do [ "$p" = "$$" ] && continue; tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null | grep -q "^[^ ]*python -m vllm.entrypoints.openai.api_server .*--port $PORT " && { CH=""; for c in $(ls /proc | grep -E '^[0-9]+$'); do [ "$(awk '{print $4}' /proc/$c/stat 2>/dev/null)" = "$p" ] && CH="$CH $c"; done; kill -TERM $p $CH 2>/dev/null; sleep 20; kill -9 $p $CH 2>/dev/null; }; done; sleep 10
done
setsid nohup $VPY scripts_ours/gpu_holder.py $GPU 70 > runs/gpu/holder_$GPU.log 2>&1 < /dev/null & sleep 3
for p in $(ls /proc | grep -E '^[0-9]+$'); do tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null | grep -q "gpu_holder.py $GPU " && echo $p > runs/gpu_grab/held_$GPU.pid; done
log "X17_PREFIX_AB_DONE;GPU$GPU 重新占住(pid $(cat runs/gpu_grab/held_$GPU.pid 2>/dev/null))"
