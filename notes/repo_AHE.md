# AHE 官方代码仓库笔记 — agentic-harness-engineering

> 本地路径:`/remote-home/ziyesong/SkillTriage/downloads/repos/agentic-harness-engineering/`
> 上游:github.com/china-qijizhifeng/agentic-harness-engineering(shallow clone,HEAD=8b2a55d)
> 许可证:**MIT**(LICENSE 文件 + pyproject `license = MIT`)

## 0. 最重要的结论先说

1. **manifest 有两套格式**:进化循环运行时的简化版(`predicted_fixes`/`risk_tasks`),和论文发布后加的 HARNESS.md v1.0 规范版(`expected_fixes`/`at_risk_regressions` + verification 回填块)。M3 PredictionElicitor 建议**字段名对齐规范版**(它自带 verdict 回填结构,正好覆盖我们的账本 2),同时在文档里注明与运行时版的字段映射。我们 engineering_plan §2 草案里的 `predicted_regressions` 两边都不叫,需要改名。
2. **历史预测数据不可得**:`.gitignore` 排除了 `runs/`、`/experiments/`、`jobs/`、`auto-exp/`,repo 只发布了最终进化产物 `experiments/evolved_harness/`(git 强制保留的例外)。**没有任何历史 change_manifest.json / change_evaluation.json 实例数据,也没有 Fig.4/12/13 的分析脚本**——想做 manifest+verdict 分析必须自己跑循环(且它依赖 GPT-5.4 + E2B + 部分闭源的 Agent Debugger,复现它的循环不现实,坚定了我们"寄生在 SkillOpt 循环、只抄它协议"的决策)。
3. **flip 判定口径(H0 的靶心)**:task 状态聚合规则是 **"k 个 rollout 全 pass 才记 pass;全 exception 记 exception;否则 fail"**(`evolve.py compute_stats`,L599-678)。regression = 上轮全 pass → 本轮非全 pass。k=2 下,真实 pass rate p 的题被记为 pass 的概率是 p²,noise regression 概率 = p²(1−p²),p=0.7 时高达 ~25%/轮。
4. 代码里已有 **task stability 分类**(stable_pass/stable_fail/unstable/possibly_unstable/infra_only,`compute_task_stability` L783)和 **rollout 级细分**(fail→fail 下的 rollout_improved/regressed/unchanged)——作者知道噪声存在,把 unstable 名单喂给了 evolve agent,但论文的 P/R 计算没有剔除或修正。这是 H0 叙事的直接证据。

## 1. 目录树(关键部分)

```
agentic-harness-engineering/
├── evolve.py                     # 主循环 orchestrator,4719 行,唯一入口(python evolve.py --config …)
├── trace_converter.py            # rollout trace → debugger 可读 JSON(936 行)
├── pyproject.toml                # 依赖声明;console script: agentic-harness-engineering = evolve:main
├── configs/
│   ├── base.yaml                 # 共享默认(k=2、target_pass_rate 0.95、max_iterations 100…)
│   └── experiments/exp-*.yaml    # 每实验 overlay,经 `_base:` 继承(exp-simple-code-gpt54.yaml 为论文主实验)
├── scripts/
│   ├── evolve.sh / evolve-resume.sh   # tmux 启动/续跑包装
│   └── build_templates.py             # 为 harbor 数据集预构建 E2B 模板
├── agents/
│   ├── code_agent_simple/        # 被进化的种子 harness NexAU0(见 §3)
│   ├── evolve_agent/             # 进化 meta-agent
│   │   ├── evolve_prompt.md      # ≙ 论文 Appendix B.2;含运行时 manifest JSON 模板(L195-213)
│   │   ├── evolve_agent.yaml     # max 500 turns、200k context、file/shell/web/session 工具
│   │   ├── middleware/           # context_compaction / llm_failover / ralph_loop / long_tool_output…
│   │   └── skills/               # agent-debugger-cli(含 _source,部分开源)、nexau-evolution-guide
│   └── explore_agent/            # 一次性:源码探索 + web SOTA 调研 → 产出种子 skills(论文 B.3)
├── experiments/evolved_harness/  # ★ 论文最终进化出的 harness(唯一被发布的产物,见 §3)
└── skills/agentic-harness-engineering/   # ★ 论文发布后的"规范化 skill 包"(HARNESS.md v1.0 生态,见 §2.2)
    ├── SKILL.md                  # 4 个工作流:audit / generate manifest / verify / init
    ├── references/
    │   ├── HARNESS.md            # 跨 agent 的 harness 结构规范 v1.0(2026-05-21)
    │   ├── change-manifest-schema.json   # ★ 正式 JSON Schema(draft-07)
    │   ├── docs/{results-format.md, rollback-strategy.md}
    │   └── examples/minimal-workspace/manifests/example_manifest.json  # 唯一 manifest 实例(空预测的 init 示例)
    └── scripts/{init_harness.py, generate_manifest.py, verify_manifest.py, validate_harness.py, ci.sh}
```

