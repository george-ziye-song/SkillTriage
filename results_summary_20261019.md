# SkillTriage 实验结果汇总（2026-10-19，组会用）

> 范围：Phase 13 – Phase 17（2026-09-24 → 10-19）全部已出的数。每个数都有台账条目（`runs/analysis/canonical_numbers.json`）或 JSON 来源；每节先写 setting，再写数。**所有"差距"按用户要求以 SkillOpt 原版为基准（同 seed 配对），− init 只作参考。**
> 一句话：story 是"梯度侧批了、验证侧没批"；交付物是 Table 1（同预算、两个场地、3 seed、held-out 终点）。目前 SSB 上还没有任何验证侧改动显著赢过原版 SkillOpt；SearchQA 上段式 gate 3/3 小正（均值 +0.85pp）但线上核对说那里的判决是噪声。

---

## 〇、先看结论（给汇报用）

| 问题 | 答案 | 证据节 |
|---|---|---|
| SkillOpt 原版复现了吗 | 复现了：9B executor no-skill 9.78 vs 论文 9.3；原版 35B 臂在我们的 SSB 上 − init +3.2 / +5.2（seed 44/45，开 caching 协议） | §1.5、§2.1 |
| 原版 gate 的问题是什么 | 参照用缓存的赢家分 → 几乎全拒（B2 2/12、B3 1/12、B12c 0/12）；k=1 的判决对 true Δ 的符号只有 0.62 的平衡准确率；参照改成当步重测后 k=1 又变成噪声接受器（接受率 ≈40–50%） | §3.1、§3.2、§4.2 |
| 加 k 行不行 | SSB 行（k=32 平衡准确率 0.86–0.95，代价 3.5 倍一步 token；期望真实增益 G(k) 在 k=4 速度最高）；SearchQA 不行（候选效应 0.6pp 级，gate 怎么调都不值钱） | §3.1、§3.3 |
| 段式 gate（攒 3 步再判）赢了吗 | **不定，且没有任何验证侧改动赢过带 slow update 的原版**。SSB（10-20 全测完）：E3 段式 − 原版 +0.3 / −3.6 / −3.1；同条件(无 slow update)− Bns +3.4 / −2.4；k 系列 k=2 +2.9 > 段式 +2.1 > k=4 0.0（k=4 三 seed 都最差）；SearchQA：段式 − 原版 +0.2 / +0.8 / +1.5（3/3 正），但段末判决对真值的平衡准确率只有 0.46，累积比 1.06 —— 线上不成立 | §2、§3.4 |
| 换 optimizer（SkillCome 式对比反思）能不能把候选做大 | 不能（SearchQA 9B）：候选 \|Δ\| 中位 0.62pp = 原版 | §4.6 |
| 最大的测量陷阱 | (a) 数据集被 executor 改写（已沙箱）；(b) 环境缺 pandas；(c) vLLM 没开 prefix caching → 长 skill 的"超时税"是 server 配置的税（Bseg44v2 超时 42 → 3 条）；(d) slow update 每 2 步 force_accept，单独值 ≈ +2pp | §1.6、§4.3、§4.4 |

---

## 一、Setting 总表（每个实验都引用这里的编号）

### 1.1 场地

| 场地 | 切分 | executor 任务形式 | 指标 | held-out 协议 |
|---|---|---|---|---|
| **SSB**（SpreadsheetBench verified 400） | train 80 / val（selection）40 / test 280；test 剔除 DIRTY35（35 道被 executor 改写过的脏题）→ **245 题** | 多轮代码 agent，`env.mode=multi max_turns=30`，exec_timeout 训练 1800 s / 评测 600 s，T=0.7 | hard（通过率 %） | test 280 × k=8，配对 sign-flip N=20000，**与同日 init 配对**；两口径：剔超时（infra 行剔除，Phase 14 口径）/ 含超时（infra 计 0） |
| **SearchQA**（SkillOpt 官方切分） | train 400 / val 200 / test 1400；另有 ho400（test 前 400 题）做真值 | 单轮 QA（检索文档给定），EM | EM % | test 1400 × k=8；真值用 test 400 × k=8（SE 中位 0.7pp） |
| LiveMath | 125 题 | 单轮选择 | 通过率 | 已退出 gate 场地：增益全是 meta hack（"One of the remaining options is correct…"） |

### 1.2 模型与服务

