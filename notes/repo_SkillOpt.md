# SkillOpt repo 深读笔记（工程 go/no-go）

> 本地路径：`/remote-home/ziyesong/SkillTriage/downloads/repos/SkillOpt/`（github.com/microsoft/SkillOpt 的 clone，含 v0.2.0 之后的 main）
> 许可证：**MIT**（LICENSE，Copyright 2026 Microsoft）。CI：ubuntu + Python 3.10/3.11/3.12 纯 pytest（.github/workflows/ci.yml），无任何内网步骤。
> 结论先行：**可跑、无 Azure 绑死、Qwen/openai_compatible 属实、edit 截获点每步自动落盘（观测模式零改码）**。Phase 0 go。

## 1. Backend 核实（engineering_plan 断言 ✅）

README.md "Adding a new backend" 一节原文列表：`openai_chat, claude_chat, qwen_chat, minimax_chat, copilot_chat, openai_compatible, codex_exec, claude_code_exec, cursor_exec, copilot_exec`。README News 亦写明 "multi-backend support (OpenAI / Azure / Claude / **Qwen** / MiniMax)"。

- **`openai_compatible`**（`skillopt/model/openai_compatible_backend.py`）：通用 backend，模块 docstring 明确点名 **vLLM / SGLang / TGI 自托管、Ollama、LiteLLM**、DeepSeek 等；只要 `OPENAI_COMPATIBLE_BASE_URL / API_KEY / MODEL`（api_key 可缺省为占位符），支持 `OPTIMIZER_*` / `TARGET_*` 前缀按角色分别配置。注意：**PyPI 0.2.0 wheel 不含它**（docs/guide/installation.md 明说 landed after that release）——必须源码安装，我们本来就用 clone，无影响。
- **`qwen_chat`**（`skillopt/model/qwen_backend.py`，613 行）：专为 OpenAI-compatible Qwen 端点写的 backend。`.env.example` 给的示例就是我们的目标场景：`QWEN_CHAT_BASE_URL=http://localhost:8000/v1`、`QWEN_CHAT_MODEL=Qwen/Qwen3.5-4B`；还处理了 vLLM 的 `chat_template_kwargs.enable_thinking` wire policy（`QWEN_CHAT_THINKING_MODE=server_default|enabled|disabled`，配置注释写"Pin disabled 复现发表的 non-thinking 数字"）。有 `tests/test_qwen_backend.py`。
- optimizer / target **两角色 backend 可独立设置**：YAML `model.optimizer_backend` / `model.target_backend`（configs/_base_/default.yaml L8-9），或环境变量 `OPTIMIZER_BACKEND` / `TARGET_BACKEND`（backend_config.py L51-52，白名单校验 L139-174）。模型名走 `model.optimizer` / `model.target`。
- vLLM 起服的推荐接法：executor 与 optimizer 都用 `qwen_chat`（或 `openai_compatible`），`OPTIMIZER_QWEN_CHAT_BASE_URL` / `TARGET_QWEN_CHAT_BASE_URL` 指向不同端口即可 4B/9B 分开部署。

## 2. Azure / 微软内部服务依赖排查（风险结论：低，可完全绕开）

- **默认值确实是 Azure**：`configs/_base_/default.yaml` `model.backend: azure_openai`、两角色默认 `openai_chat`；`openai_chat` backend = `skillopt/model/azure_openai.py`，默认 auth `azure_cli`。**但这只是默认配置，不是硬依赖**。
- 绕开路径有三条，全部在官方支持面内：
  1. 两角色都改 `qwen_chat`（首选，本地 vLLM）；
  2. 两角色都改 `openai_compatible`；
  3. 保留 `openai_chat` 但 `AZURE_OPENAI_AUTH_MODE=openai_compatible`（azure_openai.py L295-300：直接创建 plain `OpenAI(base_url=...)` client，无 Azure auth、无 api-version）。
