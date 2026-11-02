#!/bin/bash
# 自动流水线 daemon v2(2026-09-14):在 v1 基础上把 vLLM server 纳入自愈
# 链条:确保 4 台 server → SSB 旧候选补重跑 + 进化 v2(evolve_ssb2)→ 新候选重跑 → m4/m5 → 刷新
# 教训内化:pid 用 $$ 自写;槽位判活按 tag 查 ps;server 每轮健康检查;结果有效性由 rerun_k8 护栏保证
set -u
trap 'echo "[trap] daemon EXIT code=$? at $(date +%H:%M:%S)" >> /remote-home/ziyesong/SkillTriage/runs/logs/auto_pipeline.log' EXIT
echo $$ > /remote-home/ziyesong/SkillTriage/runs/auto_pipeline.pid
source /remote-home/ziyesong/SkillTriage/scripts_ours/env.sh
cd $ST
VPY=/remote-home/share/data116/ziyesong/miniconda3/envs/oprd_repro/bin/python
SSBCFG=$SKILLOPT/configs/spreadsheetbench/default.yaml
SSB_OPTS="model.optimizer_backend=qwen_chat model.target_backend=qwen_chat \
model.optimizer=Qwen/Qwen3.5-9B model.target=Qwen/Qwen3.5-4B \
model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled model.optimizer_qwen_chat_thinking_mode=disabled \
env.split_dir=$ST/runs/ssb_split_official env.data_root=$ST/downloads/datasets/SpreadsheetBench/spreadsheetbench_verified_400"
SSB_SKILL0=$SKILLOPT/skillopt/envs/spreadsheetbench/skills/initial.md
EV1=$ST/runs/evolve_ssb     # v1:steps 1-7 有效(5 候选全 reject),8-12 饿死无效
EV2=$ST/runs/evolve_ssb2    # v2:本 daemon 启动,seed 43
TOTAL2=12

log() { echo "[$(date +%H:%M:%S)] $*"; }
alive() { test -f "$1" && kill -0 "$(cat $1)" 2>/dev/null; }

# ---- server 自愈:port gpu model maxlen ----
ensure_server() {
  local port=$1 gpu=$2 model=$3 maxlen=$4 util=${5:-0.90}
  curl -s --max-time 4 http://127.0.0.1:$port/v1/models >/dev/null 2>&1 && return 0
  alive runs/vllm_$port.pid && return 1   # 实例还在加载,勿重复拉起
  log "server :$port down -> relaunch on GPU$gpu ($model)"
  CUDA_VISIBLE_DEVICES=$gpu setsid nohup $VPY -m vllm.entrypoints.openai.api_server \
    --model /remote-home/ziyesong/models/$model --served-model-name Qwen/$model \
    --host 127.0.0.1 --port $port --max-model-len $maxlen --gpu-memory-utilization $util \
    >> runs/logs/vllm_${port}.log 2>&1 < /dev/null &
  echo $! > runs/vllm_$port.pid
  return 1   # 起服需数分钟,本轮不派活给它
}

evolve2_done() { test "$(ls $EV2/steps/step_*/step_record.json 2>/dev/null | wc -l)" -ge "$TOTAL2"; }

launch_evolve2() {
  log "launching SSB evolution v2 (seed 43, 6 epochs, target=8000)"
  TARGET_QWEN_CHAT_BASE_URL=http://127.0.0.1:8000/v1 \
  setsid nohup $PY $SKILLOPT/scripts/train.py --config $SSBCFG \
    --cfg-options $SSB_OPTS gradient.minibatch_size=2 train.num_epochs=6 train.seed=43 evaluation.eval_test=false \
    env.skill_init=$SSB_SKILL0 env.out_root=$EV2 \
    > runs/logs/evolve_ssb2.log 2>&1 < /dev/null &
  echo $! > runs/evolve_ssb2.pid
}

declare -A SLOT_PORT=( [1]=8002 [2]=8003 )
slot_busy() { local f=runs/slot$1.pid; test -f $f && ps -eo cmd | grep -F "scripts_ours/rerun_k8.sh" | grep -qF " $(cut -d' ' -f1 $f)"; }

rerun_tag() {
  local port=${SLOT_PORT[$3]}
  log "slot$3(:$port) rerun $1"
  RERUN_CFG=$SSBCFG RERUN_OPTS="$SSB_OPTS" RERUN_EXPECT=280 \
  RERUN_TARGET_URL=http://127.0.0.1:$port/v1 \
  setsid nohup bash $ST/scripts_ours/rerun_k8.sh "$2" "$1" \
    >> runs/logs/rerun_worker_$1.log 2>&1 < /dev/null &
  echo "$1 $!" > runs/slot$3.pid
}

tag_done() { test "$(ls runs/rerun/$1/k*/eval_summary.json 2>/dev/null | wc -l)" -ge 8; }

