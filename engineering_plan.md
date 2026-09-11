# 2.1 工程实施计划

v1，2026-09-10。前提：entry_point_discussion.md 的 2.1（regression prediction）已认可。本文档回答两个问题：**站在谁的代码上**、**每一步具体做什么**。所有基座的代码可用性都在今天核实过。

---

## 0. 基座决策：站在别人的工作上

你的判断是对的——不该自搭玩具循环。skill 自进化这条线恰好三个关键工作都放了官方代码，权威性和可用性可以兼得：

| 候选 | 代码（已核实存在） | 权威性 | 可用性 | 给我们当什么 |
|---|---|---|---|---|
| SkillOpt | github.com/microsoft/SkillOpt（aka.ms/SkillOpt 跳转） | skill 进化的效果天花板（52/52 格全最优），微软官方 | 含完整循环：rollout、reflection、bounded editing、validation gate；**官方就测过 Qwen3.5-4B 当 executor** | **进化循环基座**——负责产生真实的 edits |
| Rethinking Skills 框架 | github.com/HKUST-KnowComp/rethinkskill | 2608.02636 的官方框架，就是那篇受控研究 | 受控实验是它的本职：三种 feedback arm、6 个 benchmark 适配（SearchQA/OfficeQA/DocVQA/LiveMath/SpreadsheetBench + ALFWorld）、**支持 OpenAI-compatible endpoint（本地 vLLM 直接接）**、有 CI、smoke test、复现文档 | **实验协议参照 + benchmark 适配层**；若 SkillOpt 代码难用，它是完整备胎 |
| AHE 官方代码 | github.com/china-qijizhifeng/agentic-harness-engineering（复旦+北大+奇绩之峰） | 我们整个故事的靶子论文 | 有 manifest / decision observability 的实现 | **manifest schema 来源**——预测清单格式照抄它，我们的数字和它的 11.8% 直接可比。不用它的循环（coding-harness，太贵） |
| HarnessLens | github.com/jhxu5214/HarnessLens | 行为感知验证分配的代表作 | 论文自报代码可用 | **Phase 3 的 gate baseline** |

**决策**：SkillOpt 当循环基座 + AHE 的 manifest 当预测协议 + rethinkskill 当协议参照与备胎 + HarnessLens 当 baseline。对外的说法因此很硬：edits 由领域最强的优化器产生，预测协议与 AHE 严格对齐，实验设计遵循 HKUST 的受控范式——三个上游全是官方代码。

**留一手**：开工先做试装对比——SkillOpt 和 rethinkskill 两边同时装（两个人或两个终端并行），谁先跑通 LiveMath 谁当基座。微软 repo 有 Azure 依赖的风险，卡住即切，不恋战。

---

## 1. 系统总览

复用的部分（基座）+ 自研的五个薄模块：

```
┌────────────────── 复用：SkillOpt 循环（executor/optimizer 全换 Qwen）──────────────────┐
│   rollout → reflection → optimizer 提出 edit → validation gate                        │
└──────────────┬───────────────────────────────────────────────────────────────────────┘
               │ 每个 edit（accepted 和 rejected 的候选都截下来）
               ▼
  M3 PredictionElicitor：按 AHE manifest 格式，让 predictor 在 L0/L1/L2/L3 各条件下
     输出预测 JSON（predicted_fixes / predicted_regressions）
               ▼
  M4 RerunHarness：held-out 任务集 k=8 重跑（固定 temp=0.7，不同 seed；vLLM prefix caching）
               ▼
  M5 Labeler：binomial test + BH 校正 → true regression / noise flip / true fix
               ▼
  账本回填：M2 DependencyIndexer（skill→依赖任务倒排）+ edit_history.jsonl
               │
               └→ Analysis：ladder 主表、H0 分解、规模平坦性，全部自动生成

  M1 TraceLogger 横贯全程：每个 rollout 记录 (task, skill 版本 hash, 是否用到 skill, pass/fail)
```

