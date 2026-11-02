# GEPA — arXiv:2507.19457
> GEPA: Reflective Prompt Evolution Can Outperform Reinforcement Learning（ICLR 2026 Oral）
> Lakshya A Agrawal, Shangyin Tan, Dilara Soylu, …, Ion Stoica, Dan Klein, Matei Zaharia, Omar Khattab — UC Berkeley/Stanford/Databricks/MIT/Notre Dame/BespokeLabs，v2 2026-02-14

## 一句话
用自然语言反思代替标量梯度做 prompt 进化：读执行轨迹+评估轨迹诊断问题、改单个模块的 prompt，配 per-instance Pareto 前沿的候选采样避免局部最优——比 GRPO（24k rollouts）平均高 6%、最多省 35× rollouts。

## 方法/实验设计细节
- **对象**：compound AI system Φ=(模块集 M, 控制流 C, 输入输出 schema)，每个模块 M_i 有自己的 prompt π_i。GEPA 只进化 prompt 集合 Π，权重全程冻结；预算约束为总 rollouts ≤ B。
- **遗传优化循环**：候选池 P 从种子系统起步，每轮：
  1. SelectCandidate：从 Pareto 前沿随机采一个候选（见下）；
  2. SelectModule：round-robin 选一个模块作为本次修改对象；
  3. 在训练集 minibatch 上执行该候选，收集轨迹、分数、文本反馈；
  4. reflection LM 读（当前 prompt、轨迹、分数、feedback）做归因，提出改写后的 instruction——这是"editor"步骤；
  5. **接受门**：minibatch 分数提升才把新候选加入池并记录父子关系，随后在 Dpareto（专用于选择的验证集）上逐题打分记账。
  预算耗尽后返回 Dpareto 平均分最高的候选。
- **两类文本信号**：execution traces（模型推理/工具调用）+ evaluation traces（评估器打分前的中间文本，如编译报错、失败的 rubric）。把 metric µ 扩成反馈函数 µf，返回分数+feedback_text，可细到模块级（如 multi-hop 每跳一份反馈），也可接人写的评语。
- **Pareto-based candidate selection（Algorithm 2）**：对每道题记录所有候选的最高分，构成 instance-wise Pareto frontier；保留"至少在一道题上并列最优"的候选、剔除被支配者，再按"领跑题数"加权随机采样。对照组：一直选总分最好的（TextGrad 式 SelectBestCandidate）一步陷入局部最优；BeamSearch（APO 式，N=4）同病。
- **GEPA+Merge**：system-aware crossover——识别学到互补策略的不同 lineage，逐模块挑各自最好的版本拼成新候选。何时调用、预算怎么分尚无定论（Qwen3-8B 上 Merge 反而伤 IFBench：38.61→28.23）。
- 评测：六个 benchmark（HotpotQA、IFBench、HoVer、PUPA、AIME-2025、LiveBench-Math）× 两个模型（Qwen3 8B、GPT-4.1 Mini）；对照 MIPROv2、TextGrad、Trace(OptoPrime)、GRPO(LoRA，另验证全参微调结论不变)。

## 关键数字
- vs GRPO(24,000 rollouts)：六任务平均 +6%，最高约 20%；GEPA 总预算仅 1,839~7,051 rollouts。IFBench：GEPA 678 rollouts 达 38.61% > GRPO 24k 的 35.88%。匹配 GRPO 最优验证分只需 243~1,179 rollouts（最高 78× 样本效率）。
- vs MIPROv2：所有 benchmark+模型全胜。GPT-4.1 Mini 聚合 +12.19（GEPA）/ +13.33（+Merge）vs +5.64（MIPROv2）；Qwen3-8B 上 +9.62 vs +2.61。
- 候选选择消融（Qwen3-8B 四任务聚合）：Pareto +12.44 vs SelectBest +6.05 vs BeamSearch +5.11。
- **预算去向**：大头花在 Dpareto 验证打分；真正产生学习信号的 train rollouts 仅 79~737（匹配 GRPO 只要 6~179 条 train rollouts）。作者自己提出"缩小/动态选择验证集"当 future work。
- 跨模型迁移：Qwen3-8B 上优化的 prompt 原样搬到 GPT-4.1-Mini 仍 +9.00 聚合增益（HotpotQA 最高 +27.67），胜过直接在目标模型上优化的所有 baseline。
- prompt 形态：GEPA 产物比 MIPROv2 短最多 9.2×，且泛化 gap 更小；整体趋势是分数越高的优化器产物越短。
- 扩展应用：推理时搜索——NPUEval 平均 vector utilization 4.25%→30.52%（单条 GEPA prompt 26.85%）；KernelBench fast1 从≈0% 提到 >20%。另可反转 reward 做对抗 prompt 搜索。

## 与本项目的关系
- 提案 §1.1 editor 盘点表的一行：reflection 组件（读轨迹→自然语言反思→prompt 修改）+ Pareto 前沿选择——核对无误，是 context-evolution 赛道的方法学标杆。
- **它其实一直维护着 per-task 分数矩阵 S[候选][题]（Pareto 选择的原料），即每道题在每个候选下的表现都在账上，但这份数据只用来"选下一个要进化的候选"，从不用来回答"这次 mutation 会弄坏哪道题"**——数据在手、问题没人问，是提案"predict 格子空着"论断在 GEPA 身上的具体形态。
- 接受门=minibatch 提升 + Dpareto 总分记账：典型"总分 gate"，个体 pass→fail flip 不被追踪、不被打回；且预算大头正是全量验证打分——直接对应提案引 2609.08175 的验证成本论点，提案的定向验证（top-m）要省的就是这笔钱。
- ACE 论文点名 GEPA 有 brevity bias（把领域细节压缩掉）；GEPA 自己证明反思式 instruction 泛化 gap 小。两篇合看＝"edit 产物形态（短指令 vs 长 playbook）"这一设计维度本身影响破坏面，可作 H2（相互作用）讨论素材。

## 提案陈述核对
| 提案陈述 | 论文证据 | 判定 |
|---|---|---|
| reflection 组件读轨迹做自然语言反思→prompt 修改 | Reflective Prompt Mutation：reflection LM 读执行轨迹+评估轨迹（µf 的 feedback_text）做隐式 credit assignment，round-robin 选模块改其 instruction | ✅ |
| Pareto 前沿选择 | Algorithm 2：instance-wise Pareto frontier，留"至少一题最优"候选、剔被支配者、按领跑题数加权采样；消融显示比 greedy/beam 聚合高 6.4/7.3 点 | ✅ |
