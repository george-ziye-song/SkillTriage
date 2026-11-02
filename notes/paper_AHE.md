# AHE — arXiv:2604.25850

> 实际标题:Agentic Harness Engineering: Observability-Driven Automatic Evolution of Coding-Agent Harnesses
> 作者:Jiahang Lin*, Shichun Liu*, Chengjun Pan*, Lizhi Lin, Shihan Dou, Zhiheng Xi, Xuanjing Huang, Hang Yan, Zhenhua Han†, Tao Gui†, Yu-Gang Jiang
> 机构:1=复旦大学、2=北京大学、3=Shanghai Qiji Zhifeng Co., Ltd(上海奇绩之峰;脚注注明三位共一均为在该公司实习期间完成)
> 版本:v4,2026-05-18(首发 2026-04-28);代码 github.com/china-qijizhifeng/agentic-harness-engineering

## 一句话

用一个 Evolve Agent 闭环进化 coding agent 的整个 harness(七类组件全开放编辑),靠三层 observability(component / experience / decision)把每次 edit 变成 "falsifiable contract";顺带首次测量了 editor 自报预测的准确率——预测 fix 约 5 倍随机,预测 regression 仅约 2 倍随机(≈盲)。

## 与本项目的关系

- 靶子论文:唯一让 editor 顺带做预测并测量的工作,给出 regression blindness 原始数字(11.8%/11.1%),我们的 blindness 基线直接与之对标。
- 它的 change manifest 是 M3 PredictionElicitor 的格式来源。注意实际字段名是 `predicted_fixes` / `risk_tasks`(运行时)或 `expected_fixes` / `at_risk_regressions`(规范版),不是我们计划草案里的 `predicted_regressions`,需改名(详见 repo 笔记)。
- 它的 k=2 + "全 pass 才算 pass" 的 flip 判定,正是 H0(noise flip)假设攻击的对象。
- 它自己把 regression foresight 点名为 future work 最清晰方向——我们做的就是这一步。

## 方法与协议细节

### 七类组件(§3.1,component observability)
- 基于 NexAU 框架,七类组件以文件形式暴露在固定挂载点:system prompt、tool description、tool implementation、middleware、skill、sub-agent configuration、long-term memory。
- 组件间松耦合(加 middleware 不必动 prompt),每个失败模式可映射到单一组件类。
- 每个逻辑 edit = workspace git history 上一个 commit → 免费获得 file-level diff 与回滚粒度。
- 种子 H0 刻意极简:仅一个 shell 工具、无 middleware/skill/sub-agent(防止种子预置能力污染归因)。

### Agent Debugger(§3.2,experience observability)
- 每轮 ~10M tokens 原始轨迹 → 蒸馏成 ~10K tokens 分层证据。
- 轨迹被摆成 file-based environment(每条消息一个文件),debugger 用通用 shell/脚本工具探索;同一 query 的 k 条 trace 放同一环境。
- 产出:per-task analysis report(根因或成功模式 + pass/fail)+ benchmark 级 overview.md 作为每轮入口;原始轨迹保留供 drill-down(progressive disclosure 省 token)。
- 注意:repo 版 Agent Debugger 仅部分开源。

### Evolve Agent 与 manifest(§3.3,decision observability)
- 两条硬约束:controllability(只能写 workspace/;runs/、tracer、verifier、LLM 配置只读;种子 prompt 不可删;禁 task-specific hardcode、禁逆向测试用例)+ evidence-driven(每个 edit 必须带 failure evidence、root cause、targeted fix、predicted impact)。
- predicted impact = expected fixes + at-risk regressions;下一轮把预测集与观测 task-level delta 求交,产出 per-edit verdict → "falsifiable contract"。
- 每轮的运行时 manifest JSON(Appendix B.2):`iteration` + `changes[]`,change 字段为 `id / type(new|improvement|rollback) / description / files / failure_pattern / predicted_fixes / risk_tasks / constraint_level(middleware|tool_impl|tool_desc|skill|prompt) / why_this_component`。