- executor：Qwen3.5-4B（所有场地）。optimizer：Qwen3.5-35B-A3B（SSB 的 B 系列臂，TP=2）或 Qwen3.5-9B（SSB 的 A 系列、SearchQA 全部）。vLLM 0.19.1，thinking 关，T=0.7。
- **prefix caching**：训练链一律关（与历史一致）；**held-out 自 10-14 起统一开**（标签 `x17pc_`），因为关着时 30 轮 harness 每轮重 prefill 20–27k token 的 skill，长 skill 的超时几乎全是这个造成的（§4.3）。Phase 14/16 的旧 held-out 是关 caching 测的，只用于当时的配对，本文 Table 1 以开 caching 的数为准。

### 1.3 链（SkillOpt harness）

| 项 | SSB | SearchQA |
|---|---|---|
| 步数 | 12（train 80 / batch 40 → **2 步一个 epoch** × 6 epoch） | 40（10 步 / epoch × 4） |
| 每步 | 40 道训练题 rollout → 反思（minibatch 2 / 8）→ 提出 ≤edit_budget 条 op → 候选 skill → gate | 同 |
| edit_budget | 4，cosine 衰减到 2（实际 4,4,4,4,3,3,3,2,2,2,2,2）；B12 为 12 → 2 | 4 → 2 |
| gate（原版） | selection = val 40 题 × k=1，严格 >，**参照 = 缓存的上次赢家分** | val 200 × k=1，同 |
| slow update（原版） | **每个 epoch 末 = 每 2 步**一次，8 样本纵向比较，force_accept 写入 skill 的一个固定字段 | 每 10 步 |
| step_buffer（原版 memory） | 每 epoch 清空 → SSB 上被拒 op 最多再被看到 1 步 | 9 步 |

### 1.4 臂的定义（名字 → 规则）

| 臂 | optimizer | gate 规则 | 参照 | slow update | memory | 备注 |
|---|---|---|---|---|---|---|
| **A1/A2/A3**（SSB） | 9B | 原版 | 缓存 | 有 | 原版 | seed 43/44/45 |
| **B1/B2/B3**（SSB） | 35B | 原版 | 缓存 | 有 | 原版 | = "SkillOpt 原版"列 |
| **Bns44/45**（SSB） | 35B | 原版 | 缓存 | **无** | 原版 | 与 E3 同条件的原版基线（10-18 跑完，held-out 待） |
| **B12c**（SSB） | 35B | 原版，edit_budget 12 | 缓存 | 有 | 原版 | "一步塞多条"的干净对照 |
| B12（SSB，污染） | 35B | 逐步，edit_budget 12 | **当步重测 k=1** | 有 | 原版 | 多了参照重测，只作旁证 |
| **Bseg43**（SSB） | 35B | 段式 v1：3 步一段，前 2 步盲收，段末 C3 vs S0 各 k=3；输了整段回滚 S0 | 段起点缓存 k3 | 有 | 原版 | seed 43 |
| **Bseg44v2/45v2**（SSB） | 35B | 段式 v2：段起点**新鲜**重测 k3；输了先归因（C1、C2 各 k=3，回滚到 {S0,C1,C2} 最好的）；每步参照重测 | 新鲜 | 有 | 原版 | seed 44/45 |
| **E3 bseg3**（SSB，v3） | 35B | 段式 v2 + 归因改 racing（k 4→8→16，\|d\|≥2SE 停，否则 undecidable）+ 每步参照重测 | 新鲜 | **无** | **验证侧账本**（不随 epoch 清空，每条 op 一行带判决/d/SE/k） | seed 44/45/43 |
| **E3 bstep_k2 / bstep_k4**（SSB，v3） | 35B | 逐步，候选与参照各新鲜采 k=2 / k=4，严格 > | 新鲜 | 无 | 账本 | k2 与段式等预算；k4 = 不计成本上限 |
| **SQ_A1/A44/A45**（SearchQA） | 9B | 原版 | 缓存 | 有 | 原版 | = SearchQA 原版列 |
| SQ_B1（SearchQA） | 35B | 原版 | 缓存 | 有 | 原版 | 35B 在 SearchQA 不如 9B |
| **SQbstep43/44/45** | 9B | 逐步 k=1 | **当步重测** | 有 | 原版（10 步 epoch） | "原版 + 参照重测"列 |
| **SQbseg43/44/45** | 9B | 段式 v2（归因 k=3，早停关） | 新鲜 | 有 | 原版 | |
| **SQb12_43/44/45** | 9B | 原版，edit_budget 12 | 缓存 | 有 | 原版 | |
| **SC43**（SearchQA） | 9B，**SkillCome-lite**：每题 8 条轨迹，有成有败的题走"对比 analyst"（先找成功 vs 失败轨迹的关键分歧） | 原版 | 缓存 | 有 | 原版 | 提案侧实验（E4） |

