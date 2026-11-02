# 提案事实核对汇总 — 2026-09-11 准备阶段

> 范围:25 篇论文(24 篇核心/次级 + survey 2507.21046)全文阅读 + 4 个官方 repo 代码阅读。每篇的详细核对表在 notes/paper_*.md 里;本文件只汇总**需要动手改的**和**意外收获**。总体结论:提案的引用质量很高,绝大多数数字逐一属实;下面列出的少数问题里有 2 个是必须修的硬错误。

## 一、必须修改的错误(会被审稿人/原作者抓住的)

1. **HarnessR1 的 −4.3±2.5 归属错了**。held-out patch 实验(Fig 4a / Table F.1)里负分的是 **Qwen3.5-397B(−4.3±2.5)** 和 DeepSeek-V4-Pro(−0.4±3.6);**GLM-5.2 根本没参加这个实验**,它反而是主表里 prompted 旗舰最好的(48.8)。已对原文验证(原句:"Qwen3.5-397B and DeepSeek-V4-Pro yield −4.3 ± 2.5 and −0.4 ± 3.6 points, respectively")。
   - 修改位置:entry_point_discussion §2.1 "三层回答"第 3 层;story_contribution §2.3 刀⑤。
   - 可补充的更狠案例:附录 H.3,Gemini-3.5-Flash 在 ALFWorld 上全接口编辑 −6.2pp(39 个有效 patch 里 21 个降分)——"能讲理 ≠ 能预见后果"的单例实锤。
2. **HarnessR1 co-evolution "DBBench 掉 2.8" 写反了**。Table 1 co-evolution 行:DBBench 是**涨**的(63.7→65.7,+2.0);掉 2.8 的是 **WebShop shaped Score**(71.5→68.7)。
   - 修改位置:oral_vs_borderline "加练一";story_contribution §2.7 难看数字例证。

## 二、需要改写措辞/加限定词的

