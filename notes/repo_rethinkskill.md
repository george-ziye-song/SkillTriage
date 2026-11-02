# repo 笔记：HKUST-KnowComp/rethinkskill

> 本地路径 /remote-home/ziyesong/SkillTriage/downloads/repos/rethinkskill/。
> 版本 1.1.0，MIT License，Python ≥3.10，167 个文件。角色：实验协议参照 + benchmark 适配层 + SkillOpt 卡壳时的备胎基座。
> 结论先行：**备胎成立**——有完整的三 arm 进化循环（能产生 edits）+ OpenAI-compatible 直连 vLLM + 6 个论文 benchmark 适配 + CI/smoke/复现文档齐全；但有 5 个明确缺口（见"备胎缺什么"），最大的是 **provider 不传采样参数（temperature/seed）** 和 **数据集需自备转换**。

## 目录树与入口

```
rethinkskill/
├── src/rethinkskill/          核心包（零第三方依赖，纯 stdlib！）
│   ├── benchmarks/            6+14 个 benchmark 声明/loader/scorer（scoring.py 全程序化判分）
│   ├── providers/             openai_compatible / codex / claude-code / gemini-cli 四种 transport
│   ├── runtime/               任务冻结、workspace、执行、call 记账（runner.py 1294 行最大）
│   ├── evolution/             loop.py(1118行,主循环) / optimizer.py / protocol.py(gate) / native.py
│   ├── evaluation/ evidence/  确定性判分 + 离线证据校验（validate-run 等）
│   ├── integrations/ utils/ cli/
├── integrations/              first-party 可选包：spreadsheetbench（openpyxl 判分+执行）、alfworld（官方环境 harness）
├── experimental/integrations/ 14 个 external 扩展（SkillRL 7 个 QA、MCE 5 个、WebShop、MCP-Atlas）——非论文范围
├── configs/protocols/skillopt_lite.json   论文协议参数（轮数/arm/split 大小/gate 死区）
├── examples/live_smoke/       合成 fixture（qa + alfworld items.json + skill.md），零模型 smoke 用
├── docs/  ARCHITECTURE.md / BENCHMARKS.md / REPRODUCIBILITY.md
├── tests/ 19 个文件约 150 个 test 函数（全部零模型调用）
└── .github/workflows/ci.yml   CI：py3.10/11/12 × pytest+ruff+publication 校验+wheel 构建
```

CLI 入口：`rethinkskill`（pyproject scripts）。关键命令：`native-preflight`（零模型冻结检查）、`native-run`（单次执行）、`native-evolution-preflight` / `native-evolve`（进化循环）、`evaluate-cases` / `validate-run` / `validate-evaluation`（离线复验）、`benchmark-catalog` / `provider-catalog` / `plan-protocol`。所有 live 调用必须显式 `--authorize-model-calls`，credential 只接受环境变量名（`--api-key-env`），不接受明文。

## engineering_plan 断言核实

| 断言 | 结果 |
|---|---|
| 支持 OpenAI-compatible endpoint（本地 vLLM 直接接） | **属实，带一个坑**。`providers/openai_compatible.py`：标准 `POST {base}/v1/chat/completions`、Bearer key、`--api-base-url` 任意 URL、支持 image_url data-URI（DocVQA 用）。vLLM 的 OpenAI server 开箱即接。**坑：payload 只发 `model`+`messages`（+可选 `reasoning_effort`），不传 temperature/top_p/seed/max_tokens/n**——k=8 真采样要么改这个 193 行小文件（加参数很容易），要么 vLLM 启动时用 `--generation-config`/server 默认覆盖。另外是单条 user message、无 system role、无多轮 tool-use（native harness 是单轮范式；ALFWorld 的多轮走 runtime/interactive.py 的 harness-owned episode） |
| 有 CI | **属实**。`.github/workflows/ci.yml`：push/PR 触发，3 个 Python 版本矩阵，pytest（零模型）+ 3 个 experimental 包测试 + ruff + `verify_publication.py`（防泄漏扫描）+ `plan-protocol` 校验 + 6 个 wheel 构建校验，15 分钟超时 |
| 有 smoke test | **属实**。README/REPRODUCIBILITY 给了 `native-preflight --dataset examples/live_smoke/qa` 的零模型 smoke（冻结 fixture+skill+任务输入+输出 scope，不打模型）；examples/live_smoke/ 自带合成数据 |
| 有复现文档 | **属实**。docs/REPRODUCIBILITY.md：安装、preflight、evolve、离线 validate、release 检查。**但注意边界声明**：repo 只含代码+合成 fixture，"formal trajectories, results, ledgers, receipts, manuscript sources" 全部不在 public tree、也不会被重建——论文数字不能从 repo 直接 replay |