## 2. manifest 的精确 schema(M3 对齐对象)

### 2.1 运行时版(evolve loop 实际产出;`agents/evolve_agent/evolve_prompt.md` L195-213,与论文 B.2 一致)

写到 experiment 根目录 `change_manifest.json`(不在 workspace 内),每轮一份,事后归档到 `runs/iteration_NNN/evolve/`:

```json
{
  "iteration": 3,
  "changes": [
    {
      "id": "chg-1",
      "type": "new|improvement|rollback",
      "description": "What was changed and why",
      "files": ["relative/to/workspace/file.py"],
      "failure_pattern": "The failure class this addresses",
      "predicted_fixes": ["task-name-a", "task-name-b"],
      "risk_tasks": ["task-name-c"],
      "constraint_level": "middleware|tool_impl|tool_desc|skill|prompt",
      "why_this_component": "Why this component level was chosen over alternatives"
    }
  ]
}
```

注意:`constraint_level` 枚举只有 5 值(没有 sub_agent/memory);**无 timestamp 字段**(时间线靠 iteration 编号与归档时机),我们计划的"重跑前落盘+强制时间戳"是对它的超集,要自己加。

### 2.2 规范版(`skills/…/references/change-manifest-schema.json`,JSON Schema draft-07,题为 "Agent Harness Change Manifest")

顶层 required:`manifest_version`、`harness_spec_version`、`iteration`、`timestamp`(ISO 8601)、`author`、`changes[]`、`verification`。

`changes[]` 每项 required:`change_id`、`component`、`subtype`、`file_path`、`failure_evidence`、`root_cause`、`targeted_fix`、`predicted_impact`;可选 `summary`。

- `component` 枚举(七类,与论文对齐):`system_rules | tool_descriptions | tool_implementations | middleware | skills | sub_agents | long_term_memory`
- `subtype` 枚举:`update | create | delete | register`
- **`predicted_impact`(核心,required 两子字段)**:

```json
"predicted_impact": {
  "expected_fixes":      ["T-042", "T-057"],   // 预计 fail→pass 的 task IDs(required)
  "at_risk_regressions": ["T-013"],            // 预计有回归风险的 task IDs(required)
  "rationale":           "为什么这么预测"        // 可选
}
```

- **`verification`(verdict 回填块)**:`status ∈ {pending, draft, verified, reverted, partial}`(required)、`scheduled_at`、`completed_at`、`result{expected_fixes_verified, unexpected_fixes, regressions_observed, false_predictions}`、`verdict ∈ {keep, revert, partial}`。

HARNESS.md 还给了一条对我们有用的最佳实践原话:"预填 at_risk_regressions——哪怕不确定也要写,空列表意味着'我确定没有风险'——这几乎从不是真的"。

### 2.3 唯一实例

`references/examples/minimal-workspace/manifests/example_manifest.json`:iteration 1 的 init 示例,`expected_fixes`/`at_risk_regressions` 均为空数组、status=pending。**没有带真实预测+verdict 的历史实例**。

## 3. 七类组件的文件布局

evolve agent 视角的可编辑面(evolve_prompt.md 的组件表,workspace/ 下):

| 组件 | 文件 | 特性 |
|---|---|---|
| System Prompt | `systemprompt.md` | advisory,作用于所有任务 |
| Tool Description | `tool_descriptions/*.tool.yaml` | 模型调用时读到的 schema/说明 |
| Tool Implementation | `tools/**/*.py` | 直接控制工具行为 |
| Middleware | `middleware/*.py` + 注册进 `code_agent.yaml` | agent loop 的 hook(before/after model/tool、wrap_*) |
| Skill | `skills/{name}/SKILL.md` + 注册 | 按需加载 |
| Sub-Agent | `sub_agents/{name}/agent.yaml` + 注册 | 委托执行、上下文隔离 |
| Long-Term Memory | `LongTermMEMORY.md` | 持久跨会话知识(另有 `ShortTermMEMORY.md`,evolve agent 只读) |

