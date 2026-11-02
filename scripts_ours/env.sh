# SkillTriage Phase 0 共享环境变量(与 phase0_setup.md §3/§6 对应)
export no_proxy=127.0.0.1,localhost
export NO_PROXY=127.0.0.1,localhost
export TARGET_QWEN_CHAT_BASE_URL=http://127.0.0.1:8000/v1     # executor: Qwen3.5-4B
export OPTIMIZER_QWEN_CHAT_BASE_URL=http://127.0.0.1:8001/v1  # editor:   Qwen3.5-9B
export QWEN_CHAT_API_KEY=dummy                                 # vLLM 不校验,占位
ST=/remote-home/ziyesong/SkillTriage
PY=$ST/venv/bin/python
SKILLOPT=$ST/downloads/repos/SkillOpt
CFG=$SKILLOPT/configs/livemathematicianbench/default.yaml
DATA=$ST/downloads/datasets/LiveMathematicianBench
SPLIT_OUT=$ST/runs/livemath_split_official
COMMON_OPTS="model.optimizer_backend=qwen_chat model.target_backend=qwen_chat \
model.optimizer=Qwen/Qwen3.5-9B model.target=Qwen/Qwen3.5-4B \
model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled model.optimizer_qwen_chat_thinking_mode=disabled \
env.split_mode=split_dir env.split_dir=$SPLIT_OUT"
