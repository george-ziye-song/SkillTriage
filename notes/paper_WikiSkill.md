# WikiSkill — arXiv:2608.27454

> WikiSkill: Compiling Agent Experience into Persistent Knowledge for Skill Evolution。Liyan Tang、Cyrus Rashtchian、Chun-Sung Ferng、Andrew Tomkins、Da-Cheng Juan、Tu Vu；Google Research（Tu Vu 兼 Virginia Tech）；v1 2026-08-27（页眉日期 2026-08-28）。灵感明引 Karpathy 的 "LLM Wiki" 观点。

## 一句话
在原始经验与可执行技能之间加一层**永不回滚的持久知识库（wiki）**：技能更新可被 gate 拒绝并回滚，但每次尝试沉淀的模式与判定记录全部留在 wiki 里，让后续技能提案站在累积知识上，而不是每轮从散落的优化历史里重新摸索。

## 它的 editor/循环机制
- 三层工作区：**Raw Layer**（raw/，不可变执行轨迹，write once）→ **Wiki Layer**（wiki/，patterns/ 模式页 + logs.md 演化日志 + skill-impact.md 影响追踪，compounding、never reset）→ **Skill Layer**（skills/，SKILL.md + PURPOSE.md 回链动机模式；reversible）。
- 每轮四步：
  - (1) Inference Agent 用当前技能跑训练集（技能全文注入 system prompt，排除检索失败干扰；**训练 rollout 时禁止读 wiki**）；
  - (2) Wiki Maintainer 对分层采样的轨迹（≤8 条：≤5 失败 + ≤3 成功）做根因分析，patch 式增改模式页；
  - (3) Skill Proposer 以 ReAct 多轮方式读 wiki 索引 + skill-impact.md + 训练结果摘要，按需 read_file 查模式页与原始轨迹，产出**原子提案**（一次只建/改一个技能）；
  - (4) **Gating & Rollback**。
- gate 是什么：候选技能集在 validation 集全量跑，**R(Tval) > Rbest 严格超过历史最优才接受**，否则回滚技能、Rbest 不动；val 达 1.0 提前终止。
  - **无论接受与否**，外环 harness 程序化地把 proposal 元数据、目标技能名、unified diff、val 分数、Accepted/Rejected 判定追加进 skill-impact.md——wiki 永不回滚。
- 用途：让 Proposer 不重复已被拒的改法（Fig 3 案例：Iter 0 提案被拒的原因直接催生 Iter 1 被接受的新技能）。

## 关键数字
- 5 benchmark（LiveMath、SealQA、SpreadsheetBench、OfficeQA、ALFWorld）× 5 模型（Qwen-3.5-4B/9B-Instruct、Qwen-3.6-27B、Gemma-4-31B-It、Gemini-3.5-Flash）；技能集从空起步；3 次独立全流程运行取平均 + paired bootstrap p<0.05。
- 平均分全部 5 模型最优；对最强竞品（Trace2Skill/EvoSkill/SkillOpt 逐模型取最强）分别 +3.3/+5.1/+10.0/+5.8/+12.0。
- **规模互补**：Qwen 家族平均增益 4B +12.3、9B +17.5、27B +23.9（百分点），随规模增大；同时 **9B+WikiSkill 47.4% > 27B 裸模型 39.4%**（4B+WikiSkill 也到 38.5%）。
- 跨模型迁移：27B 技能给 9B 用，SpreadSheet 24.3→50.5，胜过自进化的 33.6；4B 技能能帮 Gemma-4-31B（LiveMath 33.9→73.1）。**负迁移**：4B 技能使 Gemini-3.5-Flash SpreadSheet 50.5→**18.1**（低级 workaround 束缚强模型 + 碎片化流程耗尽交互预算）。
- 消融（Gemini-3.5-Flash，4 benchmark）：Proposer 有 wiki vs 无 wiki（同时移除 Maintainer）= 63.7 vs 48.7（+15.0）；给 Inference Agent 开 wiki 反而 63.7→60.9。
- 基线对照的不稳定：EvoSkill 把 Gemma-4-31B 的 LiveMath 33.9→29.8，SkillOpt 把 Gemini-3.5-Flash 的 SealQA 29.4→28.2——现有方法自己就会改坏。
- 技能更新的时序：被接受的更新只有 39%–52% 落在头两轮（Iter 0–1），中后期持续有产出（SealQA 中期 33%、后期 28%）——进化不是一锤子买卖。

## 与本项目的关系
- editor 盘点表一行；提案写的角色名 "distiller" 是概括，论文实际是 **Wiki Maintainer + Skill Proposer** 双角色（外加程序化的 gate 记录器）。
- 它是全表里离我们最近的一家：skill-impact.md 已经**逐 edit 存了 diff + val 总分 + acc受/拒判定**——现成的 edit 历史审计线索。但这些记录只用于"别再提同样的改动"，**从未用于预测某个 edit 会弄坏哪些题**；且 gate 仍是 val 总分（总分升就收，个体 regression 被掩盖）。"差一步"正是我们的切入位。
- 负迁移与基线改坏的数字（50.5→18.1 等）是"skill edit 会破坏"的现成实证弹药。
- "训练时给执行 agent 看 wiki 反而伤技能质量"提示：信息该给 editor 而非 executor——与提案 H1（editor 缺依赖信息）同一个方向的旁证。

## 提案陈述核对
| 提案陈述 | 核对结果 |
|---|---|
| Google | 属实（Google Research 为主 + Virginia Tech；通讯邮箱 @google.com，版权页 © 2026 Google） |
| 经验→知识→技能三级蒸馏 | 机制属实：Raw（经验）→ Wiki（知识）→ Skill（技能）三层，持续 consolidate/compile。"蒸馏"与 "distiller" 是转述，论文用词是 consolidation/compilation，角色是 Wiki Maintainer + Skill Proposer |
| 9B 带技能反超 27B 裸模型 | 属实（Qwen-3.5-9B+WikiSkill 47.4% vs Qwen-3.6-27B 无技能 39.4%；注意两者不同代：3.5 vs 3.6） |
| 在 Qwen 4B/9B/27B 上测出 +12%~24% 技能增益 | 属实（+12.3/+17.5/+23.9 个百分点，相对各自 no-skill 基线的五 benchmark 平均；27B 系 Qwen-3.6，4B/9B 系 Qwen-3.5） |