数据流一句话：循环产生 edit → 采预测 → 重跑打标 → 回填账本 → 下一个 edit。predictor 永远见不到重跑结果之后才写的东西（时间线隔离，防泄漏）。

### 1.1 一次 edit 的完整旅程（runtime 视角）

上面的模块图是"系统由什么组成"，这张图是"一次改动怎么走完全程"——最终论文里 method figure 的原型：

```
 editor 提出改动
 "skill#12: 先删空行 → 先查表头再删空行"（想修 3 道错题）
        │
        ▼
 ① 查账本1（Dependency Index）：谁依赖 skill#12？
        │      → 做对的题 {7, 23, 55, 91, 102} 用过它
        ▼
 ② Impact Predictor 打风险分（Qwen-9B）
    输入：改动 diff + 依赖题信息 + 账本2里类似改动的往绩
        │      → task55: 0.9   task91: 0.7   task7: 0.2 ...
        ▼
 ③ 定向验证：只重跑「声称要修的 3 道 + 风险 top-m」，每题 k=8
        │                        （而不是全量重跑 200 道）
        ├── 抓到 true regression（task55: 7/8 → 1/8）
        │        ▼
        │   ④ 拒绝，把证据喂回 editor："你会弄坏 task55，
        │      它依赖旧的删空行行为" → editor 重改 → 回到顶部
        │
        └── 没抓到，且错题确实修好了
                 ▼
             ⑤ 接受，改动入库
                 ▼
             ⑥ 预测 vs 实际写进账本2（predictor 越用越准）
```

流程一句话：**查依赖 → 算风险 → 只验高危 → 坏了打回**。注意与 Phase 的对应：Phase 0–1 阶段这个 pipeline 只跑到③（收集预测和标签，不拦截）；④⑤的拦截逻辑到 Phase 3 的在线闭环实验才启用——前期我们是观察者，后期才是干预者。

---

## 2. 数据 schema（开工第一件事就定死——这些格式就是"占坑"的实体）

```jsonc
// edit_manifest.json —— 每个 edit 一条，字段对齐 AHE
{
  "edit_id": "e0042",
  "skill_id": "s12", "skill_version_before": "hash", "diff": "...",
  "motivation_evidence": ["task_007", "task_113"],          // 想修哪些错题
  "predictions": [                                           // 同一 edit 多个条件
    { "condition": "L0|L1|L2|L3", "predictor": "qwen3.5-9b",
      "predicted_fixes": [...], "predicted_regressions": [...], "risk_scores": {...} }
  ],
  "verdict": {                                               // 重跑后回填
    "pass_rate_before": {"task_055": "7/8"}, "pass_rate_after": {"task_055": "1/8"},
    "true_fixes": [...], "true_regressions": [...], "noise_flips": [...]
  }
}
// dependency_index.json
{ "s12": { "task_055": {"success_uses": 5, "mode": "referenced|injected", "last_seen": "r7"} } }
// splits.json —— evolve_split / heldout_split，一次定死不再动
```

---

## 3. 分阶段任务分解

原来实验的"五步"在这里展开成四个 Phase。Phase 只表示**依赖顺序**（后一阶段吃前一阶段的产出），不代表时间安排；每个 Phase 内标出能并行的任务，尽快压缩。

### Phase 0：最小闭环 + H0 + L0

| # | 任务 | 并行性 |
|---|---|---|
| 0.1 | vLLM 部署 Qwen3.5-4B/9B，开 OpenAI-compatible endpoint（基座零改动接入） | 与 0.2、0.3 并行 |
| 0.2 | 基座试装：SkillOpt 跑通 LiveMath（先测 Qwen3.5-4B 的 base pass rate，<15% 则换 9B 或改 ALFWorld 起步）；卡住即切 rethinkskill，两边可同时装 | 与 0.1、0.3 并行 |
| 0.3 | M1 TraceLogger + splits 定死 + manifest schema 定稿 | 纯写代码/文档，与 0.1、0.2 并行 |
| 0.4 | 最小进化 run：evolve split 上 10–15 个 edit（accepted/rejected 候选都留），每个 edit 前后对 heldout 做 k=8 重跑 | 依赖 0.1–0.3 |
| 0.5 | M5 打标，出两个数字：**H0**（k=2 flip 里 noise flip 占比）和 **L0**（editor 自报预测对 true break 的 precision/recall） | 依赖 0.4；打标脚本可提前写好 |

