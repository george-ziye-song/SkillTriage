# Rethinking Skills — arXiv:2608.02636

> 实际标题：**Rethinking Self-Evolving Agent Skills: Feedback Dynamics over Multiple Rounds**
> 作者：Yuxuan Liu, Zhaochen Su, Yuhao Zhang, Jiahe Guo, Zhongwei Xie, Huihao Jing, Lingyun Xie, Qing Zong, Yauwai Yim, Zhixiong Zhang, Haoran Li*, Yangqiu Song（12 人）
> 机构：**HKUST（第一与通讯单位，KnowComp 组）** + 哈工大 / 哈工大深圳 / 上交
> 日期：arXiv v1 **2026-07-31**，cs.SE。代码 github.com/HKUST-KnowComp/rethinkskill

## 一句话

把三种 feedback（Normal=成败都看 / Fail-only / Success-only）在完全相同的进化程序下受控对比 10 轮，结论：skill 自进化是**稀疏的、validation 过滤的搜索**（388 候选仅 55 个 byte-distinct validation best），不是加轮数就稳定变好；Success-only 在主研究中从未被选中；oracle 采样能追平知识型任务的 skill 增益，但补不回 SpreadsheetBench 的 30.96 分。

## 与本项目的关系

1. **受控实验范式参照**：同一 parent skill、同一 executor/optimizer 模型、同一 revision 程序、同一 validation gate、同一轮数预算，只变一个变量（feedback view）；所有 candidate / 接受 / 回滚 / best 轨迹全记录（A9、A22–A24 有完整 per-run 账本）；selection 只看 validation，test/R/T 不参与。这正是我们 information ladder"同 edit 同 predictor 只换信息"要抄的控制变量姿势。
2. **benchmark 选型依据**：我们三条理由（LiveMath regression 先例 / SpreadsheetBench skill 效应最大 / ALFWorld 效应弱）全部出自本文，均核实属实——但 LiveMath 那条有重大限定，见第 3 点和核对表 #6。
3. **"过了 validation、test 掉分"的先例**：GPT-5.5–LiveMath Fail-only r=3 skill，validation +5.7 但 released test −6.6。**警告：论文自己的 Table A13 三次配对重跑显示同一对 artifact 是 +6.0（方向翻转）**；且 parent artifact 在 test 上三次独立执行得 49.06 / 40.57 / 43.40（波动 8.5 分——Table 2/A7 中 LiveMath Normal 和 Success-only 的 best r=0，其 test 列就是 parent 重跑）。所以这个案例作为"validation-test 背离存在"的先例成立，但它本身极可能是**执行噪声（我们术语里的 noise flip）而非 true regression**。这不毁掉我们的选型，反而是 H0 假设的现成弹药：连这篇论文最显眼的 reversal 案例都区分不了噪声与真回退，正说明 k=8 pass-rate 协议的必要性。

## 实验设计细节

