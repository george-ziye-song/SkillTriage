# SafeHarnessTheory — arXiv:2609.08175

> Safe Harness Self-Evolution: A Theoretical Analysis of Feasibility and Limits
> Qianshu Cai, Yonggang Zhang*, Jun Nie, Maohao Ran, Huajiang Zheng, Jun Song, Xinmei Tian, Yike Guo, Wei Xue*
> USTC + 香港生成式AI研发中心(HKGAI)/HKUST + HKBU;arXiv v1 2026-09-08。98 页,主体约 18 页,其余是附录证明。

## 一句话
把 harness self-evolution 一步更新拆成"生成合格改动 → 有限数据认证 → 安全采纳 → 后续还能不能继续改"四段,各给上界/下界;核心负结果:在 hard family 上,想区分真提升和假提升,期望重跑次数 ≥ Zk/(10·uk),随 agent 逼近性能上界 (uk→0) 发散。

## 与本项目的关系
- 它是我们 §1.2 表里 certify 格的占位者、也是全文的理论挂钩:它证明"全靠重跑验证"的成本曲线在原理上会爆炸,我们提供改变这条成本曲线的部件(impact predictor + 定向验证)及其可得条件。理论+实证互为引用(story_contribution §1.5)。
- H3 分支(预测有信息上限)的理论落点:预测上限 + 验证成本下界正好接它的 Theorem 11。
- 注意:它**不是纯粹无实证**(见核对表)——有两个小规模诊断性实验(DS-1000、WorkBuddy-DSH),引用时别写"no empirical evidence",要写"no system-scale evaluation / diagnostic illustrations only"。

## 方法/定理细节(人话版)

**Setup(§2, Def 6/7)**:agent Ak = 冻结 LLM M + 可进化 harness 状态 Ck(prompt/工具/代码/编排,skill 文档在此范围内)。固定任务分布 Duser,reward ∈ [0,1],失败率 Zk = 平均失败概率。按 incumbent 的逐题失败概率把 Duser 重加权成两个分布:DF,k(失败任务分布)和 DR,k(retained 即当前做对的任务分布)。

**Target 与 qualified(Def 1, §3.1)**:一个 target T = (λ, δ):改动要"合格"必须同时满足 (a) failure 侧提升 L ≥ λ(按失败率加权),(b) retained 侧平均**绝对**变化 D_R ≤ δ。这是全文最重要的建模选择:**"修好失败"单独不构成进步,必须同时控制对做对任务的扰动**——即我们说的 breakage 控制被写进了合格性定义本身。

**Theorem 1(期望收益下界)**:假设 A1(reward 有界)+ A3(任务分布不随 agent 变),若 D_R ≤ δ,则总收益 ≥ L − (1−Zk)δ。人话:总分是否变好 = failure 侧赚的 减去 retained 侧最坏能亏的;合格于 (λ,δ) 的改动保底赚 λ−(1−Zk)δ。

**Theorem 2(candidate-pool 上界)+ Def 2(reachability)**:reachability Pk(T) = 一次生成产出合格改动的概率。N 个 i.i.d. 候选里,任何选择规则选中合格改动的概率 ≤ 1−(1−Pk)^N。人话:**评估/认证/选择做得再好,也不能让合格改动凭空出现在池子里**——生成能力和验证能力是两个独立瓶颈(Prop 1:当前 benchmark 分数不决定 reachability)。

**Theorem 3(有限数据认证)**:给每个候选的 (L, D_R) 造同时覆盖的置信区间,gate 规则 = 区间下界过 λ、上界不超 δ。覆盖事件上:被认证 ⇒ 真合格;带 margin 合格 ⇒ 必被认证。代价:区间宽度 O(√(log(N/β)/neff)),**池子越大区间越宽,多生成不必然多认证**。

**Theorem 4(Two-Gate 一步安全保证)**:用 fresh paired rollouts 估 L̂ 和 D̂R(D̂R 来自 stored 非失败任务的均匀样本),接受当且仅当 L̂≥τ、D̂R≤δ 且 margin 检查 (4.28) 通过;则 P(接受 ∧ 真实收益 < ∆k) ≤ βstep。含弃权分支(数据收不齐就不更新)。

