# Phase 13 设置

> 2026-09-25。执行 `phase13_directives.md`。零成本四项(§一/§2.2/§三/§四)全部在既有数据上算;§2.1 是本轮唯一要花 GPU 的项(约 13k 次采样);§五 等 §一 判读与用户排期。
> 开跑前必须写清:方法、模型、数据、全部参数(含解码超参)。本文即此。

## 〇、执行判断(directives 允许拒绝)

**不拒绝,照做**;两处按数据情况调整,已写明:
1. §一(c)"两臂终点 code.py 原样放进装了 pandas 的解释器重跑":multi 模式的**最终** code.py 是错误反馈之后的版本,审计已查过"最终因 pandas 挂"= 0 行,所以 (c) 对 multi 臂预期 ≈ 0。**补一项更能回答问题的量**:第 1 轮代码的 pandas 使用率(在模型看到任何报错之前,skill 文本对库选择的影响就在这里)。(c) 照做并报。
2. §五 若照 directives 只加 seed 44/45(装了 pandas),则 A1/B1(seed 43,未装 pandas)与新臂环境不同,n=3 不是同环境复制。**建议 §五 把 seed 43 两臂也重跑**(多 2 条链 ≈ 0.7 天),否则要在表里标注"seed 43 在旧环境"。等用户定。

## 一、§一:35B 臂是不是环境捷径(零成本)

