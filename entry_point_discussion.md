# 切入口讨论：agent 说不出自己的改动会破坏什么

v2，2026-09-10。相比上一版的变化：2.1 整节改成直白说法；旧第 5 节（学长信息）已拆散并进对应章节，不再单列；新增 §4（预测能力怎么提上去的 brainstorm）和 §5（你提的"经验选择性内化"想法）。所有论断带 arXiv 编号，可抽查。

---

## 0. 两个前置确认

### 0.1 算力：你能做什么、不能做什么

分三档，直接回答"我能不能做 harness 进化"：

1. **AHE / Evo-Harness 那种完整 harness 进化：不能做。** 它们的开销是 API 钱不是 GPU：AHE 三个角色全用 GPT-5.4 跑 32 小时（2604.25850）；Evo-Harness 自报 API 成本十万美元量级（2608.15071）；SkillOpt 单个 benchmark 训练烧 20M–214M tokens 的 GPT-5.5（2605.23904）。这个量级跟你有几张卡无关。
2. **小规模、单组件的进化循环：能做，全开源模型就够。** SkillOpt 论文自己就用 Qwen-3.5-4B 和 Qwen-3.6-35B-A3B 当过 executor；WikiSkill（2608.27454）在 Qwen 4B/9B/27B 上测出 +12%~24% 的技能增益，说明小模型上效应存在、测得出来；组内已有人几周内复现了 SkillOpt，证明这条管线在你们的资源下走得通。
3. **本文首选方案（2.1）需要的比第二档还少。** 它不要求进化做出好成绩，只要求循环能持续产生"改动"、每次改动后能重跑打分。进化循环是仪器，不是贡献。

一句话：你做不起"以进化系统为卖点"的论文，但完全做得起"以进化过程为研究对象"的论文。2.1 属于后者，executor 和 editor 全用 Qwen，8×A100 80G 够。

### 0.2 现象本身有多硬（AHE 的原始数字）

AHE 的机制：每次改 harness 前，editor 要写一份 manifest——预计修好哪些任务、预计有回退风险的任务是哪些；下一轮跑完对答案。结果：

- 猜"会修好什么"：precision 33.7%（瞎猜 6.5%），recall 51.4%（瞎猜 10.6%）——约 5 倍随机；
- 猜"会弄坏什么"：precision 11.8%（瞎猜 5.6%），recall 11.1%（瞎猜 5.4%）——仅 2 倍随机，约等于不会。

原文两句话："The agent can justify why an edit should help, but it cannot reliably name the tasks the same edit is about to break, which is what produces the non-monotone steps in the evolution curve." 以及 "Closing this gap is the clearest direction for future self-evolution loops."

旁证（说明"没人预见到的破坏"是全领域现象，不是 AHE 一家的）：SEAGym 发现更新太频繁会伤 held-out 任务（2606.17546）；Rethinking Skills 有 validation 通过但 test 掉 6.6 分的案例（2608.02636）；2606.04703 的 global injection 造成 63.8% 提前作答；Evo-Harness 里 Sonnet 进化后反而掉 2.7 分。

两面性：AHE 自己点名这是"最清晰的未来方向"，而 AHE、AgentDevel、HarnessLens 三篇都出自复旦系——窗口存在，估计 3–6 个月。

---

## 1. 相邻工作盘点

### 1.1 火的方法是不是都有一个 editor？——是，全都有

你问的这件事我逐个核了。"editor"指：一个读执行反馈、然后产出修改的角色（SkillOpt 里叫 optimizer）。结果：

