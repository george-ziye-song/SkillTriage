# Phase 17 结果(进行中)

> 2026-10-14 起。执行 `phase17_directives.md`。参数按 `skilltriage-standard-protocol`(memory)。在跑的两项(SSB held-out 审计 k5–8、SearchQA 六链)没停。

## 〇、状态板与排程

| 项 | 状态 |
|---|---|
| §1.1 memory 五问 | **已答**(§1.1) |
| §1.2 G(k) | **已算**(`phase17_gk.py` → `runs/analysis/phase17_gk.json`,§1.2) |
| §1.3 核对 | **已改**(phase16_results.md §1.3,§1.3) |
| §二 V4/V6/V7/V8/V9(日志) | **已填**(§二);V1/V2/V3/V5/V10 等真值 |
| Phase 16 §三 配对判读 | 等 held-out k5–8(GPU 7,预计 10-14 01:00 完) |
| SearchQA 六链 | 4/6 完,SQbseg45 跑中,预计 10-14 01:00 全完;终点 test 1400×k8 的循环已挂(`x16_sq_endpoints_loop.sh`,GPU 7 空出即跑) |
| §二 真值(SearchQA 状态 test 400 × k=8) | **§六.1 prefix caching 有效**(关 650 s / 开 239 s per 400×1,命中率 92%,超时 9 → 1;`runs/logs/x17_prefix_ab.log`);真值改为两个分片 worker(`x17_truth_worker.sh`,GPU 1 已起、GPU 5 稍后),都开 caching,按 §六 只跑 V1 → V3/V5,V2 不跑。原估:**时间估错了**:实测 sqho 400 题 × 1 draw 中位 177 s → 24 min/状态(directives 估 4 min);五链去重 203 状态、六链约 250 → **单卡约 90 h**。队列按优先级跑:V1 的 S0/C3(约 51 个,20 h)→ V3 的 C1(35 个,14 h)→ V5 的 C2(32 个,13 h)→ V2 的逐步 cand/parent(84+,34 h)。终点循环本身也是 1400×8 ≈ 80 min/链,六链约 8 h(10-14 08:00 左右完)。GPU 2/3 空出时并入 |
| §3.3 SearchQA 五链(SQ_A44/A45 原版、SQb12_43/44/45) | 已挂 `x17_launch_sq_rounds.sh`:Phase 16 supervisor 退出即起(9B @GPU2 + 4B @GPU3,串行,每条 2.2–3.5 h,约 13 h) |
| §3.3 SSB 干净 B12(`B12c`,35B TP2 @2+7 + 4B @3,seed 44) | 臂已加(`x16_run_arm.sh b12clean`,supervisor 轮 `p17b12c`);等 GPU 7 的真值跑完(约 10-15 早)再起,约 15 h |
| §3.1 验证侧记忆 + §3.2 racing(两臂) | **v3 补丁已写并打进 `runs/x17/repo_v3`**;离线单元测试通过;**烟测通过**(10-14 04:47–05:00,13 min;第一次因 searchqa 配置写死 train_size=400 与 smoke split 不符而报错,加 `train.train_size=80` 后重跑):4 步跨 epoch,第 4 步账本含第 1 步条目(记忆未清空),段末 keep 后三步 7 条 op 全改标 accepted(d=+0.167, SE=0.063, k=3),digest 无 rejected_edits 原文。**racing 路径没被真实触发**(这段 keep 了),只有模拟验证;第一条 v3 正式链的首次回滚要人工核对 decision.json.attribution_race |
| 有记忆版 SearchQA 段式 vs 逐步 × 3 seed | 臂已加(`x17_run_arm_v3.sh sq_bseg3 / sq_bstep3`,supervisor 轮 `p17sq3{seed}{arm}`);排在 B12c 之后 |
| §四 SkillCome-lite | 最后 |

GPU:2/3 = SearchQA 链(六链 → §3.3 五链 → 烟测 → 有记忆版六链);7 = 4B 评测(held-out k5–8 → 终点 → 真值)→ 之后并入 B12c(需三卡)。

## 一、零成本

### 1.1 memory 的五个问题

**问 1:`steps_per_epoch` 控制什么**(`runs/x14/repo_bseg/skillopt/engine/trainer.py`;SSB 链 train_size 80 / batch 40 → **2 步一个 epoch**,SearchQA 400/40 → 10 步)

| 处 | 行 | 作用 |
|---|---|---|
| `step_buffer: list[dict] = []` | 1210 | **每个 epoch 开头清空**(本题) |
| `dataloader.plan_train_epoch(...)` | 1192–1200 | 训练题分批:每个 epoch 把 train 集按 `batch_size` 切成 `steps_per_epoch` 批,批的顺序按 `seed + epoch*1000` **重新打乱**;SSB 两批(各 40 题)每个 epoch 交换一次顺序 |
| `total_steps = num_epochs * steps_per_epoch` → `build_scheduler(max_lr=edit_budget, min_lr=2, total_steps)` | 947、969 | **edit_budget 的 cosine 衰减长度**(cfg `lr_scheduler: cosine`):B 臂每步实际预算 4,4,4,4,3,3,3,2,2,2,2,2;B12 为 12,11,11,10,8,7,6,5,3,3,2,2(均值 6.7,不是常数 12)—— §3.3 的干净 B12 若不改 scheduler 也是这条曲线,写限定 |
| SLOW UPDATE(end of epoch) | 1870 起 | **slow update 每个 epoch 末触发一次**:SSB 上每 2 步一次(链里"slow update 6 次"就是这么来的),SearchQA 每 10 步一次 |
| meta skill(`use_meta_skill: True`,`_load_meta_skill_content(out_root, epoch-1)`) | 1211、2214 起 | 每个 epoch 开头载入上个 epoch 末生成的 meta skill,注入 reflect / rewrite 的 `meta_skill_context`;同样每 2 步一轮 |
| `epoch_records` 汇总 | 2559 | 只是记录 |

结论:`steps_per_epoch` 在 SSB 上把**四件事**都压到了 2 步一轮:buffer 清空、训练批重排、slow update、meta skill。§3.1 只改第一件(buffer 不清),其余三件不动。

**问 2:v2 补丁往 `step_buffer` 写了什么**(`trajectory_digest.json` = 写入 buffer 的条目,prompt 原文没有落盘,下面的块是用 trainer 的 `_format_step_buffer` 对落盘 digest **原样重生成**的)

- 盲收步:`action=blind_accept`,只有 failure patterns,**没有 edit、没有分数**。第 2 步看到的块:

```
### Step 1 — BLIND_ACCEPT (24/40 failed)
  - "data_exploration: Agent failed to properly read and understand the spreadsheet data structure, ..." (×16, tasks: 10747, 32438, ...)
  - "code_error: Agent's code had syntax errors when constructing Excel formulas, ..." (×1, tasks: 56427)
  - "rule_missing: The skill lacks rules for preserving existing data in the COLLECTION sheet ..." (×7, tasks: 118-50, 54638, ...)
```

- 回滚步:`action=seg_rollback`,`rejected_by=segment|segment_attr`,`rejected_edits` = 被回滚那几步的 **全部 op 原文**(replace 的 content 是整节文本),`score_before/after` 写的是 **k=1 的 cand 分与 current 分**(不是段末的 d_fresh)。Bseg44v2 第 4 步看到的块(节选):

```
### Step 3 — SEG_ROLLBACK (24/40 failed)
  - "rule_missing: The agent fails to preserve existing formulas ..." (×14, tasks: 170-13, 51249, ...)
  - "data_exploration: The agent does not properly read the existing working formula from C15 ..." (×10, tasks: ...)
  Rejected edits (score 0.175 → 0.175):
    1. [replace] target="## Library Selection" → "## Library Selection

| Use case | Library |
|----------|---------|
| Preserve formulas, formatting, named ranges | `openpyxl` |
...(整节 2–3KB 原文)
    2. [append] target="..." → "..."
    ... 共 12 条
```

