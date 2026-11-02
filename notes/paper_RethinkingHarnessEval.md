# RethinkingHarnessEval — arXiv:2607.12227

> Rethinking the Evaluation of Harness Evolution for Agents
> Yike Wang*, Huaisheng Zhu*, Zhengyu Hu, Yige Yuan, Zhengyu Chen, Shakti Senthil, Hannaneh Hajishirzi, Yulia Tsvetkov, Pradeep Dasigi, Teng Xiao*
> Allen Institute for AI (Ai2) + University of Washington + Independent;v2 2026-08-27(v1 为 7 月)。10 页短文 + 附录。

## 一句话
harness evolution 本身是迭代搜索,拉平反馈与推理预算后和 test-time scaling 正面比:在 Terminal-Bench 2.1 上,harness evolution 平均跑不赢 parallel sampling,且搜索/评测题不相交时进化收益缩水到 +0.6。

## 与本项目的关系
- 审稿人第一把刀("和预算拉平的简单方法比了吗")的出处。我们不主张"进化赢过采样",但 T3 的锚点行(进化+audited gate vs 同预算 best-of-n)就是为了堵它这一派的追问;它的结论全文可当弹药引用。
- 它把 AHE(explore agent 禁用版)当作 harness evolution 的实测实例,和我们"寄生在最强循环上做研究"是同一种实验伦理。
- 它 §5.2 明确建议未来在"harness 敏感、有 headroom"的 benchmark 上研究 harness evolution——直接支持我们选 SpreadsheetBench 等 skill 效应强的 benchmark,写 benchmark 选择理由时引它。
- 它属于诊断线(§1.2 的 diagnose 格):指出问题、给了定性解释,但不给 per-task 机制、不给修复部件——我们 diagnose→explain→fix 三段全有(story_contribution §1.4)。

## 方法/定理细节
- **统一预算框架(§3)**:固定 policy πθ、任务分布、预算 K,四种花法——(a) Parallel Sampling:同一 harness 独立采 K 条轨迹,无 unit test 时靠 self-judge 选,有则 oracle 选;(b) Sequential Refinement:K 轮串行修正轨迹;(c) Harness Evolution:跨任务共享的 harness 迭代更新(meta agent 读经验库 Φ(C) 出下一版 harness),= AHE 去掉 explore agent 的 propose-refine 循环,m=1 对齐 rollout 预算;(d) Harness Scaling(它新提出):逐实例的 harness 修订,harness 版的 test-time scaling。
- **三个设定**:无 unit test(§4.2)、有 unit test(§4.3)、搜索/评测任务不相交(§4.4:45 train / 10 val / 34 test)。
- 实验:Terminal-Bench 2.1(TB 2.0 的 verified 修复版,修了 89 题中的 28 题,仍 89 题);Claude Opus 4.6、GPT-5.4、GPT-5.4 mini;K=5;每题 2 次独立 run 平均;初始 harness = AHE 的初始 harness(附录 A.1:仅一个 bash 工具,无 skill/middleware/memory)。
- **定性诊断(§5.1)**:meta agent 的改动"个个合理"(prompt 行为规则 → middleware 强制 → 工具层修正),但**大多是记住 fix 而非蒸馏策略**——存进 harness 的信息多半是能干的 agent 一条轨迹内自己就能重新发现的,省时间但不把失败变成功;难题核心不动,持久 prompt 越攒越长还有 context bloat。§5.2 两个候补解释:TB 分数已高、剩余失败是模型瓶颈;TB 对 harness 不敏感(bash+基础 prompt 已够)。