### 1.5 复现检查（Phase 13，装 pandas 之后）

| 项 | 我们 | 论文 |
|---|---|---|
| 9B executor，single，no-skill，SSB 280 题 | 9.78 % | 9.3 % |
| 4B executor multi（我们的协议）init / no-skill | 19.6 / 20.5 %（initial skill 效应 ≈ 0；harness multi 比 single +16pp） | — |

### 1.6 曾经的测量错误（都已修，写在这里防止旧数被引用）

1. **executor 改写数据集**：root 无视 chmod，GPFS 无 chattr → 13 道题被写坏 → DIRTY35 剔除 + 沙箱补丁 + 数据集门（逐字节校验）。
2. **venv 没有 pandas**（直到 09-25）：Phase 13 前的 SSB 数全是没 pandas 的环境；之后全部重跑。
3. **prefix caching 没开**（直到 10-14）：长 skill 的超时税是假的（§4.3）。
4. **slow update 在 SSB 上每 2 步一次、不过 gate**：单独值 ≈ +2pp（§4.4）；E3 三臂关了它，原版列带着 → 目前 E3 vs 原版的差距偏向原版 ~2pp，Bns 基线补上后才公平。

---

## 二、Table 1 草案（− SkillOpt 原版，同 seed 配对，sign-flip p；− init 作参考）

### 2.1 SSB(35B optimizer,4B executor,test 280 × k=8 剔 DIRTY35,开 caching 协议,同日 init 17.43;10-20 全部终点测完,`runs/analysis/phase17_pc_audit.json`)

**− init(参考列)**:

| 臂 | seed 44 | seed 45 | seed 43 | 均值 |
|---|---|---|---|---|
| 原版 SkillOpt(k=1 参照缓存 + slow update) B | +3.19(0.012) | +5.24(0.000) | +4.15(0.003) | +4.19 |
| 原版 − slow update(Bns) | +0.05(1.000) | +4.04(0.000) | 未跑 | +2.04 |
| 原版 + edit_budget 12(B12c) | +2.05(0.055) | — | — | |
| 段式 v2(Phase 16,带 slow update) | +4.71(0.001) | +4.03(0.002) | +4.52(0.000) | +4.42 |
| E3 段式 + racing + 账本(无 slow update) | +3.46(0.009) | +1.65(0.183) | +1.05(0.398) | +2.05 |
| E3 逐步新鲜 k=2(等预算) | +2.13(0.099) | +3.47(0.010) | +3.22(0.014) | +2.94 |
| E3 逐步新鲜 k=4 | +0.10(0.963) | +1.39(0.248) | -1.44(0.188) | +0.02 |
| E3 逐步新鲜 k=32(跑中) | 待 | — | — | |

**− SkillOpt 原版(同 seed 配对;左 = 带 slow update 的 B,右 = 不带的 Bns)**:

| 臂 | seed 44:− B2 / − Bns44 | seed 45:− B3 / − Bns45 | seed 43:− B1 |
|---|---|---|---|
| 段式 v2(Phase 16) | +1.52(p=0.183) / — | -1.21(p=0.315) / — | +0.38(p=0.727) |
| E3 段式 + racing + 账本 | +0.27(p=0.792) / **+3.41(p=0.004)** | -3.59(p=0.002) / -2.40(p=0.026) | -3.09(p=0.007) |
| E3 逐步 k=2 | -1.07(p=0.327) / **+2.08(p=0.026)** | -1.77(p=0.124) / -0.57(p=0.632) | -0.92(p=0.393) |
| E3 逐步 k=4 | -3.09(p=0.008) / +0.05(p=1.000) | -3.85(p=0.001) / -2.66(p=0.021) | -5.59(p=0.000) |
| B12c | -1.14(p=0.329) / — | — | — |
| slow update 本身(Bns − B) | -3.14(p=0.005) | -1.20(p=0.304) | — |

E3 内部:段式 − 逐步 k=2 = +1.34(p=0.197) / -1.82(p=0.081) / -2.17(p=0.037);k=4 − 段式 = -3.36(p=0.003) / -0.26(p=0.782) / -2.50(p=0.022)。

