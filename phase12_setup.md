# Phase 12 实验设置：SSB 的 no-skill 2×2（开跑前定死）

2026-09-22。执行 `phase12_direcrives.md`。机器 **116**，可用 GPU **3/5/6/7**（3+5 给正在跑的 §三，本项用 **6/7**）。

---

## 〇、我对计划的两处更正 / 补充

### 0.1 "direct chat" 应当用 `env.mode=single`，不是 `max_turns=1`

directives §1.3 把论文口径那一行写成 "`max_turns=1`"。实际上 `mode` 有**三个**取值，
`codegen_agent.py` 的模块文档写得很明确：

```
Two modes:
  - **single**: One LLM call → extract ```python``` block → done.
  - **multi**: Up to max_turns LLM calls; after each, execute code and
    feed errors back for correction.

This matches the official SpreadsheetBench evaluation setting
(LLM generates a Python code block, no function-calling / tool-use).
```

`mode=multi, max_turns=1` 会走 `run_multi` 那条**带执行反馈的**代码路径、只是被截到 1 轮；
而 `mode=single` 走 `run_single`，是"一次调用、不执行、不反馈"。**后者才是论文口径。**
（另注：`adapter.py:38` 的默认值就是 `mode="single"`，是我们的 SSB 配置把它改成了 `multi`。）

→ **本轮 direct-chat 行用 `env.mode=single`。**

### 0.2 "空 skill" 的定义与**加载验证**

`codegen_agent.py:139` 的 `_build_system`：

```python
base = load_prompt("codegen_system", env="spreadsheetbench")
if skill_content.strip():
    base += f"\n\n## Skill\n{skill_content.strip()}"
```

→ **空文件 = system prompt 里完全没有 `## Skill` 段**，这是"no skill"最干净的定义。本轮用**空文件**
（`runs/x4/empty_skill.md`，0 字节，落盘存证）。

directives 提醒的那个坑（`formal/phase0_plain.md`：相对路径导致静默 fallback 到空技能）**反过来也要防**——
我要确认空 skill 真的被加载、而不是某处又塞回了 initial。
**验证方式**：每题都会落盘 `predictions/<task>/target_system_prompt.txt`，开跑后逐字核对
四个格子的 system prompt 是否符合预期（无/有 `## Skill` 段）。这套断言在 Phase 11 §二 救过一次——
当时我的 prompt 补丁打错文件，六个臂差点白跑。

---

## 一、2×2 设计

| | **no skill**（空文件） | **initial skill** |
|---|---|---|
| **direct chat**（`env.mode=single`，论文口径） | `x4_single_noskill` | `x4_single_init` |
| **multi-turn 30**（`env.mode=multi, max_turns=30`，我们现行口径） | **`x4_multi_noskill` ← 最关键** | `x4_multi_init`（重测，已知 T=0.7 = 0.2004） |

**四格全测。** 第四格虽已有数，但重测是对一个引用了几周的数字的复现性检查——
Phase 11 §四 已证明同一个删除、两次都干净的测量能差 **6.02pp（1.85 个标准误）**。

---

## 二、参数（全部写死）

| 项 | 值 | 出处 / 理由 |
|---|---|---|
| 题集 | **held-out 全量 280 题**（`runs/ssb_split_official` 的 test） | directives 硬要求；**绝不用那 44 题的 ≥5/8 集**——它是按 initial 的表现挑的，拿来比 no-skill 就是在一臂上做选择 |
| 采样 | **k=8** | k=1 已经说过三次谎（LiveMath no-skill、SSB L0 id bug、gate 刻度） |
| 温度 | **T=0.7** | 与 SSB 主线一致（`ssb_init` 就是 T=0.7） |
| executor | Qwen3.5-4B | 全项目一致 |
| optimizer | 不参与（`eval_only.py`） | 本项无进化 |
| `--max-model-len` | **131072** | Phase 11 §三 修改 4：32768 会让多轮 agent 必然 400 |
| `env.exec_timeout` | **600**（不改） | 与所有历史 rerun 层口径一致；Phase 11 实测评测臂在 600 下只有 0.7–1.4% |
| 采集顺序 | **外层 k、内层格**，四格在同一次连续会话交错 | Phase 10/11 已证 3 天间隔会造假阳；Phase 11 §二 的标准做法 |
| GPU | **6、7** 各起一个独立 4B server（8004 / 8005） | 与 §三 的 3/5 完全隔离，互不抢 server |
| 验收 | infra 失败率 **<5%**，先报再分析 | 沿用 |

---

## 三、我自己的成本估算（directives 要求先给再跑）

依据 Phase 11 §三 臂C/D 的实测（280 题 × k=8、T=0.7、`mode=multi`、24 workers、单卡）：

| | 每题耗时中位 | 每个 k 目录 | 8 个 k |
|---|---|---|---|
| **multi-turn 格**（实测） | 85 s | 约 30 分钟 | **约 4 小时** |
| **single 格**（估） | 一次调用、不执行不反馈，估 **1/4 ~ 1/6** | 约 5–8 分钟 | **约 1 小时** |

- 两个 multi 格 = 8 小时 · 卡；两个 single 格 = 2 小时 · 卡 → **合计约 10 小时 · 卡**
- 分到 **2 张卡** → **约 5 小时**，与 directives 估的 5–6 小时吻合
- 总采样 4 × 280 × 8 = **8,960 次**

**先跑两个 single 格（快、且能最早回答"我们是不是复现错了"），再跑两个 multi 格。**
但四格仍按"外层 k、内层格"交错，保证时间匹配。

---

## 四、判读（照抄 directives §1.4，不改）

| multi-turn 下的 no-skill | 结论 | 对 SSB 重跑的读法 |
|---|---|---|
| **≈ 20**（与 initial 齐平） | harness 吃掉了 skill 的全部价值 | 重跑即使仍零增益，**只能**读成"这个 harness 下没有空间" |
| **≈ 10**（接近论文 9.3） | skill 有价值、有空间 | 重跑结果**可以**按原计划读 |
| **> 20** | initial skill 有害 | 强发现，单独立项 |
| direct chat 两格也无差别 | 我们的 initial 可能不是论文的 s₀ | 停下来重议起点文件来源 |

---

## 五、产出

| 路径 | 内容 |
|---|---|
| `runs/x4/empty_skill.md` | 空 skill 存证（0 字节） |
| `runs/rerun/x4_{single,multi}_{noskill,init}/k1..k8/` | 四格轨迹 |
| `runs/x4/manifest.json` | 四格的 skill md5、mode、预期 system prompt 特征 |
| `runs/analysis/phase12/noskill_2x2.json` | 分析结果 |

结果写入 `phase12_results.md`，**与 §三 的 SSB 重跑结果合在一起读**（directives §1.4）。
