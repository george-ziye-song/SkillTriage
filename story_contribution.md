# Story 与 Contribution：为什么这篇论文能突出

v2，2026-09-10 重写。重写原因：v1 把"总分 gate 可被 hack"抬成了全篇第一主张，以偏概全——那只是动机里的一个点。本版从 2.1 这篇论文本身出发：它是什么、贡献是什么、为什么比同行突出。结构仍按 oral_vs_borderline.md 第六节的流程（理想 abstract → 核心表格 → 刀 → 负结果预案）。

---

## 0. 这篇论文是什么（story 主线）

一段话说完：自进化 agent 每次改自己的 skill，都可能破坏已经会的东西。现有系统对此**看不见**——gate 只读 validation 总分，per-task 的 regression 被平均掩盖（这是你指出的 hack 通道：修 10 坏 5 总分照涨，循环等于在优化 gate 而不是能力）；也**防不住**——AHE 实测 editor 预测"会修好什么"是 5 倍随机，预测"会破坏什么"仅 2 倍随机。**论文回答一个问题：这种破坏到底可不可预测；如果目前不可，是被什么卡住的。** 四个候选答案（H0 标签噪声 / H1 缺依赖信息 / H2 交互不可见 / H3 本质不可测）在一个受控 testbed 上用 information ladder 逐一裁决，再把裁决结果变成一个 audited gate：查依赖 → 算风险 → 定向验证 → 带证据打回。

贡献四条，按重要性排：

1. **第一个测量协议**：self-evolution 里 regression predictability 的首次系统测量——k=8 per-task 真值、held-out、manifest 先落盘的时间线隔离——附 blindness 的成分分解（多少是噪声、多少是真盲区）。
2. **机制发现**（理想情形下的核心结果）：盲区与 editor 规模无关（4B ≈ 120B），缺的是信息不是能力——editor 只读失败证据，而破坏编码在它从没读过的成功轨迹依赖里。dependency evidence 这个对象由此立起来。
3. **audited gate**：测量结论的应用出口——dependency index + 重跑标签训练的 impact predictor（conformal 校准）+ 定向验证，预算拉平下抓 regression 优于现有 gate。
4. **附带审计**（hack 观察的正确位置）：我们的 per-task 标签顺带量化了现有总分 gate 都接受了什么——净正 / churn / 噪声的成分表。它是动机的实证、T3 的对照基线，**不是中心主张**；哪怕测出现有 gate 很干净，也只是删一段动机，主线无伤。

---

## 1. 为什么突出：拿四条贡献对着同行逐个打

### 1.1 对 AHE：同一个现象，它当花纹，我们当对象

它把 fix/regression 预测精度放进一张表就走了，结论停在"预测不了"；我们把这个数做成研究对象——更干净的标签（k=8 对它的 k=2）、成因（ladder）、用途（gate）。它的三个死因我们各有预防性设计：训练集报数 → 一切数字在 held-out；噪声算术 → 方差本身是研究对象（H0）；词汇通胀 → SkillTriage / dependency evidence / audited gate 每个词配操作化定义和消融。

### 1.2 对 SkillOpt：宿主，不是对手

它展示"skill 能被优化到 52/52 全最优"，从不问"我的 gate 放进来的都是什么"。注意分寸：它自己证明过 validation 和 held-out 同步上升，所以我们不说它的曲线是假的——我们说**总分曲线在原理上看不见 churn**，然后用它自己的循环测给它看。测出它的 gate 干净，是一条发现；测出不干净，是另一条。攻击性为零，信息量拉满。顺带回应八问里"起点公平吗"：我们的起点就是领域 SOTA 的循环本身——从最强系统出发做研究是起点公平的极端形式，不存在 Self-Harness 式"从自己搭的弱起点涨分"的问题。

### 1.3 对 HarnessLens：我们问的是它上游的问题

它把"验证该验哪"做成预算优化问题，信息来源是**观察到的行为**；我们问的是"**落地之前**能知道什么"——它没问的问题。同时它是 T3 里最强的 baseline，正面比一次。

### 1.4 对诊断线（2607.12227 / 2608.02636 / 2605.30621）：它们止于拆台

它们的贡献停在"现有做法有问题"；我们 diagnose → explain → fix 三段全有，而且它们的结论全部变成我们的弹药：预算对照的必要性、上下文进化是稀疏搜索、evolver 能力平坦——引用即防御。