| 方法 | editor 角色 | 它读什么 → 改什么 |
|---|---|---|
| SkillOpt (2605.23904) | optimizer（GPT-5.5） | 打分后的 rollouts → skill 文档的增/删/改 |
| SkillOpt-Lite (2607.03451) | zeroth-order proposer | 把 skill 优化形式化为零阶优化，proposer 出候选改动 |
| GEPA (2507.19457) | reflection 组件 | 读轨迹做自然语言反思 → prompt 修改 |
| ACE (2510.04618) | reflector + curator | 执行反馈 → playbook 的增量更新 |
| AHE (2604.25850) | Evolve Agent | 证据报告 → 七类 harness 组件的文件级修改 |
| Evo-Harness (2608.15071) | evolver | 反思出的候选记忆 → Add/Merge/Revise/Skip |
| WikiSkill (2608.27454) | distiller | 经验 → 知识 → 技能三级蒸馏 |
| TF-GRPO (2510.08191) | 经验库更新器 | 组内 rollouts 相对优势 → 知识库条目 |
| ReasoningBank / AWM | 记忆提炼器 | 成败轨迹 → memory 条目 / workflow |
| Continual Harness (2605.09998) | Refiner | 轨迹窗口 → prompt/子agent/技能/记忆的 CRUD |
| Harness-R1 (2608.02276) / Skill-R1 (2605.09359) | RL 训练出来的 editor | 失败轨迹 → 可执行 harness/skill 修改 |
| AgentDevel (2601.04620) | critic + 可执行诊断 | 症状模式 → 单一 release candidate |
| Self-Harness (2606.09498) | agent 自己 | 失败模式 → 修改提案 |
| Voyager（老祖宗） | GPT-4 写 skill 代码 | 环境反馈 → 技能库 |

结论：**editor 是这个领域的通用零件，没有例外。** 所以"editor 能不能预测自己的改动会破坏什么"这个问题对整个领域成立，不挑方法。更关键的第二件事：这张表里只有 AHE 一家让 editor 顺带做了预测（然后发现约等于随机），**没有任何一篇测量或提升过这个预测能力**。切入点的普适性和空缺同时成立。

### 1.2 处理"破坏"的已有工作，按动词分五类，predict 空着

| 动词 | 论文 | 做了什么 | 没做什么 |
|---|---|---|---|
| detect（事后重跑发现） | AgentDevel（flip-centered gating）、HarnessEvolve (2609.00829)、Janus (2606.31121，memory 更新前在小评测集上比新旧)、HarnessLens (2608.27311，只在行为相关任务上验证)、SkillOpt 等各家 validation gate | 用重跑抓破坏 | 全是事后；不解释为什么事前想不到 |
| undo（事后回滚） | EvoUndo (2608.28363) | 可回滚性验证；发现 600 个变异里 197 个有益变异无法安全回滚 | 反应式；且证明回滚经常失败——反而抬高了"事前预测"的价值 |
| certify（理论保证） | Safe Harness Self-Evolution (2609.08175，9月8日) | 有限数据下安全接受的理论界；证明越接近上界、靠重跑识别真提升的成本越发散 | 纯理论；没碰预测；无实证 |
| diagnose（批评评测协议） | 2607.12227 (Ai2)、2608.02636 (HKUST) | validation 和 test 会背离 | 只诊断不给机制 |
| **predict（改动生效前说出会破坏什么）** | AHE 测了一下，发现约等于随机，停在这里 | —— | **整个格子空着** |

补一句理论背书：2609.08175 证明靠重跑验证的成本会随性能接近上界而发散——所以"用预测缩小验证面"不是锦上添花，是这条路线迟早需要的零件。

---

## 2. 候选切入口

### 2.1 首选：为什么猜不中自己会弄坏什么

**现象，用一个具体场景说。** 技能库里有条技能："处理表格前，先删掉所有空行"。有 3 道题因为它做错了。editor 看到这 3 道错题，把技能改成"先检查表头，再删空行"，它能讲清为什么这样改。但它不知道：另外 5 道原来做对的题恰好依赖旧写法——改完，这 5 道错了。AHE 的数字（见 0.2）证明这不是偶然：修好的能猜个大概，弄坏的基本猜不中。

**要回答的问题只有一个：为什么猜不中？** 四个候选答案，从最便宜的开始查：

