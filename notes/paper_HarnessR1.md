# HarnessR1 — arXiv:2608.02276

> Harness-R1: Learning to Edit Executable Runtime Harnesses from Agent Failure Trajectories
> Shuai Shao‡, Kangning Zhang‡, Qingyao Li, Shijian Wang, Hao Wang, Wenxiang Jiao#, Yuan Lu#, Yi Guo, Weiwen Liu#, Weinan Zhang#(‡共一,#通讯 4 人含 Weinan Zhang)
> 上海交大 + 小红书(实习期间工作)+ 东南大学;arXiv v1 2026-08-03。代码/模型已开源(GitHub DeepExperience/Harness-R1;HF ShaoShuai0605/Harness-R1)。

## 一句话
第一个把"从失败轨迹改可执行 runtime harness"当成**可训练能力**的工作:一个独立 9B engineer 先 SFT 冷启动再用 online GRPO(reward = patch 装上后同批任务重跑的分数变化)训练,把冻结 Qwen3.5-9B 在 WebShop/ALFWorld/DBBench 的平均成功率 44.3%→53.6%,六个被 prompt 的旗舰全部不及。

## 与本项目的关系
- **我们 impact predictor 可行性论证的核心先例**:"被 prompt 的旗舰判断不可信,被 outcome 训练过的小模型可以用"在 harness 编辑上已被验证一次(entry_point §2.1 三层回答之第 3 层、story_contribution 刀⑤)。我们把同一条路径搬到"预测破坏"上:L4 的 trained 9B predictor vs prompted frontier 对照,就是本篇 Table 1 + Fig 4a 的预测版复刻。
- 它的 reward 是**转导的**(same-batch rerun),自认未对 held-out regression 显式优化——我们的 predictor 用 held-out 重跑标签训练、以抓 regression 为直接目标,恰好补它 limitation 点名的洞;它 future work 原话 "enrich this reward with held-out performance, so that edits are explicitly optimized against regressions on unseen tasks" 几乎就是我们的题目,引用时点明这个接续关系。
- 它训练的是 editor(出好改动),不训练也不测量"预测自己会破坏什么";§1.1 表里它属于"RL 训练出来的 editor"行,predict 格仍空。
- 它的多轮 co-evolution future work + 我们的 audited gate 是正交部件:它管"改得更好",我们管"改之前知道会坏哪"。

## 方法/定理细节
- **问题设定(§3.1)**:冻结 target agent A(模型+基础 runtime),任务批 B(n 题)。跑基线得轨迹与 reward R0;确定性 extractor 把失败轨迹压缩成 failure packet s_B;engineer Hθ 读 packet 一次、产出一个 batch 级可执行 overlay patch P(它自己不答题、不参与 rollout)。装上 P 后**同批全部任务重跑**(含原本做对的题)得 R^P;engineer reward r = 全批平均分变化 ∆B(P),invalid/no-op/未完成 = 0。原文自认:"defines a same-batch, transductive objective"。
- **四个 lifecycle hook(§3.1 + 附录 C)**:on_init(开局注入 skill/工具提示)、make_pre_hint(决策前状态化提示)、on_before_action(行动前拦截:block_and_prompt / rewrite / force)、on_post_step(反馈后恢复提示)。patch 是 JSON 里的 Python hook 代码,装载前验证,只碰冻结 policy 的输入输出。prompt 契约明令禁止硬编码答案/任务 ID(附录 A)。
- **两阶段训练(§3.2)**:(1) 冷启动 SFT:GPT-5.5 当 teacher 从 SFT 任务split 的 failure packet 出候选 patch,按"可执行+跑完+非负收益"过滤,得 877 条(WebShop 381 / ALFWorld 248 / DBBench 248),全参 SFT 2 epoch。(2) online GRPO:每个 packet 采 K=8 个候选 patch,各自独立装载重跑同批,组内均值方差归一成 advantage,token 级 clipped surrogate,只更新 engineer;约 1,500 个 failure packet,来自与 SFT 不相交的任务 split。无格式奖励、无显式 KL。每阶段单节点 8×H800。
- **数据卫生(附录 D,Table D.1)**:任务级先划分再采数据;SFT train 9,071 / RL train 8,772 / validation 299(只做 checkpoint 选择)/ test 1,300(500+500+300,只做最终评测)。
- 评测:success@1(WebShop 另报 shaped Score);Reflection 单列 success@2 协议不参与排名。