- **规模**：3 模型（GPT-5.5 / Gemini 3.1 Pro / DeepSeek V4-Pro）× 5 primary benchmark，去掉 DeepSeek–DocVQA（endpoint 不吃 native page image）= **14 settings × 3 arms = 42 runs，388 candidates**。ALFWorld 只在 Appendix A7，仅 GPT-5.5 的 3 runs（30 candidates）。SearchQA 另扩到 8 模型（+Claude Opus 4.8 / Kimi K2.5 / GLM-5.1 / Grok 4.5 / Qwen3.5-Plus，Appendix A12）。
- **三个 arm**：Normal（成功+失败轨迹）/ Fail-only / Success-only；同一 benchmark 的三个 arm 从同一 parent skill 出发；optimizer prompt 固定，仅"可见记录目录"不同；记录含任务输入、最终输出、成败标签、执行 trace、失败侧 verifier 诊断（Table A3）。
- **每轮**：执行 40 条 train 轨迹（LiveMath 用全量 36）→ 非空 feedback 触发 1 次 optimizer call，提出"至多 4 个 minimal、task-general edits"→ 全 validation split 打分。
- **Gate**：validation 不降 → 候选成为下一轮 skill；降 → 保留现任。只有**严格提升**才更新 best checkpoint；artifact 级 new best 还要求 **byte-distinct**（SHA-256 对比，A18 列了全部 11 个选中 skill 的 hash）。byte 相同的重跑分差只算执行方差、不更新 best round。
- **停止**：10 轮 / 连续 5 次 regression 或 no-op / feedback pool 空（Success-only 常因没有成功轨迹早停，如 DeepSeek–LiveMath 在 r=3 后停）。
- **Selection 与评测**：每 setting 三个 arm 各交出 validation-best，再按 validation 选 1 个，冻结后评 released test、robustness（R1 表面改写 / R2 加干扰 / R3 改输出契约）、transfer（T1 同源新题 / T2 新源同子类 / T3 新源分布偏移），每 probe 固定 panel 上 3 次部署取平均（Table A5/A6）。
- **Splits（train/val/test，Table A1/A4）**：SearchQA 400/200/1400（SkillOpt-Lite 固定子集）；OfficeQA 49/49/148；**SpreadsheetBench 80/39/281（Verified-400）**；**LiveMath 36/35/106**（LiveMathematicianBench 2025-11~2026-02 快照，选择题）；DocVQA 107/53/374；ALFWorld 200/140/134。
- **判分**：全部程序化，无 LLM judge——SearchQA normalized exact match；OfficeQA adapter-normalized EM；SpreadsheetBench 所有 workbook test case 通过才算对；LiveMath parsed option label 精确匹配；DocVQA max ANLS≥0.999；ALFWorld simulator won。
- **Verifier 敏感性（A28）**：output-locked 换用备选 verifier V1 重判 5×100 题，48/1000 verdict 不同，但 LiveMath / SSB / DocVQA 的增益数字完全不变（SearchQA 从 −3.0 变 0.0）——判分器不是 LiveMath 掉分的来源。
- **TTS 控制（仅 GPT-5.5，5 settings）**：从 frozen parent skill 起步，Parallel Sampling 报 **oracle any-success**（论文自己声明"an upper bound, not a deployable pass@1 estimator"），Sequential Refinement 每次只 condition 在任务+上一响应、报最后一次。共享 executor / 工具 / test pool / verifier / call 预算。K 上限：SearchQA 6（嵌套子集分配）/ OfficeQA 6 / LiveMath 8 / SSB 4 / DocVQA 4（A26）。

## 关键数字（注明 table/section）

**稀疏性与轮数动态**
- 388 候选 → **55 个 byte-distinct validation best（14.2%）**（Abstract / Fig.2 / Conclusion / A18 注）。
- 38/55 出现在 rounds 1–4；rounds 5–10 的 221 个候选只再出 17 个（"Effects of Additional Evolution Rounds" / A10）。但 11 个最终 selected skill 里 6 个出自 rounds 6–9——晚期发现少而关键。
- arm 产出率（A11）：Normal 23/132=17.4%、Fail-only 21/135=15.6%、Success-only 11/121=9.1%；含失败轨迹的 28 runs 里 21 个至少出一个 new best（75%），Success-only 只有 6/14（42.9%）。
- 轨迹形态（正文）：SearchQA Normal r1 到 81.0 后 7 个候选原地踏步、r9 才到 82.0；SSB Normal r3 饱和后 5 个候选全更差；DocVQA 23 个候选从未超过 96.2 的 parent。

**Selection 与泛化（Table 2 / Table 3 / A15 / A16）**
- 11/14 settings 选 evolved（Normal 9 + Fail-only 2，**Success-only 0**）；3 个保留 parent（Gemini/DeepSeek–OfficeQA、GPT-5.5–DocVQA）。
- 9/11 提升 released test（+0.5~+37.7）；9 提升 robustness、9 提升 transfer、7 三者全升。
- SearchQA test 变化小：GPT-5.5 +2.3 / Gemini −0.4 / DeepSeek +0.9。
- LiveMath 跨模型方向相反：GPT-5.5 **−6.6**、Gemini **+22.6**（Normal r9）、DeepSeek **+10.4**（Normal r8）——论文原话"LiveMath is more variable"。
- Selection gap（A16）：GPT-5.5–LiveMath 6.6（validation 选 Fail-only，test-best 是 Parent）；DeepSeek–LiveMath 7.5；其余多为 0~1.8。

