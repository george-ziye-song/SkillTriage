# Phase 11 §三 实验设置（SSB 干净重跑 + 35B 第二臂 + ssb2#9 时间匹配 before）

2026-09-22。执行 `phase11_directives.md` §三。**SSB 干净重跑自 `formal/phase4_decision.md` §五 批准起顺延七轮；35B 第二臂自 `to_lab_35b_arm.txt` 起顺延四轮。**
机器：**117**，**只用 GPU 0–3**，全部跑完立即释放显存。

---

## 〇、这一跑要回答什么

我们至今**没有一个既干净、又确实产出过好改动的场地**。SSB 那一跑 16/16 全拒，但它不算数——

| 已查明的污染 | 出处 |
|---|---|
| SSB 进化 rollout **64.17%** 是 infra 失败（task-timeout + llm-call-failed） | `phase5_infra_audit`，而同期 LiveMath 进化 rollout 是 **0.00%** |
| SLOW_UPDATE 触发 43 次、**静默失败 41 次**（HTTP 400 上下文超限被 `except` 吞掉） | phase5 §5；等于我们全部结果跑在论文 Table 3 的 ablation 条件下（该 ablation 使 SSB 77.5→55.0） |
| `skip_no_patches` **一词两义**（"没东西可修" vs "analyst 崩了"） | `reflect.py:374/458` 的 `except Exception: traceback.print_exc(); return None` |

→ **"SSB 上没有能穿过刻度的改动"目前站不住。** 这一跑就是去掉这三条之后再看一次。

---

## 一、三处修改（全部只在本轮的 repo 副本上改，上游一个字节不动）

| # | 改什么 | 怎么改 | 性质 |
|---|---|---|---|
| 1 | **slow update 上下文超限** | `optimizer.slow_update_samples: 20 → 8`（base 配置里默认 20） | **纯配置覆盖**，不改代码 |
| 2 | **timeout** | 每条臂**独占**一个 executor server，全程不与任何别的任务共用（Phase 4 已查明根因是"进化 rollout 无护栏 + 与 26 个并发 rerun 抢同一个 4B server"） | **调度约束**，不改代码 |
| 3 | **`skip_no_patches` 一词两义** | 在 `reflect.py` 那两个 `except` 里**加一行留痕**：把被吞掉的 analyst 崩溃写成结构化 JSON 行。**不改控制流**，返回值仍是 `None` | 加 1 个 helper + 2 行调用 |
| **4** | **executor 上下文窗口太小 → HTTP 400**（开跑后实测发现，见 §1.1） | 4B server `--max-model-len` **32768 → 131072** | **只改起服参数**，不改代码、不改 `max_completion_tokens` |
| **5** | **600 秒任务超时对训练 rollout 不够**（第二次开跑后实测，见 §1.2） | `env.exec_timeout: 600 → 1800`，**仅进化臂**；臂C/D 保持 600 | **纯配置覆盖** |
| **6** | **analyst（reflect）的 prompt 撑爆 optimizer 窗口**（第三次开跑后，**由修改 3 的留痕查出**，见 §1.3） | 9B server `--max-model-len` **131072 → 262144** | **只改起服参数** |

修改 3 的具体形式（写进 `runs/x3/repo_<arm>/skillopt/gradient/reflect.py`）：

```python
def _record_analyst_crash(kind: str) -> None:
    """SkillTriage 补丁:把被吞掉的 analyst 崩溃落成结构化痕迹。
    否则 trainer 的 skip_no_patches 同时表示『没东西可修』和『analyst 崩了』。"""
    p = os.environ.get("SKILLTRIAGE_ANALYST_CRASH_LOG")
    ...append 一行 json...
```

两处 `except Exception:` 里各加 `_record_analyst_crash("failure"/"success")`。
**控制流不变**，所以这一跑与原版在行为上等价，只是多了一份可审计的记录。

### 1.1 【开跑后发现的第四处】executor 的 32768 窗口装不下多轮对话

第一次启动后 2 步就查了验收指标：**进化 rollout 的 infra 失败率 26.25%（42/160）**，远超 5% 的线。
逐条看失败原文：

```
llm-call-failed: RuntimeError: LLM call failed after 5 retries: Error code: 400 -
  {'error': {'message': "This model's maximum context length is 32768 tokens.
             However, you requested 16384 output tokens and ..."}}
```

即 **输入 + `max_completion_tokens`(16384) > `--max-model-len`(32768)**。SSB 是多轮 agent
（`max_turns: 30`），对话一长输入就超 16384，**之后每一次调用必然 400**，5 次重试耗尽后
该任务还会撞上 `exec_timeout: 600` → 这 20 次 `task-timeout` 多半也是它的次生后果。

**这不是新发现，是我没把已知的东西当成要修的**：Phase 6 的审计里就记了
"860 条 `@16384` 在 **4B executor 日志**（请求 16k 输出撞 32k 上限）"。
当时把它归类为"与 optimizer 无关"就放过了。