- **H0（答案本身是噪声）**：先定义两个词。**flip** = 同一道题在 edit 前后的 pass/fail 状态发生变化，pass→fail flip 就是 regression（被改坏）；**k** = 每题跑几次 rollout。AHE 判定 flip 时每题只跑 k=2 次，而模型输出有随机性：一道题真实 pass rate 若只有 50%，跑 2 次显示的状态基本是抛硬币，edit 前碰巧 pass、edit 后碰巧 fail 就被记成一次 regression——但 edit 什么都没改变，这是 **noise flip**。noise flip 是随机事件，谁都不可能预测。如果 AHE 让 editor 猜的"弄坏名单"里有一大半是 noise flip，那"2 倍随机"是标签质量压出来的，不全是 editor 的问题。
- **H1（信息不够）**：editor 只读过错题记录。"哪些做对的题用过这条技能"这份名单，它从来没见过。
- **H2（相互作用看不见）**：破坏来自技能之间的组合效应（AHE 消融：各组件收益单独加起来 +11.1，合在一起只有 +7.3，system prompt 单独上是 −2.3），单看一条技能推不出来。
- **H3（本质猜不了）**：给再多信息也没用。如果是这样，结论就变成"别猜了，把检测做便宜"，并给出预测上限——正好接 2609.08175 的理论。

**实验，五步：**

1. 自建一个小的技能进化循环。SkillOpt 官方代码是公开的（aka.ms/SkillOpt），executor 换成 Qwen3.5-4B/9B。benchmark 定稿见 engineering_plan §6：LiveMath + ALFWorld（组内已有人跑通，对齐现成经验）+ SpreadsheetBench（skill 效应最强、true regression 最可能出现），全部程序化判分。不用学长的代码，他的复现只证明了一件事：这条管线在组内资源下几周就能跑通。
2. editor（也是 Qwen）每次改技能前写预测：会修好哪几道、可能弄坏哪几道。
3. 改动后把 held-out 的题全部重跑，**每题 k=8 次 rollout，算 pass rate**。这样 regression 就能定义成"pass rate 显著下降"（配 binomial test）：edit 前 6/8、后 5/8 → 在随机波动内，是 noise flip，不算；前 7/8、后 1/8 → 超出随机波动，是 **true regression**。先做 H0：把 AHE 式的 k=2 flip 拆成 true regression 和 noise flip 两堆，分别算 editor 的预测命中率。
4. 对答案，得到我们自己的 blindness 基线（对照 AHE 的 11.8%）。
5. 关键一步，逐级给 editor 加信息再让它猜，每一级对应一个假设：

| 信息级 | 给什么 | 查什么 |
|---|---|---|
| L0 | 只有错题记录和技能本身（现状） | 基线 |
| L1 | + 依赖名单：哪些做对的题的成功轨迹用过这条技能（从已有日志统计，不用多跑） | H1 |
| L2 | + 历史案例：过去改类似东西时实际弄坏过什么 | H2 |
| L3 | + 偷看部分真实答案（oracle） | 预测上限 |
| L4 | 训练一个 9B 预测器，标签来自重跑（对照：被 prompt 的大模型） | 缺能力还是缺信息 |

**核心表格与生死格。** 行 = L0 到 L4；列 = 弄坏预测的 precision/recall（held-out 上）、进化曲线是否单调、省掉的验证次数。生死格：L1 相对 L0 的 recall 增量。

**Method 是什么（09-10 重写版，跟着一次改动的旅程走）。**

现状：所有系统（SkillOpt、AHE 都一样）的流程是 editor 改完 → validation 集跑个总分 → 总分没掉就收。总分会掩盖个体 regression（10 道变好 5 道变坏，总分还是涨的）；想抓个体 regression 就得全量重跑，而 2609.08175 证明这条路成本发散。我们的 method 是在两者之间插一道工序：**改之前先猜哪里会坏，只验那里，坏了打回重改。**

平时维护两本账（零额外算力）：**账本 1 Dependency Index**——每道做对的题用过哪些 skill，从评测日志顺手统计，倒排成"skill → 依赖它的题"；**账本 2 Edit History**——过去每次改动实际弄坏/修好了什么，由 gate 的验证结果自动累积。

一次 edit 的旅程：

