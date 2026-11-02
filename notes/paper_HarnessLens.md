# HarnessLens — arXiv:2608.27311

> 实际标题:Verify Smarter, Evolve Further: Efficient Harness Evolution through Behavior-Aware Verification
> 作者:Jinghan Xu, Yikai Zhang, Aili Chen, Weiyuan Li, Jiaqing Liang, Deqing Yang(通讯)
> 机构:复旦大学 School of Data Science + 上海市数据科学重点实验室(与 AHE 2604.25850 同为复旦系,印证 entry_point §0.2 的"窗口"判断)
> 日期:arXiv v1, 2026-08-27。代码 github.com/jhxu5214/HarnessLens(MIT)

## 一句话

在固定 interaction budget 下做 harness 进化:每个候选改动不再在固定/随机任务集上验证,而是由 evolution agent 根据该改动的支持轨迹、任务分组和 regression 风险**挑一小批(≥5 道)行为相关任务**做配对重跑,且只有当提升能被轨迹证据归因(attributable)且无 attributable regression 时才接受——用 1/24 到 2/3 的 baseline 预算拿到更高且从不低于 H0 的 held-out 分数。

## 与本项目的关系

- **T3 gate 对照实验的最强 baseline**(engineering_plan §3.1):它和我们同在"定向验证省预算"的赛道,但选任务的依据是**已观察到的行为证据**(baseline/上一轮 rollout 的轨迹、由此提炼的 experience、任务目标分组),我们的依据是**edit 落地前的 per-task 风险预测**(dependency index + trained predictor)。正面比 cost-coverage。
- 它的 "Preservation canary" 概念(选一些原来做对的题探测附带 regression)是我们 dependency index 思想的**手工/启发式前身**——它靠 LLM 读任务分组和 channel 可见性描述来"猜"该放哪些 canary,我们靠日志统计出确切的依赖名单。这是论文里写对比时最锋利的一句。
- 它的结论"Metric-Only Gate 会接受无归因支持的总分涨幅、held-out 不涨"(§6.1)是对 SkillOpt 式总分 gate 的独立打击,可直接引用支持我们的 motivation。

## 方法细节

**问题设定(§3)**:固定 base model Mθ 和 harness framework F,进化只改 user-configurable components 的配置 h(instructions/skills/tool descriptions/agent roles/runtime extensions)。目标 = 在预算 B 内最大化 held-out 成功率;**预算单位 = 1 次 task rollout 或 1 次完整 LLM session,统一计数**(B=200)。behavior 定义为轨迹中可复现的行动模式(与 reward 区分)。

**三阶段(§4, Fig.2)**:
1. **Context Exploration**:Task-Space Exploration 只读 TRAIN 任务的 query/policy/tool 描述(不执行),按用户目标分成 ≤10 组;Harness-Space Exploration 探查每个可改组件"怎么暴露、影响哪、怎么改、改了可能影响什么行为"(输出 per-channel 的定性 risks 描述,见 repo 笔记)。
2. **Trajectory Diagnosis**:Experience Extraction 把轨迹总结成 reusable experiences + recurring deficiencies,**每条都链接到支持它的轨迹**;Experience Analysis 结合任务分组和组件清单产出 modification proposals(每条 = 目标行为 + 支持轨迹 + 可影响该行为的组件),证据不足的 proposal 被过滤。
3. **Harness Evolution**(evolution agent 执行,每轮一个候选):
   - Candidate Proposal:按支持证据、既往尝试、potential regressions、剩余预算选一个 proposal,施加到当前 confirmed harness 的副本上(累积式)。改完先过 runtime check(改动必须真的出现在 effective runtime context 里,防"改了不生效的死文件骗 credit",A.3)。
   - **Behavior-Aware Verification(核心)**:先选与 proposal 支持轨迹关联的 TRAIN 任务,再补目标/约束/工具相关的任务,**再加能暴露 potential regression 的任务**(改动越 broad,覆盖的任务组越多);batch ≥5 道不同任务,trial 数由 controller 定死(K=2)。候选和当前 harness 在 matched trial 条件下配对跑,再对配对轨迹做 Trajectory Diagnosis 判断"目标行为是否出现、是否引入 regression"。
   - Harness Review and Update:有 attributable positive evidence 且无 attributable regression 才进入 confirmation round(新 batch:最多保留 min(2, n−1) 道待确认题,其余用未用过的、H0 上做对的 TRAIN 题,优先覆盖没出现过的任务组);confirmation 上还要 primary metric 提升。都过才 Hj+1 = 候选。诊断出可修的问题时可 revise 再验。