3. **"AHE 存了 verdict 但没报告预测随轮数变准"**(entry_point 审稿人四问第 4 条)→ 不成立:AHE **Appendix D(Fig 12/13)报了逐轮 precision/recall**(TP/FP/FN 分解 + 池化计数:43 个 regression 预测命中 5 个)。真空缺是:无趋势统计检验、无"预测能力可否学习"分析、**verdict 从不用于训练或改进预测**。改写成后者。
4. **"editor 只读过失败"**(entry_point H1 表述、理想 abstract)→ 不完全准确:AHE 的 analysis report 含成功模式,evolve agent 还能看 task stability 分类和 evolution_history。准确表述:**"从未见过 skill→依赖任务 的结构化依赖证据"**——这样 H1 反而更锋利(有粗粒度全局信息仍然盲)。
5. **2609.08175 "纯理论、无实证"** → 它有两个小规模诊断实验(DS-1000 288 个改动;WorkBuddy-DSH)。写 "no system-scale evaluation / diagnostic illustrations only"。
6. **2609.08175 的 Theorem 11 下界明确覆盖任意 task-selection policy 和自适应停止** → 我们的 predictor **不能**声称打破 worst-case 下界,只能主张典型实例上的常数级/实践级节省(cost-coverage)。这句必须主动写进 discussion,否则被理论向审稿人反杀。对接点:它 future work 原话点名 "achievable certification power at a fixed budget"——T3 正是其实证版;它 Theorem 4 的保证依赖 retained 任务**均匀抽样**,我们的定向验证是有偏抽样 → 这就是我们需要 conformal 层的理论出处。
7. **EvoUndo "证明回滚经常失败"** → 要限定:0/197 是在原始 recovery 表示(L0)+ 常规修复下;论文主结论是 co-design 后 91.4% 可救回。准确用法:"没有专门共设计的回滚基建时回滚系统性失败(现有 skill/harness 进化系统一概没有这种基建);且 undo 是止损不是预防"。另注意它的 600 个变异是合成 one-shot 任务,不是 benchmark 循环长出的 edit,类比引用要说明。
8. **SurviveOrCollapse "门控泄漏 20%~40% 就崩"** → 精确说法:ε=0.20 仍稳(in-domain 0.651),ε=0.40 已崩(0.004),**崩溃阈值在 (0.20, 0.40] 区间**;mixed aggregate 到 ε≥0.70 才跌破基线(聚合指标掩盖崩溃,这点对我们反而有用)。
9. **Evo-Harness "EMNLP'26"** → 论文内无任何 venue 声明(只能从 ACL 式 checklist 推断投 *ACL 系)。引用需外部信源,否则只写 arXiv。
10. **AFlow "小模型以 4.55% 成本超过 GPT-4o"** → 摘要口径;附录 D 自己写 4.55% 那组是**持平**(parity),"超过"的两组成本是 5.92%/8.05%。转述这句话时注意。
11. **2607.12227 "点名批评 AHE 的协议漏洞"** → AHE 在列(协议批评点名三家之一)且被选为实测对象;对 AHE 最尖的单独批评在附录 A.3(explore agent 检索 benchmark 特化 harness)。实测于 Terminal-Bench **2.1**(89 题修复版)。别写成"专文批 AHE"。
12. **AgentDevel "复旦系(与 AHE/HarnessLens 同源)"** → 单作者,署名 Fudan 但邮箱是 ustc.edu 域;是否同组无法从署名确认,"同源→3-6 个月窗口"的推断对 AgentDevel 这篇要留余地(HarnessLens 确认是复旦,与 AHE 不同院系:Data Science vs CS)。
13. **SelfHarness "三个模型 held-out 涨十几二十点"** → 仅 Terminal-Bench 2 成立(+21.4/+14.3/+14.2pp);GLM-5 在 SWE-bench held-out 仅 +1.5pp。另:它的 audit record 里也有自报 "regression risks" 字段,但从不测量、从不参与决策——AHE 之外第二家"有 manifest 无测量",§1.1 表可加一句。
14. **Janus "memory 更新前小评测集比新旧"** → 仅当 MMT 触发时才比(触发率 12%~72% 因数据集而异),未触发的更新直接部署、零验证。
15. **Harness-R1 生命周期消融 "另两个钩子≈0"** → 实际 −0.9/−0.6,写 "≤1 点" 更稳。
16. **ContinualHarness "成本降四成"** → 仅 Emerald + Gemini 3 Pro 成立($130 vs $215);Flash 高方差,Flash-Lite 上进化反而全面变差。另一要点:它**完全没有 gate**(编辑直接生效),是 §1.1 表里最裸奔的一家。
17. **角色名转述与论文原词**:SkillOptLite 的角色叫 "optimizer model"(非 "zeroth-order proposer");WikiSkill 是 Wiki Maintainer + Skill Proposer 双角色(非 "distiller");ACE 是三角色 Generator/Reflector/Curator(editor 职能在后两个)。§1.1 表照原词修。
18. **AHE 11.8% 的口径**:正文 11.8%/11.1% 是 9 轮宏平均;附录 D 池化值是 11.6%(5/43)/11.1%(5/45)。引用时注明宏平均口径。fix 侧引文 "…the evolution curve" 句尾原文多 "of §4.2"。

## 三、意外收获(对项目有利的新事实)

