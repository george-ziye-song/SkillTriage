# HarnessLens repo — github.com/jhxu5214/HarnessLens

> 本地路径:/remote-home/ziyesong/SkillTriage/downloads/repos/HarnessLens(浅 clone,单 commit 369a5c8 "Initial commit")
> MIT License;纯 Python ≥3.11;运行依赖仅 `pyyaml` + `httpx`(loguru/pytest 可选)。约 31.5k 行 Python,含完整 TRAIN 进化循环 + 独立 blind-TEST 入口 + 55 个测试文件(离线为主,3 个 live 套件默认跳过)。

## 一句话

论文的完整官方实现:确定性 controller 编排若干 model-based roles(全部走 OpenAI-compatible chat-completions endpoint),核心的"行为感知选题"是**一次带硬约束校验的 LLM 调用**,四类任务角色标签和 confirmation batch 则是**纯确定性算法**——这意味着 T3 需要的选题策略可以脱离它的 harness/benchmark 栈单独复刻或直接 import。

## 目录与核心文件

```
harnesslens/
  core/         config.py(provider endpoint)、budget.py(预算台账,DEFAULT_TOTAL_CREATION_BUDGET=200)、
                train_protocol.py(TRAIN_ROLLOUT_REPEATS=2,可 env 调 1)
  evolution/    ★核心逻辑全在这
    discovery.py     Context Exploration:TASK_EXPLORER_SYSTEM(≤10 个按用户目标的任务组)、
                     HARNESS_QUERY_SYSTEM(per-channel 清单:visibility/edit_contract/risks 定性描述)
    experience.py    Experience Extraction + COMPARISON_SYSTEM(配对轨迹盲比 → recovered/stable_success/
                     regressed/still_failing/mixed 五标签,先比后见 diff)
    analyzer.py      Experience Analysis:REUSABLE/ADJUSTMENT_ANALYZER_SYSTEM → ranked candidate portfolio
                     (id/priority/objective/channel_plan[channel_id,operation,experience_ids,rationale])
    main_agent.py    ★选题所在(2910 行,详见下节)
    controller.py    IterationController 状态机 + select_confirmation_task_ids(确定性 confirmation 选题)
    harness_editor.py / rollout.py   编辑落地 + 配对 rollout
  harnesses/    OpenCode/Codex/Pi 适配、channel_preflight.py(runtime check,PREFLIGHT_CREATION_COST=1)
  benchmarks/   tau2/Terminal-Bench/BIRD 驱动与判分
run_e2e.py / run_test_candidate.py / run_test_baseline.py   全流程与 blind-TEST 入口
scripts/stages/run_*.py   ★每个阶段的独立入口(discovery/experience/analyzer/main_agent/rollout/finalize)
configs/ + assets/canonical_splits/   四个 benchmark 的 seed-42 切分(TRAIN 30 题的确切 ID)
```

## 任务选择算法:输入 → 输出(T3 复刻的准确规格)

**LLM 部分**(`main_agent.py` 的 `MAIN_AGENT_SYSTEM`,L242–303;`MainAgentModule.decide_and_materialize` L1011 起组装输入):
- 输入(全部来自 run 目录的 JSON 工件,即"已观察证据"):
  - `analyzer/*_reusable.json`+`*_adjustment.json`:ranked candidate portfolio,每个候选带 experience_ids → 经 `experience/current.json` 的 passages 解析成 evidence_refs → 经 `experience/baseline_source_index.json` 的 `evidence_by_task` 倒排解析成**证据任务集合**;
  - `baseline_source_index.json`:`task_ids`(TRAIN 30 题)、`evidence_by_task`、`outcomes`(每条证据 ref 的 pass/fail;由此聚合出逐题 baseline pass/fail);
  - `discovery/task_explorer.json`(任务分组)+ `discovery/harness_query.json`(channel 清单含定性 risks);
  - iteration history、attempted candidates、budget 状态(`build_rollout_budget_plan` L116:算出 minimum 5 / recommended ≤6 的 task 数上限);
  - prompt 关键指令:选题前"reflect on the changed channel's **blast radius**";全局性 channel(system instructions/tool descriptions/skill names 等)必须超出证据任务、跨邻近类别加 preservation canary;触发式/tool-scoped channel 则聚焦触发任务+少量保护题。
- 输出(单次 JSON):`{"decision":"materialize_and_rollout","selected_candidate_id":...,"exploration_plan":{...},"rollout_request":{"task_ids":[...],"rationale":...,"local_success_criteria":[...]}}` — **只有 task ID 列表,没有任何风险分**。
- controller 硬校验(`validate_main_decision` L2041):≥5 道去重 TRAIN 题;必须与候选的证据任务相交;必须含 ≥1 declared conversion task;不得指定 repeats;超限报错重试(重试也计预算)。