## 关键数字(注明出处)
- **主表(Table 1,三 benchmark 等权平均 success)**:vanilla Qwen3.5-9B 44.3 → Harness-R1 **53.6(+9.3)**;逐项 ALFWorld All 40.6→53.2、WebShop Succ 31.2→42.2、DBBench 61.0→65.3。
- **六旗舰 prompted editor 全输(Table 1)**:GLM-5.2 48.8(旗舰最佳)、GPT-5.5 47.9(**它自己的 SFT teacher**)、DeepSeek-V4-Pro 45.9、Qwen3.5-397B 45.8、Kimi-K2.6 45.3、Gemini-3.5-Flash 44.3(=基线,零净收益)——全部 < 53.6。
- **SFT vs RL(Table 1)**:supervised-only engineer 46.4;+GRPO 53.6(正文称 +7.1)。SFT 单独只比 prompted GPT-5.5(47.9)还低,**训练信号(outcome)比蒸馏来源(teacher 文本)更关键**。
- **Held-out patch 实验(§4.4,Fig 4a,附录 F Table F.1;3 seeds,每 benchmark 只看 10 个失败、patch 应用到其余任务,pooled 1,270 题)**:Harness-R1 **+8.9±1.5**(3 seeds 全正,9/9 patch 有效);**Qwen3.5-397B −4.3±2.5**(8/9 有效);**DeepSeek-V4-Pro −0.4±3.6**(6/9 有效)。⚠️ 参加此实验的旗舰只有这两个,**GLM-5.2 不在其中**(提案把 −4.3 记在 GLM-5.2 名下,是张冠李戴,见核对表)。
- **旗舰负贡献的最狠单例(附录 H.3)**:Gemini-3.5-Flash 在 ALFWorld 全接口编辑,成功率 208/500(41.6%)→177/500(35.4%),**−6.2pp**;39 个有效 patch 里 21 个降分、12 升、6 平——"a plausible diagnosis can still compile into overly aggressive runtime behavior"。给我们 "editor 能讲理≠能预见后果" 的又一实锤。
- **生命周期消融(Fig 4b,附录 G Table G.1;固定 patch 逐位禁用)**:full patch 53.1(比无干预 44.2 高 8.9);去 pre-action −3.9、去 post-feedback −3.3、去 episode-init −0.9、去 pre-decision −0.6。主导位置随环境变(WebShop 靠 pre-action:41.6→31.5;ALFWorld 靠 post-feedback:52.1→41.9);作者警告效应是条件性的、不可加总排序。
- **迁移(§4.3,Fig 3,附录 E Table E.1)**:同一个训练好的 editing policy 搬到 20 个未见过的 target(Llama/Gemma/Qwen 家族,1B–72B;各自供失败轨迹、现生成 patch,测的是 policy 迁移不是 patch 重放):benchmark 平均 **+7.06pp**,每个 target 的平均都为正;21×3=63 组合中 **56 正、4 平、3 小负**(最大 −2.0)。
- **Co-evolution(Table 1)**:target 先做 agent SFT(2,515 条成功轨迹)升到 59.2,再为强化后的 target 重训 engineer → **64.2(+5.0)**;该行内 WebShop shaped **Score 71.5→68.7(−2.8)**是唯一明显下滑的指标(WebShop Succ 与 DBBench 均上升),原文措辞 "a few individual metrics dip slightly"。
- Reflection 55.8(success@2 累积协议,原文明确 "not ranked against single-episode methods")。
- Fig 1(matched-baseline reward change 均值):Self-Refine −3.3、Kimi +0.1、DeepSeek +1.0、Qwen397B +1.1、GLM-5.2 +3.7、Harness-R1 +7.0——注意此图口径是 reward change,与 success 表不同。

## 对我们论文的用法
- **刀⑤折断处(predictor 凭什么可信)**:三层回答的第 3 层引本篇——同预算下 prompted 旗舰在 held-out 上均值为负(Qwen3.5-397B −4.3±2.5、DeepSeek −0.4±3.6,跨 seed 横跨零点),outcome-trained 9B +8.9±1.5 全 seed 为正。**引用时写 Qwen3.5-397B,不要写 GLM-5.2**;GLM-5.2 在主表里其实是旗舰中最好的(48.8),写错会被作者/审稿人一眼抓住。
- **L4 设计的模板**:同为 9B、同为"重跑结果当标签"、同为 SFT→(可选)RL;它的 SFT-only 46.4 vs RL 53.6 提示我们 L4 若只做 SFT predictor,要预期"有增益但不封顶",预留 RL 版为第二篇。
- **转导性 limitation 的接续**:related work / discussion 里点明:它的 reward 在挖失败的同批任务上重跑(自认 transductive),我们的标签与评估全在 held-out——既是差异化也是对它 future work 的直接回应。
- **H.3 案例入 intro 弹药库**:Gemini-3.5-Flash 21/39 patch 降分,和 AHE 的 11.8% precision 并排,构成"会改≠会预见"的双证据。
- **成本论证**:单节点 8×H800 完成 SFT+GRPO → 我们只训 predictor(不训 editor、无环境内 RL rollout)开销更小,写 feasibility 段可对比。
- 分寸:它的 +9.3 主数字是 same-batch 口径(转导),held-out 口径是 +8.9;引用时分清两个数的协议,别混用。

