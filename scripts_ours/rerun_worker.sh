#!/bin/bash
# 候选重跑 worker:轮询 evolve_r1/steps/,每发现一个 candidate_skill.md 就对它跑 k=8
# (走 GPU6 的 replica,port 8002)。进化结束且全部候选处理完后自动退出。
set -u
source /remote-home/ziyesong/SkillTriage/scripts_ours/env.sh
export RERUN_TARGET_URL=http://127.0.0.1:8002/v1
STEPS=$ST/runs/evolve_r1/steps
while true; do
  did_work=0
  for d in $(ls -d $STEPS/step_* 2>/dev/null | sort); do
    s=$(basename $d | sed 's/step_//')
    SKILL=$d/candidate_skill.md
    TAG=cand_$s
    # candidate 文件存在,且该 step 已完成(step_record.json 落盘)才处理,避免读到半成品
    test -f "$SKILL" || continue
    test -f "$d/step_record.json" || continue
    if [ ! -f $ST/runs/rerun/$TAG/k8/eval_summary.json ]; then
      echo "[worker] rerunning $TAG"
      bash $ST/scripts_ours/rerun_k8.sh "$SKILL" "$TAG" && echo "[worker] $TAG DONE"
      did_work=1
    fi
  done
  # 退出条件:trainer 不在了,且所有已存在的 candidate 都处理完
  if ! pgrep -f "train[.]py --config" >/dev/null 2>&1; then
    pending=0
    for d in $(ls -d $STEPS/step_* 2>/dev/null); do
      s=$(basename $d | sed 's/step_//')
      test -f "$d/candidate_skill.md" && test -f "$d/step_record.json" \
        && test ! -f $ST/runs/rerun/cand_$s/k8/eval_summary.json && pending=1
    done
    [ "$pending" = "0" ] && { echo "[worker] all candidates done, trainer gone -> exit"; break; }
  fi
  [ "$did_work" = "0" ] && sleep 30
done
