# Phase 12 结果：SSB 的 no-skill 2×2

> **⚠ 2026-09-24 勘误**(全文见 `ssb_audit_20260924.md`):① 数据集第二次被 executor 改写,x4_* 受 367-23/56599/18935 三题影响;剔 DIRTY35 后四格 2.86/3.48/20.55/20.28 → 2.79/3.30/19.55/19.40,skill 效应 −0.27→−0.15(p=0.89)、harness 效应 +16.8→+16.1,x5 9B noskill 6.74→6.45、skill 效应 +1.07→+0.91,判定全不变。② **executor 环境从未装 pandas**,而 harness 提示词允许 pandas:single 模式 17.7%(4B noskill)/ 28.3%(4B init)/ 35.3%(9B noskill)/ 28.4%(9B init)的 rollout 直接挂在 import 上;反事实(脚本原样放进有 pandas 的解释器重跑)显示 4B noskill 只多 +0.13pp → **"2.86% vs 论文 9.3%"不是 pandas 造成的**;但有 skill 的臂多 +1.1(4B)/ +2.7(9B)pp → single 模式的 skill 效应被低估约 1-2pp;harness 效应含"第 2 轮换掉 pandas"的环境成分。是否装 pandas 重跑待用户决定。台账旧条目已标 superseded,新值后缀 `_dirty35`。**本文正文数字保留不改。**

> 2026-09-22。执行 `phase12_direcrives.md`，设置见 `phase12_setup.md`。
> **4 格 × 280 题 × k=8 = 8,960 次采样**，13:15–19:07 在 116 的 GPU6/7 上同场交错采集，**32/32 全部通过护栏**。
> 脚本 `scripts_ours/phase12_{run_x4,analyze}.py`；输出 `runs/analysis/phase12/noskill_2x2.json`。

---

## 〇、结论：判读表的**第一行和第四行同时命中**

| | **no skill**（空文件） | **initial skill** |
|---|---|---|
| **direct chat**（`mode=single`，论文口径） | **2.86% ± 0.47** | **3.48% ± 0.58** |
| **multi-turn 30**（我们现行口径） | **20.55% ± 1.74** | **20.28% ± 1.78** |

配对符号翻转置换（n=280，同一批题配对）：

| 对比 | Δ | p |
|---|---|---|
| **multi：initial − noskill** | **−0.27pp** | **0.77** |
| single：initial − noskill | +0.62pp | 0.25 |
| **initial：multi − single（harness 效应）** | **+16.80pp** | **0.0** |
| **noskill：multi − single（harness 效应）** | **+17.69pp** | **0.0** |

> **我们 SSB 的分数几乎全部由 harness 提供，skill 一分没贡献。**
> **一个能看执行报错、重试 30 轮的 harness，把 skill 的全部价值吃掉了。**

---

## 一、这个零结果是**有功效保证**的

| | 配对 SE | **检出门槛**（80% 功效，双侧 0.05） | 实测 |
|---|---|---|---|
| multi：initial − noskill | 0.932pp | **2.61pp** | −0.27pp，95% CI **[−2.09, +1.56]** |
| single：initial − noskill | 0.509pp | 1.42pp | +0.62pp |

**论文口径下 skill 的效应是 9.3 → 23.9 = +14.6pp。** 我们的门槛是 2.61pp——**如果 skill 有论文那个量级的效应，我们会看得一清二楚。** 这不是"没测出来"，是"测出来它不在"。

---

## 二、第四行也命中了：direct chat 两格都远低于论文

| | 我们（`mode=single`，T=0.7，Qwen3.5-4B） | 论文 |
|---|---|---|
| no skill | **2.86%** | **9.3%** |
| initial skill | 3.48% | — |
| SkillOpt 终点 | — | 23.9% |

**我们在论文自己的口径下，no-skill 只有论文的 1/3。** 按 directives §1.4 第四行，这触发"**停下来重议起点文件的来源**"。

两种可能，本轮数据分不开，**必须写成待查**：

1. **模型差异**：论文用的不是 Qwen3.5-4B。4B 在单发代码生成上只有 2.86% 是完全可能的
2. **起点文件差异**：我们的 `initial.md` 可能不是论文的 s₀（Phase 5 §4 已经查出 SkillOpt 的 Figure 4 声称 verbatim 但实为改写，该文件与其发布的 ckpt 对不上）

> **在分清这两条之前，任何"我们复现了 SkillOpt 的 SSB 设置"的表述都不能写。**

---

## 三、它怎么改变正在跑的 SSB 重跑的读法

directives §1.4 已预先写死，这里照录并坐实：

> **重跑即使仍是零增益，也不能读成"SSB 上没有可学的东西"——只能读成"这个 harness 下没有空间"。**

具体地，我们此前的 SSB 主张建立在两个数上：`initial = 20.0`、进化后仍是 `20.0`。现在第三个数补上了：**`no-skill = 20.55`**。三个数一样。所以：

- **"16/16 全拒"不是 optimizer 无能的证据**，它是"**分母为零**"的证据——skill 那一侧本来就没有可动的空间
- 相应地，**phase4 §5.3 关于"SSB 为何没产出好 edit"的因果追问，前提不成立**
- **story 里"我们至今没有一个既干净、又产出过好改动的场地"这句话要改写**：SSB 不是"不干净"，是**这个 harness 配置下它根本不是一个能测出 skill 价值的场地**

---

## 四、口径核验（全部通过）

