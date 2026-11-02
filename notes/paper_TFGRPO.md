# TF-GRPO — arXiv:2510.08191
> Training-Free Group Relative Policy Optimization
> Youtu-Agent Team（腾讯优图实验室，含复旦/厦大合作者；通讯 Ke Li），2025-10-09 (v1)

## 一句话
把 GRPO 的"组内相对优势"从参数空间搬到上下文空间：模型参数全程冻结，用 LLM 对每组 rollouts 做组内对比、提炼自然语言的 semantic advantage，迭代更新一个外部 experience library 当 token prior——$18 成本在 AIME 上打赢上万美元 RL 训练出的 32B 模型。

## 方法/实验设计细节
- **流程完全镜像 vanilla GRPO**：每个 query 采 G 个 rollouts（数学 G=5、web G=3），reward model 打分。区别在优势的形态：
  - 不算数值优势 (r−mean)/std，而是先对每条 rollout 单独做结构化摘要；
  - 只对"组内既有赢家又有输家"的组提取经验（对应 GRPO 里 std=0 则优势为 0 的逻辑）；
  - 同一个 LLM 对照当前 experience library E，分析组内成败原因，抽出一条简洁自然语言经验 A_text——这就是 semantic advantage，功能上对应 GRPO 的数值优势。
- **"参数更新"→ 库更新**：汇总当前 batch 的所有 A_text，LLM 生成一串操作作用在 E 上：
  - Add / Delete / Modify / Keep（group advantage 阶段）；optimization 阶段另有 merge 去重；
  - 每条经验限 ≤32 词，要求写"策略性思考模式"而非具体计算，须注明适用场景与问题特征；
  - E 初始为空；学成后作为上下文注入 API 调用 πθ(o|q,E)，冻结基座模型天然充当 KL 约束（防漂移）。
- **多 epoch 学习**：3 epochs（每 epoch 一个 batch，共 3 步）；学习期温度 0.7，评测温度 0.3。
- **训练数据极少**：数学从 DAPO-Math-17K 抽 100 题（DAPO-100）；web 从 AFM 数据集抽 100 条（AFM-100）。
- **消融四件套**：直接让模型生成同量经验（不经学习）、去掉 ground truth（纯组内多数投票+自评）、去掉组计算（G=1）、换小模型基座。
- 附录案例：几何题里经验 [29] 修方向歧义、[37] 给单变量参数化、[1] 加根的有界性过滤、[7] 强制全约束验证——展示经验条目如何逐步修正裸 ReAct 的系统性错误。

## 关键数字
- DeepSeek-V3.1-Terminus + ReAct + Code Interpreter：AIME24 80.0→82.7（+2.7）、AIME25 67.9→73.3（+5.4）；成本≈$18（38M 输入 + 6.6M 输出 tokens，6 小时，零梯度）。不带工具：68.6→72.6 / 52.9→54.0（≈$8）。
- 对比参数 RL：ZeroTIR/SimpleTIR ≈$20,000、ReTool/AFM ≈$10,000（Qwen2.5-32B，数千样本），AIME24 最高 67.0——全被 $18 的 TF-GRPO+冻结 671B 超过。训练成本降两个数量级以上。
- WebWalkerQA：pass@1 63.2→67.8（+4.6）。
- 消融（AIME24/25）：直接生成经验 79.8/67.3（不升反降）；无 ground truth 80.7/68.9（仍有效，靠隐式多数投票）；无组计算 G=1 80.4/69.3；完整版 82.7/73.3——**组内相对比较是必要件**。
- 跨域迁移：ReTool（数学特训）在 WebWalker 掉到 18.3（远低于不训的 31.9）；TF-GRPO 换插经验库即可两域同时领先（82.7/73.3/67.8）。
- 小模型有效但有下限：Qwen3-32B +4.4/+5.9、Qwen2.5-72B +1.4/+1.8；**QwQ-32B 在 web 任务 25.5 < 自家 ReAct 基线 27.5**——基座能力是经验优化生效的前提。
- 学习动态：3 步内训练集 Mean@5 与 OOD Mean@32 同步上升，平均工具调用次数下降（学会少用/精用工具）。
- 推理成本：每题约 60K 输入/8K 输出 tokens，cache-hit 计价约 $0.02/题（专用 32B 集群约 $0.005/题，但需常驻 GPU）。

## 与本项目的关系
- 提案 §1.1 editor 盘点表的一行：它的 editor 是"经验库更新器"，读组内 rollouts 相对优势、产出知识库条目 CRUD——核对无误，是"editor 是全领域通用零件"论断的 training-free 端点样本。
- 它的接受逻辑只有"组内相对优势→改库"，**没有任何 per-task regression 追踪**：一条新经验入库会不会弄坏原本做对的题，系统不知道也不测——正好落在提案 §2.1 对比表"GEPA/ACE/TF-GRPO：不知道弄坏哪道、无事前预测"那一行。
- QwQ-32B 负增益、"直接生成经验"负增益，是"经验注入这种 edit 本身能造成破坏"的现成证据，可引作 blindness 现象的旁证。
- 与组内学长赛道的关系（提案 §2.1 风险段）：group 采样 + memory 的方法位已被这篇占了近似位置——测量赛道（本项目）与它不相撞，反而可把它当测量对象。
- 彩蛋：RethinkingInternalization (2606.04703) 的经验抽取协议直接沿用本篇（引 Cai et al. 2025），两篇天然构成"同一类经验，放 context（本篇）vs 蒸进权重（2606.04703）"的对照，正是提案 §5 路由问题的两极。

## 提案陈述核对
| 提案陈述 | 论文证据 | 判定 |
|---|---|---|
| training-free | 参数零更新，πθ 冻结，只维护外部 experience library E 作 token prior | ✅ |
| 组内 rollouts 相对优势→知识库条目更新 | 组内（G=5/3）rollouts 对比提炼 semantic advantage（自然语言形态，刻意类比 GRPO 数值优势），再由 LLM 以 Add/Delete/Modify/Keep（另有 merge）操作更新库 | ✅（补充：仅在组内有输赢分化时才提取） |