**实测模型本身支持 262144**（`config.json` 的 `text_config.max_position_embeddings`）；
32768 是 Phase 0 自己定的（"4B 只做单题 rollout，32768 足够"）——那个判断对 LiveMath 成立，
**对多轮的 SSB agent 不成立**。

**修法**：4B server 起服参数 `--max-model-len` 改 **131072**（与 9B 一致），
`env.max_completion_tokens` 保持 16384 不动。**协议不变，只是给够地方。**

**代价**：已跑的 2 步（臂A）与 3 个 k（臂C/D）作废重采，约 1 小时。
臂C/D 当时的 infra 率是 2.1–2.3%（本来过线），但为了**臂内口径一致**也一并重来。

### 1.2 【第二次开跑后发现的第五处】600 秒的任务超时对**训练 rollout** 根本不够

修完窗口后重跑，第 1 步就查：400 错误**清零**，但 `task-timeout` 仍有 **18.75%（15/80）**。
量了每题实际耗时（用 `predictions/<task>/` 里首末文件的 mtime 间隔），对照立刻清楚：

| | 每题耗时中位 | p90 | infra 率 |
|---|---|---|---|
| **臂C/D**（测试集，普通评测） | **85s** | 267s | **1.43% / 0.71%** ✔ |
| **臂A**（训练集，带 `use_eval_feedback=True`） | **595s** | 750s（且已被 600 截断） | **18.75%** ✘ |

**同一个 server、同样 24 workers、同样 131072 窗口，训练 rollout 每题慢 7 倍**——
因为它要回看评测反馈再改，而 600 秒的线**正好砍在它的中位数上**。
成功任务的 `n_turns` 大多只有 1–6 轮，所以不是"轮数失控"，是每轮本身就慢。

**修法**：`env.exec_timeout: 600 → 1800`，**只加在进化臂（A/B）上**（`adapter.py:131` 把该配置直接
传成 `task_timeout`，所以是纯配置覆盖、不改代码）。

**臂 C/D 保持 600 不动**，两个理由：① 它们已经达标（0.7–1.4%）；
② 600 秒是**所有历史 rerun 层**用的口径，改了就没法跟它们比。

**代价**：臂A 第二次重跑（又丢 1 步）。臂C/D 不受影响、继续跑，没有重来。

### 1.3 【第三次开跑后发现的第六处】**修改 3 的留痕当场抓到了它本来要抓的东西**

第三次验收：**infra 失败率 0.0%（0/80），通过**。但 `analyst_crash.jsonl` 里出现了 **3 行**：

```
RuntimeError: Qwen chat call failed after 3 retries: HTTP 400:
  "This model's maximum context length is 131072 tokens. However, you requested
   8000 output tokens and your prompt contains at least 123073 input tokens,
   for a total of at least 131073 tokens."
```

**123,073 + 8,000 = 131,073，比上限多 1 个 token。** 三次 analyst 调用就这样静默返回 `None`，
而在上游代码里它们只会 `traceback.print_exc()` 然后被当成"这批没东西可修"。

> **这正是 directives 要修改 3 去暴露的那件事**：`skip_no_patches` 同时表示"没东西可修"和
> "analyst 崩了"。加了留痕之后，第一步就抓到了 3 次——**没有它，这部分梯度信号会无声消失，
> 而我们会把它读成"optimizer 没找到可改的"。** Phase 4 对 SSB 停滞的归因出错，机制就是这个。

**修法**：9B server `--max-model-len` **131072 → 262144**（模型 `config.json` 的
`text_config.max_position_embeddings` 就是 262144；Phase 0 当年也写过"模型上限 262144，
A100-80G 放 9B 的 KV cache 无压力"）。**不改 `gradient.minibatch_size`**，因为那会改变梯度协议、
使本轮与历史那一跑不可比。

**代价**：臂A 第三次重跑（丢 1 步）。臂C/D 不用 optimizer，全程未受影响。

---

## 二、三条臂与 GPU 排布

| 阶段 | 臂 | optimizer | executor | GPU |
|---|---|---|---|---|
| **1** | **A：9B 臂**（主） | Qwen3.5-9B | Qwen3.5-4B（**独占**） | 4B→GPU0，9B→GPU1 |
| **1**（并行） | **C：新鲜 `ssb_init`**（ssb2#9 的 before） | 不参与 | Qwen3.5-4B（**独占**，另一个 server） | 4B→GPU2 |
| **1**（并行） | **D：新鲜 `ssb2#9` 候选**（该 edit 的 after） | 不参与 | Qwen3.5-4B（**独占**，第三个 server） | 4B→GPU3 |
| **2** | **B：35B 臂** | Qwen3.5-35B-A3B（TP=2） | Qwen3.5-4B（**独占**） | 4B→GPU0，35B→GPU2+3 |