这一块 **22,827 字符 ≈ 5.7k token**(12 条 op 原文)。所以 §3.1 的"每条压成一行"不只是为了记忆,现有格式一次回滚就往 prompt 里塞 6k token。标签上:盲收步标的是 `BLIND_ACCEPT`(对),但没有分数;回滚步的分数是错的口径。

**问 3:回滚之后下一步看不看得见**(按代码路径重建:下一步看得见 ⇔ 两步同 epoch;SSB epoch = {1,2},{3,4},{5,6},{7,8},{9,10},{11,12})

| 链 | 段 | 回滚步 | 下一步 | 可见? |
|---|---|---|---|---|
| Bseg43 | 4 | 12 | 无(链末) | — |
| Bseg44v2 | 1 | 3 | 4(同 epoch 2) | **可见**,但只可见这 1 步,第 5 步起清空 |
| Bseg45v2 | 1 | 3 | 4 | **可见**(同上) |
| Bseg45v2 | 2 | 6 | 7(epoch 4) | **不可见** |

与预期一致(段 1、3 可见,段 2、4 不可见);补一条预期没写的:"可见"也只有一步。三条链 4 次回滚:2 可见 1 步、1 不可见、1 在链末。

**问 4:重提率**(`phase17_reproposal.py` → `runs/analysis/phase17_reproposal.json`;"重提" = 后面某步提出的 op 与被回滚/被拒的 op **同标题**(replace/delete 看被改那节的标题,insert/append 看新内容的第一个标题;只同锚点不算)或内容 token Jaccard ≥0.6)

| 链 | 被回滚/被拒 op | 后来被重提 | 其中内容 Jaccard≥0.6 | 间隔步数 | 全链提出 op |
|---|---|---|---|---|---|
| Bseg43 | 6 | 0 | 0 | | 35 |
| Bseg44v2 | 12 | 0 | 0 | | 35 |
| Bseg45v2 | 14 | 2 | 0 | 8, 1 | 35 |
| **SSB 段式合计** | **32** | **2(6%)** | **0** | | |
| B2(逐步,参照缓存) | 28 | 5 | 0 | 1,1,1,7,1 | 34 |
| B3 | 32 | 3 | 0 | 1,1,1 | 35 |
| B12 | 17 | 2 | 1 | 9, 2 | 80 |
| SQbseg43 | 41 | 8 | 3 | 中位 1.5 | 84 |
| SQbseg44 | 42 | 10 | 3 | 中位 2 | 91 |
| SQbstep43 | 69 | 17 | 6 | 中位 1 | 107 |
| SQbstep44 | 52 | 14 | 7 | 中位 2 | 79 |
| SQbseg45 | 54 | 9 | 2 | 中位 3 | 102 |
| SQbstep45 | 55 | 16 | 12 | 中位 2 | 84 |

- **SSB 三条段式链合计 2/32,内容相似的 0** → 按 directives 预写:**§3.1 的优先级降为"补全方法"**。看不见被回滚的 op 并没有让 optimizer 反复提同一条;反过来,看得见(逐步臂,拒绝后 1 步内可见)的 B2/B3 重提率反而更高(5/28、3/32,全是同标题不同内容)。重提率不由 memory 决定,由"同一节反复改"决定。
- SearchQA 六链(10-14 补齐):段式 8/41、10/42、9/54(17–24%),逐步 17/69、14/52、16/55(25–29%);内容 Jaccard≥0.6 的段式 2–3 条/链、逐步 6–12 条/链。同一结论:**看得见的逐步臂重提率反而高于看不见的段式臂**,重提不由 memory 驱动。

**问 5:buffer 12 步全保留、每条一行的 token**:Bseg44v2 全链提出 35 条 op,一行 `[step i | seg j] <op 标题> — <判决> (d=…, SE=…, k=…)` 约 30–40 token → **35 行 ≈ 1.2k token**,外加每步 2–3 条 failure pattern 若也保留(每条约 60 token)≈ 2k,合计 **≈ 3k token**。对照:现行格式一次回滚就是 5.7k;reflect prompt 含 92.9KB 的 skill(≈23k token)+ 轨迹,3k 不到 15%。SearchQA 40 步 × 2.3 op ≈ 90 行 ≈ 3.5k,按"最近 10 段"截断后更少。

### 1.2 G(k):每次判决的期望真实增益(`phase17_gk.py`;a_c(k) = 2000 次重抽里 cand 的 k 次均分 > parent 的 k 次均分(参照重测口径,严格 >);Δ_c = held-out;C(k) = Phase 15 的 share_of_step;v = G/(1+C))

| 场地(候选数) | G_all 全收 | G_oracle | G_skillopt 参照缓存 k=1 | k=1 | k=4 | k=8 | k=32 |
|---|---|---|---|---|---|---|---|
| SSB(20) | -0.094 | +0.873 | +0.002(0%) | +0.287(33%;C=0.11;v=+0.2586) | +0.505(58%;C=0.44;v=+0.3502) | +0.627(72%;C=0.89;v=+0.3324) | +0.778(89%;C=3.55;v=+0.1711) |
| LiveMath(36) | +1.442 | +2.597 | +1.516(58%) | +1.494(58%;C=0.36;v=+1.1008) | +1.858(72%;C=1.43;v=+0.7658) | +1.989(77%;C=2.85;v=+0.5164) | +2.182(84%;C=11.41;v=+0.1759) |
| SearchQA(78) | -0.384 | +0.272 | +0.020(7%) | +0.043(16%;C=1.43;v=+0.0175) | +0.109(40%;C=5.72;v=+0.0161) | +0.133(49%;C=11.45;v=+0.0107) | +0.163(60%;C=45.79;v=+0.0035) |

(每格:G pp(占 oracle 的比例;C = 成本倍数;v = 速度))

- **SSB**:原版 G ≈ 0(预期对);参照重测 k=1 = oracle 的 33%(预期 30–40%,对);k=8 72%(预期 60–70%,略高)。**速度最高在 k=4**(0.350),k=8 0.332,k=1 0.259,k=32 0.171 —— 加 k 有甜点,不是越大越好。
- **LiveMath**:全收就有 oracle 的 56%,原版 58%,gate 几乎不加值(meta 信号太强,什么 gate 都收对)。
- **SearchQA**:oracle 本身只有 +0.27pp/判决,k=1 16%、k=8 49%;但成本大(C(1)=1.43),速度 k=1 最高(0.0175)且全都很小 —— 这个场地上 gate 怎么调都不值钱,除非累积。
- **段式 m=3(SearchQA,相隔 3 步 5 对,全正,a(k=3) 来自 phase16 accum)**:每判决 G=+2.04,÷3 = **+0.68/步**,成本同 k=1 逐步(1.43×)→ 速度 **+0.28**;对照相隔 1 步 9 对 k=1:G=+0.60,速度 +0.25。**但这两行的候选是"被链接受过的状态对",不是 78 候选那批(含被拒),数值不能直接与上表比**;它的价值等 V1/V3 线上数(§二)。
- 限定:单次判决代理,不含链式效应、长度税、归因成本。

### 1.3 核对

directives 说得对。Phase 16 §1.3 原句"SQ_A1 链单调上升、7 次接受全为正"错了:7 个接受态都高于 init(+1.2 ~ +4.9pp)是真的,但相邻接受态之间 7 步里 3 步 held-out 为负(−0.84/−0.34/−0.34),相隔 1 步的 9 对里 4 对为负(SQ_B1 贡献 2 对)。已在 phase16_results.md §1.3 改为"累积指相隔越远 Δ 越大,不是每步都涨"。

