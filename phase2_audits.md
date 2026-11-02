# Phase 2 审计回应(对 phase2_directives §2 与 §5)

> 2026-09-18,09-19 增补(directives 修订版新增 §2.3 提示词取证、§2.4 del_mid;原梯度条目重编号为 §2.5)。结论先行:**§2.1 干净(有凭证);§2.2 情况 A(框架原生,有 git 凭证)但"遮蔽差异"机制被自家数据推翻;§2.3 证实——§3 的 editor 从未拿到依赖名单(prompt 原文存证),结论已按指令改写;§2.4 del_mid 无需新造——触发范围分布双峰,唯一中间带规则恰是已跑的 del_4,k=32 确认与 L1 名单内区分测试在跑;§2.5 倒挂不显著(p=0.094),连同冗余遮蔽解释一并降级删除。phase1_results 的聚合主结论(−4.3pp, p=0.0148)存活,机制层收缩。**

## 0.(2026-09-19 发现)数据集完整性事故:rollout 代码就地改写/删除共享输入文件

**发现路径**:§4.1 的 pc64(k=64 全新采样)中 24-23 出现 init 0/64——与 pcfinal 的 13/24 相差 P≈1e-21,不可能是采样噪声。diff 两次运行落盘的 executor prompt,输入 preview 不同 → 追到数据集本体。

**对账**(pristine tar 全量 md5,`ssb_dataset_corruption.json`):**2 删(24-23、567-21)+ 21 改 + 1 增**。机制坐实:executor 生成的 code.py 用 `wb.save(INPUT_PATH)` 把结果写回输入文件(样例:`runs/rerun/ssb2_0010/k1/predictions/50952/code.py` L88,k 窗口 09-17 13:58 ⊇ 文件 mtime 13:29;runs/rerun 下同类 ≥10 例)。24-23 的 init 被删后 harness **静默回退加载 golden 文件**,题面自答/不可解,产生 0/64 伪测量。

**处置**:① 从 pristine tar 恢复全部 24 处差异(复核 0 mismatch);② 数据集目录 `chmod -R a-w` 写保护(经验证 harness 只读 data_root,输出在 out_root,在跑任务不受影响)——未来同类代码会 exec-error 落败而非静默投毒;③ 时间线取证(k-dir mtime 对照文件 mtime)。

**影响分级**:
- **09-13/14 改的 6 个文件早于一切 SSB 测量** → 所有 before/after 用同一版文件,内部自洽;仅需脚注"绝对 rate 与官方数据集在这些题上不可比"。
- **09-16~17 改的 15 题 + 567-21 = 跨测量污染**(before 采于 09-14,after 采于修改后):这些题在 ssb2 链 labels 中的 Δ 掺入文件变化。脏题∩44 测量集 = {24-23, 302-1};脏题∩280 = 22 题。
- **24-23 删除时刻在 pcfinal 全部完成之后**(pcfinal 09-17 22:24→09-18 03:31;删除 ≤ pc64 首采)→ **5_1/pcfinal 的 del_5 数字全部有效**;仅 pc64 的 24-23 行作废。

**主结论污染复核**(`contamination_recompute.json`):
- del_5 聚合:剔除 {24-23,302-1} 后 −4.02pp,sign-flip p=0.019——**存活**;
- 5_4 深尾(掉≥5 共 30 题次):**0 处涉脏题**——54274/15671/45063 叙事不受影响(三题均 clean);
- pc64 top-5:24-23 作废,其余 4 题 k=64 fresh 双侧全部不显著(min p=0.16,BH 后 ≥0.52)——§4.1 落入"没确认"分支,**三阶 winner's curse 成立**(screening −0.25 级候选在干净 k=64 下归零)。