> ### 臂 D 是我加的，directives 没写，理由如下
>
> directives 的搭车项写的是"用这一跑产出的新鲜 `ssb_init` 给 ssb2#9 补一个时间匹配的 before"。
> **但 ssb2#9 的 after（`runs/rerun/ssb2_0009`）是 2026-09-17 采的**，拿 09-22 的新 before 去配它，
> 间隔变成 **5 天**，比 Phase 10 抓出问题的那个 3 天**更糟**。
>
> 要真正做到"时间匹配"，**两侧都得新鲜**。所以我把 `runs/evolve_ssb2/steps/step_0009/candidate_skill.md`
> 也今天重采一遍（280 题 × k=8，T=0.7），与臂 C 同时段、用各自独占的 server。边际成本 2,240 rollout，
> GPU3 本来就空着（它要到阶段 2 才被 35B 用上）。
>
> **顺带核实了一件 Phase 10 依赖的事**：step 9 的 parent 是 `skill_v0008.md`（1651 字节）而不是
> `initial.md`（1598 字节），差的 53 字节**正是那对空 SLOW_UPDATE 标记**，归一化后 md5 相同 →
> **`ssb_init` 确实是 ssb2#9 的正确 parent，Phase 10 的配对没错。**

阶段 1 的两件事用**两个不同的 4B server**，互不抢占；阶段 2 单独跑。**全程没有第三方任务共用任何一个 server**（§三 验收要求）。

---

## 三、参数（全部写死）

| 项 | 值 | 来源 / 理由 |
|---|---|---|
| 起点 skill | `skillopt/envs/spreadsheetbench/skills/initial.md` | 与历史那一跑**同一个起点**（`formal/phase4_decision.md` §五 的批准条件） |
| split | `runs/ssb_split_official`（train 80 / val 40 / test 280） | 官方 split，与历史同一份 |
| 步数 | `train.num_epochs=6`，`train.batch_size=40`，`train_size=80` → **2 步/epoch × 6 = 12 步** | 与历史 ssb2 链一致 |
| seed | **43** | 与历史 ssb2 链**同 seed**，使"脏 infra vs 干净 infra"成为配对比较；两条臂也用同一 seed，使两臂之间**唯一变量是 optimizer 模型** |
| `gradient.minibatch_size` | 2 | 与历史 ssb2 一致（auto_pipeline 的覆盖） |
| `optimizer.slow_update_samples` | **8**（默认 20） | 修改 1 |
| executor 温度 | 配置默认（进化期不覆盖 `TARGET_QWEN_CHAT_TEMPERATURE`） | 与历史一致 |
| thinking mode | `disabled`（三处 key 全 pin） | Phase 0 教训 |
| `env.workers` | 24（配置默认，不动） | 保持协议不变；timeout 靠"独占 server"解决而非降并发 |
| `env.exec_timeout` | 600（不动） | 同上 |
| 9B server `--max-model-len` | 131072 | Phase 0 教训（reflection 输入可达 24.7k） |
| 35B server | TP=2，`--max-model-len` 131072 | Phase 6 的 35B 复核同款 |
| 臂 C（新鲜 `ssb_init`） | 280 题 × k=8，**T=0.7** | 必须与 `ssb2_0009` 的 after 同温：该 after 是配置默认 T=0.7（phase5 记录） |

---

## 四、验收（先报再分析，directives 硬要求）

1. **timeout 率 < 5%** —— 先报这个数，不达标就不做任何科学解读
2. `slow_update` 的 `no_content` 次数 —— 期望从 41/43 降下来
3. `analyst_crash.jsonl` 的行数 —— 这是修改 3 的产出，用来把 `skip_no_patches` 拆成两类
4. 全程无第三方任务共用 server（我这边不起别的活）

---

## 五、分析计划（开跑前定死）

1. **干净 infra 下 SSB 到底有没有好 edit**：12 步的 accept/reject、每个候选的 held-out Δ（k=8 × 280 题重跑）
2. **9B vs 35B 第二臂**：同 seed 同起点，只换 optimizer，比 accept 数、gate 判决、held-out 增益
3. **ssb2#9 的时间匹配 before**：用臂 C 的新鲜 `ssb_init` 重做 Phase 10 §7.1 的逐题检验，把那个 **52/253 从上界变成结论**
4. 三条臂各自的 infra 审计（沿用 `phase5_infra_audit.py` 的精确标记口径）

---

## 六、产出

| 路径 | 内容 |
|---|---|
| `runs/x3/repo_{a9,b35}/` | 两条臂的 repo 副本（含 reflect 补丁，可事后审计） |
| `runs/evolve_x3a` / `runs/evolve_x3b` | 两条臂的进化输出（每步 `step_record.json` 等） |
| `runs/rerun/x3_init/k1..k8` | 臂 C：新鲜 `ssb_init`（before），280 题 × k=8，T=0.7 |
| `runs/rerun/x3_cand9/k1..k8` | 臂 D：新鲜 `ssb2#9` 候选（after），同上，与臂 C 同时段 |
| `runs/x3/analyst_crash_{a9,b35}.jsonl` | 修改 3 的留痕 |
| `runs/analysis/phase11/section3*.json` | 分析结果 |

结果写入 `phase11_results.md` 的 §三。