新组件必须在 `code_agent.yaml` 注册才生效(tools:/middlewares:/skills:/sub_agents: 列表);config 目录进 sys.path,`binding: tools.x:y`、`import: middleware.x:Y` 按路径解析。种子 NexAU0(`agents/code_agent_simple/`)只有 run_shell_command 一个工具。

**最终进化产物** `experiments/evolved_harness/`(印证论文消融只测 4 类——进化只用到了 4 类组件,skills/sub_agents 为空):
- `systemprompt.md`(种子 + 追加的规则)
- `tool_descriptions/run_shell_command.tool.yaml` + `tools/shell_tools/run_shell_command.py`(1364 行 shell,含 publish-state guard、timeout_ms、ALLOW_POST_SUCCESS_RESET 硬拦截)
- `middleware/execution_risk_hints.py`(七种 cross-step 风险模式 + FRAMEWORK reminder 提升salience)
- `LongTermMEMORY.md`(12 条 boundary-case lessons,bullet 形式)
- `code_agent.yaml`(注册中心;reasoning effort high、temp 0.7、max 300 turns)

## 4. decision observability 怎么实现(evolve.py 主循环)

入口 `python evolve.py --config configs/experiments/exp-*.yaml`(或 `./scripts/evolve.sh`,tmux 包装;`--experiment X --start-iteration N` 续跑,`--skip-eval` 复用已有 rollouts)。每轮 phase(与论文 Algorithm 1 对应):

```
Phase 0    建实验目录/续跑恢复(workspace 快照 + manifest 归档回滚)
Phase 1    harbor 评测:code_agent 在 E2B sandbox 里跑全部任务 × k 个 rollout
Phase 2    compute_stats:reward.txt → per-trial pass/fail/exception → task 级聚合(全过才 pass)
Phase 2.4  task stability 跟踪(跨轮历史 → stable/unstable 分类,喂给 evolve agent)
Phase 2.5a Agent Debugger(adb ask,16 并发/600s/task)→ analysis/overview.md + detail/{task}.md
Phase 2.5b 更新 evolution_history.md
Phase 2.7  ★ change attribution:上轮 manifest × 本轮 diff → change_evaluation.json(report only)
Phase 2.8  更新 best_ever.json
Phase 2.9  auto-rollback 兜底:连续劣化时整个 workspace 回滚到 best-ever iteration 快照
Phase 3    evolve agent 在 workspace 上改文件 + 写新 change_manifest.json;(可选 Best-of-N 多 variant 并行,选优采纳)
Phase 3.5  git add -A && git commit(每逻辑 change 一个 "chg-N: …" commit)
```

**verdict 的记录与回填(Phase 2.7,`evolve.py` L2197-2340)**:

1. `load_change_manifest` 读上一轮 manifest(experiment 根 → `runs/iteration_NNN/evolve/` 归档位)。
2. `compute_iteration_diff`(L830)对相邻两轮 task_results 算 **9 态转移矩阵**:flipped(fail→pass)/ regressed(pass→fail)/ stable_pass / stable_fail / infra_recovered / infra_lost / exception_to_fail / fail_to_exception / exception_stable;k>1 时另记 per-task (prev_n_pass, cur_n_pass, total)。
3. 逐 change 求交集:`actually_fixed = predicted_fixes ∩ flipped`,`risk_realized = risk_tasks ∩ regressed`,`still_failed`、`hit_rate = n_fixed/n_predicted`;代码注释明确承认无法把未声明的 regression 归因到具体 change("we cannot determine this precisely, so we only use declared risk_tasks")。
4. **五值 verdict 规则**:risk 命中且无 fix → `HARMFUL`;risk 命中且有 fix → `MIXED`;全部 predicted 修复 → `EFFECTIVE`;部分 → `PARTIALLY_EFFECTIVE`;零 → `INEFFECTIVE`。
5. **`unattributed_regressions`**:不在任何 change 的 predicted∪risk 里的 regression 单独列出——这就是"editor 视野外的破坏"的直接实现,我们的核心统计量在它代码里已有名字。
6. 结果存 `runs/iteration_{N}/input/change_evaluation.json`,并渲染成 "Change Attribution Report" 注入下一轮 evolve agent 的 query(§8 节,带建议:HARMFUL=必须回滚、INEFFECTIVE=回滚或重设计、MIXED=保留有效部分…)。**rollback 决定权在 evolve agent**(读报告后 KEEP/IMPROVE/ROLLBACK+PIVOT,用 git 对照 `runs/iteration_NNN/input/workspace/` 恢复文件);Phase 2.9 的全量回滚只是兜底。