- **筛选样本**:44 题(≥5/8)的选择依据 = `runs/rerun/ssb_init`(**T=0.7 臂**,09-16 完成;positive_control_design.md 开头明载)。
- **定案 before 样本** = `runs/rerun/ssb_init_t05`(**T=0.5 臂**,独立采样)+ `runs/pcfinal/init_full`(24 次 fresh)。**与筛选样本零 rollout 重叠**(不同温度、不同目录、不同时间)。
- 选择性均值回归确实存在但只作用于 **level**:筛选臂上 44 题均值 0.773(按构造偏高),定案 before 0.731(回落 −4.2pp,如 RTM 预期)。**配对 Δ 的 before/after 同臂同温**,选择偏置对两侧同等作用,不进入 Δ。
- 结论:−4.3pp / p=0.0148 不含 §2.1 担心的伪影成分。

## 2.2 harness prompt 来源:情况 A,凭证如下;但机制推论收缩

> ### ⚠️ 勘误(2026-09-21,Phase 11 §二 开工时发现)
>
> **本节的"逐条重复对照表"里,del_4 与 del_5 两行引的是 `react_system.md`,而该文件在我们的配置下从未进入 prompt。**
>
> 配置 `env.mode: multi` 走的是 **codegen** 路径(`rollout.py` 文档:"process_one_codegen(): single/multi-round code generation (no tool-call)"),
> system prompt 由 `codegen_agent.py:139 _build_system` 组装 = `codegen_system.md` + `"\n\n## Skill\n"` + skill 正文。
> **`react_system.md` 与 `critical_rules.md` 在本配置下是死代码。**
> (`codegen_system.md` 是 568 字节的**单行文件、无结尾换行**,`wc -l` 会显示 0,极易被误读成空文件——我本人就先踩了一次。)
>
> **用真正生效的 `codegen_system.md` 逐条重核,五条规则里只有一条有对应物:**
>
> | 被删规则 | 在 `codegen_system.md` 里的对应物 |
> |---|---|
> | del_1 Template | **有**:"reads the input file at the path stored in the variable INPUT_PATH … saves the result to OUTPUT_PATH" |
> | del_2 to_excel 警告 | **无** |
> | del_3 保结构选 openpyxl | **无** |
> | del_4 preserve sheets | **无** |
> | del_5 Explore 步 | **无**(而且有机制上的道理:codegen 是**单发代码生成、无工具调用、根本没有探索步骤**,"探索输入文件"这条指令在 harness 里无处可落) |
>
> **对本节结论的影响**:"5/5 条删除均有不同程度对应 → 我们的删除是被冗余削弱的干预"**不成立**,实际是 **1/5**。
> 该限定句("在 harness 冗余存在的配置下…")应当撤回或大幅收窄。
>
> **对 phase1 §2.4 的影响(报告,但我不自行翻案)**:本节当初正是用这张表撤回了 phase1 的"破坏在冗余不覆盖处显形"。
> 撤回所依据的那一行(del_5 被 Protocol 1 强遮蔽)是错的。**但更正后的映射也没有把该机制救回来**:
> 唯一被 harness 覆盖的 del_1 是 **−7.74pp**,而完全没被覆盖的 del_3 反而更小(**−6.55pp**);
> 五条依次为 del_1 −7.74 / del_2 −9.82 / del_3 −6.55 / del_4 −11.61 / del_5 −10.71pp(k=8 筛查层,T=0.7,剔 DIRTY 后 42 题)。
> n=5,只作描述,不做声称。**要不要据此恢复 phase1 §2.4,请方法论侧定。**
>
> 下面是原文,保留不改。


**来源凭证**:prompt 文件 = SkillOpt 仓库原生,路径 `skillopt/envs/spreadsheetbench/prompts/{react_system.md, codegen_system.md, critical_rules.md}`,上游 commit **79124b3**(我们的 clone 即该 commit),`git status` 显示**零修改**;我们的全部配置覆盖仅涉 model/backend/路径(见 phase0_setup §6/§12),未触碰任何 prompt。

**逐条重复对照表**(判定标准:语义对应——prompt 以散文/协议形式规定了 skill 规则的同一行为;非字面相同):