## 一′、reply(10-15)之后的新实验 E1–E6(`exp_directives_20261014.md` + `reply.md`;交付物 = Table 1)

### E1 best-of-chain(val k=8 重判挑终点)—— 零成本回放已做(`phase17_e1_replay.py` → `runs/analysis/phase17_e1_replay.json`)

| 链 | 态数 | 终点 − init | 真最好 − 终点 | k=8 重判:选中真最好 | 期望 held-out 增益(vs 终点) | k=1(原版 best_skill)选对率 / 增益 | 随机 |
|---|---|---|---|---|---|---|---|
| SQ_A1 | 8 | +4.22 | +0.69 | **0.58** | **+0.50pp** | 0.39 / +0.05 | 0.12 |
| SQ_B1 | 3 | +2.03 | +0.38 | 0.48 | +0.18pp | 0.51 / +0.13 | 0.33 |

预注册门槛"选对率 > 1/态数"两条都过 → **E1 上线**:所有 ours 臂链末对接受态(含 init)做 val × k=8 重判,取严格最高者为终点;原版列不用。六链段式链的回放等 V1 真值。限定:val 上的 winner's curse 在 SSB(40 题)更重,SSB 的回放要等 E3 链的真值。

### 长度税的真相(phase17 §六.3 复测,10-14 11:15;`runs/logs/x17_pc_ssb.log`)

| 状态(k=1,280 题) | 关 caching:超时 / hard / 墙钟 | **开 caching**:超时 / hard / 墙钟 |
|---|---|---|
| Bseg44v2(92.9KB) | 42 / 0.243 / 3989 s | **3** / 0.246 / 1821 s |
| B12(106KB) | 70 / 0.179 / 5386 s | **4** / 0.182 / 1804 s |
| init(1.6KB) | 1 / 0.179 / 1619 s | 2 / 0.193 / 1502 s |

**超时税几乎全是 server 配置的税**(没开 prefix caching,30 轮 harness 每轮重 prefill 20–27k token)。决定:
- **held-out 测量协议改为统一开 prefix caching**,Phase 16 的 7 个终点用 `x17pc_` 标签重测 k1–8(GPU 7,终点循环后自动起;`x17_pc_audit_launch.sh`),Table 1 的 SSB 列以此为准;Phase 16 §三 的数字保留并加限定"关 caching 下测,含超时口径被夸大"。
- **训练链不开 caching**(B12c、E3 都不开),保持与 B2/B3/Bseg* 的训练协议一致(训练 rollout 的超时率是候选分布的一部分);新批次要开必须整批同开并重跑原版列。
- E2 的第一步(exec_timeout 600 → 1800)被它取代:放宽超时不如消除重 prefill;E2 第二步(压缩版)降为"若 pc 重测后剔超时口径仍显示长臂吃亏才做"。目前剔超时口径里最长的 Bseg44v2 反而最好,没有"长 skill 本身有害"的证据。

### E3 等预算 攒 vs 加 k(本轮主实验)—— 代码就绪,等 B12c 之后起

- 补丁 v3.1(`patch_seg_gate_v31.py` → repo_v3):`evaluation.gate_k`,逐步 gate 两侧各新鲜 k 次(候选加采 k−1 次与第 1 次合并;参照强制新鲜同 k);账本的 d/SE 用 k 次均值。烟测 `smoke_k2`(SearchQA smoke split,GPU 5 单卡双 server)跑中。
- 三臂 `ssb_bseg3` / `ssb_bstep_k2` / `ssb_bstep_k4`(`x17_run_arm_v3.sh`),同记忆 v3,35B;supervisor 轮 `e3s44 / e3s45 / e3s43`,**三链共享一台 35B TP2 server**(supervisor 已改:链结束/重启不停仍被共用的 opt server),4B 各一张。
- 预算按 token 报(`phase17_online_logs.py`,gate_k 已计入);E1 终点重判对三臂都做。
- **E3 三臂关掉 slow update**(`optimizer.use_slow_update=false`;用户 10-14 拍板):SSB 一个 epoch 只有 2 步,slow update 每 2 步 force_accept 一次不过 gate 的改动,落在段中间,段式臂回滚会丢、逐步臂永远保留,不对称且绕过验证侧。原版列 B1/B2/B3 带 slow update,Table 1 写限定。meta skill(prompt 上下文,不改 skill 文本)保留。
- gate_k 烟测(10-14 11:25–11:32,SearchQA smoke split,k=2):4 步 accept 3 / reject 1,候选与参照各 8×2 取均值判决,账本带 k=2 的 d/SE;一次 optimizer 调用撞 32k 上下文(烟测用的小 server,正式链 262k)。

### §3.3 SearchQA 五链 —— **10-14 16:59 全部跑完**(原版 gate,9B):SQ_A44 接受 4/40(步 2/3/5/16,终点 11.3KB)、SQ_A45 2/40(步 1/27,5.4KB)、SQb12_43 5/40(14.0KB)、SQb12_44 2/40(11.5KB)、SQb12_45 5/40(13.7KB);每条 1.6–2.5 h。原版 gate(参照缓存)下接受率 5–12%,终点都不超过 14KB(对照六链逐步臂 15/40、30–42KB)。终点 held-out(test 1400 × k=8,开 caching)17:15 起在 GPU 7 跑(`x17_sq_endpoints2.sh`,约 5 h),pc 审计让位、之后自动续。
### Table 1 SearchQA 行(9B)—— 已出(phase16_results.md §3.2):原版 +3.6/+4.1/+1.9;bstep +3.2/+6.8/+1.5;bseg +3.8/+4.9/+3.4;b12 +4.3/+3.2/+4.4(− init,pp)。bseg − 原版 3/3 正(均值 +0.85);bseg − bstep 不定;b12 − bseg 方向不一致。E4 决定这一行最终用哪个 optimizer。
### B12c —— **跑完**(10-14 17:03 – 10-15 04:35,10.3 h;35B @2+3,4B @5;训练不开 caching,与 B2/Bseg44v2 同协议):**12 步 0 接受**,终点 2.8KB(= init 1.6KB + slow update 字段);train rollout 超时 13%。原版 gate(k=1、参照缓存)下 edit_budget 12 的候选和 4 的一样被全拒(B2 2/12、B3 1/12、B12c 0/12)。按 directive §四 的表:B12c 终点 ≈ init,明显差于 Bseg44v2(+5.3),也差于 B2(+1.3)→ 落在"明显差于 Bseg、≈ Bstep"一行,但真正的读法是**约束在 gate 不在预算**:参照缓存把一步塞 12 条和塞 4 条一样挡在门外;"一步塞多条 = 攒 3 步?"在原版 gate 下无法成立,要在新鲜参照 gate 下才有意义(E3 的 bstep_k2/k4 顺带回答)。终点 held-out 待(加进 pc 审计列表:`x17pc_B12c_end`)。

### E3 轮 e3a(seed 44)—— **跑完**(10-15 04:42 – 22:29):
- **bseg3 44**(段式 m=3、k=3、racing、记忆、无 slow update):4 段 **全 keep**(d_fresh +0.075 / +0.042 / +0.033 / +0.025;缓存口径分歧 1/4),12 步全收,终点 **68.6KB**;train rollout 超时 35%(训练不开 caching);racing 一次也没触发(没有回滚)—— 线上仍未验证。
- **bstep_k2 44**(逐步两侧新鲜 k=2):接受 6/12(步 1/2/5/7/9/12),终点 39.4KB;超时 31%。
- 15.2 / 16.0 h,共享 35B 正常。两条终点的 held-out(SSB test 280 × k=8,开 caching,同日 init)和 E1 best-of-chain 等有空闲 4B 卡再做(GPU 1 已按用户要求空出)。
- 轮 e3b(seed 45)22:34 起(supervisor 用修好的代码重起:共享 35B 不再重复起、e3k4 卡表正确)。

