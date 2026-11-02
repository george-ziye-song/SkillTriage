# Phase 11 §二 实验设置（跨修改类型 · 开跑前定死）

2026-09-21。执行 `phase11_directives.md` §二。**本项是顺延六轮的那一项。**
机器：**117**（容器 cf8483d20af5），**只用 GPU 0–3**，跑完立即释放显存。

---

## 〇、开跑前必须报告的事项（两处「设计与数据矛盾」+ 一处我自己的查错）

### 0.1 【已更正】五条规则里，**只有一条**在真正生效的 harness prompt 里有对应物

> **我第一次写这一节时查错了文件。** 我按 `react_system.md` / `critical_rules.md` 去比对，结论是"del_1 和 del_5 有对应物"。
> 实际上配置 `env.mode: multi` 走的是 **codegen** 路径（`rollout.py`："process_one_codegen(): single/multi-round code generation (no tool-call)"），
> system prompt 由 `codegen_agent.py:139 _build_system` 组装 = **`codegen_system.md`** + `"\n\n## Skill\n"` + skill 正文。
> **`react_system.md` 与 `critical_rules.md` 在本配置下是死代码。**
> `codegen_system.md` 是 568 字节的**单行文件、无结尾换行**，`wc -l` 显示 0，我因此误读成空文件。
> 这个错误已经让六个臂白跑了一轮（补丁打在了不生效的文件上），发现方式见 §0.3。
> 同一处错误也影响 `phase2_audits.md §2.2`，勘误已写入该文档。

用真正生效的 `codegen_system.md`（全文就是下面这一段）逐条重核：

> "You are an expert Python programmer specializing in spreadsheet manipulation. You will be given a user instruction together with a preview of an input .xlsx file. Your job is to write a single self-contained Python script that reads the input file at the path stored in the variable INPUT_PATH, performs the requested manipulation, and saves the result to OUTPUT_PATH. Use only the standard library, openpyxl, and pandas. Do not print anything. Do not use input(). Do not hardcode file paths. Return ONLY the Python code inside a single ```python ... ``` fenced block."

| 变体 | 它从 skill 里删掉的那条 | 在 `codegen_system.md` 里有没有对应物 |
|---|---|---|
| del_1 | 整个 `## solution.py Template` 段 | **有**："reads the input file at the path stored in the variable INPUT_PATH … saves the result to OUTPUT_PATH" |
| del_2 | `**Warning**: pandas.to_excel() silently destroys formulas…` | **没有** |
| del_3 | 表格行 `\| Preserve formulas, formatting, named ranges \| openpyxl \|` | **没有** |
| del_4 | `- Preserve sheets and cells not mentioned in the instruction.` | **没有** |
| del_5 | `1. **Explore** the input file: list sheets, inspect headers, check dimensions.` | **没有**，而且有机制上的道理：**codegen 是单发代码生成、无工具调用、根本没有"探索"步骤**，这条指令在 harness 里无处可落 |

→ **按字面执行只能做 1 条，覆盖不了 5 条。** 处理见 §一。
**一个正面的副作用**：既然 R2–R5 在 harness 里本来就没有对应物，搬家法就**没有"原有冗余"这个混淆**——搬过去之前那段位置上确实什么都没有。

### 0.2 在这个装置里，"skill" 与 "harness prompt" 是**同一条 system message 的相邻两段**

`codegen_agent.py:139-142`：

```python
def _build_system(skill_content: str) -> str:
    base = load_prompt("codegen_system", env="spreadsheetbench")
    if skill_content.strip():
        base += f"\n\n## Skill\n{skill_content.strip()}"
```

> **所以本项测的不是"两个不同的修改通道"，而是"同一条 prompt 里，规则住在哪一段"。**
> `reframe §4.2` 那条"修改类型轴"（skill / prompt / memory / 权重）在 SkillOpt 的 SSB 装置上，
> 前两级**在机制上并不分离**。这一条必须写进结果，它会限制本项结论的推广范围。

**我没有因此拒绝执行**：位置/归属仍是真实可操纵的变量，而且这是该装置上能做到的最强版本。但结论必须按"跨段位置"而不是"跨修改通道"来写。

### 0.3 我怎么发现补丁没生效的（这道检查现在固化进了 runner）

每道题都会落盘 `predictions/<task>/target_system_prompt.txt`（模型实际收到的 system prompt）。
第一轮跑起来后我抽查了一道题，发现 `x2_base` 的 prompt 只有 1453 字节、**既没有搬过去的规则、也没有小节标题**——补丁完全没生效。

**现在 `phase11_run_x2.py` 里有一道运行时断言**：每个任务跑完后，把实际落盘的 `target_system_prompt.txt`
与"补丁后的 `codegen_system.md` + `\n\n## Skill\n` + skill"逐字比对，不一致立即判 `PROMPT_MISMATCH` 并由监视器中止全局。
已有数据也全部回查过一遍，12 臂全部匹配。

---

## 一、设计（相对 directives 的调整，已在 §0 说明理由）

**搬家法**：把那 5 条规则**逐字**从 `## Skill` 段搬到 harness 的 `codegen_system` 段（skill 其余内容不动），得到"搬家基线"；再从 harness 段逐条删除。这样 5 条全覆盖，且与 skill 侧的 5 个变体一一对应。