## 进化循环：完整，能产生 edits（不只是评测框架）

`evolution/loop.py::execute_evolution`（round 0 先做 initial validation，然后逐轮 `execute_evolution_round`）：

1. **training**：当前 skill 在 train split 全量执行 → 每题 feedback row（含 pass/fail、verifier 诊断）；
2. **feedback view 过滤**：`filter_feedback` 按 arm（normal=[failed,passed] / fail_only / success_only，configs 里定义）；
3. **optimizer propose**：`ModelSkillOptimizer` 渲染确定性 prompt（含当前 skill、允许的 feedback 类别、训练 feedback JSON、**接受/拒绝历史**），要求返回严格 JSON `{operation: add|delete|replace|noop, candidate_skill, rationale}`；optimizer 与 executor 可用**不同 provider/模型**（`--optimizer-transport`）；
4. **validation gate**：`protocol.py::gate_decision`——`delta ≥ hard_dead_band` → accept（若 > best_hard 则 accept_new_best）；`delta ≤ −dead_band` → reject（regression_streak+1）；中间带内若配置了 `soft_rescue_delta` 且 soft metric 提升够多 → accept（不更 best）；否则 flat。**注意与论文"validation 不降即接受"的表述差异：repo 版是带死区的四段决策**（livemath/searchqa/docvqa 死区 0.01，officeqa/ssb/alfworld 0.02；ssb 还有 soft_rescue 0.05）；
5. **落盘**：每轮写 candidate skill 文件、optimizer invocation/raw/EXECUTION.json、round payload（含 parent/candidate/current/best 四个 SHA-256、gate action、喂给 optimizer 的 feedback rows、call 记账）；结束出 receipt，可 `validate-run` 离线复验。

对我们最有价值的：**round payload 天然就是 M1 TraceLogger + edit_manifest 的 80% 字段**（skill 版本 hash 谱系、per-task pass/fail、gate 决策、optimizer 可见证据都有了）；缺的只是 per-task × k 次重跑和预测字段。

## benchmark 适配层（6 个论文 release）

| benchmark | 接入方式 | 判分（全程序化，无 LLM judge） | 数据来源 |
|---|---|---|---|
| searchqa | 内置 QA harness（benchmarks/qa.py） | normalized exact match + token F1 + substring | **不随 repo 分发**，自备目录 `<root>/<split>/items.json`，行格式 `{id, question, context?, answers[]}`（见 examples/live_smoke/qa）；论文用 SkillOpt-Lite 固定子集 400/200/1400 |
| officeqa | 内置 document QA harness | adapter-normalized answer match | 自备；官方 github.com/databricks/officeqa，49/49/148 |
| docvqa | 内置 visual QA harness（page image 附件走 data-URI） | answer match（ANLS 阈值判定） | 自备；107/53/374 |
| livemath | 内置 seeded-choice harness | `verify_livemath`：label 归一化（strip/upper/去 `.):`）→ 不匹配再试 choice 全文匹配 → 再试首 token；与 gold label 精确比对 | 自备；行含 `choices[{label,text}]` + `correct_choice`；**36/35/106** |
| spreadsheetbench | first-party 可选包 `integrations/spreadsheetbench`（pip install -e） | openpyxl 打开输出 workbook，对 `answer_position`（如 `Sheet1!C2`）做单元格值比对；任务目录含多组 test case（输入/期望工作簿对） | 自备 Verified-400 数据；**train pool 80（每轮 batch 40）/39/281** |
| alfworld | first-party 可选包 `integrations/alfworld`；官方 corpus+环境必须另装 | 环境终端 success（harness-owned，不假装冻结文本可判分） | 自备官方资产；200/140/134 |

另有 14 个 external 扩展（NQ/TriviaQA/PopQA/HotpotQA/2Wiki/MuSiQue/Bamboogle/FiNER/USPTO-50K/Symptom2Disease/LawBench-charge/AEGIS2/WebShop/MCP-Atlas），tier=external，非论文范围，默认不加载（需 `--load-benchmark-plugins`）。capability 体系把"声明/scorer/harness/runtime 就绪"四件事分开查（`rethinkskill benchmark-catalog` 现场验机）。