pending_tags() {
  tag_done ssb_init || echo "ssb_init $SSB_SKILL0"
  for s in 0001 0003 0004 0005 0006; do   # v1 的有效候选
    tag_done ssb_$s || echo "ssb_$s $EV1/steps/step_$s/candidate_skill.md"
  done
  for d in $(ls -d $EV2/steps/step_* 2>/dev/null | sort); do
    local s=$(basename $d | sed 's/step_//')
    test -f $d/step_record.json && test -f $d/candidate_skill.md || continue
    tag_done ssb2_$s || echo "ssb2_$s $d/candidate_skill.md"
  done
}

labels_pass() {
  # v1 候选:0 accepts,parent 恒为 ssb_init
  if tag_done ssb_init; then
    test -f runs/labels/status_ssb_init.json || $PY scripts_ours/m4_status.py --side runs/rerun/ssb_init --out runs/labels/status_ssb_init.json >> runs/logs/auto_pipeline.log 2>&1
    for s in 0001 0003 0004 0005 0006; do
      tag_done ssb_$s || continue
      test -f runs/labels/ssb_edit_$s.json || { log "label ssb_edit_$s"; $PY scripts_ours/m5_label.py --before runs/rerun/ssb_init --after runs/rerun/ssb_$s --out runs/labels/ssb_edit_$s.json >> runs/logs/auto_pipeline.log 2>&1; }
    done
  fi
  # v2 动态链
  local cur=ssb_init
  for d in $(ls -d $EV2/steps/step_* 2>/dev/null | sort); do
    local s=$(basename $d | sed 's/step_//'); local rec=$d/step_record.json
    test -f $rec || break
    test -f $d/candidate_skill.md || { grep -q '"action": "accept' $rec && cur=ssb2_$s; continue; }
    local tag=ssb2_$s
    if tag_done $cur && tag_done $tag; then
      test -f runs/labels/status_$cur.json || $PY scripts_ours/m4_status.py --side runs/rerun/$cur --out runs/labels/status_$cur.json >> runs/logs/auto_pipeline.log 2>&1
      test -f runs/labels/ssb2_edit_$s.json || { log "label ssb2_edit_$s (parent=$cur)"; $PY scripts_ours/m5_label.py --before runs/rerun/$cur --after runs/rerun/$tag --out runs/labels/ssb2_edit_$s.json >> runs/logs/auto_pipeline.log 2>&1; }
    fi
    grep -q '"action": "accept' $rec && cur=$tag
  done
}

while true; do
  # 0) server 自愈(8000 executor / 8001 9B / 8002 8003 replicas)
  ensure_server 8000 4 Qwen3.5-4B 65536; S0=$?
  ensure_server 8001 5 Qwen3.5-9B 262144 || true
  ensure_server 8002 6 Qwen3.5-4B 65536 || true
  ensure_server 8003 7 Qwen3.5-4B 65536 || true
  # 1) 进化 v2(仅当 8000 已就绪)
  if [ "${S0:-1}" = "0" ] && ! evolve2_done && ! alive runs/evolve_ssb2.pid; then launch_evolve2; fi
  # 2) 重跑槽位(仅当对应 server 就绪——rerun_k8 内部也会等)
  mapfile -t PEND < <(pending_tags)
  for slot in 1 2; do
    slot_busy $slot && continue
    for line in "${PEND[@]:-}"; do
      [ -z "$line" ] && continue
      tag=${line%% *}; skill=${line#* }
      grep -q "^$tag " runs/slot1.pid 2>/dev/null && slot_busy 1 && continue
      grep -q "^$tag " runs/slot2.pid 2>/dev/null && slot_busy 2 && continue
      rerun_tag "$tag" "$skill" $slot; break
    done
    mapfile -t PEND < <(pending_tags)
  done
  # 3) 标签 4) 心跳
  labels_pass
  $PY scripts_ours/status_report.py >> runs/logs/auto_pipeline.log 2>&1 || true
  nlab=$(ls runs/labels/ssb_edit_*.json runs/labels/ssb2_edit_*.json 2>/dev/null | wc -l)
  echo "$(date '+%m-%d %H:%M') ev2=$(ls $EV2/steps/step_*/step_record.json 2>/dev/null | wc -l)/$TOTAL2 pending=$(pending_tags | wc -l) labels=$nlab" > runs/auto_state.txt
  # 5) 完成:v2 进化完 + 无 pending + v1 5 个标签齐(v2 标签数取决于其候选数,不设死值)
  if evolve2_done && [ -z "$(pending_tags)" ] && [ "$(ls runs/labels/ssb_edit_*.json 2>/dev/null | wc -l)" -ge 5 ]; then
    log "PIPELINE COMPLETE"; break
  fi
  sleep 60
done