| 核验项 | 结果 |
|---|---|
| system prompt 断言（每格第一个 k 逐字核对） | **0 次不匹配** |
| no-skill 格的 system prompt | **568 字节，无 `## Skill` 段**（= `codegen_system.md` 本身） |
| initial 格的 system prompt | 2,176 字节，**有 `## Skill` 段** |
| `mode=single` 是否真的单轮 | `n_turns` 分布 **279/280 题 = 1 轮** ✔ |
| `mode=multi` 是否真的多轮 | `n_turns` 分布 1–5+ 轮 ✔ |
| infra 失败率（线 <5%） | single 两格 **0.00%**；multi 两格 **2.41% / 0.40%** —— 全部通过 |
| 题集 | **held-out 全量 280 题**，未用任何按一臂表现挑选的子集 |
| 采集顺序 | 外层 k、内层格，四格同场交错（13:15–19:07 一次连续会话） |

`formal/phase0_plain.md` 记过"相对路径静默 fallback 到空技能"的坑；本轮**反向也防了**——如果空 skill 没被真正加载、或 initial 被悄悄换掉，断言会立刻报 `PROMPT_MISMATCH`。实测 0 次。

---

## 五、一处我对 directives 的更正（已在 setup §0.1 写明）

directives §1.3 把 direct-chat 行写成 "`max_turns=1`"。实际 `mode` 有**三个**取值，`codegen_agent.py` 模块文档写明：

```
- single: One LLM call → extract ```python``` block → done.
- multi:  Up to max_turns LLM calls; after each, execute code and feed errors back.
This matches the official SpreadsheetBench evaluation setting.
```

`mode=multi, max_turns=1` 走的仍是 `run_multi` 那条**带执行反馈**的路径、只是截到 1 轮；**`mode=single` 才是论文口径**（而且 `adapter.py:38` 的默认值本来就是 `single`，是我们的 SSB 配置改成了 `multi`）。本轮用 `mode=single`，`n_turns` 实测 279/280 = 1 轮，更正正确。

---

## 六、顺带纳入台账的 LiveMath 口径对照（directives §1.5）

| | 空 skill | initial | 进化终点 |
|---|---|---|---|
| **我们** | **21.3** | 27.3 | 44.7 |
| **论文** | **22.4** | — | 52.0 |

**这是我们唯一一个复现对得上的口径对照**，应进论文的复现性小节。与 SSB 那边 2.86% vs 9.3% 的落差形成直接对比——**问题出在 SSB，不在 LiveMath**。

---

## 七、待裁决

1. **SSB 的 direct-chat 基线只有论文的 1/3**：是模型差异还是起点文件差异？在分清之前不能声称复现了 SkillOpt 的 SSB 设置
2. **story 与 phase4 的相关表述要改**（见 §三）；改法请方法论侧定，我不自行改 story
3. 正在跑的 **SSB 干净重跑（臂A/B）**结果出来后，必须按 §三 的限定读，**不能**读成"optimizer 无能"

---

## 八、追加实验：§七 待裁决 #1 已解决——**是模型规模，不是起点文件**

> 2026-09-24。`phase12_direcrives` §1.4 第四行触发了"停下来重议起点文件的来源"，
> 当时两种解释分不开。本节用**换 executor 规模**把它们分开。
> 脚本 `scripts_ours/phase12_run_x5.py`；**唯一变量是 executor**，其余（280 题全量、k=8、T=0.7、
> `mode=single`、同一个空文件与 `initial.md`、system prompt 断言）与 §〇 的 2×2 逐项一致。

| executor（direct chat，论文口径） | **no skill** | initial skill | skill 效应 |
|---|---|---|---|
| Qwen3.5-4B | **2.86% ± 0.47** | 3.48% ± 0.58 | +0.62pp（p=0.26） |
| **Qwen3.5-9B** | **6.74% ± 0.79** | 7.81% ± 0.88 | +1.07pp（p=0.21） |
| 论文 | **9.3** | — | （→ SkillOpt 演化后 23.9） |

**no-skill 的模型效应（9B − 4B）= +3.88pp，配对置换 p < 0.0001。** infra 0.00–0.04%，prompt 断言 0 次不匹配。

### 8.1 判读

> **从 4B 换到 9B，no-skill 基线从 2.86% 走到 6.74%，补上了到论文 9.3% 的 72%。**
> **所以那个 1/3 的落差主要是 executor 规模造成的，不是起点文件的问题。**

据此，§七 待裁决 #1 可以结案：

- **"我们的 `initial.md` 可能不是论文的 s₀"这条怀疑，本轮数据不支持**——若起点文件有问题，换模型不会把 no-skill 基线拉上来（no-skill 那一格**根本不读 skill 文件**，它变好只能来自模型本身）
- 剩余的 2.56pp 差距（9.3 − 6.74）用"论文用了比 9B 更大的模型"解释是自洽的，**但我们没有证据，只能写成"与模型规模差异一致"**，不能写成"已复现"

### 8.2 一条顺带加固的结论

**skill 的效应在 9B 上仍然≈0**（+1.07pp，p=0.21）。所以 §〇 那个"initial skill 一分没贡献"**不是小模型的伪影**——换大一号的 executor，它依然不贡献。

（注意口径：论文的 9.3 → 23.9 是**演化后**的 skill，不是 initial skill；我们这里比的是 **initial vs 无**，两者不可直接对齐。）

### 8.3 对 §二 那段表述的修订

§二 原文写"两种可能本轮数据分不开、必须写成待查"。**现在分开了**，该段应改为：

> 在论文自己的口径下，我们的 no-skill 基线随 executor 规模单调上升（4B 2.86% → 9B 6.74%，p<0.0001），
> 与论文的 9.3% 的剩余差距为 2.56pp。**这个落差与模型规模差异一致，不指向起点文件问题。**
> 仍不能声称"复现了 SkillOpt 的 SSB 设置"——我们没有论文所用模型的信息——但**可以声称我们的装置
> 在论文口径下的行为随规模外推是合理的**。