## LiveMath / SpreadsheetBench 题目数与 split（直接抄 configs/protocols/skillopt_lite.json + 论文 A1/A4）

- **LiveMath：train 36 / validation 35 / test 106**；每轮用全量 36 训练；robustness panel R1a(97)+R1b(100)+R2(100)+R3(100)，transfer 只有 T2(4)+T3(2)（T1 不可用）。k=8 成本：heldout 106×8=848 次单轮生成/侧——最便宜，engineering_plan 的估算成立。**注意 val 只有 35 题，1 题=2.86 分，gate 噪声极大**（论文 A24 里候选 validation 分 40→5.7→54.3 乱跳），Phase 0 起步用它做 H0 分解正合适。
- **SpreadsheetBench：train pool 80（每轮 batch 40）/ validation 39 / test 281**（Verified-400 划分）；R1(99)/R2(100)/R3(100)，T2(100)/T3(57)。多步文件操作+本地判分脚本，成本中等；true regression 主战场。
- searchqa 的 val/test 在 config 里是 **null**（"未解析，不推断"）——论文数字 400/200/1400 只在纸上，备胎起步若用 searchqa 需自定 split；用 LiveMath/SSB 无此问题。

## 当备胎基座缺什么（按堵点排序）

1. **采样参数控制缺失**：openai_compatible 不发 temperature/top_p/seed/n。k=8 需真采样（严禁贪心）→ 两条路：改 provider（+约 10 行）或 vLLM server 侧设默认 generation config。必改其一，工作量小但必须进 Phase 0.1 清单。
2. **数据集与转换脚本自备**：repo 不分发任何数据；items.json 格式简单但 LiveMath 快照（LiveMathematicianBench 2025-11~2026-02）与 SSB Verified-400 的原始→items.json 转换要自己写；ALFWorld 还要装官方环境。
3. **不是论文原始 orchestrator**：config 的 evidence_note 自认 sizes/gates 是"从 maintained formal orchestrator family 迁移"；公开 optimizer prompt 也没有论文的"至多 4 个 edits"上限（只有单 JSON add/delete/replace/noop 合同）。复现论文数字不在保证范围——对我们无所谓（我们要的是循环仪器，不是复现它的数），但引用时别说"官方代码可复现论文结果"。
4. **无 per-task k 次重跑原生支持**：`robustness_repeats: 3` 是 R/T 探针概念，不是 per-candidate k 采样。M4 RerunHarness 仍需自研（可复用它的 evaluate-cases 确定性判分和 receipt 机制当地基）。
5. **吞吐/并发未见 worker 池参数**：论文的 20/8/4 workers 属于未公开的 orchestrator；repo 的 native runner 看起来逐题串行。8 卡 vLLM 吞吐要靠我们在外层并发（或小改 runner）。
6. 小点：evolution 的 executor prompt 是单轮单 user message（无 system role），与 SkillOpt 的 harness 形态不同；ALFWorld 多轮在 interactive runtime 里另有一套。

## 其他值得记的

- **依赖为零**：核心包 `dependencies = []`（全 stdlib），可选 openpyxl。国内服务器装它不需要任何网络下载之外的东西——备胎可用性大加分。
- **与 SkillOpt 的关系**：README 明说被引用的系统（SkillOpt 等）"are literature context, not bundled reimplementations"；协议名叫 `rethinkskill_skillopt_lite`，SearchQA 用 SkillOpt-Lite 子集；论文 Listing 3 的 sandbox 错误名 `SKILLOPT_GENERATED_CODE_FILE_SCOPE_BLOCK` 显示他们实验环境沿用了 SkillOpt 生态组件，但 repo 本身是独立实现。
- **可测试性**：约 150 个零模型 test（gate/protocol/verifier/adapter/hash/lineage 都有单测），`pytest` 直接跑；这让我们改 gate 或 provider 时有回归保障——比 SkillOpt 那种大仓强。
- **安全/证据卫生设计可以抄**：manifest 冻结在执行前、receipt 绑定输出、离线 validate 不打模型、publication verifier 防泄漏——与我们"manifest 必须在重跑前落盘（防预测泄漏）"的需求同构。