- 依赖层面：requirements.txt 核心含 `azure-identity` / `azure-core`，但代码里 `from azure.identity import ...` 是 **lazy import，仅在 auth_mode ∈ {managed_identity, aad, azure_ad} 时触发**（azure_openai.py L219）；api_key / azure_cli(fallback) / openai_compatible 模式不 import。`configure_azure_openai()` 在 train() 里总会被调用，但只设全局变量，client 是首次使用才建——不用 openai_chat 就永远不会建。
- 无任何微软内网 endpoint、无 telemetry 上报；trainer 落盘 config 时会 redact api key（trainer.py `_redact_cfg`）。
- 核心依赖极轻：`openai, pyyaml, numpy, openpyxl, azure-identity, azure-core, httpx`；extras：`[alfworld]`(alfworld+gymnasium)、`[qwen]`(vllm+json_repair)、`[searchqa]`(datasets)。**建议装 `json_repair`**：非 OpenAI backend 的自由格式 JSON 输出靠它修复，缺了会静默丢弃格式不佳的 analyst edit（requirements.txt 注释）。
- 安装：`pip install -e .`（源码 checkout，docs/guide/installation.md）。国内下载注意去代理直连 github + pip 换源（见 memory 网络规则）。

## 3. 循环四步的代码位置 + M3 挂点

入口：`scripts/train.py --config configs/<env>/default.yaml`（任意 YAML 键可 `--cfg-options` 覆盖）。核心循环：`skillopt/engine/trainer.py` 的 `ReflACTTrainer.train()`（2499 行文件；内部叫 ReflACT 六阶段）。

| 阶段 | 代码位置 | trainer.py 调用处 |
|---|---|---|
| ① Rollout | `skillopt/envs/<bench>/rollout.py` + `adapter.rollout()`（envs/base.py 契约：返回 `[{"id","hard":0/1,"soft":0-1,...}]` **per-task**） | L1225-1235 |
| ② Reflection | `skillopt/gradient/reflect.py::run_minibatch_reflect`（envs/base.py `reflect()` 默认转发；prompts 在 `skillopt/prompts/analyst_{error,success}.md`，env 可覆盖） | L1237-1258 |
| ③ Aggregate | `skillopt/gradient/aggregate.py::merge_patches`（层级合并，merge prompts 同目录） | L1326-1342 |
| ④ Select（LR clip） | `skillopt/optimizer/clip.py::rank_and_select` + `scheduler.py`（constant/linear/cosine）+ `lr_autonomous.py` | L1344-1412 |
| ⑤ Update | `skillopt/optimizer/skill.py::apply_patch_with_report`（含保护区检查）；rewrite 模式走 `optimizer/rewrite.py` | L1414-1522 |
| ⑥ Validation gate | `skillopt/evaluation/gate.py::evaluate_gate`（**纯函数**：`cand_score > current_score` 严格大于才 accept，打平拒；> best 则 accept_new_best） | L1524-1606 |
| epoch 级 slow update | `skillopt/optimizer/slow_update.py`（build_comparison_pairs 四分类：improved/regressed/persistent_fail/stable_success） | L1730 起 |
| meta skill | `skillopt/optimizer/meta_skill.py` | epoch 尾 |

**edit 截获（M3 挂点）——关键发现：每步已全部自动落盘，观测模式零改码。** 每个 step 在 `out_root/steps/step_NNNN/` 下写：

| 文件 | 内容 | 落盘时机 |
|---|---|---|
| `merged_patch.json` | ③ 后全部候选 edits（clip 前，全集） | gate 前（L1335） |
| `ranked_edits.json` | ④ 后被选中的 top-Lt edits（含 op/target/content/support_count/source_type） | **gate 前**（L1386）——事前预测的输入就在这 |
| `candidate_skill.md` | ⑤ 后候选 skill 全文（可 diff 出精确改动） | gate 前（L1467） |
| `edit_apply_report.json` | per-edit applied/skipped/error 状态 | gate 前（L1470） |
| `selection_eval/` | ⑥ 的 **per-task** selection rollout 结果 | gate 中（L1540） |
| `step_record.json` | `action`（accept/accept_new_best/reject/force_accept）+ selection hard/soft + token 数 | gate 后（L1711） |
| `trajectory_digest.json` | step_buffer 条目；被拒步含 `rejected_edits` + `score_before/after` | gate 后（L1675） |

外加全局：`skills/skill_vNNNN.md`（**每步 skill 版本快照**）、`best_skill.md`、`history.json`（全步流水）、`runtime_state.json`（**断点续跑支持**，符合共享服务器存盘要求）、`summary.json`（含 token_summary，直接对账 Table 6）。

