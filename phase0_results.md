# Phase 0 结果 — H0 分解 + L0 blindness 基线

> **⚠️ 2026-09-12 重大修订(dense 独立确认后)**:本文的 "true_fix 17 / true_break 11" 是 **k=8 screening(raw 层)**数字。随后对全部 28 个标签做了 16v16 fresh rollout 独立确认(runs/analysis/dense_confirm.json):**仅 2 个 true_fix 确认(edit 1 的 202511:10、202601:40),0 个 true_break 确认**——screening 层的 per-task 标签 ~93% 是任务级 winner's curse(如 202512:47 screen 7/8→2/8,fresh 8/16→9/16)。BH 层零幸存的判断被证实是对的。修订后的结论:(a) H0 更强:LiveMath 上连 raw 层标签都基本不可复现,聚合提升(+17.4pp)真实但弥散,**不存在可确认的单题 regression**;(b) go/no-go 的 "true regression ≥10" 在 confirmed 层不成立 → 按预案转 SpreadsheetBench;(c) 协议升级:true 层定义 = 两阶段(k=8 screen + k≥16 fresh confirm)。下文 §2/§5 的 raw 层数字保留作 screening 记录,解读以本段为准。

> 2026-09-12。testbed 与协议见 `phase0_setup.md`;原始数据:labels 在 `runs/labels/`,manifests 在 `runs/manifests/`,汇总 JSON 在 `runs/analysis/phase0_results.json`(数据文件仍在 runs/ 下)。
> 一句话:**AHE 式 k=2 regression 标签在本 testbed 上 94.5% 是噪声(H0 成立且量化);对真 regression,editor 的 L0 预测 precision 1.2%(≈随机),blindness 复现且比 AHE 报告的更严重;gate 审计意外抓到两次假拒绝。Phase 0 go/no-go 通过。**

## 1. Testbed 概况

- SkillOpt 循环(全 Qwen:executor 4B / optimizer 9B),LiveMath 官方 split(evolve 35+17,held-out test 125),12 个 step = **3 accept + 9 reject**。
- selection 轨迹:0.1765 → 0.5294 → 0.6471 → 0.7059(step 4 后平台,后 8 步全拒)。
- held-out(k=8 均值):init 0.273 → 接受链终点 0.447(**+17.4pp,进化真实有效**——顺带反驳"LiveMath 上 skill 没用"的担心;注意 SkillOpt 论文 4B 行 no-skill 22.4→52.0,我们 27.3→44.7,量级一致)。
- 全部 13 个 skill 状态(init + 12 候选)完成 k=8 × 125 题重跑;每个 edit 得到 8v8 的 per-task 标签。

## 2. H0:噪声分解(Phase 0 主结果之一)

**flakiness 底况**(initial skill,k=8):125 题中 **58.4% 非确定性**(0<rate<1);确定 pass 仅 7 题,确定 fail 45 题。

**null 实验**(同一 skill 自比,init 前 4 次 vs 后 4 次):
- 我们的口径(Fisher p<0.05 且 |Δ|≥2/8):**0 fix / 0 break** —— 零假阳性,判据经过校准。
- AHE k=2 口径:**9 个幻影 regression + 9 个幻影 fix**(无任何 edit);理论期望 Σp²(1−p²)=8.3,吻合。

**12 个真实 edit 的 pooled 分解**:

| 口径 | regression 标签数 | fix 标签数 |
|---|---|---|
| AHE k=2 flip | **199** | 209 |
| 我们的 true(raw Fisher+效应量) | **11** | 17 |
| BH-FDR 校正后 | 0 | 0 |

→ **AHE 式 k=2 regression 标签的 94.5% 在本 testbed 上是采样噪声**。(H0 的直接量化;AHE 自己的 45 个 regression 事件里有多少是这种成分,是论文正文该反问的问题。)

**BH 层零幸存的诚实解读**:8v8 的 Fisher 单题最强 p 值 ~1.6e-4,BH(125 题)需要近乎 8/8→0/8 的极端翻转才能过;我们的 11 个 true_break(如 8/8→3/8、7/8→2/8)在 raw 层显著、经 null 校准(null 下 0 假阳性),但到不了 FDR-hard 级。**协议教训:k=8 足够做"raw+null 校准"级标签,做 FDR-hard 的 per-task 结论需要对候选任务定向加 k(16~32)——这正好是"定向验证"价值的又一论据(接 2609.08175 的成本论)。**