### 1.5 对 2609.08175：给理论装上实证补件

它证明靠重跑验证的成本会发散；我们提供能改变成本曲线的那个部件（预测），并实证它在什么条件下可得。理论+实证正好互为引用。

### 1.6 "删掉全部实验还剩什么"自测

剩四样：ladder 协议（此后任何"agent 能不能预测 X"的问题都能套用）、blindness 成分分解这个概念、dependency evidence 这个对象、audited gate 的算法框。前两样是别人会引用的——够到"半个坐标系"，高于流水线论文两档。另外八问第一条列的四格（定义、定理、受控范式、数据集）我们还能占上"数据集"：Phase 1 攒出的 (edit, task, verdict) 标签集随论文放出，是现成的可引用资产。同时整个工作是一次**搬运纪律**（软件工程的 regression testing / test-impact analysis + 统计的 conformal calibration 搬进 self-evolution 的 gate 层）——这正是 SkillOpt 自己成功的配方，我们在 gate 层复用这个已被验证的模板。

---

## 2. 开工四件套

### 2.1 理想 abstract（v4，以问题为中心；数字为占位符）

> Self-evolving agents routinely break what they have already learned: AHE reports that editors predict what an edit will fix at five times the random rate, but what it will break at barely twice. We ask whether this predictive failure is real, and what causes it. On a controlled skill-evolution testbed (a SkillOpt-style loop with open models and per-task k=8 rerun ground truth), we first show that X% of AHE-style pass-to-fail flips are sampling noise no editor could predict (H0). Against true breaks, the failure persists — and an information ladder locates its cause: it is flat across editor scale from 4B to 120B, but collapses when the editor is given dependency evidence — which currently-passing tasks rely on the component being edited, information present in success trajectories that no existing system feeds back (breakage recall 11% → Y%). Residual failures trace to cross-component interactions, giving a predictability ceiling consistent with [2609.08175]. We turn these findings into an audited gate — dependency-indexed risk ranking with conformal-calibrated targeted verification — which at matched rollout budgets catches Z% of true breaks versus W% for aggregate-score gates (which our labels show silently accept churn and noise edits), and makes evolution monotone.

hack 点的位置就是倒数那个从句——一个从句，不是一个段落。

### 2.2 核心表格（对应 abstract 的主张顺序）

- **T1 information ladder**（论文的心脏）：行 = L0–L4，列 = true-regression 的 precision/recall + editor 规模平坦性。生死格：L1−L0 的 recall 增量。
- **T2 成分分解**：面板 A = AHE 式 flip 的 noise/true 拆分（H0）；面板 B = 现有总分 gate 接受的 edit 的净正/churn/噪声成分（附带审计）。生死格：true regression 存在且 ≥10 个（这是 Phase 0 的 go/no-go）。
- **T3 gate 预算拉平对照**：行 = full rerun / random-m / HarnessLens / ours，列 = 同预算 true-regression 捕获率（cost-coverage）、最终分、单调性违例。生死格：ours vs HarnessLens 同预算列。另加一个锚点行：进化+audited gate vs 同预算纯采样（best-of-n，无进化）——不是为了主张"进化更强"，是为了堵死 Ai2 学派"宿主循环本身值不值"的追问；2608.02636 已证明程序性任务上 skill 不可被采样替代，引它当盾。

主张→表格的对账：abstract 第 1–2 句（盲区存在与 H0）→ T2 面板 A；第 3–4 句（机制：规模平坦 + 依赖证据）→ T1；第 5 句（上限）→ T1 的 L3 行；第 6 句（audited gate 与附带审计）→ T3 + T2 面板 B。每张表的生死格都能在对应主张为假时杀死它，且全部在 held-out 上。

### 2.3 审稿人的刀，每把的折断处