算力量级：15 edits × 约 120 题 × 8 rollouts（after 侧逐 edit，before 侧按 parent 共享）≈ 1.5–2 万次生成，LiveMath 单轮生成很短，8 卡 vLLM 压力很小。

**go/no-go**：管线稳定；edits 有真实效应（true fix 与 true regression 都存在，各 ≥10 个）；L0 复现 blindness。若 true regression 几乎不出现 → 换 SpreadsheetBench（skill 效应最大 +32~38）或放宽 edit 幅度再试一轮；仍无 → 这个 testbed 里现象不存在，回到选题讨论。这是诚实的 kill 条件。

### Phase 1：information ladder L1–L3 —— method 主件在此定型

| # | 任务 | 并行性 |
|---|---|---|
| 1.1 | M2 DependencyIndexer 上线；"用到 skill"两种判定（注入即算 vs 轨迹引用才算）做校准小实验：抽 30 个 (edit, task) 做反事实消融——把 skill 删掉重跑，看哪种判定更接近真依赖。协议可直接借 SkillAudit (2606.14239) 的 paired trajectory auditing（同任务带/不带 skill 对跑）并引用之 | 与 1.2 并行 |
| 1.2 | edits 扩量到 ~100：进化自然攒 + 对同一库状态批量采 optimizer 的候选 edits（便宜且合法——我们测的是预测能力，不是进化质量） | 与 1.1 并行，GPU 常驻任务 |
| 1.3 | L1/L2/L3 预测采集：同一 edit、同一 predictor、只换上下文；每条件采 3 次平均，压预测方差 | 依赖 1.1；可对已完成的 edit 边扩量边采 |
| 1.4 | 中期分析：生死格（L1−L0 的 recall 增量）+ 规模平坦性（editor 换 4B/9B/gpt-oss-120b 各测 L0/L1） | 依赖 1.3，分析脚本提前写 |

**go/no-go**：任一 L 级显著抬升 recall → Phase 2 做训练版；全平 → 转 H3 叙事，Phase 2 改为上限量化（oracle 信息递减实验 + 挂 2609.08175 的理论）。

### Phase 2：L4 trained predictor + conformal

| # | 任务 | 并行性 |
|---|---|---|
| 2.1 | 标签集构建：~100 edits × heldout → (edit, task, label)；true break 稀少 → 正例全保、负例按风险分层采样 | 依赖 Phase 1 的标签，脚本可提前写 |
| 2.2 | 9B SFT（LoRA 起步；输入 = L1/L2 证据 + 任务描述，输出风险分）；对照 = prompted-with-L1L2；指标 AUC、recall@m；训练本身只需数小时 | 依赖 2.1 |
| 2.3 | split-conformal 校准：控 FNR（true break 落入风险集合覆盖率 ≥90%），报告集合大小-覆盖率曲线 | 纯统计后处理，依赖 2.2 |

**go/no-go**：trained ≥ prompted 才把训练版装进 pipeline，否则用 prompted 版继续。

### Phase 3：gate 对照 + 写作

| # | 任务 | 并行性 |
|---|---|---|
| 3.1 | **离线重放对比**（省钱关键）：full rerun / random-m / HarnessLens 式 / ours 四种 gate 策略，在已收集的 (edit, labels) 数据上离线模拟 cost-coverage 曲线——零新增 rollout | 标签齐了随时可跑，不必等 Phase 2 全完 |
| 3.2 | 在线闭环验证：predictor-gated evolution vs 总分 gate，2 seeds × 1 benchmark，看单调性和最终分（全计划唯一的大跑量） | 依赖 Phase 2 的 predictor |
| 3.3 | 写作：理想 abstract 已有，核心表格由 Analysis 自动生成 | 与一切并行，从 Phase 0 起就写 |