| 被删规则(pc_del_N) | harness 对应文本(原文) | 遮蔽程度 |
|---|---|---|
| del_1 Template(INPUT_PATH→改→save OUTPUT_PATH 代码骨架) | react_system Protocol 2:"solution.py **MUST start with** INPUT_PATH=... OUTPUT_PATH=...";codegen_system:"reads the input file at the path stored in INPUT_PATH ... saves the result to OUTPUT_PATH" | **强**(约定被强制,仅缺代码形态) |
| del_2 to_excel 警告 | critical_rules 1 管的是"别写公式"(相邻但不同);**pandas 写回禁令 prompt 没有**——codegen/react 反而**明确允许 pandas** | **弱**(该知识确为 skill 独有) |
| del_3 openpyxl 保结构表首行 | "Use only: standard library, openpyxl, pandas"(库白名单,但无"保结构选 openpyxl"的指引) | 中 |
| del_4 preserve sheets | react_system:"Do NOT hardcode cell values ... iterate over actual rows"(相邻);**sheets 保全无对应** | 弱-中 |
| del_5 Explore 步 | react_system Protocol **1:"Explore the input spreadsheet to understand its structure (sheets, headers, row count)"** | **强**(几乎逐条对应) |

**对机制推论的影响(自我纠正)**:phase1_results §2.4 的"del_5 唯一不被遮蔽故效应最大"**不成立**——del_5 的规则被 Protocol 第 1 步强遮蔽。"破坏在冗余不覆盖处显形"作为倒挂解释撤回。
**保留的(加限定的)观察**:该框架的 SSB 配置中,skill 规则与 harness prompt 存在大面积语义重复(5/5 条删除均有不同程度对应)→ 我们的删除是**被冗余削弱的干预**。这把 PC 结论限定为:"在 harness 冗余存在的(生态上常见的)配置下,即使删除高依赖规则,单题破坏也不显形;聚合退化仍可测。"若要测"无冗余下的删除",需改 prompt——记为后续可选实验,不改当前结论文本。

## 2.3(新)§3 的 editor 到底看到依赖名单没有:没有,指令的怀疑属实

**取证**:PC 各变体的 L0 elicitation prompt 完整原文已导出存证 `runs/analysis/addendum2/pc_del5_L0_prompt_verbatim.txt`(pc_del_5 样例,SYSTEM+USER 全文 10.1k 字符)。结构 = 当前 skill 全文 + unified diff + motivation(PC 的 motivation 仅为一行 stub `{"note":"manual deletion edit, no optimizer provenance"}`,因为手工删除没有 optimizer 痕迹)+ 44 题清单(id|before 状态|题干 150 字符)。**全文不含任何依赖名单/轨迹信息**(检索 depend/trajector/used the rule 零命中)——与 phase0_setup §7 的 L0 定义一致。

**后果(按指令执行)**:① §3 结论改写为"**在不提供依赖名单的条件下**,即使破坏机制对实验者完全已知,editor 的预测仍≈随机"——它是 L0 测试,不是'最纯净测试';② "给了证据还预测不了"由 ladder 补测,现已完成(见 phase2_ladder.md):SSB 上 L1/L2/L3 均无真信号,唯一表面显著(L2)被跨温 null(p=0.0005)与抄名分解(novel 部分 p≈1.0)证伪为 flakiness 复读。即指令担心的两种可能——"没给信息"与"给了也不行"——现在都有了直接测量,答案是后者。

## 2.4(新)del_mid:不需要新造,del_4 就是中间带规则;分布本身双峰

**触发范围分布**(全部可删规则单元,`runs/analysis/addendum2/rule_trigger_distribution.json`;122=至少过 1 次的通过题口径,44=测量集口径,all-runs 强口径):

| 规则 | 122 口径 | 44 口径 | 带 |
|---|---|---|---|
| del_1 Template 骨架 | 122 | 44 | 全覆盖 |
| del_3 openpyxl 保结构(纯 openpyxl 路线) | 122 | 44 | 全覆盖 |
| (未删)iterate real rows | 102 | 34 | 全覆盖 |
| del_5 Explore(推理代理) | 117 | — | 全覆盖 |
| **del_4 Preserve sheets(代码多 sheet 触达)** | **19**(any-run 43) | 5(any-run 23) | **中间带** |
| del_4(输入多 sheet 面,设计文档口径) | 28 | **14** | 中间带边缘 |
| del_2 to_excel Warning(抑制型) | 0 | 0 | 零 |
| (未删)pandas 路线行 | 0 | 0 | 零 |