### E3 轮 e3b(seed 45)—— **跑完**(10-15 22:34 – 10-17 03:07):
- **bseg3 45**:4 段 **1 keep / 3 rollback**(d_fresh −0.025 / −0.033 / −0.008 / +0.033),终点 17.5KB,**27.6 h**(racing 把三次归因做到 k=16:1440 / 1920 / 1920 次 rollout)。racing 线上首次真实触发:段 1 C1 d=−6.9±3.1(k=16 判定坏)、C2 −8.1±4.0(k=4 就判定)→ 回 S0;段 2 C1 −0.9、C2 −1.9 都到 k=16 仍 **undecidable** → 按点估计回 S0;段 3 C1 +1.1、C2 +2.5 都 undecidable → 按点估计退到 C2(保留了两步)。与 §3.2 的设计一致:灾难级早停、≤3pp 的分不开、决策仍取点估计最高。
- **bstep_k2 45**:接受 3/12(步 6/7/12),终点 25.1KB,14.2 h。
- 轮 e3c(seed 43)03:13 起;只起了一台 35B。

### E3 轮 e3c(seed 43)—— **跑完**(10-17 03:13 – 10-18 00:43):bseg3 43:4 段 3 keep / 1 rollback(段 3:C1 −1.3、C2 −1.7 到 k=16 仍 undecidable → 回 S0,1920 次),终点 47.7KB,20.6 h;bstep_k2 43:见报告(终点待测)。
### 原版-无 slow update 基线(Bns)—— **seed 44/45 跑完**(10-17 19:13 – 10-18 07:37,共享 35B,GPU 1/7):Bns44 接受 4/12(步 1/2/6/11,15.9KB,11.6 h);Bns45 接受 1/12(步 9,3.7KB,10.4 h)。seed 43 待排。
### E3 轮 e3k4(bstep_k4 × seed 44/45/43)—— 10-18 07:44 起(GPU 5/7/1 + 35B@2+3)。
### 验证集每题 32 次采样(用户 10-19 加的实验)—— **E3_bstep_k3244 10-19 13:50 起**(GPU 5 执行器,35B @0+7;arm `ssb_bstep_k32` = E3 v3 逐步臂、候选与参照各新鲜采 k=32、记忆账本、无 slow update、训练不开 caching;每步 gate 2 × 32 × 40 = 2560 次 rollout ≈ 原版一步 token 的 3.5 倍;预计 3–4 天)。它是 k 系列(k=1 缓存 / k=2 / k=4 / k=32)的顶端,直接回答"k 加到 32 就行了?"的线上版;seed 45/43 之后视卡补。
- 10-19 14:35 改两卡(用户要空出 GPU 0):35B TP2 @5+7(0.60)+ 两台 4B(各 0.30,GPU 5 / 7)经轮询代理 `rr_proxy.py :8143`;vLLM 的 DP=2 在此环境起不来。第 1 步(单台 4B 时)451 min:train rollout 39 min、反思 10 min、**gate 2560 次 rollout 6.7 h**,候选 0.185 vs 参照 0.165 → accept。代理一开始有轮询 bug(每次都落同一台,GPU 7 空转),23:05 修好后两卡都 100%,预计每步 ≈4 h,12 步约 2 天。
- 10-20 → 10-21:三次回滚到第 3 步(4 路并行 draw 把两台 0.30 的 4B 压垮 → 全 task-timeout;自写代理隐藏断开 → 重试风暴;第二台 4B 未就绪时臂跑飞)。最终方案:去掉代理,客户端进程内轮询两台 4B + 连接失败自动切后端(SearchQA 路径在 `qwen_backend`,**SSB 路径在 `azure_openai.get_target_client()` 的 OpenAI SDK,两处都要改**;后者漏改导致 10-21 上午步 4 全 404),`SEG_DRAW_PARALLEL=2`。
- 10-21 13:54 修好续跑(从第 3 步,best 0.2445)。步速 260–280 min/步(两卡 util 100%)。**各步**:1 accept(0.185>0.165)、2 accept_new_best(0.219>0.202)、3 accept_new_best(0.245>0.220)、4 reject(0.2258 = 0.2258,严格 >)、5 accept(0.2164>0.2148)、6 accept(0.2188>0.2070)、7 待填;best 仍是步 3。步 4 有 7 个 analyst minibatch 因 prompt 超 131072 被 SkillOpt 自己丢掉(原版臂 A2/A3/B3 一样,保持可比,未改)。预计 10-23 上午跑完 12 步。
- **接力与排队(10-22 11:00 起,两个常驻脚本)**:`x17_k32_next.sh 44 "45 43"` 等 seed 44 跑完 → GPU 5 量其终点(k=8,caching)→ 自动起 35B+两台 4B 跑 seed 45、再 43,每条跑完量终点;任一条没跑满 12 步就停。`x17_gpu_queue.sh` 盯 GPU 0/1/2/3/4/6,谁空(两次采样 <1.5 GB)就占:① E1 剩余 draw(bseg343 / bstep_k443/444/445 各差 k8)→ 重算 pc_audit → ② Bns seed 43(共享 35B :8104;若会跨过 seed 44→45 的 35B 重启窗口就等 seed 45 起来再开)→ ③ Bns43 终点 held-out。日志 `runs/logs/x17_k32_next.log` / `x17_gpu_queue.log`。
- **seed 45(10-24 11:10 – 10-26 07:10,44 h,每步 204–234 min)**:12 步 = 5 accept / 7 reject;步 7 刷新 best 0.2063(候选 0.206 vs 参照 0.163),其余 accept 都低于 best;终点 = 步 7 的态。(起 seed 45 时曾因"35B 还在加载就起 4B"的 vLLM profiling 竞争停了一天,10-24 11:00 修好后才开跑;规矩:同卡上的 vLLM 串行起。)held-out 由接力脚本在 5+7 上量,之后自动起 seed 43。
- **10-26 用户定"纯净 k 对"**:上面的 k=32 臂与原版比不纯(参照新鲜 vs 缓存、无 vs 有 slow update、v3 harness vs 原版)。新加一对臂 **F32 / F1**(命名按 phase18_plan.md):原版 repo_b35 的 harness + 参照重测 + slow update + 原版 memory/budget,**只有 selection 每题采样数 k 不同**(32 vs 1);两条链同 seed 同时跑(共用 35B + 两台 4B,k=1 链负载约 k=32 的 1/20)。seed 顺序 44 → 45 → 43,各量终点;之后 Bns43、最后补 E3 v3 k32 seed 43。配对读法:k32 − k1 = 纯 k 效应;k1 − 原版 B = 参照重测的效应;k32 − E3 k32(无 slow)= slow update + harness 的效应。
- **10-26 12:47 F 对 seed 44 起跑;21:50 F1_44 推倒重来**:F32_44 step 1 = 384 min,reject(候选 0.129 < 新鲜参照 0.162;缓存参照 0.1625),train rollout 0 超时,analyst 5/16 个 minibatch 超 131k 被丢。F1_44 前 8 步 4 accept / 4 reject(接受率 50%,与计划 §2.2 预期一致),但 optimizer 调用超时 30 次(默认 300 s,35B 两链共用排队)→ analyst 丢 64 个 → 作废重跑(optimizer 超时改 1800 s)。35B 当天崩 5 次,根因都是客户端超时断开触发的 TP `cancelled`。测量 C:B2 / F1 / F32 的第 1 步候选三份都不同(md5 764c / ac3a / 67c0,6.7 / 4.5 / 8.9 KB)—— executor 采样没固定 seed,候选本来就不会相同。
- **10-27 10:30 seed 44 F 对从头重跑(第二次)**:查到 B 系列的 optimizer server 是 max-model-len 262144,我们一直用 131072 → F 链每步 ~5 个 analyst minibatch 因 prompt 超长被丢(B2 整链 ~1 个)。这是 server 配置差异,不是 harness,按"其他必须相同"改成 262144 后重跑;前一版(131k)留在 `evolve_F32_44_131k_1027`(3 步:reject / accept_new_best 0.173 / accept_new_best 0.189)和 `evolve_F1_44_131k_1027`(10 步,best 0.225,接受率 50%)。同一问题也存在于所有 E3 v3 链(131k;E3 k32 seed 44 丢 60 个 + 54 次超时),写进 §四 限定。另一个改不了的差异:executor serving(B 一台 0.90 独占 vs F 两台 0.30 轮询,训练 task-timeout 率 21% vs ~3%)。35B 另加 --disable-custom-all-reduce --enforce-eager 后 10-27 06:28 起未再崩。
### 收尾测量 —— `x17_final_audit.sh <gpu>` 已写(未起,等空卡):所有未测终点的开 caching held-out → E1 best-of-chain(ours 九链,val 40×k8)→ E1 选态的 held-out。

