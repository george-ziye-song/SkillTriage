# RethinkingInternalization — arXiv:2606.04703
> Rethinking Continual Experience Internalization for Self-Evolving LLM Agents
> Jingwen Chen*, Wenkai Yang*, Shengda Fan, …, Yankai Lin（通讯）— 中国人民大学高瓴人工智能学院 + 北航 + 美团，2026-06-03 (v1)

## 一句话
经验内化（把 context 里的经验蒸进权重）在单轮看着很好，多轮迭代会渐进崩溃；沿"经验粒度 / 注入方式 / 蒸馏机制"三个维度拆解后给出稳定配方：principle 级经验 + step-wise 注入 + off-policy context-distillation，3 轮自进化内稳且升。

## 方法/实验设计细节
- **闭环形式化**：第 k 轮策略 πθ(k) 与环境交互产轨迹 → 摘要成经验池 E(k)（用 DeepSeek-V4 抽取；另设"Qwen 自产经验"更难设定）→ 同一模型带经验当 teacher，蒸出下一轮无经验 student πθ(k+1)。跑 3 轮内化迭代。评价不只看单轮增益，还看能否跨轮维持。
- **三个维度**：
  1. **Experience Granularity**：instance 级（保留轨迹细节）vs principle 级（抽象可复用策略/搜索原则/失败模式）。
  2. **Injection Pattern**：global（整条轨迹用固定经验上下文 [x;E]）vs step-wise（LLM selector R_φ 按当前交互历史逐步挑相关经验注入 teacher）。
  3. **Internalization Regime**：on-policy context-distillation（student 采轨迹，teacher 在 student 状态上给监督，reverse KL）vs off-policy（teacher 带经验从头生成轨迹 + rejection sampling 留成功轨迹，forward KL）。
- **实验设置**：student 为 Qwen3-4B-Instruct-2507 和 Qwen3-8B（关思考）；ReAct 式 agent，5 个工具（Search/Visit/Python/Scholar/File Parser），Tmax=100 步，32k 上下文。训练语料 15K 例（WebWalkerQA-silver/DeepDive/WebShaper/WebDancer/SailorFog-QA 五个 web-QA 集）。verl 实现，lr 1e-5，batch 128，5 epochs，8×A800。评测：WebWalkerQA（域内）、GAIA-Text-103、BrowseComp-ZH（域外）。
- 关键测量设计：每轮同时报 **internalized（裸模型）** 和 **in-context（喂经验池）** 两种推理——后者度量"经验使用能力"是否被训丢，这是下一轮 teacher 能否成立的前提。

## 关键数字
- 崩溃现象（Fig 1）：迭代 on-policy 蒸馏下三个 benchmark 逐轮下滑；4B 基线 16.6/13.6/4.5（WebWalkerQA/GAIA/BC-ZH）。
- **粒度证据（§5 路由问题的核心数据）**：instance 级条目 74.4% 含具体 URL/域名、57.3% 含具体数字、93.9% 含 query/实体特异字符串，仅 3.7% 含可复用策略性陈述；principle 级 84.0% 含策略性陈述。instance 级第 1 轮有增益、随后跌破基线；principle 级可持续。
- **注入方式**：单轮 step-wise 全面胜 global（Qwen 自产经验：WebWalkerQA 23.2→31.2，GAIA 16.8→22.7，BC-ZH 4.5→5.2）；第 3 轮模型 **premature-answer 率（不发任何 tool_call 直接给 <answer>）global 63.82% vs step-wise 0%**。机制：global 把终局阶段才有用的经验太早暴露，teacher 分布被推向提前作答；global 还会把"用经验的能力"本身训丢（如 Qwen-global-off-policy 的 in-context 分从 19.9 掉到 9.0），下一轮 teacher 随之失效。
- **蒸馏机制**：on-policy 是反应式监督——前缀由无经验 student 生成，teacher 只能在已跑偏的状态上做局部纠正；一次 on-policy 权重更新后 student 轨迹膨胀到平均 **21.9 个 assistant turns（base 2.5、teacher 4.5）**，交互成本暴涨。off-policy 由带经验 teacher 从头生成+rejection sampling，监督连贯且轨迹短。
- 三轮走势对照（4B，DeepSeek 经验，internalized）：step-wise+off-policy 30.6→30.7→33.1（WebWalkerQA）/ 29.8→30.1→33.3（GAIA）持续升；step-wise+on-policy 35.0→32.4→31.5 逐轮降；global+off-policy 25.9→31.0→12.8 第三轮崩。8B 同型（off-policy 32.9→34.6 vs on-policy 33.9→32.2）。
- 最终配方（principle + step-wise + off-policy）同时保住裸性能和 in-context 增益，模型能继续当下一轮 teacher。