- **accepted 与 rejected 候选都能拿到**：rejected 的 edits 既在 `ranked_edits.json`（配 step_record 的 action=reject）也进 epoch 内 `step_buffer`（trainer L1645-1672，`_format_step_buffer` L619 格式化后喂回后续 reflection/merge/rank prompt——这就是 rejected-edit buffer 的实现，纯内存 list + 逐步落盘 digest，epoch 开始重置 L1151）。
- **在线拦截挂点**（Phase 3 才需要）：trainer.py ⑤ 结束后、⑥ 之前（L1467-1524 之间）插 PredictionElicitor 调用；或在 gate 判决处（L1547-1606）替换/包装 `evaluate_gate` 实现定向验证 gate。gate 是纯函数、trainer 管副作用，替换面很窄。
- 有用的旁支开关：`evaluation.use_gate: false` → force_accept 模式（每个 candidate 都入库，L1570-1590），适合攒 edit 流量；`sel_cache` 按 `skill_hash` 缓存 selection 分（重复候选零成本）；`configs/features/soft_gate.yaml` + gate_metric hard/soft/mixed + semantic-density 加权是论文没写的实验分支。
- 命名注意：rollout 目录下的 `predictions/` 与"预测"无关，是 per-task 轨迹 artifacts（conversation.json、prompt 快照、trace summary），reflect 从这里读——别和我们的 manifest 混名。

## 4. Benchmark 与判分

`skillopt/envs/` 实有 6 个：**alfworld、docvqa、livemathematicianbench、officeqa、searchqa、spreadsheetbench**（+ `_template` 脚手架；train.py registry 还引用 babyvision/mmrb/mathverse/sealqa/swebench，但代码未随 repo 发布，ImportError 静默跳过）。三个目标 benchmark 全在：

- **LiveMath**（`envs/livemathematicianbench/`）：单轮 MCQ；判分 `evaluator.py` 纯程序化——`<answer>` 标签抽取 + label 归一化 + 精确匹配，无 LLM judge。带 per-item 确定性选项打乱（sha256(seed:id)）。config：max_turns 1、exec_timeout 300、workers 64。
- **SpreadsheetBench**（`envs/spreadsheetbench/`）：多轮 codegen（mode=multi、max_turns 30、exec_timeout 600）+ 真实 openpyxl 运行时；判分 `evaluator.py` 是**官方 RUCKBReasoning/SpreadsheetBench evaluation.py 的忠实移植**（cell 值 round-2 比较、Excel 日期序列化，docstring 说明与官方的一致性），程序化。
- **ALFWorld**（`envs/alfworld/` + vendor/ 自带环境封装）：判分 = 环境 success 信号，程序化；需 `pip install -e ".[alfworld]"` + `alfworld-download` + `$ALFWORLD_DATA`。
- 其余：SearchQA（EM/F1 程序化）、DocVQA（要图片，VLM 场景，排除决定不变）、OfficeQA（HF **gated** 数据集，要授权——备胎降级合理）。

## 5. Split：大小与获取方式（engineering_plan 待确认项 ✅）

`data/README.md` + `data/*/split_manifest.json`（counts=train/val/test）：

| benchmark | train / val(selection) / test | 备注 |
|---|---|---|
| SearchQA | 400 / 200 / 1400 | ID manifest；官方 materialize 脚本 `scripts/materialize_searchqa.py`（需 `[searchqa]` extra） |
| **LiveMath** | **35 / 17 / 125** | ratio **2:1:7、split_seed 42** 生成（manifest 记载）；从 HF `LiveMathematicianBench/LiveMathematicianBench` 下 4 个月度 `qa_*_final.json` 后，可直接 `split_mode: ratio` + `data_path` 现场复现官方切分，**无需手写 materialize** |
| DocVQA | 107 / 53 / 374 | 官方 validation 的 10% 子集 |
| OfficeQA | 50 / 24 / 172 | **HF gated**，需授权 |
| **SpreadsheetBench** | **80 / 40 / 280** | Verified 400；spreadsheet 文件需放 `data/spreadsheetbench_verified_400/` |
| **ALFWorld** | **39 / 18 / 134** | path manifest，**唯一可直接当 split_dir 用**的（配好 $ALFWORLD_DATA 后） |

