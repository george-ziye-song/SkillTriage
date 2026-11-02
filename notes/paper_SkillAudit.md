# SkillAudit — arXiv:2606.14239

> 实际标题:SkillAudit: Ground-Truth-Free Skill Evolution via Paired Trajectory Auditing
> 作者:Haowen Gao, Haoran Chen, Can Wang, Shasha Guo, Liang Pang(通讯), Zhaoyang Liu, Huawei Shen, Xueqi Cheng
> 机构:中科院计算所 AI 安全全国重点实验室 + 国科大 + 阿里通义实验室
> 日期:arXiv v1, 2026-06-12

## 一句话

研究"没有任何 ground-truth 反馈(无 hidden test、无参考答案、无 held-out 分数、无环境 reward)时 skill 怎么进化":核心机制 **paired trajectory auditing**——同一任务在相同条件下跑两遍(带 skill 得 τw、不带 skill 得 τwo),用两条轨迹的行为分歧当唯一优化信号,12 个 LLM 评估器(PACE)把分歧定位到 skill 文档的具体段落,三向裁决 helped/hurt/inert 决定 commit/rollback/defer;在 SkillsBench 89 个容器化任务上把平均 reward 从静态专家 skill 的 56.7% 提到 73.9%。

## 与本项目的关系

- **它不研究我们的问题**(edit 的跨任务破坏预测),它研究 GT-free 进化;我们只借它的**测量协议**:paired execution 是"某任务是否真依赖某 skill"的因果判定的标准做法,正是 engineering_plan 1.1 要做的反事实消融(校准 dependency index 的两种"用到"判定:注入即算 vs 轨迹引用才算)。借用时引它即可,协议出处干净。
- 按 entry_point §1.2 的五动词分类,它属于 **detect**(单任务内、with/without 的因果检测),同样**没有事前预测组件**——不与我们的 predict 格子冲突,反而是又一家旁证。
- 两个概念邻居值得在 related work 里点一句:它的 protected hints("删了会回退的段落")是**任务内、段落级**的依赖保护;我们的 dependency index 是**跨任务、skill 级**的依赖倒排——同一直觉的不同轴。它的 skill-hurt veto 也再次证明"skill 可以净有害"(3 个任务带 skill 0.0 / 不带 1.0),支撑我们"regression 真实存在且值得抓"的动机。

## 方法细节(paired auditing 的精确操作步骤)

**设定(§2)**:输入只有任务描述 T、workspace W、初始 skill S0;模型冻结;R(τ) 不可观测(Cgtf 约束禁止一切 GT 代理)。skill = 结构化多文件指令包(Anthropic Agent Skills 风格),注入 context 使用。

**一次性 setup(§3.1, Alg.1)**:Task Interpreter 深读 T+S0 → 结构化任务规格;由规格**编译 Anchor Verifier**(只抽"无 GT 也能查"的硬约束:输出文件存在性、精确 header/schema、枚举值、可由 workspace 重算的数值、伴随文件),生成确定性检查脚本后**锁死不再改**(防 LLM 评估器漂移);兼容性预评估把任务路由到 Refine(skill 大体对但有噪声,减法优先、helped 段落上锁、出 hurt 即停)或 Repair(核心流程与任务冲突,可 swap/删除,swap 的替换片段从 τwo 提取,删完可补 gap)。

**每轮迭代(≤5 轮)的配对审计**:
1. **怎么配对**:同一任务、同一 workspace、相同条件下并行跑两遍——τw(候选 skill 注入 context)与 τwo(**不注入任何 skill**)。τwo 提供同一任务难度下的行为基线,把"任务本身难"与"skill 的效应"分离(§3.2)。每轮每条件各 1 次执行,无重复采样。
2. **比什么**:PACE 12 个评估器模板、4 维度(Table 1/6):Process Adherence(是否按 skill 步骤/工具模式执行、关键动作多大比例由 skill 指令引导 vs 自推)、Artifact Evidence(输出文件三方比对:τw 产物 vs τwo 产物 vs workspace 数据,含 skill 归因)、Consistency(skill 指令与任务要求/数据 schema 是否矛盾)、Effectiveness Delta(**分歧点上** τw 是否真优于 τwo,增益来自 skill 还是模型本身)。8 个每轮必跑,4 个条件触发(method/safety/tool/error)。每个评估器读**两条**轨迹,输出:result(Pass/Fail/Warning)+ action signals(**逐条锚定到 skill 文档的 verbatim 段落引用** = surgery targets)+ protected hints(删了会回退的段落)。另跑锁死的 Anchor Verifier(确定性脚本,如 13/13 约束通过数)。
3. **判定规则(§3.3,无数值阈值,是优先级规则聚合)**:任意单个评估器报 skill hurt → 一票否决,整体判 hurt;无 hurt 时 Artifact Evidence 评估器(查真实文件系统产物,非推理文本)一锤定音;仍有分歧 → 多数投票定 helped/inert。**Anchor Verifier 回退强制 rollback,盖过所有 PACE 信号**。不对称是刻意的:接受有害更新的代价 >> 拦掉有益更新。
4. **verdict → 动作**:helped → commit(Skill Iterator 按 surgery targets 改,protected segments 禁改,git 版本化可回滚);hurt → 立即 rollback 到上一 commit;inert → defer 到下轮。收敛条件 = 最近两轮无 hurt + Anchor 通过 + 无 actionable surgery targets。
5. **退化处理(App.E)**:τwo 语无伦次没法当参照时,PACE 标记 comparison uninformative,退回对 τw 的单轨迹评估,swap 协议停用——即协议自带"对照臂失效"的显式处理。