### E3 —— **10-15 04:42 起**(供应商轮 e3a → e3b → e3c → e3k4;共享 35B @2+3;bseg3 @GPU5、bstep_k2 @GPU7;bstep_k4 三 seed 在最后一轮用 5/7/1;slow update 关;训练不开 caching)。两处事故已处理:(i) 同轮第二条链在 35B 还在加载时又起了一台 35B(server_up 判 False),已杀并改 supervisor(起 server 前查已有进程);(ii) 真值 worker 甲只跑分片 0/2,乙被 B12c 停掉后 V1 永远到不了 51/51,E4 启动器会死等 —— 甲已改为全量重起,V1 剩 20 态(约 7 h)。e3k4 轮因 supervisor 内存表有误,到 e3c 结束由 `x17_e3k4_relaunch.sh` 重起。

### E4 SkillCome-lite —— **代码已写**(`patch_skillcome_lite.py` → `runs/x17/repo_sc`,repo_sandbox 副本,原版 gate 不动):`gradient.contrast_samples=N`,每题采 N 条轨迹;有成有败的题 → 新的对比 analyst(prompt `analyst_contrast.md`:先找同一题成功 vs 失败轨迹的关键分歧,再提通用 edit;source_type=contrast,归一化按 failure 处理);全败/全成的题 → 原 error/success analyst。memory 不做。烟测 `x17_smoke_sc.sh`(单卡双 server,smoke split,contrast 4)**10-14 14:21 通过**:每步 40 题 × 4 条,有成有败 4–11 题 / 全败 5–10 / 全成 24–26,对比 analyst 每步出 1–3 条 edit(分歧摘要如"失败轨迹漏了大小写/单复数/全称"),原 analyst 只看全败/全成;4 步 rc=0;正式链 SearchQA 9B seed 43 contrast 8(约 5–8 h),之后候选 + parent 过 k-sweep + test 真值。时间盒 3 天 / 20 GPU h;停止规则 \|Δ\| 中位 < 1.5pp。
### E4 正式链 SC43 —— **跑完**(10-16 11:11–16:02,4.8 h,GPU 1 单卡双 server;SearchQA 9B,原版 gate,contrast_samples=8,seed 43):每步 40 题 × 8 条,有成有败中位 14 题 / 全败 6 / 全成 20(pass@1 均值 0.69);接受 4/40(步 1/2/3/11),终点 17.8KB;7.5 min/步。41 个候选 + parent 态(去重)的 test 400 × k=8 真值与 val 200 × k=1–8 在 GPU 1 跑(`x17_e4_truth.sh`,约 1 天);停止规则:候选 \|Δ\| 中位 < 1.5pp → 停。
- **真值出了(10-17 00:51;`phase17_e4_analyze.py` → `runs/analysis/phase17_e4.json`):40 个候选对 parent 的 test 400 × k=8 Δ:\|Δ\| 中位 0.62pp,Δ 中位 -0.21,Δ>0 的 30%,\|Δ\|≥1.5pp 的 22%(Δ≥+1.5 只有 5%)。与 SkillOpt 9B 的 78 候选(\|Δ\| 中位 0.62pp,正 32%)一模一样。第 1 步候选 +6.4pp(被收),之后 39 步几乎全在 ±1pp 内、七成为负。**停止规则触发 → E4 停**:group-contrast optimizer(after SkillCome)在 SearchQA + 9B 上没有提高候选质量,Table 1 第二行不能靠换 optimizer 得到;val 扫描(k1–8)随之中止(只跑了 1 个候选)。
- 顺带:原版 gate(k=1 参照缓存)在这 40 个判决上 TPR 0.17 / TNR 0.93(12 正 / 28 负),与 Phase 15 的"参照缓存几乎全拒"一致。
- 第二行的去处按 reply:LiveMath 换切分(selection ≥40 道非 meta 题)或 SkillOpt 其它 benchmark 里 val ≥100 的(本地代码有 docvqa / officeqa / alfworld 的 env,数据未下载),先零成本算 pilot 的 Δ 分布再定 —— **等方法论侧选场地**。
### E1 上线版 —— `x17_best_of_chain.py <chain> --bench --port --k 8`:链末对接受态(含 init)val × k=8,严格最高者为 ours 终点,写 best_k8.json;E3 每条链跑完即做
### E5 —— 等 V1 真值,按 gate 类型分组
### E6 —— v3 SearchQA 一对(seed 43),排 E3 之后

## 一″、SSB 开 caching 协议的 held-out(Table 1 SSB 列的测量;10-17 19:05 完,`phase17_pc_audit_analyze.py` → `runs/analysis/phase17_pc_audit.json`;test 280 × k=8,剔 DIRTY35,同日 init `x17pc_init_d12` = 17.43,infra 全部 ≤1%,两口径已重合)

| 状态 | 通过率 | − init(p) | 备注 |
|---|---|---|---|
| 原版 B2 / B3(35B,带 slow update) | 20.62 / 22.67 | **+3.19**(.011)/ **+5.24**(.0001) | Phase 16 关 caching 下为 +1.29 / +4.16 |
| Phase 16 段式 Bseg43 / 44v2 / 45v2 | 21.95 / 22.14 / 21.46 | **+4.52 / +4.71 / +4.03**(都 ≤.001) | 关 caching 下 +3.63 / +5.34 / +2.27 |
| B12(污染臂)/ **B12c(干净,0 接受)** | 18.75 / 19.48 | +1.32(.27)/ **+2.05(.053)** | B12c 终点 = init + slow update 字段 → **slow update 单独值 ≈ +2pp** |
| E3 bseg3 44 / bstep_k2 44 / bstep_k2 45(无 slow update) | 20.89 / 19.56 / 20.90 | +3.46(.008)/ +2.13(.10)/ +3.47(.010) | bseg345 / 343、bstep_k243、k4 ×3 待测 |

按 seed 配对(剔超时口径;含超时几乎相同):Phase 16 Bseg44v2 − B2 **+1.52**(p=.18;关 caching 时 +4.05)、Bseg45v2 − B3 −1.21(p=.31);E3 seed 44 bseg3 − bstep_k2 +1.34(p=.20);bseg3 44 − 原版 B2 +0.27;bstep_k2 44/45 − 原版 B2/B3 −1.07 / −1.77;B12c − B2 −1.14、B12c − Bseg44v2 −2.66(p=.056)。