**SpreadsheetBench（程序型，我们 true regression 的主战场）**
- selected skill test 增益：GPT-5.5 **+35.6**（Fail-only r6）、Gemini **+37.7**（Normal r7）、DeepSeek **+28.8**（Normal r3）；Table 2 内 Normal+Fail-only 全体范围 +24.9~+39.5；validation 增益最高 +43.6。三模型 test/R/T 全正（A15：Gemini R +43.8）。
- TTS（正文 / A25 / A27）：parent 50.53 / evolved 85.77 / Parallel 54.80 / Sequential 45.20 → **oracle Parallel 落后 30.96 分；Sequential 比 parent 低 5.34**。
- Table A13 三次配对重跑（Normal 诊断）：Repeat ∆ = +28/+32/+30——SSB 的 skill 效应在重复部署下**稳定**，与 LiveMath 形成关键对照。

**SearchQA / OfficeQA（知识型，可采样替代）**
- SearchQA：evolved 77.93 vs Parallel 77.50 → **差 0.43**；Sequential 75.79 ≈ parent 75.64（+0.14）。
- OfficeQA 是第二个可替代案例：Parallel 最大预算 69.59 = evolved 69.59（正文）。
- 八模型 SearchQA（A12）：210 候选中 **191 个改动了 skill 但只有 29 个 new best**——"modification is common, whereas validation-confirmed improvement is sparse"；7/8 模型 test 提升（+0.86~+15.07，Grok 最大；Gemini −0.36）；6 个 setting 的 test-best view ≠ validation-selected view。**Qwen3.5-Plus 被选 Success-only r3，test +2.93、R +2.19、T +2.55——Qwen 系上 skill 效应存在，支撑我们全 Qwen testbed 的可行性**。

**LiveMath regression 案例（务必带限定引用）**
- 数字：validation 18/35=51.43 → 20/35=57.14（+5.71）；released test 52/106=49.06 → 45/106=**42.45（−6.6）**；R +8.3、T −16.7（T3 上 −33.3，但 n 仅 2）。
- 原文位置：**Table 2（LiveMath 行 GPT-5.5 列）；Main Results（"GPT-5.5 declines by 6.6 points"）；"Effects of Additional Evolution Rounds"（"LiveMath makes this distinction explicit: its round-3 Fail-only skill is the only validation improvement, yet it reduces released-test performance by 6.6 points"）；"Generalization of Evolved Skills"（"the 106-item released test provides broader evidence for the GPT-5.5–LiveMath validation-to-test reversal"）；Table A7（原始计数）；Table A16（selection gap 6.6）**。skill 内容见 A17/Listing："audit options, quantifiers, hypotheses, equality cases, implication direction, theorem strength; return only the label"。
- **反面证据（同一论文）**：Table A13 固定 100 题 panel 三次配对重跑：Repeat ∆ = **+6.0/+7.0/+5.0（mean +6.0）**，parent 52.3 vs evolved 58.3——重复部署下 evolved 更好。TTS 节也点名"this comparison combines a sampling gain with a validation-to-test reversal"。LiveMath 上 Parallel oracle@K=8 = 68.87，比 parent 高 19.8（A27）——LiveMath 是响应方差极大、采样收益极高的任务。

**ALFWorld（效应弱，A7 / Table A7 / A14）**
- 仅 GPT-5.5、附录级：parent test 已 87.31（天花板高）；30 候选仅 3 个 new best；validation-selected 是 Success-only r9，test +2.2（89.55）；Normal test 反降 1.5；R/T 变化都在 ±3 分内。

**validation 噪声素材（2.2 顺带审计的对照组）**
- LiveMath val 仅 35 题（1 题=2.86 分）、SSB 39 题、OfficeQA 49 题。
- DeepSeek–LiveMath Normal 的候选 validation 分：40.0 → 5.7 → 17.1 → 25.7 → 31.4 → 8.6 → 14.3 → 14.3 → **54.3** → 20.0 → 20.0（A24）——单次小样本 validation 的方差量级一目了然。
- Gemini–OfficeQA Success-only 把**同一个 byte-identical skill 评了 8 次**：71.43%~83.67%（mean 76.28，std 3.92 分）（"Identity-aware validation results"）——论文自己测出的执行方差基准。