## 关键数字(注明出处)
- 无 unit test(Table 1,pass@1,三模型平均):初始 harness 直采 68.2;Parallel Sampling 72.3(最佳);Sequential Refinement 69.3;**Harness Evolution 67.4(低于直采)**;Harness Scaling 71.8。GPT-5.4 上 HE 从 75.3 掉到 69.7——自反馈引导的 harness 修订能主动伤害强模型。
- 有 unit test(Table 2,Opus+GPT-5.4 平均):pass@1 直采 72.9;PS 86.0(最佳);SR 84.3;HE 75.8(勉强高于直采);HS 82.6。pass@5:SR 91.8 > HS 89.3 > HE 86.2。关键句:若 harness 真变好应体现在 pass@1,实则收益只在可多选时兑现 → 收益主要来自"多试了几次"。
- 泛化(Table 3,45/10/34 不相交划分):HE 相对直采 **平均 +0.6**(Opus +1.2,GPT-5.4 +0.0)——与同题优化时的收益形成鲜明对比,判词:"encode task-specific shortcuts rather than genuinely better harness design principles"、"severe overfitting to the training tasks"。
- 附录 A.3 对 AHE explore agent 的点名批评:它从外部检索为该 benchmark 调好的 harness,"conflates reusable harness evolution with retrieval of solutions already fitted to the evaluation tasks",因此被禁用。

## 对我们论文的用法
- **T3 锚点行的引用源**:同预算 best-of-n 对照的必要性直接引它;同时用 2608.02636(程序性任务 skill 不可被采样替代)当盾,说明我们的宿主循环在 skill 敏感 benchmark 上有存在价值——这正是它 §5.2 自己号召的设定。
- **held-out 纪律的旁证**:它 Table 3 的 45/10/34 划分和"同题报数会高估"结论,支撑我们"一切数字在 held-out"的协议设计(刀②)。
- **"validation 信号不可靠"的弹药**:§4.2 结论"没有外部正确性信号时,agent 从自己轨迹里提不出可靠学习信号"→ 支撑我们 rerun-grounded 标签(k=8 真值)而非模型自评。
- **区别陈述(related work)**:它止于"进化收益可能是搜索假象+过拟合"的 benchmark 级诊断;我们往下钻一层:per-task 谁被修好谁被弄坏、事前能否预测、缺什么信息。它的 §5.1 "memorize fixes rather than distill strategies" 是我们 H1/H2 的定性前身,可引为动机。
- 防御位置:若审稿人拿它说"harness evolution 本来就没用,你研究它的破坏干嘛"——答:它自己说价值取决于 benchmark 的 harness 敏感度(§5.2),我们的 benchmark 按此标准选;且我们研究对象是"改动的可预测性",进化赚不赚钱不影响该问题成立。

## 提案陈述核对
| 提案说法 | 属实/有出入 | 实际与出处 |
|---|---|---|
| 把搜索预算拉平之后,harness 进化经常跑不赢简单多采样 | 属实 | Table 1:HE 67.4 < PS 72.3 甚至 < 直采 68.2;Table 2:HE pass@1 75.8 < PS 86.0;摘要原话 "does not consistently outperform simple test-time scaling methods" |
| harness 进化本身是迭代搜索,必须和同预算 test-time search 对比 | 属实 | 摘要 + §1:"harness evolution is itself an iterative search procedure... should therefore be compared with simple task-level search baselines under matched feedback and inference budgets" |
| 点名批评 AHE 的"训练集报数"协议漏洞 | 基本属实(细节注意) | "search 与最终评测同 benchmark"的协议批评点名 [Lee, Lin, Zhang 2026] 三家,Lin et al. 2026 即 AHE(2604.25850),AHE 在列;"任务重叠"那句单独点的是 Lee et al.(Meta-Harness)。对 AHE 最尖的单独批评在附录 A.3:explore agent 检索 benchmark 特化 harness、混淆进化与检索,故被禁用。写论文引用时说"AHE 被列入协议批评并被选为实测对象",别写成"专文批 AHE" |
| 是否在同一 benchmark(Terminal-Bench 2)上实测 | 属实(版本注意) | 实测于 Terminal-Bench **2.1**(TB 2.0 的 verified 修复版,89 题,修复 28 题);AHE 的原始 89 题 TB 同源。引用时写 TB 2.1 |
| validation 和 test 会背离(诊断,不给机制) | 基本属实(表述微调) | 它示范的是 search-set 收益 vs 不相交 test 的背离(Table 3:同题有收益、held-out 仅 +0.6),不是字面的 val/test 曲线背离(那是 2608.02636 的案例);"不给机制"大体成立——§5.1 有定性解释(memorize fixes、context bloat)但无 per-task 机制、无修复方案 |
| (entry_point §1.2)UW/Ai2、7 月 | 属实 | Ai2 + UW + Independent;2607.12227,v2 于 2026-08-27 |