## 提案陈述核对
| 提案说法 | 属实/有出入 | 实际与出处 |
|---|---|---|
| Shuai Shao 等,通讯 Weinan Zhang 组;上交+小红书,8 月 3 日 | 属实 | 作者页:Shao/Zhang 共一;通讯 4 人(Jiao、Lu、Liu、**Weinan Zhang**);SJTU+小红书(实习)+东南大学;arXiv v1 2026-08-03 |
| RL 训一个 9B 专职 harness editor | 属实 | §3.2:独立 Qwen3.5-9B engineer,冷启动 SFT + online GRPO,target 冻结,只更 engineer 参数 |
| WebShop/ALFWorld/DBBench 共 1300 测试题,任务级不相交 held-out | 属实 | 附录 D Table D.1:test 500+500+300=1,300;任务先划分再采数据,SFT/RL/val/test 不相交 |
| 44.3%→53.6% | 属实 | Table 1 等权平均(+9.3pp) |
| 六个旗舰当 prompted editor 全输:GLM-5.2 48.8%、GPT-5.5(SFT 老师)47.9%、Qwen3.5-397B 45.8% | 属实 | Table 1:六旗舰 44.3–48.8 全 < 53.6;GPT-5.5 确为 SFT teacher(附录 B.1);另三家 Kimi 45.3 / DeepSeek 45.9 / Gemini 44.3 |
| held-out patch 实验(3 seeds):trained +8.9±1.5;**GLM-5.2 −4.3±2.5**;DeepSeek −0.4±3.6 | **有出入(归属错误)** | Fig 4a + Table F.1:+8.9±1.5 与 −0.4±3.6 正确,但 **−4.3±2.5 是 Qwen3.5-397B**;GLM-5.2 未参加 held-out 实验。entry_point §2.1 第 3 层与 story_contribution 刀⑤引用处需同步改写为 Qwen3.5-397B(或加引 H.3 的 Gemini −6.2pp 案例) |
| SFT 单独 46.4、加 GRPO 到 53.6 | 属实 | Table 1:supervised-only 46.4;正文称 RL 高出 7.1 点 |
| 生命周期消融:行动前拦截+失败后恢复各值 3-4 点,另两个钩子≈0 | 基本属实(数值微调) | Fig 4b/Table G.1:−3.9 / −3.3;另两个是 −0.9 / −0.6(说"≈0"略过头,写 "≤1 点"更稳);且作者声明效应条件性、不可加总 |
| 迁移:训练好的 editor 搬 20 个目标模型平均 +7.06,63 组合 56 正 | 属实 | §4.3 + Table E.1:20 个未见 target 平均 +7.06pp,每 target 平均全正;63 组合 56 正 4 平 3 小负(≤2.0);注意测的是 editing policy 迁移(每 target 现生成 patch),非固定 patch 重放 |
| **DBBench co-evolution 掉 2.8** | **有出入(benchmark 错误)** | Table 1 co-evolution 行(Agent SFT + Harness-R1):**DBBench 是涨的(63.7→65.7,+2.0)**;掉 2.8 的是 **WebShop shaped Score(71.5→68.7)**。story_contribution §2.7 "难看数字照报"的例证要改成 "Harness-R1 报 co-evolution 下 WebShop Score −2.8" |
| Reflection baseline 55.8(cumulative success@2,不可直接比) | 属实 | §4.1 评测段 + Table 1 注:两 episode 累积协议,不与 success@1 行排名 |
| limitations 自认训练奖励是转导的(patch 分数在挖失败的同批任务上重跑) | 属实 | §3.1 "same-batch, transductive objective";§5 Limitations "ties the signal to the tasks used to mine failures",future work 提出用 held-out 表现显式抗 regression |
| 它 future work 提多轮 co-evolution | 属实 | §5:"iterate this into multi-round co-evolution that alternates updates to the target agent and the harness engineer" |
