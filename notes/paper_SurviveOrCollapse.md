# SurviveOrCollapse — arXiv:2605.22217
> Survive or Collapse: The Asymmetric Roles of Data Gating and Reward Grounding in Self-Play RL
> Sophia Xiao Pu, Zhaotian Weng, Chengzhi Liu, Jayanth Srinivasa, Gaowen Liu, William Yang Wang, Xin Eric Wang — UCSB + Cisco Research，2026-05-21 (v1)

## 一句话
自博弈 RL 崩不崩由"哪些自出的题进训练池"这道 data gate 决定，不由 reward 设计决定：有严格 gate 时所有 reward 变体都稳，没 gate 时没有任何 reward 变体能救——两根杠杆是不对称的。

## 方法/实验设计细节（重点：受控实验/孪生任务怎么设计）
- **Setup**：proposer 出题、solver 答题（同一个模型两套 prompt 模板），GRPO 联合更新。任务是单轮的：给 (program, input) 预测输出。gate F 决定 proposer 的题能否进训练池 D_t（exec 模式=程序执行成功且两次重复执行输出一致才收；off 模式=能 parse 就收）。
- **2×2×2 实验矩阵**：proposer reward（Grounded=拿执行器真值 / Intrinsic=拿自己声称的答案）× solver reward（Grounded=对照执行器 / Intrinsic=组内一致性 k/n）× gate（exec/off），共 7 个配置跑满，每格都有结局标签（stable/collapse）。这个"把设计空间摆成矩阵、逐格填"是它受控感的第一来源。
- **DSL 孪生任务（核心方法论贡献）**：另造一个 15 算子前缀表达式语言（7 二元算术+2 一元+ITE+5 比较符），输出恒为单个整数、解释器纯确定性。它与 coding 任务在 pipeline 上逐构件同构，只换 executor 和判等规则，从而**按构造剥掉三个混淆**：pretraining prior（模型没见过这个语法）、输出串歧义（无 float/集合序/副作用）、执行器噪声。若崩溃在 DSL 上复现→是优化动力学问题；若只在 coding 上出现→是环境问题。结果两种崩溃被干净分开：intrinsic-solver 崩溃两边都出现（优化动力学：组内共识成为最省力方向，reward 被"错得一致"最大化），grounded-solver 崩溃只在 coding 出现（环境产出歧义程序）。
- **连续化 gate**：把二元开关换成泄漏率 ε∈[0,1]（执行失败的题以概率 ε 放进池），扫 7 个值 {0, .05, .1, .2, .4, .7, 1.0}，画相变图。同时报**两个验证视角**：in-domain probe 和 mixed aggregate——聚合指标会掩盖 in-domain 早已发生的崩溃。
- **adaptive schedule 排时序混淆**：担心"ε>0 从第 0 步就有噪声"这个 confound，于是先 ε=0 训 150 步再从同一 checkpoint 放松到 ε=0.05——证明训稳了再放松照样有害。
- **诊断指标**：intrinsic-grounded gap（自一致 reward − grounded 准确率，量化"reward 和正确性脱钩"）、dataset eligibility（proposer 产出的合格率）、三个外部 benchmark（CRUXEval-O/I、HumanEval+/MBPP+ 衍生）确认崩溃不特定于训练目标。