关键路径提示：全计划的硬依赖链只有一条——**基座跑通 → 攒 edits+重跑标签 → 训 predictor → 在线闭环**；其余所有任务都挂在这条链的旁边，随时并行。压进度就是压这条链，GPU 不空转的判据：链上永远有任务在跑。

里程碑决策点：Phase 0 出数后，可把"测量协议 + H0 初步数字"写成 4 页 tech note 挂 arXiv 占坑（防复旦系抢发；代价是暴露方向）——需要你和导师拍板。

---

## 4. 关键工程决策与已知的坑

- **k=8 的随机性来源**：temperature=0.7 固定、seed 不同；决不能贪心解码（8 次全一样等于 k=1）。模型版本、prompt 模板、解码参数全程 pin 死。
- **统计卫生**：约 200 题 × 100 edits 的多重比较 → BH/FDR 校正，raw 和 corrected 双轨报告；外加效应量门槛（pass rate 下降 ≥2/8 才进入候选）。
- **"用到 skill"的判定偏差**：注入 ≠ 依赖。1.1 的反事实消融实验就是为校准这个，30 个样本够出一个判定规则。
- **benchmark 依赖坑**：SpreadsheetBench 需要表格判分脚本环境（openpyxl 一类）；OfficeQA 确认数据可下载；DocVQA 要 VLM，排除；ALFWorld 便宜但 skill 效应弱（2608.02636 的结论），只留作泛化点缀。
- **SkillOpt 代码风险**：微软 repo 可能绑 Azure/内部服务 → 0.2 的两天止损线 + rethinkskill 备胎，两边 benchmark 集合相同，切换成本低。
- **预测泄漏**：manifest 必须在重跑之前落盘（时间戳强制），predictor 的任何输入不得包含重跑结果。
- **吞吐**：skill 文档是所有请求的共享前缀，vLLM 开 prefix caching；粗估 8×A100 上 4B executor 聚合吞吐足以支撑每天数万次短轨迹任务。

---

## 5. 需要拍板的三件事

1. **起步 benchmark**：已定，见 §6——Phase 0 用 LiveMath，Phase 1 加 ALFWorld 和 SpreadsheetBench。
2. **Phase 0 后要不要挂占坑 tech note**（防抢发 vs 暴露方向）。
3. **要不要花几百美元加一列 frontier API 对照**（可选项，砍掉不影响主结论；按"先用 Qwen"的原则，这项默认押后）。

---

## 6. 数据集与模型选型（09-10 定稿）

### 6.1 Benchmark：LiveMath + ALFWorld + SpreadsheetBench

先回答"SkillOpt 用什么训练"：**没有外部训练语料**。它对每个 benchmark 做 train / selection / test 三切，在 train split 上滚 rollout、打分，optimizer 据此改 skill 文档，selection split 上过验证门，test split 报数。所以我们的"数据集"问题 = 选哪些 benchmark + 怎么切 split。每个 split 的具体大小在它的 docs 里（README 未列），Phase 0 clone 后确认。

三个入选，各自的理由：

| benchmark | 入选理由 | 判分方式 |
|---|---|---|
| LiveMath（LiveMathematicianBench） | 组内已有人跑通（对齐现成经验）；单轮选择题，rollout 最便宜，k=8 成本最低；**2608.02636 在它上面记录过"过了 validation、test 掉 6.6 分"的 regression 先例**——我们要研究的现象在这出现过 | 选择题精确匹配，程序化 |
| ALFWorld | 组内已有人跑通；SkillOpt / WikiSkill / SHAPER 都用，可比性好；多轮但每步生成短，eval-only 成本可控 | 环境 success 信号，程序化 |
| SpreadsheetBench | 我们的 story 需要它：skill 效应最大（+32~38.9，oracle 采样落后 31 分）→ skill 真正 causal → edit 引发 true regression 的概率最高 | 判分脚本，程序化 |

