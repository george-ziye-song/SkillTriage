# EvoUndo — arXiv:2608.28363
> EvoUndo: Recoverability-Constrained Self-Evolution for LLM Agent Harnesses。Tanmay Sah, Dolly Sah, Harshul Jain, Tanya Sah；四人均为 Independent Researcher（无机构署名）。v1, 2026-08-28。

## 一句话
把"这个自改动能否被安全撤销"当成进化的硬约束：变异永久入库前必须通过跨 counterfactual 状态的 round-trip 回滚验证；发现 600 个变异里 197 个有益变异在原始 recovery 表示下修不回（常规修复 0/197），但换上更富的 recovery language 后 91.4% 可救回。

## 它的 gate/验证/回滚机制
- 候选是四元组 ξ=(m, w, u, Ce)：forward mutation m（冻结不可改）、witness 程序 w（在 m 之前抓取 pre-state）、recovery 程序 u、声明的 effect contract Ce。
- 防钻空子的两道锁：运行时独立计算实际 effects E(m,s) = SnapshotDiff ∪ ExecutionTraceEffects，要求 E(m,s) ⊆ Ce——防止靠缩小声明范围逃验证（对 300 个故意不完整 contract 的注入审计检出率 300/300、零误报）；m 冻结防止把变异弱化成 no-op 逃验证。
- **counterfactual round-trip 验证**：对每个状态 s（10 个 development + 40 个 hidden，其中 20 IID / 20 OOD）执行 s →w→ →m→ →u→ ŝ，检查 typed observational equivalence ŝ ≃Ce s。
- 等价是类型化的而非逐字节：dict 键排序、易变标识符归一、文件按 SHA-256、middleware 需成员+顺序都对、listener/socket 按描述符语义。
- **admission 门**：hidden 状态通过率的 95% Wilson score 下置信界 ≥ τR=0.85 才入库；语法错误/越语言原语 = 立即拒绝（fail-closed）。
- 回滚失败不是终点：closed-loop 修复，m 冻结、只许改 (w, u, Ce)，预算 B ≤ 4 轮，靠 verifier 诊断反馈迭代（粗粒度 D0 vs 精确状态地址 D1 两档）。
- recovery language 分层：L0 只覆盖 config/prompt/tool-registry/routing 的标量恢复；L1 增加索引化序列恢复（middleware 顺序）、listener 捕获恢复、文件 pre-state（存在性+内容）、socket 描述符、有序多 surface 的 LIFO 逆序回滚。

## 关键数字
- 600 个 unseen one-shot self-evolution 任务（六族 × 100：Configuration/Tools/Middleware/Listeners/Resources/Multi-Surface），每任务采 1 个变异不重掷：281 个直接可入库，**197 个 capability-positive 但回滚验证失败**，122 个能力不达标（capability-positive 共 478，其中 41% 回滚失败）。
- 原始表示 L0 下，四种 verifier-guided 常规修复全部 **0/197**；独立重新生成仅 6/197；180/197 的失败涉及超出预设缺陷分类的结构性状态变换。
- 对照组（120 个人工注入缺陷的受控 benchmark）：typed diagnosis 修复 114/120（95.0%）——说明缺陷落在语言表达范围内时闭环修复很强，natural failure 的 0/197 是表示不够而非模型不会改。
- oracle 可解性审计：L0 下仅 48/197 理论可修（S0 层），L1 下 191/197 可修（6 个两种语言都修不了）。
- 2×2 因子（grounding × expressivity，协议预锁定）：精确地址 D1L0 把 S0 从 0/48 → 38/48（79.2%）；富语言 D0L1 把 S1 从 0/143 → 142/143（99.3%）；D0L1 全 cohort 救回 **180/197（91.4%）**，600 任务总 yield 从 46.8% 升到 76.8%。
- gpt-oss-120b 上 D1L1 反而降到 133/143（93.0%，负交互：过度分解/顺序倒置/过度捕获）；Qwen3.8-27B 复现不出该负交互（+6.25pp, p=0.375）→ 该效应模型相关。
- fresh holdout（300 个新任务）：development 状态从 Q2 加到 Q20 可把假阳性 16.8%→0%，但同预算下端到端 yield 从 49.7% 掉到 35.0%——验证严格度与产出率的硬 trade-off。
- 与 snapshot 的对照：effect-scoped snapshot 在"确切受影响 pre-state 已知且可序列化"时 300/300 完胜（EvoUndo 243/300）；full snapshot 0/300（恢复会 clobber 后续状态）。
- 主模型 gpt-oss-120b（8×H200, MXFP4）；修复均值 1.78–2.40 次模型调用/任务。

## 与我们的差异（为什么它是 undo 不是 predict）
- 它验证的对象是**状态可恢复性**（改动能否被撤销、恢复 observational equivalence），不是**任务级破坏面**（改动会让哪些原本做对的题变错）。
- 整套机制对"改动生效后哪些下游任务 regress"零涉及——forward capability 只按合成任务的 postcondition 判一次；论文自己在 related work 里点明：常规 regression test 能判"是否变好"，判不了"持久副作用能否移除"，两轴正交。
- 验证手段是**执行**（对 50 个 counterfactual 状态真实 round-trip 重放），不是预测；失败后走修复循环，仍是反应式。
- 引用价值：它给"undo 这条退路不可靠"提供了最硬的数字——系统未特意共设计 recovery 表示时，197 个有益变异一个都修不回（0/197）。
- 但引用要诚实：EvoUndo 的主结论是 co-design（witness capture + recovery language + state grounding）后可修到 91.4%，不是"回滚本质不行"。给我们抬价的准确说法是：(a) 可靠回滚需要提前铺设的重基建（typed contract、witness、扩展 calculus），现有 skill/harness 进化系统一概没有；(b) 即使能修回，破坏也已经发生过——undo 是止损不是预防，predict 才是防患于未然。
- 口径差异要注意：它的"600 个变异"是合成 one-shot 任务（修改模拟 harness 状态：config/middleware/listener 等），不是 benchmark 循环里长出来的 edit；"有益" = 满足任务 postcondition，不是评测分数提升。与我们的 skill-edit-on-benchmark 场景不同实验室，类比引用时要说清。
- 相邻系统定位（它 related work 自述）：GoEX/Shepherd 是运行时提供 undo/rollback 原语（假设逆语义已知），EvoUndo 处理逆语义未知、状态依赖、需要被合成的情形——正好说明"能不能 undo"本身也是要花大力气才能保证的性质。

## 提案陈述核对
| 提案陈述 | 核对结果 |
|---|---|
| 做可回滚性验证 | 属实：counterfactual round-trip + typed observational equivalence + Wilson LCB≥0.85 的 admission 门 |
| 600 个变异里 197 个有益变异无法安全回滚 | 属实（与摘要表述字面一致） |
| →证明回滚经常失败、抬高事前预测的价值 | 需限定：0/197 只在原始 L0 表示 + 常规修复下成立；论文主结论是换 recovery 表示后 180/197（91.4%）可救回。直接说"回滚经常失败"会被它自己的 91.4% 反驳，应表述为"没有专门共设计的回滚基建时，回滚系统性失败" |