**skill 包侧的 verify 工具**(离线/跨框架版):`scripts/verify_manifest.py` 读 `manifests/` 下 pending manifest + `results.json`(格式见 `docs/results-format.md`:passed[]/failed[] 列表),聚合所有 changes 的预测做全局对比,回填 `verification.result` 四个数组和 verdict;`docs/rollback-strategy.md` 给了 revert 触发条件(预期修复全落空 / at-risk 任务真回归 / 计划外新失败 ≥2 个 / P0 回归 ≥1)与 git revert / 文件恢复 / partial 回滚三种方式。`generate_manifest.py` 可从 git diff(--diff/--staged)或交互式生成 manifest 骨架。

## 5. 预测数据在 repo 里是否可得

**不可得,结论明确:**
- `.gitignore`:`/experiments/`、`runs/`、`jobs/`、`auto-exp/`、`adb_runtime/` 全排除;唯一发布的 `experiments/evolved_harness/` 只有最终 harness 文件,无 manifest、无 change_evaluation、无 trace。
- 全 repo 无 precision/recall 计算代码(grep 无命中)——Fig.4/12/13 是线下分析,脚本未开源。
- Agent Debugger 仅部分开源(README 明言 "due to company strategy, it cannot be fully open-sourced";以 `agents/evolve_agent/skills/agent-debugger-cli/_source` 本地包形式提供)。
- 所以论文里 9 轮 × (43 predicted / 45 actual regressions) 的原始 (manifest, verdict) 对**只能从论文 Fig.12/13 的柱状图读数**,不能拿到 task 级明细。我们要的分析数据必须由自己的循环产生——再次确认 M3-M5 自建的必要性。

## 6. 依赖与运行方式(供参考,我们不跑它)

- Python ≥3.13 + uv + tmux;`uv sync` 装依赖。
- 关键依赖(pyproject):`nexau @ git+…NexAU.git@v0.3.9`、`harbor @ git+…Curry09/harbor-LJH.git`(作者私改版 harbor)、`e2b>=1.0`、本地 `agent_debugger_core`。
- 必需环境变量(.env):`LLM_API_KEY/BASE_URL`(GPT-5.4)、`E2B_API_KEY`(每个 rollout 一个云 sandbox,SaaS 或自建集群)、`SERPER_API_KEY`(explore agent 的 web 搜索);可选 `ADB_LLM_*`、Langfuse、飞书 webhook。
- 数据集:harbor 内置 `terminal-bench@2.0` 或本地 pack(laude-institute/harbor-datasets);先 `scripts/build_templates.py` 预构建 E2B 模板。
- base.yaml 默认:k=2、n_concurrent 64(论文 run 用 96)、target_pass_rate 0.95、max_iterations 100(论文跑 10 轮)、best_of_n 默认关(开了则每轮 N 个 evolve agent 带不同策略约束并行,择优采纳)。
- 对我们的含义:整条链依赖 GPT-5.4 API + E2B 云 sandbox + 闭源 ADB,月成本与 32 小时 wall-clock 都不可复现;**只抄协议(manifest schema + attribution 逻辑 + per-round 报表),不抄循环**。

## 7. 可直接搬进我们代码的三样东西

1. `compute_iteration_diff` 的 9 态转移矩阵 + per-task rollout 计数 → M5 Labeler 的骨架(在它之上加 k=8 + binomial test + BH 校正,把 regressed 再切成 true/noise)。
2. Phase 2.7 的交集式 attribution + 五值 verdict + `unattributed_regressions` → 我们对答案脚本的 baseline 口径(先复刻它,再叠我们的显著性口径,两套并报,直接可比)。
3. 规范版 manifest 的 `predicted_impact`/`verification` 结构 → M3 输出与账本 2 的存储格式(补上我们需要的 `condition: L0-L4`、`predictor`、`risk_scores`、强制 timestamp 字段)。