### 外循环(Algorithm 1)
- 每轮 6 phase:ROLLOUT(k 次/题)→ CLEAN → t≥2 时 ATTRIBUTE 上轮 manifest 得 verdict + ROLLBACK 被拒 edit → AGENTDEBUGGER 蒸馏 → EVOLVE(改 workspace + 写新 manifest)→ COMMIT(git tag)。返回 best-so-far。
- attribution 先于蒸馏执行,verdict 落进证据语料,"binds each prior manifest entry as a contract rather than a rationale"。
- 代码实现的细化:attribution 是 report-only,rollback 由 evolve agent 读报告后自行决定(KEEP / IMPROVE / ROLLBACK+PIVOT);另有回滚到 best-ever snapshot 的自动兜底(repo 笔记 §4)。
- iteration 1 并行跑一个一次性 explore agent(读 NexAU 源码 + 公开 coding-agent 资料)种出初始 skills,此后无特权、可被删改。

### 评测协议(§4.1 + Appendix A/Table 4)
- 进化与报数同在 Terminal-Bench 2 全部 89 题(4 easy / 55 medium / 30 hard),**无 held-out**;per-task timeout 1 小时。
- **k=2** rollouts/题(Table 4 "Rollouts per task k: 2");10 轮迭代;单次 campaign,约 32 小时。
- pass@1 = k 次二值 reward 的均值;infra 超时/崩溃计 0(与官方 leaderboard 口径一致)。
- **flip/regression 判定口径与 pass@1 不同**:task 状态 = "k 个 rollout 全 pass 才记 pass,否则 fail"(repo compute_stats);flip = 相邻两轮该状态翻转。
- 三个角色(Code Agent / Agent Debugger / Evolve Agent)同用 GPT-5.4;§4.1 说 high,Table 4 细节:Code Agent high、Evolve Agent xhigh,均 temp 0.7 / top-p 0.95;并发 rollout 96,E2B sandbox 3600s。
- 迁移:SWE-bench-verified 500 题(七仓库);跨模型 5 个 base(GPT-5.4 med/xhigh、qwen-3.6-plus、gemini-3.1-flash-lite-preview、deepseek-v4-flash),harness 冻结不再进化。

### 预测评分方法(§4.4.2)
- round N−1 manifest 的预测集 vs round N 观测 delta,在 89 题上算 precision/recall,fix 与 regression 分开;10 轮产生 9 个评估 round,正文报 cross-iteration mean。
- random baseline 构造未明说;数值可反推 ≈ 目标集大小/89 的期望命中率(如 regression precision baseline 5.6% ≈ 每轮约 5 个实际 regression / 89 题;recall baseline 5.4% ≈ 每轮约 4.8 个预测 / 89)——此为我们的推断,引用需谨慎。

## 关键数字(注明出处)

- 主结果(Table 1,89 题 pass@1):种子 NexAU0 69.7 → **AHE 77.0**;人写 harness:Codex 71.9、Terminus-2 62.9、OpenCode 47.2;同种子自进化 baseline:**ACE 68.9、TF-GRPO 72.3**。Hard 档 AHE 53.3 略输 Codex 56.7。
- 进化曲线非单调(Fig.1 + §C.1.4):iteration 7 从 75.8 跌到 73.0;iteration 8 冲至 76.97(全程高水位)。
- SWE-bench-verified 迁移(Table 2):**AHE 75.6 vs 种子 75.2**(+0.4);ACE 74.6、TF-GRPO 74.2 均低于种子;AHE token 较种子省 12%(461k vs 526k)。
- 跨模型迁移(Fig.3):五个 base 全正,+2.3 ~ +10.1 pp;deepseek-v4-flash +10.1 最大。
- 消融(Table 3 + §4.4.1):+memory only 75.3(Hard **63.3**,超全家桶 Hard 的 **53.3**);+tool only 73.0;+middleware only 71.9;**+system_prompt only 67.4(−2.3,唯一低于种子)**;三个正向单项加和 **+11.1** vs 全家桶 **+7.3** → 非可加交互。
- 预测能力(Fig.4 + §4.4.2,9 轮宏平均):
  - fix precision **33.7%**(random 6.5%),fix recall **51.4%**(random 10.6%)→ ≈5×随机,"evidence-driven targeting"。
  - regression precision **11.8%**(random 5.6%),regression recall **11.1%**(random 5.4%)→ ≈2×随机,"regression blindness"。