## 关键数字(注明出处)

- **主表(Table 3)**:89 个 SkillsBench 任务、8 域、全程 Claude Opus 4.8(执行/PACE/迭代器/评测同一模型):no skill 40.9% / 静态专家 skill 56.7% / SkillAudit **73.9%**(+33.0 / +17.2pp);8 域中 7 域超静态 skill,Finance 持平。最大增益恰在静态 skill ≤ no-skill 的域:SoftEng +38.5pp、Office +26.7pp。
- **保护 vs 修复(§4.3)**:初始 reward ≥0.5 的 59 题保住 54(92%,Refine 的非退化性);<0.5 的 30 题救活 13(43%)。**skill-hurt 恢复**:court-form-filling / flink-query / jax-computing-basics 三题带 skill 0.0、不带 1.0,veto 全部恢复到 1.0。
- **可观测性边界(§4.3,论文最重要的负结果)**:能进化好不看域、看知识可观测性——library-API 79.2%、数学方法 80.7%(合计 79.9%, n=61)vs domain procedure 69.2%(n=58);留在 reward 0 的失败题 77% 带 domain-procedure 标签(基率 65%)。任务型:formatting/generation 100%、transformation 88.9% vs search 25.0%、repair 45.0%。结论原文:"a skill is only as evolvable as its weakest claim is observable"。
- **编辑形态(§4.4, Table 4)**:线数变化与初始规模负相关(corr=−0.378);<300 行中位 +15,>1000 行平均 −616(flink-query 7,380→5 行);80/89 个进化后 skill 集自发长出 top-level 路由 index(初始 0/89);Refine 43 题(39 过/4 败)、Repair 46 题(28/18)。
- **诚实短板(§6 Future Work 自认)**:**没有任何消融实验**——PACE/Anchor/双管线各自贡献未隔离;预评估路由准确率未量化;单模型(Opus 4.8)、每条件单次执行、无跨模型迁移验证。

## 对工程计划的可操作启示(L1 校准怎么借)

1. **借用配方(engineering_plan 1.1 的 30 个 (edit,task) 反事实消融)**:对每个样本,固定 skill 库其余部分,只摘除目标 skill s,同任务同条件重跑,与带 s 的运行对比——即 SkillAudit 协议的**单 skill 消融版**(它是 with-all vs without-any,因其单 skill 设定两者重合;我们是多 skill 库,必须逐 skill 摘除,写引用时注明此适配)。
2. **必须的强化**:它每条件只跑 1 次、靠 inert-defer 和 hurt-veto 吸收噪声;我们的 testbed 有随机解码,消融两臂各跑 k(≥4)次、用 pass-rate 差 + binomial test 判定"真依赖",这是对协议的降噪强化,也正好复用 M4/M5 的现成机械。
3. **判定映射**:helped ↔ 该任务正依赖该 skill(删除会掉);inert ↔ 注入但不依赖(正是要从 dependency index 里剔除的假阳性);hurt ↔ 负依赖(删除反而涨,提示该 skill 对该任务是负资产——dependency index 可加符号)。它的 eval-coverage(关键动作由 skill 指令引导的比例)就是我们"轨迹引用才算"判定的 LLM 化版本,eval-incremental-value 就是"真依赖"判定——1.1 校准实验比较的两种判定在它的评估器清单里各有对应物,引用关系工整。
4. **可选增强**:主判定用 outcome 级(便宜、程序化)即可;PACE 式"分歧点定位 + 段落锚定"留作 gate 拒绝时给 editor 的证据格式参考(与 HarnessLens 的盲比轨迹异曲同工),不必搬 12 评估器全家桶。
5. **成本提示**:30 样本 × 2 臂 × k=4–8 次重跑,量级在 Phase 1 预算内;若某 skill 从未被注入某任务,消融臂可跳过(标签直接为"不依赖")。

## 提案陈述核对

| 提案说法 | 属实/有出入/找不到 | 实际与出处 |
|---|---|---|
| arXiv 编号 2606.14239 | 属实 | txt 头部:arXiv:2606.14239v1 [cs.AI] 12 Jun 2026 |
| 提出 paired trajectory auditing:同一任务带/不带该 skill 各跑一遍,对比轨迹分歧 | 属实 | §3.2:"执行同一任务两次——一次注入候选 skill 得 τw,一次不带任何 skill 得 τwo",行为差异在分歧点比较(PACE);Fig.1/2。细节:对照臂是"不带**任何** skill"而非只摘目标 skill(其设定单任务单 skill 包,两者重合;我们多 skill 库需逐 skill 摘除适配) |
| 用它判定 skill 是否真被依赖 | 属实(目的重述) | 论文原目的是 GT-free 进化的优化信号,非依赖标注;但其三向 verdict(helped/hurt/inert,§2 末+§3.3)在语义上就是"该任务的行为/结果是否因果依赖该 skill"的判定,eval-incremental-value 明确检查"增益来自 skill 还是模型本身"(Table 6)。借为依赖校准协议成立,引用时按"协议借用+单 skill 消融适配"表述 |
| 可直接借用为 L1 的"用到 skill"判定校准(1.1 反事实消融) | 属实(需两处适配) | 适配一:单 skill 摘除(见上);适配二:它每条件单次执行、无统计检验,判定靠 LLM 评估器优先级规则(hurt 一票否决 → Artifact Evidence 决定 → 多数票,§3.3),**没有数值阈值**;我们需加 k 次重采样 + binomial test 才符合自家 ground-truth 标准。协议骨架(同任务同条件、双臂对跑、效应三分)可直接引用 |
