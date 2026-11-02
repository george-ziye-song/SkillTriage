#!/bin/bash
# 通用看门狗 v4(10-27 10:30:35B max-model-len 262144,与 B 系列一致;131072 会把长轨迹的 analyst minibatch 丢掉,B2 没这个损失)(10-27 06:30 再加 --enforce-eager:去 custom allreduce 后 2 h 又崩,两 rank 都崩过,不是单卡坏)(10-27:35B 加 --disable-custom-all-reduce,根因 = TP worker CUDA illegal memory access,每小时崩一次):35B :8104(5+7)与给定的 4B 列表("gpu:port ...")任一死了就重起(每 2 分钟查);看到 runs/x14/WATCHDOG_STOP_<tag> 就退出。
# 用法:x17_stack_watchdog.sh <tag> "5:8141 7:8142"
cd /remote-home/ziyesong/SkillTriage; TAG=$1; LIST="$2"; VPY=/remote-home/share/data116/ziyesong/miniconda3/envs/oprd_repro/bin/python; L=runs/logs/x17_watchdog_${TAG}.log
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*" >> $L; }
up(){ curl -s --noproxy '*' --max-time 5 http://127.0.0.1:$1/v1/models 2>/dev/null | grep -q Qwen; }
alive(){ local d; for d in /proc/[0-9]*; do tr '\0' ' ' < $d/cmdline 2>/dev/null | grep -q "^[^ ]*python -m vllm.entrypoints.openai.api_server .*--port $1 " && return 0; done; return 1; }
rm -f runs/x14/WATCHDOG_STOP_$TAG; log "看门狗启动 $TAG [$LIST]"
while [ ! -f runs/x14/WATCHDOG_STOP_$TAG ]; do
  if ! up 8104 && ! alive 8104; then log "35B 死,重起"; env -u http_proxy -u https_proxy CUDA_VISIBLE_DEVICES=5,7 setsid nohup $VPY -m vllm.entrypoints.openai.api_server --model /remote-home/ziyesong/models/Qwen3.5-35B-A3B --served-model-name Qwen/Qwen3.5-35B-A3B --host 127.0.0.1 --port 8104 --max-model-len 262144 --tensor-parallel-size 2 --gpu-memory-utilization 0.60 --disable-custom-all-reduce --enforce-eager >> runs/logs/x17_vllm_8104_${TAG}.log 2>&1 < /dev/null & sleep 600; fi
  for gp in $LIST; do g=${gp%%:*}; p=${gp##*:}; if ! up $p && ! alive $p; then log "4B :$p 死,重起"; env -u http_proxy -u https_proxy CUDA_VISIBLE_DEVICES=$g setsid nohup $VPY -m vllm.entrypoints.openai.api_server --model /remote-home/ziyesong/models/Qwen3.5-4B --served-model-name Qwen/Qwen3.5-4B --host 127.0.0.1 --port $p --max-model-len 131072 --gpu-memory-utilization 0.30 >> runs/logs/x17_vllm_${p}_${TAG}.log 2>&1 < /dev/null & sleep 200; fi; done
  sleep 120; done; log "看门狗退出 $TAG"