| 项 | 做法 | 脚本 / 产物 |
|---|---|---|
| (a) skill 文本 | 两臂 12 步候选 skill + 初始 skill,grep `pandas` / `openpyxl`,逐条摘出库选择规则,标注步号 | 手工 grep,结果写进 results |
| (b) rollout 行为 | 7 个 tag(`x3_init`、`x3_init_d24`、`x3a_s1/s2/s4`、`x3b_s1/s5`)× 8 k × 280 题:① 第 1 轮 assistant 代码块里 `import pandas` 率;② 对话中出现 `No module named 'pandas'` 的题占比;③ 最终 code.py 的 pandas / openpyxl 使用率;④ 碰到 pandas 报错的题 vs 没碰到的题的通过率 | `scripts_ours/phase13_pandas_shortcut.py` → `runs/analysis/phase13/pandas_shortcut.json` |
| (c) 反事实 | 同上 7 个 tag:hard=0 且最终 code.py `import pandas`/`dateutil` 的行,原样放进 **venv(pandas 3.0.6)** 沙箱重跑(输入 copy2 到临时目录),上游 evaluator 判分;得每臂"若 pandas 可用"的修正通过率,以及修正后 B−A、A/B − init | 同上脚本 |
| 长度/围栏 | 初始、A s1/s4、B s1/s5 的字节、行、```围栏数与围栏内字节占比、标题数、列表条目、表格行 | `phase13_skill_shape.py` → `skill_shape.json`(已出) |
| DIRTY35 重算 | 审计已做(`recompute_with_dirty35.py`,§三臂 A/B 全部配对);本轮直接引用 | `runs/analysis/ssb_corruption_20260924/recompute_dirty35.json` |

判读表照 directives §1.2 不改。"pandas 使用率显著低于 9B 臂"的口径:第 1 轮 `import pandas` 率,两臂各 2240 行,双比例 z 检验 p<0.01 且差 ≥5pp 才算"显著低于"。

## 二、§2.1 pandas 重跑

| 项 | 值 | 出处 / 理由 |
|---|---|---|
| **变的只有一件事** | venv 装了 **pandas 3.0.6**(2026-09-25 09:xx,直连 pip;附带 dateutil/pytz/tzdata) | directives §2.1;版本 = pip 当前最新;反事实用的 lmmseval 是 3.0.5 |
| 代码 | `runs/repo_sandbox`(= 上游 SkillOpt 副本 + **executor 输入沙箱补丁**,其余逐字节同上游;上游 `downloads/repos/SkillOpt` 保持 git 零修改) | 审计 §三;Phase 12 是直接在上游副本上跑的,没沙箱 |
| 开跑前的门 | `scripts_ours/dataset_gate.sh`:数据集全量 md5 对 pristine tar,不一致**拒绝启动**;跑完再对一次 | directives §2.2 |
| 题集 | held-out 全量 280 题(`runs/ssb_split_official/test`) | 同 Phase 12 |
| 采样 / 温度 | k=8,T=0.7 | 同 Phase 12 |
| executor | 2×2 四格 Qwen3.5-4B;x5 两格 Qwen3.5-9B | 同 Phase 12 / §八 |
| mode / max_turns | single:`env.mode=single env.max_turns=1`;multi:`env.mode=multi env.max_turns=30` | 同 Phase 12 |
| skill | noskill:空 skill;init:上游 `skills/initial.md` | 同 Phase 12 |
| vLLM | 0.19.1;4B 与 9B(作 executor)都是 `--max-model-len 131072`、`--gpu-memory-utilization 0.90`;thinking 关 | 与 Phase 12 x4(`x4_vllm_8004.log`)/ x5(`x5_vllm_8006.log`)日志里的实际参数一致 |
| 启动方式 | `scripts_ours/x13_chain.sh` 等占卡 READY 后**自动**开跑:释放 holder → 起 4B@GPU_a:8006 与 9B@GPU_b:8007 → 门 → `phase13_run_pandas.py`(x5p 两格在 9B 上跑完即停 9B、同卡换起第二个 4B:8008 一起跑 x4p)→ 停 server → 复核数据集 → `X13_COLLECT_DONE` | 用户要求凑齐卡就开跑、少花 token |
| 中途门 | 每个 (格,k) 跑完都对一次 pristine;不一致 → 全停、写 `X13_STOP` | §2.2 |
| `env.exec_timeout` | 600 | 同所有 rerun 层 |
| 采集顺序 | 外层 k、内层格,同场交错 | 同 Phase 12 |
| tag 名 | `x4p_single_noskill`、`x4p_single_init`、`x4p_multi_noskill`、`x4p_multi_init`、`x5p_single_noskill_9b`、`x5p_single_init_9b`(p = pandas) | 新 |
| GPU | 占卡脚本凑齐 2 张:一张 4B server、一张 9B server;x5p 两格(快)与 x4p single 两格先跑,9B 用完即释放并换第二个 4B 副本跑 multi 两格 | 只有 2 张时的排法 |
| 验收 | infra <5%;数据集门两次通过;system prompt 逐字断言 | 同 Phase 12 |
| 分析 | `phase12_analyze.py` 同口径 + DIRTY35 口径;与旧四格并排 | — |
| 预期 / 停机条件 | single 侧 skill 效应 +1–3pp,方向不变;harness 效应缩到 +14–16。**方向变了就停下来报告** | directives §2.1 |

成本(按 Phase 12 实测):single 四格 ≈ 4 小时·卡,multi 两格 ≈ 8 小时·卡 → 2 张卡约 6–7 小时。

## 三、§2.2 数据集写保护复发:根因与门

**根因(已查清,不是"两份副本")**:全 GPFS 只有一份数据集(`downloads/datasets/SpreadsheetBench/spreadsheetbench_verified_400`,116/117 走同一路径;各 repo 副本的 `data/` 里只有 id_split 清单,不含 xlsx),所有 run 脚本都用 `env.data_root=` 指到它。Phase 2 的 `chmod -R a-w` 打对了路径,但 **harness 以 root(uid 0)运行,root 无视权限位**;GPFS 又不支持 `chattr +i`。所以 chmod 从来没起过作用,改写通道(executor 注真实路径)一直开着。
**门**:① 输入沙箱补丁(通道本身堵死,已打在 `runs/x3/repo_a9`、`repo_b35`、`runs/repo_sandbox`);② `dataset_gate.sh` 开跑前 md5 全量比对,不过不启动;③ 跑完 `check_dataset_pristine.sh` 复核。路径清单:只有上述一份 + pristine tar `spreadsheetbench_verified_400.tar.gz`。

## 四、§三 预算拉平基线(零成本)

| 场地 | 数据 | 量 |
|---|---|---|
| LiveMath | `runs/rerun/init`(125 题 × k=8)与三条链终点(r1=cand_0004、r2=r2_0008、r3=r3_0006,从 step_record 的 accept 步取) | mean@1、**pass@8**(8 次至少 1 次对)、**majority@8**(`predicted_label` 众数 = `correct_label`;平局记错,另报随机破平局期望) |
| SSB | `x3_init_d24`、`x3_init`、`x4_multi_init`、`x4_multi_noskill`(280 题 × k=8,剔 DIRTY35、剔 infra)vs `x3b_s5`、`x3a_s4` | mean@1、**pass@8**(oracle 上界;SSB 无法自洽投票) |

脚本 `phase13_budget_baseline.py` → `budget_baseline.json`。LiveMath 那格带 meta 限定(增益是捷径)。

## 五、§四 两条曲线在 35B 臂上复现(零成本、描述性)

- **足迹曲线**:沿用 Phase 10 `phase10_poscontrol.{pre,agg,observed,floor_on}`(bench=ssb,决策层 = AST 调用签名多重集 Jaccard,过程层同 Phase 9),before = `x3_init_d24`,状态 = `x3b_s1`、`x3b_s5`;噪声底 = init_d24 自身 4v4 × 12 次;观测 = 两侧各取 4 k × 8 次;题集 280 剔 DIRTY35。同法给 9B 臂(before=`x3_init`,状态 s1/s2/s4)作对照。
- **准确率-粒度**:沿用 Phase 11 §一 `simulate()`,gate 集改为 **40 题 × k=1**(SSB selection split 实际大小,step_record 分值刻度 0.025),真值 = 其余 240 题的真实 Δ 符号,MC 20000;配对:B 链 init→s1(1 步)、s1→s5(4 步)、init→s5(5 步);A 链 init→s1、s1→s2、s2→s4、init→s4。
- 脚本 `phase13_curves_35b.py` → `curves_35b.json`。只有 3 个点,不做显著性。

## 六、§五(待定,先报排期)

按 directives 5.1–5.4。每条链 = 1 张卡跑 4B executor server + 1 张卡跑 optimizer server(35B-A3B 单卡 80G,`--max-model-len 262144`),链 ≈ 6–8 h;held-out 只审终点 + 同日 init。全量 7 链串行 ≈ 2 天 + 审计半天;若加 seed 43 重跑(同环境)9 链 ≈ 2.7 天。占卡脚本 NEED 届时改 4(两条链并行)。段式闸门规则照 5.2 预注册,实现前另写 `phase13_seg_gate_spec.md` 给用户过目。
