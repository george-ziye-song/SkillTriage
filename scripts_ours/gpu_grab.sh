#!/bin/bash
# GPU 占卡循环:允许的卡里谁空(显存 < FREE_MB)就派 gpu_holder 占 HOLD_GB。
#   总数(holder + INUSE)≥ WAKE_AT → 写 READY2(唤醒/开跑用),继续占;≥ NEED(上限)→ 写 READY 退出(holder 继续占着)。
#   NEED / WAKE_AT 在 runs/gpu_grab/ 下同名文件,可随时改;INUSE 里列的卡(已交给 server)不再碰。
# 状态:runs/gpu_grab/{grab.log,held_<g>.pid,READY2,READY};释放某张卡的 holder 用 gpu_release.sh <g>。
ST=/remote-home/ziyesong/SkillTriage; D=$ST/runs/gpu_grab
PY=/remote-home/share/data116/ziyesong/miniconda3/envs/oprd_repro/bin/python
ALLOWED="${ALLOWED:-3 5 6 7}"; HOLD_GB="${HOLD_GB:-70}"; FREE_MB="${FREE_MB:-1500}"; POLL="${POLL:-20}"
echo $$ > $D/grab.pid
log(){ echo "$(date '+%m-%d %H:%M:%S') $*" >> $D/grab.log; }
log "启动 grab: ALLOWED=[$ALLOWED] HOLD=${HOLD_GB}GB FREE<${FREE_MB}MB NEED(上限)=$(cat $D/NEED 2>/dev/null) WAKE_AT=$(cat $D/WAKE_AT 2>/dev/null)"
while true; do
  NEED=$(cat $D/NEED 2>/dev/null || echo 4); WAKE=$(cat $D/WAKE_AT 2>/dev/null || echo 2); INUSE=" $(cat $D/INUSE 2>/dev/null | xargs) "
  held=0; held_list=""
  for g in $ALLOWED; do
    f=$D/held_$g.pid
    if [ -f $f ] && kill -0 $(cat $f) 2>/dev/null; then held=$((held+1)); held_list="$held_list $g"; else rm -f $f; fi
  done
  inuse_n=$(echo $INUSE | wc -w); total=$(echo "$held_list $INUSE" | tr ' ' '\n' | grep -c .)   # holder ∪ inuse 去重后的张数
  total=$(echo "$held_list $INUSE" | tr ' ' '\n' | grep . | sort -u | wc -l)
  if [ $total -ge $WAKE ] && [ ! -f $D/READY2 ]; then echo "$held_list" | xargs > $D/READY2; log "已有 $total 张(holder[$held_list] + inuse[$INUSE]) ≥ WAKE_AT=$WAKE → READY2"; fi
  if [ $total -ge $NEED ]; then echo "$held_list" | xargs > $D/READY; log "达到上限 $total/$NEED:holder[$held_list] + inuse[$INUSE] → READY,退出"; exit 0; fi
  for g in $ALLOWED; do
    case "$INUSE" in *" $g "*) continue;; esac
    [ -f $D/held_$g.pid ] && kill -0 $(cat $D/held_$g.pid) 2>/dev/null && continue
    used=$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits -i $g 2>/dev/null | tr -d ' ')
    [ -z "$used" ] && continue
    if [ "$used" -lt "$FREE_MB" ]; then
      nohup $PY $ST/scripts_ours/gpu_holder.py $g $HOLD_GB >> $D/holder_$g.log 2>&1 &
      hp=$!; ok=0
      for i in $(seq 1 24); do sleep 5; grep -q "pid=$hp" $D/holder_$g.log 2>/dev/null && { ok=1; break; }; kill -0 $hp 2>/dev/null || break; done
      if [ $ok = 1 ]; then echo $hp > $D/held_$g.pid; held=$((held+1)); log "GPU$g 空闲(${used}MB) → 已占 ${HOLD_GB}GB pid=$hp(holder $held 张 + inuse $inuse_n)"
      else log "GPU$g 空闲但占用失败(可能被抢先),稍后再试"; fi
      [ $(echo "$held_list $g $INUSE" | tr ' ' '\n' | grep . | sort -u | wc -l) -ge $NEED ] && break
    fi
  done
  sleep $POLL
done