**两条判断**:
1. Phase 16 那对 +4.05 有一半是关 caching 的超时税(长 skill 吃亏),统一协议后段式 − 逐步 = +1.5 / −1.2,仍是"不定"。
2. **发现一个我自己造成的混淆**:E3 三臂关了 slow update,而 B12c 说明 slow update 的 force_accept 字段单独就值约 +2pp(0 个 gate 通过的 edit 也有 +2.05)。原版列 B2/B3 带它,E3 臂不带 → E3 臂对原版的比较被压低约 2pp。处理:**加"原版-无 slow update"基线臂**(`x16_run_arm.sh b_noslow`:k=1、参照缓存、budget 4、无记忆、关 slow update),seed 44/45 10-17 19:13 起(GPU 1/7,共享 35B),seed 43 随后;Table 1 的原版列报两版(带 / 不带 slow update),ours 与不带的那版配对。

## 二、离线 vs 线上(常设;`phase17_online_logs.py` → `runs/analysis/phase17_online_logs.json`)

| # | 离线预测 | 线上实测 | 差异 / 解释 |
|---|---|---|---|
| V1 段式判决准确率 | TPR 0.89(SearchQA 累积 3 步 + k=3);SSB 均匀 k=3 ≈0.69 | **线上(10-16,`phase17_v1_online.py`)**:三条段式链 37 次段末判决对真值(C3 − S0,test 400×k8):**平衡准确率 0.46**(TPR 0.35,TNR 0.57;正 23 / 负 14);双噪声理论一致率 0.64,只算 gate 噪声的上限 0.67;可靠真值子集(\|Δ\|>2·SE_t,n=5)判对 5/5 | **远低于预注册门槛**(0.69,或实测÷上限 = 0.72):段效应中位 \|Δ\| 0.56pp,gate 侧 SE 1.2–2.5pp、真值 SE 0.7pp,37 次里 32 次的真值本身在噪声里;能分辨的 5 次全对。结论:SearchQA 上段末判决对 0.5pp 级效应是噪声,累积没把效应做大到可判(V3);story §一 的"累积尺度"在 SearchQA 真实链上不成立,改写为"效应 ≥2·SE 时判得准,否则是噪声" |
| V2 逐步 k=1 准确率 | 0.61 | 待真值 | |
| V3 累积比 | 1.4(该收配对);2.48(全配对) | **线上 1.06**:\|C3 − S0\| 中位 0.56pp(n=37)vs \|C1 − S0\| 中位 0.53pp(n=20) | **累积不成立**(预注册 ≥1.2):离线的 1.4/2.48 来自被链接受的态之间的配对(survivorship);真实链里盲收 3 步没让效应变大 —— 盲收的第 2、3 步本身是噪声级 edit,叠上去不累积 |
| V4 成本倍数(六链 10-14 补齐:逐步 1.36/1.35/1.34×,段式 gate 2.75/2.79/2.72× + 归因 3.21/2.38/3.33×) | directives 写 SearchQA gate k=1 = **0.83×**;Phase 15 记的是 **1.36–1.43×**(两侧各 k=1 = 400 次 = 1.64M token ÷ 一步 1.15M)。0.83 对不上任何一种口径,按 Phase 15 的为准 | 口径"gate token ÷ 原版一步(学习 + train rollout + 单侧 k=1 selection)":**SQbstep43/44 = 1.36 / 1.35×**(与离线 1.36–1.43 差 <5%);SQbseg43/44 gate **2.75 / 2.79×** + 归因 **3.21 / 2.38×** = 每步 5–6×;SSB:B2/B3 0.45×(原版,参照缓存),B12 0.86×(参照重测),Bseg43/44v2/45v2 1.20/1.50/1.50× + 归因 0/0.18/0.44× | 逐步臂对上;**段式臂在 SearchQA 上贵 5–6 倍**,因为段失败率高(V8)→ 归因常跑。"段式 = k=1 的成本"只在失败率 ≤1/3 时成立 |
| V5 归因的证据强度 | Bseg45v2 两次"救回 C1"只有 0.3 SE | **线上(三方真值齐的 4 次回滚)选对 2/4**:SQbseg43 step9 选 C2(真最好 C1)、step15 选 C1 ✓、SQbseg44 step9 选 S0 ✓、SQbseg45 step12 选 C1(真最好 C2);其余 C2 真值未测(prio 3 跑了 5/32) | 与预期一致(抛硬币);三方真值差都 <2pp,racing 到 k=16 也分不开(SearchQA 2·SE_16 ≈ 2.4pp)→ SearchQA 上归因本身不可判 |
| V6 memory 蒸发 | 段 2、4 不可见 | 4 次回滚:2 可见(各只 1 步)、1 不可见、1 链末 | 与预期一致;加一条:可见也只有一步 |
| V7 重提率 | SSB 段式 >0 | SSB 段式 **2/32(6%),内容相似 0** | **预期不成立**→ §3.1 降为补全方法;逐步臂反而更高(B2 5/28、B3 3/32) |
| V8 段失败率 | SSB 4/12 ≈ 1/3 | SSB 0.25/0.25/0.5(4/12 ✓);**SearchQA 三链 9/13、7/13、9/13 = 0.69 / 0.54 / 0.69(合计 25/39 = 0.64)** | SearchQA 远高于 1/3(预期对):效应 0.6pp 级 + 严格 > ⇒ 近半靠噪声回滚;§5.3 成本表按 0.64 重算 → 归因均摊 = 0.64 × (归因候选数 × k × n_sel) |
| V9 每接受步长 | 5–12KB | SSB 4.5–11.8 KB/接受步(B2 4.7、B3 9.5、B12 11.8、Bseg43 6.0、Bseg44v2 10.0、Bseg45v2 4.5);SearchQA 六链 2.5–4.2(段式 4.2/3.1/2.8,逐步 2.5/2.6/2.6) | SSB 对上;SearchQA 一半(op 短);段式比逐步每接受步长 10–60% |
| V10 G(k) 代理 vs 真实每步增益 | §1.2 | 待终点 held-out | |

## 三、下一批链的改动(v3 补丁:`scripts_ours/patch_seg_gate_v3.py` → `runs/x17/repo_v3`,在 repo_bseg(v1+v2)副本上打;在跑的臂不受影响)

### 3.1 验证侧记忆(最小版,已实现)

配置 `evaluation.verifier_memory=1`、`evaluation.verifier_memory_segments`(SSB 6 / SearchQA 10)。改动:
- `step_buffer` 在 epoch 循环外初始化,有记忆时 epoch 开头**不清空**;resume 时从各步 `trajectory_digest.json` 重建。
- prompt 里的 `## Previous Steps in This Epoch` 块换成 `_format_verifier_memory`:**每条 op 一行** `[step i | seg j] <op 标题> — <判决> (d=…, SE=…, k=…)`,判决 ∈ {accepted, rejected, blind-accepted, rolled-back, attributed-harmful, undecidable};只保留最近 N 段(逐步臂按 3N 步),`attributed-harmful` 永久保留;failure patterns 仍只给当前 epoch 的(作观察)。开头一句话告诉 optimizer:被回滚 / 判坏的 op 不要原样重提,要改就说改在哪。
- 判决由 harness 写:逐步臂每步 accepted / rejected(d = cand − 新鲜参照,SE = 逐题配对差的 sd/√n,k=1);段式臂盲收步先标 blind-accepted,段末统一改标:keep → 三步全 accepted(d_fresh,k=3);rollback → 回滚目标前缀内的步 accepted(归因的 d/SE/k),前缀后第一步 attributed-harmful(racing 判定)或 undecidable(racing 到上限仍 <2·SE),其余 rolled-back。改标会回写早先步的 digest。
- 被拒 / 被回滚 op 的**原文不再进 buffer**(digest 只留条数),一次回滚从 5.7k token 降到每条 ~35 token。
- op 标题规则与 §1.1 问 4 的重提率脚本一致(replace/delete 取被改那节标题;insert/append 取新内容第一个标题)。
- 单元测试:8 条 op 的账本 986 字符 ≈ 250 token;`max_segments=1` 时只剩最近一段 + attributed-harmful。
- **完整版(反思保留、retry 声明)没做**,按 directives "有余力再做";§1.1 问 4 已把 §3.1 降为补全方法。

