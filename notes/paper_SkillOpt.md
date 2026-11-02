# SkillOpt — arXiv:2605.23904

> 实际标题：SkillOpt: Executive Strategy for Self-Evolving Agent Skills（v2, 2026-05-25）
> 作者机构：Microsoft（Yifan Yang、Qi Dai、Bei Liu、Chong Luo 等）+ 上海交大（Ziyang Gong、Xue Yang）+ 同济（Weiquan Huang）+ 复旦（Ziwei Zhou、Zisu Huang）。
> Corresponding：Yifan Yang（microsoft.com）、Xue Yang（sjtu）。Chong Luo 是末位（资深）作者。
> 代码：aka.ms/SkillOpt → github.com/microsoft/SkillOpt，MIT。

## 一句话

把单个 skill 文档当成冻结 agent 的"可训练外部参数"，用一个 optimizer 模型把打分后的 rollouts 转成有预算限制的 add/delete/replace edits，只有在 held-out selection split 上分数**严格上升**才接受——即"像训神经网络一样训 markdown"。

## 与本项目的关系（宿主循环，不是对手）

- 我们不比它强、不改它的目标；它的进化循环是我们的**仪器/宿主**：让它持续产生真实 edits（accepted + rejected 候选），我们在每个 edit 落地前截获、做破坏预测实验。
- 它对我们最有用的三个性质：(1) gate 只看 selection **总分**、从不知道弄坏了哪道题——正是我们 method 的对照面；(2) 它自带 rejected-edit buffer / edit 落盘 / per-task 判分，观测基建现成；(3) 官方就用过 Qwen 当 executor，换全 Qwen 有出处可引。
- 注意区分：它的 rejected-edit buffer 记的是"哪些改动被 gate 拒了、掉了多少总分"，喂回 optimizer 避免重蹈——**不是** dependency 信息，也不做任何事前 per-task 预测。我们的 dependency index / impact predictor 在它体系里不存在。

## 循环机制细节（rollout → reflection → optimizer 提 edit → validation gate）

数据三切（§3.1，式 2-3）：Dtrain 滚 rollout 攒证据，Dsel 只做 gate 裁决，Dtest 锁死到最终报数。默认 split 比例 2:1:7（Appendix C；Table 2a 的 train-size 消融用 4:1:5）。

一个 step 的六个阶段（§3.2-3.5 + Algorithm 1 + Appendix C.2 的 prompt 原文）：
1. **Rollout（forward）**：冻结 target model 带当前 skill 跑一个 rollout batch（默认 40），记录轨迹/工具调用/verifier 反馈；支持 accumulation（多 batch 分别反思再合并成一次 update）。
2. **Reflection（backward）**：optimizer 模型把轨迹分成 failure / success 两组，各切成 minibatch（默认 8）分别分析；failure minibatch 提纠错 edits，success minibatch 提保留性 edits。每次返回结构化 JSON edits（op ∈ append / insert_after / replace / delete）。
3. **Aggregate**：层级合并——先 failure 内部合并、success 内部合并，再 failure 优先的最终合并；去重、解冲突、丢 task-specific 提议；每条 merged edit 带 support_count。
4. **Select（textual learning rate）**：optimizer 按预期效用给 merged 池排序，clip 到 top-Lt。Lt 就是"学习率"：默认 Lt=4、cosine 衰减、floor 2；可选 constant / linear / autonomous（§3.4，默认超参见 §4"Default optimizer hyperparameters"）。
5. **Update**：把选中 edits 应用到 skill 得 candidate；patch 模式为局部原子操作，rewrite 模式为建议条件下整篇重写。step 级 edits **不得触碰** SLOW_UPDATE 保护区。
6. **Validation gate（精确规则）**：candidate 在 Dsel 上用同一冻结 target + harness 评测；**cand_score > current_score 才接受（严格大于，打平即拒）**；若同时 > best_score 则成为新 best_skill.md。skill 按 hash 缓存 selection 分数，重复候选不重评（Algorithm 1 L14-19）。

**Rejected-edit buffer（§3.5）**：epoch 内局部 buffer，记录观察到的 failure patterns + 被拒 steps 的 edits 和造成的掉分；同 epoch 后续 reflection 调用都能读到，让 optimizer 不重复失败改动、聚焦未解决的失败。零部署开销。

**Epoch 级 slow/meta update（§3.6）**：epoch 结束，用上一 epoch 与当前 epoch 的 skill 对同一批训练题（默认 20 道）各跑一遍，分成 improvements / regressions / persistent failures / stable successes 四类；optimizer 写一段纵向 guidance 进 skill 的保护区（SLOW_UPDATE_START/END 标记，step 级 edits 只读），**该候选仍需过同一 gate**。meta skill 是 optimizer 侧记忆（哪类 edits 有效/被拒/失败持续），只进未来 optimizer prompt，不随部署产物发布。注意：slow update 的四分类是这套系统里唯一接近"per-task regression 意识"的地方——但它只用于写 guidance，不做预测、不定向验证。