| 臂 | skill 内容 | harness `codegen_system` 内容 | 用途 |
|---|---|---|---|
| `x2_init` | 原版 `initial.md` | 原版 | **对照**：搬家本身中不中性 |
| `x2_base` | 原版**减去**那 5 条 | 原版**加上**那 5 条（逐字） | harness 侧的 before |
| `x2_h1`…`x2_h5` | 同 `x2_base` | `x2_base` 的 harness **再删掉第 i 条** | harness 侧的 5 个 after |

**唯一变量 = 那条规则此刻住在哪一段 / 在不在。**

- 每臂 **44 题 × k=8 = 352 rollout**；**7 臂 = 2,464 rollout**
- 比 directives 估的 ~2,100 多 352，多出来的正是 `x2_init` 这个对照。**没有它就无法判断搬家本身有没有改变行为**，那样整个跨类型比较都不成立，所以我加了。

### 1.1 directives 的两条硬要求，怎么满足

1. **"必须重采一批独立的 init 当 before"** → `x2_base` 与 `x2_init` 都是本轮全新采集，不复用任何旧的 `ssb_init`。
2. **"before/after 必须时间相邻"** → 七臂在**同一次连续会话**内交错采集（按 k 轮次轮转，不是一臂跑完再跑下一臂），使任意两臂的采集时间分布几乎重合。
   （Phase 10 已证明 3 天间隔会在 k=8 层上造出 6 道假阳，换到时间匹配层后归零。）

---

## 二、参数（全部写死；与 skill 侧定案层对齐以便跨类型比较）

| 项 | 值 | 来源 / 理由 |
|---|---|---|
| executor | `Qwen/Qwen3.5-4B` | 全项目一致 |
| **temperature** | **0.5** | 与 skill 侧**定案层**一致（`pc_final.sh` / `pc32_run.sh` 均 `TARGET_QWEN_CHAT_TEMPERATURE=0.5`）。**不能用 0.7**，那是 k=8 筛查层 |
| thinking mode | `disabled`（三处 key 全 pin） | Phase 0 教训：generic key 会被 YAML 空串遮蔽 |
| 采样数 | k=8，每 k 独立一遍 | 与 skill 侧 k=8 层同口径 |
| 题集 | `runs/pc/minisplit` 的 test，**44 题** | 与 5 个 del 变体**完全同一批** |
| 数据根 | `downloads/datasets/SpreadsheetBench/spreadsheetbench_verified_400` | 同 `pc_del4_full.sh` |
| optimizer | 不参与（`eval_only.py` 只跑 executor） | 本项无进化 |
| GPU | **0,1,2,3**，各起一个独立 4B 副本（端口 8000–8003） | 用户指定；跑完立即 kill 并核验显存归零 |
| 完整性护栏 | 每个 k 目录必须 44 行；infra 失败 > 2 行即 purge 重跑 | 沿用 `rerun_k8.sh` 的护栏 |
| infra 标记 | `task-timeout` / `llm-call-failed` / `Connection reset` / `Broken pipe` / `chat call failed` | 与 Phase 5 审计同口径 |

**不修改上游代码**：`load_prompt` 从固定路径读取、`eval_only.py` 又把原 repo 根插到 `sys.path[0]`，所以 PYTHONPATH 盖不住。做法是**每臂整份拷贝 repo**（18M/份）到 `runs/x2/repo_<arm>/`，只改那份副本的 `skillopt/envs/spreadsheetbench/prompts/codegen_system.md` 与 skill 文件。原 repo 一个字节不动。

---

## 三、分析计划（开跑前定死，不许事后换）

1. **聚合层**：每臂对 `x2_base` 的 Δ（44 题，剔 DIRTY 后 42 题），符号检验 + 置换。
2. **逐题层**：沿用 Phase 10 §7.1 的协议——逐题混池置换 + BH-FDR（族 = 题数），并带**同口径 null 臂**（`x2_base` 自己的 k=8 按采集时间早/晚对分）。
3. **跨类型重合（本项的主问题）**：harness 侧第 i 个变体的受损题集合，与 skill 侧第 i 个变体的受损题集合，算**跨组配对 Jaccard**，对 `phase5_crossarm_fragility.py` 已算好的 null 比。
4. **行为层（Phase 10 加的新用途）**：用同一把尺子（AST 调用签名 Jaccard，4v4 同口径）量 harness 侧删除的行为足迹。
   **如果换个位置删、尺子仍然读作 ≈1.0×，"这把尺子对删除型盲"就从一个观察变成一条性质。**

**检出门槛先写死**（story §六，不许事后改）：跨类型 Jaccard 在 m=10 时，**≥30pp 有 64% 功效、≥50pp 有 100%、≤20pp 测不出**。阴性只能写成"**在 ≥30pp 的检出能力内无跨类型重合**"。

---

## 四、产出

| 路径 | 内容 |
|---|---|
| `runs/rerun/x2_{init,base,h1..h5}/k1..k8/` | 轨迹与逐题结果 |
| `runs/x2/repo_<arm>/` | 每臂的 repo 副本（含被改过的 prompt / skill，可事后审计） |
| `runs/x2/manifest.json` | 每臂的 skill 与 harness prompt 的 md5、搬家/删除的逐条记录 |
| `runs/analysis/phase11/section2.json` | 分析结果 |

结果写入 `phase11_results.md` 的 §二。