**读法(10-20)**:
1. **带 slow update 的原版 SkillOpt 是 SSB 上最好的臂**(三 seed 均值 +4.2),没有任何验证侧改动显著赢它;最好的只是持平(E3 段式 seed 44 +0.27、Phase 16 段式 seed 43 +0.38)。
2. **同条件(都不带 slow update)比**:seed 44 上 ours 赢 Bns(段式 +3.4 p=.004、k2 +2.1 p=.03),seed 45 上 Bns 赢(段式 −2.4、k2 −0.6)—— Bns44 收了 4 条 edit 却 ≈ init,Bns45 只收 1 条却 +4.0:**单条链的结果方差(2–4pp)和臂间差同量级**,3 对 seed 定不了 ±2pp 的事。
3. **k 系列(都是新鲜参照,无 slow update)**:k=2 均值 +2.9 > 段式 +2.1 > **k=4 均值 0.0**;k=4 在三个 seed 上都最差(vs 原版 −3.1 / −3.9 / −5.6)。k=4 的接受里一半 observed d 只有 0.6–1.9pp(k=4 的 SE≈4.4pp),收进去的是噪声级 edit,终点 20–40KB。**"加 k 就行"的离线预测(G(k) 在 k=4 最优)线上没有兑现**,k=32 在跑(前 3 步全收,观测 d 2.0–2.6pp)。
4. slow update 本身的价值:seed 44 +3.1(p=.005)、seed 45 +1.2(ns)、B12c 单独 +2.05 —— 一个不过 gate 的字段贡献了原版增益的一半以上。
5. E1 终点重判对 ours 九链跑中(GPU 1),能救回多少待报。

### 2.2 SearchQA（9B optimizer；test 1400 × k=8；init 66.75 %；`runs/analysis/phase17_sq_endpoints.json`）

| 臂 | seed 43：− 原版 A1 | seed 44：− 原版 A44 | seed 45：− 原版 A45 | − init（43 / 44 / 45） |
|---|---|---|---|---|
| **原版 SkillOpt**（A） | 0 | 0 | 0 | +3.57 / +4.08 / +1.92（都 p<.01） |
| 原版 + 参照重测 k=1（bstep） | −0.40（p=.37） | **+2.76**（p<.0001） | −0.43（p=.41） | +3.17 / +6.84 / +1.49 |
| **段式 m=3**（bseg，归因 k=3） | +0.23（p=.62） | +0.81（p=.08） | **+1.52**（p=.004） | +3.80 / +4.89 / +3.44 |
| 原版 + edit_budget 12（b12） | +0.75（p=.08） | −0.88（p=.06） | **+2.50**（p<.0001） | +4.32 / +3.20 / +4.42 |
| 35B optimizer 原版（SQ_B1） | −2.06（p=.0001） | — | — | +1.51 |
| SkillCome-lite optimizer（SC43） | 停（§4.6） | — | — | — |

**读法**：段式 − 原版 3/3 为正，均值 +0.85pp，只有 seed 45 显著；其它改动方向不一致；seed 间方差（bstep +1.5 ~ +6.8）大于臂间差。线上核对（§3.4）说这里的段末判决是噪声，+0.85 不能归到"判得准"。

---

## 三、gate 的测量（为什么判不准、加 k 行不行）

### 3.1 k-sweep（Phase 15）：gate 判决对 held-out 真值符号的平衡准确率

- **Setting**：候选 + parent 在 val 上各重采 32 次，bootstrap 出 k∈{1,…,32} 的"候选 k 次均分 > parent k 次均分"的概率；真值 = held-out（SSB test 280 × 8；SearchQA test 400 × 8）的 Δ 符号；平衡准确率 = (TPR+TNR)/2。候选来自真实链（SSB 20 个、LiveMath 36、SearchQA 78）。

| k | SSB | LiveMath | SearchQA | gate token ÷ 原版一步（SSB / LM / SQ） |
|---|---|---|---|---|
| 1 | 0.62 | 0.62 | 0.61 | 0.11 / 0.36 / **1.43** |
| 4 | 0.72 | 0.68 | 0.66 | 0.44 / 1.43 / 5.7 |
| 8 | 0.77 | 0.71 | 0.69 | 0.89 / 2.85 / 11.4 |
| 32 | 0.86–0.95 | 0.75 | 0.72 | 3.55 / 11.4 / 45.8 |

- 参照缓存口径（原版）：SSB 0.52、SearchQA 0.54–0.56（缓存的赢家分带选择偏差 → 几乎全拒）。
- LiveMath 的 0.75–0.80 全靠 meta 题；非 meta 题任何 k 都是抛硬币 → 退出。
- SearchQA 的真值 SE 0.72pp、候选 \|Δ\| 中位 0.62pp，所以"双噪声"理论上限本身就低；gate k=1 已是一步的 1.43 倍。