**确定性部分**:
- `assign_rollout_roles`(L1957):四类角色标签纯规则——在 conversion 集合(analyzer 的失败题∪往轮 recovered∪显式声明)→ conversion_tasks;baseline pass 且在证据直连集合 → positive_controls;baseline pass 其他 → preservation_canaries;其余 → diagnostic_tasks。LLM 被明确禁止自己发明角色。
- `select_confirmation_task_ids`(controller.py L873):confirmation batch 完全算法化——保留 ≤min(2, n−1) 个锚点(优先 recovered→uncertain→证据直连→其余 screen 题),其余从未用过的 TRAIN 题补齐,排序 key = 先覆盖未出现过的任务组、再按 baseline 通过率高者优先(preservation_rank)。
- 预算:`iteration_creation_cost`/`paired_screen_creation_cost`/`paired_confirmation_creation_cost`(main_agent.py L56–107)与论文 A.1 公式逐项吻合(6+nK(1+I)+2⌈n/3⌉ 等;K=TRAIN_ROLLOUT_REPEATS=2)。

**接受 gate**(不属于选题,但 replay 叙述要准确):post-rollout 两个 Analyzer(reusable 侧管 preservation)+ FINAL_MAIN_AGENT_SYSTEM(L306)复审;`preservation.attributable_regressions` 非空则**禁止 accept**;accept 还需 confirmation batch 上 primary metric 严格提升。`HAI_CONFIRMATION_MODE=off` 可关 confirmation(tests/test_controller.py 里即"attribution-only"消融开关)。注意:论文 Table 2 的 Fixed/Random/RHO-batch 与 Metric-Only Gate 消融变体**代码里没有现成实现**,只有 confirmation 开关;做 T3 时这些平凡策略我们本来就要自己实现,不受影响。

## 能否在我们的 (edit, task, label) 数据上离线重放?——能,推荐做法

结论:**选题策略可离线重放,成本 = 每个 edit 一次 LLM 调用 + 一次性任务分组调用;不需要它的 harness 栈、benchmark 栈、Docker**(那些只在真跑 rollout 时需要)。

- 依赖极轻:`pip install pyyaml httpx` 即可 import `harnesslens.evolution.main_agent` 的纯函数(`assign_rollout_roles`、`validate_main_decision`、`build_rollout_budget_plan`)和 prompt 常量(`MAIN_AGENT_SYSTEM`、`TASK_EXPLORER_SYSTEM`)。provider 只认 OpenAI-compatible endpoint(`DEEPSEEK_BASE_URL`/`DEEPSEEK_API_KEY`,core/config.py L30),vLLM 直接对接。
- 两条路线:
  1. **薄复刻(推荐)**:自己写 ~200 行 replay 脚本,原样使用它的 prompt 文本 + 校验函数 + 角色分类函数,输入从我们的工件映射:motivation_evidence(edit 想修的错题)→ conversion/证据任务;TraceLogger 的逐题 pass/fail → baseline_task_outcomes;一次性用 TASK_EXPLORER_SYSTEM 给我们的 heldout 任务分组;edit diff+动机 → 单候选 portfolio(objective/channel_plan 按 schema 填)。输出 task_ids 即"HarnessLens 式验证集合",对我们的 k=8 标签算 coverage。predictor 用与我们相同的 Qwen 型号保证公平。
  2. 直接调 `MainAgentModule.decide_and_materialize`:需伪造 run 目录的 5 个 JSON 工件(baseline_source_index/current/analyzer×2/task_explorer/harness_query),且该函数选完题会继续走 Harness Editor 落地(`materialize_selected_problem`),要在其后截断——可行但绕,不如路线 1 干净。
- 公平性/差异必须报告:(a) 它原生选择池 = 30 题 TRAIN 且每题有 K=2 baseline 轨迹,我们池 = 100–200 heldout 题、证据只有日志——池更大对它更难,写清楚;(b) 它 batch 原生 5–6 题,画 cost-coverage 时对所有策略统一扫 m;(c) 它的完整系统还有 attributable-evidence gate(重放不涉及,因为我们比的是"验证预算花在哪",裁决统一用我们的 k=8 真标签);(d) 保留它的 blast-radius/preservation 指令原文,不许阉割成"只选相关题"的稻草人。
- 复用红利:`experience.py` 的 COMPARISON_SYSTEM(盲比配对轨迹、五标签)可借给我们 gate 的"证据回喂 editor"环节;`assets/canonical_splits/` 展示了 split 固化格式(exact ordered IDs + seed),照抄到我们 splits.json 的规范。

## 完整跑通(如果想真跑它,非必需)

`scripts/setup.sh` 建 venv → `.env` 填 endpoint → third_party/ 放 tau2-bench/Terminal-Bench/BIRD checkout(docs/benchmarks.md 有 pin 版本)+ 装 opencode/codex/pi 三选一 → `scripts/run_e2e.sh --run-id X --cell retail --harness opencode`。断点续跑靠 run-id + controller_state.json。Terminal-Bench 需要 Docker。**风险**:agent runtime(OpenCode v1.17.13 等)与 benchmark 是外部 pin 依赖,国内下载按 CLAUDE.md 规则去代理直连;不过 T3 只需 replay,可完全绕开这一节。