| 刀 | 折断处 |
|---|---|
| ① 预算拉平的简单方法比了吗 | T3 整张表就是预算拉平设计 |
| ② 考卷是不是练习册 | 一切数字在 held-out；manifest 先落盘、重跑后回填的时间线隔离 |
| ③ 换个 evolver 还成立吗 | T1 的规模平坦性行——这把刀被改造成 H1 的证据 |
| ④ 多跑几轮会怎样 | T3 单调性列 + 预测质量随轮数曲线（AHE 存了 verdict 没报告，我们报告） |
| ⑤（专属）你的 predictor 不也是不可信的 agent 吗 | 风险分只排队不裁决、ladder 先挣信任、Harness-R1 先例（entry_point_discussion §2.1 三层回答） |
| ⑥（专属）这不就是搬软件工程的回归测试吗 | 承认并引为模板——搬运纪律是 SkillOpt 验证过的强论文配方；H0/ladder/平坦性是搬运之外的科学部分 |

### 2.4 负结果预案

- **主保险**：H3 成立（ladder 全平）→ 转"预测有信息上限"叙事，T1 变上限量化，挂 2609.08175，与统计审计合并成纯测量论文。
- **次级**：H0 占比极高 → headline 变"AHE 的盲区大半是测量假象"，仍是清晰的发现。
- **附带项归零**：现有 gate 很干净 → 删一段动机，主线无伤（这就是"一个点"应有的权重）。
- **真正的 kill 条件**：testbed 里 true regression 几乎不发生 → engineering_plan Phase 0 的 go/no-go 已经设了这道闸。

### 2.5 可转述的一句话（机制优先排序，Phase 0 数字出来后定）

1. "4B 和 120B 的 editor 预测破坏一样瞎——缺的是信息，不是能力。"
2. "editor 只读过自己的失败，但破坏藏在它从没读过的成功里。"
3. "AHE 报告的预测盲区，X% 是 k=2 评测噪声造出来的假象。"
4. （附带位）"总分 gate 静默接受着 churn 和噪声 edit——它在原理上看不见它们。"

### 2.6 统计的账（开工前算好）

k=8 → pass rate 粒度 1/8；regression 候选门槛：下降 ≥2/8 且 binomial p<0.05；约 200 题 × 100 edits 的多重比较用 BH-FDR，raw/corrected 双报；T1/T2 是同一 edit 不同条件的配对测量，方差可控；T3 在线实验 2 seeds。对照 AHE 的教训：89 题、k=2、单 run 时一道题就是 1.1 分——我们 held-out 150–200 题、k=8，一道题的真实翻转约 0.5–0.7 分且带显著性标记。

### 2.7 难看的数字，预注册照报清单（写作三件事之三，此前遗漏）

按"难看的数字照报"的规矩（AFlow 报反向迁移掉分、Harness-R1 报 DBBench 掉 2.8），提前列出可能难看但必须照报的数字：(1) 附带审计可能显示 SkillOpt 的 gate 在程序性任务上其实很干净；(2) L2（交互历史）可能无增益——历史稀疏时学不到东西；(3) trained predictor 可能不敌 prompted-with-L1（标签量不足时）；(4) 我们的 gate 在个别 benchmark 上可能只打平 HarnessLens；(5) 在线闭环的最终分可能不高于总分 gate——audited gate 的价值在单调性和可解释的拒绝，不必然在终点分。每一条照报，负结果是可信度的一部分。

### 2.8 rebuttal 预案（第四阶段，此前遗漏）

按"rebuttal 用新实验回应，不用解释回应"的原则，投稿那天手里要留两样：**算力**（约 2 周的 8 卡时间不排满——engineering_plan 的 2 周缓冲就是留给这里的）和**预判的补充实验清单**：第三个 benchmark 的泛化（ALFWorld）、主表补 seeds、frontier API editor 一列（几百美元预算此时才启用）、"用到 skill"判定的更大规模反事实校准、以及审稿人点名的任何单条消融。清单里每一项的脚手架在主实验阶段就搭好，rebuttal 期只按按钮。

### 2.9 命名（09-10 第二版；撤销 regression blindness）

命名纪律：所有名字用前先查撞名，且不出现 regression 一词（ML 读者会误读为回归任务）。已淘汰的：regression blindness（"-blindness/-myopia" 词族拥挤）、PREMORTEM（InvThink 2510.01569 用了）、BRACE（Agent-BRACE 2605.11436）、DEBRIS（用户否决）、CURB/其余含 regression 的展开式（词被禁）、GAUGE（2608.05948 占了）、Pre-Flight（2607.01829 是个 LLM benchmark）、SpotCheck（2207.04104 与 2102.11773 两篇用过）、PROOFREAD（Google Gboard 论文）、RIPPLE（知识编辑领域已有 "ripple effects of knowledge editing"，Cohen et al.——顺带：这篇要进 related work，它是权重编辑层的同款问题）、BreakBench（JailbreakBench 太近）。

