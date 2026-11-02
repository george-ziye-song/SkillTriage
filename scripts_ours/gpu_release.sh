#!/bin/bash
# 释放我们占着的卡:gpu_release.sh <g> [<g> ...];不带参数 = 全部释放。真正起 server 之前必须先调它。
D=/remote-home/ziyesong/SkillTriage/runs/gpu_grab
[ $# -eq 0 ] && set -- $(ls $D/held_*.pid 2>/dev/null | sed 's/.*held_\([0-9]*\).pid/\1/')
for g in "$@"; do f=$D/held_$g.pid; [ -f $f ] || { echo "GPU$g: 没占"; continue; }
  p=$(cat $f); kill $p 2>/dev/null; for i in 1 2 3 4 5 6 7 8 9 10; do kill -0 $p 2>/dev/null || break; sleep 1; done
  kill -9 $p 2>/dev/null; rm -f $f; echo "GPU$g: 已释放(pid $p),现在占用 $(nvidia-smi --query-gpu=memory.used --format=csv,noheader -i $g)"; done