坑与注意：
- repo 自带的是 `data/<name>_id_split/`（仅 ID/路径 manifest），configs 指向的是 `data/<name>_split/`（materialize 后的完整数据）——**两者不是同一目录，不 materialize 跑不起来**（ALFWorld 例外）。
- 论文 §4 写 ALFWorld "39 train / **140 selection** / 134 test"，repo manifest 是 39/**18**/134——不一致，以 repo 为准做复现，写作引用时注明。
- 我们的三切方案映射：SkillOpt 的 train+val = 我们的 evolve split；test = final test；held-out measurement split 需从 test 或 train 池中另划——`split_mode: ratio` + 自定义 `split_ratio`/`split_seed` 原生支持重切（datasets/base.py），或者直接自备 split_dir。
- 国内下载全部走 `env -u http_proxy -u https_proxy HF_ENDPOINT=https://hf-mirror.com`（见 memory 网络规则）。

## 6. Skill 文档格式与版本管理

- 单文件 markdown，注入方式：direct chat 前置到 system prompt；exec harness 渲染成 per-task `SKILL.md`。
- 两个保护区（`optimizer/skill.py`）：`<!-- SLOW_UPDATE_START/END -->`（epoch 级 slow update 专写）与 `<!-- APPENDIX_START/END -->`（skill-aware reflection 的 EXECUTION_LAPSE 笔记区，默认关）。step 级 edits 在 apply 时被检查、不得命中保护区。
- 版本管理 = 逐步快照 `skills/skill_v{step:04d}.md` + `candidate_skill.md` + `best_skill.md` + `skill_hash` 缓存键。**没有 git 式 diff 存储**，但每步全文快照 + ranked_edits.json 足够我们重建任意 edit 的 diff（M2 dependency index 的 skill 版本 hash 直接用它的 `skill_hash`，utils/）。

## 7. 入口脚本与配置方式

- `scripts/train.py`：训练主入口；`scripts/eval_only.py`：**单 skill × 任意 split（train/val/test/all）纯评测，不训练**——M4 RerunHarness 的天然基座（`--skill --split --split_dir --out_root --seed` 全有）；`scripts/run_{alfworld,searchqa,spreadsheetbench}.sh` 示例。
- 配置：`configs/_base_/default.yaml`（`_base_:` 继承）+ per-env yaml；所有 backend/模型/采样键都可 CLI 覆盖。关键默认：4 epochs、batch 40、minibatch 8、lr 4 cosine min 2、use_gate true、use_slow_update true、use_meta_skill true。
- k=8 重跑注意：rollout 层不传 per-call seed，随机性来自 backend 温度（`qwen_chat_temperature` / `TARGET_QWEN_CHAT_TEMPERATURE`）。vLLM temp>0 天然采样即可支撑 k=8；如要 seed 级精确复现需在 qwen_backend.py 请求体里加 `seed`（单点小改）。严禁贪心解码的要求靠温度配置保证。
- WebUI（gradio，可选）默认 `--host 0.0.0.0`——共享服务器上要改 127.0.0.1。
- `skillopt_sleep/` 是 v0.2.0 新增的 nightly 自进化引擎（harvest→mine→replay→consolidate，面向 Claude Code/Codex 等本地 agent），与论文训练循环相互独立，我们不用、不影响。

## 8. Go/No-Go 判定与最小启动序列

**Go。** 理由：MIT、无 Azure 绑死、Qwen 路径官方支持且有测试、6 benchmark 含全部三个目标、判分全程序化、edit 全流水自动落盘、断点续跑内建。

Phase 0 最小序列（LiveMath）：
1. `pip install -e . json_repair`（+`[qwen]` 若本机起 vLLM）；
2. vLLM 起 Qwen3.5-4B/9B OpenAI endpoint；
3. 环境变量：`OPTIMIZER_BACKEND=qwen_chat TARGET_BACKEND=qwen_chat QWEN_CHAT_BASE_URL=... QWEN_CHAT_THINKING_MODE=disabled`（或 YAML `model.optimizer_backend/target_backend` + `model.optimizer/model.target` 设成对应模型名）；
4. 从 hf-mirror 拉 LiveMathematicianBench 4 个月度 json → `split_mode: ratio, split_seed: 42` 复现官方 35/17/125；
5. `python scripts/eval_only.py --config configs/livemathematicianbench/default.yaml --skill skillopt/envs/livemathematicianbench/skills/initial.md --split test` 测 base rate（<15% 换 9B）；
6. `python scripts/train.py --config configs/livemathematicianbench/default.yaml` 跑最小进化，全部 edit 证据在 `out_root/steps/*/` 等着 M3/M4/M5 消费。