- 逐轮分解(Appendix D,Fig.12/13):fix 的 P/R 逐轮在近 0 与近饱和之间大幅摆动;regression 预测多数轮 <25%、贴地。
  - **累计原始计数:9 轮共 43 个 unique regression 预测、仅 5 个命中(cumulative P=11.6%);实际发生 45 个 regression,40 个未被预见(cumulative R=11.1%)**。
  - 逐轮 predicted fixes:21,13,9,4,8,8,6,8,8(总 85);逐轮 actual fixes:9,6,4,4,9,1,10,3,6(总 52)。
  - 逐轮 predicted regressions:5,5,5,3,5,8,4,3,5;逐轮 actual regressions:5,5,5,3,5,7,4,8,3。
  - 正文 11.8% 是逐轮宏平均,App.D 11.6% 是池化值,引用时注明口径。
- 案例细节(Appendix C,可当写作素材):chg-1(iter 2 的 68 行 prompt append)修好了它 predicted_fixes 里没列的 db-wal-recovery——fix 侧也存在 unforeseen;iter 5 的 publish-state guard(prompt 规则 + shell 工具拦截 + ALLOW_POST_SUCCESS_RESET 令牌)、iter 6 的 ExecutionRiskHintsMiddleware(七种 cross-step 风险模式)、iter 8 的硬拦截 + FRAMEWORK reminder,是"同一失败模式换组件层级修"的连续剧。
- 超参(Table 4):Code Agent max 300 turns / 200k context;Evolve Agent max 500 turns、skill packages 3、compaction 阈值 0.75。

## 对工程计划 Phase 0-3 的可操作启示

1. **H0 有明确抓手**(Phase 0.5):AHE regression = "上轮 2/2 → 本轮非全 pass"。真实 pass rate 0.5 的题上轮 2/2 概率 25%、随后跌出概率 75%,noise regression 极易发生;整个 run 只有 45 个 regression 事件、editor 仅命中 5 个,分母小到 k=8 + binomial test 重测足以改写结论。repo 自带 unstable 任务分类却未在 P/R 里剔除——H0 的直接证据。
2. **M3 字段对齐**(Phase 0.3):抄运行时版(`predicted_fixes`/`risk_tasks`/`constraint_level`)或规范版(`expected_fixes`/`at_risk_regressions` + verification 回填块);规范版自带 verdict 结构,更贴账本 2。我们草案的 `predicted_regressions` 需改名。
3. **L0 条件的忠实复刻**(Phase 0.4):AHE 的 predictor = evolve agent 本人、被 prompt、每 edit 顺带写、无独立采样、预测从不被训练或用于验证分配。注意它并非"只见过失败":analysis report 含成功模式、还能看 stable/unstable 分类与 evolution_history——它有粗粒度全局信息仍然盲;真正缺的是 skill→依赖任务的结构化倒排(我们的 L1),这让 H1 更锋利。
4. **对答案脚本可直接抄**(Phase 0.5):repo 的 attribution(预测集∩观测 delta、五值 verdict、`unattributed_regressions`)就是 M5 Labeler 的 baseline 口径;先复刻它、再叠我们的显著性口径,两套并报,数字直接可比。
5. **per-round 报表照做**(Phase 3 写作):主图仿 Fig.12/13(逐轮 TP/FP/FN 柱 + 指标线 + 同期分数),再加 AHE 没有的三样:noise/true 分解、随轮数趋势检验、L 级对比。
6. **manifest 时间线**(Phase 0.3):AHE 运行时 manifest 无 timestamp 字段;我们的"重跑前落盘 + 强制时间戳"是超集,自己实现。
7. **消融即 H2 素材**(Phase 1):非可加性(+11.1 vs +7.3)与 memory-Hard 反超已实锤,H2 直接引用其为 motivation,不必自做七组件 factorial。
8. **审稿人问"held-out 呢"**:AHE 无 held-out 正是它 borderline 的原因之一;我们所有预测评估在 held-out 上做,related work 里可对照着写。

## 提案陈述核对(逐条)