**部署**：产物是单个 best_skill.md（约 300–2,000 tokens），推理期零 optimizer 调用（abstract、§4.4）。

**Optimizer 状态（Algorithm 1）**：五元组——当前 skill scur、best 验证过的 skill sbest、selection 分数缓存 C（按 skill hash，重复候选不重评）、epoch 内 rejected-step buffer B、optimizer 侧 meta skill mmeta。每 epoch 开始 B 清空。

**Optimizer prompt contracts（Appendix C.2，全文给出，可直接复用格式）**：
- `analyst_error.md` / `analyst_success.md`：读整个 minibatch 的轨迹 + 当前 skill，找**跨轨迹共性**模式（明令禁止 task-specific 硬编码），输出 JSON：`{batch_size, failure_summary/success_patterns, patch:{reasoning, edits:[{op, target, content}]}}`，且被告知预算 L、禁碰 SLOW_UPDATE 保护区。
- `merge_failure/success/final.md`：去重、解冲突、估 support_count；final merge 规则"failure 优先于 success"。
- `ranking.md`：按 systematic impact > complementarity > generality > actionability 排序，输出 selected_indices。
- `slow_update.md`：读两代 skill + 同 20 题的四分类对比 + 上一轮 guidance，要求"先反思上轮 guidance 哪些有效/失效"再重写——优先级明写 (1) preventing regressions。
- `meta_skill.md`：写给"未来的 optimizer"而非 target 的编辑经验。
- 对我们的价值：我们 PredictionElicitor 的 manifest prompt 可以镜像这套 JSON contract 风格；slow_update 的四分类词汇（improved/regressed/persistent_fail/stable_success）可直接沿用为标签词。

**Harness 细节（§4 "Harnesses"）**：direct chat 把 skill 前置进 system prompt 单次调用；Codex/Claude Code 模式把 skill 渲染成 per-task `SKILL.md` 放进工作区、回读 compact 执行 trace（如 codex_trace_summary.txt）进 reflection 上下文——optimizer 学的是"agent 实际做了什么"而非只有最终答案。三种模式消费同一 best_skill.md 格式（跨 harness transfer 的前提）。

## 关键数字（注明出处）

- **主表（Table 1）**：52/52 (model × benchmark × harness) 格全部最优或并列（§4.1）。GPT-5.5 direct chat：SearchQA 77.7→87.3 (+9.6)、SpreadsheetBench 41.8→80.7 (+38.9)、OfficeQA 33.1→72.1 (+39.0)、DocVQA 78.8→91.2 (+12.4)、LiveMath 37.6→66.9 (+29.3)、ALFWorld 83.6→95.5 (+11.9)；六项平均 58.8→82.3，**+23.5**；逐格取六法最强的 oracle baseline 76.9，SkillOpt 仍 **+5.4**（§4.1 "Headline numbers"）。
- 七个 target（GPT-5.5/5.4/5.4-mini/5.4-nano/5.2、Qwen3.5-4B、Qwen3.6-35B-A3B）平均每模型 **+17.6**（§4.1）。
- **Qwen 行（Table 1）**：Qwen3.5-4B no-skill→SkillOpt：LiveMath 22.4→52.0、ALFWorld 30.6→81.3、SpreadsheetBench 9.3→23.9；Qwen3.6-35B-A3B：LiveMath 31.2→41.6、ALFWorld 59.7→82.1。小模型上效应存在且很大——我们全 Qwen 复现的可行性依据。
- **Harness（Table 1）**：GPT-5.5 在 Codex 平均 +24.8（比 EvoSkill +14.0）、Claude Code +19.1（比 EvoSkill +3.2）；ALFWorld 两格空缺（需持久具身交互）。
- **消融（Table 3，GPT-5.5 双角色，SearchQA/SSB/LiveMath）**：默认 87.1/77.5/61.3；去 rejected buffer 掉 **1.6/4.6/2.4**；without-lr（不限编辑量）84.6/75.7/57.3 即掉 **2.5/1.8/4.0**，dynamic-lr 掉 1.3/5.7/7.3；去 meta skill 掉 2.0/1.8/3.2；meta+slow 全去 SSB 77.5→55.0 掉 **22.5**（正文 §4.2）。
- **超参稳健性（Table 2）**：batch/minibatch/schedule 都平坦；LR scheduler 一栏 constant 87.3/80.7/62.1 略高于默认 cosine 87.1/77.5/61.3——**Table 1 的 80.7 headline 与 constant 行一致**，而默认叙述是 cosine，引用时留意。
- **Figure 3**：SpreadsheetBench/SearchQA/LiveMath 逐 epoch checkpoint 画 train rollout / selection best / unseen test 三条曲线，正文结论"validation checkpoints track held-out test performance"——即提案说的"验证分和 held-out 分同步上升"的图。
- **Transfer（Table 4）**：跨模型（GPT-5.4→mini/nano）四行全正；跨 harness SSB Codex→Claude Code **+59.7**（22.1→81.8，超过 in-domain 80.4）；跨 benchmark OlympiadBench→Omni-MATH +3.7/+1.8/+1.3。
- **Optimizer 强度（Table 5）**：target-matched optimizer（自己改自己）保住强 optimizer 收益的 **56–74%**（§4.3 正文；四格：SSB/SearchQA × GPT-5.4-mini/nano）。
- **成本（Table 6）**：训练 tokens 20.8M（OfficeQA）–213.8M（SearchQA）；每分单价 SSB **0.6M**、OfficeQA 1.1M、LiveMath 3.6M、ALFWorld 15.9M、SearchQA **37.9M**、DocVQA 46.4M；accepted edits 仅 **1–4 个**（LiveMath +29.3 来自单个 accepted edit）；final skill 379–1,995 tokens。
- **默认超参（§4）**：4 epochs、rollout batch 40、reflection minibatch 8（16 analyst workers、merge batch 8）、Lt=4 cosine floor 2、slow update 20 题/epoch、patch 模式、gate 严格大于。LiveMath 训练池 35 题；ALFWorld "39 训练 / 140 selection / 134 test"（注意：repo 的 split manifest 是 39/18/134，selection 数与论文文字不一致，见 repo 笔记）。