**结构性发现**:该 skill 的规则要么全局工作流型(足迹≈全集)要么抑制型(足迹 0),**中间带天然只有一条——恰是已跑完 k=8 筛的 del_4**。指令担心的"按影响强度选规则导致名单无区分力"确实发生在 del_1/3/5 上,但 del_4 已经补上了缺口,无需另删。

**del_4 作为 del_mid 的资格核验**(k=8 筛查,44 题):meanΔ=−11.6pp;掉分**每题量 2.2× 集中在多 sheet 名单内**(名单内 14 题 ΔΣ=−21,名单外 30 题 ΔΣ=−20)——破坏确有名单内结构,"editor 能否在名单内挑出会坏的"良定义。

**名单内区分力实测(§1.1.1 口径,`withinlist_discrimination.json`)**:
- **del_4 L0(修复版 L0fix)**:editor 点名 5 题,**0 个落在多 sheet 名单内**——不给名单时它完全没瞄准机制面;
- **del_4 L1(给出 23 题多 sheet 触达名单+hits 分数)**:editor 转向点名 28 题(几乎吞下全名单);
- 平行证据(自然 edit):SSB L1 名单内 p=0.31、L2 名单内 p=0.0116 但跨温 null p=0.0019(仍是复读)、LiveMath L1 名单内 p=0.78。

**del_4 终判(09-19,`del4_confirm.json` + `del4_withinlist_final.json`;24v24 双侧 fresh T=0.5,剔除 302-1——它两侧文件版本不同)**:
- **聚合确认**:meanΔ=−5.52pp,sign-flip p=0.0057——第二个聚合层面成立的阳性对照(比 del_5 的 −4.3pp 还深);
- **但 k=8 的名单内集中度(每题 2.2×)在确认层消失**:名单内 −5.68pp vs 名单外 −5.36pp,几乎相等;单题 raw p<0.05 共 4 题(399-14、15671、290-27、168-17),**BH 后零幸存**——破坏形态与 del_5 相同:聚合真实、弥散、单题不可指认;
- **名单内区分力四条件全 null**(L0fix p=0.63 / L05 p=0.63 / L1 p=0.49——它抄了 21/22 全名单 / L1h p=0.45 且方向反);
- **上位结论**:§1.1.1 问的"editor 能否在名单内挑出真依赖"在实测中**前提就不成立**——唯一的中间带规则删除后,损伤并不落在依赖名单上(screening 的集中度是 RTM/噪声)。"给依赖名单能不能帮到 editor"的答案:名单指不到损伤落点,因为损伤不按依赖面分布。这把 H1 的死因从"editor 不会用信息"进一步推进到"这种信息与损伤分布脱耦"——比单纯 Plan B 更强的机制性结论。
- 细节:15671 又一次出现在 raw 显著名单(24/24→19/24)——与 ssb2_0009(p=7.4e-12)呼应,该题对多种 skill 扰动脆弱,是"跨 edit 脆弱任务"的第二实例。

## 2.5 梯度倒挂:实测不显著,降级删除

实测(44 题配对,k=8 screening,题内标签交换 permutation,N=20000):**del_5 − del_1 = −4.0pp,p=0.094**。对方近似计算(z≈1.51, p≈0.13)方向正确。
处置:①"强度梯度倒挂"从发现降级为"未过显著性的观察",不进论文主张;② 依赖它的冗余遮蔽差异解释一并撤回(且已被 2.2 的对照表独立否定);③ §4.2 的"5 变体全提 k=32"因此不做(发现已放弃,无需挽救)。

## 5. 表述修正(已执行)

- **5.1**:"0/30 低于随机"改为——随机期望命中 1.74,P(0|随机)=0.176,**样本量不足以区分"低于随机"与"等于随机"**;降级为与 blindness 一致的佐证。已修 phase1_results §6。
- **5.2**:全文"无破坏"类表述统一加幅度+k 限定(模板:"在 k=32 的检出能力内(约 ≥20-25pp),44 题中无单题破坏可被确认")。已修 phase1_results §2.3/§2.4。