### 3.2 G(k)：每次判决的期望真实增益（Phase 17 §1.2；`runs/analysis/phase17_gk.json`）

- **Setting**：G(k) = mean_c a_c(k)·Δ_c（a_c = 参照新鲜、k 次采样下被收的概率；Δ_c = held-out 真值），G_oracle = mean max(Δ,0)，速度 = G/(1+C(k))。

| 场地 | G_all | G_oracle | 原版（参照缓存 k=1） | k=1 | k=4 | k=8 | k=32 |
|---|---|---|---|---|---|---|---|
| SSB | −0.09 | +0.87 | **+0.00**（0%） | +0.29（33%；速度 .259） | **+0.51（58%；速度 .350，最高）** | +0.63（72%；.332） | +0.78（89%；.171） |
| SearchQA | −0.38 | +0.27 | +0.02（7%） | +0.04（16%） | +0.11（40%） | +0.13（49%） | +0.16（60%） |

- SSB：原版 G≈0；参照新鲜 k=4 是速度最优点。SearchQA：完美 gate 每判决也只值 +0.27pp。

### 3.3 累积（攒 3 步）的离线证据与线上核对

- 离线（Phase 16 §1.3，SearchQA SQ_A1/B1 的接受态之间配对）：相隔 3 步 \|Δ\| 中位 2.09pp vs 相隔 1 步 0.84pp（比 2.48）；TPR：累积 3 步 + k3 = 0.887 > 单步 + k32 = 0.809（**同口径 TPR**；只有正对，TNR 测不出）。
- **线上**（§3.4）：真实段式链里 \|C3 − S0\| 中位 0.56pp vs \|C1 − S0\| 0.53pp（比 **1.06**）—— 累积不成立；离线那组是被接受态之间的配对，有 survivorship。

### 3.4 V1 线上核对（Phase 17 §二；`runs/analysis/phase17_v1_online.json`）

- **Setting**：SearchQA 三条段式链（SQbseg43/44/45）每次段末判决（keep/rollback）对真值 sign(C3 − S0)（test 400 × 8）；n=37。
- 平衡准确率 **0.46**（TPR 0.35 / TNR 0.57）；双噪声理论一致率 0.64；真值可分辨（\|Δ\|>2·SE，n=5）的 5/5 全对。
- 归因（V5）：三方真值齐的 4 次回滚选对 2/4（三方差都 <2pp，racing 到 k=16 也分不开）。
- 结论：SearchQA 上段末判决对 0.5pp 级效应是噪声；story §一 的"累积尺度"在 SearchQA 真实链上不成立。SSB 的效应是 3–5pp 级，E3 的终点才是关键。

### 3.5 其它离线 vs 线上（Phase 17 §二）

| 项 | 离线 | 线上 |
|---|---|---|
| V4 gate 成本（÷ 原版一步，含单侧 selection） | SearchQA k=1 1.43× | 逐步臂 1.36 / 1.35 / 1.34×；段式臂 gate 2.75× + 归因 2.4–3.3× = 每步 5–6× |
| V7 重提率（被回滚/拒的 op 后来被重提） | 预期 SSB 段式 >0 | SSB 段式 2/32（内容相似 0）；逐步臂反而 5/28、3/32 → memory 是补全方法不是提分 |
| V8 段失败率 | SSB 1/3 | SSB 0.25/0.25/0.5；SearchQA 0.69/0.54/0.69 |
| V9 每接受步长 | 5–12KB | SSB 4.5–11.8KB；SearchQA 2.5–4.2KB |
| E1 best-of-chain（终点用 val k=8 重判）回放 | — | SQ_A1：选中真最好 0.58（随机 0.12），期望 +0.50pp；SQ_B1 0.48 / +0.18 → 上线 |

---

## 四、机制发现（每条带 setting）

### 4.1 参照缓存 vs 当步重测

- 原版（缓存赢家分）：SSB 接受 B2 2/12、B3 1/12、B12c 0/12；SearchQA SQ_A44 4/40、A45 2/40、SQb12 2–5/40。
- 当步重测 k=1（B12、SQbstep）：接受率回到 ≈40–50%（B12 9/12，SQbstep 15/40、13/40、15/40）—— 对称噪声下 k=1 比两次抽样 = 噪声接受器；B12 终点比 init 差（含超时 −2.85pp，关 caching）。参照重测只在 k 够大时是净改进。