### 3.2 归因 racing(已实现)

配置 `evaluation.attr_race=1`、`attr_k_start`(4)、`attr_k_max`(SSB 16 / SearchQA 8)。`_seg_race`:S0 与每个 C_i **同 k 新鲜采样**(不复用段起点的 k3),k=4 → |d_i| ≥ 2·SE_i 的定,否则 S0 和未定的 C_i 一起加采到 8、16;到上限仍 <2·SE 标 undecidable。决策不变:取 d_i 点估计最高的前缀(S0 为 0);d_i 用 S0 的前 k_i 次 draw 配对。日志:`decision.json.attribution_race = {per: {C_i: d, se, k, undecidable}, s0_mean, rollouts, k_final}`。
- 模拟 30 次(40 题,S0 0.20 / C1 0.30 / C2 0.21):C1 在 k=4–8 定下(30/30 可判);C2 29/30 跑到 k=16 仍 undecidable;平均 1584 次 rollout(范围 480–1920),固定 k=3 的归因是 360。**一次 racing 归因 ≈ 4.4 倍旧成本**,SSB 上 ≈ 40 题 × 1584 / 40 = 40 次/题 → 单卡约 3.5 h;均摊看 V8 的失败率。
- SearchQA 上限先设 k=8(directives:失败率若像 SQbseg43 那样 7/10,成本按实测重算后再定),段失败率实测 0.54–0.69。

### 3.3 臂(已排;进度随做随填)

- **SQ_A44 跑完**(10-14 05:04–07:31,2.2 h,原版 SkillOpt:k=1、参照缓存、edit_budget 4):接受 4/40(步 2/3/5/16),终点 skill 11.3KB,best(val k1)0.73;infra 0。与 Phase 15 的 SQ_A1(seed 43,7 次接受)同一形态:原版 gate 几乎全拒,后 24 步 0 接受。
- 插曲:supervisor 的完成判据只认 `X14/X16/X17_ARM_DONE`,原版臂脚本打的是 `X16_SQ_ARM_DONE`,被当成"退出未完成"重启 3 次(每次 resume 秒完)后判 FAILED、停了后续轮;数据完整有效。已修(is_done 加该标记),08:09 重启 supervisor 跑 SQ_A45 → SQb12_43/44/45。

- SearchQA:`SQ_A44`、`SQ_A45`(原版,`x17_run_sq_orig.sh a`)、`SQb12_43/44/45`(原版 gate + edit_budget 12);SSB `B12c`(`x16_run_arm.sh b12clean`:k=1、参照缓存、edit_budget 12,其余同 B 臂,含 cosine 衰减 12→2)。
- v3 有记忆臂:`SQ3bseg{43,44,45}` / `SQ3bstep{43,44,45}`(`x17_run_arm_v3.sh`),排在 B12c 之后。
- 烟测 `SMOKEv3`:SearchQA smoke split(train 80 → 2 步/epoch,val 8),4 步,段式 + 记忆 + racing(k 2→4);自检五项(记忆跨 epoch、标签改写、decision 的 racing 字段、原文不进 buffer、预算计数)。**10-14 05:00 通过**(见 §〇);账本每行约 190 字符 ≈ 50 token(含 d/SE/k),比 §1.1 问 5 估的 35 token 略多。op 标题规则补了一条:无 markdown 标题的粗体列表项取 `**Name:**` 的 Name。

## 四、Table 1 草案(按 reply §〇;**每格报"− SkillOpt 原版(同 seed 配对)"**,− init 只作参考;10-18 更新,空格标"待")

**复现基线**(Phase 13):9B executor single no-skill 9.78 vs 论文 9.3;SkillOpt 原版(35B optimizer,k=1、参照缓存、带 slow update)在我们的 SSB 上 + init 的增益:seed 43 B1 +4.55(关 caching,Phase 11)、seed 44 B2 +3.19、seed 45 B3 +5.24(开 caching 协议)—— 即"原版就能涨 3–5pp"是我们的起点,ours 要在它之上。

### 4.1 SSB(35B optimizer,4B executor,test 280 × k=8 剔 DIRTY35,开 caching 协议,同日 init 17.43;10-20 全部终点测完,`runs/analysis/phase17_pc_audit.json`)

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
| E3 逐步新鲜 k=32(两侧各 32 次,无 slow update;seed 44 10-23、45 10-26 跑完,43 在跑) | **+3.05(0.019)** | **+1.73(0.155)** | 在跑 | +2.39(2 seed) |
| **phase18 F1:原版 + 参照重测 k=1(带 slow update,35B 262k)** | **+4.86(0.001)** | **+5.60(0.000)** | 跑中 | +5.23(2 seed) |
| **phase18 F32:原版 + 参照重测 k=32(与 F1 只差 k)** | **+4.79(0.000)** | **+4.13(0.003)** | 跑中 | +4.46(2 seed) |
| E3 段式 + E1 终点重判(val k=8 挑态:s0006 / s0009 / s0003) | +3.76(0.005) | +5.39(0.000) | +4.25(0.002) | +4.47 |
| E3 逐步 k=4 + E1 终点重判(s0000=init / s0008 / s0004) | +0.97(0.322) | +0.98(0.399) | +2.95(0.009) | +1.63 |

**− SkillOpt 原版(同 seed 配对;左 = 带 slow update 的 B,右 = 不带的 Bns)**:

