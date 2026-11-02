# ACE — arXiv:2510.04618
> Agentic Context Engineering: Evolving Contexts for Self-Improving Language Models（ICLR 2026）
> Qizheng Zhang, Changran Hu, …, James Zou, Kunle Olukotun — Stanford + SambaNova + UC Berkeley，v3 2026-03-29

## 一句话
把 context 当成不断生长的 playbook 而非精简 summary：Generator 产轨迹、Reflector 提炼 insight、Curator 合成增量 delta 条目并由非 LLM 逻辑确定性合并——用结构化增量更新治住 brevity bias 和 context collapse，agent 任务平均 +10.6%、金融任务 +8.6%，改写成本降 8 成。

## 方法/实验设计细节
- **两个动机病灶**：(1) brevity bias——prompt 优化器（点名 GEPA）偏向短而通用的指令，把领域启发、工具用法、失败模式压缩掉；(2) context collapse——让 LLM 整体重写累积 context，规模一大就被压成短摘要（实测 Dynamic Cheatsheet 一步从 18,282 tokens/66.7 分塌到 122 tokens/57.1 分，比不适应的 63.7 还差）。
- **三角色分工**：Generator 执行任务产轨迹（标注哪些 bullet 有用/误导）；Reflector 从成败中提炼 insight（可迭代精炼，最多 5 轮）；Curator 把 insight 合成 delta 条目。三角色同一个基座模型（默认 DeepSeek-V3.1 non-thinking），排除强模型知识外溢。
- **Playbook 表示**：itemized bullets，各带唯一 id + helpful/harmful 计数器元数据 + 内容（一条可复用策略/领域概念/常见失败模式）。**增量 delta 更新**：只动相关 bullet，合并由轻量非 LLM 逻辑确定性完成（可并行、可批量），代替整本重写。**grow-and-refine**：新条目追加、旧条目原位更新计数，语义 embedding 去重，主动或惰性（超窗才做）执行。
- **离线/在线两种用法**：离线优化 system prompt（训练集上迭代，≤5 epochs）；在线当 test-time memory（逐题预测→更新）。可以无 ground-truth 标签，只靠执行反馈（代码跑成/跑败）。
- 评测：AppWorld（agent）、FiNER/Formula（金融 XBRL）、另有 DDXPlus/BIRD-SQL；对照 ICL、MIPROv2、GEPA、Dynamic Cheatsheet。

## 关键数字
- AppWorld（DeepSeek-V3.1，ReAct 基线平均 42.4）：离线 ACE 59.4（+17.0），比 ICL/GEPA 高 12.3/11.9；在线 ACE 59.5（+17.1），比 DC 高 7.6；无标签离线仍 57.2（+14.8）。榜单上以开源模型追平 GPT-4.1 版 IBM CUGA（59.4 vs 60.3），test-challenge 上 TGC 反超 8.4。
- 金融（FiNER/Formula）：离线带标签 78.3/85.5（平均 +12.8，比 GEPA 高约 10）；**无可靠反馈时会退化**：在线无标签 FiNER 67.3（−3.4），DC 无标签平均 −3.7——context 演化的安全性取决于反馈质量。
- 消融（AppWorld 离线）：去 Reflector+多 epoch 55.1，去多 epoch 56.8，完整 59.4；离线 warmup 把在线从 56.1 抬到 59.5。
- 成本：离线比 GEPA 省 82.3% 适应延迟、75.1% rollouts；在线比 DC 省 91.5% 延迟、83.6% 美元成本；KV cache 命中 91.8%，长 playbook 的计费输入省 82.6%。
- 跨模型：GPT-OSS-120B、GPT-5.1、Llama-3.3-70B 上均一致有效（弱模型增益小——依赖 Reflector 质量）。

## 与本项目的关系
- 提案 §1.1 editor 盘点表的一行：editor=Reflector+Curator，执行反馈→playbook 增量更新——核对无误（系统还有第三个角色 Generator，是被优化的执行者，不属 editor）。
- **bullet 的 helpful/harmful 计数器是提案"账本"思想的最粗雏形**：它记录了"这条被标记有用/有害多少次"，但不定位到具体任务、不用于事前预测——离提案的 Dependency Index（skill→依赖它的题的倒排）还差"落到 per-task"这一步。可在 related work 里用作"已有系统离预测缺什么"的标尺。
- 接受逻辑仍是无 per-task regression 追踪的增量合并：一条新 bullet 会不会挤坏原本做对的题，不测也不猜——落在提案 §2.1 对比表"不知道、无预测"行。
- FiNER 无标签退化（−3.4）与 DC 崩溃案例＝"context 这类 edit 的破坏是真实且可测的"的现成证据；context collapse（18,282→122 tokens）本身就是一次灾难性 self-edit。
- 增量 delta+确定性合并的设计说明：把 edit 做小、做局部、可去重，本身就是控制破坏面的手段——与提案 C 类想法（改表示让破坏可预测）同向。

## 提案陈述核对
| 提案陈述 | 论文证据 | 判定 |
|---|---|---|
| reflector + curator | 三角色框架：Generator（执行）/ Reflector（评估与提炼 insight，可迭代 refine）/ Curator（合成 delta 并入 playbook）；编辑职能确由 Reflector+Curator 承担 | ✅（准确说是三角色，editor=其中两个） |
| 对 playbook 做增量更新 | incremental delta updates：itemized bullets（id+计数器），非 LLM 逻辑确定性合并，grow-and-refine+语义去重，明确替代 monolithic rewrite 以防 context collapse | ✅ |