- **AHE repo 可直接搬三样东西**:`compute_iteration_diff` 的 9 态转移矩阵 + per-task rollout 计数(M5 Labeler 骨架);交集式 attribution + 五值 verdict + **`unattributed_regressions` 字段**(我们的核心统计量在它代码里已有名字);规范版 manifest 的 `predicted_impact`/`verification` 结构(M3 + 账本 2 的存储格式)。
- **AHE 的 flip 判定口径**:task 状态 = "k 个 rollout **全 pass** 才记 pass"(k=2);p=0.7 的题单轮 noise regression 概率 ≈25%。全 run 仅 45 个 regression 事件、editor 命中 5 个——H0 用 k=8 + binomial 重测的空间非常大。且 repo 自带 task stability 分类(stable/unstable)却没在 P/R 计算里剔除——H0 的直接证据。
- **AHE manifest 有两套 schema**:运行时版(`predicted_fixes`/`risk_tasks`)与规范版(`expected_fixes`/`at_risk_regressions` + verification 回填块 + timestamp)。M3 建议对齐规范版;engineering_plan §2 草案的 `predicted_regressions` 字段名两边都不叫,需改。规范版 HARNESS.md 还有句好话可引:"空的 at_risk_regressions 意味着'我确定没有风险'——这几乎从不是真的"。
- **AHE 的历史预测数据不可得**(runs/ 全 gitignore、无分析脚本、Agent Debugger 部分闭源、循环依赖 GPT-5.4+E2B)→ 再次确认"寄生 SkillOpt 循环、只抄 AHE 协议"的决策正确。
- **HarnessLens 可薄复刻离线重放**:依赖仅 pyyaml+httpx;选题 = 一次带硬约束校验的 LLM 调用(prompt 常量 + 校验函数 + 四类任务角色分类函数可直接 import);输出只有 task_ids、无风险分。T3 baseline 成本 = 每 edit 一次 LLM 调用。注意公平性:它 prompt 里有 "blast radius" 反思和 preservation canary 启发式,复刻时不能阉割;它论文没有 cost-coverage 曲线(我们自建的图轴是公平新测);Table 2 的 Fixed/Random/RHO 消融变体代码里没有实现(反正我们要自己实现)。
- **HarnessLens 的现成弹药**:Metric-Only Gate 消融(总分 gate 收噪声涨幅、held-out 不涨);C.2 决策分析(+50pp 被拒 / −10pp 被收,19 个决策 7 个与 metric-only 不同)——直接支持我们的 H0/总分噪声叙事。
- **SkillAudit 协议映射工整**:helped/hurt/inert ↔ 正依赖/负依赖/不依赖;它的 eval-coverage ↔ 我们"轨迹引用才算"判定,eval-incremental-value ↔ "真依赖"判定。借用需两处适配:逐 skill 摘除(它的对照臂是"不带任何 skill");加 k 次重采样 + binomial test(它每条件单次执行、无数值阈值)。它的 3 个"带 skill 0.0 / 不带 1.0"案例证明净有害 skill 真实存在。
- **GEPA 的"数据在手、问题没人问"**:它维护 per-task 分数矩阵 S[候选][题](Pareto 选择的原料),每道题在每个候选下的表现都在账上,却从不回答"这次 mutation 会弄坏哪道题"。predict 格子空缺的最佳单句例证。
- **WikiSkill 是离我们最近的邻居**:skill-impact.md 逐 edit 记录 diff + val 分数 + Accepted/Rejected——现成的 edit 历史(账本 2 的雏形),但只用于"别重复被拒的改法",从不用于预测破坏;gate 仍是 val 总分严格超历史最优。"只差一步"是 related work 的精确定位。它的负迁移(4B 技能使 Gemini-3.5-Flash SpreadsheetBench 50.5→18.1)和"基线自己会改坏"(EvoSkill 33.9→29.8)是 breakage 真实性的弹药。
- **RethinkingHarnessEval 的可引句**:§5.1 "memorize fixes rather than distill strategies"(H1/H2 的定性前身);§5.2 建议在 harness 敏感、有 headroom 的 benchmark 上研究(直接支持我们选 SpreadsheetBench);无 unit test 时 HE 平均 67.4 **低于**直采 68.2。
- **2605.30621 的测量语法与我们同族**:"固定一侧、扫另一侧" 的 controlled disentangling;它的 SLR(载入率)/HFR(跟随率)区分提醒 L1 的"用过"要区分"载入"与"跟随"——正好由 SkillAudit 协议校准。注意它的收益是 in-situ(prequential)协议,与我们 held-out 不同轨,并排引用注明。
- **AgentDevel 的消融**是"个体 regression 必须显式管理"的现成论据:去掉 flip gate → train 总分最高(81.0)但 P→F 率 3.1%→14.8%、bad release 0→4。
- **Survey 2507.21046 已发表于 TMLR (01/2026)**,notation 可直接沿用(见 notes/survey_formalization.md)。

## 四、SkillOpt 核对结果(engineering_plan 的 go/no-go)

