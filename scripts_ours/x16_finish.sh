#!/bin/bash
# SearchQA 收尾:三台 4B server(:8102 GPU3, :8104 GPU2, :8105 GPU7)并行。① A1 的 k-sweep 剩余 k19-32 分三段;② B1 的 held-out(k1-8)分三段;③ B1 的 k-sweep(k1-32)分三段。
cd /remote-home/ziyesong/SkillTriage; A1=$(cat runs/x16/tags_A1.txt); B1=$(cat runs/x16/tags_B1.txt)
for port in 8104 8105; do W=0; until curl -s --noproxy '*' --max-time 3 http://127.0.0.1:$port/v1/models 2>/dev/null | grep -q Qwen; do sleep 20; W=$((W+1)); [ $W -gt 60 ] && { echo "起服超时 :$port"; exit 4; }; done; done
echo "[$(date '+%m-%d %H:%M:%S')] 三台 server 就绪;阶段① A1 k19-32"
venv/bin/python scripts_ours/phase15_ksweep.py --bench sq --port 8102 --ks 19-23 --tags $A1 > runs/logs/x16_sq_A1_p1.log 2>&1 &
venv/bin/python scripts_ours/phase15_ksweep.py --bench sq --port 8104 --ks 24-28 --tags $A1 > runs/logs/x16_sq_A1_p2.log 2>&1 &
venv/bin/python scripts_ours/phase15_ksweep.py --bench sq --port 8105 --ks 29-32 --tags $A1 > runs/logs/x16_sq_A1_p3.log 2>&1 &
wait; echo "[$(date '+%m-%d %H:%M:%S')] X16_A1_SWEEP_DONE;阶段② B1 held-out k1-8"
venv/bin/python scripts_ours/phase15_ksweep.py --bench sqho --port 8102 --ks 1-3 --tags $B1 > runs/logs/x16_sqho_B1_p1.log 2>&1 &
venv/bin/python scripts_ours/phase15_ksweep.py --bench sqho --port 8104 --ks 4-6 --tags $B1 > runs/logs/x16_sqho_B1_p2.log 2>&1 &
venv/bin/python scripts_ours/phase15_ksweep.py --bench sqho --port 8105 --ks 7-8 --tags $B1 > runs/logs/x16_sqho_B1_p3.log 2>&1 &
wait; echo "[$(date '+%m-%d %H:%M:%S')] X16_B1_HO_DONE;阶段③ B1 k-sweep k1-32"
venv/bin/python scripts_ours/phase15_ksweep.py --bench sq --port 8102 --ks 1-11 --tags $B1 > runs/logs/x16_sq_B1_p1.log 2>&1 &
venv/bin/python scripts_ours/phase15_ksweep.py --bench sq --port 8104 --ks 12-22 --tags $B1 > runs/logs/x16_sq_B1_p2.log 2>&1 &
venv/bin/python scripts_ours/phase15_ksweep.py --bench sq --port 8105 --ks 23-32 --tags $B1 > runs/logs/x16_sq_B1_p3.log 2>&1 &
wait; echo "[$(date '+%m-%d %H:%M:%S')] X16_FINISH_DONE"
