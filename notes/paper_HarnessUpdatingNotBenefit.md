# HarnessUpdatingNotBenefit — arXiv:2605.30621

> Harness Updating Is Not Harness Benefit: Disentangling Evolution Capabilities in Self-Evolving LLM Agents
> Minhua Lin*, Juncheng Wu*, Zijun Wang, Zhan Shi, Yisi Sang, Bing He, Zewen Liu, Tianxin Wei, Zongyu Wu, Zhiwei Zhang, Dakuo Wang, Xiang Zhang, Benoit Dumoulin, Cihang Xie, Yuyin Zhou, Suhang Wang, Hanqing Lu
> Penn State + UCSC + Amazon + Emory + UIUC + Northeastern;arXiv v1 2026-05-28。短文(主体 8 页)。

## 一句话
把 harness self-evolution 的端到端收益拆成两个独立能力测量——harness-updating(写更新)与 harness-benefit(用更新)——发现:**谁写几乎不重要**(不同档 evolver 收益差 ≤3.1pp,9B ≈ Opus 4.6),**谁用才重要且非单调**(中档受益最大,弱模型因加载失败 + 跟随失败而受益最少)。

## 与本项目的关系
- **T1 规模平坦性行的直接先例**:它证明了 evolver 侧能力与 base capability 脱钩("harness-updating is flat in base capability")。我们把同款测量搬到"预测破坏"上:若 blindness 从 4B 到 120B 平坦,则缺的是信息不是能力——引它即防御审稿人刀③("换个 evolver 还成立吗"),entry_point §2 审稿人四问第 3 条已点名呼应本篇。
- 方法论同款:它做的是"固定一侧、扫另一侧"的 controlled disentangling,和我们的 information ladder(固定 editor、扫信息级)是同一种实验语法,related work 里可归为一族。
- 界限:它测的两个能力都不含"预测自己会破坏什么"——updating 用端到端收益衡量、benefit 是消费侧;predict 格仍然空着,正好衬托我们的空缺论证(§1.2)。

## 方法/定理细节
- **两个能力的操作化(§3.3)**:∆(f,e) = agent f 配 evolver e 进化 T 步后在任务流上的分数 − f 的 base 分数。harness-updating ∆update(e) = e 对 3 个锚 agent(Opus 4.6 / Sonnet 4.6 / Qwen3-235B)的**平均** pairwise gain;harness-benefit ∆benefit(f) = f 在 3 个锚 evolver 下的**最大** pairwise gain(注意一个是 mean 一个是 max)。
- **协议(§4.1, B.3/B.4)**:7 个模型(Opus 4.6、Sonnet 4.6、Haiku 4.5、Qwen3-235B-A22B、Qwen3-32B、GPT-OSS-120B,evolver 侧加 Qwen3.5-9B);3 个 benchmark:SWE-bench Verified(500 题)、MCP-Atlas(500 题公开子集)、SkillsBench(86 题,起点为空 skill 集);可进化组件:SWE/SB 只有 skills 目录,MCP 另加 system prompt 和 append-only memory;prompt 模板、轨迹窗口、预算、初始 harness 全对固定,只换 backbone。
- **评测是 in-situ(prequential)**:同一任务流既驱动进化又当评测集,但每题在其证据进入 evolver **之前**按当时的 Ht−1 计分——单题分数不受源自该题自身的更新影响。不是 held-out 泛化,也不是最恶劣的"训练集报数";引用它的数字时注明是 in-situ 协议。
- **弱模型两个失败模式(§4.3)**:(i) harness activation failure——skill 根本没进 context(例:Qwen3-32B 把 load_skill 嵌进多键 JSON,格式门拒收);(ii) harness adherence failure——载入了但不跟随(例:把程序性 skill 当现成脚本跑,失败即放弃,不走 skill 规定的 fallback 链)。判定用 LLM judge(HFR)+ 逐相位打分。