**Success-only 为什么失败 / 何时有效（A21，对我们理解 feedback 信息量有用）**
- 失败机制：成功轨迹"provide no direct contrast for identifying what must be corrected"，样本少时 optimizer 会把偶然共性当任务规则——DeepSeek–LiveMath r3 从 8 条成功轨迹外推出"strongest/equivalence"规则并把输出从 label 改成全文，validation 40.0 → 11.4。
- 有效条件：成功轨迹反复支撑同一个稳定 task-wide specification 时可行——Claude Opus（r7，+3.79）和 Qwen3.5-Plus（r3，+2.93）是仅有的两个 Success-only 被选案例（都在 SearchQA）。

## 对工程计划的可操作启示

1. **k=8 的必要性有论文内生证据**：同一 byte-identical skill 在 LiveMath test 上三次执行差 8.5 分、OfficeQA validation 八次执行 std 3.92；论文所有 flip 级结论建立在每题 1 次执行上（连 AHE 的 k=2 都没有）。我们的 H0 分解对这篇论文的招牌案例本身就适用。
2. **引用 6.6 案例的安全写法**："2608.02636 报告了一个通过 validation 但 released test 下降 6.6 分的选择（Table 2/A16），但其 three-repeat 诊断（Table A13）方向翻转为 +6.0——单次评测无法区分 true regression 与执行噪声，这正是本文测量协议要解决的问题。"不要写成"存在 true regression 先例"，审稿人拿 A13 一条就能反杀。
3. **true regression 的产地应指望 SpreadsheetBench 而非 LiveMath**：SSB 的 skill 效应 causal 且 repeat 稳定（+28/+32/+30）；LiveMath 是 noise flip 富集场——对 Phase 0 做 H0 分解反而是 feature（最便宜、单轮、方差大），但 go/no-go 里"true fix 与 true regression 各 ≥10"这条大概率要靠 SSB 达成，建议 engineering_plan §0.4 预期里写明。
4. **validation gate 噪声审计（2.2）有现成案例库**：35/39 题 val split + 单次执行 + "不降即接受"，A9/A22–A24 的 per-run 账本可以直接引作动机；我们 k=8 数据出来后对比 k=1 gate 能引用它做外部佐证。
5. **"知识型可被采样替代、程序型不可"的解释现状（我们的口子）**：论文在 TTS 节只有一段**定性**归因——SearchQA skill 主要是 answer-form guidance（answer type / canonical naming / concise output），独立采样能探索到；SSB skill 是 multi-step workflow（inspect→script→materialize→save→verify），额外采样"rarely reproduce this complete procedure"；总结为"response diversity vs persistent policy change"。**没有量化、没有机制实验、没有 skill 内容消融，oracle 也只是上限不是可部署选择器**。口子仍在，但提案表述要改成"仅事后定性归因，无系统解释"。
6. **可直接照抄的协议件**：byte-distinct + SHA-256 artifact identity（skill 版本 hash）；R/T 三层探针定义；output-locked verifier sensitivity（把判分器噪声与执行噪声分离，值得进我们统计卫生节）；"候选 vs new best"两级记账（区分 revision activity 和 retained progress——A12 的 191/29 正是这个区分的价值展示）。
7. **模型选型佐证**：Qwen3.5-Plus 在八模型分析里 skill 效应为正（+2.93/+2.19/+2.55），加上 WikiSkill 的 4B/9B 证据，全 Qwen testbed 测得出效应这个前提又多一层保险。

## 论文自报的贡献与 Limitations（定位用）