**结论:Phase 0 判 GO。** MIT 许可、无 Azure 绑死(azure-identity 是 lazy import,只在 managed_identity/aad 模式触发)、`openai_compatible` 和专用 `qwen_chat` backend 官方支持(.env.example 示例就是 `http://localhost:8000/v1` + Qwen3.5-4B,还处理了 vLLM thinking-mode)。唯一注意:`openai_compatible` 没进 PyPI 0.2.0,必须源码装(我们已有 clone)。

工程要点(细节见 notes/repo_SkillOpt.md 的最小启动序列):
- **观测模式零改码**:每步自动落盘 `ranked_edits.json`(gate 前被选 edits)、`candidate_skill.md`、`step_record.json`(accept/reject)、`trajectory_digest.json`(rejected edits + 掉分)、`selection_eval/`(per-task 结果)、每步 skill 全文快照。M3 只需读文件。
- 在线拦截挂点(Phase 3):trainer.py ⑤Update 后⑥Evaluate 前(L1467–1524),或包装纯函数 `evaluate_gate`。
- `scripts/eval_only.py`(单 skill × 任意 split 纯评测)= M4 RerunHarness 的天然基座;`use_gate: false` = force_accept 模式,攒 edit 流量用。
- **split 大小拿到了**:LiveMath 35/17/125(ratio 2:1:7, seed 42,可现场复现)、SpreadsheetBench 80/40/280、ALFWorld 39/18/134。坑:论文写 ALFWorld selection=140,repo manifest 是 18,不一致,复现以 repo 为准。
- k=8 注意:rollout 层不传 per-call seed,随机性靠 backend 温度;要 seed 级复现需在 qwen_backend.py 请求体加 `seed`(单点小改)。engineering_plan §4 的"seed 不同"要按此调整表述。
- **Qwen3.5-4B 在 LiveMath no-skill 22.4 分**(Table 1)> engineering_plan 6.1 的 15% 红线 → 4B 起步可行,不用预设换 9B。
- 内部循环代号 ReflACT(读代码按此名);数据集 materialize:repo 只带 ID manifest,configs 指向 materialize 后目录(ALFWorld 例外);OfficeQA 是 HF gated(备胎降级合理);国内下载走 hf-mirror。

论文陈述核对(16 条中 14 条属实),两处出入:
19. **"平均 +23.5"是 GPT-5.5 direct chat 专属口径**(58.8→82.3);七个 target 模型平均是 **+17.6**。写论文别混用。
20. **"不限编辑量掉 4–8 点"与 Table 3 对不上**:without-lr 实际掉 2.5/1.8/4.0(SearchQA/SSB/LiveMath),dynamic-lr 掉 1.3/5.7/7.3。另:"去慢更新掉 22.5"是 meta+slow **全去**的数字(只去 meta 是 −1.8),引用注意。
- 有利细节:accepted edits 极少(每 benchmark 1–4 个)但 candidate 流量大(每步都产生、多数被拒)→ 我们截 rejected 候选 + force_accept 就能把 edit 流量做大;slow update 的四分类(improved/regressed/persistent_fail/stable_success)是现成标签词汇,但 k=1、仅 20 道训练题、只写 guidance——"把它提前到每个 edit、扩到 held-out、给统计效力"就是我们的一句话定位。SkillOpt 全文单次 run 无方差,selection split 极小(LiveMath 17 题,一题 5.9 分)——H0/2.2 审计的现实依据它自己的表格就给了。

## 五、RethinkingSkills 核对结果(含一个改变工程预期的发现)

