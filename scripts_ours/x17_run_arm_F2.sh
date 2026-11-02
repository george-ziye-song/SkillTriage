#!/bin/bash
# "原版 + k" 臂(10-26 用户:与原版 SkillOpt 唯一差别 = selection 每题采样数):repo_b35k32 = repo_b35 原版 + evaluation.gate_k(+ 两台 4B 轮询的后端文件)。
# 用法:x17_run_arm_b35k32.sh <seed> <opt_port> <tgt_port> <out_dir> [k=32];环境 TARGET_URLS_OVERRIDE=url1,url2 可指定多台 4B;其余与 x14_run_arm.sh b35 完全一致。
set -e
ST=/remote-home/ziyesong/SkillTriage; SEED=$1; OPT_PORT=$2; TGT_PORT=$3; OUT=$4; K=${5:-32}
PY=$ST/venv/bin/python; REPO=$ST/runs/x17/repo_b35k32; OPTMODEL=Qwen/Qwen3.5-35B-A3B
export no_proxy=127.0.0.1,localhost NO_PROXY=127.0.0.1,localhost QWEN_CHAT_API_KEY=dummy
export TARGET_QWEN_CHAT_BASE_URL=${TARGET_URLS_OVERRIDE:-http://127.0.0.1:$TGT_PORT/v1} OPTIMIZER_QWEN_CHAT_BASE_URL=http://127.0.0.1:$OPT_PORT/v1
export SKILLTRIAGE_ANALYST_CRASH_LOG=$OUT/analyst_crash.jsonl
export OPTIMIZER_QWEN_CHAT_TIMEOUT_SECONDS=${OPTIMIZER_QWEN_CHAT_TIMEOUT_SECONDS:-1800}   # 10-26:默认 300 s 会在 35B 共用时超时断开
bash $ST/scripts_ours/dataset_gate.sh || { echo "数据集门未过,拒绝开跑"; exit 3; }
EXTRA_PORTS=$(echo "${TARGET_URLS_OVERRIDE:-}" | grep -oE ':[0-9]+/' | tr -d ':/' | tr '\n' ' ')
for p in $OPT_PORT $TGT_PORT $EXTRA_PORTS; do
  W=0; until curl -s --noproxy '*' --max-time 3 http://127.0.0.1:$p/v1/models 2>/dev/null | grep -q Qwen; do sleep 30; W=$((W+1)); [ $W -gt 80 ] && { echo "server :$p 起服超时"; exit 4; }; done
  echo "[$(date '+%m-%d %H:%M:%S')] server :$p 就绪"
done
OPTS="model.optimizer_backend=qwen_chat model.target_backend=qwen_chat model.optimizer=$OPTMODEL model.target=Qwen/Qwen3.5-4B \
model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled model.optimizer_qwen_chat_thinking_mode=disabled \
env.split_dir=$ST/runs/ssb_split_official env.data_root=$ST/downloads/datasets/SpreadsheetBench/spreadsheetbench_verified_400"
mkdir -p $OUT; MD5=$(md5sum $REPO/skillopt/envs/spreadsheetbench/skills/initial.md | cut -c1-32)
cat > $OUT/README.md <<EOR
# 臂 $( [ "$K" = "1" ] && echo F1 || echo F$K )(seed $SEED)—— phase18_plan §二 的 15 因素(与 B 系列只差标注的格)
| # | 因素 | 值 |
|---|---|---|
| 1 | 场地 | SSB train 80 / val 40 / test 280(剔 DIRTY35 → 245) |
| 2 | optimizer / executor | Qwen3.5-35B-A3B(TP=2,vLLM 0.19.1,**max-model-len 262144 与 B 系列一致**,thinking 关,T=0.7;server 加 --disable-custom-all-reduce --enforce-eager 只为稳定)/ Qwen3.5-4B(T=0.7,multi,max_turns=30,exec_timeout 1800;**serving 与 B 系列不同**:两台 0.30 显存轮询共用而非一台 0.90 独占,训练 task-timeout 率因此比 B 低,是 F vs B 的已知 confound,F32 vs F1 之间相同) |
| 3 | 步数 | 12(train.num_epochs=6,steps_per_epoch=2) |
| 4 | edit_budget | 4,cosine 衰减到 2(原版默认) |
| 5 | slow update | 开(每 epoch 末,slow_update_samples=8,force_accept;原版默认) |
| 6 | step_buffer | 每 epoch 清空(原版默认) |
| 7 | harness 代码 | runs/x17/repo_b35k32 = 原版 repo_b35 + gate_k/ref_retest 两个开关(多采样路径;k=1 也走它) |
| 8 | gate 每题采样 k | **$K**(evaluation.gate_k=$K:baseline / 候选 / slow gate 的 selection 评估每题采 k 次取均值) |
| 9 | 参照分 | **每步新鲜重测,与候选同 k**(evaluation.ref_retest=1;新鲜分只用于本步判决,不写入任何状态的记录分) |
| 10 | 判决规则 | 严格 >(平局拒;原版默认) |
| 11 | 判决单位 m | 1 步 |
| 12 | 终点规则 | 链上接受态里记录分最高(原版 best_skill 规则;记录分 = 被收那步的候选分,init = 开跑前按本臂 k 测一次) |
| 13 | 每步候选数 N | 1 |
| 14 | 训练侧 caching | 关 |
| 15 | held-out 协议 | 245 × k=8,开 caching,同日 init,两口径,sign-flip N=20000 |
- 初始 skill:$REPO/skillopt/envs/spreadsheetbench/skills/initial.md(md5 $MD5,与 B 系列同一份)
- 每步 gate 采样:40 × $K × 2 = $((80*K)) 次;落盘:selection_eval(+_k/k{i})= 候选每题每次,ref_retest(+_k/k{i})= 参照每题每次
- 代码 diff(vs 原版 repo_b35,只在 trainer.py / config.py / 两个后端文件):见 $OUT/code_diff.txt
EOR
{ diff $ST/runs/x3/repo_b35/skillopt/engine/trainer.py $REPO/skillopt/engine/trainer.py; diff $ST/runs/x3/repo_b35/skillopt/config.py $REPO/skillopt/config.py; } > $OUT/code_diff.txt || true   # diff 有差异时返回 1,set -e 下必须 || true(12:45 的启动就是这么静默死的)
echo "[$(date '+%m-%d %H:%M:%S')] 臂 bref(原版 + 参照重测 + slow update) seed=$SEED gate_k=$K 开跑:optimizer=$OPTMODEL :$OPT_PORT, executor=4B $TARGET_QWEN_CHAT_BASE_URL -> $OUT ${EXTRA2:-}"
$PY $REPO/scripts/train.py --config $REPO/configs/spreadsheetbench/default.yaml --cfg-options $OPTS \
  gradient.minibatch_size=2 train.num_epochs=6 train.seed=$SEED evaluation.eval_test=false \
  optimizer.slow_update_samples=8 env.exec_timeout=1800 evaluation.gate_k=$K evaluation.ref_retest=1 \
  env.skill_init=$REPO/skillopt/envs/spreadsheetbench/skills/initial.md env.out_root=$OUT ${EXTRA2:-}
bash $ST/scripts_ours/check_dataset_pristine.sh || echo "**跑完复核:数据集不 pristine**"
echo "[$(date '+%m-%d %H:%M:%S')] X17_ARM_DONE bref_k$K seed=$SEED"
