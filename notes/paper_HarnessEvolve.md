# HarnessEvolve — arXiv:2609.00829
> HarnessEvolve: Learning from Reference Trajectories for Reliable Agent Self-Evolution。Wen Jiang, Mingmin Chu, Yimeng Tian, Qianxin Zhang 等；华为 ICT AI Competence Center（上海）。v1, 2026-09-01。

## 一句话
四个解耦 agent（执行/评估/优化/gate）组成的 harness 进化流水线：用"喂了标准答案跑出来的 reference trajectory"对齐失败轨迹、取第一分歧点做根因诊断；候选更新要过两道门——质量门（查 data leakage / prompt bloat，静态检查）+ 性能门（重跑当前 batch 和最近 R 个 batch 不退步）——外加 epoch 末在验证集上从 snapshot 池里挑最优版本。

## 它的 gate/验证/回滚机制
- **Reference trajectory（诊断侧，非 gate）**：优化开始前，对每个训练题把 ground-truth 答案也喂给执行 agent，让它跑出到达正确答案的轨迹（最多 T_att=5 次尝试）；评估 agent 验证该轨迹"真在推理"而非直接抄答案，通过才入全局缓存。诊断失败轨迹时与 reference 对齐，取**第一动作分歧点**为根因（下游分歧视为级联效应）；错误信号按 cause 聚类（保留单成员簇以护长尾），据此生成候选 harness 修改——prompt/skill/tool/执行逻辑全部可改（对比 SkillOpt 只改 skill.md）。
- **门 1 质量门（不重跑，检查候选文本本身）**：LLM-as-judge 查候选是否把失败题及其答案直接嵌进 harness 文件（泄漏分 > η_leak=0.8 拒），并数新注入的 in-context 例子（> η_blo=5 拒）；被拒带 rejection reason 退回优化 agent 修订，最多 T_rev=3 轮，仍不过则废弃。gate agent 与优化 agent 结构隔离，防自评。
- **门 2 性能门（重跑，detect 本体）**：构建候选 agent，在当前 mini-batch B_j **和最近 R=2 个 batch** 上重跑；接受当且仅当 B_j 准确率提升 ≥ δ（δ=0）且任一近期 batch 的退步 ≤ ε=0.025（2.5pp 容忍）。接受即存入 snapshot 池 V 并立即成为当前 agent；连续被拒 ≥ P_batch=10 则提前结束本 epoch。
- **第三层 epoch-end selection**：epoch 结束把池 V 里所有 snapshot 在验证集 Tval 上重跑，选最优当 A*——版本可以退回池内任意较早 snapshot。这是它对 catastrophic forgetting 的"结构式兜底"（保留旧版本可选，接近一种廉价 undo）。终止条件：epoch 上限 E=20 或验证分 P_ep=5 个 epoch 不升。

## 关键数字
- in-house：CloudCoreNetwork-QA（Qwen3.6-27B 域内微调版）43.4→**86.9**，超最强 baseline GEPA（65.3）21.6pp；Wireless-QA（DeepSeek-V4-Flash）85.9→92.8（vs ACE 90.1）。
- 开源：SearchQA 86.5→92.9、OfficeQA 62.8→70.9、SpreadsheetBench 44.3→76.4（vs SkillOpt 74.6）；baseline 为 GEPA / ACE / SkillOpt / Base，同起点同划分。
- 消融（CloudCoreNetwork-QA, Qwen）：去 reference trajectory 86.9→57.8（最大降幅，根因诊断是命门）；去 error clustering →68.6；去质量门 →80.1。
- 跨框架迁移：OpenClaw 上优化的 skills 直接搬到 Hermes / OpenCode / LAMAgent / DeepSeek Harness 全部持平或提升（SpreadsheetBench 上 OpenCode 57.5→87.9）——佐证学到的不是框架特定 shortcut。
- 主要超参：batch b=40，replay buffer R=2，ε=2.5pp，δ=0，两个 in-house 数据集不可复现。

## 与我们的差异（为什么它是 detect 不是 predict）
- 破坏靠**重跑抓**：性能门在候选构建之后重跑当前 + 最近 2 个 batch；epoch 末再重跑整个 Tval 选 snapshot——全部是事后测量，流程里不存在任何"这个修改会伤到谁"的事前陈述或风险排序。
- 且检测粒度是 **batch 聚合准确率**（带 ε=2.5pp 容忍），不是 per-task flip：哪道题被弄坏不输出；回看窗口只有 R=2 个 batch，更早批次的任务不在重跑范围——老 regression 要拖到 epoch 末的 Tval（同样是聚合分）才可能显形。有限回看 + 聚合掩盖，正是提案 §2.1 "总分 gate 掩盖个体 regression"的又一实例，比 AgentDevel 的全量 per-task flip gate 还粗一档。
- 它的三个防破坏机制各管一段且全为反应式/结构式：质量门防 shortcut（静态文本检查）、性能门防近期退步（有限重跑）、snapshot 池防长期漂移（事后选优）。reference trajectory 只用于失败归因（解释"为什么错了"），从不用于影响预测（"改了会弄坏什么"）——诊断视角朝过去，不朝未来。
- 对我们的用法：§1.2 detect 行的定位准确；写 related work 时可精确表述为"有限回看（R=2 batch）的 batch 级重跑 gate + epoch 末验证集选优"，并指出其 ε 容忍 + 聚合粒度会放过个体 regression。

## 提案陈述核对
| 提案陈述 | 核对结果 |
|---|---|
| 用重跑抓破坏（detect 类） | 属实：性能门 = 候选在当前 batch + 最近 R=2 个 batch 上重跑；epoch 末全部 snapshot 在 Tval 重跑选优 |
| 确认其验证机制具体是什么 | 已确认，三层：(1) 静态质量门（LLM-judge 查泄漏 + 数 in-context 例子，不重跑）；(2) 性能门（batch 级聚合准确率，ΔAcc≥0 且近期退步≤2.5pp，非 per-task flip）；(3) epoch 末 snapshot 池在验证集重跑选最优 |