- 验证 batch 的四类任务标签(Table 5):**Conversion**(原失败、直接练目标行为)/ **Positive control**(原成功、与支持证据直接相连)/ **Preservation**(其他原成功题,探附带 regression)/ **Diagnostic**(其他原失败题,试 proposal 边界)。配对结果的任务级标签(Table 6):Recovered / Stable success / Regressed / Still failing / Mixed。
- 信息隔离(Table 3):behavior comparison **看不到 candidate diff**(先盲比轨迹,之后的 assessment 才拿 diff);所有角色看不到 TEST;预算算术由 controller 而非 LLM 掌握。

**预算记账(A.1)**:初始 rollout 30 任务×K=2=60 units。verification 轮成本 C1(n,Hj)=6+nK(1+I[Hj≠H0])+2⌈n/3⌉(6 = proposal 选择+编辑+runtime check+两次分析+review;比较按每 3 题一捆 2 units);confirmation 轮 C2(n)=3+2nK+2⌈n/3⌉。例:5 题对 H0 验证 20 units(初始轨迹复用),confirmation 27;Hj≠H0 时 6 题一轮 34+31,加 3 units retry buffer 共 68。剩余预算撑不起完整两轮就停。

**没有的东西(与我们的差异)**:没有 per-task 风险分,没有任何被训练的组件,没有对"选题质量/预测质量"的测量(不报 selected batch 对真 regression 的 recall),没有 cost-coverage 曲线(只有预算总量对比 Table 9 和预算去向分解 Fig.6),没有 conformal 类保证。全流程决策靠同一个被 prompt 的 LLM(deepseek-v4-flash-preview)+ 确定性 controller 约束。

## 关键数字(注明出处)

- **主表(Table 1)**,held-out TEST pass@1:OpenCode 平均 41.83(H0)→47.53(+13.6% 相对);Codex 40.94→44.06(+7.6%);Pi 45.49→49.67(+9.2%)。12 个 harness×benchmark 格子中 8 个最优或并列最优。**从不低于 H0,最差是持平**(持平 = 没接受任何 edit 原样返回 H0,如 OpenCode-Terminal 33.90→33.90);对照 Self-Harness/Meta-Harness 在 24 格中一半低于 H0、最差掉约 10 分(§5.2)。
- **预算(Table 8/9)**:配置上限 Self-Harness 4,800 / Meta-Harness 660 / HarnessFix 300 次 TRAIN rollout;HarnessLens ≤200 units 且**units 同时计 LLM sessions**(baseline 只计 rollout),对比是保守的(B.4, Fig.6)。
- **消融(Table 2, OpenCode)**:Fixed/Random Batch 三个 benchmark 全部 = H0(75.00/20.90/37.50,即基本接受不了任何 edit);RHO-based 仅 BIRD 38.89;Metric-Only Gate 仅 Retail 涨到 80.00,Banking/BIRD 无 held-out 提升;完整版 85.00/25.37/45.83。结论:行为感知选题让信号可归因,归因 gate 拦住噪声涨幅,两个都不能少。
- **决策级分析(C.2,4 个 OpenCode run)**:21 个候选迭代、19 个完成配对验证;metric-only 规则(Δ>0 即收)会接受 10 个,attributable-evidence gate 只接受 5 个,7/19 决策不同(Fig.5)。最大分歧:某候选 verification batch 上 **+50.0pp 仍被拒**(无可归因 recovery);反例:某候选 batch **−10.0pp 仍前进**(有 attributed recovery 无 regression)。Terminal run 唯一正差候选 +40.0pp 无归因 recovery → 拒,整个 run 返回 H0。
- **预算去向(Fig.6)**:rollout+比较+归因诊断占 82.2%(单 run 79.0–83.8%),候选生成与探索占其余。
- **任务多样性效应(§6.2, Fig.3)**:BIRD 多道极值 SQL 题暴露同一决策 → 可归因修复,37.50→45.83(+8.33pp,4 个 edit 累积,C.1);Terminal-Bench 任务目标互异,broad rule 零 recovery + 1 个 attributable regression → 全拒。行为感知验证是 **filter 不是 search accelerator**。
- 设置(§5.1, B):4 benchmark 各 TRAIN=30(seed 42),TEST:Retail 40 / Banking 67 / Terminal 59 / BIRD 72;harness:OpenCode v1.17.13、Codex CLI v0.144.4、Pi v0.80.10;全角色 deepseek-v4-flash-preview;TRAIN K=2,TEST pass@1 单 trial。

## 对工程计划的可操作启示