| 提案说法 | 判定 | 论文实际内容与出处 |
|---|---|---|
| 预测"会修好":precision 33.7%(瞎猜 6.5%)、recall 51.4%(瞎猜 10.6%) | 属实 | §4.4.2 + Fig.4 左 panel,数字逐一吻合;为 9 轮 cross-iteration mean |
| 预测"会弄坏":precision 11.8%(瞎猜 5.6%)、recall 11.1%(瞎猜 5.4%) | 属实(有补充) | §4.4.2 + Fig.4 右 panel。App.D 另给池化值 P=11.6%(5/43)、R=11.1%(5/45);建议引用时注明 11.8 为逐轮宏平均 |
| 原文句 "The agent can justify … non-monotone steps in the evolution curve." | 属实(尾部省略) | §4.4.2;原文句尾多 "of §4.2":"…the evolution curve of §4.2." 其余逐字一致 |
| 原文句 "Closing this gap is the clearest direction for future self-evolution loops." | 属实 | §4.4.2 末句,逐字一致 |
| 机制:改前写 manifest(预计修好/预计回退风险)→ 下一轮对答案 → 错了 git revert;七类组件文件表示;debugger agent 蒸馏证据报告 | 属实(一处细化) | §3.1-3.3 + Algorithm 1 全部吻合。细化:实现中 attribution 为 report-only,revert 由 evolve agent 决定(另有回 best-ever 快照的自动兜底);论文 "ineffective ones are reverted at file granularity" 表述略强于代码行为 |
| Terminal-Bench 2:69.7→77.0,超人写的 Codex-CLI 71.9;十轮进化;三角色全 GPT-5.4 跑 32 小时 | 属实 | Abstract / §4.2 / Table 1;"a single AHE campaign of ten iterations … roughly 32 hours";§4.1 三角色同用 GPT-5.4(Table 4 细节:Evolve Agent 为 xhigh 档,§4.1 的 "high" 是简化表述) |
| 进化在全部 89 题上跑、报数同一套(无 held-out);SWE-bench 迁移仅 75.6 vs 种子 75.2 | 属实 | §4.1 "drive evolution on the full 89 tasks";Table 1 报同一 89 题;Table 2 All 行 75.6 / 75.2(迁移与跨模型是仅有的 off-target 检验) |
| 每题只跑 k=2 rollout、单次 run、不报方差;baseline:ACE 68.9、TF-GRPO 72.3 | 属实 | Table 4 "Rollouts per task k: 2";§4.2 单次 campaign;全文无 error bar,Limitations 自称 "high-variance setting",§4.3 承认小 repo 方差大于增益但未量化;Table 1 两 baseline 吻合 |
| 消融:各组件单项收益加和 +11.1、全家桶只 +7.3;system prompt 单独 67.4(低于种子);memory 单项在难题上 63.3 vs 全家桶 53.3 | 属实 | §4.4.1 + Table 3,全部吻合(种子 69.7,prompt-only −2.3 pp) |
| 用词:"observability 支柱"(三根)、"falsifiable contract" | 属实 | Abstract "three matched observability pillars" ❶component ❷experience ❸decision;"turn every edit into a falsifiable contract"(abstract、§3.3、Fig.2 caption 多处) |
| 机构:复旦+北大+奇绩之峰 | 属实 | 首页署名 Fudan University / Peking University / Shanghai Qiji Zhifeng Co., Ltd;脚注:共一为该公司实习期间工作 |
| AHE 存了 verdict 但没报告"editor 预测会不会随轮数变准" | **有出入** | Appendix D(Fig.12/13)恰好给了逐轮 precision/recall 分解(TP/FP/FN 柱 + 指标线 + 同期 pass@1),正文并口头概括趋势("fix 摆动大;regression 多数轮 <25%、贴地")。论文未做的是:趋势的统计检验、"预测能力是否可学习"的专门分析、以及把 verdict 回灌用于改进预测(最后一点仍是真空缺)。提案该句建议改写为:"AHE 报了逐轮数字(App.D)但未分析预测能力随轮数的变化,也从不把 verdict 用于训练或改进预测" |

补充一条(不在待核清单,但与提案相关):entry_point_discussion 称 AHE 预测者"只见过失败证据"——不完全准确:analysis report 含成功模式分析,evolve agent 还能读 stability 分类与 evolution_history;准确表述是"从未见过组件→依赖任务的结构化依赖证据"。
