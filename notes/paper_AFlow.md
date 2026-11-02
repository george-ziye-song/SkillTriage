# AFlow — arXiv:2410.10762

> AFlow: Automating Agentic Workflow Generation。Jiayi Zhang, Jinyu Xiang 等（共同一作）；DeepWisdom + HKUST(GZ) + 人大 + 南大 + 复旦 + KAUST + Mila 等；通讯 Yuyu Luo、Chenglin Wu。v1 2024-10，读的是 v4（2025-04-15），页眉"Published as a conference paper at ICLR 2025"。

## 一句话
把"搭 agentic workflow"形式化为在代码表示的搜索空间上的搜索问题（节点=LLM 调用、边=代码），用改造过的 MCTS 变体自动搜出比人工设计更强、更便宜的工作流。

## 它的 editor/循环机制
- 读什么：MCTS 树上保存的 experience（父工作流的历次修改及其成败）+ 执行日志（预测 vs 期望输出）。
- 改什么：LLM optimizer（Claude-3.5-sonnet）在 Expansion 步对选中工作流做**单步修改**——加/删/改一个 operator 或一段 prompt/代码（提示词明确要求 "single modification"）。
- Operator：7 个预定义（Generate/Format/Review&Revise/Ensemble/Test/Programmer/Custom），是搜索空间里的人工先验。
- gate 是什么：每个候选工作流在 validation 集上**执行 5 次取均值方差**作为分数，走 MCTS 的 backpropagation 更新经验；无逐题回归检查。
  - selection 用 soft mixed probability（λ=0.2 均匀 + α=0.4 softmax），可随时从空白模板重来以防局部最优。
  - 终止：top-k 均分连续 n 轮不升或到 20 轮。
- 数据协议：validation:test = 1:4（种子 42），先跑空白模板 5 次挑高方差题做最终 validation 集。

## 关键数字
- 六 benchmark：HotpotQA、DROP（各采 1000 题，F1）、HumanEval、MBPP（pass@1）、GSM8K、MATH lv5 四类 617 题（solve rate）。
- 配置：optimizer 固定 Claude-3.5-sonnet；executor 分别为 GPT-4o-mini / DeepSeek-V2.5 / GPT-4o / Claude-3.5-sonnet（API 调用）。
- 平均 80.3%；超人工方法均值 5.7%、超自动方法（ADAS）19.5%；最终结果 3 次测试取平均。
- 成本（Appendix D，HumanEval）：AFLOW(GPT-4o-mini) 用 DeepSeek 执行 = GPT-4o IO **持平**于 4.55% 成本；**超过** GPT-4o IO 的两组成本是 5.92%（deepseek 搜+跑）和 8.05%（4o-mini 搜+跑）。摘要口径则写 "outperform GPT-4o on specific tasks at 4.55% of its inference cost"。
- 消融（GSM8K）：去掉全部预定义 operator 仍 93.1%，且自发长出 ensemble 式结构（Appendix B.1：3 路 custom 解题 + compare-and-select）。
- 迁移（Table 2, HumanEval）：GPT-4o-mini 搜的工作流迁到 DeepSeek/GPT-4o/Claude 均强于各自 baseline。
  - 反向：DeepSeek 搜的迁回 GPT-4o-mini 得 90.8，低于其自搜的 94.7、也低于 CoT SC/MedPrompt 的 91.6（但仍高于 IO 87.0），论文明写 "performs notably weaker"。

## 与本项目的关系
- 不在 skill/harness 进化主线，是 oral_vs_borderline.md 的写作方法论标杆：坐标系型论文（问题形式化+旧工作特例化）、负结果照报、消融升格为"方法根本性"证明。
- 它的 gate 是纯 validation 总分（虽然每候选跑 5 次），同样没有逐题 regression 概念、没有 edit 前预测——印证提案 §1.2 "predict 空着"对搜索式 editor 也成立。
- "每候选 5 次执行取均值方差"是全场统计卫生最好的一家，可作为我们 k=8 重跑协议的先例引用。

## 提案陈述核对
| 提案陈述 | 核对结果 |
|---|---|
| 工作流=代码表示的节点图，MCTS 搜索 | 属实（abstract + §3.1/§4 原文） |
| ICLR 2025 oral（评分 8/8/6/8） | 论文只写 "Published as a conference paper at ICLR 2025"；oral/评分来自 OpenReview，论文内无法核对（按指示跳过评分项） |
| 六个 benchmark | 属实（HotpotQA/DROP/HumanEval/MBPP/GSM8K/MATH） |
| 去掉预定义 operator 的消融里自己长出 ensemble 式结构 | 属实（§5.2 "autonomously develops ensemble-like structures"；Appendix B.1 具体代码） |
| 小模型跑搜出的工作流以 4.55% 成本超过 GPT-4o | 与摘要口径一致；但论文 Appendix D 自己写 4.55% 那组是与 GPT-4o IO **持平**（parity），"超过"的两组成本为 5.92%/8.05%。引用时建议注明 parity/outperform 的细节 |
| 双向迁移实验、反向那组是负结果（DeepSeek 搜的迁回 GPT-4o-mini 掉分） | 基本属实，需精确表述："掉分"是相对 GPT-4o-mini 自搜工作流（94.7→90.8）且低于最强人工 baseline（91.6），不是跌破 IO baseline（87.0）；论文照报不讳 |
| （oral_vs_borderline）每候选执行 5 次取均值方差、最终 3 次平均 | 属实（§4 Evaluation + Table 1 题注） |
