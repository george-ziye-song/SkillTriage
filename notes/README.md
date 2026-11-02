# notes/ 索引 — SkillTriage 准备阶段阅读笔记

> 2026-09-11 生成。25 篇论文全文 + 4 个官方 repo 已读完;每份笔记含"提案陈述核对"表(提案说法 vs 论文原文逐条对照)。
> **先读 [proposal_fact_check.md](proposal_fact_check.md)**——所有需要修改提案的条目和意外收获都汇总在那里。
> 原始材料:PDF+txt 在 `../downloads/papers/`,repo 在 `../downloads/repos/`。

## 核心四家(基座/靶子/备胎/baseline)

| 笔记 | 内容 | 一句话 |
|---|---|---|
| [paper_AHE.md](paper_AHE.md) + [repo_AHE.md](repo_AHE.md) | 靶子论文 2604.25850 | 11.8%/11.1% blindness 数字全部核实;repo 有两套 manifest schema、9 态 diff 矩阵、`unattributed_regressions` 字段可直接搬;历史预测数据不可得,必须自建循环 |
| [paper_SkillOpt.md](paper_SkillOpt.md) + [repo_SkillOpt.md](repo_SkillOpt.md) | 循环基座 2605.23904 | **Phase 0 GO**:无 Azure 绑死、qwen_chat backend 官方支持、观测模式零改码(每步自动落盘 ranked_edits/step_record);split 大小已拿到;repo 笔记末尾有最小启动序列 |
| [paper_RethinkingSkills.md](paper_RethinkingSkills.md) + [repo_rethinkskill.md](repo_rethinkskill.md) | 协议参照+备胎 2608.02636 | 6.6 分 regression 案例被同论文 A13 三次重跑翻转(+6.0)——是 H0 弹药不是 true regression 先例;true regression 主战场改押 SpreadsheetBench;备胎成立但要改 provider 采样参数 |
| [paper_HarnessLens.md](paper_HarnessLens.md) + [repo_HarnessLens.md](repo_HarnessLens.md) | T3 最强 baseline 2608.27311 | 可"薄复刻"离线重放(prompt+校验+角色分类函数直接 import,每 edit 一次 LLM 调用);它无 per-task 风险分、无 cost-coverage 曲线 |

## 理论与诊断线(审稿人四把刀的出处)

| 笔记 | arXiv | 对我们的角色 |
|---|---|---|
| [paper_SafeHarnessTheory.md](paper_SafeHarnessTheory.md) | 2609.08175 | 理论挂钩:验证成本下界 Zk/(10uk);Thm 11 覆盖任意 task-selection → 我们只能主张典型实例节省;Thm 4 均匀抽样假设 → conformal 层的理论出处 |
| [paper_RethinkingHarnessEval.md](paper_RethinkingHarnessEval.md) | 2607.12227 | 刀①预算拉平的出处;TB 2.1 实测 HE 常输采样;"memorize fixes not distill strategies" 是 H1/H2 定性前身 |
| [paper_HarnessUpdatingNotBenefit.md](paper_HarnessUpdatingNotBenefit.md) | 2605.30621 | 刀③规模平坦性的先例(evolver 收益差 ≤3.1pp);SLR/HFR 区分提醒 L1 要区分"载入"与"跟随" |
| [paper_HarnessR1.md](paper_HarnessR1.md) | 2608.02276 | predictor "prompted 不行 trained 可以"先例;**注意 −4.3±2.5 是 Qwen3.5-397B 不是 GLM-5.2**(提案要改);Gemini ALFWorld −6.2pp 是更狠的案例 |
| [paper_SkillAudit.md](paper_SkillAudit.md) | 2606.14239 | L1 校准借用的 paired trajectory auditing 协议;helped/hurt/inert ↔ 正/负/不依赖;需逐 skill 摘除+k 次重采样两处适配 |

## detect / undo 线(related work §1.2 表的邻居)

| 笔记 | arXiv | gate 形态 |
|---|---|---|
| [paper_SelfHarness.md](paper_SelfHarness.md) | 2606.09498 | 两 split 全量重跑不退步门;audit record 有自报 regression risks 但从不测量(第二家"有 manifest 无测量") |
| [paper_AgentDevel.md](paper_AgentDevel.md) | 2601.04620 | flip-centered gate(per-task 粒度最细的 detect);去 gate 消融:P→F 率 3.1%→14.8% |
| [paper_Janus.md](paper_Janus.md) | 2606.31121 | MMT 触发时才在 ~25 题集比新旧;未触发直接部署零验证 |
| [paper_HarnessEvolve.md](paper_HarnessEvolve.md) | 2609.00829 | 华为;batch 聚合门(ε=2.5pp 容忍+R=2 回看)+epoch 末 snapshot 池选优,比 AgentDevel 粗一档 |
| [paper_EvoUndo.md](paper_EvoUndo.md) | 2608.28363 | undo 轴:无共设计回滚基建时 0/197 修不回(引用要带 91.4% 可救回的限定) |

## editor 盘点表其余各家(§1.1)

| 笔记 | arXiv | 要点 |
|---|---|---|
| [paper_EvoHarness.md](paper_EvoHarness.md) | 2608.15071 | online harness learning;无 gate;自生成反馈有害;trigger/scope 元数据只用于检索不用于预测(C1 的土壤) |
| [paper_ContinualHarness.md](paper_ContinualHarness.md) | 2605.09998 | 最裸奔一家(无 gate 无回滚);reset-free 使全量重跑根本不可行——motivation 强例 |
| [paper_WikiSkill.md](paper_WikiSkill.md) | 2608.27454 | 离我们最近的邻居:skill-impact.md 逐 edit 存 diff+分数+判定,但从不用于预测("只差一步") |
| [paper_GEPA.md](paper_GEPA.md) | 2507.19457 | per-task 分数矩阵在手(Pareto 原料)却从不问"会弄坏哪道"——predict 空格的最佳单句例证 |
| [paper_ACE.md](paper_ACE.md) | 2510.04618 | helpful/harmful 计数器是"账本"最粗雏形;context collapse 案例 |
| [paper_TFGRPO.md](paper_TFGRPO.md) | 2510.08191 | training-free 端点样本;与 2606.04703 构成"同一经验 context vs 权重"对照 |
| [paper_SkillOptLite.md](paper_SkillOptLite.md) | 2607.03451 | ZO 形式化+PAC 审计;无验证的 edit 在 SSB 掉到初始以下(动机实证) |
| [paper_AFlow.md](paper_AFlow.md) | 2410.10762 | 写作方法论标杆;每候选 5 次执行取均值是 k=8 协议的先例;4.55% 那组是 parity 不是超过 |

## 背景与第二篇方向

| 笔记 | arXiv | 要点 |
|---|---|---|
| [paper_SurviveOrCollapse.md](paper_SurviveOrCollapse.md) | 2605.22217 | 受控实验四招(孪生任务/全因子矩阵/连续化扫相变/adaptive 对照);聚合指标掩盖 in-domain 崩溃=我们核心论点的旁证 |
| [paper_RethinkingInternalization.md](paper_RethinkingInternalization.md) | 2606.04703 | 第二篇(经验路由)的地基:principle 84% vs instance 3.7% 策略性;premature-answer 63.82%;破坏延迟暴露 |
| [survey_formalization.md](survey_formalization.md) | 2507.21046 | TMLR survey 的 notation(Π/f/U),写论文直接沿用;"沿途每任务计入"⇒报 evolution curve |
