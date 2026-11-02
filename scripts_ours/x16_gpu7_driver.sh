#!/bin/bash
# GPU 7 串行:① 4B searchqa server :8105 → 已跑完的 SearchQA 复制链终点 test 1400 × k=8;② 停 server;③ SSB held-out 审计 B(k5–8 + 补坏单元),单卡。
cd /remote-home/ziyesong/SkillTriage; VPY=/remote-home/share/data116/ziyesong/miniconda3/envs/oprd_repro/bin/python; X=$PWD/runs/x14; SB=$PWD/runs/repo_sandbox; L=runs/logs/x16_gpu7_driver.log
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*" >> $L; }
bash scripts_ours/gpu_release.sh 7 >/dev/null 2>&1
env -u http_proxy -u https_proxy CUDA_VISIBLE_DEVICES=7 setsid nohup $VPY -m vllm.entrypoints.openai.api_server --model /remote-home/ziyesong/models/Qwen3.5-4B --served-model-name Qwen/Qwen3.5-4B --host 127.0.0.1 --port 8105 --max-model-len 131072 --gpu-memory-utilization 0.90 > runs/logs/x16_sqep_vllm_8105.log 2>&1 < /dev/null &
W=0; until curl -s --noproxy '*' --max-time 3 http://127.0.0.1:8105/v1/models 2>/dev/null | grep -q Qwen; do sleep 20; W=$((W+1)); grep -q "WorkerProc failed\|Error" runs/logs/x16_sqep_vllm_8105.log && { log "server :8105 起服报错"; exit 4; }; [ $W -gt 60 ] && { log "server :8105 起服超时"; exit 4; }; done; log "4B :8105 就绪"
export TARGET_QWEN_CHAT_BASE_URL=http://127.0.0.1:8105/v1 QWEN_CHAT_API_KEY=dummy TARGET_QWEN_CHAT_TEMPERATURE=0.7 no_proxy=127.0.0.1,localhost NO_PROXY=127.0.0.1,localhost
OPTS="model.optimizer_backend=qwen_chat model.target_backend=qwen_chat model.optimizer=Qwen/Qwen3.5-9B model.target=Qwen/Qwen3.5-4B model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled model.optimizer_qwen_chat_thinking_mode=disabled env.split_mode=split_dir env.split_dir=$PWD/runs/searchqa_split_official"
for n in SQbseg43 SQbstep43 SQbseg44 SQbstep44 SQbseg45 SQbstep45; do f=$X/evolve_$n/skills/skill_v0040.md; [ -f $X/ROUND_p16sq$(echo $n | sed "s/SQ\(bseg\|bstep\)\([0-9]*\)/\2\1/")_DONE ] && [ -f $f ] || { log "$n 未完成,跳过"; continue; }
  for k in 1 2 3 4 5 6 7 8; do OUT=$PWD/runs/rerun_sq/sq_${n}_full/k$k; [ -f $OUT/eval_summary.json ] && continue; rm -rf $OUT
    venv/bin/python $SB/scripts/eval_only.py --config $SB/configs/searchqa/default.yaml --skill $f --split test --cfg-options $OPTS env.out_root=$OUT > runs/logs/p16_sq_${n}_k$k.log 2>&1
    log "$n k$k hard=$(python3 -c "import json;print(json.load(open('$OUT/eval_summary.json'))['hard'])" 2>/dev/null) n=$(wc -l < $OUT/results.jsonl 2>/dev/null)"; done; done
log "SQ 终点阶段结束"
for p in $(ls /proc | grep -E '^[0-9]+$'); do [ "$p" = "$$" ] && continue; tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null | grep -q "api_server.*--port 8105" && { CH=""; for c in $(ls /proc | grep -E '^[0-9]+$'); do [ "$(awk '{print $4}' /proc/$c/stat 2>/dev/null)" = "$p" ] && CH="$CH $c"; done; kill -TERM $p $CH 2>/dev/null; sleep 20; kill -9 $p $CH 2>/dev/null; log "停 :8105 pid=$p 子=$CH"; }; done
sleep 10; log "GPU7 显存 $(nvidia-smi --query-gpu=memory.used --format=csv,noheader -i 7)"
venv/bin/python scripts_ours/x14_heldout.py --gpus 7 --kmax 8 --maxfail 100 --states x16_Bseg43_end=$X/evolve_Bseg43/skills/skill_v0012.md x16_Bseg44v2_end=$X/evolve_Bseg44v2/skills/skill_v0012.md x16_Bseg45v2_end=$X/evolve_Bseg45v2/skills/skill_v0012.md x16_B12_end=$X/evolve_B12/skills/skill_v0012.md x16_B2_end=$X/evolve_B2/skills/skill_v0012.md x16_B3_end=$X/evolve_B3/skills/skill_v0012.md --init-tag x16_init_d12 --marker X16_HELDOUT_B >> runs/logs/x16_heldout_B.log 2>&1
log "X16_GPU7_DRIVER_DONE"