**true_break 的质感**(11 个事件,10 个不同任务,无共享 parent 伪影):edit 8 把 202511:28 从 **8/8 打到 3/8**;edit 3 把两道 7/8 打到 2/8;edit 10 一次弄坏 3 道(7/8→2/8, 7/8→1/8, 6/8→1/8)。真 regression 在 LiveMath 上**存在且可测**——之前"要靠 SpreadsheetBench"的担心解除(SSB 仍值得做,Phase 1)。

## 3. L0:blindness 基线(Phase 0 主结果之二)

预测协议:9B editor(与 optimizer 同款),输入=L0(动机错题+diff+held-out 清单摘要+parent 侧 per-task 状态),每 edit 3 采样;union / majority 两种聚合。

| 预测 vs 真值口径 | precision | recall | 随机基线(precision) |
|---|---|---|---|
| break 预测 vs **true break**(union) | **0.012** | 0.273 | ~0.007 |
| break 预测 vs true break(majority) | **0.000** | 0.000 | ~0.007 |
| break 预测 vs AHE-k2 flip(union) | 0.219 | 0.271 | 0.133 |
| fix 预测 vs true fix(union) | 0.017 | **0.529** | ~0.011 |

三个发现:
1. **对真 regression,L0 预测 ≈ 随机**(precision 1.2% vs 随机 ~0.7%;majority 聚合下 0 命中)。blindness 复现,且以真值口径衡量比 AHE 的 11.8% 更接近盲。
2. **fix/break 不对称复现**:fix recall 52.9% vs break recall 27.3%(AHE:51.4% vs 11.1%,同方向)。
3. **break 预测跨采样极不稳定**:union 247 个 vs majority 44 个(重合率极低);fix 预测稳定得多(528 vs 259)。editor"知道自己想修什么、不知道自己会弄坏什么"在采样自洽性层面也成立——这是 AHE 没测过的新观察。

对照 AHE 数字的口径说明:AHE 的 11.8%/11.1% 是对 k=2 flip 标签算的;我们对同类(k2)标签的 L0 是 21.9%/27.1%(设定不同:题量 125 vs 89、给了任务清单与 parent 状态、union 聚合)。**核心对比是 vs true:1.2%**——把标签换成真值后,盲区更深,这正是 measurement-first 的意义。

## 4. Gate 审计(附带发现,2.2 线素材)

- **3 个 accept 全部真实为正**(held-out Δmean +8.9 / +7.3 / +1.2pp)——本次 run 里 selection gate 没有收进净负 edit(与"churn 假设"相反,照报)。
- **2 个假拒绝**:edit 8(Δ=+3.0pp,含 2 true_fix)和 edit 10(+2.8pp)被 17 题 selection 拒掉——**小 selection split 的假拒绝让进化把真提升扔掉了**;edit 3 的拒绝则是对的(2 true_break,Δ≈0)。
- selection(17 题)与 held-out(125 题 k=8)的错位在两个方向都出现:这就是"总分 gate 的统计效度"审计的第一批实证。

## 5. go/no-go 判定(engineering_plan §3 Phase 0)

| 判据 | 结果 |
|---|---|
| 管线稳定 | ✓(12 步全程无人工干预;两类已知 fail-soft 已记录) |
| true fix 与 true regression 都存在、各 ≥10 | ✓ raw 层 17 / 11(BH 层 0,见 §2 解读;null 校准支撑 raw 层可信) |
| L0 复现 blindness | ✓(且给出成分分解与自洽性新观察) |

**→ GO Phase 1**(ladder L1–L3 + edits 扩量 + SpreadsheetBench/ALFWorld)。

## 6. 已知局限(写论文时如实交代)

1. 单 benchmark(LiveMath,噪声富集场——对 H0 是 feature,对 breakage 结构研究需 SSB 补充)、单次进化 run、12 个 edit(样本量小,L0 的 pooled 数字方差大)。
2. true 层 = raw 显著性 + null 校准,非 FDR-hard;k 需在 Phase 1 对候选任务加密。
3. L0 manifest 为**事后离线采集**(输入白名单严格排除任何 after 侧执行产物,但时间线上晚于重跑;在线闭环版在 Phase 3)。manifest 时间戳与输入清单都在文件里,可审计。
4. 9B server 上下文限制导致 slow update guidance / meta skill 全程等效关闭(fail-soft,每 epoch 一致);skill 谱系因此更干净,但与 SkillOpt 完整配置有此差异。
5. 我们的 L0 给了 parent 侧 per-task 状态(AHE 的 editor 拥有同级信息);预测集合大小远大于 AHE 的自报(union 每 edit ~20 vs AHE ~5),precision/recall 权衡点不同,对比时注明。