- 三条 contributions：① cross-model evolution dynamics（388 候选全轨迹 + 八模型 SearchQA）；② controlled feedback comparison（三 arm 受控对比 + artifact 级案例审计）；③ evolution vs generalization vs test-time computation 的分离。注意：**全文没有任何"预测破坏"或 per-task regression 归因的内容**——它属于 §1.2 里的 diagnose 类（"validation 和 test 会背离，只诊断不给机制"），predict 格子仍空着，与我们不撞。
- Limitations 自认：没碰 SkillsBench / SkillLearnBench 等专门 skill benchmark；把"matched feedback-isolation + validation-selection 协议搬到别的 suite"留给 future work——我们把它的协议搬到 regression prediction 测量上，正是它没占的方向。
- 结尾主张（Conclusion）："endpoint scores alone are insufficient. Evaluations should report search trajectories, skill identity, downstream generalization, and explicit test-time-compute controls."——可以直接引用来为我们的 per-task 账本（TraceLogger/manifest）背书。

## 提案陈述核对（表格）

| # | 提案陈述 | 核实结果 | 出处与备注 |
|---|---|---|---|
| 1 | HKUST 出品，7 月 31 日；受控实验研究 | **属实** | 第一/通讯单位 HKUST（KnowComp）；arXiv v1 2026-07-31；"controlled evaluation framework" |
| 2 | 稀疏搜索：388 个候选只有 55 个过验证门 | **属实，措辞需修** | 55 是"byte-distinct validation **new best**"（严格提升+字节不同），不是"过验证门"——gate 是不降即接受，被接受进下一轮的候选多于 55。建议写"388 候选仅 55 个确立 byte-distinct validation best（14.2%）" |
| 3 | 知识型：oracle 并行采样与进化 skill 只差 0.43，多采几次能追平；序贯 refine 反而降分 | **大体属实，两处限定** | 0.43 确认（77.93 vs 77.50，SearchQA）；OfficeQA 完全追平（69.59=69.59）。但 Parallel 是 **oracle any-success 上限**，论文自己声明"not a deployable pass@1 estimator"——"多采几次能追平"要说成"oracle 选择下能追平"。Sequential 在 SSB 降分（−5.34 vs parent）、在 SearchQA 近平（+0.14）不是降分；准确说法是"Sequential reproduces neither gain" |
| 4 | 程序型：SSB 进化 skill +32.0~+37.7，oracle 并行采样落后 30.96 | **数字属实，范围口径需修** | 三模型 selected 增益是 **+28.8~+37.7**（+32.0 是 GPT-5.5 Normal 的数字，该 setting 实选 Fail-only +35.6）；30.96 确认（85.77−54.80，A25） |
| 5 | 表格任务 vs 问答任务反差 30 多分 | **属实** | 30.96 vs 0.43（Fig.3 / A25），同模型同预算同协议 |
| 6 | LiveMath 存在"过 validation、test 掉 6.6 分"的 regression 案例 | **属实，但必须带限定** | 位置：Table 2 + Main Results + "Effects of Additional Evolution Rounds" + Table A7 + Table A16（gap 6.6）。限定：**Table A13 三次配对重跑翻转为 +6.0**；parent 自身单次重跑波动达 8.5 分。作为"validation-test 背离"先例成立；作为"true regression 实锤"不成立——恰好反过来支持我们的 H0 与 k=8 协议 |
| 7 | ALFWorld 上 skill 效应弱 | **属实** | 附录 A7、仅 GPT-5.5：30 候选 3 个 new best，最好 +2.2，parent 基线 87.3；只当点缀的定位没问题 |
| 8 | 6 个 benchmark：SearchQA/OfficeQA/DocVQA/LiveMath/SpreadsheetBench/ALFWorld | **名单属实，口径需修** | 论文自称"five benchmarks"（primary），ALFWorld 是附录附加分析；且 DeepSeek–DocVQA 不支持（14 而非 15 settings）。建议写"5 primary + ALFWorld（附录）" |
| 9 | 知识问答型 skill 可被采样替代、程序型不可，这个反差论文自己没有正面解释 | **部分属实** | 有一段定性归因（answer-form guidance vs multi-step workflow；response diversity vs persistent policy change），但无量化、无机制实验、无消融、无跨任务验证。口子仍在，表述改为"仅事后定性归因，无系统解释" |