三个全是**程序化判分**——刻意避开 LLM-judge 类 benchmark：我们的 ground truth 是全文的地基，不能再叠一层 judge 噪声。

排除说明：DocVQA 要 VLM，出局；SearchQA 是知识型任务、skill 可被采样替代（2608.02636），skill 的因果作用弱，regression 会被噪声淹没，不适合当测量场；OfficeQA 降为备胎（SpreadsheetBench 判分环境配置卡壳时顶上）。

Phase 排程相应修订：**Phase 0 用 LiveMath**（最便宜 + 组内经验 + regression 先例），Phase 1 加 ALFWorld 和 SpreadsheetBench。

Split 设计：每个 benchmark 的题目池切三份——evolve split（交给 SkillOpt 循环，等价于它原生的 train+selection）、held-out measurement split（只做 k=8 重跑，对任何优化不可见，我们所有主表数字出自这里）、final test（论文终表，动都不动）。SkillOpt 原生的 test split 直接留作我们的 final test。

一个必须先测的风险：Qwen3.5-4B 在 LiveMath（数学论文推理）上 base pass rate 可能太低。Phase 0 第一件事就是测 base rate——若 <15%，executor 换 9B，或起步 benchmark 换 ALFWorld。

### 6.2 模型（全 Qwen 起步；每个 SKU 都来自已核实论文用过的型号）

| 角色 | 首选 | 扩展/备选 | 依据 |
|---|---|---|---|
| executor（做题） | Qwen3.5-4B | Qwen3.5-9B（4B 在 LiveMath 太弱时切换） | SkillOpt 官方 executor 之一；WikiSkill 在 4B/9B 上都测出技能效应 |
| editor / optimizer（改 skill） | Qwen3.5-9B | 规模阶梯：Qwen3.5-4B → 9B → Qwen3.6-35B-A3B（SkillOpt 官方 executor，MoE 激活约 3B，1–2 卡可跑）→ 可选第四档 gpt-oss-120b（非 Qwen，MXFP4 单卡，2605.30621 的 mid-tier 主力） | 阶梯直接供 T1 的规模平坦性行 |
| impact predictor（prompted，L0–L3） | 与 editor 同档同模型 | — | ladder 的受控要求：同模型、只换信息 |
| impact predictor（trained，L4） | Qwen3.5-9B + LoRA SFT | 全参（显存富余时） | Harness-R1 在 9B 档验证过 outcome 训练路径 |
| 判分 | 无 LLM，全程序化 | — | 见 6.1 |

Serving：vLLM 起 OpenAI-compatible endpoint（SkillOpt README 确认自带 `openai_compatible` backend，多后端列表里明确有 Qwen）。布局示例：4×A100 跑 4B 的多个 replica（执行吞吐主力）+ 2×A100 跑 9B + 2×A100 机动（35B-A3B / LoRA 训练 / 重跑高峰）。解码：executor rollout 固定 temp=0.7、top-p 0.95、seed 各不同（k=8 需要真采样，严禁贪心）；editor/predictor 每条件采 3 次取平均。权重版本、vLLM 版本、prompt 模板哈希全程 pin 死。

### 6.3 k=8 成本精算（含一个重要省钱点）

省钱点：**同一 parent 状态下的所有候选 edit 共享同一份 before 侧 pass rate**——before 每个 parent 只跑一次，只有 after 侧逐 edit 跑，重跑成本近乎减半。

- LiveMath：held-out 约 100–150 题（实际按数据集定）× 8 ≈ 1 千次单轮生成/侧；100 个 edit 的 after 侧 ≈ 10 万次生成，4B/9B 的 vLLM 吞吐轻松覆盖。
- ALFWorld：标准 unseen 集 134 局，取 100 局 × 8 × 约 15 步 ≈ 1.2 万步生成/侧——较重，Phase 1 起只对高风险子集全跑（正好就是定向验证的动机本身）。
- SpreadsheetBench：单题多步文件操作，中等；判分脚本本地跑。