```
 editor 提出改动
 "skill#12: 先删空行 → 先查表头再删空行"（想修 3 道错题）
        │
        ▼
 ① 查账本1：谁依赖 skill#12？
        │      → 做对的题 {7, 23, 55, 91, 102} 用过它
        ▼
 ② Impact Predictor 打风险分（一个 Qwen-9B）
    输入：改动 diff + 依赖题信息 + 账本2里类似改动的往绩
        │      → task55: 0.9   task91: 0.7   task7: 0.2 ...
        ▼
 ③ 定向验证：只重跑「声称要修的 3 道 + 风险 top-m」，每题 k=8
        │                          （而不是全量重跑 200 道）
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

一句话：查依赖 → 算风险 → 只验高危 → 坏了打回。它能插进任何有 editor 的系统（§1.1 已核实全都有）。Impact Predictor 有 prompted 和 trained（9B，用重跑标签 SFT）两版，外包一层 conformal calibration 给统计保证（"true regression 以 ≥90% 概率落在风险集合内"）。

**和 ladder 的关系（为什么说实验就是方法的消融，提前跑）**：L1 测"账本 1 有没有用"——有用则组件①入系统；L2 测"账本 2 有没有用"；L4 测"训过的 predictor 是否强过被 prompt 的"。哪级有效，哪个零件装进最终 pipeline。先造方法再消融，审稿人要的正是这些实验；先跑实验让结果决定设计，实验量相同，但不会造错东西。

**怎么证明这个 method 好**：同样验证预算下四家对比——full rerun / random-m / HarnessLens（按观察到的行为选）/ 我们的（按预测的风险选）——比三个数：抓住多少 true regression（cost-coverage 曲线）、进化曲线是否单调、最终分数。

**一个必须回答的质疑（09-10，你提出的）：我们的出发点就是不信 agent 对"会破坏什么"的判断，那 Impact Predictor 的风险分凭什么可信？** 三层回答：

1. **风险分从不当裁判，只当排队依据。** pipeline 里做最终裁决的永远是 k=8 重跑——真实执行，不是任何模型的意见。predictor 错的最坏后果是某道高危题没排进 top-m、漏验了，这退化成随机抽验，不会比现状更差（现状是总分 gate，个体 regression 全靠运气）；它对多少，验证预算就省多少。conformal calibration 再把"漏检率"变成显式控制的量（≤α）。所以我们从头到尾不需要"信"它，只需要"校准"它——这正是统计上处理不可靠预测器的标准姿势。
2. **AHE 证明的是"那种条件下的预测者不行"，不是"这件事不行"。** AHE 的预测者：被 prompt 的、只见过失败证据的、预测从未被训练的、自己评自己改动的。我们的 predictor 四个条件全换：独立模型（提改动的和评风险的分开，作者不当自己的审稿人）、喂依赖证据（L1/L2）、用重跑标签训练过（L4）、预测质量被账本 2 持续校准。这四个变化各值多少，恰好就是 ladder 要测的。**方法不预设信任，实验先挣信任**：ladder 证明分数有用才装 predictor；证明没用就走 H3 分支，不装。
3. **同款逻辑在这个领域有先例。** Harness-R1 实测：被 prompt 的旗舰模型改 harness 是负收益（GLM-5.2 为 −4.3±2.5），被 outcome 训练过的 9B 是 +8.9±1.5。"prompt 出来的判断不可信，被结果训练过的判断可以用"已经被验证过一次，我们把同一条路径搬到"预测破坏"上。

这个质疑本身要写进论文的 discussion——审稿人一定会问同一句，而上面三条就是答案。

**和 SkillOpt 及其他热门方法的 method 级区别（09-10，回应"感觉和 SkillOpt 差不多"）。**

先说为什么会觉得像：因为我们**故意**把研究寄生在 SkillOpt 的循环里——循环是宿主和仪器，不是贡献（§1.1 证明了 editor 循环是全领域通用零件，所以寄生在谁身上都行，选 SkillOpt 只因为它最强最可比）。区别全在 gate 和 gate 之前发生的事：

| 系统 | gate 看什么 | 知道弄坏了哪道题吗 | 有事前预测吗 | 验证预算怎么花 | 论文回答什么 |
|---|---|---|---|---|---|
| SkillOpt | validation **总分**是否严格上升 | 不知道——总分掩盖个体 | 无 | 每个候选全量跑 validation 集 | 怎么把 skill 改得更好 |
| GEPA / ACE / TF-GRPO | 各自的选择信号（Pareto / curator / 组内相对优势） | 不知道 | 无 | 类似，全量或采样 | 怎么改 prompt/context |
| AHE | 下一轮**全量重跑**后的 verdict | 事后知道 | 有，但仅自报、约等于随机、从不训练、从不用于分配验证 | 每轮全量 | 怎么进化 coding harness |
| HarnessLens | 行为相关任务上的定向重跑 | 事后知道（在选中任务上） | 无——选题靠观察到的行为证据，不是 edit 落地前的预测 | 定向（省） | 怎么省验证预算 |
| Janus | 紧凑评测集上新旧 memory 对比 | 部分 | 无 | 小集重跑 | memory 更新收不收 |
| AgentDevel | 以 flip 为一等证据的重跑 gate | 事后知道 | 无 | 大集重跑 | 发布工程式流程 |
| **我们** | **per-task 风险预测 + 定向 k=8 重跑** | **事前有候选名单，事后有确认** | **有：被测量、被喂信息、被训练、被校准** | **top-m 定向 + conformal 兜底** | **破坏可不可预测、缺什么信息、以及由此得到的 gate** |

一句话版本：**SkillOpt 的 gate 是"考完看平均分"；我们的是"考前圈重点、只批重点题、错了说得出错在哪道"。** SkillOpt 从头到尾不知道自己弄坏过哪道题——它只知道平均分没掉。

一个具体场景把差别钉死：某个 edit 修好 10 道、弄坏 5 道，validation 总分 +2。SkillOpt：接受，5 道题无声地死了。AHE：editor 预测不到那 5 道（2 倍随机），下一轮全量重跑才发现，revert——晚一整轮、花全量成本。HarnessLens：行为证据碰巧关联到才抓得到。我们：dependency index 先圈出嫌疑名单，predictor 排序，定向验证抓到，打回 editor 带着证据重改——editor 第二版给技能加了条件分支，10 道修好的保住、5 道也不坏。**这个场景就是论文 intro 的图 1。**

新增的三个部件在所有现有系统里都不存在：dependency index（成功轨迹的依赖倒排——SkillOpt 的 rejected-edit buffer 记的是"哪些改动失败过"，用于提案去重，不是依赖信息）、impact predictor（AHE 的自报预测从未被训练、从未参与任何决策）、以及"预测质量"这个被测量和被保证（conformal）的对象本身。

最后一句诚实话：如果我们跳过测量部分、只交付"SkillOpt + 定向 gate"，那确实是一篇 thin delta 的系统论文，会被淹死在月产 20 篇里。novelty 的主体在测量科学（H0 噪声分解、information ladder、规模平坦性）——gate 是测量结论的应用出口。这就是为什么论文次序必须是 measurement-first：先回答"事前知识是否存在"，方法才有立足点。

分支说明：若 H0 主导，组件 2 换成统计修正（2.2 并入此处）；若 H3 成立，method 部分不存在，论文收缩为测量 + 上限 + 理论挂钩（2609.08175）——唯一没有 method 的分支，也依然可发。

**节奏**：Phase 0（1–2 周）最小循环 + H0 + L0 基线，是整个项目的 go/no-go；Phase 1（2–3 周）ladder L1–L3，跑完 method 主件定型；Phase 2（2–3 周）训 predictor + conformal；Phase 3（2 周）gate 对照 + 写作。方法定型点在 Phase 1 末，但日志格式、manifest 格式从第一天就按组件 1/2 的需要设计，测量阶段的产出（rerun 标签、依赖日志）直接变成 method 阶段的训练数据和系统输入，没有一步丢掉重来。论文的四条 contributions：测量协议与 testbed（可复用）、发现（blindness 的成分分解）、方法（上述 gate）、结果（同预算下单调进化）。

**这篇论文的三种结局，都能发：**
- H1/H2 成立（信息问题）：核心发现是"editor 猜不中，不是模型笨——4B 到 120B 一样猜不中——是因为它只读过失败、没读过依赖；把依赖名单给它，recall 从 11% 升到 X%"。
- H0 成立（标签问题）：核心发现是"AHE 说 agent 预测破坏约等于随机，但它的 regression 标签里 Y% 是 noise flip（本质不可预测）；只看 true regression，修正后的 blindness 是 Z%"。这是对 AHE 最锋利的一刀，只有 k=8 的测量做得出来。
- H3 成立（本质问题）：核心发现是"破坏预测有信息上限，上限是 W；因此验证成本有下界"，接 2609.08175，变成一篇测量+理论的负结果论文。

**理想 abstract 草案**（假装实验全成功写的，数字是占位符，供讨论）：

> Self-evolving agents justify every edit they make, yet predict what the edit will break at barely twice the random rate (AHE: 11.8% precision vs 5.6% random). We ask why. On a controlled skill-evolution testbed with per-task pass-rate ground truth (k=8 reruns), we first show that part of the reported blindness is measurement noise: X% of AHE-style pass-to-fail flips are within sampling noise, and no editor should be expected to predict them. Against true regressions, blindness persists but has a clear cause: it is flat across editor scale from 4B to 120B — the bottleneck is information, not capability. Editors read failure evidence but never dependency evidence: which currently-passing tasks rely on the component being edited. A dependency index computed from existing logs raises regression recall from X% to Y%; a rerun-grounded 9B predictor outperforms prompted frontier editors; the residual Z% of regressions stem from cross-component interactions invisible at edit time, yielding a verification-cost lower bound consistent with [2609.08175]. Plugging the predictor into the acceptance gate makes evolution monotone at a fraction of the rollout budget.

**审稿人四问，怎么接：**
1. 和预算拉平的简单方法比了吗 → 我们不主张"进化赢过采样"；要比的是"预测引导的验证"对"全量重跑"和"HarnessLens 式分配"在同预算下谁抓的破坏多，HarnessLens 直接当 baseline。
2. 评测的题是不是优化用过的题 → 所有预测评估都在 held-out 划分上做（AHE 的死因，不能重蹈）。
3. 换个 evolver 还成立吗 → 主动做成加分实验：editor 从 Qwen3.5-4B 换到 9B 换到 gpt-oss-120b（单卡可跑），若 blindness 平坦即证明缺的是信息不是能力，呼应 2605.30621。
4. 多跑几轮会怎样 → 进化曲线单调性本身就是主指标；顺带记录 editor 的预测会不会随轮数变准（AHE 存了 verdict 但没报告这个）。

**成本（全开源，8×A100 80G）。** executor：Qwen3.5-4B/9B；editor：Qwen3.5-9B，第二档 gpt-oss-120b（MoE 激活 5B，单卡）；frontier API 一列纯可选，砍掉不影响结论。最大开销是打标签的重跑：约 100 个 edit × 2–3 个 benchmark × held-out 100–200 题 × k=8 ≈ 数十万次任务执行，全部是 eval、没有 RL；技能文档是共享前缀，vLLM prefix caching 命中率高；估一到三周扫完，先用 2 个 benchmark 起步可再砍半。L4 预测器是 9B SFT，单节点没问题。

**风险。** 一是窗口：复旦系（AHE/AgentDevel/HarnessLens 同源）大概率在做，估 3–6 个月，所以第一步是把测量协议定稿、测量结果先挂 arXiv 占位。二是同组学长：他在方法赛道（把 skill 进化做得更好，group 采样 + memory——这条赛道 TF-GRPO 已经占了近似位置），你在测量赛道（进化过程的性质），不正面相撞；他的方法将来只是你测量协议可以套用的又一个对象。

### 2.2 次选：接受门的统计效度

现有方法的接受门（分数严格上升才接受）都建立在小样本噪声分数上：89 道题的 benchmark 一道题就是 1.1 分，k=2、单次 run。每一轮"更好才接受"是对噪声的顺序选择，统计上必然放进假阳性、高估收益（winner's curse）。做法：把 gate 形式化为顺序检验，用 anytime-valid 方法（e-process）造一个任意时刻停都控制假接受率的门，再重放已发表管线，量化"多少已接受的 edit 与噪声不可区分"。

现实约束：2609.08175 已把理论层占了（9 月 8 日），剩下的位置是实证审计+实用 gate。好消息是它不用单独立项：2.1 的 k=8 重跑天然产生每题 pass-rate 分布，对比 k=1 gate 和 k=8 gate 各放进来多少噪声 edit，是 2.1 顺带就能出的第一版审计，也是核心表格里"验证成本"一列的对照组。

### 2.3 备选：harness 组件的交互结构

AHE 消融里的发现（收益不可加、prompt 单独为负、memory 单项在难题上反超全家桶）没人认领，AHE 自己留给了 future work。做法是小模型上做组件 factorial 实验、画交互图、给 interaction-aware 的接受规则。缺点：eval 开销大、故事容易滑回系统论文、在复旦射程内。若做了 2.1，H2 那一级会顺带吃掉这个方向一半的内容，所以不单独推荐。

---

## 3. 排序与组合

**2.1 > 2.2 > 2.3。** 2.1 的胜点：现象硬（AHE 数字）、格子确认空着（§1.2）、问题对所有方法普适（§1.1）、四个假设都可裁决且每种结局都能发、成本全开源无 RL、还自动避开了组内竞争。2.2 并入 2.1 当对照组；2.3 并入 H2。

和 oral_vs_borderline.md 的关系：AHE 之所以 borderline，是坐在两个发现上（预测盲区、收益不可加）却讲了系统故事。2.1 就是把它没讲的那个故事拿来当主线——同一堆实验，从问题出发挑，而不是从系统出发攒。

---

## 4. Brainstorm：预测能力怎么提上去

你问"猜不中之后，有哪些办法让它猜得中"。按改动量从小到大排四类，每条给机制、成本、最大风险。前两类就是 2.1 的 information ladder 和 L4，属于第一篇论文；后两类是方法型后续，属于第二篇。

**A 类：不动模型，只喂信息（= 2.1 的 L1–L3）**
- A1 依赖名单：给每条技能维护"哪些题做对时用过它"的清单，从日志统计，零额外跑量。改哪条技能，先看谁依赖它。风险：日志里"用过"不等于"依赖"（可能加载了没起作用），名单会偏大。
- A2 成功轨迹样例：光给名单可能不够，再抽几条依赖该技能的成功轨迹原文给 editor 看，让它看到"别人是怎么靠这个行为成功的"。风险：吃上下文长度。
- A3 历史案例：过去改类似组件时实际弄坏过什么（AHE 已经存 verdict，只是没喂回去；SkillHone 2606.08671 也存了决策历史，但都是给下一轮优化用，不是给预测用）。风险：历史稀疏时没得学。
- A4 心算模拟：让 editor 把改后的技能在依赖题的输入上"脑内走一遍"再报风险。零基建，纯 prompt 改造。风险：模拟本身可能和执行一样不可靠——但这正好是个可测的问题。

**B 类：训练一个预测器（= 2.1 的 L4 及延伸）**
- B1 监督预测器：用重跑得到的（edit，任务）→ 是否弄坏 标签，训一个 9B 分类/排序模型。Harness-R1 的教训直接适用：被 prompt 的旗舰不如被 outcome 训练过的小模型。成本：标签就是 2.1 本来要跑的重跑，白送。
- B2 校准 + conformal：预测器输出风险概率后，用 conformal prediction 圈一个"风险集合"，带统计保证（比如真弄坏的题 90% 落在集合内），验证预算只花在集合里。这是把"预测不完美"变成"预测够用"的标准做法，也是你统计背景的直接用武之地。风险：分布偏移（新技能类型）会破坏保证，需要在线更新。
- B3 把预测准确率变成 editor 的训练信号：editor 不只被训练"出好改动"，还被训练"说准后果"（预测对错进 reward）。AHE 记录 verdict 但从不训练。风险：要 RL，成本上一档，放第二篇。

**C 类：改技能的表示，让破坏变得可预测（设计侧，第二篇的料）**
- C1 声明式作用域：技能创建时必须声明适用条件（trigger/scope，机器可查），受影响任务集就能静态算出来——相当于给技能做"类型检查"。Evo-Harness 的条目已带 trigger/scope 元数据，但没人拿它算影响面。
- C2 出生即带合同测试：每条技能创建时自动配 3–5 道最小用例，固化"别人依赖我的行为"；以后谁改这条技能，先跑这几道。把回归测试从"改动时补"提前到"创建时写"。
- C3 低耦合压力：一条技能被越多类任务依赖，改它的影响面越大；在进化目标里加一项耦合惩罚，鼓励拆细。直接回应 H2。

**D 类：换个用法——预测不必完美，够排序就行**
预测的产品不是"弄坏名单"而是"风险排序"：验证预算从高风险任务往下花，画 cost-coverage 曲线（花 x% 的重跑预算能抓住 y% 的真破坏）。这是和 HarnessLens 正面对比的地方：它按观察到的行为选任务，我们按事前预测选，谁的曲线好谁赢。

**加进 information ladder 的建议**：A4（心算模拟）值得作为 L1.5 插进阶梯——它和 L1 的对比正好把"缺信息"再拆成"缺名单"和"缺推演"两层。

---

## 5. 你的想法：哪些经验进权重、哪些写成 skill——"度"怎么定

这个想法本身是成立的研究问题，而且和 2.1 能接上。先说清它的邻居和空位，再给可操作的拆法。

**已有的和还没有的。** SIA（2605.27276）做了最粗的版本：一个调度 agent 每轮在"改 harness"和"改 LoRA 权重"里二选一——是系统级开关，不是按经验逐条路由。2606.04703 给了最有用的线索：principle 级经验（可复用策略，84% 条目含策略性陈述）经得起多轮内化，instance 级经验（74.4% 含具体 URL）内化了会崩。LMs Need Sleep（2606.03979）管"什么时候整合"，不管"哪条该整合"。Janus（2606.31121）对 memory 更新做接受/拒绝，是二元门不是三向路由。**"按单条经验决定去向（权重 / skill 文档 / 丢弃），并保证不忘旧能力"——这一层截至我核查过的范围没人做。**

**把"度"拆成六个可测的维度**（每条经验打分，路由规则或学习器基于这些分数决策）：

| 维度 | 直觉 | 怎么测 |
|---|---|---|
| 复发频率 | 天天用的值得进权重（省上下文钱），偶尔用的放 skill | 日志里的引用次数 |
| 通用性 | 跨很多任务都对的是 principle，只对一道题的是 instance | 多少个不同任务的成功轨迹用过它 |
| 易变性 | 会过期的东西（某工具的当前版本行为）绝不能进权重——权重改起来贵，skill 文档一行就改了 | 该经验历史上被修订的频率 |
| 置信度 | 错的东西写进权重，清除成本极高（EvoUndo 证明连 harness 回滚都常失败，权重回滚更难） | 重跑验证的通过率 |
| 程序性 vs 陈述性 | 2608.02636 显示程序性知识（多步流程）是 skill 的强项、采样补不回；陈述性知识模型里往往已有 | 条目内容分类 |
| 干扰成本 | 内化它会不会挤掉别的能力 | 内化前后在通用 benchmark 上的回退（RL's Razor 2509.04259 可当理论框架） |

**最小实验**（不贵，纯训练侧）：固定一条经验流（可直接用 2.1 testbed 产出的经验），三个对照——全进 skill、全内化、按上表规则路由——各跑 5–10 轮，比较总效用曲线和遗忘曲线。规则路由赢了，再把规则换成学习出来的 router。

**和 2.1 的合体（这是我认为最有意思的一点）。** 内化就是对权重的一次 edit，于是同一个问题再次出现："这次内化会破坏什么？" 路由决策的本质是：对每条经验、每个可能去向，估计收益和破坏面，选期望最好的。**也就是说，2.1 造的那台"破坏面预测"机器，正是内化门控的前置零件。** 两个工作串成一条线：先在 skill 层回答"改动的破坏能否预测"（2.1），再把答案用到权重层回答"什么值得内化"（本节）。一条叙事：impact-aware self-modification——agent 修改自己之前，先学会评估修改的代价。建议顺序：2.1 先行，本节做第二篇，不并行。

---

## 6. 下一步

1. 你拍板 2.1 是否立项。判断材料都在 §0–§2，缺什么再问我。
2. 若立项，第一周只做两件事：把测量协议写死（regression 的 k=8 定义、held-out 划分、manifest 格式），SkillOpt 代码 + Qwen executor 跑通最小循环（1 个 benchmark、10 个 edit）。
3. 理想 abstract 那句"可转述的话"需要你选或改：候选一"editor 只读过失败，但破坏藏在成功里"；候选二"4B 和 120B 一样猜不中——缺的是信息不是能力"；候选三（H0 版）"AHE 报告的盲区有一半是评测噪声"。
4. 我随时可做：把 L1 依赖名单写成精确定义（"用过"的判定规则）；细化核心表格每格的跑量预算；起草 related work 的四段攻防。