## 关键数字
- 训练配置：Qwen3-4B-Base，GRPO 组 16，proposer 难度用 8 次 fresh solver rollouts 估计，KL 1e-2，lr 1e-6，池上限 16,384 FIFO，至多 700 步，8×A100 40G 单节点。
- Coding in-domain（预训练基线≈0.14）：gate-on 三格 0.67~0.71；gate-off 四格 0.002~0.007（全崩）。DSL 分层 holdout（基线≈0.53）：gate-on ≈0.60~0.63；II+off 崩到 0.18、GI+off 0.38；**GG+off / IG+off 不崩，停在基线**（确定性解释器=隐式 gate）。
- intrinsic-grounded gap：II+off / GI+off 约 200 步内饱和到 ≈1.0；II+exec 保持近 0。
- Grounded Proposer Paradox：GI+off 比 II+off 更快到达伪吸引子（grounded proposer 产出干净题，反而给 intrinsic solver 铺了通往伪共识的最快通道）；终点相同（0.002 vs 0.007）。
- ε 相变（II 配置）：ε=0.05 时 train gap 0.16→0.44 但验证几乎不动（0.674→0.668）；**in-domain 在 ε=0.20→0.40 之间崩（0.651→0.004）**；mixed aggregate 在 ε=0.40 仍近基线（0.329 vs 0.313），到 ε≥0.70 才跌破（0.305 vs 0.316）。ε=0 在两个验证视角都最优（in-domain 0.674 / mixed 0.619）。
- Youden 视角：J=1−ε>0 对所有 ε<1 成立，但自博弈闭环里污染题会改写 proposer 分布、放大噪声，等效临界 J 远高于静态任务理论预测（Rad et al. 2026 的 J<0 阈值不适用）。
- adaptive schedule：150 步后放松到 ε=0.05，第 450 步 0.420 vs 基线 0.674（第 500 步 0.481 vs 0.686）——放松 gate 在任何阶段都有害。
- proposer-capacity ceiling：ε=0 后期 eligibility 掉到 ≈0.007（<1% 的产出进池），学习曲线三段式（快学→回放→停滞）；放松 gate 换不来更大的池。

## 与本项目的关系
- **受控实验范本**：提案 2.1 的 testbed 可直接抄它四招——(1) 孪生任务按构造剥混淆（真实 benchmark 验外部效度 + 确定性环境验机制归因）；(2) 设计空间摆成全因子矩阵逐格填；(3) 把二元设计选项连续化扫相变（提案的 gate 严格度、验证预算 m 都可以这么扫）；(4) 用 adaptive-schedule 式对照排除时序混淆。
- **聚合指标掩盖个体崩溃**：mixed aggregate 在 ε=0.40 还"看着健康"而 in-domain 已经 0.004——这与提案 2.1 的核心论点同构（validation 总分掩盖 per-task regression），是现成的旁证。
- **gate 优先于 reward** 的结论支撑提案把重心放在"接受门"而非"改动打分"上：决定什么进系统 > 怎么给已进来的东西打分。"确定性解释器=隐式门控"提示：环境本身能提供的保证，决定显式 gate 要补多少。
- **两阶段相变**（训练侧脱钩先于验证侧崩溃）暗示存在事前预警信号——与提案"改动生效前预测破坏"的方向呼应。

## 提案陈述核对
| 提案陈述 | 论文证据 | 判定 |
|---|---|---|
| 单轮自博弈 | 任务是单轮输出预测（无工具/多轮交互）；proposer/solver 为同一模型两套 prompt 模板 | ✅（"单轮"指任务形态；训练循环本身≤700 步迭代） |
| 防崩关键在"哪些自出的题进训练池"的数据闸门，非奖励设计 | "A strict gate is sufficient…under every reward variant; no reward variant is sufficient once the gate is removed"；结论句"Data-level gating, not reward calibration, is the binding constraint" | ✅ |
| 全部结论出自 Qwen3-4B-Base，8×A100 40G，至多 700 步 | Appendix A：base model Qwen3-4B-Base；8×A100 40GB 单节点；total training steps up to 700 | ✅ |
| 门控泄漏 20%~40% 就足以把域内验证干崩 | in-domain 在 ε=0.20 时仍 0.651（稳），ε=0.40 时 0.004（崩）——崩溃发生在 (0.20, 0.40] 区间 | ⚠️ 大体对但需精确：20% 本身还不足以崩，40% 足以；应表述为"崩溃阈值在 20%~40% 之间"。另注意 mixed aggregate 要到 ε≥0.70 才跌破基线 |
| DSL 孪生上 grounded-solver 无门控组不崩（确定性解释器=隐式门控） | GG+off/IG+off 在 DSL 保持基线≈0.53 附近；原文"the environment itself acts as an implicit gate" | ✅ |
| 自适应门控（先 ε=0 训 150 步再放松到 0.05）有害，0.420 vs 0.674 | Figure 6：第 450 步 0.420 vs 0.674；第 500 步 0.481 vs 0.686 | ✅（0.420/0.674 是第 450 步的数字） |