**定性案例（§4.5，理解"什么样的 edit 会造依赖"的直觉材料）**：
- ALFWorld（GPT-5.4-nano student / GPT-5.5 teacher）：初始 skill 是泛化的"搜索-拾取-变换-放置"计划；accepted edits 逐步加入精确对象名匹配（mug≠cup≠pan）、visited-location 记忆、destination 记忆、pick-two 进度锁、直接完成规则——skill 从通用策略进化成带状态机语义的执行策略，49.3→74.6。
- SpreadsheetBench（GPT-5.5 双角色）：初始"用 Python 库、保护无关内容"；edits 加入先检查真实 workbook 结构、跨 sheet 定位 header/target range、键与类型归一化、"公式类 prompt 也要写**已求值的静态值**"、填满完整目标区间、重开文件核查边界行——40.4→78.9。
- 启示：这些规则彼此纠缠（如"写静态值"与"保留格式"的作用范围重叠），一条 rule 的 replace/delete 天然可能破坏依赖它的通过题——正是我们 true regression 的预期来源；SSB 的 skill 最长（1,995 tokens）、规则最多，与"SSB 上 regression 最可能出现"的选型判断一致。

**Limitations（Appendix B，自认的）**：依赖可自动判分的任务（开放域要更强的验证信号）；训练期 rollout + optimizer 成本要靠复用摊销；单 skill 设计不覆盖高度异质域；skill 可能编码训练分布的启发式，跨域部署前必须 held-out 评测——最后一条等于承认了"改动的跨分布效应未知"，可在 related work 里引作动机。

## 对工程计划的可操作启示

1. **true regression 供给有保障**：accepted edits 少（1–4）但 candidate edits 多（每步都产生、大多被拒），我们截 rejected 候选 + 关 gate（代码支持 use_gate=false 强制接受）就能把 edit 流量做大——engineering_plan 1.2 "对同一库状态批量采候选" 与官方机制天然兼容。
2. **slow update 的四分类（improved/regressed/persistent_fail/stable_success）是现成的 per-task flip 记录逻辑**，但 k=1、只在 20 道训练题上、只喂给 guidance——把它扩成 held-out k=8 就是我们的 M4/M5，可在论文里写成"把 SkillOpt 自己 epoch 级才有的 regression 意识提前到每个 edit、并给统计效力"。
3. gate 只看总分 + 严格大于：总分噪声决定了 gate 的假接受/假拒绝率（我们 2.2 审计线的对象）；selection split 很小（LiveMath 17 题、SSB 40 题），一题就是 2.5–6 分——H0 噪声论证的现实依据。
4. Qwen3.5-4B 在 LiveMath no-skill 22.4（Table 1）> engineering_plan 6.1 担心的 15% 红线，4B 起步可行；ALFWorld 上 4B 提升最大（+50.7），备选场也安全。
5. 引用口径：+23.5 是 GPT-5.5 direct chat 专属数字，写论文时别当"平均每模型"用（那是 +17.6）。
6. 复现成本主项是 rollout 与 selection 评测（Table 6 的 tokens 大头），LiveMath 单轮 MCQ 最便宜——与 Phase 0 选 LiveMath 一致。
7. 命名对照：论文对外叫 SkillOpt，代码内部循环叫 ReflACT（trainer/类名/注释里都是），读源码时按此映射。
8. 论文全程只报单次 run 的分数、无方差/多 seed（Table 1-6 均无误差条）；selection 集小 + 单 run 正是我们 H0/2.2 statistical gate 审计要打的点，且不需要额外证据——它自己的表格就是材料。