## 关键数字(注明出处)
- **Evolver 侧平坦(Fig 3)**:任一 benchmark 上最好/最差 evolver 的 ∆update 差 ≤3.1pp(SWE 8.2−5.9=2.3;MCP 3.6−0.6=3.0;SB 3.8−0.7=3.1),且无模型跨 benchmark 全胜。Qwen3.5-9B 在 SB 上是最佳 evolver(3.8pp),超过 Opus 4.6(2.3)和 Qwen3-235B(1.5);case study(Fig 4,flink-query):9B 和 Opus 写的 skill "procedurally isomorphic",同一 agent 用哪份都从 0.67 到 1.0。
- **Post-evolution 分数由 agent 主导(Fig 5)**:同一 agent 换 7 个 evolver 的 within-agent 波动 ≤5.1pp,对比 agent 间 base 差 36.0pp(MCP);最弱 agent 配最好 evolver 仍落后最强 agent 配最差 evolver 18.6–35.2pp。
- **Benefit 侧非单调(Table 1 / Fig 6)**:SWE 峰值 Qwen3-235B +19.3pp(base 20.7),Qwen3-32B 仅 +4.4,Opus 4.6 仅 +2.6;MCP 峰值 GPT-OSS-120B +7.0;SB 峰值 Haiku 4.5 +15.1。强模型 = ceiling 效应,弱模型 = 下述两模式。
- **激活失败(Table 2,SkillsBench)**:skill-load rate(SLR)Qwen3-32B 0.251、GPT-OSS-120B 0.446 vs 强档 0.957–0.961。
- **跟随失败(Table 2)**:HFR Qwen3-32B 0.142 vs Opus 4.6 0.757;最干净的分离是 Qwen3-235B:SLR 0.961(≈Opus)但 HFR 仅 0.350,载入了照样不跟;pass-when-loaded(LPR)0.022 vs Opus 0.177。
- **逐相位衰减(Table 3)**:adherence 分 load→mid→final:Qwen3-32B 0.52→0.22→0.13(drift −0.39);GPT-OSS-120B 0.67→0.48→0.43(−0.24);Opus 4.6 0.89→0.79→0.80(−0.09)。弱模型衰减是强模型的 4 倍多。
- 三条设计建议(§1/§4 takeaway):算力预算给 agent 不给 evolver;把 harness 调用炼进 agent 训练;强化长程指令跟随。

## 对我们论文的用法
- **T1 规模行的引用点**:"editor 规模平坦性"若在我们的 blindness 测量中复现(4B≈9B≈120B 一样猜不中),即与本篇的 updating 平坦互为印证:**editor 侧的瓶颈普遍不在参数量**;写作时一句话并引——"consistent with the evolver-capability flatness of [2605.30621]"。
- **刀③的折断处**:审稿人问"换个 evolver 结论还成立吗"→ 主动做规模扫描 + 引本篇说明这不是我们 testbed 的怪癖而是领域级现象。
- **区别陈述**:它拆的是"写/用"两个能力,都以端到端分数衡量;我们拆的是 editor 的"预测后果"能力,以 per-task 命中率衡量——测量对象在它的两格之外,related work 里明确这个正交性,避免被误读为重复。
- 顺带弹药:它的 activation/adherence 失败模式提醒我们 L1 依赖名单的判定("用过该 skill")要区分"载入过"和"实际跟随过"——SkillAudit 的 paired trajectory 反事实校准正好补这个洞;写 L1 定义时可引 Table 2 的 SLR/HFR 差距作为"载入≠依赖"的证据。
- 分寸:它的收益数字是 in-situ 协议,和我们 held-out 数字不同轨,并排引用时注明协议差异。

## 提案陈述核对
| 提案说法 | 属实/有出入 | 实际与出处 |
|---|---|---|
| 谁写 harness 更新几乎不重要:不同档模型写的收益差 ≤3.1 分 | 属实 | Fig 3 + §4.2 Obs 1:"The gap between the best and worst evolver is at most 3.1 percentage points on any benchmark";逐 benchmark 差 2.3/3.0/3.1 |
| Qwen3.5-9B ≈ Opus 4.6 | 属实(甚至更强) | 摘要 "even Qwen3.5-9B's updates yield gains comparable to those of Claude Opus 4.6";SB 上 9B(3.8)> Opus(2.3);Fig 4 case study 两者 skill "procedurally isomorphic" |
| 谁能用好才重要,且非单调 | 属实 | §4.3 Obs 1 + Table 1/Fig 6:∆benefit 非单调,峰在中档 |
| 弱模型技能加载率 25% vs 强模型 96% | 属实 | Table 2:SLR Qwen3-32B 0.251 vs Opus/Sonnet/Qwen3-235B 0.957–0.961;正文写 "25% ... against ≈96%" |
| 跟随率 14% vs 76% | 属实 | Table 2:HFR Qwen3-32B 0.142 vs Opus 4.6 0.757 |
| 中档模型受益最大(最高 +19.3) | 属实 | Table 1:SWE 上 Qwen3-235B ∆benefit=19.3pp 为全文最大;MCP 峰 GPT-OSS-120B 7.0 |
| 强模型受益少 | 属实 | Table 1:Opus 4.6 SWE +2.6 / MCP +3.6 / SB +5.8;§4.3 归因 ceiling 效应 |
| 逐相位跟随衰减 −0.39 vs −0.09 | 属实 | Table 3:drift(load→final)Qwen3-32B −0.39,Opus 4.6 −0.09(中档 GPT-OSS −0.24) |
| 我们引它:editor 规模平坦性(T1 规模行)的先例 | 属实(用法成立) | 它测的是 evolver 端到端收益的平坦,不是预测能力的平坦;作"先例"引用成立,作"同一测量"引用不成立——写作时保持这个区分 |
| (提案)5 月 28 日 | 属实 | arXiv:2605.30621v1, 28 May 2026 |