21. **【最重要】6.6 分 regression 案例本身很可能是 noise flip**。GPT-5.5–LiveMath Fail-only r=3:validation +5.7、released test −6.6(Table 2/A16)属实;**但同一论文 Table A13 对同一对 artifact 做三次配对重跑,结果是 +6.0/+7.0/+5.0(方向翻转)**;byte-identical parent 在 test 上三次独立执行波动达 8.5 分;OfficeQA 上同一 skill 评 8 次 std=3.92 分。
    - 引用安全写法:"2608.02636 报告了 val +5.7 / test −6.6 的 reversal,但其 three-repeat 诊断翻转为 +6.0——单次评测无法区分 true regression 与执行噪声,这正是我们 k=8 协议要解决的问题"。**不要写"存在 true regression 先例"**,审稿人拿 A13 就能反杀。
    - 工程后果:**true regression 的产地应指望 SpreadsheetBench**(repeat ∆ 稳定 +28/+32/+30,skill 效应 causal)而非 LiveMath(noise flip 富集场:val 仅 35 题、候选 validation 分能 40→5.7→54.3 乱跳)。LiveMath 起步做 H0 分解反而更合适(最便宜、方差大=H0 素材多),但 go/no-go 的"true fix 与 true regression 各 ≥10"大概率要靠 SSB 达成——建议写进 engineering_plan §0.4 预期。
22. "388 个候选只有 55 个过验证门" → 55 是 **byte-distinct validation new best**(严格提升+SHA-256 字节不同),不是"过门"(gate 是不降即接受,被接受的候选多于 55)。写"388 候选仅 55 个确立 byte-distinct validation best(14.2%)"。
23. SSB 增益范围 "+32.0~+37.7" → selected skill 的三模型范围是 **+28.8~+37.7**(+32.0 是 GPT-5.5 Normal 这个未被选 arm 的数字);oracle 采样落后 30.96 属实。
24. "oracle 并行采样只差 0.43、多采几次能追平" → Parallel 是 **oracle any-success 上限**(论文自己声明 not a deployable pass@1 estimator),要写"oracle 选择下能追平";Sequential refine 在 SSB 降分(−5.34)但在 SearchQA 近平(+0.14),准确说法是 "Sequential reproduces neither gain"。
25. "6 个 benchmark" → 论文自称 5 个 primary,ALFWorld 是附录附加分析(仅 GPT-5.5);DeepSeek–DocVQA 缺失(14 settings 而非 15)。
26. "反差没人正面解释" → 论文有一段**定性**归因(answer-form guidance vs multi-step workflow),但无量化、无机制实验、无消融——口子仍在,表述改为"仅事后定性归因,无系统解释"。
- 有利事实:八模型 SearchQA 分析里 **Qwen3.5-Plus 的 skill 效应为正**(+2.93/+2.19/+2.55)——加上 SkillOpt 的 Qwen 行和 WikiSkill 的 4B/9B 证据,"全 Qwen testbed 测得出效应"三重保险。可照抄的协议件:byte-distinct SHA-256 artifact identity、R/T 三层探针、verifier sensitivity 检查、"候选 vs new best"两级记账。它的 Conclusion 原话("endpoint scores alone are insufficient…should report search trajectories, skill identity…")可为我们的 per-task 账本背书。

## 六、rethinkskill repo 备胎结论

**备胎成立**:有完整三 arm 进化循环(native-evolve,能真产生 edits)、OpenAI-compatible 直连 vLLM、6 个 benchmark 适配、CI+smoke+复现文档、核心包零第三方依赖(纯 stdlib)、MIT。round payload 天然覆盖 M1 TraceLogger + manifest 的 80% 字段(skill hash 谱系、per-task pass/fail、gate 决策)。
五个缺口(按堵点排序):① provider **不传 temperature/seed**(k=8 真采样必须改 ~10 行或 vLLM server 侧设默认);② 数据集不随 repo 分发,items.json 转换自写;③ 不是论文原始 orchestrator,复现论文数字不在保证内(对我们无所谓,别引成"可复现");④ 无 per-task k 次重跑原生支持(M4 仍自研);⑤ native runner 逐题串行,并发要外层做。
注意它的 gate 与论文表述有差:repo 版是**带死区的四段决策**(livemath 死区 0.01,ssb 0.02+soft_rescue 0.05),不是简单"不降即接受"。它的证据卫生设计(manifest 执行前冻结、receipt 绑定输出、离线 validate)与我们"manifest 重跑前落盘"同构,可以抄。
LiveMath 在此框架下 36/35/106(SkillOpt 框架是 35/17/125——两家切法不同,写协议时二选一说清)。