1. **T3 baseline 的忠实定义**:"HarnessLens 式"= 给一个 prompted LLM(与我们 predictor 同款模型,公平)喂 {edit 动机证据(错题轨迹/描述)、任务目标分组、per-task baseline 结果、组件可见性描述},让它选 m 道验证任务(约束:含 ≥1 conversion、须与证据任务相交),controller 式分类四种角色;coverage = 选中集合命中的 true regression 比例。它论文没有 cost-coverage 曲线,我们扫 m 画出来即是公平延伸(其原生 m:min 5 / default 6,出自 repo)。
2. **必须复刻的公平性细节**:它的 Preservation 选择明确利用"任务分组 + channel 全局性"启发式(broad 改动覆盖更多组)——baseline 实现里不能删掉这个聪明处,否则是打稻草人。反过来它没有的:依赖倒排、往绩、训练、校准——这就是我们的增量。
3. **可直接引用的证据**:(a) Metric-Only Gate 消融 = 总分 gate 会收噪声涨幅(支持我们打 SkillOpt 总分 gate);(b) C.2 的 +50pp 被拒/−10pp 被收 = 小 batch 总分噪声极大,呼应我们 H0(噪声)叙事;(c) "更多 rollouts ≠ 更好 harness"(§5.2)呼应 2609.08175 的验证成本论。
4. **借鉴的工程件**:配对 trial + 固定 seed 派生规则(domain+task+trial index,A.4.2);先盲比轨迹后见 diff 的两段式归因(防 LLM 顺着 diff 编故事,可用在我们 gate 的证据回喂);runtime check 防"改动没生效"(我们的 skill edit 也要验证注入生效);预算把 LLM session 计进去的 auditable 记账。
5. **风险提示**:它 TRAIN 池只有 30 题且都有 baseline 轨迹;我们 heldout 100–200 题、只有 TraceLogger 日志。replay 时选择池变大,LLM 选题的上下文压力变大——需要报告池规模差异,并给它任务分组预处理(它自己也是这么做的,Task-Space Exploration 是廉价的一次性 LLM 调用)。

## 提案陈述核对

| 提案说法 | 属实/有出入/找不到 | 实际与出处 |
|---|---|---|
| arXiv 编号 2608.27311 | 属实 | txt 头部:arXiv:2608.27311v1 [cs.AI] 27 Aug 2026 |
| 行为感知的验证分配:只在与本次改动行为相关的任务上验证/定向重跑,省验证预算 | 属实 | Abstract "selectively verifies each candidate on behavior-relevant tasks";§4.3 Behavior-Aware Verification;预算对比 Table 8/9(≤200 units vs 300–4,800 rollouts)。注:除行为相关任务外 batch 还刻意加入 preservation/diagnostic 任务探 regression 和边界,"只在相关任务上"宜表述为"按行为相关性定向选小批任务" |
| 选任务靠"观察到的行为证据",不是 edit 落地前的预测 | 属实(需一处细化) | 选题输入全部是已观察对象:proposal 的 supporting trajectories(来自 H0/往轮 rollout)、任务目标分组、baseline 逐题结果、evidence history(§4.3, A.4.1;repo 中 Main Agent 输入清单)。细化:prompt 要求 agent 在选题前"reflect on the changed channel's blast radius"并据 channel 全局性放 preservation canary(repo main_agent.py MAIN_AGENT_SYSTEM)——这是选题时的定性风险启发式,但它不产出 per-task 风险分、不落盘为预测、从不被评估或训练,接受裁决完全依赖事后配对 rollout 证据。写对比时如实提这一句,防审稿人翻代码 |
| 它没有事前预测组件 | 属实 | 全文与代码无 predicted_regressions 类输出、无预测质量测量(precision/recall)、无训练/校准组件;"regression risk" 仅作为选题与排序的 prompt 措辞(§4.3, A.4.1)和 Harness-Space Exploration 的定性 per-channel risks 描述(Table 4)。与 AHE 的自报 manifest 也不同——HarnessLens 连自报清单都没有 |
| (entry_point §1.2/表格)归类为 detect:事后重跑抓破坏,"事后知道(在选中任务上)" | 属实 | regression 判定完全来自配对重跑的 Trajectory Diagnosis(Table 6 的 Regressed 标签 + attributable regression gate,§4.3/A.4.2);未被选进 batch 的任务上的 regression 该轮不可见 |
| (entry_point 2.1 场景)"HarnessLens:行为证据碰巧关联到才抓得到" | 属实 | 覆盖依赖 LLM 依据分组/证据的选择;无依赖名单保证。Terminal 案例反面印证:证据关联不上时它选择不接受 edit(安全但零收益,§6.2) |
| 验证预算怎么定义 | 补充确认 | B = 200 units,1 unit = 1 task rollout 或 1 次完整 LLM session(§3.2, A.1);cost-coverage 曲线论文中**不存在**,只有配置预算上限对比(Table 9)和预算构成分解(Fig.6)——我们的 cost-coverage 图轴是自建的,对它是公平新测 |