## 提案陈述核对

| 提案说法 | 判定 | 实际与出处 |
|---|---|---|
| 模型全冻结、只优化 skill 文档；52 格全最优或并列；平均 +23.5 | 属实（+23.5 口径需注意） | 冻结见 §3.1/abstract；52/52 见 §4.1；+23.5 特指 GPT-5.5 direct chat 六项平均（58.8→82.3），七模型平均是 +17.6（§4.1） |
| 微软+上交/同济/复旦，Chong Luo 组 | 基本属实 | 四机构属实（作者页）；Chong Luo 是末位资深作者（Microsoft），但 corresponding 是 Yifan Yang（MSFT）与 Xue Yang（SJTU） |
| 官方 executor 用过 Qwen3.5-4B 和 Qwen3.6-35B-A3B；optimizer 是 GPT-5.5；单 benchmark 烧 20M–214M tokens | 属实 | Table 1 两个 Qwen target 行；默认 optimizer GPT-5.5（Table 5 "strong optimizer"、Table 6 "GPT-5.5/GPT-5.5 student/teacher"）；Table 6 训练 tokens 20.8M–213.8M |
| learning rate=每步最多改几条（cosine 衰减） | 属实 | §3.4 edit budget Lt；默认 Lt=4 cosine decay floor 2（§4 defaults）；补充：Table 2e 显示 constant 略优 |
| validation gate=selection 分严格上升才接受 | 属实 | §4.2 "strictly greater…ties are rejected"；Algorithm 1 L20；repo gate.py `cand_score > current_score` |
| rejected-edit buffer（记失败改动、用于提案去重） | 属实（措辞微调） | §3.5：记 rejected edits + 掉分 + failure patterns，epoch-local，喂回后续 reflection"避免重复失败 edits"——去重是效果之一，本质是负反馈 |
| 慢更新保护区 | 属实 | §3.6 + C.3：SLOW_UPDATE_START/END 保护区，step 级 edits 禁改，slow update 候选仍过 gate |
| 消融：不限编辑量掉 4–8 点 | 有出入 | Table 3：without-lr 掉 2.5/1.8/4.0（SearchQA/SSB/LiveMath）；dynamic-lr 掉 1.3/5.7/7.3。"4–8"两组均对不上，最接近 dynamic-lr 的 SSB/LiveMath 两格（5.7/7.3） |
| 去 buffer 掉 1.6–4.6 点 | 属实 | Table 3 + §4.2 正文 "1.6, 4.6, 2.4" |
| 去慢更新在 SpreadsheetBench 掉 22.5 | 属实（指 meta+slow 全去） | Table 3：without meta skill and slow update 77.5→55.0（−22.5）；只去 meta skill 是 −1.8 |
| train/selection/test 三切；有"验证分和 held-out 分逐 epoch 同步上升"的图 | 属实 | §3.1 式 2-3；Appendix C 默认 2:1:7、seed 42；Figure 3 三曲线 |
| 收益 SSB +38.9、OfficeQA +39.0、LiveMath +29.3、SearchQA +9.6 | 属实 | Table 1 GPT-5.5 direct chat 行 |
| 每分单价 SSB 0.6M token、SearchQA 37.9M token | 属实 | Table 6 Cost/pt 列 |
| 六对手对照（人写/一次生成/Trace2Skill/TextGrad/GEPA/EvoSkill），比逐格取最强的 oracle 还赢 5.4 | 属实（附条件） | §4.1：oracle 76.9 vs 82.3（GPT-5.5 direct chat）；EvoSkill 只在 Codex/Claude Code harness 下测，direct chat 的对手是前五个 |
| optimizer 换成目标模型自己，保住 56%–74% 收益 | 属实 | Table 5 + §4.3 "recovers 56–74% of the strong-optimizer gain across the four cells" |
| 部署时零 optimizer 调用，产物是几百到 2000 token 的 markdown | 属实 | abstract "zero inference-time model calls"；§1 约 300–2,000 tokens；Table 6 final 379–1,995 tokens |
| （entry_point 0.1 说法）"官方代码公开（aka.ms/SkillOpt）" | 属实 | 论文首页 Code 链接；repo 实为 github.com/microsoft/SkillOpt |