一个查出来的现实：**ML 命名空间里单个英文单词基本被挖完了，可占有的地带是双词复合名。**

**方法名（按"最好含 skill"的要求重排；已查空闲）**：

1. **SkillTriage**（首选，含 skill）= Skill + Triage。triage 是急诊分诊：按风险分级、先处理最危险的——恰好就是 gate 的机制（风险排序 + 定向验证 top-m）。名字同时带着任务域（skill）和方法核心（triage），自解释。已查空闲。代价要知情：Skill- 前缀是重灾区（SkillOpt/SkillRL/SkillRevise/SkillAxe/SkillRet/SkillMentor/SkillHone…二十多篇），任何 Skill* 名字的辨识度都会被摊薄——SkillTriage 的救赎在于 triage 这半编码的是机制，不只是领域。
2. **ForeCheck**（备选，不含 skill）= Fore（事前）+ Check（校验），词根即方法两半；零撞名。不含 skill 也合规——标题已含 "Skill Edits"。
3. **EditSonar / PreVer**（保底）：均查过空闲。

Skill 系撞名清单（都死了，起名时别再碰）：SkillCheck（Mondoo 的扫描器）、SkillAudit（2606.14239 与 2606.22613 两篇）、SkillSonar（2609.01487 在用）、SkillVet（SkillVetBench 2606.15899）。顺带一个真收获：**SkillAudit (2606.14239) 的 paired trajectory auditing（同一任务带/不带该 skill 各跑一遍、对比轨迹分歧）正是我们 L1 校准实验需要的反事实判定协议，可直接借用并引用。**

**论文主标题（第四版，去掉 regression）**：

> **Predicting What Skill Edits Break in Self-Evolving Agents**

全部平词、零歧义："break" 这个动词代替了 regression 的全部工作（还顺带呼应 AHE 原句 "about to break"），predicting 点明事前，skill edits 划定对象。分支安全：H3 成立时标题照样成立（预测的答案是"预测不了+上限"）。副标题可选："…: Measurement, Mechanism, and a Targeted Gate"，留到定稿。

备选：
- A（温和版，医学味）："Predicting the Side Effects of Skill Edits in Self-Evolving Agents"。
- B（陈述式，投稿前若 H1 结果干脆可启用）："Editors Read Failures, Not Dependencies: Predicting What Self-Evolving Agents Break"。
- 系统式标题 "SkillTriage: …" 仍不推荐当主标题——宽容度来自问题档次，系统名自降为流水线论文。标题的 skill 要求已由 "Skill Edits" 满足。

**论文对外词汇表（regression 全面替换）**：正文用 breakage / broken tasks / side effects；"true regression" → **true break**；noise flip 不变。内部工作文档里的旧写法不追溯清理，写论文时按此表执行。

**配套**：方法/pipeline 统称 **SkillTriage**（若被否用 ForeCheck），门叫 the SkillTriage gate；标签数据随方法发布，叫 **the SkillTriage corpus**（(edit, task, verdict) 集合，仍占八问第一条的"数据集"格）；概念只保留一个操作化短语 **dependency evidence**（L1 给的信息）。一篇论文对外三个名字：平实标题、SkillTriage、dependency evidence——少而硬。

---

## 3. 诚实自评：离 oral 配方还差什么

有的：问题驱动（从"为什么预测不了"出发挑实验，不是从系统攒实验）、可复用的受控范式（ladder）、可转述句、六把刀全部预防、分层的负结果预案、已验证模板（搬运纪律）的复用。

缺的：不是 AFlow 级的大一统坐标系——天花板更可能是 strong poster / spotlight；冲 oral 需要 T1 的机制结果足够干脆（L1 增量大、规模平坦性成立同时出现）。其余风险：benchmark 面窄（2–3 个），泛化主张收着写；窗口 3–6 个月，速度是质量的一部分。

收尾引 oral_vs_borderline 的原话："先写下你希望 abstract 长什么样，再决定跑哪些实验。" §2.1 的 abstract 就是那份——engineering_plan.md 的每个 Phase 对应它的哪半句都能一一指出。故事定了，实验清单是自动的。