**Theorem 5(可接受区域收缩)**:能同时"保证提升"又"可能被接受"的 (τ,δ) 区域非空 iff δ < δmax;且若区域非空则 Juser(Ak) < 1−(1−Zk)δ−εΣ。人话:agent 越好、失败率越低,门槛区间越窄直至消失——**停滞不等于无提升可挖,可能只是 adoption rule 卡死了**(换 Measured-margin 规则、只扣真实下降 D−_R 而非全额 δ,可在构造实例里救回)。

**Theorem 11 / Proposition 2(ii)(主负结果,验证成本发散)**:令 uk = 1−Juser(Ak)(距上界的 shortfall)。构造一对两任务实例,除候选 agent 在 failure 任务上的 reward 分布外一切可观测同分布;一个真提升 +uk/2,一个真下降 −uk/2。任何错误水平 β ≤ 1/8、对真提升至少 1/2 概率放行的 certifier——**允许任意 task-selection policy 和自适应停止**——在坏实例上的期望 rollout 数 E−[Neval] ≥ Zk/(10uk)。配套正结果:Hoeffding 设计下 m、nF、nR 各 Õ(uk^−2) 就够认证构造的提升(上下界不 matching)。

**Theorem 7 + Proposition 4(多步)**:接受步的认证下界可跨 K 步相加(run-level risk allocation);但存在构造:第一步以概率 1 生成合格改动并认证提升,之后每步 reachability 恒为 0——**当步安全提升对后续可进化性零保证**。

**"用预测缩小验证面"在它框架里的位置(特别任务)**:
1. 它把低接受率三分归因:target/state 不可达(无解)、generation 不足(合格改动造不出)、evaluation/certification 不足(造出来证不出)。我们的 impact predictor 属于第三格的 **evaluation design**——具体是 D_R 估计的 task-selection policy:不均匀抽 retained 任务,按预测风险定向抽。它 §5.2 结尾原话:"If evaluation uncertainty prevents certification..., the relevant choices are the evaluation design, budget, and certification rule."
2. **精确边界**:Theorem 11 的下界明确覆盖 "arbitrary task-selection policies and data-dependent stopping rules"——所以预测引导的验证**不能**在 worst-case family 上打破 Ω(Zk/uk);我们只能主张典型实例上的常数级/实践级节省(cost-coverage 曲线)。论文里引它必须写到这一步,否则会被理论向审稿人反杀。
3. 它 Future Work 原话点名:"Characterizing achievable certification power at a fixed budget would connect these refinements to the worst-case lower bound on evaluation cost established in this paper"——我们的同预算 cost-coverage 对照(T3)正是这句话的实证版,可以直接对接。
4. 它的 Theorem 4 保证依赖 D̂R 是 retained 分布的**均匀** stored sample 估计;我们的 targeted top-m 重跑是 adaptive selection,Two-Gate 保证不直接适用——**这是我们为什么需要 conformal 层的理论出处**(把覆盖保证换一条统计路线补回来)。

**我们 testbed(SkillOpt 循环 + k=8 重跑)对它假设的满足性(特别任务)**:
- 满足:A1 有界 reward(程序化 pass/fail);A3 任务分布固定不随 agent 变(固定题库;部署场景会违反,testbed 不会);A4 任务流 i.i.d.(β≡0 退化情形,我们自己控采样);A6 失败检测只依赖 (task, outcome)(程序判分);A9 同题多次 rollout i.i.d.(k=8 独立采样);frozen LLM、只改文本 harness(Def 6 范围恰好盖住 skill 文档);Zk ∈ (0,1)。
- 不满足/需声明:**Condition 1(generation/evaluation 数据分离)**——editor 从错题挖证据,gate 又重跑同批错题验"是否修好",fix 侧估计违反分离(Harness-R1 自认的同款 transductive 问题);我们 held-out 上的测量满足分离,但 gate 的 fix 验证不满足,协议里要写明。**Theorem 4 的均匀 D_R 抽样**——我们定向验证是有偏抽样,不满足,用 conformal 替代。Condition 2 / 有限任务到达 horizon——testbed 里可平凡满足(不受真实任务流限制)。k=8 有限 → εV 大、区间宽:理论允许并量化(radii 公式),不算违反,但意味着按它的 gate 我们几乎什么都认证不出——这本身就是它 §6.3 的实证信息。

