#!/bin/bash
# del_4(=del_mid)k=32 确认:after 侧 fresh 24×44,T=0.5;before 复用 pcfinal/init_full
# 用法:pc_del4_full.sh <k_from> <k_to> <port>
set -u
source /remote-home/ziyesong/SkillTriage/scripts_ours/env.sh
cd $ST
KF=$1; KT=$2; PORT=$3
export TARGET_QWEN_CHAT_BASE_URL=http://127.0.0.1:$PORT/v1
export TARGET_QWEN_CHAT_TEMPERATURE=0.5
CFG2=$SKILLOPT/configs/spreadsheetbench/default.yaml
BASEOPT="model.optimizer_backend=qwen_chat model.target_backend=qwen_chat model.optimizer=Qwen/Qwen3.5-9B model.target=Qwen/Qwen3.5-4B model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled model.optimizer_qwen_chat_thinking_mode=disabled env.split_dir=$ST/runs/pc/minisplit env.data_root=$ST/downloads/datasets/SpreadsheetBench/spreadsheetbench_verified_400"
for k in $(seq $KF $KT); do
  OUT=$ST/runs/pcfinal/del4_full/k$k
  test -f $OUT/eval_summary.json && continue
  until curl -s --noproxy '*' --max-time 3 http://127.0.0.1:$PORT/v1/models >/dev/null 2>&1; do sleep 30; done
  $PY $SKILLOPT/scripts/eval_only.py --config $CFG2 --skill runs/pc/skills/pc_del_4.md --split test \
    --cfg-options $BASEOPT env.out_root=$OUT >> runs/logs/del4_full_evals.log 2>&1
  M=$(wc -l < $OUT/results.jsonl 2>/dev/null || echo 0)
  F=$(grep -cE "llm-call-failed|task-timeout" $OUT/results.jsonl 2>/dev/null || true)
  { [ "$M" != "44" ] || [ "${F:-0}" -gt 0 ]; } && { echo "[del4] k$k invalid ($M/44 fails=$F), purge"; rm -rf $OUT; }
done
echo "[del4] range $KF-$KT DONE"
