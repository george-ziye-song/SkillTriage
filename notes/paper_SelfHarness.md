# Self-Harness — arXiv:2606.09498
> Self-Harness: Harnesses That Improve Themselves。Hangfan Zhang, Shao Zhang, Kangcong Li, Chen Zhang, Yang Chen, Yiqun Zhang, Lei Bai, Shuyue Hu；上海人工智能实验室（Shanghai AI Lab / pjlab）。v3, 2026-08-20（首版 2026-06）。

## 一句话
让同一个固定模型自己改自己的 harness：挖失败模式 → 提最小修改提案 → 过"held-in/held-out 两个划分都不退步"的回归门；九个模型 × benchmark 组合全部提升，但全程只有 initial vs final 的自我对比，没有任何外部系统对照。

## 它的 gate/验证/回滚机制
三段循环（Algorithm 1）：
1. **Weakness Mining**：固定模型在 held-in split 上跑，失败 trace 按 failure signature φ=(verifier 终端原因, 行为因果状态, 抽象机制) 精确匹配聚类，产出 evidence bundle（只给证据，不指定改法）。
2. **Harness Proposal**：同一模型当 proposer，读 evidence bundle，平行产出 K 个互不相同的最小修改 Δj。每个提案带 audit record a_j——注意 a_j 里包含自报的 "expected behavioral effect" 和 "regression risks" 字段（与 AHE 的 manifest 同款），但这个字段后续**从未被测量、从未参与任何决策**。
3. **Proposal Validation（gate 本体）**：每个候选 harness 在 held-in 和 held-out 两个 split 上**全量重跑**（每候选 2 次 attempt，合计 pass 数），接受条件：Δin ≥ 0 且 Δho ≥ 0 且 max(Δin, Δho) > 0，即"至少一边变好、两边都不许变差"。同轮多个过门候选直接 merge；全被拒则 harness 不动。被拒候选只记日志——不接受即不生效，所以它没有事后回滚问题（gate 在合入前）。

起点 harness：基于 LangChain DeepAgent SDK 的极简配置——约 50 词的 benchmark 系统提示 + 默认 4 个工具（读文件/写文件/编辑文件/shell），外加四条一句话 instruction 和关闭状态的 runtime policy；Self-Harness 只允许改声明过的 editable surfaces。

## 关键数字
- Terminal-Bench-2.0：89 题取固定 64 题子集（剔除依赖不稳定外网资源和多模态的题）；**held-in/held-out 各多少正文与附录均未写明**（从 pass 率分母可反推约 43/21）。held-in：MiniMax M2.5 43.0→50.0，Qwen3.5-35B-A3B 15.1→36.0，GLM-5 47.7→57.0；held-out：40.5→61.9 / 23.8→38.1 / 42.9→57.1。
- SWE-bench Verified（100 题 = 67 held-in + 33 held-out）：Qwen overall 19.5→41.5（+113%）；GLM-5 held-out 仅 48.5→50.0（+1.5pp）。
- AppWorld（180 题 = 90 + 90）：GLM-5 overall 44.4→85.0（最大绝对增益 +40.6pp）；Qwen 相对增益最大 +132%。
- 每候选评估 = 2 次重复 attempt（k=2），全文无方差/置信区间；无 ablation；无外部 baseline（Claude Code/Codex 只在 intro 当"人工 harness"的例子，AHE 和 Meta-Harness 只引用不比较）。

## 与我们的差异（为什么它是 detect 不是 predict）
- gate 的裁决完全靠**事后全量重跑**两个 split：破坏是重跑后从 pass 数变化里"发现"的，不是改动落地前"说出"的。
- 最接近 predict 的部件是 proposal 附带的 audit record（自报 regression risks），但它 (a) 从不与实际结果对答案，(b) 不参与接受决策，(c) 不用于分配验证预算——AHE 式"有 manifest、无测量"的又一实例，可直接写进 related work。
- k=2 且 gate 只看 split 级 pass 合计，不做 per-task flip 分析：连"具体弄坏了哪道题"都不输出，更谈不上预测；k=2 也正落在我们 H0（noise flip）质疑的射程内。
- 它的 limitations 自己递刀："Higher-stakes harness changes would require stronger acceptance gates than pass-rate non-regression alone."——我们的 predict-then-verify gate 恰好是它自认缺的那种更强的门。

## 提案陈述核对
| 提案陈述 | 核对结果 |
|---|---|
| agent 自己挖失败模式、提修改提案 | 属实：同一固定模型做 mining + proposal，无外部强模型 |
| "两个划分上都不退步才接受"的回归门 | 属实：Δin≥0 ∧ Δho≥0 ∧ max>0 |
| 三个模型 held-out 通过率涨十几二十点 | 属实但限 Terminal-Bench-2（+21.4/+14.3/+14.2pp）；并非全 benchmark 成立：GLM-5 在 SWE-bench held-out 仅 +1.5pp |
| 无任何外部对照（不比 Codex-CLI/Claude Code，引了 AHE 和 Meta-Harness 却不比） | 属实：全文只有 initial vs final 的 within-model 对比 |
| 起点是自建极简 harness（约五十词 system prompt + 4 个基础工具） | 属实（prompt 约 52 词 + 4 个默认工具）；补充：基于 LangChain DeepAgent SDK，另有四条一句话 instruction |
| Qwen 起点 15.1%（涨到约 36） | 属实：held-in 15.1→36.0（overall 18.0→36.7） |
| 64 道题，held-in/held-out 各多少没写 | 属实：TB2 的 split 大小全文未给（SWE-bench 和 AppWorld 反而给了） |
| 每候选只跑 2 次无方差 | 属实："two repeated attempts"，无任何方差报告 |
| 零消融 | 属实：无 ablation 章节，只有定性 trace/演化轨迹分析 |
| 用 Terminal-Bench 2 | 属实：Terminal-Bench-2.0（Harbor 环境） |
| limitations 诚实（承认可能过拟合 benchmark、接受门太弱） | 属实：conclusion 自认 accepted edits 可能反映 benchmark-specific failure patterns、pass-rate 非退步门对高风险改动不够 |
