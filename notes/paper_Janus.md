# Janus — arXiv:2606.31121
> The Past Is Prologue: A Plug-in Controller for Selective Updates in Sequentially Evolving LLM Memory。Zihan Chen, Songwei Dong, Chengshuai Shi, Peng Wang, Song Wang, Cong Shen, Jundong Li；University of Virginia + Princeton + UCF。v1, 2026-06-30。

## 一句话
给序列式 memory 进化加一个即插即用的部署控制器：候选 memory 更新生效前，（在触发条件满足时）让新旧两份 memory 在一个约 25 题的紧凑评测集上真跑对比，分高者部署——二元 accept/rollback，不改动底层 updater 的更新规则。

## 它的 gate/验证/回滚机制
两个部件回答"何时比"和"拿什么比"：
1. **Memory Momentum Trigger（MMT），决定何时比**：把每次候选更新表示为 embedding 差向量 z_t = φ(M̂_t) − φ(M_{t−1})，维护 EMA 动量 m_t = βm_{t−1} + (1−β)z_t（β=0.9）；当 cos(z_t, m_{t−1}) < τ（默认 τ=0，即更新方向明显偏离近期轨迹）才触发对比；**未触发则直接接受候选，不做任何评测**。
2. **Hybrid 评测集，决定拿什么比**：coverage 集（对已见任务 embedding 聚类取代表，12 题）+ boundary 集（历史上新旧 memory 曾让 correctness 翻转的"memory 敏感"题，8 题）+ fresh 集（上次触发以来新遇到的题抽 5 题）。触发时用同一 LLM 分别带旧/新 memory 跑这约 25 题，M_t = argmax Performance(M; E_t)。
3. 部署是二选一：接受 M̂_t，或"rollback"保留 M_{t−1}。注意这里的 rollback 是零成本的——候选尚未生效，属于 pre-deployment 选择，不是 EvoUndo 那种事后状态撤销。
4. boundary 集的构造用了 flip 思想：每次对比后把 correctness 翻转的题收进 boundary，下次对比优先覆盖 memory 敏感区（与 AgentDevel 的 flip-centered 一脉相通，但用途是选评测题，不是当 gate 证据）。

## 关键数字
- 6 数据集（MATH500 / GPQA Diamond / MMLU-Pro Eng+Phy / HumanEval / APIBench-HF）× 2 LLM（Qwen3-8B, DeepSeek-V4-Flash）× 2 base updater（DC-RS, ExpeL）：平均 **+2.7 ~ +4.6pp**。如 DC-RS+Janus 在 Qwen3-8B 上 79.5→83.2。
- 触发率因数据集差异极大：GPQA 约 72%，HumanEval 仅 12–20%。同触发预算下胜 Random/Periodic 策略；GPQA 上 DC-RS+Janus（81.5）甚至超过每步都比的 Always（80.0）。
- 评测集消融：去 fresh 集掉得最狠（对比会变 stale、自我强化）；K=20 优于 K=50（评测集不是越大越好）。
- 案例：候选把整个 cheatsheet 改写向最近任务 → 支撑集分 58.3→25.0，rollback；引入 CLIP 图像分类新模式 → 53.3→86.7，accept。数学上正确但过窄的规则（"三连续整数积必被 6 整除"）也会因支撑集分下降被拒——gate 判的是全局效用，不是局部正确性。
- 动机图（Figure 1）：GPQA 上两种 updater 的中间 memory 快照 test 准确率非单调——与我们引的"进化曲线非单调"现象同源。

## 与我们的差异（为什么它是 detect 不是 predict）
- 裁决信号是**执行**：新旧 memory 在评测集上真跑、比实测分——它从不预测"这次更新会弄坏哪些题"，而是花约 25 次 rollout 去"测出"净效果。
- 粒度是整包 memory 的 A/B 对比：输出一个标量比较 + 二元决定，不产出 per-task 破坏名单（boundary flips 是事后副产品，用于下轮选题，不是预测对象）。
- MMT 是全文最接近"事前信号"的部件：用 embedding 偏移量预判"这次更新值不值得花验证预算"，可视作 update 级 anomaly score——但它预测的是**要不要验**，不是**会破坏什么**；且未触发的更新完全裸奔直接部署，破坏若发生在未触发轮次无任何防线（HumanEval 上 80%+ 的更新不经任何检查）。
- 作用对象是 memory 条目流（DC-RS cheatsheet / ExpeL insights），单步 QA/代码数据集，非长程 agent harness/skill；但"更新生效前小评测集比新旧"这一 gate 形态与 skill 进化的 validation gate 同构，放 §1.2 detect 行成立。

## 提案陈述核对
| 提案陈述 | 核对结果 |
|---|---|
| memory 更新前在小评测集上比新旧 | 基本属实但需限定：**仅当 MMT 触发时**才比（触发率 12%–72% 因数据集而异），未触发的更新直接部署、零验证；小评测集约 25 题（12 coverage + 8 boundary + 5 fresh） |
| 二元接受/拒绝 | 属实：M_t ∈ {M_{t−1}, M̂_t}，accept 或保留旧 memory |