## 与本项目的关系
- **第二篇"经验选择性内化"的地基文献**。提案 §5 路由维度表的直接证据源：
  - "通用性"维度 ⇐ principle 84.0% vs instance 3.7% 策略性陈述 + instance 74.4% URL——什么能安全内化的第一条硬证据：**能内化的是 principle，instance 内化=把轨迹特异细节焊进权重，换分布就翻车**。
  - "干扰成本"维度 ⇐ 经验使用能力被训丢（global 注入下 in-context 增益逐轮消失）：内化这个 edit 的破坏面不止任务分数，还包括"继续使用经验这项元能力"。
  - premature-answer 63.82% ⇐ 一个具体的、可命名的 regression 模式：内化改坏的不是知识而是行为分布（提前终止）。
- **与 2.1 的合体点**：内化=对权重的一次 edit，本文展示其破坏同样是延迟暴露的（第 1 轮涨、第 3 轮崩）——单轮 gate 抓不住，正是"总分/单轮验证掩盖破坏"在权重层的版本；提案"先在 skill 层造破坏面预测机器，再搬到权重层做内化门控"的叙事由此接上。
- 方法论可抄：三维度分解（表示×注入×分布）+ 每轮同报 internalized/in-context 双指标，是第二篇实验设计的模板；限制部分自认没扫经验池大小/selector 质量/过滤标准——正好是路由（哪条经验进权重）的留白。
- 注意其经验抽取沿用 TF-GRPO（Cai et al. 2025）：两篇构成"同一经验流，context 用法 vs 权重用法"的天然对照。

## 提案陈述核对
| 提案陈述 | 论文证据 | 判定 |
|---|---|---|
| 人大，6 月 3 日 | 人大高瓴 AI 学院（+北航、美团）；arXiv v1 2026-06-03 | ✅ |
| on-policy 蒸馏=在学生烂状态上反应式监督→轨迹膨胀 2.5→21.9 轮 | "supervision is fundamentally reactive…local corrections on flawed states"；Table 3：avg assistant turns base 2.5 / teacher 4.5 / 一次 on-policy 更新后的 student 21.9 | ✅ |
| global injection→63.8% 不调工具提前作答 | Table 2：第三轮模型 premature-answer 率 global 63.82% vs step-wise 0%（无任何前置 tool_call 直接 <answer>） | ✅ |
| 经验使用能力本身被训丢 | Fig 6/7/8：global 注入下模型 in-context 用经验的增益逐轮退化（19.9→9.0 等），无法再当 teacher；step-wise 可保留 | ✅（限定：这是 global 注入的病，step-wise 配方下能保住） |
| 稳定配方=principle 级+逐步注入+off-policy（3 轮内稳） | 最终配置 principle + step-wise + off-policy，3 轮迭代稳且升（30.6→33.1 / 29.8→33.3）；实验只跑到 3 轮，更多轮未验证 | ✅ |
| principle 级 84% 含策略性陈述、instance 级 74.4% 含具体 URL | 原文 84.0% / 74.4%（另 57.3% 具体数字、93.9% query/实体特异字符串；instance 仅 3.7% 策略性陈述） | ✅ |
| 全套实验 8×A800 完成 | 训练明确写 8×NVIDIA A800（verl，lr 1e-5，bs 128，5 epochs）；推理硬件未单独说明 | ✅（训练硬件确证；"全套"是合理概括） |