| 臂 | seed 44:− B2 / − Bns44 | seed 45:− B3 / − Bns45 | seed 43:− B1 |
|---|---|---|---|
| 段式 v2(Phase 16) | +1.52(p=0.183) / — | -1.21(p=0.315) / — | +0.38(p=0.727) |
| E3 段式 + racing + 账本 | +0.27(p=0.792) / **+3.41(p=0.004)** | -3.59(p=0.002) / -2.40(p=0.026) | -3.09(p=0.007) |
| E3 逐步 k=2 | -1.07(p=0.327) / **+2.08(p=0.026)** | -1.77(p=0.124) / -0.57(p=0.632) | -0.92(p=0.393) |
| E3 逐步 k=4 | -3.09(p=0.008) / +0.05(p=1.000) | -3.85(p=0.001) / -2.66(p=0.021) | -5.59(p=0.000) |
| B12c | -1.14(p=0.329) / — | — | — |
| slow update 本身(Bns − B) | -3.14(p=0.005) | -1.20(p=0.304) | — |
| phase18 F1(只差 #9 参照) | +1.66(p=0.102) / — | +0.36(p=0.776) / — | 待 |
| phase18 F32(#8+#9) | +1.60(p=0.141) / — | -1.11(p=0.285) / — | 待 |
| E3 逐步 k=32 | -0.14(p=0.911) / **+3.00(p=0.010)** | **-3.51(p=0.003)** / -2.31(p=0.035) | 在跑 |
| E3 段式 + E1 | +0.56(p=0.618) / **+3.71(p=0.001)** | +0.15(p=0.912) / +1.34(p=0.262) | +0.10(p=0.945) |
| E3 逐步 k=4 + E1 | -2.22(p=0.059) / +0.92(p=0.434) | -4.26(p=0.000) / -3.06(p=0.009) | -1.20(p=0.306) |

E3 内部:段式 − 逐步 k=2 = +1.34(p=0.197) / -1.82(p=0.081) / -2.17(p=0.037);k=4 − 段式 = -3.36(p=0.003) / -0.26(p=0.782) / -2.50(p=0.022)。 k=32 − 段式 = -0.41(p=0.690)、k=32 − k=2 = +0.92(p=0.401)、k=32 − k=4 = +2.95(p=0.015)(seed 44)。**E1 对自身终点的增益**:段式 +0.29 / +3.74(p=.001) / +3.19(p=.002);k=4 +0.87 / -0.40 / +4.39(p<.001)。 **phase18 纯净对:F32 − F1 = −0.07(p=.94)/ −1.47(p=.17)(seed 44 / 45)**;F32 − E3 k32(v3、131k、无 slow)= +1.74(p=.13)/ +2.39(p=.015)。

**读法(10-20)**:
1. **带 slow update 的原版 SkillOpt 是 SSB 上最好的臂**(三 seed 均值 +4.2),没有任何验证侧改动显著赢它;最好的只是持平(E3 段式 seed 44 +0.27、Phase 16 段式 seed 43 +0.38)。
2. **同条件(都不带 slow update)比**:seed 44 上 ours 赢 Bns(段式 +3.4 p=.004、k2 +2.1 p=.03),seed 45 上 Bns 赢(段式 −2.4、k2 −0.6)—— Bns44 收了 4 条 edit 却 ≈ init,Bns45 只收 1 条却 +4.0:**单条链的结果方差(2–4pp)和臂间差同量级**,3 对 seed 定不了 ±2pp 的事。
3. **k 系列(都是新鲜参照,无 slow update)**:k=2 均值 +2.9 > 段式 +2.1 > **k=4 均值 0.0**;k=4 在三个 seed 上都最差(vs 原版 −3.1 / −3.9 / −5.6)。k=4 的接受里一半 observed d 只有 0.6–1.9pp(k=4 的 SE≈4.4pp),收进去的是噪声级 edit,终点 20–40KB。**"加 k 就行"的离线预测(G(k) 在 k=4 最优)线上没有兑现**,k=32 在跑(前 3 步全收,观测 d 2.0–2.6pp)。
4. slow update 本身的价值:seed 44 +3.1(p=.005)、seed 45 +1.2(ns)、B12c 单独 +2.05 —— 一个不过 gate 的字段贡献了原版增益的一半以上。
5. **E1 终点重判(10-23 全部量完,pc_audit 已含)**:段式三链的 E1 选态 − init = +3.76 / +5.39 / +4.25(均值 +4.47,三个 p 都 <.005),对自身终点 +0.29 / +3.74 / +3.19 —— E1 把段式从"1 赢 2 输"拉到**与带 slow update 的原版持平**(− B = +0.56 / +0.15 / +0.10,3/3 ≥ 0 但都不显著),比 Bns 则 seed 44 +3.71(p=.001)、seed 45 +1.34(ns)。k=4 三链 E1 后 +0.97 / +0.98 / +2.95(seed 43 从 −1.44 救回 +4.39),但仍输原版(−2.2 / −4.3 / −1.2)。注意 E1 选态用 val 40 题 k=8,有 winner's curse 的限定(reply §E1);选对率另报。
6. **k=32(seed 44 / 45)**:seed 45 终点 +1.73(p=.16),− 原版 B3 = **−3.51(p=.003)**,− Bns45 = −2.31(p=.035),− 段式 +0.09、− k2 −1.73、− k4 +0.35(都 ns);链内 5 accept / 7 reject,best 在步 7(val 0.206)。两 seed 合起来:k=32 消掉 k=4 的问题,但只回到 k=2/段式水平,没超过原版(−0.14 / −3.51)。seed 44 细节:终点 +3.05(p=.019),− 原版 B2 = −0.14(p=.91,持平),− Bns44 = +3.00(p=.009);对 k 系列:− k=4 +2.95(p=.015)、− k=2 +0.92(ns)、− 段式 −0.41(ns)。链内 12 步:3 accept_new_best(步 1–3,best 0.2445)后 9 步再没刷新 best(4 reject、5 accept 但低于 best),终点取 val 最高态 = 步 3 的态。读法:把 k 加到 32 把"k=4 最差"的问题消掉了(k=4 的接受里一半是 SE 内的噪声,k=32 的 SE 只有 1.5pp),但仍只是追平原版,没有超过 —— 验证侧批量化在 SSB 35B 上的上限 ≈ 原版 + slow update 的水平。每步 gate 2560 次 rollout(约 4.5 h/步,两卡)。
7. **phase18 纯净 k 对,seed 44(10-30 量完;两臂 = 原版 harness + 参照重测 + slow update + 35B 262k,只差 k)**:F32 终点 22.22(+4.79,p<.001),F1 终点 22.29(+4.86,p<.001),**F32 − F1 = −0.07(p=.94)—— k 从 1 加到 32 对终点没有任何作用**。两臂都比原版 B2 高 ~1.6pp(F1 − B2 +1.66 p=.10,F32 − B2 +1.60 p=.14,都 ns):这 1.6 来自"参照重测"(#9)和/或 serving 差异(B2 训练 task-timeout 21% vs F ~3%),不是 k。F32 链内 12 步 6 accept / 6 reject,best 步 10(val 0.2406);F1 链 5 accept / 7 reject,best 步 4(val 0.275)。注意 F1 的 val k=1 分有 ±7pp 噪声,0.275 是 winner's curse 的典型值。预注册(phase18 §三):F32 − F1 ≥ +1 且 3/3 同向才算 k 有用;seed 44 已经不满足。**seed 45(11-02 01:13 量完)**:F32_45 终点 21.55(+4.13,p=.003),F1_45 23.03(+5.60,p<.001),**F32 − F1 = −1.47(p=.17)**;F1 − B3 +0.36(ns),F32 − B3 −1.11(ns);F32 − E3 k32(v3)+2.39(p=.015)。两 seed 合读:k=32 对终点 −0.07 / −1.47,**方向上还略输 k=1**;而 F32 比不纯的 E3 k32 高 +1.7 / +2.4 —— 之前 E3 k32 的"持平/输原版"有一半是 35B 131k 丢 analyst + 无 slow update 造成的。seed 43 对 11-02 01:32 起。

### 4.2 SearchQA(9B optimizer,4B executor,test 1400 × k=8,init 66.75)

| 臂 | seed 43:− 原版 A1 | seed 44:− 原版 A44 | seed 45:− 原版 A45 | − init(43 / 44 / 45) |
|---|---|---|---|---|
| 原版 SkillOpt | 0 | 0 | 0 | +3.57 / +4.08 / +1.92 |
| 原版 + 参照重测 k=1(bstep) | -0.40(p=0.369) | +2.76(p=0.000) | -0.43(p=0.408) | +3.17 / +6.84 / +1.49 |
| 段式 m=3(bseg,参照重测,无记忆) | +0.23(p=0.615) | +0.81(p=0.078) | +1.52(p=0.004) | +3.80 / +4.89 / +3.44 |
| 原版 + edit_budget 12(b12) | +0.75(p=0.082) | -0.88(p=0.057) | +2.50(p=0.000) | +4.32 / +3.20 / +4.42 |
| SkillCome-lite optimizer(E4) | 停(候选 \|Δ\| 中位 0.62pp = 原版) | — | — | — |

**目前能说的**:SearchQA 上段式 − 原版 3/3 为正(+0.2 / +0.8 / +1.5,只 seed 45 显著),均值 +0.85pp;其它改动对原版不定;V1 线上核对说段末判决在这里是噪声(效应 0.5pp 级),这 +0.85 不能归到"判得准"。第二行要不要换场地等方法论侧定。

