# Evo-Harness — arXiv:2608.15071

> Evo-Harness: Context-to-Harness Skill Compilation for Self-Evolving Agents。Tianxin Wei (UIUC) 等 17 人；UIUC + Amazon 为主，另有 PSU、Emory、AG2 AI、Northeastern；v2 2026-08-30。论文内**没有任何 venue 声明**（提案写的 EMNLP'26 无法从论文核实；不过附录是标准 ARR/ACL checklist 结构——Limitations、Artifacts、Compute Budget 等——说明投的是 *ACL 系）。

## 一句话
提出 online harness learning：frozen agent 在顺序任务流上只有一次执行机会（one-shot），把嘈杂的执行上下文"编译"进一个持续更新的 skill harness，并系统性拆解哪些因素（evolver 设计、反馈类型、迁移配置）真正驱动改进。

## 它的 editor/循环机制
- 两段式：
  - **Reflect**：solver 只对失败/负反馈的执行产出 candidate memory，r = (lesson, trigger, evidence, scope_hint)。
  - **Evolver**：拿候选记忆 + 当前 harness，逐条选 o ∈ {ADD, MERGE, REVISE, SKIP}，编译成 cross-task patterns 与 task-type procedures 两级。
- 存储格式：Markdown skill 文件 + YAML 元数据；每条含 trigger（何时检索）、可执行 rule/procedure、可选 evidence（回链原执行）、scope（cross-task 还是 task-type）。检索用 Claude Sonnet 4.5。
- 预算：batch size 16；general skill 最多 5 条、每个 task-type topic 最多 5 条——靠硬预算逼 evolver 去 merge。
- gate 是什么：**没有 validation gate**。evolver 的 SKIP/预算约束是唯一过滤；编辑直接生效，无重跑验证、无回滚。

## 关键数字
- 5 个 benchmark：TerminalBench2 (89)、SWE-bench Lite (300)、CL-Bench (1899)、τ-bench (165)、WebArena-Infinity (80)；默认 solver/evolver 均为 Claude Opus 4.6；结果为 3 次运行平均。
- 主结果全 5 个 benchmark 最优；TerminalBench-2 62.92→73.03（+10.1）。若干 baseline（AWM、DC 等）在部分 benchmark 反而低于 No-Evolve。
- 增益随模型变强而增大：CL-Bench 上 Opus 4.7/4.6/4.5 +3.7/+4.5/+3.8，Kimi-K2.5 +1.1、GPT-OSS +0.8。
- 反馈实验（Table 4，两个 benchmark）：Self-Generated（模型自评成败）**低于 No-Evolve**——CL-Bench 29.54→27.96、SWE-bench Lite 63.67→61.67；Minimal（只给 pass/fail）与 Standard（带诊断）都靠环境信号、总体可靠。
- solver-evolver 配对（Fig 6，SWE-bench Lite）：Opus 4.7 solver 下 Cross(Sonnet evolve) 76.0 > Same 75.3 > No-Evolve 70.7；**Sonnet 4.5 solver 下 Same 55.3 / Cross 55.7 均低于 No-Evolve 58.0**（即 Sonnet 自进化 −2.7）。Sonnet 进化出的技能能帮 Opus，却帮不了它自己。
- 成本自报（Appendix I.1）：全部主实验+诊断实验总 API 成本 "on the order of $100K"（AWS Bedrock）。

## 与本项目的关系
- editor 盘点表一行（evolver：Add/Merge/Revise/Skip），且是"无 gate"一类的代表——破坏完全靠 evolver 品位把关。
- 条目自带 trigger/scope/evidence 元数据 = 我们 C1"声明式作用域"想法的现成土壤：作用域已经声明了，但**只用于检索，从未用于预测改动影响面**——空缺正好留给我们。
- "自生成反馈有害"是我们"必须用外部重跑标签、不能让 editor 自评"的直接文献支撑；Sonnet −2.7 是"进化不保证单调"的实测反例。
- 它的分析框架（把 harness 当"可解读对象"拆解改进驱动因素）与我们"把进化过程当研究对象"的姿态同路，可作为相关工作里最近的邻居来 position。

## 提案陈述核对
| 提案陈述 | 核对结果 |
|---|---|
| UIUC+Amazon | 属实（另有 PSU/Emory/AG2 AI/Northeastern 挂名） |
| EMNLP'26 | **论文内无法核实**：全文无 venue 字样；仅从 ARR/ACL checklist 式附录可推断投 *ACL 系。若要写进论文需外部信源，否则只写 arXiv |
| 提出 online harness learning | 属实（"we formulate online harness learning"，贡献第一条） |
| evolver 对候选记忆做 Add/Merge/Revise/Skip | 属实（式 (10)；注意附录 prompt 层面 proposer 用 NEW/ENHANCE/NONE、curator 用 ACCEPT/MERGE/SKIP，正文形式化才是 ADD/MERGE/REVISE/SKIP） |
| API 成本十万美元量级（自报） | 属实（Appendix I.1 "on the order of $100K"） |
| 自生成反馈有害：没有外部信号时上下文进化平均不如不进化（两个 benchmark 实测） | 属实（Table 4：CL-Bench 与 SWE-bench Lite 上 Self-Generated 均低于 No-Evolve；准确说是"两个 benchmark 各自都低于"，不只是平均） |
| Sonnet 进化后反掉 2.7 分 | 属实（Fig 6b，SWE-bench Lite：Sonnet solver + Sonnet evolver 55.3 vs No-Evolve 58.0 = −2.7；Cross 也 −2.3。注意出处是 solver-evolver 配对实验，不是反馈实验） |
| 条目带 trigger/scope 元数据（C1 声明式作用域的土壤） | 属实（候选记忆四元组含 trigger/scope_hint；落盘条目含 trigger + scope，Appendix F） |
