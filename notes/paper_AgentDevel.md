# AgentDevel — arXiv:2601.04620
> AgentDevel: Reframing Self-Evolving LLM Agents as Release Engineering。Di Zhang（单作者），Fudan University（署名邮箱为 ustc.edu 域）。v1, 2026-01-08。短文（正文 8 页 + 附录）。

## 一句话
把 agent 自进化重新框成软件发布工程：维护单一版本线，每轮由 implementation-blind critic 标症状 + 可执行诊断脚本聚合出工程规格，合成恰好一个 release candidate（RC），再用以 pass→fail / fail→pass flip 为一等证据的重跑 gate 决定 promote 或丢弃。

## 它的 gate/验证/回滚机制
流水线（每轮）：Run → Score → Critic → Diagnose(script) → RC → Gate(P→F/F→P) → Promote。
1. **观测**：当前 agent 在开发集 Dtrain 全量跑，存结构化 trace（动作、tool call、观察、错误、最终输出）。
2. **pass 判定的双轨**：有程序化 scorer（unit test / schema / format 校验）时用硬信号；没有时退回 critic 的 LLM 判断——即部分 benchmark 上 flip 标签本身是 LLM 判的，非确定性判分（效度隐患，论文 limitations 也承认 critic 会继承底层模型偏差）。
3. **implementation-blind critic**：只看 rubric + trace + scorer 结果，**不看 blueprint**（agent 的 prompt/代码/工具内部）；只做症状级归类（"缺步骤 / 顺序错 / 工具参数非法"），明确不做因果归因、不提修复；症状标签空间开放、可逐轮扩张。
4. **可执行诊断**：每轮生成并运行 Python 诊断脚本（可参考上一轮脚本，bootstrapped），聚合 dominant 症状、触发条件、代表样例、影响面，产出类似 bug triage report 的工程规格 Dt。
5. **单一 RC**：基于 Dt 合成恰好一个候选 blueprint（可改 prompt/代码/tool wrapper），带 change intent——声明"主要针对哪些症状类"，并明文"不主张因果正确性"；明确拒绝多变体搜索。
6. **flip-centered gate**：RC 在**同一个 Dtrain 上全量重跑**，逐题比对得 P2F（regression）与 F2P（fix）集合及比率 ρ。
7. 接受三原则：P→F 是一级风险（release accident）；F→P 是修复证据；fixes 须集中在 intent 声称的症状类（hit rate 对齐检查）。论文不给普适阈值——gate 是配置式的，只被提供证据。
8. 拒绝即丢弃 RC、版本线不动——单线 promote-or-discard，故无事后回滚需求。
9. 停机准则：F2P 持续变小 / regression 率持续升 / RC 连续被拒 / 明显过拟合信号（收益集中在越来越小的子集）；测试集 Dtest 只在最后用一次。
实现：Claude Code + Claude-Sonnet-4.5 当 Devel 引擎；诊断脚本、RC diff、critic 输出、flip 名单全部存档版本化（auditability）。

## 关键数字
- SWE-bench Lite 11.0→22.0，SWE-bench Verified 15.0→30.0，WebArena 17.0→35.5，StableToolBench SoWR 54.0→73.5。
- 表中外部对照（SWE-agent 18.0、GPT-4o scaffolded 33.2、CER_hybrid 36.7、DFS 70.2）均为**引用他文数字，未在相同 setup/预算下重跑**——脚注自认。
- StableToolBench 逐轮 gate 表：接受轮（1,2,4-6,8-10）ρP2F ≤ 0.7%、hit rate 0.74–0.92；被拒轮（3,7,11）ρP2F 达 2.1–4.0%、hit rate 掉到 0.41–0.67——展示 gate 确实按 flip 证据在拒。
- WebArena 消融（同起点同预算）：去掉 flip gate → train 分最高（81.0）但 P→F 率 3.1%→14.8%、bad release 0→4——"总分升不等于安全"的直接证据；critic 不 blind（能看 blueprint）→ regression 率翻倍到 6.7%（评测与实现纠缠导致过拟合）；去掉可执行诊断 → F→P 总数 214→150、终分 34.2→31.8。

## 与我们的差异（为什么它是 detect 不是 predict）
- flip 是**重跑后对答案**得出的：gate 在 RC 已构建、Dtrain 已全量重跑之后才拿到 P2F 名单；花的是全量重跑预算，无定向分配。
- RC 的 change intent 只声明"想修哪些症状类"，不含任何"可能弄坏哪些题"的预测；intent 的用途是**事后**核对 fixes 是否对齐（hit rate），不是事前圈风险集。
- flips 只在 Dtrain 上计算——开发全程对 held-out 破坏不可见（Dtest 一次性终评），它的"regression 防火墙"只护开发集。
- critic 被刻意禁止做因果归因——整条流水线的哲学是"只描述症状、不猜机制"，与我们"要求 editor/predictor 在改动前说出因果影响面"正好是反方向的设计选择。
- 对我们的用法：它是 §1.2 detect 行里 flip 粒度最细的一家（比 SkillOpt 总分 gate 前进一步）；其消融（无 flip gate → 14.8% regression、4 次 bad release）是"个体 regression 必须被显式管理"的现成论据。我们做的是在 RC 落地前预测哪些题会 P→F、只验那里——相当于它的下一步。

## 提案陈述核对
| 提案陈述 | 核对结果 |
|---|---|
| 复旦系 | 属实：Fudan University（注意：单作者，邮箱域是 ustc.edu；与 AHE/HarnessLens 团队是否同组无法从署名确认，提案"复旦系同源"的推断要留余地） |
| critic + 可执行诊断 | 属实：implementation-blind critic（只做症状归类）+ 每轮生成并执行的 Python 诊断脚本 |
| 症状模式 → 单一 release candidate | 属实：每轮恰好一个 RC，由诊断规格 Dt 合成，明确拒绝多变体搜索 |
| flip-centered gating（以 flip 为一等证据的重跑 gate） | 属实：P2F/F2P 集合与比率，在 Dtrain 重跑后计算；P→F 定位为 release accident 级风险 |
| 发布工程式流程 | 属实：单一 canonical 版本线、promote-or-discard、artifact 版本化存档、停机准则、Dtest 一次性终评 |