## 关键数字(注明出处)
- 验证成本下界:E−[Neval] ≥ Zk/(10uk),uk↓0 发散(§5.2 Prop 2(ii) / Thm 11;附录 F 行内明确此式)。充分侧 m, nF, nR 各 Õ(uk^−2)。
- 全量认证的量级(Appendix I.3.2 fixed-suite 设计):500 个改动 × (500 failure + 5000 retained 任务) 要 ~6.6×10^8 次 rollout 才把半径压到 εL≈.0083、εD≈.0166——**给我们"全量重跑不可行"的动机段一个现成天文数字**。
- §6.3 Table 1(DS-1000,Python solver-harness 改动,288 个终端输出 = 4 contexts × 3 生成过程 × 6 pools × N=4):target T0=(0.05, 0.50) 下,independent audit 点估计显示 81.2%–88.5% 的改动合格(每个 pool 都至少有一个),但高预算 gate 实际认证+选中的:independent 组仅 2/96,两个 revision 组 0/192。**合格改动大量存在 ≠ 有限数据证得出来**。更严 target (.10,.25):audit 合格率 .281–.323,选中率全 0。
- §6.4 跨步观察(4 条序列 × 2 次更新机会,5 次采纳):新生成改动的合格率 .906 → .625 → .438;final−initial 均值 −.469,90% bootstrap CI [−.891, −.063](自述 descriptive、非因果)。
- WorkBuddy-DSH 第二实验:4 个 persona 改动全部 audit 合格、gate 全不认证(§6.3 末)。

## 对我们论文的用法
- **动机段**:引 Thm 11 + 6.6×10^8 数字,坐实"全量重跑验证成本发散,必须缩小验证面"。
- **Related/theory 段**:我们 = 它框架里 evaluation-design 格的实证部件;引它的 future work 原话对接 fixed-budget certification power。
- **Method 段(conformal 动机)**:Two-Gate 保证要求均匀抽样 → 定向验证破坏之 → conformal 恢复覆盖,引 Thm 4 说明为什么不能白拿它的保证。
- **H3 分支保险**:若 ladder 全平,预测上限 + 它的成本下界合成"测量+理论"负结果论文的骨架。
- **防御位置**:审稿人问"预测能绕过理论下界吗"——答:不能,Thm 11 允许任意 task-selection;我们改的是典型实例的常数与实践成本,不是 worst-case rate。主动写进 discussion。
- 顺带武器:Thm 2(验证救不了生成)可用来回应"为什么不把预算全花在更强 editor 上";§6.4 的跨步下降观察是"更新会收窄后续机会"的先行观察,呼应我们的多轮曲线。

## 提案陈述核对
| 提案说法 | 属实/有出入 | 实际与出处 |
|---|---|---|
| 给出有限数据下"安全接受 harness 更新"的理论界 | 属实 | Thm 1(收益下界)、Thm 3(认证 sandwich)、Thm 4(一步安全接受 P(bad accept)≤βstep)、Thm 7(跨步累加);§3–§6 |
| 证明越接近性能上界、靠重跑识别真提升的验证成本越发散 | 属实 | Prop 2(ii)/Thm 11:E−[Neval] ≥ Zk/(10uk),uk=1−Juser→0 时发散;§5.2。注意下界允许任意 task-selection policy |
| 纯理论、无实证 | 有出入 | 定理全部为理论、无系统级实验,但 §6.3–6.4 有两个小规模**诊断性**实证(DS-1000 288 outputs + WorkBuddy-DSH 4 改动 + 4 序列跨步观察),自述 "empirical studies illustrate the diagnostic implications"。引用时写"no system-scale evaluation",别写"no experiments" |
| 没做预测 | 属实 | 全文无 impact prediction 概念;retained 侧靠均匀 stored-sample 估计,无逐题风险预测;"predict"只出现在"当前提升不预示后续行为"(Prop 4) |
| (entry_point §1.2)"9 月 8 日" | 属实 | arXiv:2609.08175v1, 8 Sep 2026 |