### 4.2 一步塞多条 = 攒 3 步？

- B12c（原版 gate + budget 12）：0/12 接受，终点 ≈ init（+2.05 全来自 slow update）。原版 gate 把塞 12 条和塞 4 条一样挡在门外 → 约束在 gate 不在预算。
- SearchQA b12 − bseg：+0.5 / −1.7 / +1.0，方向不一致。

### 4.3 超时税 = 没开 prefix caching（10-14）

- **Setting**：同一 56KB 链状态，test 400 × 1 draw：关 caching 662/642 s、超时 10/8 条；开 239/239 s、1/1 条；命中率 92%。
- SSB held-out k=1（280 题）：Bseg44v2 超时 42 → **3**，B12 70 → **4**，hard 不变。
- 后果：Phase 14/16 的"含超时口径"被夸大；held-out 协议统一开 caching 重测（§2.1）。

### 4.4 slow update 的价值（10-17）

- B12c：0 个 edit 通过 gate，终点 = init + slow update 字段（2.8KB），held-out − init **+2.05**（p=.053）。
- E3 三臂按决定关了 slow update（它是不过 gate 的改动通道、落在段中间，段式/逐步不对称）；原版列带它 → 需要 Bns 基线（10-18 跑完，held-out 排队）。

### 4.5 memory 与 racing（E3 v3）

- 账本：不随 epoch 清空，每条 op 一行 `[step i | seg j] 标题 — 判决 (d, SE, k)`，段末改标；烟测与正式链都验证了跨 epoch 可见。
- racing 归因（k 4→8→16，\|d\|≥2SE 停）：E3 seed 45 段 1 灾难级（C1 −6.9±3.1 在 k=16 判坏、C2 −8.1±4.0 在 k=4 判坏 → 回 S0）；段 2/3 与 seed 43 段 3 的候选差都 <2pp，到 k=16 仍 undecidable，按点估计处理。代价：段式链 20–28 h（逐步 11–16 h）。

### 4.6 提案侧：SkillCome-lite（E4，10-16）

- **Setting**：SearchQA 9B、原版 gate、seed 43，每题 8 条轨迹，有成有败的题（每步中位 14/40）走对比 analyst；40 步 4.8 h。
- 40 个候选对 parent 的 test 400×8 真值：\|Δ\| 中位 **0.62pp**（= SkillOpt 9B 的 0.62），Δ>0 占 30%（原版 32%）；第 1 步 +6.4pp，之后 39 步 ±1pp 内七成为负。停止规则（<1.5pp）触发 → 停。SearchQA 的瓶颈是候选质量，换 optimizer 没用；Table 1 第二行要换场地（待方法论侧定：LiveMath 重切分或 docvqa/officeqa/alfworld）。

---

## 五、限定与诚实清单

1. SSB 配对只有 3 个 seed，seed 间方差（原版 +3.2 ~ +5.2）与臂间差同量级；±2pp 的效应要 ≥5 对才能定。
2. 原版列带 slow update、E3 臂不带（§4.4）；Bns 基线出来前 E3 行偏向原版约 2pp。
3. 训练链全部关 caching（训练 rollout 超时 13–35%），held-out 开；臂间可比但绝对数带训练侧的超时。
4. 长度未控：段式终点 17–93KB，逐步 11–40KB；长度作为限定报。
5. SearchQA 上所有 ±2pp 以内的差都在 seed 方差里；V1 说判决本身是噪声。
6. E1 终点重判、E3 seed 43/45 的段式终点、k=4 三条、Bns、B1 重测 都在收尾测量队列里（GPU 1，`x17_final_audit.sh`），Table 1 的空格会在 1–2 天内填满。

## 六、在跑 / 排队（10-19 08:10）

- E3 逐步 k=4 seed 43 最后一步（GPU 1）；完了 GPU 1 跑收尾测量：所有未测终点的开 caching held-out → E1 best-of-chain（ours 九链）→ E1 选态的 held-out。
- GPU 5/7 已被别人占用；Bns seed 43 需要 35B（两张卡）+ 4B，等卡。
- 代码与数据：`scripts_ours/`（补丁 `patch_seg_gate_v2/v3/v31.py`、`patch_skillcome_lite.py`），链在 `runs/x14/evolve_*`、`runs/x17/evolve_*`，held-out 在 `runs/rerun/x17pc_*`、`runs/rerun_sq/*`，分析 JSON 在 `runs/analysis/phase17_*.json`，台账 `runs/analysis/canonical_numbers.json`（301 条）。
